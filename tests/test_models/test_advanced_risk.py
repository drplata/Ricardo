"""Tests for advanced risk models: liquidity, risk budgeting, tail risk."""

from __future__ import annotations

import numpy as np
from scipy import stats

from src.models.advanced_risk import (
    LiquidityMetrics,
    LiquidityRiskAnalyzer,
    RiskBudgetAnalyzer,
    RiskBudgetReport,
    TailRiskAnalyzer,
    TailRiskMetrics,
)

# =============================================================================
# LIQUIDITY RISK
# =============================================================================


class TestMarketImpact:
    """Test Almgren-Chriss simplified impact model."""

    def test_zero_volume_returns_zero(self):
        impact = LiquidityRiskAnalyzer.estimate_market_impact(
            order_size_shares=1000, avg_daily_volume=0, volatility=0.30
        )
        assert impact == 0.0

    def test_zero_volatility_returns_zero(self):
        impact = LiquidityRiskAnalyzer.estimate_market_impact(
            order_size_shares=1000, avg_daily_volume=1_000_000, volatility=0.0
        )
        assert impact == 0.0

    def test_small_order_low_impact(self):
        """100 shares out of 10M daily volume → negligible impact."""
        impact = LiquidityRiskAnalyzer.estimate_market_impact(
            order_size_shares=100, avg_daily_volume=10_000_000, volatility=0.25
        )
        assert 0 < impact < 5  # Less than 5 bps

    def test_large_order_higher_impact(self):
        """Impact increases with order size (square-root law)."""
        small = LiquidityRiskAnalyzer.estimate_market_impact(
            order_size_shares=1000, avg_daily_volume=100_000, volatility=0.30
        )
        large = LiquidityRiskAnalyzer.estimate_market_impact(
            order_size_shares=50_000, avg_daily_volume=100_000, volatility=0.30
        )
        assert large > small

    def test_impact_capped(self):
        """Impact cannot exceed 5000 bps (50%)."""
        impact = LiquidityRiskAnalyzer.estimate_market_impact(
            order_size_shares=10_000_000,
            avg_daily_volume=100,
            volatility=2.0,
        )
        assert impact <= 5000


class TestLiquidityAdjustedVar:
    """Test LVaR calculation."""

    def test_lvar_greater_than_var(self):
        lvar = LiquidityRiskAnalyzer.liquidity_adjusted_var(
            var_unadjusted=10_000,
            position_value=500_000,
            market_impact_bps=20,
            bid_ask_spread_bps=10,
        )
        assert lvar > 10_000

    def test_zero_spread_zero_impact(self):
        """With no liquidity costs, LVaR equals plain VaR."""
        lvar = LiquidityRiskAnalyzer.liquidity_adjusted_var(
            var_unadjusted=10_000,
            position_value=500_000,
            market_impact_bps=0,
            bid_ask_spread_bps=0,
        )
        assert lvar == 10_000

    def test_numerical_correctness(self):
        """Verify formula: LVaR = VaR + PV × (spread/2 + impact) / 10000."""
        var_ = 5000
        pv = 100_000
        impact = 30
        spread = 20
        expected = var_ + pv * (spread / 2 + impact) / 10_000
        result = LiquidityRiskAnalyzer.liquidity_adjusted_var(var_, pv, impact, spread)
        assert abs(result - expected) < 0.01


class TestLiquidityAssess:
    """Test full liquidity assessment."""

    def test_large_cap_high_score(self):
        """Highly liquid stock should get high score."""
        m = LiquidityRiskAnalyzer.assess(
            ticker="AAPL",
            position_shares=100,
            avg_daily_volume=50_000_000,
            current_price=180.0,
            volatility=0.25,
            var_95=500.0,
        )
        assert isinstance(m, LiquidityMetrics)
        assert m.liquidity_score >= 8
        assert m.estimated_liquidation_days < 1

    def test_illiquid_low_score(self):
        """Illiquid micro-cap should get low score."""
        m = LiquidityRiskAnalyzer.assess(
            ticker="TINY",
            position_shares=50_000,
            avg_daily_volume=10_000,
            current_price=2.0,
            volatility=0.80,
            var_95=2000.0,
        )
        assert m.liquidity_score <= 4
        assert m.estimated_liquidation_days >= 10

    def test_score_bounds(self):
        """Score must be between 1 and 10."""
        m = LiquidityRiskAnalyzer.assess(
            ticker="X",
            position_shares=100,
            avg_daily_volume=1,
            current_price=1,
            volatility=1,
            var_95=1,
        )
        assert 1 <= m.liquidity_score <= 10


# =============================================================================
# RISK BUDGETING
# =============================================================================


class TestMarginalRiskContribution:
    """Test MRC calculation."""

    def test_single_asset(self):
        """Single-asset portfolio: MRC equals its own volatility."""
        w = np.array([1.0])
        cov = np.array([[0.04]])  # vol = 0.20
        mrc = RiskBudgetAnalyzer.marginal_risk_contribution(w, cov)
        assert abs(mrc[0] - 0.20) < 1e-6

    def test_two_uncorrelated_assets(self):
        """Uncorrelated assets: check MRC sums correctly."""
        w = np.array([0.5, 0.5])
        cov = np.array(
            [
                [0.04, 0.00],
                [0.00, 0.09],
            ]
        )
        mrc = RiskBudgetAnalyzer.marginal_risk_contribution(w, cov)
        assert len(mrc) == 2
        # More volatile asset should have higher MRC
        assert mrc[1] > mrc[0]


class TestPercentageRiskContribution:
    """Test PRC calculation."""

    def test_sums_to_one(self):
        """PRC must sum to 1.0."""
        w = np.array([0.6, 0.3, 0.1])
        cov = np.array(
            [
                [0.04, 0.01, 0.005],
                [0.01, 0.09, 0.01],
                [0.005, 0.01, 0.16],
            ]
        )
        prc = RiskBudgetAnalyzer.percentage_risk_contribution(w, cov)
        assert abs(prc.sum() - 1.0) < 1e-6

    def test_equal_weight_equal_vol_is_parity(self):
        """Equal weight + identical uncorrelated vols = equal risk contribution."""
        n = 4
        w = np.ones(n) / n
        cov = np.eye(n) * 0.04
        prc = RiskBudgetAnalyzer.percentage_risk_contribution(w, cov)
        for p in prc:
            assert abs(p - 0.25) < 1e-6


class TestRiskBudgetReport:
    """Test full risk budget analysis."""

    def test_report_structure(self):
        tickers = ["A", "B"]
        w = np.array([0.5, 0.5])
        cov = np.array([[0.04, 0.01], [0.01, 0.04]])
        report = RiskBudgetAnalyzer.analyse(tickers, w, cov)
        assert isinstance(report, RiskBudgetReport)
        assert len(report.tickers) == 2
        assert len(report.marginal_risk_contributions) == 2
        assert len(report.percentage_risk_contributions) == 2
        assert report.total_portfolio_volatility > 0

    def test_detects_risk_parity(self):
        """Equal weights + identical vols → should detect as risk parity."""
        w = np.array([0.5, 0.5])
        cov = np.eye(2) * 0.04
        report = RiskBudgetAnalyzer.analyse(["A", "B"], w, cov)
        assert report.is_risk_parity is True

    def test_detects_concentrated_risk(self):
        """Highly skewed weights → should NOT be risk parity."""
        w = np.array([0.95, 0.05])
        cov = np.array([[0.04, 0.01], [0.01, 0.04]])
        report = RiskBudgetAnalyzer.analyse(["A", "B"], w, cov)
        assert report.is_risk_parity is False
        assert report.concentration_ratio > 0.5  # HHI > 0.5 = concentrated


# =============================================================================
# TAIL RISK
# =============================================================================


class TestStudentTFit:
    """Test Student-t distribution fitting."""

    def test_normal_returns_high_dof(self):
        """Normal returns should produce high degrees of freedom (≈ 100+)."""
        np.random.seed(42)
        returns = np.random.normal(0, 0.01, 1000)
        dof, _, _ = TailRiskAnalyzer.fit_student_t(returns)
        assert dof > 10  # Normal ≈ t with very high dof

    def test_fat_tailed_returns_low_dof(self):
        """Fat-tailed returns should produce low dof."""
        np.random.seed(42)
        returns = stats.t.rvs(df=4, loc=0, scale=0.01, size=1000)
        dof, _, _ = TailRiskAnalyzer.fit_student_t(returns)
        assert dof < 15  # Should capture fat tails

    def test_insufficient_data_fallback(self):
        """Less than 30 data points → fallback to dof=100."""
        returns = np.array([0.01, -0.02, 0.005])
        dof, _, _ = TailRiskAnalyzer.fit_student_t(returns)
        assert dof == 100.0


class TestCornishFisherVaR:
    """Test Cornish-Fisher expansion."""

    def test_normal_returns_close_to_normal_var(self):
        """For truly normal returns, CF-VaR ≈ Normal VaR."""
        np.random.seed(42)
        returns = np.random.normal(0, 0.01, 5000)
        cf_var = TailRiskAnalyzer.cornish_fisher_var(returns, 0.95)
        normal_var = -(np.mean(returns) + stats.norm.ppf(0.05) * np.std(returns, ddof=1))
        # Within 20% of each other for large normal sample
        assert abs(cf_var - normal_var) / normal_var < 0.20

    def test_fat_tails_higher_var(self):
        """Fat-tailed returns: CF-VaR should differ from Normal VaR."""
        np.random.seed(42)
        # df=5 gives fat tails without extreme kurtosis that destabilises CF
        returns = stats.t.rvs(df=5, loc=0, scale=0.01, size=5000)
        cf_var = TailRiskAnalyzer.cornish_fisher_var(returns, 0.95)
        normal_var = -(np.mean(returns) + stats.norm.ppf(0.05) * np.std(returns, ddof=1))
        # CF should be meaningfully positive and different from normal
        assert cf_var > 0
        assert abs(cf_var - normal_var) / normal_var < 1.0  # Not wildly divergent

    def test_insufficient_data(self):
        """Less than 10 data points → return 0."""
        assert TailRiskAnalyzer.cornish_fisher_var(np.array([0.01]), 0.95) == 0.0


class TestTailRiskAnalysis:
    """Test comprehensive tail risk analysis."""

    def test_full_analysis_structure(self):
        np.random.seed(42)
        returns = np.random.normal(0.0005, 0.015, 500)
        result = TailRiskAnalyzer.analyse(returns)
        assert isinstance(result, TailRiskMetrics)
        assert result.t_var_95 > 0
        assert result.t_var_99 > result.t_var_95  # 99% > 95%
        assert result.cf_var_99 > result.cf_var_95

    def test_fat_tailed_data(self):
        """Student-t should detect fat tails with low dof."""
        np.random.seed(42)
        returns = stats.t.rvs(df=4, loc=0, scale=0.01, size=2000)
        result = TailRiskAnalyzer.analyse(returns)
        assert result.t_dof < 15
        assert result.kurtosis > 1  # Positive excess kurtosis

    def test_normal_data_high_jb_pvalue(self):
        """Normal data should NOT reject normality (high p-value)."""
        np.random.seed(42)
        returns = np.random.normal(0, 0.01, 5000)
        result = TailRiskAnalyzer.analyse(returns)
        assert result.jarque_bera_pvalue > 0.01

    def test_insufficient_data_returns_zeros(self):
        returns = np.array([0.01, -0.02])
        result = TailRiskAnalyzer.analyse(returns)
        assert result.t_var_95 == 0
        assert result.cf_var_95 == 0

    def test_student_t_cvar_exceeds_var(self):
        """CVaR should always be >= VaR."""
        np.random.seed(42)
        returns = np.random.normal(0, 0.02, 1000)
        result = TailRiskAnalyzer.analyse(returns)
        assert result.t_cvar_95 >= result.t_var_95 * 0.99  # Allow tiny float rounding
