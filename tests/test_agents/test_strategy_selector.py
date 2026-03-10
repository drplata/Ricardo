"""
Tests for Strategy Selection Engine
"""

import pytest

from src.agents.strategy_selector import (
    InvestmentGoal,
    StrategyMatch,
    StrategySelectionEngine,
    UserProfile,
)
from src.database.strategy_models import StrategyCategory


class TestUserProfile:
    """Tests for UserProfile dataclass."""

    def test_user_profile_creation(self):
        profile = UserProfile(
            risk_tolerance=6,  # 1-10 scale
            investment_goal=InvestmentGoal.GROWTH,
            time_horizon_years=7,
            available_capital=100000,
            annual_income=80000,
            net_worth=200000,
            preferred_categories=[StrategyCategory.VALUE, StrategyCategory.QUALITY],
            excluded_categories=[],
            tax_sensitivity="medium",
            esg_preference=True,
            max_drawdown_tolerance=0.20,
            min_expected_return=0.08,
            max_complexity="high",
            requires_income=False,
            investment_experience="intermediate",
            active_management_ok=True,
        )

        assert profile.risk_tolerance == 6
        assert profile.available_capital == 100000
        assert profile.investment_goal == InvestmentGoal.GROWTH
        assert profile.esg_preference is True
        assert profile.time_horizon_years == 7

    def test_user_profile_minimal(self):
        """Test UserProfile with minimal required fields."""
        profile = UserProfile(
            risk_tolerance=3,
            investment_goal=InvestmentGoal.PRESERVATION,
            time_horizon_years=2,
            available_capital=50000,
        )

        # Check defaults
        assert profile.annual_income == 0
        assert profile.esg_preference is False
        assert profile.max_complexity == "high"


class TestStrategyMatch:
    """Tests for StrategyMatch dataclass."""

    def test_strategy_match_creation(self):
        match = StrategyMatch(
            strategy_id=1,
            strategy_name="Value Investing",
            category="value",
            risk_level="moderate",
            overall_score=0.85,
            component_scores={"risk_alignment": 0.90, "goal_alignment": 0.80, "time_horizon": 0.85},
            match_reasons=["Good risk alignment", "Matches growth goal"],
            warnings=[],
            expected_return=0.10,
            expected_volatility=0.15,
            expected_sharpe=0.67,
        )

        assert match.overall_score == 0.85
        assert match.strategy_name == "Value Investing"
        assert match.risk_level == "moderate"
        assert len(match.match_reasons) == 2


class TestStrategySelectionEngine:
    """Tests for StrategySelectionEngine."""

    @pytest.fixture
    def engine(self):
        return StrategySelectionEngine()

    @pytest.fixture
    def moderate_profile(self):
        return UserProfile(
            risk_tolerance=5,
            investment_goal=InvestmentGoal.GROWTH,
            time_horizon_years=7,
            available_capital=100000,
            investment_experience="intermediate",
            max_complexity="moderate",
            max_drawdown_tolerance=0.20,
            min_expected_return=0.10,
        )

    @pytest.fixture
    def conservative_profile(self):
        return UserProfile(
            risk_tolerance=2,
            investment_goal=InvestmentGoal.PRESERVATION,
            time_horizon_years=2,
            available_capital=50000,
            investment_experience="beginner",
            max_complexity="low",
            max_drawdown_tolerance=0.10,
            min_expected_return=0.05,
            requires_income=True,
        )

    def test_engine_initialization(self, engine):
        """Test engine initializes correctly."""
        assert engine is not None
        assert hasattr(engine, "WEIGHTS")
        assert "risk_alignment" in engine.WEIGHTS

    def test_weight_sum(self, engine):
        """Test that weights sum to 1.0."""
        total = sum(engine.WEIGHTS.values())
        assert abs(total - 1.0) < 0.01

    def test_market_condition_detection(self, engine):
        """Test default market condition."""
        assert engine.current_market is not None


class TestStrategySelectionIntegration:
    """Integration tests for strategy selection."""

    @pytest.fixture
    def engine(self):
        return StrategySelectionEngine()

    def test_engine_has_score_method(self, engine):
        """Test engine has score_strategy method."""
        assert hasattr(engine, "score_strategy") or hasattr(engine, "_score_strategy")

    def test_profile_creation_for_growth(self):
        """Test profile for growth investor."""
        profile = UserProfile(
            risk_tolerance=7,
            investment_goal=InvestmentGoal.GROWTH,
            time_horizon_years=10,
            available_capital=200000,
            investment_experience="advanced",
            active_management_ok=True,
        )

        assert profile.risk_tolerance == 7
        assert profile.investment_goal == InvestmentGoal.GROWTH

    def test_profile_creation_for_income(self):
        """Test profile for income-focused investor."""
        profile = UserProfile(
            risk_tolerance=3,
            investment_goal=InvestmentGoal.INCOME,
            time_horizon_years=5,
            available_capital=500000,
            requires_income=True,
            investment_experience="intermediate",
        )

        assert profile.requires_income is True
        assert profile.investment_goal == InvestmentGoal.INCOME
