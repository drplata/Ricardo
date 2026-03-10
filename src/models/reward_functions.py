"""
Reward Functions for RL-Based Portfolio Optimization (Phase K.7c)

Each reward class implements ``__call__(returns, weights, prev_weights)``
and returns a scalar float.  They are composable — the ``CompositeReward``
class combines multiple rewards with configurable weights.

Available rewards:

    SharpeReward          — risk-adjusted return (annualised)
    SortinoReward         — downside-risk adjusted
    MaxDrawdownPenalty    — penalise large drawdowns
    TransactionCostPenalty — realistic slippage + commissions
    SimpleReturnReward    — raw portfolio return (no risk adjustment)

Usage::

    reward = CompositeReward([
        (SharpeReward(), 1.0),
        (MaxDrawdownPenalty(threshold=0.10), 0.5),
        (TransactionCostPenalty(cost_bps=10), 0.3),
    ])
    scalar = reward(returns_window, new_weights, old_weights)
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod

import numpy as np

# ── Base ────────────────────────────────────────────────────────────────────


class RewardFunction(ABC):
    """Interface for all reward functions."""

    @abstractmethod
    def __call__(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
        prev_weights: np.ndarray | None = None,
    ) -> float:
        """Compute the reward scalar.

        Args:
            returns: 1-D array of recent portfolio returns.
            weights: Current portfolio weight vector.
            prev_weights: Previous weight vector (for transaction costs).

        Returns:
            Reward value (higher is better for gains, negative for penalties).
        """

    @staticmethod
    def _resolve_rate(
        explicit: float | None,
        macro_service: object | None,
        default: float,
    ) -> float:
        """Resolve risk-free rate: explicit > macro_service > default."""
        if explicit is not None:
            return explicit
        if macro_service is not None:
            try:
                return macro_service.get_risk_free_rate()  # type: ignore[union-attr]
            except Exception:
                pass
        return default


# ── Concrete Rewards ────────────────────────────────────────────────────────


class SimpleReturnReward(RewardFunction):
    """Raw portfolio return over the window — no risk adjustment."""

    def __call__(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
        prev_weights: np.ndarray | None = None,
    ) -> float:
        if len(returns) == 0:
            return 0.0
        return float(np.sum(returns))


class SharpeReward(RewardFunction):
    """Annualised Sharpe ratio of the returns window.

    Args:
        risk_free_rate: Annual risk-free rate.  When *None* and a
            ``macro_service`` is provided, the rate is fetched live from
            FRED/DBnomics (US 10-Year Treasury).  Defaults to 2 % if neither
            is supplied.
        annualisation: Trading-days-per-year factor (default 252).
        macro_service: Optional ``MacroDataService`` for live rate lookup.
    """

    def __init__(
        self,
        risk_free_rate: float | None = None,
        annualisation: int = 252,
        macro_service: object | None = None,
    ) -> None:
        self.annualisation = annualisation
        self.risk_free_rate = self._resolve_rate(risk_free_rate, macro_service, default=0.02)

    def __call__(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
        prev_weights: np.ndarray | None = None,
    ) -> float:
        if len(returns) < 2:
            return 0.0

        mean_ret = float(np.mean(returns))
        std_ret = float(np.std(returns, ddof=1))

        if std_ret < 1e-9:
            return 0.0

        daily_rf = self.risk_free_rate / self.annualisation
        sharpe = (mean_ret - daily_rf) / std_ret
        return float(sharpe * math.sqrt(self.annualisation))


class SortinoReward(RewardFunction):
    """Annualised Sortino ratio — penalises only downside volatility.

    Args:
        risk_free_rate: Annual risk-free rate.  Resolved the same way as
            ``SharpeReward`` — live lookup when *macro_service* is provided.
        annualisation: Trading-days-per-year factor (default 252).
        macro_service: Optional ``MacroDataService`` for live rate lookup.
    """

    def __init__(
        self,
        risk_free_rate: float | None = None,
        annualisation: int = 252,
        macro_service: object | None = None,
    ) -> None:
        self.annualisation = annualisation
        self.risk_free_rate = self._resolve_rate(risk_free_rate, macro_service, default=0.02)

    def __call__(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
        prev_weights: np.ndarray | None = None,
    ) -> float:
        if len(returns) < 2:
            return 0.0

        mean_ret = float(np.mean(returns))
        daily_rf = self.risk_free_rate / self.annualisation

        downside = returns[returns < daily_rf] - daily_rf
        if len(downside) == 0:
            return float(mean_ret * math.sqrt(self.annualisation))

        downside_dev = float(np.sqrt(np.mean(downside**2)))
        if downside_dev < 1e-9:
            return 0.0

        sortino = (mean_ret - daily_rf) / downside_dev
        return float(sortino * math.sqrt(self.annualisation))


class MaxDrawdownPenalty(RewardFunction):
    """Negative penalty proportional to max drawdown.

    Returns 0.0 if drawdown is below *threshold*, else ``-scale × excess``.

    Args:
        threshold: Drawdown fraction below which no penalty is applied.
        scale: Multiplier for the excess drawdown.
    """

    def __init__(self, threshold: float = 0.10, scale: float = 1.0) -> None:
        self.threshold = threshold
        self.scale = scale

    def __call__(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
        prev_weights: np.ndarray | None = None,
    ) -> float:
        if len(returns) == 0:
            return 0.0

        cum = np.cumprod(1 + returns)
        peak = np.maximum.accumulate(cum)
        drawdown = (peak - cum) / np.where(peak > 0, peak, 1.0)
        max_dd = float(np.max(drawdown))

        excess = max(0.0, max_dd - self.threshold)
        return -self.scale * excess


class TransactionCostPenalty(RewardFunction):
    """Penalty for portfolio turnover (trading costs).

    Args:
        cost_bps: One-way transaction cost in basis points.
    """

    def __init__(self, cost_bps: float = 10.0) -> None:
        self.cost_fraction = cost_bps / 10_000.0

    def __call__(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
        prev_weights: np.ndarray | None = None,
    ) -> float:
        if prev_weights is None:
            return 0.0

        turnover = float(np.sum(np.abs(weights - prev_weights)))
        return -self.cost_fraction * turnover


# ── Composite Reward ────────────────────────────────────────────────────────


class CompositeReward(RewardFunction):
    """Weighted combination of multiple reward functions.

    Args:
        components: List of ``(RewardFunction, weight)`` tuples.
    """

    def __init__(
        self,
        components: list[tuple[RewardFunction, float]],
    ) -> None:
        self.components = components

    def __call__(
        self,
        returns: np.ndarray,
        weights: np.ndarray,
        prev_weights: np.ndarray | None = None,
    ) -> float:
        total = 0.0
        for fn, w in self.components:
            total += w * fn(returns, weights, prev_weights)
        return total
