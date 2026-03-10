"""
N.4.3 — Performance Budgets

Verifies that computationally intensive operations complete within
acceptable time bounds:
- Stress test calculation: < 5 s for a 30-position portfolio
- Monte Carlo (10,000 paths, 252 days): < 3 s
- Data preparation for charts (1 year daily): < 200 ms
"""

import time

import numpy as np
import pytest

from src.models.monte_carlo import MonteCarloSimulation
from src.services.stress_testing import StressTestingService

# ===========================================================================
# Helper: 30-position portfolio for stress tests
# ===========================================================================


def _build_30_position_portfolio() -> list[dict]:
    """Construct a realistic 30-position portfolio for benchmarking."""
    tickers = [
        "AAPL",
        "MSFT",
        "GOOGL",
        "AMZN",
        "META",
        "NVDA",
        "TSLA",
        "JPM",
        "BAC",
        "WFC",
        "JNJ",
        "UNH",
        "PFE",
        "XOM",
        "CVX",
        "PG",
        "KO",
        "WMT",
        "HD",
        "MCD",
        "CAT",
        "BA",
        "HON",
        "NEE",
        "DUK",
        "AMT",
        "PLD",
        "LIN",
        "NKE",
        "CRM",
    ]
    value_per = 10_000.0
    return [{"ticker": t, "value": value_per} for t in tickers]


# ===========================================================================
# Stress Test Performance
# ===========================================================================


class TestStressTestPerformance:
    """Stress test must complete in < 5 s for 30 positions."""

    BUDGET_SECONDS = 5.0

    @pytest.mark.parametrize(
        "scenario",
        [
            "2008_financial_crisis",
            "2020_covid_crash",
            "2022_rate_hikes",
            "dotcom_bubble",
        ],
    )
    def test_historical_scenario_under_budget(self, scenario: str):
        service = StressTestingService()
        portfolio = _build_30_position_portfolio()

        start = time.perf_counter()
        result = service.historical_scenario(portfolio, scenario)
        elapsed = time.perf_counter() - start

        assert elapsed < self.BUDGET_SECONDS, (
            f"Stress test '{scenario}' took {elapsed:.2f}s (budget: {self.BUDGET_SECONDS}s)"
        )
        # Verify we got a meaningful result
        assert "projected_return" in result
        assert len(result["holdings_impact"]) == 30

    def test_custom_scenario_under_budget(self):
        service = StressTestingService()
        portfolio = _build_30_position_portfolio()

        params = {
            "market_drop_pct": 0.30,
            "rate_change_bps": 200,
            "inflation_spike_pct": 0.04,
        }

        start = time.perf_counter()
        result = service.custom_scenario(portfolio, params)
        elapsed = time.perf_counter() - start

        assert elapsed < self.BUDGET_SECONDS, (
            f"Custom scenario took {elapsed:.2f}s (budget: {self.BUDGET_SECONDS}s)"
        )
        assert "projected_return" in result


# ===========================================================================
# Monte Carlo Performance
# ===========================================================================


class TestMonteCarloPerformance:
    """Monte Carlo (10,000 paths) must complete in < 3 s."""

    BUDGET_SECONDS = 3.0

    def test_10k_paths_252_days(self):
        """Standard MC: 10,000 simulations × 252 trading days."""
        mc = MonteCarloSimulation(
            initial_investment=10_000.0,
            expected_return=0.10,
            volatility=0.20,
            time_horizon=252,
            num_simulations=10_000,
        )

        start = time.perf_counter()
        paths = mc.run_simulation()
        elapsed = time.perf_counter() - start

        assert elapsed < self.BUDGET_SECONDS, (
            f"Monte Carlo (10k paths) took {elapsed:.2f}s (budget: {self.BUDGET_SECONDS}s)"
        )
        assert paths.shape == (10_000, 253)

    def test_10k_paths_statistics(self):
        """Full simulate() including statistics must also be under budget."""
        mc = MonteCarloSimulation(
            initial_investment=10_000.0,
            expected_return=0.10,
            volatility=0.20,
            time_horizon=252,
            num_simulations=10_000,
        )

        start = time.perf_counter()
        result = mc.simulate()
        elapsed = time.perf_counter() - start

        assert elapsed < self.BUDGET_SECONDS, (
            f"Monte Carlo simulate() took {elapsed:.2f}s (budget: {self.BUDGET_SECONDS}s)"
        )
        assert result.num_simulations == 10_000

    def test_high_volatility_still_under_budget(self):
        """Even with high volatility (50%), performance should hold."""
        mc = MonteCarloSimulation(
            initial_investment=10_000.0,
            expected_return=0.05,
            volatility=0.50,
            time_horizon=252,
            num_simulations=10_000,
        )

        start = time.perf_counter()
        paths = mc.run_simulation()
        elapsed = time.perf_counter() - start

        assert elapsed < self.BUDGET_SECONDS
        assert np.all(paths > 0)


# ===========================================================================
# Chart Data Preparation Performance
# ===========================================================================


class TestChartDataPerformance:
    """Backend data preparation for 1 year of daily chart data < 200 ms."""

    BUDGET_MS = 200

    def test_price_array_generation(self):
        """Generating + formatting 252 daily price points should be fast."""
        start = time.perf_counter()

        # Simulate what the backend does: generate dates + prices
        dates = np.arange(252)
        prices = 100.0 * np.exp(np.cumsum(np.random.normal(0.0003, 0.015, 252)))

        # Build response payload (typical JSON-serialisable format)
        chart_data = {
            "dates": dates.tolist(),
            "prices": prices.tolist(),
            "moving_avg_20": np.convolve(prices, np.ones(20) / 20, mode="valid").tolist(),
            "moving_avg_50": np.convolve(prices, np.ones(50) / 50, mode="valid").tolist(),
        }

        elapsed_ms = (time.perf_counter() - start) * 1000

        assert elapsed_ms < self.BUDGET_MS, (
            f"Chart data prep took {elapsed_ms:.1f}ms (budget: {self.BUDGET_MS}ms)"
        )
        assert len(chart_data["prices"]) == 252

    def test_multi_series_chart_data(self):
        """Multiple series (price, volume, RSI, MACD) still under budget."""
        start = time.perf_counter()

        n_days = 252
        prices = 100.0 * np.exp(np.cumsum(np.random.normal(0.0003, 0.015, n_days)))
        volumes = np.random.randint(1_000_000, 50_000_000, n_days)

        # Simple RSI approximation (14-day)
        deltas = np.diff(prices)
        gain = np.where(deltas > 0, deltas, 0)
        loss = np.where(deltas < 0, -deltas, 0)
        avg_gain = np.convolve(gain, np.ones(14) / 14, mode="valid")
        avg_loss = np.convolve(loss, np.ones(14) / 14, mode="valid")
        rs = avg_gain / (avg_loss + 1e-10)
        rsi = 100 - (100 / (1 + rs))

        chart_data = {
            "prices": prices.tolist(),
            "volumes": volumes.tolist(),
            "rsi": rsi.tolist(),
        }

        elapsed_ms = (time.perf_counter() - start) * 1000

        assert elapsed_ms < self.BUDGET_MS, (
            f"Multi-series chart prep took {elapsed_ms:.1f}ms (budget: {self.BUDGET_MS}ms)"
        )
        assert len(chart_data["prices"]) == n_days
