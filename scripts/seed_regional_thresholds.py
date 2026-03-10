"""
Seed regional threshold overrides for key strategies.

Run after migration 040 to populate strategy_regional_thresholds with
European, Asian, and Emerging-market overrides for the most commonly
used strategies.

Usage:
    python -m scripts.seed_regional_thresholds

Idempotent: skips rows where (strategy_id, region) already exists.
"""

import logging
import sys
from pathlib import Path

# Ensure project root is importable
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import Session

from src.database.config import get_db_session
from src.database.strategy_models import (
    InvestmentStrategy,
    MarketRegion,
    StrategyRegionalThreshold,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# ── Regional overrides keyed by strategy slug ────────────────────────────────
# Each entry is {region: {column_overrides}}.
# Only non-None values will be stored; None fields inherit strategy defaults.

REGIONAL_OVERRIDES: dict[str, dict[str, dict[str, float | None]]] = {
    # ── Value strategies ─────────────────────────────────────────────────────
    "deep-value-investing": {
        "europe": {
            "pe_ratio_max": 12.0,
            "pb_ratio_max": 0.8,
            "dividend_yield_min": 0.025,
            "roe_min": 0.08,
            "debt_equity_max": 1.5,
        },
        "asia": {
            "pe_ratio_max": 10.0,
            "pb_ratio_max": 0.7,
            "dividend_yield_min": 0.02,
            "roe_min": 0.06,
            "debt_equity_max": 1.2,
        },
        "emerging": {
            "pe_ratio_max": 8.0,
            "pb_ratio_max": 0.6,
            "dividend_yield_min": 0.025,
            "roe_min": 0.07,
            "debt_equity_max": 1.0,
        },
    },
    "garp-growth-reasonable-price": {
        "europe": {
            "pe_ratio_max": 20.0,
            "revenue_growth_min": 0.06,
            "roe_min": 0.10,
        },
        "asia": {
            "pe_ratio_max": 18.0,
            "revenue_growth_min": 0.08,
            "roe_min": 0.08,
        },
        "emerging": {
            "pe_ratio_max": 15.0,
            "revenue_growth_min": 0.10,
            "roe_min": 0.08,
        },
    },
    "dividend-value": {
        "europe": {
            "dividend_yield_min": 0.03,
            "pe_ratio_max": 18.0,
            "debt_equity_max": 1.5,
        },
        "asia": {
            "dividend_yield_min": 0.025,
            "pe_ratio_max": 15.0,
            "debt_equity_max": 1.2,
        },
        "emerging": {
            "dividend_yield_min": 0.03,
            "pe_ratio_max": 12.0,
            "debt_equity_max": 1.0,
        },
    },
    # ── Growth strategies ────────────────────────────────────────────────────
    "high-growth-momentum": {
        "europe": {
            "revenue_growth_min": 0.10,
            "operating_margin_min": 0.08,
        },
        "asia": {
            "revenue_growth_min": 0.12,
            "operating_margin_min": 0.06,
        },
        "emerging": {
            "revenue_growth_min": 0.15,
            "operating_margin_min": 0.05,
        },
    },
    "quality-growth": {
        "europe": {
            "roe_min": 0.12,
            "revenue_growth_min": 0.06,
            "operating_margin_min": 0.10,
            "debt_equity_max": 1.5,
        },
        "asia": {
            "roe_min": 0.10,
            "revenue_growth_min": 0.08,
            "operating_margin_min": 0.08,
            "debt_equity_max": 1.2,
        },
        "emerging": {
            "roe_min": 0.10,
            "revenue_growth_min": 0.10,
            "operating_margin_min": 0.06,
            "debt_equity_max": 1.0,
        },
    },
    # ── Income strategies ────────────────────────────────────────────────────
    "dividend-growth": {
        "europe": {
            "dividend_yield_min": 0.02,
            "revenue_growth_min": 0.04,
            "roe_min": 0.10,
        },
        "asia": {
            "dividend_yield_min": 0.015,
            "revenue_growth_min": 0.05,
            "roe_min": 0.08,
        },
        "emerging": {
            "dividend_yield_min": 0.02,
            "revenue_growth_min": 0.06,
            "roe_min": 0.08,
        },
    },
    "high-yield-dividend": {
        "europe": {
            "dividend_yield_min": 0.04,
            "pe_ratio_max": 20.0,
            "debt_equity_max": 2.0,
        },
        "asia": {
            "dividend_yield_min": 0.035,
            "pe_ratio_max": 18.0,
            "debt_equity_max": 1.5,
        },
        "emerging": {
            "dividend_yield_min": 0.04,
            "pe_ratio_max": 15.0,
            "debt_equity_max": 1.2,
        },
    },
    # ── Quality strategies ───────────────────────────────────────────────────
    "quality-factor": {
        "europe": {
            "roe_min": 0.12,
            "operating_margin_min": 0.10,
            "debt_equity_max": 1.2,
            "current_ratio_min": 1.2,
        },
        "asia": {
            "roe_min": 0.10,
            "operating_margin_min": 0.08,
            "debt_equity_max": 1.0,
            "current_ratio_min": 1.2,
        },
        "emerging": {
            "roe_min": 0.10,
            "operating_margin_min": 0.08,
            "debt_equity_max": 0.8,
            "current_ratio_min": 1.3,
        },
    },
}


def seed_regional_thresholds(db: Session) -> int:
    """Insert regional threshold overrides for strategies. Returns count of rows inserted."""
    inserted = 0

    for slug, regions in REGIONAL_OVERRIDES.items():
        strategy = db.query(InvestmentStrategy).filter_by(slug=slug).first()
        if not strategy:
            logger.warning("Strategy '%s' not found — skipping", slug)
            continue

        for region_str, overrides in regions.items():
            region_enum = MarketRegion(region_str)

            # Idempotency: skip if already exists
            exists = (
                db.query(StrategyRegionalThreshold)
                .filter_by(strategy_id=strategy.id, region=region_enum)
                .first()
            )
            if exists:
                logger.info("Override already exists for %s/%s — skipping", slug, region_str)
                continue

            threshold = StrategyRegionalThreshold(
                strategy_id=strategy.id,
                region=region_enum,
                **overrides,
            )
            db.add(threshold)
            inserted += 1
            logger.info("Created override: %s / %s (%d fields)", slug, region_str, len(overrides))

    db.commit()
    logger.info("Seed complete — %d regional thresholds inserted", inserted)
    return inserted


if __name__ == "__main__":
    with get_db_session() as db:
        count = seed_regional_thresholds(db)
        print(f"Done — {count} rows inserted.")
