"""Tests for Phase J.1 – Parametrised Strategy Profiles.

Covers:
  - InvestmentStrategy.parameters column / get_effective_parameters()
  - StrategyParameterPreset model
  - Seed data parameter enrichment
  - BacktestService parameter_overrides threading
"""

from datetime import date
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from src.database.strategy_models import InvestmentStrategy, StrategyParameterPreset

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_strategy(**overrides) -> MagicMock:
    """Build a mock InvestmentStrategy with sensible defaults."""
    s = MagicMock(spec=InvestmentStrategy)
    s.slug = overrides.get("slug", "test-value")
    s.expected_annual_return = overrides.get("expected_annual_return", 0.12)
    s.expected_volatility = overrides.get("expected_volatility", 0.18)
    s.category = MagicMock()
    s.category.value = overrides.get("category_value", "value")
    s.parameters = overrides.get("parameters", None)
    # Use the real implementation for get_effective_parameters
    s.get_effective_parameters = InvestmentStrategy.get_effective_parameters.__get__(s)
    return s


# ===========================================================================
# InvestmentStrategy.parameters & get_effective_parameters
# ===========================================================================


class TestGetEffectiveParameters:
    """Test parameter default extraction and override merging."""

    def test_no_parameters_returns_empty(self):
        s = _make_strategy(parameters=None)
        assert s.get_effective_parameters() == {}

    def test_extracts_defaults(self):
        s = _make_strategy(
            parameters={
                "max_pe_ratio": {"type": "range", "default": 15, "min": 5, "max": 30},
                "include_dividends": {"type": "boolean", "default": True},
            }
        )
        result = s.get_effective_parameters()
        assert result == {"max_pe_ratio": 15, "include_dividends": True}

    def test_override_replaces_default(self):
        s = _make_strategy(
            parameters={
                "max_pe_ratio": {"type": "range", "default": 15, "min": 5, "max": 30},
                "include_dividends": {"type": "boolean", "default": True},
            }
        )
        result = s.get_effective_parameters({"max_pe_ratio": 10})
        assert result["max_pe_ratio"] == 10
        assert result["include_dividends"] is True  # unchanged

    def test_unknown_override_key_ignored(self):
        s = _make_strategy(
            parameters={
                "max_pe_ratio": {"type": "range", "default": 15, "min": 5, "max": 30},
            }
        )
        result = s.get_effective_parameters({"nonexistent_param": 999})
        assert "nonexistent_param" not in result
        assert result["max_pe_ratio"] == 15

    def test_empty_overrides_same_as_none(self):
        s = _make_strategy(
            parameters={
                "stop_loss_pct": {"type": "range", "default": 0.15, "min": 0.05, "max": 0.5},
            }
        )
        assert s.get_effective_parameters({}) == s.get_effective_parameters(None)

    def test_multiple_overrides(self):
        s = _make_strategy(
            parameters={
                "a": {"type": "range", "default": 1},
                "b": {"type": "range", "default": 2},
                "c": {"type": "range", "default": 3},
            }
        )
        result = s.get_effective_parameters({"a": 10, "c": 30})
        assert result == {"a": 10, "b": 2, "c": 30}

    def test_parameter_entry_without_default(self):
        """A parameter with no 'default' key should resolve to None."""
        s = _make_strategy(
            parameters={
                "weird": {"type": "range", "min": 0, "max": 10},
            }
        )
        result = s.get_effective_parameters()
        assert result == {"weird": None}


# ===========================================================================
# StrategyParameterPreset model
# ===========================================================================


class TestStrategyParameterPreset:
    def test_table_name(self):
        assert StrategyParameterPreset.__tablename__ == "strategy_parameter_presets"

    def test_to_dict(self):
        preset = StrategyParameterPreset(
            id=1,
            strategy_id=42,
            name="Conservative",
            description="Lower risk parameters",
            parameter_values={"max_pe_ratio": 10, "stop_loss_pct": 0.10},
            is_default=True,
            created_by_user_id=None,
        )
        d = preset.to_dict()
        assert d["id"] == 1
        assert d["strategy_id"] == 42
        assert d["name"] == "Conservative"
        assert d["is_default"] is True
        assert d["parameter_values"]["max_pe_ratio"] == 10

    def test_to_dict_without_created_at(self):
        preset = StrategyParameterPreset(
            id=2,
            strategy_id=1,
            name="Test",
            parameter_values={},
            is_default=False,
        )
        preset.created_at = None
        d = preset.to_dict()
        assert d["created_at"] is None


# ===========================================================================
# Seed data enrichment
# ===========================================================================


class TestSeedParameterEnrichment:
    def test_all_strategies_have_parameters(self):
        from data.strategies_seed import INVESTMENT_STRATEGIES

        for s in INVESTMENT_STRATEGIES:
            assert "parameters" in s, f"Strategy '{s['name']}' missing parameters"
            assert isinstance(s["parameters"], dict), f"Strategy '{s['name']}' parameters not dict"

    def test_universal_params_present(self):
        from data.strategies_seed import INVESTMENT_STRATEGIES

        for s in INVESTMENT_STRATEGIES:
            params = s["parameters"]
            assert "max_position_size" in params, f"'{s['name']}' missing max_position_size"
            assert "stop_loss_pct" in params, f"'{s['name']}' missing stop_loss_pct"

    def test_value_strategies_have_value_params(self):
        from data.strategies_seed import INVESTMENT_STRATEGIES
        from src.database.strategy_models import StrategyCategory

        for s in INVESTMENT_STRATEGIES:
            if s.get("category") == StrategyCategory.VALUE:
                params = s["parameters"]
                assert "max_pe_ratio" in params, (
                    f"Value strategy '{s['name']}' missing max_pe_ratio"
                )
                assert "max_pb_ratio" in params

    def test_momentum_strategies_have_momentum_params(self):
        from data.strategies_seed import INVESTMENT_STRATEGIES
        from src.database.strategy_models import StrategyCategory

        for s in INVESTMENT_STRATEGIES:
            if s.get("category") == StrategyCategory.MOMENTUM:
                params = s["parameters"]
                assert "lookback_period_months" in params
                assert "top_n_percentile" in params

    def test_parameter_schema_shape(self):
        """Every parameter entry should have at least 'type' and 'default'."""
        from data.strategies_seed import INVESTMENT_STRATEGIES

        for s in INVESTMENT_STRATEGIES:
            for param_name, param_def in s["parameters"].items():
                assert "type" in param_def, (
                    f"Strategy '{s['name']}', param '{param_name}' missing 'type'"
                )
                assert param_def["type"] in ("range", "select", "boolean"), (
                    f"Strategy '{s['name']}', param '{param_name}' has invalid type "
                    f"'{param_def['type']}'"
                )

    def test_category_coverage(self):
        """Every category with strategies should have default parameters."""
        from data.strategies_seed import CATEGORY_DEFAULT_PARAMETERS, INVESTMENT_STRATEGIES

        categories_in_seed = {s.get("category") for s in INVESTMENT_STRATEGIES if s.get("category")}
        categories_with_params = set(CATEGORY_DEFAULT_PARAMETERS.keys())
        # Allow some categories to not have custom params (they'll still get universals)
        # but at least the major ones should be covered
        major = {"value", "growth", "momentum", "income", "quality", "volatility"}
        for cat in categories_in_seed:
            if cat.value in major:
                assert cat in categories_with_params, (
                    f"Category '{cat}' has strategies but no CATEGORY_DEFAULT_PARAMETERS"
                )


# ===========================================================================
# BacktestService with parameter_overrides
# ===========================================================================


def _make_price_df(
    tickers: list[str], start: str = "2023-01-02", periods: int = 252
) -> pd.DataFrame:
    """Synthetic price DataFrame for backtesting tests."""
    dates = pd.bdate_range(start=start, periods=periods)
    rng = np.random.default_rng(42)
    data = {t: 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, size=periods))) for t in tickers}
    return pd.DataFrame(data, index=dates)


class TestBacktestServiceParameterOverrides:
    @pytest.fixture
    def svc(self):
        from src.services.backtest_service import BacktestService

        return BacktestService()

    @pytest.fixture
    def strategy(self):
        return _make_strategy(
            parameters={
                "max_position_size": {"type": "range", "default": 0.10},
                "stop_loss_pct": {"type": "range", "default": 0.15},
                "momentum_lookback": {"type": "range", "default": 20},
            }
        )

    @pytest.fixture(autouse=True)
    def _mock_yf(self):
        """Mock yfinance for all tests in this class."""
        from src.services.backtest_service import _CATEGORY_TICKERS

        tickers = _CATEGORY_TICKERS.get("value", ["AAPL", "MSFT"])[:10]
        fake_df = _make_price_df(tickers)
        with patch("src.services.backtest_service.yf") as mock:
            mock.download.return_value = fake_df
            yield mock

    @pytest.mark.asyncio
    async def test_run_without_overrides(self, svc, strategy):
        result = await svc.run(
            strategy=strategy,
            start_date=date(2023, 1, 1),
            end_date=date(2024, 1, 1),
            initial_capital=10000,
        )
        assert "effective_parameters" in result
        assert result["effective_parameters"]["stop_loss_pct"] == 0.15

    @pytest.mark.asyncio
    async def test_run_with_overrides(self, svc, strategy):
        result = await svc.run(
            strategy=strategy,
            start_date=date(2023, 1, 1),
            end_date=date(2024, 1, 1),
            initial_capital=10000,
            parameter_overrides={"stop_loss_pct": 0.05},
        )
        assert result["effective_parameters"]["stop_loss_pct"] == 0.05

    @pytest.mark.asyncio
    async def test_overrides_affect_results(self, svc, strategy):
        """Different parameter overrides should produce different backtest results."""
        r1 = await svc.run(
            strategy=strategy,
            start_date=date(2023, 1, 1),
            end_date=date(2024, 1, 1),
            initial_capital=10000,
            mode="momentum",
            parameter_overrides={"momentum_lookback": 5, "max_position_size": 0.02},
        )
        r2 = await svc.run(
            strategy=strategy,
            start_date=date(2023, 1, 1),
            end_date=date(2024, 1, 1),
            initial_capital=10000,
            mode="momentum",
            parameter_overrides={"momentum_lookback": 50, "max_position_size": 0.25},
        )
        # Due to different lookback / position sizing, results should differ
        assert r1["final_value"] != r2["final_value"]

    @pytest.mark.asyncio
    async def test_run_returns_all_standard_keys(self, svc, strategy):
        result = await svc.run(
            strategy=strategy,
            start_date=date(2023, 1, 1),
            end_date=date(2024, 1, 1),
        )
        for key in [
            "final_value",
            "total_return",
            "annualized_return",
            "sharpe_ratio",
            "max_drawdown",
            "volatility",
            "equity_curve",
            "effective_parameters",
        ]:
            assert key in result, f"Missing key '{key}' in backtest result"
