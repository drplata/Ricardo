#!/usr/bin/env python3
"""
Seed translations — import static JSON locale files into the translations DB table.

Reads the 5 locale files (en, es, fr, de, pt) from the frontend i18n directory,
flattens them to dot-notation keys, and upserts into the `translations` table.

Existing DB entries are NOT overwritten — this preserves admin edits.
Only missing keys are inserted. Pass --force to overwrite all.

Usage:
    python scripts/seed_translations.py          # insert missing only
    python scripts/seed_translations.py --force   # overwrite all
    python scripts/seed_translations.py --stats   # show stats only, don't insert
"""

import argparse
import json
import logging
import sys
from pathlib import Path

# Ensure project root is on sys.path
_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_root))

from src.database.connection import SessionLocal  # noqa: E402
from src.database.i18n_models import Translation  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

I18N_DIR = _root / "frontend" / "src" / "lib" / "i18n"
LOCALES = ("en", "es", "fr", "de", "pt")


def flatten(obj: dict, prefix: str = "") -> dict[str, str]:
    """Recursively flatten a nested dict into dot-notation keys."""
    items: dict[str, str] = {}
    for k, v in obj.items():
        full_key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            items.update(flatten(v, full_key))
        else:
            items[full_key] = str(v)
    return items


def load_locale(locale: str) -> dict[str, str]:
    """Load a JSON locale file and return flattened key-value pairs."""
    path = I18N_DIR / f"{locale}.json"
    if not path.exists():
        logger.warning("Locale file not found: %s", path)
        return {}
    with open(path, encoding="utf-8") as f:
        nested = json.load(f)
    return flatten(nested)


def seed(force: bool = False, stats_only: bool = False) -> None:
    """Import all locale JSON files into the translations table."""
    db = SessionLocal()
    total_inserted = 0
    total_skipped = 0
    total_updated = 0

    try:
        for locale in LOCALES:
            flat = load_locale(locale)
            if not flat:
                continue

            inserted = 0
            skipped = 0
            updated = 0

            if stats_only:
                # Just count existing DB entries
                existing_count = db.query(Translation).filter(Translation.locale == locale).count()
                logger.info(
                    "  %s: %d JSON keys, %d DB entries",
                    locale.upper(),
                    len(flat),
                    existing_count,
                )
                continue

            # Get existing keys for this locale
            existing_keys = {
                row.key
                for row in db.query(Translation.key).filter(Translation.locale == locale).all()
            }

            for key, value in flat.items():
                if key in existing_keys:
                    if force:
                        # Update existing entry
                        db.query(Translation).filter(
                            Translation.locale == locale,
                            Translation.key == key,
                        ).update({"value": value, "is_reviewed": True})
                        updated += 1
                    else:
                        skipped += 1
                else:
                    # Insert new entry
                    db.add(
                        Translation(
                            locale=locale,
                            key=key,
                            value=value,
                            is_reviewed=True,  # Static JSON = reviewed
                        )
                    )
                    inserted += 1

            if not stats_only:
                db.commit()
                logger.info(
                    "  %s: +%d inserted, %d skipped, %d updated (of %d JSON keys)",
                    locale.upper(),
                    inserted,
                    skipped,
                    updated,
                    len(flat),
                )

            total_inserted += inserted
            total_skipped += skipped
            total_updated += updated

        if not stats_only:
            logger.info(
                "Done! Total: %d inserted, %d skipped, %d updated",
                total_inserted,
                total_skipped,
                total_updated,
            )
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed translations from JSON locale files")
    parser.add_argument("--force", action="store_true", help="Overwrite existing DB entries")
    parser.add_argument("--stats", action="store_true", help="Show stats only, don't insert")
    args = parser.parse_args()

    logger.info("Seeding translations from %s", I18N_DIR)
    seed(force=args.force, stats_only=args.stats)
