"""
Deep tests for src/agents/strategy_creator – StrategyCreatorEngine methods + tool functions.

Targets the 82% uncovered code (mostly engine methods and tool functions).
All logic is pure computation — no DB or network mocks needed.
"""

from __future__ import annotations

import pytest

from src.agents.strategy_creator import (
    StrategyCreatorEngine,
    StrategyGenerationMethod,
    StrategyHypothesis,
    generate_strategy_ideas,
    suggest_strategy_improvements,
)
from src.database.strategy_models import RiskLevel, StrategyCategory

# ── generate_factor_combination_strategy ─────────────────────────────────────


class TestGenerateFactorCombination:
    """Tests for StrategyCreatorEngine.generate_factor_combination_strategy."""

    def setup_method(self):
        self.engine = StrategyCreatorEngine()

    def test_intersection_method(self):
        h = self.engine.generate_factor_combination_strategy(
            factors=["value", "momentum"],
            combination_method="intersection",
        )
        assert isinstance(h, StrategyHypothesis)
        assert "Value" in h.name and "Momentum" in h.name
        assert h.category == StrategyCategory.MULTI_FACTOR
        assert h.generation_method == StrategyGenerationMethod.FACTOR_COMBINATION
        assert h.entry_rules["method"] == "intersection"
        assert "HML" in h.entry_rules["factors"]
        assert "MOM" in h.entry_rules["factors"]
        assert h.entry_rules["factors"]["HML"]["min_percentile"] == 0.80
        assert "ALL factors" in h.entry_rules["logic"]

    def test_union_method(self):
        h = self.engine.generate_factor_combination_strategy(
            factors=["quality", "size"],
            combination_method="union",
        )
        assert h.entry_rules["method"] == "union"
        assert "at least one factor" in h.entry_rules["logic"]

    def test_weighted_method_auto_weights(self):
        h = self.engine.generate_factor_combination_strategy(
            factors=["value", "momentum", "quality"],
            combination_method="weighted",
        )
        assert h.entry_rules["method"] == "weighted"
        # Auto-weights should be 1/3 each
        for factor_data in h.entry_rules["factors"].values():
            assert abs(factor_data["weight"] - 1 / 3) < 1e-9

    def test_weighted_method_custom_weights(self):
        h = self.engine.generate_factor_combination_strategy(
            factors=["value", "momentum"],
            combination_method="weighted",
            factor_weights={"HML": 0.7, "MOM": 0.3},
        )
        assert h.entry_rules["factors"]["HML"]["weight"] == 0.7
        assert h.entry_rules["factors"]["MOM"]["weight"] == 0.3

    def test_risk_level_low_volatility(self):
        h = self.engine.generate_factor_combination_strategy(factors=["low_volatility", "quality"])
        assert h.expected_risk_level == RiskLevel.MODERATE

    def test_risk_level_momentum_plus_size(self):
        h = self.engine.generate_factor_combination_strategy(factors=["momentum", "size"])
        assert h.expected_risk_level == RiskLevel.HIGH

    def test_risk_level_default(self):
        h = self.engine.generate_factor_combination_strategy(factors=["value", "quality"])
        assert h.expected_risk_level == RiskLevel.MODERATE

    def test_too_few_factors_raises(self):
        with pytest.raises(ValueError, match="at least 2"):
            self.engine.generate_factor_combination_strategy(factors=["value"])

    def test_invalid_factors_filtered(self):
        with pytest.raises(ValueError, match="at least 2"):
            self.engine.generate_factor_combination_strategy(
                factors=["fake_factor_1", "fake_factor_2"]
            )

    def test_appended_to_generated_strategies(self):
        assert len(self.engine.generated_strategies) == 0
        self.engine.generate_factor_combination_strategy(factors=["value", "momentum"])
        assert len(self.engine.generated_strategies) == 1

    def test_exit_rules(self):
        h = self.engine.generate_factor_combination_strategy(factors=["value", "quality"])
        assert h.exit_rules["rebalance"] == "monthly"

    def test_screening_criteria_aggregates_data_reqs(self):
        h = self.engine.generate_factor_combination_strategy(factors=["value", "momentum"])
        reqs = h.screening_criteria["data_requirements"]
        assert "book_value" in reqs or "market_cap" in reqs  # from value
        assert "price_history" in reqs  # from momentum


# ── generate_anomaly_strategy ────────────────────────────────────────────────


class TestGenerateAnomalyStrategy:
    def setup_method(self):
        self.engine = StrategyCreatorEngine()

    def test_january_effect(self):
        h = self.engine.generate_anomaly_strategy("january_effect")
        assert "January Effect" in h.name
        assert h.entry_rules["timing"] == "Enter late December (last week)"
        assert h.exit_rules["stop_loss"] == "10%"

    def test_sell_in_may(self):
        h = self.engine.generate_anomaly_strategy("sell_in_may")
        assert "Sell In May" in h.name
        assert "November-April" in h.entry_rules["timing"]

    def test_post_earnings_drift(self):
        h = self.engine.generate_anomaly_strategy("post_earnings_drift")
        assert h.entry_rules["event"] == "Earnings announcement"
        assert h.category == StrategyCategory.EVENT_DRIVEN

    def test_insider_buying(self):
        h = self.engine.generate_anomaly_strategy("insider_buying")
        assert h.entry_rules["event"] == "Form 4 filing"
        assert h.category == StrategyCategory.EVENT_DRIVEN

    def test_generic_anomaly(self):
        h = self.engine.generate_anomaly_strategy("value_spread")
        assert "condition" in h.entry_rules
        assert h.category == StrategyCategory.QUANTITATIVE

    def test_unknown_anomaly_raises(self):
        with pytest.raises(ValueError, match="Unknown anomaly"):
            self.engine.generate_anomaly_strategy("fake_anomaly")

    def test_quality_enhancement(self):
        h = self.engine.generate_anomaly_strategy("january_effect", enhancement="quality")
        assert "Quality" in h.name
        assert "quality_filter" in h.entry_rules

    def test_momentum_enhancement(self):
        h = self.engine.generate_anomaly_strategy("sell_in_may", enhancement="momentum")
        assert "momentum_filter" in h.entry_rules

    def test_value_enhancement(self):
        h = self.engine.generate_anomaly_strategy("post_earnings_drift", enhancement="value")
        assert "value_filter" in h.entry_rules

    def test_appended_to_generated_strategies(self):
        self.engine.generate_anomaly_strategy("january_effect")
        assert len(self.engine.generated_strategies) == 1


# ── generate_regime_strategy ─────────────────────────────────────────────────


class TestGenerateRegimeStrategy:
    def setup_method(self):
        self.engine = StrategyCreatorEngine()

    def test_creates_hypothesis(self):
        h = self.engine.generate_regime_strategy(
            regime_indicator="vix",
            bull_strategy={"stocks": 0.8, "bonds": 0.2},
            bear_strategy={"stocks": 0.3, "bonds": 0.7},
        )
        assert "Regime Switching" in h.name
        assert "Vix" in h.name
        assert h.category == StrategyCategory.MACRO
        assert h.generation_method == StrategyGenerationMethod.REGIME_BASED
        assert h.expected_risk_level == RiskLevel.MODERATE

    def test_entry_rules_contain_both_regimes(self):
        h = self.engine.generate_regime_strategy(
            regime_indicator="trend",
            bull_strategy={"equities": 1.0},
            bear_strategy={"bonds": 1.0},
        )
        assert h.entry_rules["bull_regime"]["equities"] == 1.0
        assert h.entry_rules["bear_regime"]["bonds"] == 1.0

    def test_exit_rules(self):
        h = self.engine.generate_regime_strategy("macro", {}, {})
        assert "regime change" in h.exit_rules["regime_change"].lower()


# ── mutate_strategy_rules ────────────────────────────────────────────────────


class TestMutateStrategyRules:
    def setup_method(self):
        self.engine = StrategyCreatorEngine()
        self.base = {
            "name": "Base Strategy",
            "entry_rules": {"min_pe": 10},
            "exit_rules": {"stop_loss": "10%", "rebalance": "monthly"},
            "screening_criteria": {},
            "position_sizing": {},
            "category": StrategyCategory.QUANTITATIVE,
            "edge_source": "Value",
            "risk_level": RiskLevel.LOW,
        }

    def test_tighter_stops(self):
        h = self.engine.mutate_strategy_rules(self.base, ["tighter_stops"])
        assert h.exit_rules["stop_loss"] == "5% (was 10%)"

    def test_wider_stops(self):
        h = self.engine.mutate_strategy_rules(self.base, ["wider_stops"])
        assert h.exit_rules["stop_loss"] == "20% (was 10%)"

    def test_faster_rebalance(self):
        h = self.engine.mutate_strategy_rules(self.base, ["faster_rebalance"])
        assert h.exit_rules["rebalance"] == "weekly (was monthly)"

    def test_slower_rebalance(self):
        h = self.engine.mutate_strategy_rules(self.base, ["slower_rebalance"])
        assert h.exit_rules["rebalance"] == "quarterly (was monthly)"

    def test_add_momentum_filter(self):
        h = self.engine.mutate_strategy_rules(self.base, ["add_momentum_filter"])
        assert "momentum_filter" in h.entry_rules

    def test_add_quality_filter(self):
        h = self.engine.mutate_strategy_rules(self.base, ["add_quality_filter"])
        assert "quality_filter" in h.entry_rules

    def test_concentrate_positions(self):
        h = self.engine.mutate_strategy_rules(dict(self.base), ["concentrate_positions"])
        assert h.generation_method == StrategyGenerationMethod.RULES_MUTATION

    def test_multiple_mutations(self):
        h = self.engine.mutate_strategy_rules(self.base, ["tighter_stops", "add_momentum_filter"])
        assert h.exit_rules["stop_loss"] == "5% (was 10%)"
        assert "momentum_filter" in h.entry_rules
        assert "tighter_stops" in h.name
        assert "add_momentum_filter" in h.name

    def test_preserves_base_category(self):
        h = self.engine.mutate_strategy_rules(self.base, ["tighter_stops"])
        assert h.category == StrategyCategory.QUANTITATIVE

    def test_preserves_base_risk_level(self):
        h = self.engine.mutate_strategy_rules(self.base, ["tighter_stops"])
        assert h.expected_risk_level == RiskLevel.LOW


# ── to_strategy_dict ─────────────────────────────────────────────────────────


class TestToStrategyDict:
    def test_slug_generation(self):
        engine = StrategyCreatorEngine()
        h = engine.generate_factor_combination_strategy(factors=["value", "momentum"])
        d = engine.to_strategy_dict(h)
        assert isinstance(d["slug"], str)
        assert " " not in d["slug"]
        assert ":" not in d["slug"]
        assert d["slug"] == d["slug"].lower()

    def test_contains_required_fields(self):
        engine = StrategyCreatorEngine()
        h = engine.generate_anomaly_strategy("january_effect")
        d = engine.to_strategy_dict(h)
        assert "name" in d
        assert "description" in d
        assert "category" in d
        assert "risk_level" in d
        assert "entry_rules" in d
        assert "exit_rules" in d
        assert d["is_verified"] is False
        assert d["author"] == "Strategy Creator Agent"

    def test_ml_discovered_high_complexity(self):
        engine = StrategyCreatorEngine()
        h = StrategyHypothesis(
            name="ML Strategy",
            description="test",
            category=StrategyCategory.QUANTITATIVE,
            generation_method=StrategyGenerationMethod.ML_DISCOVERED,
            entry_rules={},
            exit_rules={},
            screening_criteria={},
            position_sizing={},
            expected_edge_source="ML patterns",
            expected_risk_level=RiskLevel.HIGH,
            expected_capacity="small",
            rationale="test",
        )
        d = engine.to_strategy_dict(h)
        assert d["computation_complexity"] == "high"

    def test_non_ml_medium_complexity(self):
        engine = StrategyCreatorEngine()
        h = engine.generate_factor_combination_strategy(factors=["value", "quality"])
        d = engine.to_strategy_dict(h)
        assert d["computation_complexity"] == "medium"


# ── suggest_strategy_improvements (tool function) ────────────────────────────


class TestSuggestImprovements:
    def test_very_low_sharpe(self):
        result = suggest_strategy_improvements.forward(
            strategy_name="Test", current_sharpe=0.2, current_drawdown=0.15
        )
        assert "Critical" in result
        assert "quality factor" in result.lower()

    def test_moderate_sharpe(self):
        result = suggest_strategy_improvements.forward(
            strategy_name="Test", current_sharpe=0.4, current_drawdown=0.15
        )
        assert "Moderate Sharpe" in result

    def test_high_drawdown(self):
        result = suggest_strategy_improvements.forward(
            strategy_name="Test", current_sharpe=0.8, current_drawdown=0.35
        )
        assert "High drawdown" in result
        assert "volatility targeting" in result.lower()

    def test_moderate_drawdown(self):
        result = suggest_strategy_improvements.forward(
            strategy_name="Test", current_sharpe=0.8, current_drawdown=0.25
        )
        assert "Moderate drawdown" in result

    def test_always_includes_general(self):
        result = suggest_strategy_improvements.forward(
            strategy_name="Test", current_sharpe=1.5, current_drawdown=0.10
        )
        assert "General Improvements" in result
        assert "transaction costs" in result.lower()


# ── generate_strategy_ideas (tool function) ──────────────────────────────────


class TestGenerateStrategyIdeas:
    def test_bullish_aggressive(self):
        result = generate_strategy_ideas.forward(
            market_outlook="bullish", risk_appetite="aggressive"
        )
        assert "Momentum + Small Cap" in result or "Leveraged" in result

    def test_bullish_conservative(self):
        result = generate_strategy_ideas.forward(market_outlook="bullish", risk_appetite="moderate")
        assert "Quality" in result

    def test_bearish(self):
        result = generate_strategy_ideas.forward(
            market_outlook="bearish", risk_appetite="conservative"
        )
        assert "Low Volatility" in result or "Defensive" in result

    def test_uncertain(self):
        result = generate_strategy_ideas.forward(
            market_outlook="uncertain", risk_appetite="moderate"
        )
        assert "Multi-Factor" in result or "Risk Parity" in result

    def test_income_focus(self):
        result = generate_strategy_ideas.forward(
            market_outlook="bullish", risk_appetite="moderate", focus_area="income"
        )
        assert "Income" in result
        assert "dividend" in result.lower()

    def test_growth_focus(self):
        result = generate_strategy_ideas.forward(
            market_outlook="bullish", risk_appetite="moderate", focus_area="growth"
        )
        assert "Growth" in result
