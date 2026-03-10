"""
Core module exports.

Provides centralized access to:
- Risk metrics calculations
- Portfolio optimization
- Blackboard state management
- Resilience primitives (cache, circuit breaker, rate limiter, retry)
"""

from .blackboard import Blackboard
from .portfolio_optimizer import PortfolioOptimizer
from .risk_metrics import (
    DEFAULT_CONFIDENCE_LEVEL,
    DEFAULT_RISK_FREE_RATE,
    DEFAULT_TRADING_DAYS,
    RiskMetrics,
    RiskMetricsConfig,
    calculate_beta,
    calculate_cvar,
    calculate_drawdown,
    calculate_sharpe_ratio,
    calculate_value_at_risk,
)

__all__ = [
    # Risk Metrics
    "RiskMetrics",
    "RiskMetricsConfig",
    "calculate_sharpe_ratio",
    "calculate_value_at_risk",
    "calculate_beta",
    "calculate_drawdown",
    "calculate_cvar",
    "DEFAULT_RISK_FREE_RATE",
    "DEFAULT_TRADING_DAYS",
    "DEFAULT_CONFIDENCE_LEVEL",
    # Other core
    "Blackboard",
    "PortfolioOptimizer",
]
