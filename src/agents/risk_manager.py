"""
Risk Manager Agent

Assesses and manages portfolio risk using institutional-grade metrics.
Calculates VaR, CVaR, performs stress tests, and provides position sizing.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf

from src.config.constants import RISK_FREE_RATE as _FALLBACK_RATE

logger = logging.getLogger(__name__)


@dataclass
class StockRiskMetrics:
    """Risk metrics for a single stock."""

    ticker: str
    volatility: float  # Annualized
    beta: float
    var_95: float  # 95% VaR (1-day)
    var_99: float  # 99% VaR (1-day)
    max_drawdown: float
    sharpe_ratio: float
    sortino_ratio: float
    treynor_ratio: float = 0.0
    parametric_var_95: float = 0.0
    parametric_var_99: float = 0.0
    r_squared: float = 0.0
    avg_drawdown: float = 0.0
    recovery_time_days: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "volatility": self.volatility,
            "beta": self.beta,
            "var_95": self.var_95,
            "var_99": self.var_99,
            "parametric_var_95": self.parametric_var_95,
            "parametric_var_99": self.parametric_var_99,
            "max_drawdown": self.max_drawdown,
            "avg_drawdown": self.avg_drawdown,
            "recovery_time_days": self.recovery_time_days,
            "sharpe_ratio": self.sharpe_ratio,
            "sortino_ratio": self.sortino_ratio,
            "treynor_ratio": self.treynor_ratio,
            "r_squared": self.r_squared,
        }


@dataclass
class PortfolioRiskAssessment:
    """Complete portfolio risk assessment."""

    risk_score: float  # 1-10 scale
    recommendation: str
    var_95_dollars: float
    var_99_dollars: float
    cvar_95_dollars: float
    max_drawdown: float
    portfolio_volatility: float
    portfolio_beta: float
    sharpe_ratio: float
    sortino_ratio: float
    treynor_ratio: float = 0.0
    parametric_var_95: float = 0.0
    parametric_var_99: float = 0.0
    r_squared: float = 0.0
    avg_drawdown: float = 0.0
    recovery_time_days: float = 0.0
    calmar_ratio: float = 0.0
    correlation_matrix: dict | None = None
    stress_test_results: dict[str, float] = field(default_factory=dict)
    position_limits: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "risk_score": self.risk_score,
            "recommendation": self.recommendation,
            "var_95": self.var_95_dollars,
            "var_99": self.var_99_dollars,
            "cvar_95": self.cvar_95_dollars,
            "parametric_var_95": self.parametric_var_95,
            "parametric_var_99": self.parametric_var_99,
            "max_drawdown": self.max_drawdown,
            "avg_drawdown": self.avg_drawdown,
            "recovery_time_days": self.recovery_time_days,
            "portfolio_volatility": self.portfolio_volatility,
            "portfolio_beta": self.portfolio_beta,
            "sharpe_ratio": self.sharpe_ratio,
            "sortino_ratio": self.sortino_ratio,
            "treynor_ratio": self.treynor_ratio,
            "calmar_ratio": self.calmar_ratio,
            "r_squared": self.r_squared,
            "stress_test_results": self.stress_test_results,
            "position_limits": self.position_limits,
        }


# Stress test scenarios (market return shocks)
STRESS_SCENARIOS = {
    "2008_crisis": -0.40,
    "covid_crash": -0.34,
    "dot_com": -0.49,
    "flash_crash": -0.09,
    "mild_correction": -0.10,
    "bear_market": -0.20,
}


class RiskManager:
    """
    Risk assessment and management agent.

    Metrics:
        - VaR: Value at Risk (historical, parametric)
        - CVaR: Conditional Value at Risk (Expected Shortfall)
        - Greeks: Beta, correlation
        - Drawdown: Maximum, average, recovery time
        - Performance: Sharpe, Sortino, Calmar ratios
    """

    # Risk-free rate — resolved from MacroDataService, _FALLBACK_RATE as last resort
    RISK_FREE_RATE = _FALLBACK_RATE

    # Trading days per year
    TRADING_DAYS = 252

    # Cache configuration
    CACHE_TTL_SECONDS = 300  # 5 minutes
    CACHE_MAX_SIZE = 100  # Maximum tickers to cache

    def __init__(self, lookback_days: int = 252, macro_service: object | None = None):
        """
        Initialize Risk Manager.

        Args:
            lookback_days: Historical period for calculations
            macro_service: Optional MacroDataService for live risk-free rate + stress data.
                If None, a default MacroDataService singleton is used.
        """
        self.lookback_days = lookback_days
        # Price cache with TTL: {ticker: (data, timestamp)}
        self._price_cache: dict[str, tuple[pd.DataFrame, float]] = {}
        self._market_data: tuple[pd.DataFrame, float] | None = None

        # Always attempt live rate via MacroDataService
        if macro_service is None:
            from src.services.macro_data_service import MacroDataService

            macro_service = MacroDataService()
        try:
            self.RISK_FREE_RATE = macro_service.get_risk_free_rate()
            logger.info("RiskManager: live risk-free rate = %.4f", self.RISK_FREE_RATE)
        except Exception as exc:
            logger.warning(
                "RiskManager: live rate fetch failed (%s), using %.4f", exc, self.RISK_FREE_RATE
            )

    def assess_risk(self, investment_data: dict[str, Any]) -> dict[str, Any]:
        """
        Legacy interface for backward compatibility.

        Args:
            investment_data: Dictionary with volatility, beta, historical_returns

        Returns:
            Risk assessment dictionary
        """
        volatility = investment_data.get("volatility", 0.20)
        beta = investment_data.get("beta", 1.0)
        historical_returns = investment_data.get("historical_returns", [])

        if historical_returns:
            avg_return = sum(historical_returns) / len(historical_returns)
        else:
            avg_return = 0.08  # Default expected return

        risk_score = self._calculate_risk_score(volatility, beta, avg_return)
        recommendation = self._make_recommendation(risk_score)

        return {
            "risk_score": risk_score,
            "recommendation": recommendation,
            "volatility": volatility,
            "beta": beta,
            "expected_return": avg_return,
        }

    def assess_stock(
        self, ticker: str, position_size: float = 10000, holding_period: int = 30
    ) -> StockRiskMetrics:
        """
        Assess risk for a single stock position.

        Args:
            ticker: Stock ticker symbol
            position_size: Position value in dollars
            holding_period: Holding period in days

        Returns:
            StockRiskMetrics with all risk measurements
        """
        # Get historical prices
        prices = self._get_prices(ticker)
        market_prices = self._get_market_prices()

        if prices.empty:
            logger.warning(f"No price data for {ticker}, using defaults")
            return self._get_default_stock_metrics(ticker)

        # Calculate returns
        returns = prices.pct_change().dropna()

        # Calculate metrics
        volatility = self._annualized_volatility(returns)
        beta = self._calculate_beta(returns, market_prices)
        var_95, var_99 = self._calculate_var(returns)
        pvar_95, pvar_99 = self._calculate_parametric_var(returns)
        max_dd = self._calculate_max_drawdown(prices)
        avg_dd = self._calculate_avg_drawdown(prices)
        recovery = self._calculate_recovery_time(prices)
        sharpe = self._calculate_sharpe(returns)
        sortino = self._calculate_sortino(returns)
        treynor = self._calculate_treynor(returns, beta)
        r_sq = self._calculate_r_squared(returns, market_prices)

        return StockRiskMetrics(
            ticker=ticker,
            volatility=volatility,
            beta=beta,
            var_95=var_95 * position_size,
            var_99=var_99 * position_size,
            parametric_var_95=pvar_95 * position_size,
            parametric_var_99=pvar_99 * position_size,
            max_drawdown=max_dd,
            avg_drawdown=avg_dd,
            recovery_time_days=recovery,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            treynor_ratio=treynor,
            r_squared=r_sq,
        )

    def assess_portfolio(
        self, holdings: dict[str, float], capital: float, risk_tolerance: int = 5
    ) -> dict[str, Any]:
        """
        Comprehensive portfolio risk assessment.

        Args:
            holdings: Dictionary of ticker -> weight
            capital: Total capital value
            risk_tolerance: Risk tolerance (1-10)

        Returns:
            Dictionary with all risk metrics
        """
        if not holdings:
            return self._get_empty_assessment()

        tickers = list(holdings.keys())
        weights = np.array([holdings[t] for t in tickers])

        # Normalize weights
        weights = weights / weights.sum()

        # Get returns for all tickers
        returns_data = {}
        for ticker in tickers:
            prices = self._get_prices(ticker)
            if not prices.empty:
                returns_data[ticker] = prices.pct_change().dropna()

        if not returns_data:
            logger.warning("No price data available for portfolio")
            return self._get_empty_assessment()

        # Align returns
        returns_df = pd.DataFrame(returns_data)
        returns_df = returns_df.dropna()

        if returns_df.empty:
            return self._get_empty_assessment()

        # Calculate portfolio returns
        portfolio_returns = (returns_df * weights[: len(returns_df.columns)]).sum(axis=1)

        # Portfolio metrics
        port_volatility = self._annualized_volatility(portfolio_returns)
        port_var_95, port_var_99 = self._calculate_var(portfolio_returns)
        port_pvar_95, port_pvar_99 = self._calculate_parametric_var(portfolio_returns)
        port_cvar_95 = self._calculate_cvar(portfolio_returns, 0.05)
        max_dd = self._calculate_max_drawdown_from_returns(portfolio_returns)
        avg_dd = self._calculate_avg_drawdown_from_returns(portfolio_returns)
        recovery = self._calculate_recovery_time_from_returns(portfolio_returns)
        sharpe = self._calculate_sharpe(portfolio_returns)
        sortino = self._calculate_sortino(portfolio_returns)

        # Portfolio beta (weighted average of individual betas)
        market_returns = self._get_market_prices().pct_change().dropna()
        port_beta = self._calculate_portfolio_beta(returns_df, market_returns, weights)
        treynor = self._calculate_treynor(portfolio_returns, port_beta)
        r_sq = self._calculate_portfolio_r_squared(portfolio_returns, market_returns)

        # Calmar ratio
        port_cagr = portfolio_returns.mean() * self.TRADING_DAYS
        calmar = port_cagr / max_dd if max_dd > 0 else 0.0

        # Correlation matrix
        corr_matrix = returns_df.corr().to_dict() if len(returns_df.columns) > 1 else None

        # Stress tests
        stress_results = self._run_stress_tests(port_beta, capital)

        # Position limits based on risk tolerance
        position_limits = self._calculate_position_limits(risk_tolerance, len(tickers))

        # Overall risk score
        risk_score = self._calculate_portfolio_risk_score(
            port_volatility, port_beta, max_dd, sharpe, risk_tolerance
        )

        recommendation = self._make_recommendation(risk_score)

        result = {
            "risk_score": risk_score,
            "recommendation": recommendation,
            "var_95": port_var_95 * capital,
            "var_99": port_var_99 * capital,
            "parametric_var_95": port_pvar_95 * capital,
            "parametric_var_99": port_pvar_99 * capital,
            "cvar_95": port_cvar_95 * capital,
            "max_drawdown": max_dd,
            "avg_drawdown": avg_dd,
            "recovery_time_days": recovery,
            "portfolio_volatility": port_volatility,
            "portfolio_beta": port_beta,
            "sharpe_ratio": sharpe,
            "sortino_ratio": sortino,
            "treynor_ratio": treynor,
            "calmar_ratio": calmar,
            "r_squared": r_sq,
            "correlation_matrix": corr_matrix,
            "stress_test_results": stress_results,
            "position_limits": position_limits,
        }

        # Enrich with advanced risk analysis (tail risk, risk budgets)
        try:
            advanced = self.advanced_risk_analysis(tickers, weights, returns_df, capital)
            result.update(advanced)
        except Exception as e:
            logger.warning("Advanced risk analysis skipped: %s", e)

        return result

    def _get_prices(self, ticker: str) -> pd.Series:
        """Get historical prices for a ticker with TTL caching."""
        import time

        now = time.time()

        # Check cache with TTL
        if ticker in self._price_cache:
            data, timestamp = self._price_cache[ticker]
            if now - timestamp < self.CACHE_TTL_SECONDS:
                return data
            else:
                # Cache expired, remove it
                del self._price_cache[ticker]

        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(period="1y")
            if not hist.empty:
                prices = hist["Close"]

                # Evict oldest entry if cache is full
                if len(self._price_cache) >= self.CACHE_MAX_SIZE:
                    oldest_ticker = min(
                        self._price_cache.keys(), key=lambda k: self._price_cache[k][1]
                    )
                    del self._price_cache[oldest_ticker]

                self._price_cache[ticker] = (prices, now)
                return prices
        except Exception as e:
            logger.warning(f"Failed to get prices for {ticker}: {e}")

        return pd.Series()

    def _get_market_prices(self) -> pd.Series:
        """Get S&P 500 prices as market proxy with TTL caching."""
        import time

        now = time.time()

        # Check cache with TTL
        if self._market_data is not None:
            data, timestamp = self._market_data
            if now - timestamp < self.CACHE_TTL_SECONDS:
                return data
            else:
                # Cache expired
                self._market_data = None

        try:
            spy = yf.Ticker("SPY")
            hist = spy.history(period="1y")
            if not hist.empty:
                prices = hist["Close"]
                self._market_data = (prices, now)
                return prices
        except Exception as e:
            logger.warning(f"Failed to get market data: {e}")

        return pd.Series()

    def _annualized_volatility(self, returns: pd.Series) -> float:
        """Calculate annualized volatility."""
        if returns.empty:
            return 0.20  # Default 20%
        return float(returns.std() * np.sqrt(self.TRADING_DAYS))

    def _calculate_beta(self, returns: pd.Series, market_prices: pd.Series) -> float:
        """Calculate beta relative to market."""
        if returns.empty or market_prices.empty:
            return 1.0

        market_returns = market_prices.pct_change().dropna()

        # Align series
        aligned = pd.concat([returns, market_returns], axis=1).dropna()
        if len(aligned) < 20:
            return 1.0

        stock_ret = aligned.iloc[:, 0]
        market_ret = aligned.iloc[:, 1]

        covariance = stock_ret.cov(market_ret)
        market_variance = market_ret.var()

        if market_variance == 0:
            return 1.0

        return float(covariance / market_variance)

    def _calculate_var(
        self, returns: pd.Series, confidence_levels: tuple[float, float] = (0.05, 0.01)
    ) -> tuple[float, float]:
        """
        Calculate Value at Risk using historical method.

        Returns:
            Tuple of (VaR at 95%, VaR at 99%)
        """
        if returns.empty:
            return 0.02, 0.03  # Default 2% and 3%

        var_95 = float(np.percentile(returns, 5))
        var_99 = float(np.percentile(returns, 1))

        return abs(var_95), abs(var_99)

    def _calculate_cvar(self, returns: pd.Series, alpha: float = 0.05) -> float:
        """Calculate Conditional VaR (Expected Shortfall)."""
        if returns.empty:
            return 0.03

        var = np.percentile(returns, alpha * 100)
        cvar = returns[returns <= var].mean()

        return abs(float(cvar)) if not np.isnan(cvar) else 0.03

    def _calculate_max_drawdown(self, prices: pd.Series) -> float:
        """Calculate maximum drawdown from price series."""
        if prices.empty:
            return 0.20

        peak = prices.expanding().max()
        drawdown = (prices - peak) / peak

        return abs(float(drawdown.min()))

    def _calculate_max_drawdown_from_returns(self, returns: pd.Series) -> float:
        """Calculate maximum drawdown from return series."""
        if returns.empty:
            return 0.20

        cumulative = (1 + returns).cumprod()
        peak = cumulative.expanding().max()
        drawdown = (cumulative - peak) / peak

        return abs(float(drawdown.min()))

    def _calculate_sharpe(self, returns: pd.Series) -> float:
        """Calculate Sharpe ratio."""
        if returns.empty or returns.std() == 0:
            return 0.0

        excess_return = returns.mean() * self.TRADING_DAYS - self.RISK_FREE_RATE
        volatility = returns.std() * np.sqrt(self.TRADING_DAYS)

        return float(excess_return / volatility) if volatility > 0 else 0.0

    def _calculate_sortino(self, returns: pd.Series) -> float:
        """Calculate Sortino ratio (downside deviation)."""
        if returns.empty:
            return 0.0

        excess_return = returns.mean() * self.TRADING_DAYS - self.RISK_FREE_RATE
        downside_returns = returns[returns < 0]

        if downside_returns.empty or downside_returns.std() == 0:
            return 0.0

        downside_deviation = downside_returns.std() * np.sqrt(self.TRADING_DAYS)

        return float(excess_return / downside_deviation) if downside_deviation > 0 else 0.0

    def _calculate_parametric_var(
        self, returns: pd.Series, confidence_levels: tuple[float, float] = (0.95, 0.99)
    ) -> tuple[float, float]:
        """
        Calculate Parametric (Gaussian) Value at Risk.

        VaR = μ - z × σ × √t  (1-day holding period, t=1)
        """
        if returns.empty or len(returns) < 10:
            return 0.02, 0.03

        from scipy import stats

        mu = float(returns.mean())
        sigma = float(returns.std())

        z_95 = stats.norm.ppf(1 - confidence_levels[0])  # -1.645
        z_99 = stats.norm.ppf(1 - confidence_levels[1])  # -2.326

        var_95 = abs(mu + z_95 * sigma)
        var_99 = abs(mu + z_99 * sigma)

        return var_95, var_99

    def _calculate_treynor(self, returns: pd.Series, beta: float) -> float:
        """
        Calculate Treynor Ratio: (Rp - Rf) / β

        Measures return per unit of systematic (market) risk.
        """
        if returns.empty or beta == 0:
            return 0.0

        annualized_return = returns.mean() * self.TRADING_DAYS
        excess = annualized_return - self.RISK_FREE_RATE
        return float(excess / beta)

    def _calculate_r_squared(self, returns: pd.Series, market_prices: pd.Series) -> float:
        """
        Calculate R-squared: Correlation² between stock and market.

        Measures how much of the stock's movement is explained by the market.
        """
        if returns.empty or market_prices.empty:
            return 0.0

        market_returns = market_prices.pct_change().dropna()
        aligned = pd.concat([returns, market_returns], axis=1).dropna()
        if len(aligned) < 20:
            return 0.0

        corr = aligned.iloc[:, 0].corr(aligned.iloc[:, 1])
        return float(corr**2) if not np.isnan(corr) else 0.0

    def _calculate_portfolio_r_squared(
        self, portfolio_returns: pd.Series, market_returns: pd.Series
    ) -> float:
        """Calculate R-squared for portfolio vs market."""
        aligned = pd.concat([portfolio_returns, market_returns], axis=1).dropna()
        if len(aligned) < 20:
            return 0.0

        corr = aligned.iloc[:, 0].corr(aligned.iloc[:, 1])
        return float(corr**2) if not np.isnan(corr) else 0.0

    def _calculate_avg_drawdown(self, prices: pd.Series) -> float:
        """
        Calculate average drawdown across all drawdown periods.

        Identifies each trough-to-recovery cycle and averages depths.
        """
        if prices.empty:
            return 0.0

        peak = prices.expanding().max()
        drawdown = (prices - peak) / peak
        return abs(float(drawdown.mean())) if not drawdown.empty else 0.0

    def _calculate_avg_drawdown_from_returns(self, returns: pd.Series) -> float:
        """Calculate average drawdown from return series."""
        if returns.empty:
            return 0.0

        cumulative = (1 + returns).cumprod()
        peak = cumulative.expanding().max()
        drawdown = (cumulative - peak) / peak
        return abs(float(drawdown.mean())) if not drawdown.empty else 0.0

    def _calculate_recovery_time(self, prices: pd.Series) -> float:
        """
        Calculate average recovery time in trading days.

        Recovery time = days from trough back to previous peak.
        """
        if prices.empty or len(prices) < 10:
            return 0.0

        peak = prices.expanding().max()
        drawdown = (prices - peak) / peak

        recovery_times = []
        in_drawdown = False
        dd_start = 0

        for i in range(len(drawdown)):
            if drawdown.iloc[i] < -0.01 and not in_drawdown:
                in_drawdown = True
                dd_start = i
            elif drawdown.iloc[i] >= 0 and in_drawdown:
                in_drawdown = False
                recovery_times.append(i - dd_start)

        return float(np.mean(recovery_times)) if recovery_times else 0.0

    def _calculate_recovery_time_from_returns(self, returns: pd.Series) -> float:
        """Calculate recovery time from return series."""
        if returns.empty or len(returns) < 10:
            return 0.0

        cumulative = (1 + returns).cumprod()
        peak = cumulative.expanding().max()
        drawdown = (cumulative - peak) / peak

        recovery_times = []
        in_drawdown = False
        dd_start = 0

        for i in range(len(drawdown)):
            if drawdown.iloc[i] < -0.01 and not in_drawdown:
                in_drawdown = True
                dd_start = i
            elif drawdown.iloc[i] >= 0 and in_drawdown:
                in_drawdown = False
                recovery_times.append(i - dd_start)

        return float(np.mean(recovery_times)) if recovery_times else 0.0

    def _calculate_portfolio_beta(
        self, returns_df: pd.DataFrame, market_returns: pd.Series, weights: np.ndarray
    ) -> float:
        """Calculate portfolio beta."""
        betas = []
        for col in returns_df.columns:
            aligned = pd.concat([returns_df[col], market_returns], axis=1).dropna()
            if len(aligned) > 20:
                cov = aligned.iloc[:, 0].cov(aligned.iloc[:, 1])
                var = aligned.iloc[:, 1].var()
                beta = cov / var if var > 0 else 1.0
                betas.append(beta)
            else:
                betas.append(1.0)

        return float(np.dot(weights[: len(betas)], betas))

    def _run_stress_tests(self, portfolio_beta: float, capital: float) -> dict[str, float]:
        """Run stress test scenarios."""
        results = {}
        for scenario, market_shock in STRESS_SCENARIOS.items():
            # Estimate portfolio loss based on beta
            portfolio_loss = portfolio_beta * market_shock * capital
            results[scenario] = abs(portfolio_loss)

        return results

    def _calculate_position_limits(
        self, risk_tolerance: int, num_positions: int
    ) -> dict[str, float]:
        """Calculate position limits based on risk tolerance."""
        # Base max position size: 10% for low risk, 30% for high risk
        base_max = 0.10 + (risk_tolerance - 1) * 0.022

        # Minimum positions for diversification
        min_positions = max(5, 12 - risk_tolerance)

        return {
            "max_single_position": min(base_max, 1.0 / min_positions),
            "max_sector_exposure": 0.30 + (risk_tolerance - 1) * 0.02,
            "min_positions": min_positions,
            "max_leverage": 1.0 if risk_tolerance < 8 else 1.0 + (risk_tolerance - 7) * 0.25,
        }

    def _calculate_risk_score(self, volatility: float, beta: float, avg_return: float) -> float:
        """Calculate risk score from 1-10."""
        # Higher volatility and beta = higher risk
        vol_score = min(volatility / 0.05, 5)  # 5% vol = 1, 25% vol = 5
        beta_score = min(abs(beta - 1) * 2, 3)  # Penalize deviation from market

        # Return adjustment (higher return = lower perceived risk)
        return_adj = max(0, (0.10 - avg_return) * 10)  # Penalty for low returns

        risk_score = vol_score + beta_score + return_adj

        return min(max(risk_score, 1), 10)

    def _calculate_portfolio_risk_score(
        self,
        volatility: float,
        beta: float,
        max_drawdown: float,
        sharpe: float,
        risk_tolerance: int,
    ) -> float:
        """Calculate portfolio risk score from 1-10."""
        # Volatility component (0-3 points)
        vol_score = min(volatility / 0.10, 3)

        # Drawdown component (0-3 points)
        dd_score = min(max_drawdown / 0.15, 3)

        # Beta component (0-2 points)
        beta_score = min(abs(beta - 1), 2)

        # Sharpe adjustment (-2 to +2)
        sharpe_adj = max(min((1 - sharpe), 2), -2)

        risk_score = vol_score + dd_score + beta_score + sharpe_adj

        return min(max(risk_score, 1), 10)

    def _make_recommendation(self, risk_score: float) -> str:
        """Generate recommendation based on risk score."""
        if risk_score <= 3:
            return "Low Risk - Suitable for conservative investors. Consider maintaining current allocation."
        elif risk_score <= 5:
            return "Moderate Risk - Balanced risk-reward profile. Appropriate for most investors."
        elif risk_score <= 7:
            return "Elevated Risk - Above average risk exposure. Consider reducing position sizes."
        else:
            return (
                "High Risk - Significant risk exposure. Consider rebalancing to reduce volatility."
            )

    def _get_default_stock_metrics(self, ticker: str) -> StockRiskMetrics:
        """Return default metrics when data unavailable."""
        return StockRiskMetrics(
            ticker=ticker,
            volatility=0.25,
            beta=1.0,
            var_95=0.02,
            var_99=0.03,
            parametric_var_95=0.02,
            parametric_var_99=0.03,
            max_drawdown=0.15,
            avg_drawdown=0.05,
            recovery_time_days=20.0,
            sharpe_ratio=0.5,
            sortino_ratio=0.6,
            treynor_ratio=0.4,
            r_squared=0.5,
        )

    def _get_empty_assessment(self) -> dict[str, Any]:
        """Return empty assessment structure."""
        return {
            "risk_score": 5.0,
            "recommendation": "Insufficient data for full risk assessment",
            "var_95": 0.0,
            "var_99": 0.0,
            "parametric_var_95": 0.0,
            "parametric_var_99": 0.0,
            "cvar_95": 0.0,
            "max_drawdown": 0.0,
            "avg_drawdown": 0.0,
            "recovery_time_days": 0.0,
            "portfolio_volatility": 0.0,
            "portfolio_beta": 1.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "treynor_ratio": 0.0,
            "calmar_ratio": 0.0,
            "r_squared": 0.0,
            "stress_test_results": {},
            "position_limits": self._calculate_position_limits(5, 5),
        }

    async def assess_portfolio_async(
        self, holdings: dict[str, float], capital: float, risk_tolerance: int = 5
    ) -> dict[str, Any]:
        """Async wrapper for assess_portfolio."""
        return self.assess_portfolio(holdings, capital, risk_tolerance)

    # ------------------------------------------------------------------
    # ADVANCED RISK ANALYSIS (liquidity, risk budgeting, tail risk)
    # ------------------------------------------------------------------

    def advanced_risk_analysis(
        self,
        tickers: list[str],
        weights: np.ndarray,
        returns_df: pd.DataFrame,
        capital: float,
    ) -> dict[str, Any]:
        """
        Compute advanced risk metrics that complement the base assessment.

        Includes:
        - Tail risk analysis (Student-t VaR, Cornish-Fisher, normality test)
        - Risk budget decomposition (marginal + percentage risk contribution)

        Args:
            tickers: Ticker symbols
            weights: Portfolio weights
            returns_df: DataFrame of aligned daily returns
            capital: Total portfolio value

        Returns:
            Dictionary with tail_risk and risk_budget sub-sections
        """
        from src.models.advanced_risk import RiskBudgetAnalyzer, TailRiskAnalyzer

        result: dict[str, Any] = {}

        # ── Tail risk on portfolio returns ──
        try:
            portfolio_returns = (returns_df[tickers] * weights[: len(tickers)]).sum(axis=1)
            tail = TailRiskAnalyzer.analyse(portfolio_returns.values)
            result["tail_risk"] = {
                "student_t_dof": tail.t_dof,
                "student_t_var_95": round(tail.t_var_95 * capital, 2),
                "student_t_var_99": round(tail.t_var_99 * capital, 2),
                "student_t_cvar_95": round(tail.t_cvar_95 * capital, 2),
                "cornish_fisher_var_95": round(tail.cf_var_95 * capital, 2),
                "cornish_fisher_var_99": round(tail.cf_var_99 * capital, 2),
                "skewness": tail.skewness,
                "excess_kurtosis": tail.kurtosis,
                "jarque_bera_pvalue": tail.jarque_bera_pvalue,
                "normality_rejected": tail.jarque_bera_pvalue < 0.05,
            }
        except Exception as e:
            logger.warning("Tail risk analysis failed: %s", e)
            result["tail_risk"] = None

        # ── Risk budget decomposition ──
        try:
            cov_matrix = returns_df[tickers].cov().values * self.TRADING_DAYS
            report = RiskBudgetAnalyzer.analyse(tickers, weights, cov_matrix)
            result["risk_budget"] = {
                "marginal_risk_contributions": dict(
                    zip(tickers, report.marginal_risk_contributions)
                ),
                "percentage_risk_contributions": dict(
                    zip(tickers, report.percentage_risk_contributions)
                ),
                "is_risk_parity": report.is_risk_parity,
                "concentration_ratio": report.concentration_ratio,
                "portfolio_volatility": report.total_portfolio_volatility,
            }
        except Exception as e:
            logger.warning("Risk budget analysis failed: %s", e)
            result["risk_budget"] = None

        return result
