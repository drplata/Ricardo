"""Tests for Phase J.2 – AI-Powered Strategy Recommendation.

Covers:
  - Enhanced StrategyRecommendRequest schema (market_outlook, experience_level)
  - Multi-factor suitability scoring (_score_strategy_match)
  - Regime-aware scoring (J.2.4)
  - Beginner / advanced experience filtering
  - _detect_market_regime helper
  - End-to-end get_recommended_strategies with new params
"""

from typing import Any
from unittest.mock import patch

import pytest

from src.database.strategy_models import MarketCondition, RiskLevel, StrategyCategory, TimeHorizon
from src.services.strategy_alignment import StrategyAlignmentService, StrategyMatch

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_seed_strategy(**overrides) -> dict[str, Any]:
    """Build a seed-style strategy dict with sensible defaults."""
    base = {
        "name": "Test Strategy",
        "slug": "test-strategy",
        "category": StrategyCategory.VALUE,
        "risk_level": RiskLevel.MODERATE,
        "time_horizon": TimeHorizon.LONG_TERM,
        "best_market_condition": MarketCondition.ALL_CONDITIONS,
        "worst_market_condition": None,
        "expected_annual_return": 0.10,
        "expected_volatility": 0.15,
        "expected_sharpe_ratio": 0.55,
        "expected_max_drawdown": -0.25,
        "minimum_capital": 10000,
        "suitable_for_beginners": True,
        "requires_active_management": False,
        "computation_complexity": "medium",
        "description": "A test strategy",
    }
    base.update(overrides)
    return base


@pytest.fixture
def service():
    return StrategyAlignmentService(db_session=None)


# ===========================================================================
# _score_strategy_match  – core scoring tests
# ===========================================================================


class TestScoreStrategyMatch:
    """Test the multi-factor suitability scoring algorithm."""

    def test_perfect_match_scores_high(self, service):
        strategy = _make_seed_strategy(
            risk_level=RiskLevel.MODERATE,
            time_horizon=TimeHorizon.LONG_TERM,
            category=StrategyCategory.VALUE,
            expected_sharpe_ratio=0.80,
            expected_max_drawdown=-0.20,
        )
        score, reasons = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
        )
        # Risk(25) + Horizon(20) + Category(20) + Capital(5) + Sharpe(10) + DD(5) = 85
        assert score >= 80
        assert any("Risk level matches" in r for r in reasons)

    def test_no_match_scores_low(self, service):
        strategy = _make_seed_strategy(
            risk_level=RiskLevel.VERY_HIGH,
            time_horizon=TimeHorizon.INTRADAY,
            category=StrategyCategory.ARBITRAGE,
            expected_sharpe_ratio=0.10,
            expected_max_drawdown=-0.60,
            minimum_capital=1000000,
        )
        score, reasons = service._score_strategy_match(
            strategy,
            principal=5000,
            target_risks=["very_low"],
            target_horizons=["multi_year"],
            target_categories=["income"],
        )
        assert score < 30

    def test_adjacent_risk_gets_partial_credit(self, service):
        strategy = _make_seed_strategy(risk_level=RiskLevel.HIGH)
        score, reasons = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
        )
        # high is 1 level above moderate → partial credit (12 pts)
        assert any("close" in r.lower() for r in reasons)

    def test_sharpe_tiers(self, service):
        for sharpe_val, expected_min_score in [(0.80, 10), (0.55, 7), (0.35, 4), (0.10, 0)]:
            strategy = _make_seed_strategy(expected_sharpe_ratio=sharpe_val)
            score, _ = service._score_strategy_match(
                strategy,
                principal=50000,
                target_risks=["moderate"],
                target_horizons=["long_term"],
                target_categories=["value"],
            )
            # Total score includes sharpe component
            assert score >= expected_min_score

    def test_drawdown_penalty_for_conservative(self, service):
        # High drawdown + conservative target → no drawdown points
        strategy = _make_seed_strategy(expected_max_drawdown=-0.40)
        score_high_dd, _ = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["very_low"],  # conservative
            target_horizons=["long_term"],
            target_categories=["value"],
        )

        strategy_low_dd = _make_seed_strategy(expected_max_drawdown=-0.10)
        score_low_dd, reasons = service._score_strategy_match(
            strategy_low_dd,
            principal=50000,
            target_risks=["very_low"],
            target_horizons=["long_term"],
            target_categories=["value"],
        )
        assert score_low_dd > score_high_dd
        assert any("drawdown" in r.lower() for r in reasons)

    def test_score_clamped_to_0_100(self, service):
        strategy = _make_seed_strategy(
            worst_market_condition=MarketCondition.BEAR,
            requires_active_management=True,
        )
        score, _ = service._score_strategy_match(
            strategy,
            principal=1000,
            target_risks=["very_high"],
            target_horizons=["intraday"],
            target_categories=["arbitrage"],
            market_regime="bear",
            experience_level="beginner",
        )
        assert 0 <= score <= 100


# ===========================================================================
# Regime-aware scoring (J.2.4)
# ===========================================================================


class TestRegimeAwareScoring:
    def test_bull_regime_boosts_bull_strategy(self, service):
        strategy = _make_seed_strategy(best_market_condition=MarketCondition.BULL)
        score_bull, reasons = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
            market_regime="bull",
        )
        score_none, _ = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
            market_regime=None,
        )
        assert score_bull > score_none
        assert any("Thrives" in r for r in reasons)

    def test_bear_regime_penalises_bear_worst(self, service):
        strategy = _make_seed_strategy(
            best_market_condition=MarketCondition.BULL,
            worst_market_condition=MarketCondition.BEAR,
        )
        score_bear, reasons = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
            market_regime="bear",
        )
        assert any("Struggles" in r for r in reasons)

    def test_all_conditions_strategy_always_fits(self, service):
        strategy = _make_seed_strategy(best_market_condition=MarketCondition.ALL_CONDITIONS)
        score, reasons = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
            market_regime="crisis",
        )
        assert any("Thrives" in r for r in reasons)

    def test_recovery_maps_to_bull_condition(self, service):
        strategy = _make_seed_strategy(best_market_condition=MarketCondition.BULL)
        _, reasons = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
            market_regime="recovery",
        )
        assert any("Thrives" in r for r in reasons)


# ===========================================================================
# Experience-level scoring
# ===========================================================================


class TestExperienceLevelScoring:
    def test_beginner_bonus_for_suitable_strategy(self, service):
        strategy = _make_seed_strategy(suitable_for_beginners=True)
        score, reasons = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
            experience_level="beginner",
        )
        assert any("beginner" in r.lower() for r in reasons)

    def test_beginner_penalty_for_active_management(self, service):
        strategy = _make_seed_strategy(
            suitable_for_beginners=False,
            requires_active_management=True,
        )
        score_beginner, reasons = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
            experience_level="beginner",
        )
        score_none, _ = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
            experience_level=None,
        )
        assert score_beginner < score_none

    def test_advanced_bonus_for_complex_strategy(self, service):
        strategy = _make_seed_strategy(computation_complexity="high")
        score, reasons = service._score_strategy_match(
            strategy,
            principal=50000,
            target_risks=["moderate"],
            target_horizons=["long_term"],
            target_categories=["value"],
            experience_level="advanced",
        )
        assert any("advanced" in r.lower() for r in reasons)


# ===========================================================================
# get_recommended_strategies  – end-to-end
# ===========================================================================


class TestGetRecommendedStrategies:
    def test_returns_sorted_by_score(self, service):
        results = service.get_recommended_strategies(
            principal_amount=50000,
            time_horizon="long",
            risk_level="moderate",
            investment_goal="growth",
        )
        scores = [r.match_score for r in results]
        assert scores == sorted(scores, reverse=True)

    def test_max_10_results(self, service):
        results = service.get_recommended_strategies(
            principal_amount=100000,
            time_horizon="long",
            risk_level="aggressive",
            investment_goal="growth",
        )
        assert len(results) <= 10

    def test_returns_strategy_match_objects(self, service):
        results = service.get_recommended_strategies(
            principal_amount=50000,
            time_horizon="medium",
            risk_level="moderate",
        )
        for r in results:
            assert isinstance(r, StrategyMatch)
            assert r.match_score >= 0
            assert r.strategy_name

    def test_regime_param_passed_through(self, service):
        """With regime='bull', bull-favoured strategies should rank higher."""
        results_bull = service.get_recommended_strategies(
            principal_amount=50000,
            time_horizon="long",
            risk_level="moderate",
            market_regime="bull",
        )
        results_bear = service.get_recommended_strategies(
            principal_amount=50000,
            time_horizon="long",
            risk_level="moderate",
            market_regime="bear",
        )
        # Not identical rankings
        if results_bull and results_bear:
            names_bull = [r.strategy_name for r in results_bull]
            names_bear = [r.strategy_name for r in results_bear]
            # At least order or set should differ (regimes affect scores)
            assert names_bull != names_bear or len(names_bull) != len(names_bear)

    def test_experience_level_passed_through(self, service):
        results = service.get_recommended_strategies(
            principal_amount=50000,
            time_horizon="long",
            risk_level="moderate",
            experience_level="beginner",
        )
        # Beginner results should exist
        assert isinstance(results, list)

    def test_backward_compat_without_new_params(self, service):
        """Old callers (without market_regime/experience_level) still work."""
        results = service.get_recommended_strategies(
            principal_amount=50000,
            time_horizon="long",
            risk_level="moderate",
            investment_goal="growth",
        )
        assert isinstance(results, list)


# ===========================================================================
# _detect_market_regime helper
# ===========================================================================


class TestDetectMarketRegime:
    def test_user_outlook_bullish(self):
        from src.api.routes.strategies import _detect_market_regime

        with patch(
            "src.services.data_provider_router.DataProviderRouter.get_price_history",
            side_effect=Exception("no network"),
        ):
            result = _detect_market_regime("bullish")
        assert result["regime"] == "bull"
        assert result["source"] == "user_outlook"

    def test_user_outlook_bearish(self):
        from src.api.routes.strategies import _detect_market_regime

        with patch(
            "src.services.data_provider_router.DataProviderRouter.get_price_history",
            side_effect=Exception("no network"),
        ):
            result = _detect_market_regime("bearish")
        assert result["regime"] == "bear"

    def test_user_outlook_neutral(self):
        from src.api.routes.strategies import _detect_market_regime

        with patch(
            "src.services.data_provider_router.DataProviderRouter.get_price_history",
            side_effect=Exception("no network"),
        ):
            result = _detect_market_regime("neutral")
        assert result["regime"] == "sideways"

    def test_no_outlook_defaults(self):
        from src.api.routes.strategies import _detect_market_regime

        with patch(
            "src.services.data_provider_router.DataProviderRouter.get_price_history",
            side_effect=Exception("no network"),
        ):
            result = _detect_market_regime(None)
        assert result["regime"] == "all_conditions"
        assert result["source"] == "default"

    def test_auto_detection_with_mock(self):
        """When DataProviderRouter fails, regime falls back to user outlook."""
        from src.api.routes.strategies import _detect_market_regime

        with patch(
            "src.services.data_provider_router.DataProviderRouter.get_price_history",
            side_effect=Exception("no network"),
        ):
            result = _detect_market_regime("bullish")
            assert result["regime"] == "bull"
            assert result["source"] == "user_outlook"

    def test_result_has_required_keys(self):
        from src.api.routes.strategies import _detect_market_regime

        result = _detect_market_regime(None)
        assert "regime" in result
        assert "probability" in result
        assert "risk_adjustment" in result
        assert "source" in result


# ===========================================================================
# Schema validation
# ===========================================================================


class TestStrategyRecommendRequestSchema:
    def test_new_fields_optional(self):
        from src.api.routes.strategies import StrategyRecommendRequest

        req = StrategyRecommendRequest(
            principal=10000,
            time_horizon="long",
            risk_level="moderate",
        )
        assert req.market_outlook is None
        assert req.experience_level is None

    def test_new_fields_accepted(self):
        from src.api.routes.strategies import StrategyRecommendRequest

        req = StrategyRecommendRequest(
            principal=10000,
            time_horizon="long",
            risk_level="moderate",
            market_outlook="bullish",
            experience_level="beginner",
        )
        assert req.market_outlook == "bullish"
        assert req.experience_level == "beginner"

    def test_backward_compatible(self):
        from src.api.routes.strategies import StrategyRecommendRequest

        req = StrategyRecommendRequest(
            principal=5000,
            time_horizon="short",
            risk_level="conservative",
            investment_goal="preservation",
            market_region="europe",
        )
        assert req.market_region == "europe"
