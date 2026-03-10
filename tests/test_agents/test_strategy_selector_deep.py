"""Tests for src/agents/strategy_selector – StrategySelectionEngine, UserProfile, etc."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.agents.strategy_selector import (
    InvestmentGoal,
    StrategyMatch,
    StrategySelectionEngine,
    UserProfile,
)

try:
    from src.agents.strategy_selector import (
        MarketCondition,  # noqa: F401
        RiskLevel,
        StrategyCategory,
        TimeHorizon,
    )

    HAS_ENUMS = True
except ImportError:
    HAS_ENUMS = False


class TestInvestmentGoal:
    def test_members(self):
        assert InvestmentGoal.GROWTH is not None
        assert InvestmentGoal.INCOME is not None
        assert InvestmentGoal.BALANCED is not None

    def test_count(self):
        assert len(list(InvestmentGoal)) >= 4


class TestEnums:
    @pytest.mark.skipif(not HAS_ENUMS, reason="No extra enums")
    def test_strategy_category(self):
        members = list(StrategyCategory)
        assert len(members) >= 3

    @pytest.mark.skipif(not HAS_ENUMS, reason="No extra enums")
    def test_risk_level(self):
        members = list(RiskLevel)
        assert len(members) >= 3

    @pytest.mark.skipif(not HAS_ENUMS, reason="No extra enums")
    def test_time_horizon(self):
        members = list(TimeHorizon)
        assert len(members) >= 2


class TestUserProfile:
    def test_creation(self):
        p = UserProfile(
            risk_tolerance=5,
            investment_goal=InvestmentGoal.GROWTH,
            time_horizon_years=10,
            available_capital=50000.0,
        )
        assert p.risk_tolerance == 5

    def test_all_fields(self):
        p = UserProfile(
            risk_tolerance=3,
            investment_goal=InvestmentGoal.INCOME,
            time_horizon_years=5,
            available_capital=10000.0,
            annual_income=80000.0,
            net_worth=200000.0,
            tax_sensitivity=True,
            esg_preference=True,
        )
        assert p.tax_sensitivity is True
        assert p.esg_preference is True


class TestStrategyMatch:
    def test_creation(self):
        m = StrategyMatch(
            strategy_id="s1",
            strategy_name="Growth",
            category="growth",
            risk_level="high",
            overall_score=85.0,
            component_scores={"risk": 90, "goal": 80},
            match_reasons=["Good fit"],
            warnings=[],
            expected_return=0.12,
            expected_volatility=0.20,
            expected_sharpe=0.6,
        )
        assert m.overall_score == 85.0
        assert m.strategy_name == "Growth"


class TestSelectionEngine:
    def test_init(self):
        engine = StrategySelectionEngine()
        assert engine is not None

    def test_init_with_db(self):
        engine = StrategySelectionEngine(db_session=MagicMock())
        assert engine is not None

    def test_weights(self):
        engine = StrategySelectionEngine()
        if hasattr(engine, "weights"):
            assert isinstance(engine.weights, dict)
            total = sum(engine.weights.values())
            assert abs(total - 1.0) < 0.05

    def test_select_empty(self):
        engine = StrategySelectionEngine()
        profile = UserProfile(
            risk_tolerance=5,
            investment_goal=InvestmentGoal.BALANCED,
            time_horizon_years=10,
            available_capital=50000.0,
        )
        result = engine.select_strategies(profile, strategies=[])
        assert isinstance(result, list)
        assert len(result) == 0

    def test_explain_selection(self):
        engine = StrategySelectionEngine()
        m = StrategyMatch(
            strategy_id="s1",
            strategy_name="Growth",
            category="growth",
            risk_level="high",
            overall_score=85.0,
            component_scores={"risk": 90},
            match_reasons=["Good"],
            warnings=[],
            expected_return=0.12,
            expected_volatility=0.20,
            expected_sharpe=0.6,
        )
        explanation = engine.explain_selection(m)
        assert isinstance(explanation, str)
        assert len(explanation) > 0
