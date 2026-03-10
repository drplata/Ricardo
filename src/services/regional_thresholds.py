"""
Regional Screening Thresholds — Jurisdiction/Region Utilities

Provides:
- Mapping from user ``Jurisdiction`` to ``MarketRegion``
- A merge function that overlays per-region threshold overrides onto a
  strategy's base ``screening_criteria``

Used by the alignment pipeline and API layer to resolve region-aware
screening thresholds at query time.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# ── Jurisdiction → MarketRegion mapping ──────────────────────────────────────
# Maps the finer-grained User.jurisdiction (9 values) to the coarser
# strategy MarketRegion (5 values).

JURISDICTION_TO_REGION: dict[str, str] = {
    "us": "us",
    "uk": "europe",
    "eu": "europe",
    "ca": "us",  # Canadian markets track US closely
    "au": "asia",
    "ch": "europe",
    "sg": "asia",
    "hk": "asia",
    "other": "global",
}


def jurisdiction_to_region(jurisdiction: str | None) -> str:
    """Convert a user jurisdiction string to a MarketRegion value.

    Args:
        jurisdiction: Jurisdiction string (e.g. "us", "uk", "eu", "hk").
            Case-insensitive.  Falls back to ``"us"`` if unknown.

    Returns:
        MarketRegion value (one of "us", "europe", "asia", "emerging", "global").
    """
    if not jurisdiction:
        return "us"
    return JURISDICTION_TO_REGION.get(jurisdiction.lower().strip(), "us")


# ── Regional threshold merging ───────────────────────────────────────────────

# Keys in screening_criteria that map to StrategyRegionalThreshold columns
_THRESHOLD_COLUMN_MAP: dict[str, str] = {
    "pe_ratio": "pe_ratio",
    "pb_ratio": "pb_ratio",
    "dividend_yield": "dividend_yield",
    "roe": "roe",
    "debt_to_equity": "debt_equity",
    "current_ratio": "current_ratio",
    "market_cap": "market_cap",
    "revenue_growth": "revenue_growth",
    "operating_margin": "operating_margin",
}


def merge_regional_thresholds(
    base_criteria: dict[str, Any],
    regional_override: Any | None,
) -> dict[str, Any]:
    """Merge regional threshold overrides onto a strategy's base screening_criteria.

    For each criterion in *base_criteria*, if *regional_override* has a
    non-None value for the corresponding column, the override replaces the
    base value.

    Args:
        base_criteria: The strategy's base ``screening_criteria`` JSON dict.
            Structure: ``{ "pe_ratio": {"max": 15, "weight": 2.0}, ... }``
        regional_override: A ``StrategyRegionalThreshold`` ORM instance (or
            ``None``).  When ``None``, base_criteria is returned unchanged.

    Returns:
        A (possibly modified) copy of screening_criteria with regional
        adjustments applied.
    """
    if regional_override is None or not base_criteria:
        return base_criteria

    merged = {}
    for criterion_key, rules in base_criteria.items():
        if not isinstance(rules, dict):
            merged[criterion_key] = rules
            continue

        # Deep copy the rules dict so we don't mutate the original
        new_rules = dict(rules)

        col_prefix = _THRESHOLD_COLUMN_MAP.get(criterion_key)
        if col_prefix:
            # Check for _max / _min overrides
            override_max = getattr(regional_override, f"{col_prefix}_max", None)
            override_min = getattr(regional_override, f"{col_prefix}_min", None)
            if override_max is not None and "max" in new_rules:
                new_rules["max"] = override_max
            if override_min is not None and "min" in new_rules:
                new_rules["min"] = override_min

            # Special case: if criterion has only "min" or only "max",
            # and the override provides the corresponding direction
            if override_max is not None and "max" not in rules and "min" not in rules:
                new_rules["max"] = override_max
            if override_min is not None and "max" not in rules and "min" not in rules:
                new_rules["min"] = override_min

        merged[criterion_key] = new_rules

    # Also merge extra_criteria from the regional override
    extra = getattr(regional_override, "extra_criteria", None)
    if extra and isinstance(extra, dict):
        for k, v in extra.items():
            if k not in merged:
                merged[k] = v

    return merged


def resolve_screening_criteria(
    strategy,
    region: str | None = None,
    db_session=None,
) -> dict[str, Any]:
    """Resolve the effective screening criteria for a strategy + region.

    1. Start with the strategy's base ``screening_criteria``.
    2. If *region* is provided and the strategy has a matching
       ``StrategyRegionalThreshold``, overlay those overrides.

    Args:
        strategy: An ``InvestmentStrategy`` ORM object **or** a dict with
            at least ``"screening_criteria"`` and ``"id"`` keys.
        region: MarketRegion value (e.g. "us", "europe"). If ``None``,
            base criteria are returned unchanged.
        db_session: SQLAlchemy session (needed to look up regional thresholds
            when not already loaded via the relationship).

    Returns:
        Effective screening_criteria dict.
    """
    # Extract base criteria
    if isinstance(strategy, dict):
        base = strategy.get("screening_criteria") or {}
        strategy_id = strategy.get("id")
    else:
        base = strategy.screening_criteria or {}
        strategy_id = strategy.id

    if not region or region == "us":
        # US is the default — base criteria are US-centric
        return base

    # Try to find a regional override
    override = None

    # 1. If the ORM relationship is loaded, scan it
    if not isinstance(strategy, dict) and hasattr(strategy, "regional_thresholds"):
        for rt in strategy.regional_thresholds or []:
            if rt.region and rt.region.value == region:
                override = rt
                break

    # 2. Otherwise query the DB
    if override is None and db_session and strategy_id:
        try:
            from src.database.strategy_models import StrategyRegionalThreshold

            override = (
                db_session.query(StrategyRegionalThreshold)
                .filter_by(strategy_id=strategy_id, region=region)
                .first()
            )
        except Exception as exc:
            logger.debug("Regional threshold lookup failed: %s", exc)

    return merge_regional_thresholds(base, override)
