"""
i18n API Routes

Serves merged translations (DB overrides on top of static JSON defaults)
and provides admin endpoints for editing translations.

Public endpoints:
  GET  /i18n/{locale}          → merged translation dict for a locale
  GET  /i18n/locales           → list of supported locales + coverage stats

Admin endpoints:
  PATCH /i18n/admin/{locale}   → bulk upsert translations
  GET   /i18n/admin/coverage   → per-locale coverage report
"""

import json
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.database.i18n_models import Translation
from src.database.models import User

logger = logging.getLogger(__name__)

router = APIRouter()

# ── Supported locales (must match frontend) ──────────────────────────────────

SUPPORTED_LOCALES = ("en", "es", "fr", "de", "pt")

# ── Static JSON path ─────────────────────────────────────────────────────────

_I18N_DIR = (
    Path(__file__).resolve().parent.parent.parent.parent / "frontend" / "src" / "lib" / "i18n"
)

# ── Helpers ──────────────────────────────────────────────────────────────────


def _load_static_json(locale: str) -> dict[str, Any]:
    """Load a locale JSON file and flatten to dot-notation keys."""
    path = _I18N_DIR / f"{locale}.json"
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            nested = json.load(f)
        return _flatten(nested)
    except Exception:
        logger.exception("Failed to load static JSON for locale=%s", locale)
        return {}


def _flatten(obj: dict, prefix: str = "") -> dict[str, str]:
    """Recursively flatten a nested dict into dot-notation keys."""
    items: dict[str, str] = {}
    for k, v in obj.items():
        full_key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            items.update(_flatten(v, full_key))
        else:
            items[full_key] = str(v)
    return items


def _unflatten(flat: dict[str, str]) -> dict[str, Any]:
    """Convert dot-notation flat dict back into a nested dict for the frontend."""
    result: dict[str, Any] = {}
    for key, value in flat.items():
        parts = key.split(".")
        current = result
        for part in parts[:-1]:
            current = current.setdefault(part, {})
        current[parts[-1]] = value
    return result


def _get_db_translations(db: Session, locale: str) -> dict[str, str]:
    """Load all translations for a locale from the database."""
    rows = db.query(Translation.key, Translation.value).filter(Translation.locale == locale).all()
    return {row.key: row.value for row in rows}


def _get_cached_or_fresh(db: Session, locale: str) -> dict[str, Any]:
    """
    Merge DB translations on top of static JSON defaults.

    Uses Redis cache if available, with a 5-minute TTL.
    Falls back to direct DB query if Redis is unavailable.
    """
    cache_key = f"i18n:{locale}"

    # Try Redis cache first
    try:
        from src.core.redis_pool import get_redis

        r = get_redis()
        if r:
            cached = r.get(cache_key)
            if cached:
                return json.loads(cached)
    except Exception:
        pass  # Redis unavailable — proceed without cache

    # Build merged result: static JSON base + DB overrides
    base = _load_static_json(locale)
    db_overrides = _get_db_translations(db, locale)
    merged = {**base, **db_overrides}  # DB wins

    # Cache the merged flat dict for 5 minutes
    try:
        from src.core.redis_pool import get_redis

        r = get_redis()
        if r:
            r.setex(cache_key, 300, json.dumps(merged))
    except Exception:
        pass  # Redis cache write is best-effort

    return merged


def _invalidate_cache(locale: str) -> None:
    """Clear the Redis cache for a specific locale."""
    try:
        from src.core.redis_pool import get_redis

        r = get_redis()
        if r:
            r.delete(f"i18n:{locale}")
    except Exception:
        pass  # Cache invalidation is best-effort


from src.api.schemas.misc_schemas import LocaleInfo, TranslationUpdate

# ── Public Endpoints ─────────────────────────────────────────────────────────


@router.get("/locales")
@limiter.limit("30/minute")
async def list_locales(request: Request, db: Session = Depends(get_db)):
    """List supported locales with translation coverage statistics."""
    en_keys = _load_static_json("en")
    ref_count = len(en_keys)

    locale_labels = {
        "en": "English",
        "es": "Español",
        "fr": "Français",
        "de": "Deutsch",
        "pt": "Português",
    }

    # Count DB overrides per locale
    db_counts = dict(
        db.query(Translation.locale, func.count(Translation.id)).group_by(Translation.locale).all()
    )

    result = []
    for loc in SUPPORTED_LOCALES:
        static_keys = _load_static_json(loc)
        total = len(static_keys)
        overrides = db_counts.get(loc, 0)
        coverage = (total / ref_count * 100) if ref_count > 0 else 0.0

        result.append(
            LocaleInfo(
                code=loc,
                label=locale_labels.get(loc, loc),
                total_keys=total,
                db_overrides=overrides,
                coverage_pct=round(coverage, 1),
            )
        )

    return {"locales": result, "reference_locale": "en", "reference_key_count": ref_count}


@router.get("/{locale}")
@limiter.limit("30/minute")
async def get_translations(request: Request, locale: str, db: Session = Depends(get_db)):
    """
    Get merged translations for a locale.

    Returns a nested JSON dict suitable for the frontend I18nProvider.
    DB overrides take priority over static JSON defaults.
    """
    if locale not in SUPPORTED_LOCALES:
        raise HTTPException(status_code=404, detail=f"Unsupported locale: {locale}")

    flat = _get_cached_or_fresh(db, locale)
    nested = _unflatten(flat)

    return {"locale": locale, "translations": nested, "key_count": len(flat)}


# ── Admin Endpoints ──────────────────────────────────────────────────────────


def _require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Require admin role for i18n management."""
    role = getattr(current_user, "role", None) or "user"
    if role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


@router.patch("/admin/{locale}")
@limiter.limit("20/minute")
async def update_translations(
    request: Request,
    locale: str,
    body: TranslationUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(_require_admin),
):
    """
    Bulk upsert translations for a locale (admin only).

    Accepts a flat dict of dot-notation keys → values.
    Uses PostgreSQL ON CONFLICT DO UPDATE for efficient upserts.
    Invalidates Redis cache after update.
    """
    if locale not in SUPPORTED_LOCALES:
        raise HTTPException(status_code=400, detail=f"Unsupported locale: {locale}")

    updated = 0
    created = 0

    for key, value in body.translations.items():
        # Try upsert with ON CONFLICT
        try:
            stmt = pg_insert(Translation).values(
                locale=locale,
                key=key,
                value=value,
                is_reviewed=body.is_reviewed,
            )
            stmt = stmt.on_conflict_do_update(
                constraint="uq_translation_locale_key",
                set_={"value": value, "is_reviewed": body.is_reviewed},
            )
            result = db.execute(stmt)
            if result.rowcount > 0:
                # Check if it was an insert or update
                existing = (
                    db.query(Translation)
                    .filter(Translation.locale == locale, Translation.key == key)
                    .first()
                )
                if existing:
                    updated += 1
                else:
                    created += 1
        except Exception:
            # Fallback for non-PostgreSQL (e.g., SQLite in tests)
            existing = (
                db.query(Translation)
                .filter(Translation.locale == locale, Translation.key == key)
                .first()
            )
            if existing:
                existing.value = value
                existing.is_reviewed = body.is_reviewed
                updated += 1
            else:
                db.add(
                    Translation(
                        locale=locale,
                        key=key,
                        value=value,
                        is_reviewed=body.is_reviewed,
                    )
                )
                created += 1

    db.commit()
    _invalidate_cache(locale)

    return {
        "locale": locale,
        "updated": updated,
        "created": created,
        "total_submitted": len(body.translations),
    }


@router.get("/admin/coverage")
@limiter.limit("30/minute")
async def translation_coverage(
    request: Request,
    db: Session = Depends(get_db),
    _admin: User = Depends(_require_admin),
):
    """Get detailed translation coverage report (admin only)."""
    en_flat = _load_static_json("en")
    en_keys = set(en_flat.keys())
    ref_count = len(en_keys)

    locale_labels = {
        "en": "English",
        "es": "Español",
        "fr": "Français",
        "de": "Deutsch",
        "pt": "Português",
    }

    report = []
    for loc in SUPPORTED_LOCALES:
        static_flat = _load_static_json(loc)
        db_rows = _get_db_translations(db, loc)
        all_keys = set(static_flat.keys()) | set(db_rows.keys())

        # Missing keys: in English but not in this locale
        missing = en_keys - all_keys
        unreviewed = (
            db.query(func.count(Translation.id))
            .filter(Translation.locale == loc, Translation.is_reviewed.is_(False))
            .scalar()
            or 0
        )

        coverage = (len(all_keys & en_keys) / ref_count * 100) if ref_count > 0 else 0.0

        report.append(
            {
                "code": loc,
                "label": locale_labels.get(loc, loc),
                "total_keys": len(all_keys),
                "db_overrides": len(db_rows),
                "missing_count": len(missing),
                "unreviewed_count": unreviewed,
                "coverage_pct": round(coverage, 1),
                "missing_keys": sorted(missing)[:50],  # First 50 for display
            }
        )

    return {
        "locales": report,
        "reference_locale": "en",
        "reference_key_count": ref_count,
    }
