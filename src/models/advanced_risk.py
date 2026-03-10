"""
Advanced Risk Models

Fills audit gaps in risk management:
- Liquidity risk analysis (volume, market impact, Liquidity-adjusted VaR)
- Risk budgeting (marginal risk contribution, risk parity)
- Tail risk modelling (Student-t VaR, Cornish-Fisher expansion)

All functions accept numpy arrays for consistency with the existing
risk_metrics module.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
from scipy import stats

from src.config.constants import TRADING_DAYS_PER_YEAR

logger = logging.getLogger(__name__)


# =============================================================================
# LIQUIDITY RISK
# =============================================================================


@dataclass
class LiquidityMetrics:
    """Liquidity risk assessment for a single instrument."""

    ticker: str
    avg_daily_volume: float  # Shares
    avg_daily_dollar_volume: float  # USD
    position_pct_of_volume: float  # Position size as % of ADV
    estimated_liquidation_days: float  # Days to unwind at 10% ADV
    market_impact_bps: float  # Estimated market impact in basis points
    liquidity_adjusted_var: float  # LVaR (VaR + liquidation cost)
    liquidity_score: float  # 1-10, higher = more liquid


class LiquidityRiskAnalyzer:
    """
    Analyse liquidity risk for positions and portfolios.

    Uses volume-based metrics and simplified market impact models
    (Almgren-Chriss framework simplified for retail).
    """

    # Maximum % of average daily volume a single order should represent
    MAX_ORDER_PCT_ADV = 0.10  # 10%
    # Max participation target for liquidation estimation
    LIQUIDATION_PARTICIPATION_RATE = 0.10  # 10% of ADV

    @staticmethod
    def estimate_market_impact(
        order_size_shares: float,
        avg_daily_volume: float,
        volatility: float,
        participation_rate: float = 0.10,
    ) -> float:
        """
        Estimate market impact in basis points using square-root model.

        Based on Almgren & Chriss (2001) simplified:
        Impact ≈ σ × √(Q / V) × 10000

        Args:
            order_size_shares: Number of shares to trade
            avg_daily_volume: Average daily volume
            volatility: Annualised volatility (decimal)
            participation_rate: Fraction of ADV to participate (for multi-day)

        Returns:
            Estimated impact in basis points
        """
        if avg_daily_volume <= 0 or volatility <= 0:
            return 0.0

        daily_vol = volatility / np.sqrt(TRADING_DAYS_PER_YEAR)
        volume_fraction = order_size_shares / avg_daily_volume
        impact_bps = daily_vol * np.sqrt(volume_fraction) * 10_000

        return float(np.clip(impact_bps, 0, 5000))  # Cap at 50%

    @staticmethod
    def liquidity_adjusted_var(
        var_unadjusted: float,
        position_value: float,
        market_impact_bps: float,
        bid_ask_spread_bps: float = 10.0,
    ) -> float:
        """
        Calculate Liquidity-adjusted VaR (LVaR).

        LVaR = VaR + Exogenous Liquidity Cost
        Exogenous cost = position_value × (spread/2 + impact) / 10000

        Args:
            var_unadjusted: Standard VaR (positive = loss amount)
            position_value: Total position value in USD
            market_impact_bps: Estimated market impact
            bid_ask_spread_bps: Bid-ask spread in basis points

        Returns:
            Liquidity-adjusted VaR
        """
        liq_cost = position_value * (bid_ask_spread_bps / 2 + market_impact_bps) / 10_000
        return var_unadjusted + liq_cost

    @classmethod
    def assess(
        cls,
        ticker: str,
        position_shares: float,
        avg_daily_volume: float,
        current_price: float,
        volatility: float,
        var_95: float,
    ) -> LiquidityMetrics:
        """
        Full liquidity assessment for a position.

        Args:
            ticker: Ticker symbol
            position_shares: Shares held
            avg_daily_volume: Average daily volume
            current_price: Current price per share
            volatility: Annualised volatility
            var_95: 95% VaR (unadjusted, positive = loss)

        Returns:
            LiquidityMetrics
        """
        position_value = position_shares * current_price
        adv_dollars = avg_daily_volume * current_price

        pct_of_volume = (position_shares / avg_daily_volume * 100) if avg_daily_volume > 0 else 100
        liq_days = (
            position_shares / (avg_daily_volume * cls.LIQUIDATION_PARTICIPATION_RATE)
            if avg_daily_volume > 0
            else 999
        )
        impact_bps = cls.estimate_market_impact(position_shares, avg_daily_volume, volatility)
        l_var = cls.liquidity_adjusted_var(var_95, position_value, impact_bps)

        # Liquidity score 1-10 (heuristic)
        if adv_dollars >= 100_000_000:
            base_score = 10
        elif adv_dollars >= 10_000_000:
            base_score = 8
        elif adv_dollars >= 1_000_000:
            base_score = 6
        elif adv_dollars >= 100_000:
            base_score = 4
        else:
            base_score = 2

        # Penalise if position is large relative to volume
        if pct_of_volume > 50:
            base_score -= 3
        elif pct_of_volume > 20:
            base_score -= 2
        elif pct_of_volume > 5:
            base_score -= 1

        return LiquidityMetrics(
            ticker=ticker,
            avg_daily_volume=avg_daily_volume,
            avg_daily_dollar_volume=adv_dollars,
            position_pct_of_volume=round(pct_of_volume, 2),
            estimated_liquidation_days=round(liq_days, 1),
            market_impact_bps=round(impact_bps, 2),
            liquidity_adjusted_var=round(l_var, 2),
            liquidity_score=max(1, min(10, base_score)),
        )


# =============================================================================
# RISK BUDGETING
# =============================================================================


@dataclass
class RiskBudgetReport:
    """Risk contribution analysis for a portfolio."""

    tickers: list[str]
    weights: list[float]
    marginal_risk_contributions: list[float]  # ΔVol per 1% weight change
    percentage_risk_contributions: list[float]  # % of total portfolio vol
    total_portfolio_volatility: float
    is_risk_parity: bool  # True if contributions are approximately equal
    concentration_ratio: float  # HHI of risk contributions (0-1)


class RiskBudgetAnalyzer:
    """
    Decompose portfolio risk into per-asset contributions.

    Implements:
    - Marginal Risk Contribution (MRC)
    - Percentage Risk Contribution (PRC)
    - Risk parity detection
    """

    @staticmethod
    def marginal_risk_contribution(
        weights: np.ndarray,
        cov_matrix: np.ndarray,
    ) -> np.ndarray:
        """
        Calculate marginal risk contribution of each asset.

        MRC_i = (Σ × w)_i / σ_p

        Args:
            weights: Portfolio weights (N,)
            cov_matrix: Annualised covariance matrix (N, N)

        Returns:
            Array of marginal risk contributions
        """
        portfolio_var = float(weights.T @ cov_matrix @ weights)
        portfolio_vol = np.sqrt(portfolio_var) if portfolio_var > 0 else 1e-10
        mrc = (cov_matrix @ weights) / portfolio_vol
        return mrc

    @staticmethod
    def percentage_risk_contribution(
        weights: np.ndarray,
        cov_matrix: np.ndarray,
    ) -> np.ndarray:
        """
        Calculate percentage risk contribution of each asset.

        PRC_i = w_i × MRC_i / σ_p

        Returns:
            Array that sums to 1.0 (each element = fraction of total risk)
        """
        portfolio_var = float(weights.T @ cov_matrix @ weights)

        # Risk contribution = w_i × (Σw)_i / σ_p²
        risk_contrib = (
            weights * (cov_matrix @ weights) / portfolio_var if portfolio_var > 0 else weights
        )
        return risk_contrib

    @classmethod
    def analyse(
        cls,
        tickers: list[str],
        weights: np.ndarray,
        cov_matrix: np.ndarray,
    ) -> RiskBudgetReport:
        """
        Full risk budget analysis.

        Args:
            tickers: List of ticker symbols
            weights: Portfolio weights array
            cov_matrix: Annualised covariance matrix

        Returns:
            RiskBudgetReport
        """
        weights = np.asarray(weights, dtype=float)
        cov_matrix = np.asarray(cov_matrix, dtype=float)

        mrc = cls.marginal_risk_contribution(weights, cov_matrix)
        prc = cls.percentage_risk_contribution(weights, cov_matrix)

        portfolio_vol = float(np.sqrt(weights.T @ cov_matrix @ weights))

        # Risk parity: all PRC values within 20% of equal
        n = len(weights)
        equal_share = 1.0 / n if n > 0 else 1.0
        is_parity = all(abs(p - equal_share) < 0.20 * equal_share for p in prc) if n > 0 else True

        # HHI concentration ratio
        hhi = float(np.sum(prc**2))

        return RiskBudgetReport(
            tickers=list(tickers),
            weights=[round(w, 4) for w in weights],
            marginal_risk_contributions=[round(float(m), 6) for m in mrc],
            percentage_risk_contributions=[round(float(p), 4) for p in prc],
            total_portfolio_volatility=round(portfolio_vol, 6),
            is_risk_parity=is_parity,
            concentration_ratio=round(hhi, 4),
        )


# =============================================================================
# TAIL RISK
# =============================================================================


@dataclass
class TailRiskMetrics:
    """Tail risk analysis results."""

    # Student-t distribution fit
    t_dof: float  # Degrees of freedom (lower = fatter tails)
    t_var_95: float  # VaR at 95% using Student-t
    t_var_99: float  # VaR at 99% using Student-t
    t_cvar_95: float  # CVaR at 95% using Student-t

    # Cornish-Fisher expansion
    cf_var_95: float  # Cornish-Fisher adjusted VaR at 95%
    cf_var_99: float  # Cornish-Fisher adjusted VaR at 99%

    # Distribution shape
    skewness: float
    kurtosis: float  # Excess kurtosis (normal = 0)
    jarque_bera_stat: float
    jarque_bera_pvalue: float  # p < 0.05 → reject normality

    # Normal VaR for comparison
    normal_var_95: float
    normal_var_99: float


class TailRiskAnalyzer:
    """
    Model tail risk using fat-tailed distributions.

    Goes beyond simple empirical VaR/CVaR by fitting
    Student-t distributions and applying Cornish-Fisher
    adjustments for skewness and kurtosis.
    """

    @staticmethod
    def fit_student_t(returns: np.ndarray) -> tuple[float, float, float]:
        """
        Fit Student-t distribution to returns.

        Returns:
            (degrees_of_freedom, loc, scale)
        """
        returns = returns[np.isfinite(returns)]
        if len(returns) < 30:
            # Not enough data — fall back to normal-like
            return 100.0, float(np.mean(returns)), float(np.std(returns))

        try:
            dof, loc, scale = stats.t.fit(returns)
            # Sanity-check: dof should be > 2 for finite variance
            dof = max(2.01, min(dof, 200))
            return dof, loc, scale
        except Exception:
            return 100.0, float(np.mean(returns)), float(np.std(returns))

    @staticmethod
    def cornish_fisher_var(
        returns: np.ndarray,
        confidence: float = 0.95,
    ) -> float:
        """
        Cornish-Fisher expansion for VaR.

        Adjusts the normal quantile for skewness and excess kurtosis:
        z_cf = z + (z²-1)S/6 + (z³-3z)K/24 - (2z³-5z)S²/36

        where S = skewness, K = excess kurtosis, z = normal quantile.

        Returns:
            Cornish-Fisher adjusted VaR (positive = loss)
        """
        returns = returns[np.isfinite(returns)]
        if len(returns) < 10:
            return 0.0

        z = stats.norm.ppf(1 - confidence)
        s = float(stats.skew(returns))
        k = float(stats.kurtosis(returns))  # Excess kurtosis

        z_cf = z + (z**2 - 1) * s / 6 + (z**3 - 3 * z) * k / 24 - (2 * z**3 - 5 * z) * s**2 / 36

        mu = np.mean(returns)
        sigma = np.std(returns, ddof=1)

        return float(-(mu + z_cf * sigma))  # Positive = loss

    @classmethod
    def analyse(cls, returns: np.ndarray) -> TailRiskMetrics:
        """
        Comprehensive tail risk analysis.

        Args:
            returns: Array of periodic returns (daily recommended)

        Returns:
            TailRiskMetrics
        """
        returns = np.asarray(returns, dtype=float)
        returns = returns[np.isfinite(returns)]

        if len(returns) < 10:
            return TailRiskMetrics(
                t_dof=100,
                t_var_95=0,
                t_var_99=0,
                t_cvar_95=0,
                cf_var_95=0,
                cf_var_99=0,
                skewness=0,
                kurtosis=0,
                jarque_bera_stat=0,
                jarque_bera_pvalue=1,
                normal_var_95=0,
                normal_var_99=0,
            )

        mu = float(np.mean(returns))
        sigma = float(np.std(returns, ddof=1))

        # ── Normal VaR ──
        normal_var_95 = float(-(mu + stats.norm.ppf(0.05) * sigma))
        normal_var_99 = float(-(mu + stats.norm.ppf(0.01) * sigma))

        # ── Student-t fit ──
        dof, t_loc, t_scale = cls.fit_student_t(returns)
        t_var_95 = float(-(t_loc + stats.t.ppf(0.05, dof) * t_scale))
        t_var_99 = float(-(t_loc + stats.t.ppf(0.01, dof) * t_scale))

        # Student-t CVaR (Expected Shortfall)
        # ES = -μ + σ × f(t_α) / (1-α) × (ν+t_α²)/(ν-1) for ν > 1
        t_alpha_95 = stats.t.ppf(0.05, dof)
        if dof > 1:
            t_cvar_95 = float(
                -t_loc
                + t_scale * stats.t.pdf(t_alpha_95, dof) / 0.05 * (dof + t_alpha_95**2) / (dof - 1)
            )
        else:
            t_cvar_95 = t_var_95

        # ── Cornish-Fisher ──
        cf_var_95 = cls.cornish_fisher_var(returns, 0.95)
        cf_var_99 = cls.cornish_fisher_var(returns, 0.99)

        # ── Distribution shape ──
        skewness = float(stats.skew(returns))
        kurtosis = float(stats.kurtosis(returns))  # Excess kurtosis
        jb_stat, jb_pval = stats.jarque_bera(returns)

        return TailRiskMetrics(
            t_dof=round(dof, 2),
            t_var_95=round(t_var_95, 6),
            t_var_99=round(t_var_99, 6),
            t_cvar_95=round(t_cvar_95, 6),
            cf_var_95=round(cf_var_95, 6),
            cf_var_99=round(cf_var_99, 6),
            skewness=round(skewness, 4),
            kurtosis=round(kurtosis, 4),
            jarque_bera_stat=round(float(jb_stat), 4),
            jarque_bera_pvalue=round(float(jb_pval), 6),
            normal_var_95=round(normal_var_95, 6),
            normal_var_99=round(normal_var_99, 6),
        )
