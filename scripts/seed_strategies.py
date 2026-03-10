"""
Strategy Database Seeding Script

Populates the investment strategies database with the comprehensive
collection of 100+ strategies.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import re

from sqlalchemy.orm import Session

from data.strategies_seed import INVESTMENT_STRATEGIES, UNIVERSE_REGION_MAP
from src.database.connection import Base, engine, get_db_session
from src.database.strategy_models import (
    AssetClass,
    Factor,
    InvestmentStrategy,
    MarketCondition,
    RiskLevel,
    StrategyCategory,
    TimeHorizon,
    strategy_asset_classes,
    strategy_factors,
)


def create_slug(name: str) -> str:
    """Create URL-friendly slug from name."""
    slug = name.lower()
    slug = re.sub(r"[^a-z0-9\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug.strip("-")


def seed_factors(db: Session) -> dict:
    """Seed common investment factors."""
    factors_data = [
        {
            "name": "Market",
            "code": "MKT",
            "category": "risk",
            "description": "Equity market risk premium",
            "typical_premium": 0.05,
        },
        {
            "name": "Size",
            "code": "SMB",
            "category": "style",
            "description": "Small Minus Big - small cap premium",
            "typical_premium": 0.02,
        },
        {
            "name": "Value",
            "code": "HML",
            "category": "style",
            "description": "High Minus Low - value premium",
            "typical_premium": 0.03,
        },
        {
            "name": "Momentum",
            "code": "MOM",
            "category": "style",
            "description": "Up Minus Down - momentum premium",
            "typical_premium": 0.04,
        },
        {
            "name": "Profitability",
            "code": "RMW",
            "category": "style",
            "description": "Robust Minus Weak - profitability premium",
            "typical_premium": 0.025,
        },
        {
            "name": "Investment",
            "code": "CMA",
            "category": "style",
            "description": "Conservative Minus Aggressive - investment premium",
            "typical_premium": 0.02,
        },
        {
            "name": "Quality",
            "code": "QMJ",
            "category": "style",
            "description": "Quality Minus Junk premium",
            "typical_premium": 0.03,
        },
        {
            "name": "Low Volatility",
            "code": "LVOL",
            "category": "style",
            "description": "Low volatility anomaly premium",
            "typical_premium": 0.02,
        },
        {
            "name": "Carry",
            "code": "CARRY",
            "category": "macro",
            "description": "Yield differential premium",
            "typical_premium": 0.03,
        },
        {
            "name": "Trend",
            "code": "TREND",
            "category": "macro",
            "description": "Time series momentum premium",
            "typical_premium": 0.04,
        },
    ]

    factor_map = {}
    for factor_data in factors_data:
        existing = db.query(Factor).filter(Factor.code == factor_data["code"]).first()
        if not existing:
            factor = Factor(**factor_data)
            db.add(factor)
            db.flush()
            factor_map[factor_data["code"]] = factor
        else:
            factor_map[factor_data["code"]] = existing

    return factor_map


def seed_asset_classes(db: Session) -> dict:
    """Seed asset class definitions."""
    asset_classes_data = [
        {
            "name": "US Large Cap Equity",
            "code": "US_LC",
            "parent_class": "Equity",
            "typical_return": 0.10,
            "typical_volatility": 0.15,
            "liquidity_level": "high",
        },
        {
            "name": "US Small Cap Equity",
            "code": "US_SC",
            "parent_class": "Equity",
            "typical_return": 0.12,
            "typical_volatility": 0.20,
            "liquidity_level": "medium",
        },
        {
            "name": "International Developed Equity",
            "code": "INTL_DEV",
            "parent_class": "Equity",
            "typical_return": 0.08,
            "typical_volatility": 0.17,
            "liquidity_level": "high",
        },
        {
            "name": "Emerging Markets Equity",
            "code": "EM",
            "parent_class": "Equity",
            "typical_return": 0.10,
            "typical_volatility": 0.23,
            "liquidity_level": "medium",
        },
        {
            "name": "US Investment Grade Bonds",
            "code": "US_IG",
            "parent_class": "Fixed Income",
            "typical_return": 0.04,
            "typical_volatility": 0.05,
            "liquidity_level": "high",
        },
        {
            "name": "US Treasury Bonds",
            "code": "US_TSY",
            "parent_class": "Fixed Income",
            "typical_return": 0.03,
            "typical_volatility": 0.07,
            "liquidity_level": "high",
        },
        {
            "name": "High Yield Bonds",
            "code": "HY",
            "parent_class": "Fixed Income",
            "typical_return": 0.06,
            "typical_volatility": 0.10,
            "liquidity_level": "medium",
        },
        {
            "name": "Real Estate (REITs)",
            "code": "REIT",
            "parent_class": "Real Assets",
            "typical_return": 0.08,
            "typical_volatility": 0.18,
            "liquidity_level": "high",
        },
        {
            "name": "Commodities",
            "code": "CMDTY",
            "parent_class": "Real Assets",
            "typical_return": 0.04,
            "typical_volatility": 0.15,
            "liquidity_level": "high",
        },
        {
            "name": "Gold",
            "code": "GOLD",
            "parent_class": "Real Assets",
            "typical_return": 0.05,
            "typical_volatility": 0.15,
            "liquidity_level": "high",
        },
        {
            "name": "Cash/Money Market",
            "code": "CASH",
            "parent_class": "Cash",
            "typical_return": 0.02,
            "typical_volatility": 0.01,
            "liquidity_level": "high",
        },
        {
            "name": "Cryptocurrency",
            "code": "CRYPTO",
            "parent_class": "Digital Assets",
            "typical_return": 0.15,
            "typical_volatility": 0.60,
            "liquidity_level": "high",
        },
        {
            "name": "Exchange-Traded Funds (ETFs)",
            "code": "ETF",
            "parent_class": "Funds",
            "typical_return": 0.09,
            "typical_volatility": 0.14,
            "liquidity_level": "high",
        },
        {
            "name": "Preferred Stock",
            "code": "PREF_STOCK",
            "parent_class": "Equity",
            "typical_return": 0.06,
            "typical_volatility": 0.10,
            "liquidity_level": "medium",
        },
        {
            "name": "American Depositary Receipts (ADRs)",
            "code": "ADR",
            "parent_class": "Equity",
            "typical_return": 0.09,
            "typical_volatility": 0.20,
            "liquidity_level": "medium",
        },
        {
            "name": "Options & Derivatives",
            "code": "OPTIONS",
            "parent_class": "Derivatives",
            "typical_return": 0.20,
            "typical_volatility": 0.80,
            "liquidity_level": "high",
        },
    ]

    asset_class_map = {}
    for ac_data in asset_classes_data:
        existing = db.query(AssetClass).filter(AssetClass.code == ac_data["code"]).first()
        if not existing:
            asset_class = AssetClass(**ac_data)
            db.add(asset_class)
            db.flush()
            asset_class_map[ac_data["code"]] = asset_class
        else:
            asset_class_map[ac_data["code"]] = existing

    return asset_class_map


def seed_strategies(db: Session) -> int:
    """Seed all investment strategies."""
    count = 0
    updated = 0

    for strategy_data in INVESTMENT_STRATEGIES:
        # Check if strategy already exists
        existing = (
            db.query(InvestmentStrategy)
            .filter(
                InvestmentStrategy.slug
                == strategy_data.get("slug", create_slug(strategy_data["name"]))
            )
            .first()
        )

        if existing:
            # Update screening_criteria if changed (e.g. after criteria rewrite)
            new_criteria = strategy_data.get("screening_criteria")
            if new_criteria != existing.screening_criteria:
                existing.screening_criteria = new_criteria
                updated += 1
            continue

        # Prepare strategy data
        strategy_dict = {
            "name": strategy_data["name"],
            "slug": strategy_data.get("slug", create_slug(strategy_data["name"])),
            "description": strategy_data.get("description"),
            "detailed_description": strategy_data.get("detailed_description"),
            "category": strategy_data["category"],
            "sub_category": strategy_data.get("sub_category"),
            "risk_level": strategy_data["risk_level"],
            "time_horizon": strategy_data.get("time_horizon", TimeHorizon.LONG_TERM),
            "best_market_condition": strategy_data.get(
                "best_market_condition", MarketCondition.ALL_CONDITIONS
            ),
            "worst_market_condition": strategy_data.get("worst_market_condition"),
            "entry_rules": strategy_data.get("entry_rules"),
            "exit_rules": strategy_data.get("exit_rules"),
            "position_sizing_rules": strategy_data.get("position_sizing_rules"),
            "rebalancing_rules": strategy_data.get("rebalancing_rules"),
            "screening_criteria": strategy_data.get("screening_criteria"),
            "universe": strategy_data.get("universe", "sp500"),
            "sector_focus": strategy_data.get("sector_focus"),
            "sector_exclusions": strategy_data.get("sector_exclusions"),
            "expected_annual_return": strategy_data.get("expected_annual_return"),
            "expected_volatility": strategy_data.get("expected_volatility"),
            "expected_sharpe_ratio": strategy_data.get("expected_sharpe_ratio"),
            "expected_max_drawdown": strategy_data.get("expected_max_drawdown"),
            "typical_turnover": strategy_data.get("typical_turnover"),
            "rebalancing_frequency": strategy_data.get("rebalancing_frequency"),
            "minimum_capital": strategy_data.get("minimum_capital", 10000),
            "data_requirements": strategy_data.get("data_requirements"),
            "computation_complexity": strategy_data.get("computation_complexity", "medium"),
            "suitable_for_beginners": strategy_data.get("suitable_for_beginners", False),
            "requires_active_management": strategy_data.get("requires_active_management", False),
            "tax_efficient": strategy_data.get("tax_efficient", True),
            "author": strategy_data.get("author"),
            "source": strategy_data.get("source"),
            "region": strategy_data.get(
                "region",
                UNIVERSE_REGION_MAP.get(strategy_data.get("universe", "sp500"), "US"),
            ),
            "is_active": True,
            "is_verified": True,
        }

        strategy = InvestmentStrategy(**strategy_dict)
        db.add(strategy)
        count += 1

    if updated:
        db.commit()
        print(f"  Updated screening_criteria for {updated} existing strategies")

    return count


def seed_strategy_relationships(db: Session, factor_map: dict, asset_class_map: dict) -> dict:
    """
    Populate strategy_factors and strategy_asset_classes join tables.

    Maps each strategy to appropriate factors and asset classes based on
    its category, sub_category, screening_criteria, and universe.
    Idempotent — skips rows that already exist.
    """
    # --- Category → factor codes mapping ---
    category_factors: dict[str, list[tuple[str, float, str]]] = {
        # (factor_code, weight, direction)
        "value": [("HML", 1.0, "long"), ("MKT", 0.5, "long")],
        "growth": [("MOM", 0.8, "long"), ("MKT", 0.7, "long")],
        "momentum": [("MOM", 1.0, "long"), ("MKT", 0.5, "long")],
        "income": [("HML", 0.6, "long"), ("LVOL", 0.7, "long"), ("MKT", 0.3, "long")],
        "quality": [("QMJ", 1.0, "long"), ("RMW", 0.8, "long"), ("MKT", 0.5, "long")],
        "volatility": [("LVOL", 1.0, "long"), ("MKT", 0.4, "long")],
        "arbitrage": [("MKT", 0.3, "neutral")],
        "macro": [("MKT", 0.6, "long"), ("CARRY", 0.5, "long")],
        "quantitative": [
            ("MOM", 0.6, "long"),
            ("HML", 0.5, "long"),
            ("QMJ", 0.4, "long"),
        ],
        "event_driven": [("MKT", 0.5, "long")],
        "alternative": [("CARRY", 0.5, "long"), ("TREND", 0.5, "long")],
        "multi_factor": [
            ("MKT", 0.5, "long"),
            ("SMB", 0.5, "long"),
            ("HML", 0.5, "long"),
            ("MOM", 0.5, "long"),
            ("QMJ", 0.4, "long"),
            ("RMW", 0.3, "long"),
        ],
        "sector": [("MKT", 0.7, "long")],
        "thematic": [("MKT", 0.6, "long"), ("MOM", 0.4, "long")],
        "esg": [("QMJ", 0.6, "long"), ("MKT", 0.5, "long")],
    }

    # --- Category → asset class codes mapping ---
    category_asset_classes: dict[str, list[tuple[str, float]]] = {
        # (asset_class_code, allocation_weight)
        "value": [("US_LC", 0.6), ("US_SC", 0.2), ("INTL_DEV", 0.2)],
        "growth": [("US_LC", 0.7), ("US_SC", 0.2), ("EM", 0.1)],
        "momentum": [("US_LC", 0.6), ("US_SC", 0.2), ("INTL_DEV", 0.2)],
        "income": [("US_IG", 0.3), ("US_TSY", 0.2), ("US_LC", 0.3), ("REIT", 0.2)],
        "quality": [("US_LC", 0.7), ("INTL_DEV", 0.2), ("US_SC", 0.1)],
        "volatility": [("US_LC", 0.5), ("US_IG", 0.3), ("GOLD", 0.2)],
        "arbitrage": [("US_LC", 0.5), ("US_IG", 0.3), ("CASH", 0.2)],
        "macro": [
            ("US_LC", 0.3),
            ("US_TSY", 0.2),
            ("CMDTY", 0.2),
            ("GOLD", 0.1),
            ("INTL_DEV", 0.2),
        ],
        "quantitative": [("US_LC", 0.5), ("US_SC", 0.2), ("INTL_DEV", 0.2), ("EM", 0.1)],
        "event_driven": [("US_LC", 0.6), ("US_SC", 0.3), ("HY", 0.1)],
        "alternative": [
            ("CMDTY", 0.3),
            ("GOLD", 0.2),
            ("REIT", 0.2),
            ("US_LC", 0.2),
            ("CASH", 0.1),
        ],
        "multi_factor": [
            ("US_LC", 0.35),
            ("US_SC", 0.15),
            ("INTL_DEV", 0.2),
            ("EM", 0.1),
            ("US_IG", 0.1),
            ("CMDTY", 0.1),
        ],
        "sector": [("US_LC", 0.8), ("US_SC", 0.2)],
        "thematic": [("US_LC", 0.5), ("ETF", 0.3), ("EM", 0.2)],
        "esg": [("US_LC", 0.5), ("INTL_DEV", 0.3), ("US_IG", 0.2)],
    }

    strategies = db.query(InvestmentStrategy).filter(InvestmentStrategy.is_active.is_(True)).all()

    factors_created = 0
    asset_classes_created = 0

    for strat in strategies:
        cat_key = strat.category.value if strat.category else "value"

        # --- Link factors ---
        factor_defs = category_factors.get(cat_key, category_factors["value"])
        for code, weight, direction in factor_defs:
            factor = factor_map.get(code)
            if not factor:
                continue
            exists = db.execute(
                strategy_factors.select().where(
                    strategy_factors.c.strategy_id == strat.id,
                    strategy_factors.c.factor_id == factor.id,
                )
            ).first()
            if not exists:
                db.execute(
                    strategy_factors.insert().values(
                        strategy_id=strat.id,
                        factor_id=factor.id,
                        factor_weight=weight,
                        factor_direction=direction,
                    )
                )
                factors_created += 1

        # --- Link asset classes ---
        ac_defs = category_asset_classes.get(cat_key, category_asset_classes["value"])
        for code, alloc_weight in ac_defs:
            ac = asset_class_map.get(code)
            if not ac:
                continue
            exists = db.execute(
                strategy_asset_classes.select().where(
                    strategy_asset_classes.c.strategy_id == strat.id,
                    strategy_asset_classes.c.asset_class_id == ac.id,
                )
            ).first()
            if not exists:
                db.execute(
                    strategy_asset_classes.insert().values(
                        strategy_id=strat.id,
                        asset_class_id=ac.id,
                        allocation_weight=alloc_weight,
                    )
                )
                asset_classes_created += 1

    return {"factors_linked": factors_created, "asset_classes_linked": asset_classes_created}


def main():
    """Main seeding function."""
    print("=" * 60)
    print("Investment Strategy Database Seeder")
    print("=" * 60)

    # Create all tables
    print("\n1. Creating database tables...")
    Base.metadata.create_all(bind=engine)
    print("   ✓ Tables created successfully")

    # Get database session
    with get_db_session() as db:
        try:
            # Seed factors
            print("\n2. Seeding investment factors...")
            factors = seed_factors(db)
            db.flush()  # Persist factors
            print(f"   ✓ {len(factors)} factors seeded")

            # Seed asset classes
            print("\n3. Seeding asset classes...")
            asset_classes = seed_asset_classes(db)
            db.flush()  # Persist asset classes
            print(f"   ✓ {len(asset_classes)} asset classes seeded")

            # Seed strategies
            print("\n4. Seeding investment strategies...")
            strategy_count = seed_strategies(db)
            db.flush()  # Persist strategies before counting
            print(f"   ✓ {strategy_count} strategies seeded")

            # Seed strategy ↔ factor and strategy ↔ asset class relationships
            print("\n5. Seeding strategy relationships (factors & asset classes)...")
            rel_counts = seed_strategy_relationships(db, factors, asset_classes)
            db.flush()
            print(
                f"   ✓ {rel_counts['factors_linked']} factor links, "
                f"{rel_counts['asset_classes_linked']} asset class links created"
            )

            # Print summary
            print("\n" + "=" * 60)
            print("SEEDING COMPLETE")
            print("=" * 60)

            total_strategies = db.query(InvestmentStrategy).count()
            print(f"\nTotal strategies in database: {total_strategies}")

            # Print breakdown by category
            print("\nStrategies by Category:")
            for category in StrategyCategory:
                count = (
                    db.query(InvestmentStrategy)
                    .filter(InvestmentStrategy.category == category)
                    .count()
                )
                if count > 0:
                    print(f"  - {category.value.replace('_', ' ').title()}: {count}")

            # Print breakdown by risk level
            print("\nStrategies by Risk Level:")
            for risk in RiskLevel:
                count = (
                    db.query(InvestmentStrategy)
                    .filter(InvestmentStrategy.risk_level == risk)
                    .count()
                )
                if count > 0:
                    print(f"  - {risk.value.replace('_', ' ').title()}: {count}")

            # Print beginner-friendly count
            beginner_count = (
                db.query(InvestmentStrategy)
                .filter(InvestmentStrategy.suitable_for_beginners.is_(True))
                .count()
            )
            print(f"\nBeginner-friendly strategies: {beginner_count}")

        except Exception as e:
            print(f"\n❌ Error during seeding: {e}")
            raise


if __name__ == "__main__":
    main()
