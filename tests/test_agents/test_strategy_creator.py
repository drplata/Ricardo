"""Tests for src/agents/strategy_creator – StrategyGenerationMethod, StrategyHypothesis, FactorDefinition, etc."""

from src.agents.strategy_creator import (
    FactorDefinition,
    StrategyCreatorEngine,
    StrategyGenerationMethod,
    StrategyHypothesis,
)
from src.database.strategy_models import RiskLevel, StrategyCategory

# ── Enums ────────────────────────────────────────────────────


class TestStrategyGenerationMethod:
    def test_values(self):
        assert StrategyGenerationMethod.FACTOR_COMBINATION == "factor_combination"
        assert StrategyGenerationMethod.ANOMALY_EXPLOITATION == "anomaly_exploitation"
        assert StrategyGenerationMethod.REGIME_BASED == "regime_based"
        assert StrategyGenerationMethod.ML_DISCOVERED == "ml_discovered"
        assert StrategyGenerationMethod.RULES_MUTATION == "rules_mutation"
        assert StrategyGenerationMethod.HYBRID == "hybrid"

    def test_count(self):
        assert len(StrategyGenerationMethod) == 6


# ── FactorDefinition ────────────────────────────────────────


class TestFactorDefinition:
    def test_creation(self):
        fd = FactorDefinition(
            name="Test",
            code="TST",
            calculation="Long x, short y",
            long_description="test factor",
            expected_premium=0.03,
            typical_rebalance="monthly",
            data_requirements=["price_history"],
        )
        assert fd.name == "Test"
        assert fd.code == "TST"
        assert fd.expected_premium == 0.03


# ── StrategyHypothesis ──────────────────────────────────────


class TestStrategyHypothesis:
    def test_defaults(self):
        sh = StrategyHypothesis(
            name="Test Strategy",
            description="A test",
            category=StrategyCategory.GROWTH,
            generation_method=StrategyGenerationMethod.FACTOR_COMBINATION,
            entry_rules={"pe_ratio": {"max": 20}},
            exit_rules={"stop_loss": 0.08},
            screening_criteria={"market_cap_min": 1e9},
            position_sizing={"equal_weight": True},
            expected_edge_source="Factor premium",
            expected_risk_level=RiskLevel.MODERATE,
            expected_capacity="medium",
            rationale="Based on academic research",
        )
        assert sh.is_validated is False
        assert sh.backtest_results is None
        assert sh.similar_strategies == []
        assert sh.academic_support is None

    def test_with_validation(self):
        sh = StrategyHypothesis(
            name="Validated",
            description="Done",
            category=StrategyCategory.VALUE,
            generation_method=StrategyGenerationMethod.HYBRID,
            entry_rules={},
            exit_rules={},
            screening_criteria={},
            position_sizing={},
            expected_edge_source="Value premium",
            expected_risk_level=RiskLevel.LOW,
            expected_capacity="large",
            rationale="Tested",
            is_validated=True,
            backtest_results={"sharpe": 1.5},
        )
        assert sh.is_validated is True
        assert sh.backtest_results["sharpe"] == 1.5


# ── StrategyCreatorEngine ────────────────────────────────────


class TestStrategyCreatorEngine:
    def test_factors_dict(self):
        factors = StrategyCreatorEngine.FACTORS
        assert isinstance(factors, dict)
        assert "value" in factors
        assert "momentum" in factors
        assert "quality" in factors
        assert "size" in factors
        assert "low_volatility" in factors
        assert len(factors) >= 10

    def test_factor_definitions_valid(self):
        for name, fd in StrategyCreatorEngine.FACTORS.items():
            assert isinstance(fd, FactorDefinition), f"{name} is not FactorDefinition"
            assert fd.expected_premium > 0, f"{name} has non-positive premium"
            assert len(fd.data_requirements) > 0, f"{name} has no data requirements"

    def test_anomalies_dict(self):
        anomalies = StrategyCreatorEngine.ANOMALIES
        assert isinstance(anomalies, dict)
        assert "january_effect" in anomalies
        assert "sell_in_may" in anomalies
        assert "momentum_crash" in anomalies
        assert "value_spread" in anomalies

    def test_anomaly_structure(self):
        for name, anomaly in StrategyCreatorEngine.ANOMALIES.items():
            assert "description" in anomaly, f"{name} missing description"
            assert "implementation" in anomaly, f"{name} missing implementation"
