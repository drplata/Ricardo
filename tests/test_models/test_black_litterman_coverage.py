"""
Coverage tests for src/models/black_litterman.py — deeper coverage.

Covers _construct_view_matrices, _optimize_with_constraints edge cases,
_market_equilibrium_portfolio, and ViewGenerator methods more thoroughly.
"""

import numpy as np
import pandas as pd
import pytest

from src.models.black_litterman import (
    BlackLittermanOptimizer,
    InvestorView,
    PortfolioWeights,
    ViewGenerator,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def returns_3_assets():
    np.random.seed(123)
    dates = pd.date_range("2022-01-03", periods=252, freq="B")
    data = np.random.randn(252, 3) * 0.015 + 0.0004
    return pd.DataFrame(data, index=dates, columns=["AAPL", "MSFT", "GOOGL"])


@pytest.fixture
def returns_5_assets():
    np.random.seed(456)
    dates = pd.date_range("2022-01-03", periods=252, freq="B")
    data = np.random.randn(252, 5) * 0.012 + 0.0003
    return pd.DataFrame(data, index=dates, columns=["AAPL", "MSFT", "GOOGL", "AMZN", "META"])


@pytest.fixture
def fitted_3(returns_3_assets):
    caps = {"AAPL": 3e12, "MSFT": 2.8e12, "GOOGL": 1.8e12}
    opt = BlackLittermanOptimizer(risk_aversion=3.0, tau=0.05, risk_free_rate=0.04)
    opt.fit(returns_3_assets, caps)
    return opt


@pytest.fixture
def fitted_5(returns_5_assets):
    caps = {"AAPL": 3e12, "MSFT": 2.8e12, "GOOGL": 1.8e12, "AMZN": 1.6e12, "META": 1.2e12}
    opt = BlackLittermanOptimizer()
    opt.fit(returns_5_assets, caps)
    return opt


# ---------------------------------------------------------------------------
# _construct_view_matrices
# ---------------------------------------------------------------------------


class TestConstructViewMatrices:
    def test_absolute_view_matrix(self, fitted_3):
        views = [InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.12, confidence=0.8)]
        P, Q, omega = fitted_3._construct_view_matrices(views, ["AAPL", "MSFT", "GOOGL"])

        assert P.shape == (1, 3)
        assert P[0, 0] == 1.0
        assert P[0, 1] == 0.0
        assert Q[0] == 0.12
        assert omega[0, 0] > 0  # uncertainty

    def test_relative_view_matrix(self, fitted_3):
        views = [
            InvestorView(
                assets=["AAPL", "MSFT"],
                weights=[1.0, -1.0],
                expected_return=0.03,
                confidence=0.6,
            )
        ]
        P, Q, omega = fitted_3._construct_view_matrices(views, ["AAPL", "MSFT", "GOOGL"])

        assert P[0, 0] == 1.0
        assert P[0, 1] == -1.0
        assert P[0, 2] == 0.0
        assert Q[0] == 0.03

    def test_multiple_views(self, fitted_3):
        views = [
            InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.15, confidence=0.9),
            InvestorView(
                assets=["MSFT", "GOOGL"],
                weights=[1.0, -1.0],
                expected_return=0.02,
                confidence=0.5,
            ),
        ]
        P, Q, omega = fitted_3._construct_view_matrices(views, ["AAPL", "MSFT", "GOOGL"])

        assert P.shape == (2, 3)
        assert Q.shape == (2,)
        assert omega.shape == (2, 2)

    def test_asset_not_in_universe(self, fitted_3):
        views = [InvestorView(assets=["TSLA"], weights=[1.0], expected_return=0.20, confidence=0.7)]
        P, Q, omega = fitted_3._construct_view_matrices(views, ["AAPL", "MSFT", "GOOGL"])
        # TSLA not in assets, so P row should be all zeros
        assert np.all(P[0] == 0)


# ---------------------------------------------------------------------------
# _optimize_with_constraints
# ---------------------------------------------------------------------------


class TestOptimizeWithConstraints:
    def test_min_max_weights(self, fitted_3):
        views = [InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.15, confidence=0.8)]
        result = fitted_3.optimize(views=views, constraints={"min_weight": 0.1, "max_weight": 0.6})

        for w in result.weights.values():
            assert w >= 0.1 - 0.01  # small tolerance
            assert w <= 0.6 + 0.01

    def test_asset_bounds(self, fitted_3):
        views = [InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.15, confidence=0.8)]
        result = fitted_3.optimize(
            views=views,
            constraints={
                "min_weight": 0.0,
                "max_weight": 1.0,
                "asset_bounds": {"AAPL": (0.3, 0.5)},
            },
        )
        assert result.weights["AAPL"] >= 0.3 - 0.02
        assert result.weights["AAPL"] <= 0.5 + 0.02


# ---------------------------------------------------------------------------
# _market_equilibrium_portfolio
# ---------------------------------------------------------------------------


class TestMarketEquilibriumPortfolio:
    def test_returns_market_weights(self, fitted_3):
        result = fitted_3.optimize(views=None)

        assert isinstance(result, PortfolioWeights)
        assert result.market_weights == fitted_3._market_weights
        # View contribution should be zero
        for v in result.view_contribution.values():
            assert v == 0.0

    def test_empty_views_list(self, fitted_3):
        result = fitted_3.optimize(views=[])

        assert isinstance(result, PortfolioWeights)
        assert abs(sum(result.weights.values()) - 1.0) < 0.01


# ---------------------------------------------------------------------------
# optimize — more scenarios
# ---------------------------------------------------------------------------


class TestOptimizeScenarios:
    def test_with_5_assets(self, fitted_5):
        views = [
            InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.12, confidence=0.7),
            InvestorView(assets=["META"], weights=[1.0], expected_return=0.18, confidence=0.5),
        ]
        result = fitted_5.optimize(views=views)
        assert len(result.weights) == 5
        assert result.sharpe_ratio is not None

    def test_high_confidence_tilts_portfolio(self, fitted_3):
        views = [
            InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.30, confidence=0.95)
        ]
        result = fitted_3.optimize(views=views)
        # High confidence in AAPL should give it a large weight
        assert result.weights["AAPL"] > result.weights["MSFT"]

    def test_low_confidence_stays_near_market(self, fitted_3):
        views = [
            InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.30, confidence=0.05)
        ]
        result = fitted_3.optimize(views=views)
        # Low confidence — weights should stay near market equilibrium
        mw = fitted_3._market_weights
        for asset in mw:
            assert abs(result.weights[asset] - mw[asset]) < 0.3

    def test_fit_no_market_caps_equal_weight(self, returns_3_assets):
        opt = BlackLittermanOptimizer()
        opt.fit(returns_3_assets)  # No market_caps
        for w in opt._market_weights.values():
            assert abs(w - 1 / 3) < 1e-6


# ---------------------------------------------------------------------------
# ViewGenerator — extended coverage
# ---------------------------------------------------------------------------


class TestViewGeneratorExtended:
    def test_from_analyst_targets_missing_ticker(self):
        views = ViewGenerator.from_analyst_targets(
            {"AAPL": 150.0, "MSFT": 400.0},
            {"AAPL": 180.0, "TSLA": 300.0},  # TSLA not in current_prices
        )
        # Only AAPL should have a view
        assert len(views) == 1
        assert views[0].assets == ["AAPL"]

    def test_from_analyst_targets_default_confidence(self):
        views = ViewGenerator.from_analyst_targets({"AAPL": 150.0}, {"AAPL": 180.0})
        assert views[0].confidence == 0.5

    def test_relative_view_description(self):
        v = ViewGenerator.relative_view("AAPL", "MSFT", 0.05)
        assert "AAPL" in v.description
        assert "MSFT" in v.description

    def test_sector_view_equal_weights(self):
        tickers = ["XOM", "CVX", "COP", "SLB"]
        v = ViewGenerator.sector_view(tickers, 0.10, confidence=0.6)
        assert len(v.weights) == 4
        assert all(abs(w - 0.25) < 1e-6 for w in v.weights)
        assert v.expected_return == 0.10
        assert v.confidence == 0.6


# ---------------------------------------------------------------------------
# PortfolioWeights dataclass
# ---------------------------------------------------------------------------


class TestPortfolioWeightsExtended:
    def test_all_fields(self):
        pw = PortfolioWeights(
            weights={"AAPL": 0.4, "MSFT": 0.6},
            expected_return=0.11,
            expected_volatility=0.15,
            sharpe_ratio=0.47,
            tracking_error=0.05,
            information_ratio=1.2,
            market_weights={"AAPL": 0.5, "MSFT": 0.5},
            view_contribution={"AAPL": -0.01, "MSFT": 0.01},
        )
        assert pw.tracking_error == 0.05
        assert pw.information_ratio == 1.2


# ---------------------------------------------------------------------------
# InvestorView dataclass
# ---------------------------------------------------------------------------


class TestInvestorViewExtended:
    def test_with_description(self):
        v = InvestorView(
            assets=["AAPL"],
            weights=[1.0],
            expected_return=0.10,
            confidence=0.7,
            description="AAPL target $180",
        )
        assert v.description == "AAPL target $180"

    def test_default_description(self):
        v = InvestorView(assets=["AAPL"], weights=[1.0], expected_return=0.10, confidence=0.7)
        assert v.description == ""
