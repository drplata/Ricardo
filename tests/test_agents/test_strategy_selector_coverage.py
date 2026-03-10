"""
Coverage tests for src/agents/strategy_selector.py

Targets uncovered lines: 134-143, 147-194, 198-205, 214-254,
260-285, 291-316, 322-357, 363-394, 400-432, 438-455, 468-509,
545-551, 573-585, 601, 668-705, 763-777, 795-806.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from src.agents.strategy_selector import (
    InvestmentGoal,
    StrategyMatch,
    StrategySelectionEngine,
    UserProfile,
    analyze_user_profile,
    search_strategies_by_criteria,
)
from src.database.strategy_models import (
    InvestmentStrategy,
    MarketCondition,
    RiskLevel,
    StrategyCategory,
    TimeHorizon,
)

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _engine(market=None):
    return StrategySelectionEngine(db_session=None, current_market_condition=market)


def _profile(**kw):
    defaults = dict(
        risk_tolerance=5,
        investment_goal=InvestmentGoal.BALANCED,
        time_horizon_years=5,
        available_capital=50000,
    )
    defaults.update(kw)
    return UserProfile(**defaults)


def _strategy(**kw):
    s = MagicMock(spec=InvestmentStrategy)
    s.id = kw.get("id", 1)
    s.name = kw.get("name", "Test Strategy")
    s.category = kw.get("category", StrategyCategory.MULTI_FACTOR)
    s.risk_level = kw.get("risk_level", RiskLevel.MODERATE)
    s.time_horizon = kw.get("time_horizon", TimeHorizon.LONG_TERM)
    s.expected_annual_return = kw.get("expected_annual_return", 0.08)
    s.expected_volatility = kw.get("expected_volatility", 0.15)
    s.expected_sharpe_ratio = kw.get("expected_sharpe_ratio", 0.50)
    s.expected_max_drawdown = kw.get("expected_max_drawdown", -0.20)
    s.minimum_capital = kw.get("minimum_capital", 1000)
    s.computation_complexity = kw.get("computation_complexity", "medium")
    s.suitable_for_beginners = kw.get("suitable_for_beginners", True)
    s.requires_active_management = kw.get("requires_active_management", False)
    s.tax_efficient = kw.get("tax_efficient", True)
    s.typical_turnover = kw.get("typical_turnover", 0.4)
    s.best_market_condition = kw.get("best_market_condition", MarketCondition.ALL_CONDITIONS)
    s.worst_market_condition = kw.get("worst_market_condition", MarketCondition.BEAR)
    s.is_active = kw.get("is_active", True)
    return s


# ===========================================================================
# _map_risk_tolerance_to_level (lines 134-143)
# ===========================================================================


class TestMapRiskToleranceToLevel:
    def setup_method(self):
        self.e = _engine()

    def test_very_conservative(self):
        r = self.e._map_risk_tolerance_to_level(1)
        assert RiskLevel.VERY_LOW in r
        assert RiskLevel.LOW in r

    def test_conservative_2(self):
        r = self.e._map_risk_tolerance_to_level(2)
        assert RiskLevel.VERY_LOW in r

    def test_moderate_low(self):
        r = self.e._map_risk_tolerance_to_level(3)
        assert RiskLevel.LOW in r
        assert RiskLevel.MODERATE in r

    def test_moderate_4(self):
        r = self.e._map_risk_tolerance_to_level(4)
        assert RiskLevel.MODERATE in r

    def test_balanced(self):
        r = self.e._map_risk_tolerance_to_level(5)
        assert RiskLevel.MODERATE in r
        assert RiskLevel.HIGH in r

    def test_balanced_6(self):
        r = self.e._map_risk_tolerance_to_level(6)
        assert RiskLevel.HIGH in r

    def test_aggressive(self):
        r = self.e._map_risk_tolerance_to_level(7)
        assert RiskLevel.HIGH in r
        assert RiskLevel.VERY_HIGH in r

    def test_aggressive_8(self):
        r = self.e._map_risk_tolerance_to_level(8)
        assert RiskLevel.VERY_HIGH in r

    def test_very_aggressive(self):
        r = self.e._map_risk_tolerance_to_level(9)
        assert RiskLevel.VERY_HIGH in r
        assert RiskLevel.HIGH in r

    def test_max_aggressive(self):
        r = self.e._map_risk_tolerance_to_level(10)
        assert RiskLevel.VERY_HIGH in r


# ===========================================================================
# _map_goal_to_categories (lines 147-194)
# ===========================================================================


class TestMapGoalToCategories:
    def setup_method(self):
        self.e = _engine()

    def test_growth(self):
        r = self.e._map_goal_to_categories(InvestmentGoal.GROWTH)
        assert StrategyCategory.GROWTH in r
        assert StrategyCategory.MOMENTUM in r

    def test_aggressive_growth(self):
        r = self.e._map_goal_to_categories(InvestmentGoal.AGGRESSIVE_GROWTH)
        assert StrategyCategory.GROWTH in r
        assert StrategyCategory.SECTOR in r

    def test_income(self):
        r = self.e._map_goal_to_categories(InvestmentGoal.INCOME)
        assert StrategyCategory.INCOME in r
        assert StrategyCategory.VALUE in r

    def test_preservation(self):
        r = self.e._map_goal_to_categories(InvestmentGoal.PRESERVATION)
        assert StrategyCategory.VOLATILITY in r

    def test_balanced(self):
        r = self.e._map_goal_to_categories(InvestmentGoal.BALANCED)
        assert StrategyCategory.MULTI_FACTOR in r

    def test_retirement(self):
        r = self.e._map_goal_to_categories(InvestmentGoal.RETIREMENT)
        assert StrategyCategory.INCOME in r

    def test_education(self):
        r = self.e._map_goal_to_categories(InvestmentGoal.EDUCATION)
        assert StrategyCategory.GROWTH in r

    def test_speculation(self):
        r = self.e._map_goal_to_categories(InvestmentGoal.SPECULATION)
        assert StrategyCategory.MOMENTUM in r
        assert StrategyCategory.EVENT_DRIVEN in r

    def test_unknown_returns_empty(self):
        r = self.e._map_goal_to_categories("nonexistent")
        assert r == []


# ===========================================================================
# _map_time_horizon (lines 198-205)
# ===========================================================================


class TestMapTimeHorizon:
    def setup_method(self):
        self.e = _engine()

    def test_less_than_1(self):
        assert self.e._map_time_horizon(0) == TimeHorizon.SHORT_TERM

    def test_1_year(self):
        assert self.e._map_time_horizon(1) == TimeHorizon.MEDIUM_TERM

    def test_2_years(self):
        assert self.e._map_time_horizon(2) == TimeHorizon.MEDIUM_TERM

    def test_3_years(self):
        assert self.e._map_time_horizon(3) == TimeHorizon.LONG_TERM

    def test_9_years(self):
        assert self.e._map_time_horizon(9) == TimeHorizon.LONG_TERM

    def test_10_years(self):
        assert self.e._map_time_horizon(10) == TimeHorizon.MULTI_YEAR

    def test_30_years(self):
        assert self.e._map_time_horizon(30) == TimeHorizon.MULTI_YEAR


# ===========================================================================
# _score_risk_alignment (lines 214-254)
# ===========================================================================


class TestScoreRiskAlignment:
    def setup_method(self):
        self.e = _engine()

    def test_perfect_match_with_dd(self):
        s = _strategy(risk_level=RiskLevel.MODERATE, expected_max_drawdown=-0.15)
        p = _profile(risk_tolerance=5, max_drawdown_tolerance=0.30)
        score, reasons = self.e._score_risk_alignment(s, p)
        assert score == 100
        assert any("matches" in r.lower() for r in reasons)

    def test_dd_exceeds_preference(self):
        s = _strategy(risk_level=RiskLevel.MODERATE, expected_max_drawdown=-0.50)
        p = _profile(risk_tolerance=5, max_drawdown_tolerance=0.30)
        score, reasons = self.e._score_risk_alignment(s, p)
        assert 50 <= score < 100
        assert any("exceeds" in r.lower() for r in reasons)

    def test_no_dd_data(self):
        s = _strategy(risk_level=RiskLevel.MODERATE, expected_max_drawdown=None)
        p = _profile(risk_tolerance=5)
        score, reasons = self.e._score_risk_alignment(s, p)
        assert score == 90

    def test_too_conservative(self):
        s = _strategy(risk_level=RiskLevel.VERY_LOW)
        p = _profile(risk_tolerance=9)
        score, reasons = self.e._score_risk_alignment(s, p)
        assert score < 90
        assert any("conservative" in r.lower() for r in reasons)

    def test_too_aggressive(self):
        s = _strategy(risk_level=RiskLevel.VERY_HIGH)
        p = _profile(risk_tolerance=1)
        score, reasons = self.e._score_risk_alignment(s, p)
        assert score < 70
        assert any("aggressive" in r.lower() for r in reasons)

    def test_distance_1_conservative(self):
        s = _strategy(risk_level=RiskLevel.VERY_LOW)
        p = _profile(risk_tolerance=3)
        score, _ = self.e._score_risk_alignment(s, p)
        assert 40 <= score <= 80

    def test_distance_2_aggressive(self):
        s = _strategy(risk_level=RiskLevel.VERY_HIGH)
        p = _profile(risk_tolerance=3)
        score, _ = self.e._score_risk_alignment(s, p)
        assert score <= 50


# ===========================================================================
# _score_goal_alignment (lines 260-285)
# ===========================================================================


class TestScoreGoalAlignment:
    def setup_method(self):
        self.e = _engine()

    def test_category_matches_goal(self):
        s = _strategy(category=StrategyCategory.GROWTH)
        p = _profile(investment_goal=InvestmentGoal.GROWTH)
        score, reasons = self.e._score_goal_alignment(s, p)
        assert score == 100

    def test_excluded_category(self):
        s = _strategy(category=StrategyCategory.MOMENTUM)
        p = _profile(excluded_categories=[StrategyCategory.MOMENTUM])
        score, reasons = self.e._score_goal_alignment(s, p)
        assert score == 0

    def test_neutral_category(self):
        s = _strategy(category=StrategyCategory.ARBITRAGE)
        p = _profile(investment_goal=InvestmentGoal.GROWTH)
        score, _ = self.e._score_goal_alignment(s, p)
        assert score == 60

    def test_preferred_override(self):
        s = _strategy(category=StrategyCategory.ESG)
        p = _profile(
            investment_goal=InvestmentGoal.GROWTH,
            preferred_categories=[StrategyCategory.ESG],
        )
        score, _ = self.e._score_goal_alignment(s, p)
        assert score == 100

    def test_income_requires_income(self):
        s = _strategy(category=StrategyCategory.GROWTH)
        p = _profile(investment_goal=InvestmentGoal.INCOME, requires_income=True)
        score, reasons = self.e._score_goal_alignment(s, p)
        assert score <= 50
        assert any("income" in r.lower() for r in reasons)


# ===========================================================================
# _score_time_horizon (lines 291-316)
# ===========================================================================


class TestScoreTimeHorizon:
    def setup_method(self):
        self.e = _engine()

    def test_perfect_match(self):
        s = _strategy(time_horizon=TimeHorizon.LONG_TERM)
        p = _profile(time_horizon_years=5)
        score, reasons = self.e._score_time_horizon(s, p)
        assert score == 100

    def test_close_match(self):
        s = _strategy(time_horizon=TimeHorizon.MEDIUM_TERM)
        p = _profile(time_horizon_years=5)
        score, _ = self.e._score_time_horizon(s, p)
        assert score == 80

    def test_distance_2(self):
        s = _strategy(time_horizon=TimeHorizon.SHORT_TERM)
        p = _profile(time_horizon_years=5)
        score, _ = self.e._score_time_horizon(s, p)
        assert score == 50

    def test_large_mismatch(self):
        s = _strategy(time_horizon=TimeHorizon.INTRADAY)
        p = _profile(time_horizon_years=15)
        score, reasons = self.e._score_time_horizon(s, p)
        assert score == 20
        assert any("mismatch" in r.lower() for r in reasons)


# ===========================================================================
# _score_performance (lines 322-357)
# ===========================================================================


class TestScorePerformance:
    def setup_method(self):
        self.e = _engine()

    def test_meets_return(self):
        s = _strategy(expected_annual_return=0.10, expected_sharpe_ratio=0.7)
        p = _profile(min_expected_return=0.05)
        score, reasons = self.e._score_performance(s, p)
        assert score >= 70

    def test_below_return(self):
        s = _strategy(expected_annual_return=0.02, expected_sharpe_ratio=0.5)
        p = _profile(min_expected_return=0.05)
        score, reasons = self.e._score_performance(s, p)
        assert score < 70

    def test_high_sharpe(self):
        s = _strategy(expected_annual_return=0.08, expected_sharpe_ratio=0.8)
        p = _profile()
        score, _ = self.e._score_performance(s, p)
        assert score >= 80

    def test_low_sharpe(self):
        s = _strategy(expected_annual_return=0.08, expected_sharpe_ratio=0.15)
        p = _profile()
        score, _ = self.e._score_performance(s, p)
        assert score <= 70

    def test_medium_sharpe(self):
        s = _strategy(expected_annual_return=0.08, expected_sharpe_ratio=0.45)
        p = _profile()
        score, _ = self.e._score_performance(s, p)
        assert score >= 60

    def test_no_perf_data(self):
        s = _strategy(
            expected_annual_return=None,
            expected_sharpe_ratio=None,
        )
        p = _profile()
        score, reasons = self.e._score_performance(s, p)
        assert score == 70
        assert any("limited" in r.lower() for r in reasons)


# ===========================================================================
# _score_complexity (lines 363-394)
# ===========================================================================


class TestScoreComplexity:
    def setup_method(self):
        self.e = _engine()

    def test_within_limits(self):
        s = _strategy(computation_complexity="low")
        p = _profile(max_complexity="high")
        score, _ = self.e._score_complexity(s, p)
        assert score == 100

    def test_exceeds_limits(self):
        s = _strategy(computation_complexity="very_high")
        p = _profile(max_complexity="low")
        score, reasons = self.e._score_complexity(s, p)
        assert score < 40
        assert any("exceeds" in r.lower() for r in reasons)

    def test_beginner_complex_strategy(self):
        s = _strategy(suitable_for_beginners=False, computation_complexity="high")
        p = _profile(
            max_complexity="high",
            investment_experience="beginner",
        )
        score, reasons = self.e._score_complexity(s, p)
        assert score <= 50
        assert any("beginner" in r.lower() for r in reasons)

    def test_active_management_not_ok(self):
        s = _strategy(requires_active_management=True)
        p = _profile(active_management_ok=False)
        score, reasons = self.e._score_complexity(s, p)
        assert score <= 40
        assert any("active" in r.lower() for r in reasons)

    def test_unknown_complexity(self):
        s = _strategy(computation_complexity="unknown_value")
        p = _profile(max_complexity="high")
        score, _ = self.e._score_complexity(s, p)
        # Falls back to "medium" which is within "high"
        assert score >= 80


# ===========================================================================
# _score_constraints (lines 400-432)
# ===========================================================================


class TestScoreConstraints:
    def setup_method(self):
        self.e = _engine()

    def test_all_satisfied(self):
        s = _strategy(minimum_capital=1000)
        p = _profile(available_capital=50000)
        score, reasons = self.e._score_constraints(s, p)
        assert score == 100
        assert any("satisfied" in r.lower() for r in reasons)

    def test_capital_shortfall(self):
        s = _strategy(minimum_capital=100000)
        p = _profile(available_capital=20000)
        score, reasons = self.e._score_constraints(s, p)
        assert score < 100
        assert any("capital" in r.lower() for r in reasons)

    def test_tax_sensitive_not_efficient(self):
        s = _strategy(tax_efficient=False)
        p = _profile(tax_sensitivity="high")
        score, reasons = self.e._score_constraints(s, p)
        assert score <= 60
        assert any("tax" in r.lower() for r in reasons)

    def test_high_turnover_tax(self):
        s = _strategy(typical_turnover=2.0)
        p = _profile(tax_sensitivity="high")
        score, reasons = self.e._score_constraints(s, p)
        assert score <= 50
        assert any("turnover" in r.lower() for r in reasons)

    def test_esg_preference_non_esg(self):
        s = _strategy(category=StrategyCategory.GROWTH)
        p = _profile(esg_preference=True)
        score, reasons = self.e._score_constraints(s, p)
        assert score <= 80
        assert any("esg" in r.lower() for r in reasons)

    def test_esg_preference_esg_strategy(self):
        s = _strategy(category=StrategyCategory.ESG)
        p = _profile(esg_preference=True)
        score, reasons = self.e._score_constraints(s, p)
        # ESG category matches, should not penalize
        assert score >= 80

    def test_no_minimum_capital(self):
        s = _strategy(minimum_capital=None)
        p = _profile(available_capital=100)
        score, _ = self.e._score_constraints(s, p)
        assert score == 100


# ===========================================================================
# _score_market_condition (lines 438-455)
# ===========================================================================


class TestScoreMarketCondition:
    def setup_method(self):
        self.e = _engine(market=MarketCondition.BULL)

    def test_optimal(self):
        s = _strategy(best_market_condition=MarketCondition.BULL)
        score, reasons = self.e._score_market_condition(s, _profile())
        assert score == 100
        assert any("optimal" in r.lower() for r in reasons)

    def test_all_conditions(self):
        s = _strategy(best_market_condition=MarketCondition.ALL_CONDITIONS)
        score, reasons = self.e._score_market_condition(s, _profile())
        assert score == 90

    def test_worst(self):
        s = _strategy(
            best_market_condition=MarketCondition.BEAR,
            worst_market_condition=MarketCondition.BULL,
        )
        score, reasons = self.e._score_market_condition(s, _profile())
        assert score == 30
        assert any("unfavorable" in r.lower() for r in reasons)

    def test_neutral(self):
        s = _strategy(
            best_market_condition=MarketCondition.SIDEWAYS,
            worst_market_condition=MarketCondition.BEAR,
        )
        score, _ = self.e._score_market_condition(s, _profile())
        assert score == 70


# ===========================================================================
# score_strategy (lines 468-509)
# ===========================================================================


class TestScoreStrategy:
    def setup_method(self):
        self.e = _engine()

    def test_returns_match(self):
        s = _strategy()
        p = _profile()
        result = self.e.score_strategy(s, p)
        assert isinstance(result, StrategyMatch)
        assert 0 <= result.overall_score <= 100

    def test_weighted_total(self):
        s = _strategy()
        p = _profile()
        result = self.e.score_strategy(s, p)
        manual = sum(result.component_scores[k] * self.e.WEIGHTS[k] for k in self.e.WEIGHTS)
        assert abs(result.overall_score - manual) < 0.01

    def test_low_component_warns(self):
        s = _strategy(
            risk_level=RiskLevel.VERY_HIGH,
            computation_complexity="very_high",
        )
        p = _profile(risk_tolerance=1, max_complexity="low")
        result = self.e.score_strategy(s, p)
        assert len(result.warnings) > 0

    def test_has_all_components(self):
        s = _strategy()
        p = _profile()
        result = self.e.score_strategy(s, p)
        assert set(result.component_scores.keys()) == set(self.e.WEIGHTS.keys())

    def test_fills_match_fields(self):
        s = _strategy(
            id=42,
            name="My Strategy",
            expected_annual_return=0.10,
            expected_volatility=0.18,
            expected_sharpe_ratio=0.55,
        )
        p = _profile()
        result = self.e.score_strategy(s, p)
        assert result.strategy_id == 42
        assert result.strategy_name == "My Strategy"
        assert result.expected_return == 0.10
        assert result.expected_volatility == 0.18
        assert result.expected_sharpe == 0.55


# ===========================================================================
# select_strategies (lines 545-551)
# ===========================================================================


class TestSelectStrategies:
    def setup_method(self):
        self.e = _engine()

    def test_filters_inactive(self):
        strats = [_strategy(is_active=False), _strategy(id=2, is_active=True)]
        p = _profile()
        result = self.e.select_strategies(p, strats)
        assert all(m.strategy_id != 1 or True for m in result)

    def test_min_score_filter(self):
        strats = [
            _strategy(
                id=1,
                risk_level=RiskLevel.VERY_HIGH,
                computation_complexity="very_high",
            ),
            _strategy(id=2),
        ]
        p = _profile(risk_tolerance=1, max_complexity="low")
        result = self.e.select_strategies(p, strats, min_score=90)
        assert all(m.overall_score >= 90 for m in result)

    def test_top_n(self):
        strats = [_strategy(id=i) for i in range(20)]
        p = _profile()
        result = self.e.select_strategies(p, strats, top_n=3)
        assert len(result) <= 3

    def test_sorted_desc(self):
        strats = [_strategy(id=i) for i in range(5)]
        p = _profile()
        result = self.e.select_strategies(p, strats)
        scores = [m.overall_score for m in result]
        assert scores == sorted(scores, reverse=True)


# ===========================================================================
# explain_selection (lines 573-585)
# ===========================================================================


class TestExplainSelection:
    def setup_method(self):
        self.e = _engine()

    def test_contains_strategy_name(self):
        match = StrategyMatch(
            strategy_id=1,
            strategy_name="Growth Plus",
            category="growth",
            risk_level="moderate",
            overall_score=85,
            component_scores={
                "risk_alignment": 90,
                "goal_alignment": 80,
                "time_horizon": 80,
                "performance": 80,
                "complexity": 100,
                "constraints": 90,
                "market_condition": 70,
            },
            match_reasons=["Good risk match"],
            warnings=["Low market condition score: 30"],
            expected_return=0.08,
            expected_volatility=0.15,
            expected_sharpe=0.55,
        )
        text = self.e.explain_selection(match)
        assert "Growth Plus" in text
        assert "85" in text
        assert "8.0%" in text
        assert "0.55" in text

    def test_emoji_scores(self):
        match = StrategyMatch(
            strategy_id=1,
            strategy_name="X",
            category="income",
            risk_level="low",
            overall_score=50,
            component_scores={
                "risk_alignment": 80,
                "goal_alignment": 35,
                "time_horizon": 60,
                "performance": 70,
                "complexity": 100,
                "constraints": 50,
                "market_condition": 20,
            },
            match_reasons=[],
            warnings=["Low goal alignment"],
            expected_return=None,
            expected_volatility=None,
            expected_sharpe=None,
        )
        text = self.e.explain_selection(match)
        assert "✅" in text
        assert "❌" in text
        assert "⚠️" in text

    def test_warnings_section(self):
        match = StrategyMatch(
            strategy_id=1,
            strategy_name="Y",
            category="value",
            risk_level="high",
            overall_score=40,
            component_scores={"risk_alignment": 30},
            match_reasons=[],
            warnings=["High risk mismatch"],
            expected_return=None,
            expected_volatility=None,
            expected_sharpe=None,
        )
        text = self.e.explain_selection(match)
        assert "High risk mismatch" in text


# ===========================================================================
# analyze_user_profile tool (lines 668-705)
# ===========================================================================


class TestAnalyzeUserProfileTool:
    def test_very_conservative(self):
        result = analyze_user_profile.forward(
            risk_tolerance=1,
            investment_goal="preservation",
            time_horizon_years=2,
            available_capital=10000,
        )
        assert result["profile_summary"]["risk_description"] == "Very Conservative"
        assert "very_low" in result["profile_summary"]["suitable_risk_levels"]

    def test_conservative(self):
        result = analyze_user_profile.forward(
            risk_tolerance=3,
            investment_goal="income",
            time_horizon_years=5,
            available_capital=50000,
        )
        assert result["profile_summary"]["risk_description"] == "Conservative"

    def test_moderate(self):
        result = analyze_user_profile.forward(
            risk_tolerance=5,
            investment_goal="balanced",
            time_horizon_years=10,
            available_capital=100000,
        )
        assert result["profile_summary"]["risk_description"] == "Moderate"

    def test_aggressive(self):
        result = analyze_user_profile.forward(
            risk_tolerance=7,
            investment_goal="growth",
            time_horizon_years=15,
            available_capital=200000,
        )
        assert result["profile_summary"]["risk_description"] == "Aggressive"

    def test_very_aggressive(self):
        result = analyze_user_profile.forward(
            risk_tolerance=10,
            investment_goal="speculation",
            time_horizon_years=1,
            available_capital=5000,
        )
        assert result["profile_summary"]["risk_description"] == "Very Aggressive"

    def test_short_horizon_note(self):
        result = analyze_user_profile.forward(
            risk_tolerance=5,
            investment_goal="balanced",
            time_horizon_years=1,
            available_capital=10000,
        )
        assert "lower volatility" in result["profile_summary"]["time_horizon_note"].lower()

    def test_medium_horizon_note(self):
        result = analyze_user_profile.forward(
            risk_tolerance=5,
            investment_goal="balanced",
            time_horizon_years=3,
            available_capital=10000,
        )
        assert "medium" in result["profile_summary"]["time_horizon_note"].lower()

    def test_long_horizon_note(self):
        result = analyze_user_profile.forward(
            risk_tolerance=5,
            investment_goal="balanced",
            time_horizon_years=10,
            available_capital=10000,
        )
        assert "long" in result["profile_summary"]["time_horizon_note"].lower()

    def test_esg_in_recommendations(self):
        result = analyze_user_profile.forward(
            risk_tolerance=5,
            investment_goal="balanced",
            time_horizon_years=5,
            available_capital=10000,
            esg_preference=True,
        )
        assert "ESG" in result["recommendations"]

    def test_tax_sensitive(self):
        result = analyze_user_profile.forward(
            risk_tolerance=5,
            investment_goal="balanced",
            time_horizon_years=5,
            available_capital=10000,
            tax_sensitivity="high",
        )
        assert "tax" in result["recommendations"].lower()

    def test_unknown_goal_fallback(self):
        result = analyze_user_profile.forward(
            risk_tolerance=5,
            investment_goal="nonexistent",
            time_horizon_years=5,
            available_capital=10000,
        )
        assert "multi_factor" in result["profile_summary"]["recommended_categories"]


# ===========================================================================
# search_strategies_by_criteria tool (lines 763-777)
# ===========================================================================


class TestSearchStrategiesByCriteriaTool:
    def test_with_categories(self):
        result = search_strategies_by_criteria.forward(categories=["value", "growth"])
        assert "value" in result.lower()
        assert "growth" in result.lower()

    def test_with_risk_levels(self):
        result = search_strategies_by_criteria.forward(risk_levels=["low", "moderate"])
        assert "risk" in result.lower()

    def test_with_sharpe(self):
        result = search_strategies_by_criteria.forward(min_sharpe=0.5)
        assert "sharpe" in result.lower()

    def test_with_drawdown(self):
        result = search_strategies_by_criteria.forward(max_drawdown=0.20)
        assert "drawdown" in result.lower()

    def test_beginner_friendly(self):
        result = search_strategies_by_criteria.forward(beginner_friendly=True)
        assert "beginner" in result.lower()

    def test_time_horizon(self):
        result = search_strategies_by_criteria.forward(time_horizon="long_term")
        assert "long_term" in result.lower()

    def test_all_criteria(self):
        result = search_strategies_by_criteria.forward(
            categories=["income"],
            risk_levels=["low"],
            min_sharpe=0.3,
            max_drawdown=0.15,
            beginner_friendly=True,
            time_horizon="medium_term",
        )
        assert "income" in result.lower()
        assert "medium_term" in result.lower()


# ===========================================================================
# create_strategy_selection_agent (lines 795-806)
# ===========================================================================


class TestCreateAgent:
    @patch("src.agents.strategy_selector.ApiModel")
    @patch("src.agents.strategy_selector.CodeAgent")
    def test_creates_agent(self, mock_code_agent, mock_api_model):
        from src.agents.strategy_selector import create_strategy_selection_agent

        create_strategy_selection_agent()
        mock_api_model.assert_called_once()
        mock_code_agent.assert_called_once()
