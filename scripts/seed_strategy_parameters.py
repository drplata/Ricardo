#!/usr/bin/env python3
"""
Seed Strategy Parameters (Phase J.1)

Updates existing strategies with tunable parameter definitions.
Each parameter specifies type, default, min/max (or options), step, and description
so the frontend can render appropriate controls (sliders, dropdowns, toggles).

Usage:
    python -m scripts.seed_strategy_parameters          # from robo-advisor/
    python scripts/seed_strategy_parameters.py           # standalone
"""

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.orm import Session

from src.database.connection import SessionLocal
from src.database.strategy_models import InvestmentStrategy, StrategyCategory

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Parameter definitions by category
# ---------------------------------------------------------------------------

VALUE_PARAMS: dict = {
    "pe_max": {
        "type": "range",
        "label": "Max P/E Ratio",
        "description": "Maximum price-to-earnings ratio for screening",
        "default": 15,
        "min": 5,
        "max": 50,
        "step": 1,
    },
    "pb_max": {
        "type": "range",
        "label": "Max P/B Ratio",
        "description": "Maximum price-to-book ratio",
        "default": 2,
        "min": 0.5,
        "max": 10,
        "step": 0.5,
    },
    "div_yield_min": {
        "type": "range",
        "label": "Min Dividend Yield (%)",
        "description": "Minimum dividend yield percentage",
        "default": 2,
        "min": 0,
        "max": 15,
        "step": 0.5,
    },
    "market_cap_min": {
        "type": "select",
        "label": "Min Market Cap",
        "description": "Minimum market capitalisation tier",
        "default": "large",
        "options": ["micro", "small", "mid", "large", "mega"],
    },
}

GROWTH_PARAMS: dict = {
    "revenue_growth_min": {
        "type": "range",
        "label": "Min Revenue Growth (%)",
        "description": "Minimum year-over-year revenue growth",
        "default": 20,
        "min": 5,
        "max": 100,
        "step": 5,
    },
    "eps_growth_min": {
        "type": "range",
        "label": "Min EPS Growth (%)",
        "description": "Minimum year-over-year earnings-per-share growth",
        "default": 15,
        "min": 5,
        "max": 100,
        "step": 5,
    },
    "roe_min": {
        "type": "range",
        "label": "Min ROE (%)",
        "description": "Minimum return on equity",
        "default": 15,
        "min": 5,
        "max": 50,
        "step": 1,
    },
}

MOMENTUM_PARAMS: dict = {
    "lookback_months": {
        "type": "range",
        "label": "Lookback Period (months)",
        "description": "Number of months for momentum calculation",
        "default": 12,
        "min": 3,
        "max": 24,
        "step": 1,
    },
    "rebalance_freq": {
        "type": "select",
        "label": "Rebalance Frequency",
        "description": "How often to rebalance the portfolio",
        "default": "monthly",
        "options": ["weekly", "monthly", "quarterly"],
    },
    "top_n_pct": {
        "type": "range",
        "label": "Top N Percentile (%)",
        "description": "Select stocks from the top N% of momentum scores",
        "default": 20,
        "min": 5,
        "max": 50,
        "step": 5,
    },
}

INCOME_PARAMS: dict = {
    "div_yield_min": {
        "type": "range",
        "label": "Min Dividend Yield (%)",
        "description": "Minimum dividend yield for inclusion",
        "default": 3,
        "min": 1,
        "max": 15,
        "step": 0.5,
    },
    "payout_ratio_max": {
        "type": "range",
        "label": "Max Payout Ratio (%)",
        "description": "Maximum dividend payout ratio — higher values may be unsustainable",
        "default": 75,
        "min": 30,
        "max": 100,
        "step": 5,
    },
    "consecutive_years_min": {
        "type": "range",
        "label": "Min Consecutive Dividend Years",
        "description": "Minimum years of consecutive dividend payments",
        "default": 10,
        "min": 3,
        "max": 30,
        "step": 1,
    },
}

QUALITY_PARAMS: dict = {
    "roe_min": {
        "type": "range",
        "label": "Min ROE (%)",
        "description": "Minimum return on equity",
        "default": 20,
        "min": 10,
        "max": 50,
        "step": 1,
    },
    "debt_equity_max": {
        "type": "range",
        "label": "Max Debt/Equity",
        "description": "Maximum debt-to-equity ratio",
        "default": 1,
        "min": 0,
        "max": 3,
        "step": 0.1,
    },
    "margin_min": {
        "type": "range",
        "label": "Min Operating Margin (%)",
        "description": "Minimum operating margin",
        "default": 15,
        "min": 5,
        "max": 40,
        "step": 1,
    },
}

GENERIC_PARAMS: dict = {
    "rebalance_freq": {
        "type": "select",
        "label": "Rebalance Frequency",
        "description": "How often to rebalance the portfolio",
        "default": "quarterly",
        "options": ["weekly", "monthly", "quarterly"],
    },
    "max_positions": {
        "type": "range",
        "label": "Max Positions",
        "description": "Maximum number of positions in the portfolio",
        "default": 20,
        "min": 5,
        "max": 50,
        "step": 5,
    },
    "use_stop_loss": {
        "type": "boolean",
        "label": "Enable Stop-Loss",
        "description": "Automatically exit positions that fall below a threshold",
        "default": False,
    },
}

CATEGORY_PARAMS: dict[str, dict] = {
    StrategyCategory.VALUE: VALUE_PARAMS,
    StrategyCategory.GROWTH: GROWTH_PARAMS,
    StrategyCategory.MOMENTUM: MOMENTUM_PARAMS,
    StrategyCategory.INCOME: INCOME_PARAMS,
    StrategyCategory.QUALITY: QUALITY_PARAMS,
}


def seed_strategy_parameters(db: Session) -> dict[str, int]:
    """Seed parameter definitions onto existing strategies.

    Returns a dict of ``{ "updated": N, "skipped": N }`` counts.
    """
    updated = 0
    skipped = 0

    strategies = db.query(InvestmentStrategy).filter(InvestmentStrategy.is_active.is_(True)).all()
    logger.info("Found %d active strategies", len(strategies))

    for strategy in strategies:
        # Skip strategies that already have parameters defined
        if strategy.parameters:
            skipped += 1
            continue

        cat = strategy.category
        params = CATEGORY_PARAMS.get(cat, GENERIC_PARAMS)

        strategy.parameters = params
        updated += 1
        logger.info("  ✅ %s (%s) — %d parameters", strategy.slug, cat, len(params))

    db.commit()
    return {"updated": updated, "skipped": skipped}


def main() -> None:
    db = SessionLocal()
    try:
        result = seed_strategy_parameters(db)
        logger.info(
            "Done — updated %d strategies, skipped %d (already had parameters)",
            result["updated"],
            result["skipped"],
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
