"""Tests for src/models/black_litterman.py"""

import numpy as np
import pandas as pd
import pytest

from src.models.black_litterman import (
    BlackLittermanOptimizer,
    InvestorView,
    PortfolioWeights,
    ViewGenerator,
)


@pytest.fixture
def sample_returns():
    np.random.seed(42)
    dates = pd.date_range("2021-01-04", periods=500, freq="B")
    data = np.random.randn(500, 3) * 0.01 + 0.0003
    return pd.DataFrame(data, index=dates, columns=["AAPL", "MSFT", "GOOGL"])


@pytest.fixture
def market_caps():
    return {"AAPL": 3e12, "MSFT": 2.8e12, "GOOGL": 1.8e12}


@pytest.fixture
def fitted(sample_returns, market_caps):
    opt = BlackLittermanOptimizer()
    opt.fit(sample_returns, market_caps)
    return opt


class TestInvestorView:
    def test_absolute(self):
        v = InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.10, confidence=0.7)
        assert v.expected_return == 0.10

    def test_relative(self):
        v = InvestorView(
            assets=["AAPL", "MSFT"],
            weights=[1.0, -1.0],
            expected_return=0.02,
            confidence=0.6,
            description="test",
        )
        assert len(v.assets) == 2


class TestPortfolioWeights:
    def test_basic(self):
        pw = PortfolioWeights(
            weights={"AAPL": 0.5, "MSFT": 0.5},
            expected_return=0.12,
            expected_volatility=0.18,
            sharpe_ratio=0.55,
        )
        assert pw.sharpe_ratio == 0.55
        assert pw.tracking_error is None


class TestBlackLittermanOptimizer:
    def test_init(self):
        opt = BlackLittermanOptimizer()
        assert opt.risk_aversion == 2.5

    def test_fit_returns_self(self, sample_returns, market_caps):
        opt = BlackLittermanOptimizer()
        assert opt.fit(sample_returns, market_caps) is opt

    def test_fit_sets_fields(self, fitted):
        assert fitted._cov_matrix is not None
        assert fitted._equilibrium_returns is not None
        assert len(fitted._market_weights) == 3

    def test_fit_no_caps_equal_weight(self, sample_returns):
        opt = BlackLittermanOptimizer()
        opt.fit(sample_returns)
        for w in opt._market_weights.values():
            assert abs(w - 1 / 3) < 1e-6

    def test_optimize_no_views(self, fitted):
        r = fitted.optimize(views=None)
        assert isinstance(r, PortfolioWeights)
        assert abs(sum(r.weights.values()) - 1.0) < 0.01

    def test_optimize_absolute_view(self, fitted):
        views = [InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.15, confidence=0.8)]
        r = fitted.optimize(views=views)
        assert "AAPL" in r.weights

    def test_optimize_relative_view(self, fitted):
        views = [
            InvestorView(
                assets=["AAPL", "MSFT"], weights=[1.0, -1.0], expected_return=0.03, confidence=0.6
            )
        ]
        r = fitted.optimize(views=views)
        assert len(r.weights) == 3

    def test_optimize_with_constraints(self, fitted):
        views = [InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.12, confidence=0.5)]
        r = fitted.optimize(views=views, constraints={"min_weight": 0.05, "max_weight": 0.5})
        for w in r.weights.values():
            assert w >= -0.01
            assert w <= 0.55

    def test_optimize_not_fitted(self):
        with pytest.raises(ValueError, match="not fitted"):
            BlackLittermanOptimizer().optimize()

    def test_view_contribution_present(self, fitted):
        views = [InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.20, confidence=0.9)]
        r = fitted.optimize(views=views)
        assert r.view_contribution is not None


class TestViewGenerator:
    def test_from_analyst_targets(self):
        views = ViewGenerator.from_analyst_targets({"AAPL": 150.0}, {"AAPL": 180.0})
        assert len(views) == 1
        assert views[0].expected_return == pytest.approx(0.2, rel=0.01)

    def test_from_analyst_targets_confidence(self):
        views = ViewGenerator.from_analyst_targets({"AAPL": 150.0}, {"AAPL": 180.0}, {"AAPL": 0.9})
        assert views[0].confidence == 0.9

    def test_relative_view(self):
        v = ViewGenerator.relative_view("AAPL", "MSFT", 0.05, confidence=0.7)
        assert v.weights == [1.0, -1.0]

    def test_sector_view(self):
        v = ViewGenerator.sector_view(["XOM", "CVX", "COP"], 0.08, confidence=0.4)
        assert sum(v.weights) == pytest.approx(1.0)
