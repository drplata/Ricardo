"""
ESG Scoring Service

Fetches, caches, and serves ESG (Environmental, Social, Governance) scores
for tickers using the FMP API.  Supports:
- Per-ticker ESG ratings lookup (with 24h Redis/in-memory cache)
- Batch lookup for portfolios
- Sector-exclusion filtering
- ESG screening for strategy filtering
"""

import logging
import os
from datetime import UTC, datetime, timedelta
from typing import Any

from src.services.fmp_client import get_fmp_client

logger = logging.getLogger(__name__)

# Cache TTL – ESG scores change infrequently
ESG_CACHE_TTL = timedelta(hours=int(os.getenv("ESG_CACHE_TTL_HOURS", "24")))

# In-memory fallback cache (process-level)
_esg_cache: dict[str, tuple[datetime, dict]] = {}

# Sectors that map to user exclusion preferences
EXCLUSION_SECTOR_MAP: dict[str, list[str]] = {
    "oil_gas": ["Oil & Gas", "Energy"],
    "weapons": ["Aerospace & Defense"],
    "tobacco": ["Tobacco"],
    "gambling": ["Casinos & Gaming", "Gaming"],
    "alcohol": ["Beverages - Alcoholic", "Alcoholic Beverages"],
    "nuclear": ["Nuclear Energy"],
    "animal_testing": ["Pharmaceuticals", "Biotechnology"],
}


def _get_cached(symbol: str) -> dict | None:
    """Return cached ESG data if still fresh."""
    entry = _esg_cache.get(symbol.upper())
    if entry is None:
        return None
    ts, data = entry
    if datetime.now(UTC) - ts > ESG_CACHE_TTL:
        del _esg_cache[symbol.upper()]
        return None
    return data


def _set_cache(symbol: str, data: dict) -> None:
    _esg_cache[symbol.upper()] = (datetime.now(UTC), data)


# ── Public API ──────────────────────────────────────────────────────────


def get_esg_score(symbol: str) -> dict[str, Any] | None:
    """
    Get ESG scores for a single ticker.

    Returns a normalized dict:
        {
            "symbol": "AAPL",
            "environment_score": 72.5,
            "social_score": 68.0,
            "governance_score": 80.1,
            "total_score": 73.5,
            "esg_risk_rating": "Low",
            "industry": "Technology Hardware",
            "fetched_at": "2026-03-01T...",
        }
    Returns None when the provider has no ESG data.
    """
    cached = _get_cached(symbol)
    if cached is not None:
        return cached

    client = get_fmp_client()
    if not client.is_available:
        return None

    raw = client.get_esg_ratings(symbol)
    if not raw:
        return None

    normalized: dict[str, Any] = {
        "symbol": symbol.upper(),
        "environment_score": _safe_float(raw.get("environmentScore")),
        "social_score": _safe_float(raw.get("socialScore")),
        "governance_score": _safe_float(raw.get("governanceScore")),
        "total_score": _safe_float(raw.get("ESGScore")),
        "esg_risk_rating": raw.get("ESGRiskRating"),
        "industry": raw.get("industry"),
        "fetched_at": datetime.now(UTC).isoformat(),
    }

    _set_cache(symbol, normalized)
    return normalized


def get_esg_scores_batch(symbols: list[str]) -> dict[str, dict[str, Any]]:
    """
    Fetch ESG scores for multiple tickers.  Returns dict keyed by symbol.
    Tickers without data are omitted.
    """
    results: dict[str, dict[str, Any]] = {}
    for sym in symbols:
        score = get_esg_score(sym)
        if score:
            results[sym.upper()] = score
    return results


def get_esg_disclosure(symbol: str) -> dict[str, Any] | None:
    """Get detailed ESG disclosures (controversies, business involvement)."""
    client = get_fmp_client()
    if not client.is_available:
        return None
    return client.get_esg_disclosures(symbol)


def get_esg_benchmark(symbol: str) -> dict[str, Any] | None:
    """Get ESG benchmark comparison vs. industry peers."""
    client = get_fmp_client()
    if not client.is_available:
        return None
    return client.get_esg_benchmark(symbol)


def filter_by_exclusions(
    symbols: list[str],
    excluded_sectors: list[str] | None,
) -> list[str]:
    """
    Remove symbols whose industry falls into the user's excluded sectors.

    Args:
        symbols: List of tickers to filter.
        excluded_sectors: e.g. ["oil_gas", "weapons", "tobacco"]

    Returns:
        Filtered list with excluded tickers removed.
    """
    if not excluded_sectors:
        return symbols

    # Build the set of industry strings to exclude
    blocked: set[str] = set()
    for key in excluded_sectors:
        for ind in EXCLUSION_SECTOR_MAP.get(key, []):
            blocked.add(ind.lower())

    result: list[str] = []
    for sym in symbols:
        score = get_esg_score(sym)
        if score is None:
            # No ESG data → keep (conservative: don't exclude unknowns)
            result.append(sym)
            continue
        industry = (score.get("industry") or "").lower()
        if industry not in blocked:
            result.append(sym)
        else:
            logger.debug("ESG exclusion: %s (industry=%s)", sym, industry)

    return result


def screen_by_esg(
    symbols: list[str],
    min_total_score: float | None = None,
    min_env_score: float | None = None,
    min_social_score: float | None = None,
    min_gov_score: float | None = None,
) -> list[str]:
    """
    Filter symbols by minimum ESG scores.

    Symbols without ESG data are excluded when any threshold is set.
    """
    thresholds: list[tuple[str, float]] = []
    if min_total_score is not None:
        thresholds.append(("total_score", min_total_score))
    if min_env_score is not None:
        thresholds.append(("environment_score", min_env_score))
    if min_social_score is not None:
        thresholds.append(("social_score", min_social_score))
    if min_gov_score is not None:
        thresholds.append(("governance_score", min_gov_score))

    if not thresholds:
        return symbols

    result: list[str] = []
    for sym in symbols:
        score = get_esg_score(sym)
        if score is None:
            continue  # exclude unknowns when screening
        passes = all((score.get(field) or 0) >= threshold for field, threshold in thresholds)
        if passes:
            result.append(sym)
    return result


# ── Helpers ─────────────────────────────────────────────────────────────


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return round(float(val), 2)
    except (ValueError, TypeError):
        return None
