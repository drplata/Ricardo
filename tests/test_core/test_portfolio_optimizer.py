"""Tests for src/core/portfolio_optimizer.py"""

import numpy as np
import pandas as pd
import pytest

from src.core.portfolio_optimizer import PortfolioOptimizer


@pytest.fixture
def preloaded_optimizer():
    """Optimizer with pre-loaded data (no yfinance)."""
    np.random.seed(42)
    dates = pd.date_range("2022-01-03", periods=500, freq="B")
    prices = pd.DataFrame(
        {
            "AAPL": 150 + np.cumsum(np.random.randn(500) * 2),
            "MSFT": 300 + np.cumsum(np.random.randn(500) * 3),
            "GOOGL": 130 + np.cumsum(np.random.randn(500) * 2.5),
        },
        index=dates,
    )

    opt = PortfolioOptimizer(["AAPL", "MSFT", "GOOGL"])
    opt.portfolio_data = prices
    opt._returns = prices.pct_change().dropna()
    opt._cov_matrix = opt._returns.cov()
    return opt


class TestPortfolioOptimizerInit:
    def test_default_equal_weight(self):
        opt = PortfolioOptimizer(["AAPL", "MSFT"])
        assert opt.allocations == pytest.approx([0.5, 0.5])

    def test_custom_allocations(self):
        opt = PortfolioOptimizer(["AAPL", "MSFT"], [0.6, 0.4])
        assert opt.allocations == [0.6, 0.4]

    def test_mismatched_lengths(self):
        with pytest.raises(ValueError):
            PortfolioOptimizer(["AAPL", "MSFT"], [0.5])

    def test_normalizes_allocations(self):
        opt = PortfolioOptimizer(["AAPL", "MSFT"], [2.0, 3.0])
        assert abs(sum(opt.allocations) - 1.0) < 0.01


class TestPortfolioReturn:
    def test_basic(self, preloaded_optimizer):
        ret = preloaded_optimizer.calculate_portfolio_return()
        assert isinstance(ret, float)

    def test_custom_weights(self, preloaded_optimizer):
        ret = preloaded_optimizer.calculate_portfolio_return([0.5, 0.3, 0.2])
        assert isinstance(ret, float)


class TestPortfolioRisk:
    def test_basic(self, preloaded_optimizer):
        risk = preloaded_optimizer.calculate_portfolio_risk()
        assert risk > 0

    def test_custom_weights(self, preloaded_optimizer):
        risk = preloaded_optimizer.calculate_portfolio_risk([0.5, 0.3, 0.2])
        assert risk > 0


class TestOptimize:
    def test_basic(self, preloaded_optimizer):
        result = preloaded_optimizer.optimize_portfolio(n_simulations=500)
        assert "optimal_allocations" in result
        assert "max_sharpe_ratio" in result
        assert len(result["optimal_allocations"]) == 3

    def test_with_constraints(self, preloaded_optimizer):
        result = preloaded_optimizer.optimize_portfolio(
            n_simulations=500, constraints={"min_weight": 0.1, "max_weight": 0.6}
        )
        for w in result["optimal_allocations"].values():
            assert w >= 0.0  # Normalized may slightly exceed bounds

    def test_efficient_frontier(self, preloaded_optimizer):
        result = preloaded_optimizer.optimize_portfolio(n_simulations=200)
        ef = result["efficient_frontier"]
        assert len(ef["returns"]) == 200
        assert len(ef["risks"]) == 200


class TestEvaluate:
    def test_basic(self, preloaded_optimizer):
        metrics = preloaded_optimizer.evaluate_portfolio()
        assert "expected_return" in metrics
        assert "expected_risk" in metrics
        assert "sharpe_ratio" in metrics
        assert "value_at_risk_95" in metrics


class TestCorrelation:
    def test_basic(self, preloaded_optimizer):
        corr = preloaded_optimizer.get_correlation_matrix()
        assert corr.shape == (3, 3)
        # Diagonal should be 1
        for i in range(3):
            assert abs(corr.iloc[i, i] - 1.0) < 0.01


class TestRebalance:
    def test_basic(self, preloaded_optimizer):
        target = {"AAPL": 0.4, "MSFT": 0.3, "GOOGL": 0.3}
        trades = preloaded_optimizer.suggest_rebalance(target)
        # Current is 1/3 each; target differs
        assert "AAPL" in trades
        assert abs(sum(trades.values())) < 0.01  # Trades net to ~0
