"""Coverage tests for src/services/stress_testing.py — all methods."""

import pytest

from src.services.stress_testing import (
    DEFAULT_SECTOR,
    FACTOR_DEFINITIONS,
    HISTORICAL_SCENARIOS,
    StressTestingService,
    _get_sector,
    _normalize_holdings,
)

# ── Module-level constants & helpers ──────────────────────────────


class TestGetSector:
    def test_known_ticker(self):
        assert _get_sector("AAPL") == "technology"
        assert _get_sector("JPM") == "financials"
        assert _get_sector("XOM") == "energy"

    def test_case_insensitive(self):
        assert _get_sector("aapl") == "technology"

    def test_unknown_ticker(self):
        assert _get_sector("ZZZZ") == DEFAULT_SECTOR


class TestNormalizeHoldings:
    def test_with_values(self):
        holdings = [
            {"ticker": "AAPL", "value": 60000},
            {"ticker": "JPM", "value": 40000},
        ]
        norm, total = _normalize_holdings(holdings)
        assert total == 100_000.0
        assert len(norm) == 2
        assert norm[0]["weight"] == pytest.approx(0.6)
        assert norm[1]["weight"] == pytest.approx(0.4)
        assert norm[0]["sector"] == "technology"
        assert norm[1]["sector"] == "financials"

    def test_with_current_value_key(self):
        holdings = [{"ticker": "MSFT", "current_value": 50000}]
        norm, total = _normalize_holdings(holdings)
        assert total == 50000.0
        assert norm[0]["weight"] == 1.0

    def test_zero_values_equal_weight(self):
        holdings = [{"ticker": "AAPL"}, {"ticker": "JPM"}]
        norm, total = _normalize_holdings(holdings)
        assert total == 100_000.0
        assert norm[0]["weight"] == pytest.approx(0.5)

    def test_empty_holdings(self):
        norm, total = _normalize_holdings([])
        assert norm == []
        assert total == 100_000.0

    def test_missing_ticker_key(self):
        holdings = [{"value": 1000}]
        norm, _ = _normalize_holdings(holdings)
        assert norm[0]["ticker"] == "UNKNOWN"


# ── StressTestingService ──────────────────────────────────────────

SAMPLE_HOLDINGS = [
    {"ticker": "AAPL", "value": 50000},
    {"ticker": "JPM", "value": 30000},
    {"ticker": "XOM", "value": 20000},
]


class TestHistoricalScenario:
    def test_2008_crisis(self):
        svc = StressTestingService()
        result = svc.historical_scenario(SAMPLE_HOLDINGS, "2008_financial_crisis")
        assert result["scenario"] == "2008_financial_crisis"
        assert result["projected_return"] < 0
        assert result["portfolio_impact"] < 0
        assert len(result["holdings_impact"]) == 3
        assert "risk_metrics" in result
        assert result["risk_metrics"]["stressed_var_95"] < 0

    def test_covid_crash(self):
        svc = StressTestingService()
        result = svc.historical_scenario(SAMPLE_HOLDINGS, "2020_covid_crash")
        assert result["scenario_name"] == "2020 COVID Crash"
        assert result["recovery_time_months"] == 5

    def test_2022_rate_hikes(self):
        svc = StressTestingService()
        result = svc.historical_scenario(SAMPLE_HOLDINGS, "2022_rate_hikes")
        # Energy sector actually went up in 2022
        energy_impact = next(h for h in result["holdings_impact"] if h["ticker"] == "XOM")
        assert energy_impact["projected_return"] > 0

    def test_dotcom_bubble(self):
        svc = StressTestingService()
        result = svc.historical_scenario(SAMPLE_HOLDINGS, "dotcom_bubble")
        tech_impact = next(h for h in result["holdings_impact"] if h["ticker"] == "AAPL")
        assert tech_impact["projected_return"] < -0.5  # Tech hit hard

    def test_unknown_scenario(self):
        svc = StressTestingService()
        with pytest.raises(ValueError, match="Unknown scenario"):
            svc.historical_scenario(SAMPLE_HOLDINGS, "fake_crisis")


class TestCustomScenario:
    def test_basic(self):
        svc = StressTestingService()
        result = svc.custom_scenario(SAMPLE_HOLDINGS, {"market_drop_pct": 0.25})
        assert result["scenario"] == "custom"
        assert result["projected_return"] < 0
        assert result["parameters"]["market_drop_pct"] == 0.25
        assert result["recovery_time_months"] >= 3

    def test_with_all_params(self):
        svc = StressTestingService()
        result = svc.custom_scenario(
            SAMPLE_HOLDINGS,
            {
                "market_drop_pct": 0.30,
                "sector_rotations": {"technology": -0.10, "energy": 0.05},
                "rate_change_bps": 200,
                "inflation_spike_pct": 0.03,
            },
        )
        assert result["parameters"]["rate_change_bps"] == 200
        assert result["parameters"]["inflation_spike_pct"] == 0.03
        assert len(result["holdings_impact"]) == 3

    def test_defaults(self):
        svc = StressTestingService()
        result = svc.custom_scenario(SAMPLE_HOLDINGS, {})
        # Default market_drop_pct = 0.20
        assert result["parameters"]["market_drop_pct"] == 0.20


class TestFactorStressTest:
    def test_momentum_reversal(self):
        svc = StressTestingService()
        result = svc.factor_stress_test(SAMPLE_HOLDINGS, "momentum")
        assert result["factor"] == "momentum"
        assert result["projected_return"] < 0
        assert "factor_sensitivity" in result["holdings_impact"][0]
        assert result["risk_metrics"]["factor_exposure"] > 0

    def test_value_factor(self):
        svc = StressTestingService()
        result = svc.factor_stress_test(SAMPLE_HOLDINGS, "value", reversal_magnitude=2.0)
        assert result["reversal_magnitude"] == 2.0
        # Double reversal should be worse
        result_1x = svc.factor_stress_test(SAMPLE_HOLDINGS, "value", reversal_magnitude=1.0)
        assert result["projected_return"] < result_1x["projected_return"]

    def test_all_factors(self):
        svc = StressTestingService()
        for factor_name in FACTOR_DEFINITIONS:
            result = svc.factor_stress_test(SAMPLE_HOLDINGS, factor_name)
            assert result["scenario"] == "factor_stress"

    def test_unknown_factor(self):
        svc = StressTestingService()
        with pytest.raises(ValueError, match="Unknown factor"):
            svc.factor_stress_test(SAMPLE_HOLDINGS, "nonexistent")


class TestCorrelationBreakdown:
    def test_basic(self):
        svc = StressTestingService()
        result = svc.correlation_breakdown(SAMPLE_HOLDINGS)
        assert result["scenario"] == "correlation_breakdown"
        assert result["target_correlation"] == 0.95
        metrics = result["risk_metrics"]
        assert metrics["stressed_portfolio_vol"] > metrics["normal_portfolio_vol"]
        assert metrics["volatility_increase_pct"] > 0

    def test_custom_correlation(self):
        svc = StressTestingService()
        result = svc.correlation_breakdown(SAMPLE_HOLDINGS, target_correlation=0.80)
        assert result["target_correlation"] == 0.80

    def test_clamped_correlation(self):
        svc = StressTestingService()
        result = svc.correlation_breakdown(SAMPLE_HOLDINGS, target_correlation=1.5)
        assert result["target_correlation"] == 1.0
        result2 = svc.correlation_breakdown(SAMPLE_HOLDINGS, target_correlation=-0.5)
        assert result2["target_correlation"] == 0.0

    def test_empty_holdings(self):
        svc = StressTestingService()
        result = svc.correlation_breakdown([])
        assert "error" in result


class TestStressedVar:
    def test_basic(self):
        svc = StressTestingService()
        result = svc.stressed_var(SAMPLE_HOLDINGS)
        assert result["scenario"] == "stressed_var"
        metrics = result["risk_metrics"]
        assert metrics["stressed_var"] < metrics["normal_var"]
        assert metrics["stressed_cvar"] < metrics["normal_cvar"]
        assert metrics["stressed_var_dollars"] < 0

    def test_higher_confidence(self):
        svc = StressTestingService()
        r95 = svc.stressed_var(SAMPLE_HOLDINGS, var_confidence=0.95)
        r99 = svc.stressed_var(SAMPLE_HOLDINGS, var_confidence=0.99)
        assert r99["risk_metrics"]["normal_var"] < r95["risk_metrics"]["normal_var"]

    def test_custom_multiplier(self):
        svc = StressTestingService()
        r2x = svc.stressed_var(SAMPLE_HOLDINGS, stressed_volatility_multiplier=2.0)
        r3x = svc.stressed_var(SAMPLE_HOLDINGS, stressed_volatility_multiplier=3.0)
        assert r3x["risk_metrics"]["stressed_var"] < r2x["risk_metrics"]["stressed_var"]

    def test_empty_holdings(self):
        svc = StressTestingService()
        result = svc.stressed_var([])
        assert "error" in result


class TestReverseStressTest:
    def test_basic(self):
        svc = StressTestingService()
        result = svc.reverse_stress_test(SAMPLE_HOLDINGS, target_loss_pct=0.30)
        assert result["scenario"] == "reverse_stress"
        assert result["target_loss_pct"] == 0.30
        assert result["required_conditions"]["uniform_market_drop"] == 0.30
        assert "top_sector" in result["required_conditions"]

    def test_large_loss(self):
        svc = StressTestingService()
        result = svc.reverse_stress_test(SAMPLE_HOLDINGS, target_loss_pct=0.50)
        assert result["target_loss_dollars"] == 50000.0
        assert len(result["similar_historical_scenarios"]) > 0

    def test_concentrated_portfolio(self):
        svc = StressTestingService()
        # 80% in one sector
        concentrated = [
            {"ticker": "AAPL", "value": 80000},
            {"ticker": "JPM", "value": 20000},
        ]
        result = svc.reverse_stress_test(concentrated, target_loss_pct=0.40)
        assert result["required_conditions"]["top_sector"] == "technology"
        assert result["required_conditions"]["top_sector_weight"] == pytest.approx(0.8)

    def test_negative_target_normalized(self):
        svc = StressTestingService()
        result = svc.reverse_stress_test(SAMPLE_HOLDINGS, target_loss_pct=-0.25)
        assert result["target_loss_pct"] == 0.25  # abs() applied

    def test_empty_holdings(self):
        svc = StressTestingService()
        result = svc.reverse_stress_test([])
        assert "error" in result


class TestListHelpers:
    def test_list_scenarios(self):
        results = StressTestingService.list_scenarios()
        assert len(results) == len(HISTORICAL_SCENARIOS)
        assert all("id" in r and "name" in r for r in results)

    def test_list_factors(self):
        results = StressTestingService.list_factors()
        assert len(results) == len(FACTOR_DEFINITIONS)
        assert all("typical_premium" in r for r in results)
