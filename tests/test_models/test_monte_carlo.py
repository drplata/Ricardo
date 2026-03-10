"""Tests for src/models/monte_carlo.py"""

from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd

from src.models.monte_carlo import (
    MonteCarloResult,
    MonteCarloSimulation,
    PortfolioMonteCarloResult,
    PortfolioMonteCarloSimulation,
)

# ── Dataclasses ──────────────────────────────────────────────────────────────


class TestMonteCarloResult:
    def test_to_dict(self):
        r = MonteCarloResult(
            ticker="AAPL",
            current_price=150.0,
            num_simulations=1000,
            time_horizon_days=252,
            expected_return=0.1,
            volatility=0.2,
            mean_price=165.0,
            median_price=163.0,
            std_dev=30.0,
            min_price=80.0,
            max_price=300.0,
            percentile_5=110.0,
            percentile_25=145.0,
            percentile_75=185.0,
            percentile_95=220.0,
            probability_loss=0.3,
            probability_gain_10=0.5,
            probability_gain_20=0.3,
            expected_shortfall=100.0,
        )
        d = r.to_dict()
        assert d["ticker"] == "AAPL"
        assert d["mean_price"] == 165.0


class TestPortfolioMonteCarloResult:
    def test_to_dict(self):
        r = PortfolioMonteCarloResult(
            portfolio={"AAPL": 0.5, "MSFT": 0.5},
            initial_value=100000,
            num_simulations=1000,
            time_horizon_days=252,
            mean_value=110000,
            median_value=108000,
            std_dev=15000,
            min_value=60000,
            max_value=180000,
            var_95=80000,
            var_99=70000,
            cvar_95=75000,
            probability_loss=0.35,
            max_drawdown_avg=0.15,
        )
        d = r.to_dict()
        assert d["probability_loss"] == 0.35


# ── MonteCarloSimulation ─────────────────────────────────────────────────────


class TestMonteCarloSimulation:
    def test_defaults(self):
        s = MonteCarloSimulation(ticker="AAPL")
        assert s.num_simulations == 10000
        assert s.time_horizon == 252

    def test_custom_params(self):
        s = MonteCarloSimulation(
            initial_investment=100.0,
            expected_return=0.10,
            volatility=0.25,
            time_horizon=126,
            num_simulations=5000,
        )
        assert s.num_simulations == 5000
        assert s.initial_investment == 100.0

    def test_run_simulation_shape(self):
        s = MonteCarloSimulation(
            initial_investment=150.0,
            expected_return=0.10,
            volatility=0.25,
            time_horizon=252,
            num_simulations=100,
        )
        paths = s.run_simulation()
        assert paths.shape == (100, 253)  # num_sims × (time_horizon + 1)

    def test_run_simulation_starts_at_initial(self):
        s = MonteCarloSimulation(
            initial_investment=150.0, expected_return=0.10, volatility=0.25, num_simulations=100
        )
        paths = s.run_simulation()
        np.testing.assert_array_equal(paths[:, 0], 150.0)

    def test_run_simulation_all_positive(self):
        """GBM produces positive prices."""
        s = MonteCarloSimulation(
            initial_investment=150.0, expected_return=0.10, volatility=0.25, num_simulations=200
        )
        paths = s.run_simulation()
        assert (paths > 0).all()

    def test_antithetic_variates(self):
        s = MonteCarloSimulation(
            initial_investment=100.0, expected_return=0.10, volatility=0.20, num_simulations=100
        )
        paths_anti = s.run_simulation(use_antithetic=True)
        assert paths_anti.shape[0] == 100

    def test_calculate_statistics(self):
        s = MonteCarloSimulation(initial_investment=100.0)
        np.random.seed(42)
        results = np.random.lognormal(mean=4.6, sigma=0.3, size=1000)
        stats = s.calculate_statistics(results)
        assert "mean" in stats
        assert "median" in stats
        assert "std_dev" in stats
        assert "percentile_5" in stats
        assert "percentile_95" in stats
        assert "skewness" in stats
        assert stats["percentile_5"] <= stats["median"] <= stats["percentile_95"]

    def test_calculate_risk_metrics(self):
        s = MonteCarloSimulation(initial_investment=100.0)
        np.random.seed(42)
        results = np.random.lognormal(mean=4.6, sigma=0.3, size=1000)
        risk = s.calculate_risk_metrics(results)
        assert "probability_loss" in risk
        assert "probability_gain_10" in risk
        assert "var_95" in risk
        assert "expected_shortfall" in risk
        assert 0 <= risk["probability_loss"] <= 1

    def test_simulate_full(self):
        s = MonteCarloSimulation(
            initial_investment=150.0,
            expected_return=0.10,
            volatility=0.25,
            num_simulations=500,
            time_horizon=50,
        )
        result = s.simulate()
        assert isinstance(result, MonteCarloResult)
        assert result.mean_price > 0
        assert result.ticker == "CUSTOM"
        assert len(result.sample_paths) <= 10
        assert 0 <= result.probability_loss <= 1
        assert result.confidence > 0

    def test_simulate_error_handling(self):
        """If no params, simulate should return error result."""
        s = MonteCarloSimulation()
        result = s.simulate()
        assert len(result.errors) > 0

    def test_calculate_confidence(self):
        s = MonteCarloSimulation(
            initial_investment=100.0, expected_return=0.10, volatility=0.20, num_simulations=10000
        )
        paths = s.run_simulation()
        stats = s.calculate_statistics(paths[:, -1])
        conf = s._calculate_confidence(paths, stats)
        assert 0 <= conf <= 100

    def test_low_simulations_confidence_penalty(self):
        s = MonteCarloSimulation(
            initial_investment=100.0, expected_return=0.10, volatility=0.20, num_simulations=500
        )
        paths = s.run_simulation()
        stats = s.calculate_statistics(paths[:, -1])
        conf = s._calculate_confidence(paths, stats)
        assert conf < 85  # Should be penalized for < 1000 sims

    @patch("yfinance.Ticker")
    def test_fetch_stock_parameters(self, mock_ticker_cls):
        dates = pd.date_range("2022-01-03", periods=504, freq="B")
        np.random.seed(42)
        prices = pd.DataFrame({"Close": 150 + np.cumsum(np.random.randn(504) * 2)}, index=dates)
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = prices
        mock_ticker_cls.return_value = mock_ticker

        s = MonteCarloSimulation(ticker="AAPL")
        price, ret, vol = s.fetch_stock_parameters()
        assert price > 0
        assert isinstance(ret, float)
        assert vol > 0


# ── PortfolioMonteCarloSimulation ────────────────────────────────────────────


class TestPortfolioMonteCarloSimulation:
    def test_init(self):
        s = PortfolioMonteCarloSimulation({"AAPL": 0.5, "MSFT": 0.5}, 100000)
        assert s.initial_value == 100000

    @patch("yfinance.Ticker")
    def test_simulate_mocked(self, mock_ticker_cls):
        dates = pd.date_range("2022-01-03", periods=504, freq="B")
        np.random.seed(42)

        def make_history(ticker):
            mock = MagicMock()
            prices = pd.DataFrame(
                {"Close": 100 + np.cumsum(np.random.randn(504) * 1.5)}, index=dates
            )
            mock.history.return_value = prices
            return mock

        mock_ticker_cls.side_effect = lambda t: make_history(t)

        s = PortfolioMonteCarloSimulation(
            {"AAPL": 0.6, "MSFT": 0.4}, initial_value=100000, num_simulations=200, time_horizon=50
        )
        result = s.simulate()
        assert isinstance(result, PortfolioMonteCarloResult)
        assert result.mean_value > 0
        assert 0 <= result.probability_loss <= 1
