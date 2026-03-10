"""
Unified Risk Metrics Module

Centralized risk calculations used across the application.
All functions handle edge cases (division by zero, empty data, etc.)
and use consistent parameters from configuration.
"""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from src.config.constants import RISK_FREE_RATE as _FALLBACK_RATE
from src.config.constants import TRADING_DAYS_PER_YEAR


def _resolve_risk_free_rate() -> float:
    """Return live risk-free rate from MacroDataService, falling back to constant."""
    try:
        from src.services.macro_data_service import get_risk_free_rate

        return get_risk_free_rate()
    except Exception:
        return _FALLBACK_RATE


DEFAULT_RISK_FREE_RATE = _FALLBACK_RATE  # Kept for backward compat (config objects)
DEFAULT_TRADING_DAYS = TRADING_DAYS_PER_YEAR
DEFAULT_CONFIDENCE_LEVEL = 0.95


@dataclass
class RiskMetricsConfig:
    """Configuration for risk calculations."""

    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    trading_days: int = DEFAULT_TRADING_DAYS
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL


class RiskMetrics:
    """
    Unified risk metrics calculator.

    Usage:
        rm = RiskMetrics()
        sharpe = rm.sharpe_ratio(returns)
        var = rm.value_at_risk(returns)
    """

    def __init__(self, config: RiskMetricsConfig | None = None):
        self.config = config or RiskMetricsConfig()

    def sharpe_ratio(
        self,
        returns: pd.Series | np.ndarray,
        risk_free_rate: float | None = None,
        annualize: bool = True,
    ) -> float:
        """
        Calculate the Sharpe Ratio.

        Args:
            returns: Daily returns series
            risk_free_rate: Override default risk-free rate
            annualize: Whether to annualize the ratio (default True)

        Returns:
            Sharpe ratio (annualized if annualize=True)
        """
        rf = risk_free_rate if risk_free_rate is not None else self.config.risk_free_rate

        returns = np.asarray(returns)
        if len(returns) == 0:
            return 0.0

        std = returns.std()
        if std == 0 or np.isnan(std):
            return 0.0

        if annualize:
            excess_return = returns.mean() * self.config.trading_days - rf
            volatility = std * np.sqrt(self.config.trading_days)
            return float(excess_return / volatility)
        else:
            daily_rf = rf / self.config.trading_days
            excess_returns = returns - daily_rf
            return float(excess_returns.mean() / std)

    def value_at_risk(
        self,
        returns: pd.Series | np.ndarray,
        confidence_level: float | None = None,
        method: str = "historical",
    ) -> float:
        """
        Calculate Value at Risk (VaR).

        Args:
            returns: Returns series
            confidence_level: Confidence level (e.g., 0.95 for 95%)
            method: "historical" or "parametric"

        Returns:
            VaR as positive number (potential loss)
        """
        conf = confidence_level if confidence_level is not None else self.config.confidence_level
        returns = np.asarray(returns)

        if len(returns) == 0:
            return 0.0

        if method == "parametric":
            # Parametric VaR assuming normal distribution
            from scipy import stats

            mu = returns.mean()
            sigma = returns.std()
            if sigma == 0:
                return 0.0
            return float(-stats.norm.ppf(1 - conf, mu, sigma))
        else:
            # Historical VaR
            return float(-np.percentile(returns, (1 - conf) * 100))

    def conditional_var(
        self, returns: pd.Series | np.ndarray, confidence_level: float | None = None
    ) -> float:
        """
        Calculate Conditional Value at Risk (CVaR / Expected Shortfall).

        Args:
            returns: Returns series
            confidence_level: Confidence level

        Returns:
            CVaR as positive number
        """
        conf = confidence_level if confidence_level is not None else self.config.confidence_level
        returns = np.asarray(returns)

        if len(returns) == 0:
            return 0.0

        var = self.value_at_risk(returns, conf)
        # CVaR is the expected loss given that loss exceeds VaR
        tail_losses = returns[returns <= -var]

        if len(tail_losses) == 0:
            return var

        return float(-tail_losses.mean())

    def beta(
        self, stock_returns: pd.Series | np.ndarray, market_returns: pd.Series | np.ndarray
    ) -> float:
        """
        Calculate beta coefficient.

        Args:
            stock_returns: Stock returns series
            market_returns: Market/benchmark returns series

        Returns:
            Beta coefficient
        """
        stock_returns = np.asarray(stock_returns)
        market_returns = np.asarray(market_returns)

        if len(stock_returns) == 0 or len(market_returns) == 0:
            return 1.0  # Default to market beta

        market_var = np.var(market_returns)
        if market_var == 0:
            return 1.0

        covariance = np.cov(stock_returns, market_returns)[0][1]
        return float(covariance / market_var)

    def max_drawdown(self, returns: pd.Series | np.ndarray) -> tuple[float, int, int]:
        """
        Calculate maximum drawdown.

        Args:
            returns: Returns series

        Returns:
            Tuple of (max_drawdown, peak_index, trough_index)
        """
        returns = np.asarray(returns)

        if len(returns) == 0:
            return (0.0, 0, 0)

        cumulative = (1 + returns).cumprod()
        peak = np.maximum.accumulate(cumulative)
        drawdown = (cumulative - peak) / peak

        max_dd = float(drawdown.min())
        trough_idx = int(np.argmin(drawdown))
        peak_idx = int(np.argmax(cumulative[: trough_idx + 1])) if trough_idx > 0 else 0

        return (max_dd, peak_idx, trough_idx)

    def sortino_ratio(
        self,
        returns: pd.Series | np.ndarray,
        risk_free_rate: float | None = None,
        annualize: bool = True,
    ) -> float:
        """
        Calculate Sortino Ratio (uses downside deviation).

        Args:
            returns: Returns series
            risk_free_rate: Override default risk-free rate
            annualize: Whether to annualize

        Returns:
            Sortino ratio
        """
        rf = risk_free_rate if risk_free_rate is not None else self.config.risk_free_rate
        returns = np.asarray(returns)

        if len(returns) == 0:
            return 0.0

        # Downside returns only
        daily_rf = rf / self.config.trading_days
        downside_returns = returns[returns < daily_rf]

        if len(downside_returns) == 0:
            return float("inf")  # No downside

        downside_std = downside_returns.std()
        if downside_std == 0:
            return float("inf")

        if annualize:
            excess_return = returns.mean() * self.config.trading_days - rf
            downside_vol = downside_std * np.sqrt(self.config.trading_days)
            return float(excess_return / downside_vol)
        else:
            excess_returns = returns - daily_rf
            return float(excess_returns.mean() / downside_std)

    def information_ratio(
        self,
        portfolio_returns: pd.Series | np.ndarray,
        benchmark_returns: pd.Series | np.ndarray,
        annualize: bool = True,
    ) -> float:
        """
        Calculate Information Ratio.

        Args:
            portfolio_returns: Portfolio returns series
            benchmark_returns: Benchmark returns series
            annualize: Whether to annualize

        Returns:
            Information ratio
        """
        portfolio_returns = np.asarray(portfolio_returns)
        benchmark_returns = np.asarray(benchmark_returns)

        if len(portfolio_returns) == 0 or len(benchmark_returns) == 0:
            return 0.0

        # Ensure same length
        min_len = min(len(portfolio_returns), len(benchmark_returns))
        active_returns = portfolio_returns[:min_len] - benchmark_returns[:min_len]

        tracking_error = active_returns.std()
        if tracking_error == 0:
            return 0.0

        if annualize:
            return float(
                active_returns.mean()
                * self.config.trading_days
                / (tracking_error * np.sqrt(self.config.trading_days))
            )
        else:
            return float(active_returns.mean() / tracking_error)

    def calculate_all(
        self, returns: pd.Series | np.ndarray, market_returns: pd.Series | np.ndarray | None = None
    ) -> dict[str, Any]:
        """
        Calculate all risk metrics at once.

        Args:
            returns: Returns series
            market_returns: Optional market returns for beta calculation

        Returns:
            Dictionary with all metrics
        """
        max_dd, peak_idx, trough_idx = self.max_drawdown(returns)

        result = {
            "sharpe_ratio": self.sharpe_ratio(returns),
            "sortino_ratio": self.sortino_ratio(returns),
            "var_95": self.value_at_risk(returns, 0.95),
            "var_99": self.value_at_risk(returns, 0.99),
            "cvar_95": self.conditional_var(returns, 0.95),
            "max_drawdown": max_dd,
            "volatility": float(np.std(returns) * np.sqrt(self.config.trading_days)),
        }

        if market_returns is not None:
            result["beta"] = self.beta(returns, market_returns)
            result["information_ratio"] = self.information_ratio(returns, market_returns)

        return result


# Global instance for convenience
_default_metrics = RiskMetrics()


# Legacy function wrappers for backward compatibility
def calculate_sharpe_ratio(returns, risk_free_rate=DEFAULT_RISK_FREE_RATE) -> float:
    """Calculate Sharpe Ratio (legacy wrapper)."""
    return _default_metrics.sharpe_ratio(returns, risk_free_rate)


def calculate_value_at_risk(returns, confidence_level=DEFAULT_CONFIDENCE_LEVEL) -> float:
    """Calculate VaR (legacy wrapper)."""
    return _default_metrics.value_at_risk(returns, confidence_level)


def calculate_beta(stock_returns, market_returns) -> float:
    """Calculate beta (legacy wrapper)."""
    return _default_metrics.beta(stock_returns, market_returns)


def calculate_drawdown(returns) -> float:
    """Calculate max drawdown (legacy wrapper)."""
    max_dd, _, _ = _default_metrics.max_drawdown(returns)
    return max_dd


def calculate_cvar(returns, confidence_level=DEFAULT_CONFIDENCE_LEVEL) -> float:
    """Calculate CVaR (legacy wrapper)."""
    return _default_metrics.conditional_var(returns, confidence_level)
