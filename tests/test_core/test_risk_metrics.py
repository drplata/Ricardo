"""Tests for src/core/risk_metrics.py"""

import numpy as np
import pandas as pd
import pytest

from src.core.risk_metrics import (
    RiskMetrics,
    RiskMetricsConfig,
    calculate_beta,
    calculate_cvar,
    calculate_drawdown,
    calculate_sharpe_ratio,
    calculate_value_at_risk,
)


@pytest.fixture
def returns():
    np.random.seed(42)
    return pd.Series(np.random.randn(252) * 0.01)  # ~1% daily vol


@pytest.fixture
def rm():
    return RiskMetrics()


# ──────── Config ────────


class TestRiskMetricsConfig:
    def test_defaults(self):
        from src.config.constants import RISK_FREE_RATE

        c = RiskMetricsConfig()
        assert c.risk_free_rate == RISK_FREE_RATE
        assert c.trading_days == 252
        assert c.confidence_level == 0.95

    def test_custom(self):
        c = RiskMetricsConfig(risk_free_rate=0.04, trading_days=260, confidence_level=0.99)
        assert c.risk_free_rate == 0.04
        assert c.trading_days == 260


# ──────── Sharpe Ratio ────────


class TestSharpeRatio:
    def test_basic(self, rm, returns):
        sr = rm.sharpe_ratio(returns)
        assert isinstance(sr, float)
        assert -5 < sr < 5

    def test_empty_returns(self, rm):
        assert rm.sharpe_ratio([]) == 0.0

    def test_zero_std(self, rm):
        # Constant returns have zero std in np but float imprecision can vary
        result = rm.sharpe_ratio(np.zeros(100))
        assert result == 0.0

    def test_custom_risk_free(self, rm, returns):
        sr1 = rm.sharpe_ratio(returns, risk_free_rate=0.0)
        sr2 = rm.sharpe_ratio(returns, risk_free_rate=0.10)
        assert sr1 > sr2

    def test_not_annualized(self, rm, returns):
        sr = rm.sharpe_ratio(returns, annualize=False)
        assert isinstance(sr, float)

    def test_numpy_input(self, rm):
        np.random.seed(0)
        arr = np.random.randn(100) * 0.01
        assert isinstance(rm.sharpe_ratio(arr), float)


# ──────── Value at Risk ────────


class TestVaR:
    def test_historical(self, rm, returns):
        var = rm.value_at_risk(returns)
        assert var > 0

    def test_parametric(self, rm, returns):
        var = rm.value_at_risk(returns, method="parametric")
        assert var > 0

    def test_empty(self, rm):
        assert rm.value_at_risk([]) == 0.0

    def test_higher_confidence_higher_var(self, rm, returns):
        var95 = rm.value_at_risk(returns, 0.95)
        var99 = rm.value_at_risk(returns, 0.99)
        assert var99 >= var95

    def test_parametric_zero_std(self, rm):
        assert rm.value_at_risk([0.0] * 50, method="parametric") == 0.0


# ──────── CVaR ────────


class TestCVaR:
    def test_basic(self, rm, returns):
        cvar = rm.conditional_var(returns)
        assert cvar > 0

    def test_cvar_gte_var(self, rm, returns):
        var = rm.value_at_risk(returns, 0.95)
        cvar = rm.conditional_var(returns, 0.95)
        assert cvar >= var or abs(cvar - var) < 1e-10

    def test_empty(self, rm):
        assert rm.conditional_var([]) == 0.0


# ──────── Beta ────────


class TestBeta:
    def test_market_beta_is_1(self, rm):
        np.random.seed(0)
        market = np.random.randn(200) * 0.01
        beta_val = rm.beta(market, market)
        assert abs(beta_val - 1.0) < 0.05

    def test_empty(self, rm):
        assert rm.beta([], []) == 1.0

    def test_zero_variance_market(self, rm):
        stock = np.random.randn(100) * 0.01
        market = np.zeros(100)
        assert rm.beta(stock, market) == 1.0


# ──────── Max Drawdown ────────


class TestMaxDrawdown:
    def test_basic(self, rm, returns):
        dd, peak, trough = rm.max_drawdown(returns)
        assert dd <= 0
        assert peak <= trough

    def test_empty(self, rm):
        dd, p, t = rm.max_drawdown([])
        assert dd == 0.0

    def test_always_up(self, rm):
        returns = np.array([0.01] * 50)
        dd, _, _ = rm.max_drawdown(returns)
        assert abs(dd) < 1e-10  # No drawdown


# ──────── Sortino ────────


class TestSortino:
    def test_basic(self, rm, returns):
        s = rm.sortino_ratio(returns)
        assert isinstance(s, float)

    def test_empty(self, rm):
        assert rm.sortino_ratio([]) == 0.0

    def test_no_downside(self, rm):
        up_only = np.array([0.01] * 50)
        assert rm.sortino_ratio(up_only) == float("inf")

    def test_not_annualized(self, rm, returns):
        s = rm.sortino_ratio(returns, annualize=False)
        assert isinstance(s, float)


# ──────── Information Ratio ────────


class TestInformationRatio:
    def test_basic(self, rm, returns):
        np.random.seed(1)
        benchmark = pd.Series(np.random.randn(252) * 0.008)
        ir = rm.information_ratio(returns, benchmark)
        assert isinstance(ir, float)

    def test_empty(self, rm):
        assert rm.information_ratio([], []) == 0.0

    def test_identical_returns(self, rm, returns):
        ir = rm.information_ratio(returns, returns)
        assert ir == 0.0

    def test_not_annualized(self, rm, returns):
        np.random.seed(1)
        bench = np.random.randn(252) * 0.008
        ir = rm.information_ratio(returns, bench, annualize=False)
        assert isinstance(ir, float)


# ──────── Calculate All ────────


class TestCalculateAll:
    def test_basic(self, rm, returns):
        result = rm.calculate_all(returns)
        assert "sharpe_ratio" in result
        assert "sortino_ratio" in result
        assert "var_95" in result
        assert "var_99" in result
        assert "cvar_95" in result
        assert "max_drawdown" in result
        assert "volatility" in result
        assert "beta" not in result

    def test_with_market(self, rm, returns):
        np.random.seed(1)
        market = np.random.randn(252) * 0.008
        result = rm.calculate_all(returns, market)
        assert "beta" in result
        assert "information_ratio" in result


# ──────── Legacy wrappers ────────


class TestLegacyWrappers:
    def test_sharpe(self, returns):
        assert isinstance(calculate_sharpe_ratio(returns), float)

    def test_var(self, returns):
        assert isinstance(calculate_value_at_risk(returns), float)

    def test_beta(self):
        np.random.seed(0)
        s = np.random.randn(100) * 0.01
        m = np.random.randn(100) * 0.01
        assert isinstance(calculate_beta(s, m), float)

    def test_drawdown(self, returns):
        assert isinstance(calculate_drawdown(returns), float)

    def test_cvar(self, returns):
        assert isinstance(calculate_cvar(returns), float)
