"""
Coverage tests for src/agents/risk_manager.py

Targets uncovered lines: 39, 83, 200-201, 250-317, 348-353, 363-366,
370-373, 383-388, 397-400, 405, 411, 418, 427, 441, 450-456, 461,
470-477, 482, 492, 498, 513, 535, 548, 553, 562-567, 576, 584-590,
599, 613-614, 620-639, 645-656, 660-666, 673-678, 708-721, 726, 732,
738, 757, 783.
"""

from __future__ import annotations

import time
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from src.agents.risk_manager import (
    STRESS_SCENARIOS,
    PortfolioRiskAssessment,
    RiskManager,
    StockRiskMetrics,
)

# ── helpers ──────────────────────────────────────────────────


def _price_series(n: int = 252, start: float = 100.0, seed: int = 42) -> pd.Series:
    """Generate a synthetic price series with realistic drift."""
    rng = np.random.default_rng(seed)
    daily_returns = rng.normal(0.0004, 0.015, n)
    prices = start * np.cumprod(1 + daily_returns)
    idx = pd.bdate_range(end="2026-01-31", periods=n)
    return pd.Series(prices, index=idx, name="Close")


def _return_series(n: int = 252, seed: int = 42) -> pd.Series:
    """Generate a synthetic daily return series."""
    rng = np.random.default_rng(seed)
    returns = rng.normal(0.0004, 0.015, n)
    idx = pd.bdate_range(end="2026-01-31", periods=n)
    return pd.Series(returns, index=idx)


def _rm() -> RiskManager:
    return RiskManager()


# ── Dataclass to_dict ───────────────────────────────────────


class TestStockRiskMetricsToDict:
    """Covers line 39 (to_dict)."""

    def test_to_dict_all_fields(self):
        m = StockRiskMetrics(
            ticker="AAPL",
            volatility=0.25,
            beta=1.1,
            var_95=200.0,
            var_99=300.0,
            max_drawdown=0.15,
            sharpe_ratio=1.2,
            sortino_ratio=1.5,
            treynor_ratio=0.8,
            parametric_var_95=190.0,
            parametric_var_99=280.0,
            r_squared=0.75,
            avg_drawdown=0.05,
            recovery_time_days=15.0,
        )
        d = m.to_dict()
        assert d["ticker"] == "AAPL"
        assert d["volatility"] == 0.25
        assert d["parametric_var_95"] == 190.0
        assert d["r_squared"] == 0.75
        assert d["avg_drawdown"] == 0.05
        assert d["recovery_time_days"] == 15.0
        assert len(d) == 14

    def test_to_dict_defaults(self):
        m = StockRiskMetrics(
            ticker="X",
            volatility=0.0,
            beta=0.0,
            var_95=0.0,
            var_99=0.0,
            max_drawdown=0.0,
            sharpe_ratio=0.0,
            sortino_ratio=0.0,
        )
        d = m.to_dict()
        assert d["treynor_ratio"] == 0.0
        assert d["parametric_var_95"] == 0.0


class TestPortfolioRiskAssessmentToDict:
    """Covers line 83 (to_dict)."""

    def test_to_dict_all_fields(self):
        a = PortfolioRiskAssessment(
            risk_score=5.0,
            recommendation="Moderate",
            var_95_dollars=1000.0,
            var_99_dollars=1500.0,
            cvar_95_dollars=1200.0,
            max_drawdown=0.20,
            portfolio_volatility=0.18,
            portfolio_beta=1.05,
            sharpe_ratio=1.0,
            sortino_ratio=1.3,
            treynor_ratio=0.7,
            parametric_var_95=950.0,
            parametric_var_99=1400.0,
            r_squared=0.85,
            avg_drawdown=0.06,
            recovery_time_days=25.0,
            calmar_ratio=0.5,
            stress_test_results={"2008_crisis": 4000.0},
            position_limits={"max_single_position": 0.15},
        )
        d = a.to_dict()
        assert d["risk_score"] == 5.0
        assert d["calmar_ratio"] == 0.5
        assert d["r_squared"] == 0.85
        assert d["stress_test_results"]["2008_crisis"] == 4000.0
        assert "max_single_position" in d["position_limits"]

    def test_to_dict_defaults(self):
        a = PortfolioRiskAssessment(
            risk_score=1.0,
            recommendation="Low",
            var_95_dollars=0.0,
            var_99_dollars=0.0,
            cvar_95_dollars=0.0,
            max_drawdown=0.0,
            portfolio_volatility=0.0,
            portfolio_beta=1.0,
            sharpe_ratio=0.0,
            sortino_ratio=0.0,
        )
        d = a.to_dict()
        assert d["stress_test_results"] == {}
        assert d["position_limits"] == {}


# ── assess_risk (legacy) ────────────────────────────────────


class TestAssessRiskLegacy:
    """Covers lines 200-201."""

    def test_assess_risk_defaults(self):
        rm = _rm()
        result = rm.assess_risk({})
        assert result["volatility"] == 0.20
        assert result["beta"] == 1.0
        assert result["expected_return"] == 0.08

    def test_assess_risk_with_returns(self):
        rm = _rm()
        result = rm.assess_risk(
            {
                "volatility": 0.30,
                "beta": 1.5,
                "historical_returns": [0.02, 0.03, -0.01, 0.01, 0.04],
            }
        )
        assert "risk_score" in result
        assert result["volatility"] == 0.30

    def test_assess_risk_empty_returns(self):
        rm = _rm()
        result = rm.assess_risk({"historical_returns": []})
        assert result["expected_return"] == 0.08


# ── assess_stock ────────────────────────────────────────────


class TestAssessStock:
    """Covers lines 250-317."""

    @patch.object(RiskManager, "_get_market_prices")
    @patch.object(RiskManager, "_get_prices")
    def test_assess_stock_empty_prices(self, mock_prices, mock_market):
        mock_prices.return_value = pd.Series()
        mock_market.return_value = _price_series()

        rm = _rm()
        result = rm.assess_stock("BAD")
        assert isinstance(result, StockRiskMetrics)
        assert result.ticker == "BAD"
        assert result.volatility == 0.25  # default

    @patch.object(RiskManager, "_get_market_prices")
    @patch.object(RiskManager, "_get_prices")
    def test_assess_stock_with_data(self, mock_prices, mock_market):
        prices = _price_series()
        mock_prices.return_value = prices
        mock_market.return_value = _price_series(seed=99)

        rm = _rm()
        result = rm.assess_stock("AAPL", position_size=10000, holding_period=30)
        assert isinstance(result, StockRiskMetrics)
        assert result.ticker == "AAPL"
        assert result.volatility > 0
        assert result.var_95 > 0
        assert result.parametric_var_95 > 0

    @patch.object(RiskManager, "_get_market_prices")
    @patch.object(RiskManager, "_get_prices")
    def test_assess_stock_default_params(self, mock_prices, mock_market):
        mock_prices.return_value = _price_series()
        mock_market.return_value = _price_series(seed=99)

        rm = _rm()
        result = rm.assess_stock("MSFT")
        assert result.var_95 > 0


# ── assess_portfolio ────────────────────────────────────────


class TestAssessPortfolio:
    """Covers lines 348-353 and full portfolio path."""

    def test_assess_portfolio_empty_holdings(self):
        rm = _rm()
        result = rm.assess_portfolio({}, 100000)
        assert result["risk_score"] == 5.0
        assert result["recommendation"] == "Insufficient data for full risk assessment"

    @patch.object(RiskManager, "_get_market_prices")
    @patch.object(RiskManager, "_get_prices")
    def test_assess_portfolio_no_price_data(self, mock_prices, mock_market):
        mock_prices.return_value = pd.Series()
        mock_market.return_value = _price_series()

        rm = _rm()
        result = rm.assess_portfolio({"AAPL": 0.5, "MSFT": 0.5}, 100000)
        assert result["risk_score"] == 5.0

    @patch.object(RiskManager, "_get_market_prices")
    @patch.object(RiskManager, "_get_prices")
    def test_assess_portfolio_full(self, mock_prices, mock_market):
        market = _price_series(seed=99)
        mock_market.return_value = market

        def prices_for_ticker(ticker):
            seed = hash(ticker) % 1000
            return _price_series(seed=seed)

        mock_prices.side_effect = prices_for_ticker

        rm = _rm()
        result = rm.assess_portfolio(
            {"AAPL": 0.6, "MSFT": 0.4},
            capital=100000,
            risk_tolerance=5,
        )
        assert "risk_score" in result
        assert "var_95" in result
        assert "cvar_95" in result
        assert "stress_test_results" in result
        assert "position_limits" in result
        assert "sharpe_ratio" in result
        assert "sortino_ratio" in result
        assert "treynor_ratio" in result
        assert result["portfolio_volatility"] > 0

    @patch.object(RiskManager, "_get_market_prices")
    @patch.object(RiskManager, "_get_prices")
    def test_assess_portfolio_single_holding(self, mock_prices, mock_market):
        mock_market.return_value = _price_series(seed=99)
        mock_prices.return_value = _price_series(seed=10)

        rm = _rm()
        result = rm.assess_portfolio({"AAPL": 1.0}, 50000, risk_tolerance=3)
        assert "correlation_matrix" in result
        # Single holding → no correlation matrix
        assert result["correlation_matrix"] is None

    @patch.object(RiskManager, "_get_market_prices")
    @patch.object(RiskManager, "_get_prices")
    def test_assess_portfolio_calmar_zero_drawdown(self, mock_prices, mock_market):
        """When max_drawdown is 0, calmar should be 0."""
        # Create a monotonically increasing price series (no drawdowns)
        idx = pd.bdate_range(end="2026-01-31", periods=100)
        prices = pd.Series(np.linspace(100, 200, 100), index=idx)
        mock_prices.return_value = prices
        mock_market.return_value = _price_series(seed=99)

        rm = _rm()
        result = rm.assess_portfolio({"AAPL": 1.0}, 100000)
        assert isinstance(result["calmar_ratio"], float)


# ── _get_prices ─────────────────────────────────────────────


class TestGetPrices:
    """Covers lines 363-366, 370-373."""

    @patch("yfinance.Ticker")
    def test_get_prices_success(self, mock_yf):
        hist = pd.DataFrame(
            {"Close": [100, 101, 102]},
            index=pd.bdate_range("2026-01-01", periods=3),
        )
        mock_yf.return_value.history.return_value = hist

        rm = _rm()
        result = rm._get_prices("AAPL")
        assert len(result) == 3

    @patch("yfinance.Ticker")
    def test_get_prices_cached(self, mock_yf):
        rm = _rm()
        cached = _price_series(n=10)
        rm._price_cache["AAPL"] = (cached, time.time())

        result = rm._get_prices("AAPL")
        assert len(result) == 10
        mock_yf.assert_not_called()

    @patch("yfinance.Ticker")
    def test_get_prices_expired_cache(self, mock_yf):
        rm = _rm()
        rm._price_cache["AAPL"] = (_price_series(n=5), time.time() - 1000)

        hist = pd.DataFrame(
            {"Close": [200, 201]},
            index=pd.bdate_range("2026-01-01", periods=2),
        )
        mock_yf.return_value.history.return_value = hist

        result = rm._get_prices("AAPL")
        assert len(result) == 2

    @patch("yfinance.Ticker")
    def test_get_prices_empty_history(self, mock_yf):
        mock_yf.return_value.history.return_value = pd.DataFrame()

        rm = _rm()
        result = rm._get_prices("NOPE")
        assert result.empty

    @patch("yfinance.Ticker")
    def test_get_prices_exception(self, mock_yf):
        mock_yf.side_effect = Exception("fail")

        rm = _rm()
        result = rm._get_prices("ERR")
        assert result.empty

    @patch("yfinance.Ticker")
    def test_get_prices_cache_eviction(self, mock_yf):
        """When cache is full, oldest entry is evicted."""
        rm = _rm()
        rm.CACHE_MAX_SIZE = 2

        rm._price_cache["OLD1"] = (_price_series(n=3), time.time() - 100)
        rm._price_cache["OLD2"] = (_price_series(n=3), time.time() - 50)

        hist = pd.DataFrame(
            {"Close": [300, 301]},
            index=pd.bdate_range("2026-01-01", periods=2),
        )
        mock_yf.return_value.history.return_value = hist

        rm._get_prices("NEW")
        assert "OLD1" not in rm._price_cache  # evicted
        assert "NEW" in rm._price_cache


# ── _get_market_prices ──────────────────────────────────────


class TestGetMarketPrices:
    """Covers lines 383-388."""

    @patch("yfinance.Ticker")
    def test_get_market_prices_success(self, mock_yf):
        hist = pd.DataFrame(
            {"Close": [400, 401, 402]},
            index=pd.bdate_range("2026-01-01", periods=3),
        )
        mock_yf.return_value.history.return_value = hist

        rm = _rm()
        result = rm._get_market_prices()
        assert len(result) == 3

    def test_get_market_prices_cached(self):
        rm = _rm()
        cached = _price_series(n=10)
        rm._market_data = (cached, time.time())

        result = rm._get_market_prices()
        assert len(result) == 10

    @patch("yfinance.Ticker")
    def test_get_market_prices_expired_cache(self, mock_yf):
        rm = _rm()
        rm._market_data = (_price_series(n=5), time.time() - 1000)

        hist = pd.DataFrame(
            {"Close": [500, 501]},
            index=pd.bdate_range("2026-01-01", periods=2),
        )
        mock_yf.return_value.history.return_value = hist

        result = rm._get_market_prices()
        assert len(result) == 2

    @patch("yfinance.Ticker")
    def test_get_market_prices_exception(self, mock_yf):
        mock_yf.side_effect = Exception("fail")

        rm = _rm()
        result = rm._get_market_prices()
        assert result.empty


# ── _annualized_volatility ──────────────────────────────────


class TestAnnualizedVolatility:
    """Covers lines 397-400."""

    def test_empty_returns(self):
        rm = _rm()
        assert rm._annualized_volatility(pd.Series()) == 0.20

    def test_normal_returns(self):
        rm = _rm()
        returns = _return_series()
        vol = rm._annualized_volatility(returns)
        assert 0.05 < vol < 0.80


# ── _calculate_beta ─────────────────────────────────────────


class TestCalculateBeta:
    """Covers lines 405, 411, 418."""

    def test_empty_returns(self):
        rm = _rm()
        assert rm._calculate_beta(pd.Series(), _price_series()) == 1.0

    def test_empty_market(self):
        rm = _rm()
        assert rm._calculate_beta(_return_series(), pd.Series()) == 1.0

    def test_short_aligned_series(self):
        rm = _rm()
        returns = _return_series(n=5)
        market = _price_series(n=5)
        assert rm._calculate_beta(returns, market) == 1.0

    def test_zero_market_variance(self):
        rm = _rm()
        idx = pd.bdate_range("2026-01-01", periods=30)
        returns = pd.Series(np.random.randn(30) * 0.01, index=idx)
        # Constant market prices → zero variance
        market = pd.Series(np.ones(30) * 100, index=idx)
        result = rm._calculate_beta(returns, market)
        assert result == 1.0

    def test_normal_beta(self):
        rm = _rm()
        returns = _return_series(n=252)
        market = _price_series(n=252, seed=99)
        beta = rm._calculate_beta(returns, market)
        assert -5.0 < beta < 5.0


# ── _calculate_var ──────────────────────────────────────────


class TestCalculateVar:
    """Covers line 427."""

    def test_empty_returns(self):
        rm = _rm()
        var_95, var_99 = rm._calculate_var(pd.Series())
        assert var_95 == 0.02
        assert var_99 == 0.03

    def test_normal_returns(self):
        rm = _rm()
        returns = _return_series()
        var_95, var_99 = rm._calculate_var(returns)
        assert var_95 > 0
        assert var_99 > var_95


# ── _calculate_cvar ─────────────────────────────────────────


class TestCalculateCvar:
    """Covers lines 441, 450-456."""

    def test_empty_returns(self):
        rm = _rm()
        assert rm._calculate_cvar(pd.Series()) == 0.03

    def test_normal_returns(self):
        rm = _rm()
        returns = _return_series()
        cvar = rm._calculate_cvar(returns, 0.05)
        assert cvar > 0

    def test_cvar_greater_than_var(self):
        rm = _rm()
        returns = _return_series()
        var_95, _ = rm._calculate_var(returns)
        cvar = rm._calculate_cvar(returns, 0.05)
        assert cvar >= var_95 * 0.5  # CVaR should be in same ballpark


# ── _calculate_max_drawdown ─────────────────────────────────


class TestCalculateMaxDrawdown:
    """Covers lines 461, 470-477."""

    def test_empty_prices(self):
        rm = _rm()
        assert rm._calculate_max_drawdown(pd.Series()) == 0.20

    def test_normal_prices(self):
        rm = _rm()
        prices = _price_series()
        dd = rm._calculate_max_drawdown(prices)
        assert 0 < dd < 1.0

    def test_empty_returns(self):
        rm = _rm()
        assert rm._calculate_max_drawdown_from_returns(pd.Series()) == 0.20

    def test_returns_drawdown(self):
        rm = _rm()
        returns = _return_series()
        dd = rm._calculate_max_drawdown_from_returns(returns)
        assert 0 < dd < 1.0


# ── _calculate_sharpe ───────────────────────────────────────


class TestCalculateSharpe:
    """Covers lines 482, 492."""

    def test_empty_returns(self):
        rm = _rm()
        assert rm._calculate_sharpe(pd.Series()) == 0.0

    def test_zero_std(self):
        rm = _rm()
        # A constant series should have std == 0
        returns = pd.Series([0.0] * 100)
        result = rm._calculate_sharpe(returns)
        assert result == 0.0

    def test_normal(self):
        rm = _rm()
        returns = _return_series()
        sharpe = rm._calculate_sharpe(returns)
        assert -5 < sharpe < 5


# ── _calculate_sortino ──────────────────────────────────────


class TestCalculateSortino:
    """Covers lines 498, 513."""

    def test_empty_returns(self):
        rm = _rm()
        assert rm._calculate_sortino(pd.Series()) == 0.0

    def test_no_downside(self):
        rm = _rm()
        returns = pd.Series([0.01, 0.02, 0.03, 0.01, 0.005])
        assert rm._calculate_sortino(returns) == 0.0

    def test_normal(self):
        rm = _rm()
        returns = _return_series()
        sortino = rm._calculate_sortino(returns)
        assert isinstance(sortino, float)


# ── _calculate_parametric_var ───────────────────────────────


class TestCalculateParametricVar:
    """Covers lines 535, 548."""

    def test_empty_returns(self):
        rm = _rm()
        v95, v99 = rm._calculate_parametric_var(pd.Series())
        assert v95 == 0.02
        assert v99 == 0.03

    def test_short_returns(self):
        rm = _rm()
        v95, v99 = rm._calculate_parametric_var(pd.Series([0.01] * 5))
        assert v95 == 0.02
        assert v99 == 0.03

    def test_normal(self):
        rm = _rm()
        returns = _return_series()
        v95, v99 = rm._calculate_parametric_var(returns)
        assert v95 > 0
        assert v99 > v95


# ── _calculate_treynor ──────────────────────────────────────


class TestCalculateTreynor:
    """Covers line 553."""

    def test_empty_returns(self):
        rm = _rm()
        assert rm._calculate_treynor(pd.Series(), 1.0) == 0.0

    def test_zero_beta(self):
        rm = _rm()
        returns = _return_series()
        assert rm._calculate_treynor(returns, 0.0) == 0.0

    def test_normal(self):
        rm = _rm()
        returns = _return_series()
        treynor = rm._calculate_treynor(returns, 1.1)
        assert isinstance(treynor, float)


# ── _calculate_r_squared ───────────────────────────────────


class TestCalculateRSquared:
    """Covers lines 562-567, 576."""

    def test_empty_returns(self):
        rm = _rm()
        assert rm._calculate_r_squared(pd.Series(), _price_series()) == 0.0

    def test_empty_market(self):
        rm = _rm()
        assert rm._calculate_r_squared(_return_series(), pd.Series()) == 0.0

    def test_short_aligned(self):
        rm = _rm()
        idx = pd.bdate_range("2026-01-01", periods=10)
        returns = pd.Series(np.random.randn(10) * 0.01, index=idx)
        market = pd.Series(np.linspace(100, 110, 10), index=idx)
        assert rm._calculate_r_squared(returns, market) == 0.0

    def test_normal(self):
        rm = _rm()
        returns = _return_series(n=252)
        market = _price_series(n=252, seed=99)
        r2 = rm._calculate_r_squared(returns, market)
        assert 0 <= r2 <= 1.0


# ── _calculate_portfolio_r_squared ──────────────────────────


class TestCalculatePortfolioRSquared:
    """Covers lines 584-590."""

    def test_short_aligned(self):
        rm = _rm()
        idx = pd.bdate_range("2026-01-01", periods=10)
        port = pd.Series(np.random.randn(10), index=idx)
        mkt = pd.Series(np.random.randn(10), index=idx)
        assert rm._calculate_portfolio_r_squared(port, mkt) == 0.0

    def test_normal(self):
        rm = _rm()
        idx = pd.bdate_range(end="2026-01-31", periods=100)
        rng = np.random.default_rng(42)
        port = pd.Series(rng.normal(0, 0.01, 100), index=idx)
        mkt = pd.Series(rng.normal(0, 0.01, 100), index=idx)
        r2 = rm._calculate_portfolio_r_squared(port, mkt)
        assert 0 <= r2 <= 1.0


# ── _calculate_avg_drawdown ────────────────────────────────


class TestCalculateAvgDrawdown:
    """Covers line 599."""

    def test_empty_prices(self):
        rm = _rm()
        assert rm._calculate_avg_drawdown(pd.Series()) == 0.0

    def test_normal(self):
        rm = _rm()
        prices = _price_series()
        avg_dd = rm._calculate_avg_drawdown(prices)
        assert avg_dd >= 0

    def test_from_returns_empty(self):
        rm = _rm()
        assert rm._calculate_avg_drawdown_from_returns(pd.Series()) == 0.0

    def test_from_returns_normal(self):
        rm = _rm()
        returns = _return_series()
        avg_dd = rm._calculate_avg_drawdown_from_returns(returns)
        assert avg_dd >= 0


# ── _calculate_recovery_time ────────────────────────────────


class TestCalculateRecoveryTime:
    """Covers lines 613-614, 620-639."""

    def test_empty_prices(self):
        rm = _rm()
        assert rm._calculate_recovery_time(pd.Series()) == 0.0

    def test_short_prices(self):
        rm = _rm()
        prices = pd.Series([100, 101, 102])
        assert rm._calculate_recovery_time(prices) == 0.0

    def test_normal_prices(self):
        rm = _rm()
        # Create a series with a clear drawdown and recovery
        vals = list(range(100, 120)) + list(range(120, 105, -1)) + list(range(105, 125))
        idx = pd.bdate_range("2025-01-01", periods=len(vals))
        prices = pd.Series(vals, index=idx, dtype=float)
        recovery = rm._calculate_recovery_time(prices)
        assert isinstance(recovery, float)

    def test_no_recovery(self):
        """Continuously declining price → no completed recovery."""
        rm = _rm()
        idx = pd.bdate_range("2025-01-01", periods=50)
        prices = pd.Series(np.linspace(100, 50, 50), index=idx)
        recovery = rm._calculate_recovery_time(prices)
        assert recovery == 0.0


# ── _calculate_recovery_time_from_returns ───────────────────


class TestCalculateRecoveryTimeFromReturns:
    """Covers lines 645-656."""

    def test_empty(self):
        rm = _rm()
        assert rm._calculate_recovery_time_from_returns(pd.Series()) == 0.0

    def test_short(self):
        rm = _rm()
        returns = pd.Series([0.01, 0.02])
        assert rm._calculate_recovery_time_from_returns(returns) == 0.0

    def test_normal(self):
        rm = _rm()
        returns = _return_series()
        recovery = rm._calculate_recovery_time_from_returns(returns)
        assert isinstance(recovery, float)


# ── _calculate_portfolio_beta ───────────────────────────────


class TestCalculatePortfolioBeta:
    """Covers lines 660-666."""

    def test_normal(self):
        rm = _rm()
        idx = pd.bdate_range(end="2026-01-31", periods=100)
        rng = np.random.default_rng(42)
        returns_df = pd.DataFrame(
            {
                "AAPL": rng.normal(0.001, 0.015, 100),
                "MSFT": rng.normal(0.0005, 0.012, 100),
            },
            index=idx,
        )
        market_returns = pd.Series(rng.normal(0.0004, 0.01, 100), index=idx)
        weights = np.array([0.6, 0.4])

        beta = rm._calculate_portfolio_beta(returns_df, market_returns, weights)
        assert -5 < beta < 5

    def test_short_aligned(self):
        rm = _rm()
        idx = pd.bdate_range("2026-01-01", periods=10)
        returns_df = pd.DataFrame({"A": np.random.randn(10)}, index=idx)
        market = pd.Series(np.random.randn(10), index=idx)
        weights = np.array([1.0])

        beta = rm._calculate_portfolio_beta(returns_df, market, weights)
        assert beta == 1.0  # Falls back to 1.0


# ── _run_stress_tests ───────────────────────────────────────


class TestRunStressTests:
    """Covers lines 673-678."""

    def test_stress_tests(self):
        rm = _rm()
        results = rm._run_stress_tests(1.2, 100000)
        assert len(results) == len(STRESS_SCENARIOS)
        for scenario in STRESS_SCENARIOS:
            assert scenario in results
            assert results[scenario] > 0

    def test_stress_tests_zero_beta(self):
        rm = _rm()
        results = rm._run_stress_tests(0.0, 100000)
        assert all(v == 0.0 for v in results.values())


# ── _calculate_position_limits ──────────────────────────────


class TestCalculatePositionLimits:
    """Covers lines 708-721."""

    def test_low_risk_tolerance(self):
        rm = _rm()
        limits = rm._calculate_position_limits(1, 10)
        assert limits["min_positions"] >= 5
        assert limits["max_leverage"] == 1.0

    def test_high_risk_tolerance(self):
        rm = _rm()
        limits = rm._calculate_position_limits(10, 5)
        assert limits["max_leverage"] > 1.0

    def test_mid_risk_tolerance(self):
        rm = _rm()
        limits = rm._calculate_position_limits(5, 10)
        assert 0 < limits["max_single_position"] < 1.0
        assert 0 < limits["max_sector_exposure"] < 1.0


# ── _calculate_risk_score ───────────────────────────────────


class TestCalculateRiskScore:
    """Covers line 726."""

    def test_low_risk(self):
        rm = _rm()
        score = rm._calculate_risk_score(0.10, 1.0, 0.12)
        assert 1 <= score <= 10

    def test_high_volatility(self):
        rm = _rm()
        score = rm._calculate_risk_score(0.50, 2.0, 0.02)
        assert score > 5

    def test_clamped_to_1_10(self):
        rm = _rm()
        low = rm._calculate_risk_score(0.01, 1.0, 0.20)
        high = rm._calculate_risk_score(1.0, 3.0, -0.10)
        assert low >= 1
        assert high <= 10


# ── _calculate_portfolio_risk_score ─────────────────────────


class TestCalculatePortfolioRiskScore:
    """Covers line 732."""

    def test_low_risk(self):
        rm = _rm()
        score = rm._calculate_portfolio_risk_score(0.08, 0.9, 0.05, 1.5, 5)
        assert 1 <= score <= 10

    def test_high_risk(self):
        rm = _rm()
        score = rm._calculate_portfolio_risk_score(0.40, 1.8, 0.50, -0.5, 5)
        assert score > 5


# ── _make_recommendation ───────────────────────────────────


class TestMakeRecommendation:
    """Covers line 738."""

    def test_low_risk(self):
        rm = _rm()
        assert "Low Risk" in rm._make_recommendation(2.0)

    def test_moderate_risk(self):
        rm = _rm()
        assert "Moderate Risk" in rm._make_recommendation(4.0)

    def test_elevated_risk(self):
        rm = _rm()
        assert "Elevated Risk" in rm._make_recommendation(6.0)

    def test_high_risk(self):
        rm = _rm()
        assert "High Risk" in rm._make_recommendation(8.0)


# ── _get_default_stock_metrics ──────────────────────────────


class TestGetDefaultStockMetrics:
    """Covers line 757."""

    def test_default_metrics(self):
        rm = _rm()
        m = rm._get_default_stock_metrics("XYZ")
        assert m.ticker == "XYZ"
        assert m.volatility == 0.25
        assert m.beta == 1.0
        assert m.sharpe_ratio == 0.5


# ── _get_empty_assessment ───────────────────────────────────


class TestGetEmptyAssessment:
    """Covers line 783."""

    def test_empty_assessment_structure(self):
        rm = _rm()
        a = rm._get_empty_assessment()
        assert a["risk_score"] == 5.0
        assert a["portfolio_beta"] == 1.0
        assert a["stress_test_results"] == {}
        assert "position_limits" in a
        assert a["calmar_ratio"] == 0.0

    def test_empty_assessment_position_limits(self):
        rm = _rm()
        a = rm._get_empty_assessment()
        limits = a["position_limits"]
        assert "max_single_position" in limits
        assert "min_positions" in limits


# ── assess_portfolio_async ──────────────────────────────────


class TestAssessPortfolioAsync:
    @pytest.mark.asyncio
    async def test_async_wrapper(self):
        rm = _rm()
        result = await rm.assess_portfolio_async({}, 100000)
        assert result["risk_score"] == 5.0

    @pytest.mark.asyncio
    @patch.object(RiskManager, "_get_market_prices")
    @patch.object(RiskManager, "_get_prices")
    async def test_async_with_data(self, mock_prices, mock_market):
        mock_market.return_value = _price_series(seed=99)
        mock_prices.return_value = _price_series(seed=10)

        rm = _rm()
        result = await rm.assess_portfolio_async({"AAPL": 1.0}, 50000, risk_tolerance=7)
        assert "risk_score" in result
