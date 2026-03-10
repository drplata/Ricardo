"""
Unified Resilience Facade
=========================

Single import path for all resilience primitives used across the application.

**Before** (scattered imports)::

    from src.utils.resilience import TTLCache, CircuitBreaker, retry, timeout
    from src.utils.cache import get_stock_cache, get_yfinance_limiter, rate_limited
    from src.utils.resilience import TimeoutConfig, ai_metrics

**After** (single facade)::

    from src.core.resilience import (
        TTLCache, CircuitBreaker, retry, timeout, TimeoutConfig,
        get_stock_cache, get_yfinance_limiter, rate_limited, ai_metrics,
    )

The canonical implementations live in ``src.utils.resilience`` and ``src.utils.cache``.
This module re-exports them so consumers have one stable import path.

Note: Domain-specific circuit breakers (e.g. ``ProviderCircuitBreaker`` in
``data_provider_router`` or the AI-specific one in ``unified_ai_service``)
are intentionally NOT included here — they are tightly coupled to their
service context and not general-purpose primitives.
"""

from __future__ import annotations

from src.utils.cache import (  # noqa: I001
    get_api_cache,
    get_ddgs_limiter,
    get_sec_limiter,
    get_stock_cache,
    get_yfinance_limiter,
    rate_limited,
)
from src.utils.resilience import (
    AggregatedError,
    AIMetrics,
    CircuitBreaker,
    CircuitOpenError,
    CircuitState,
    ErrorAggregator,
    GracefulService,
    RateLimiter,
    TimeoutConfig,
    TTLCache,
    ai_metrics,
    async_retry,
    async_timeout_context,
    cached,
    get_cache,
    get_circuit_breaker,
    resilient,
    retry,
    timeout,
    timeout_context,
    with_fallback,
)

__all__ = [
    # Cache
    "TTLCache",
    "cached",
    "get_cache",
    "get_stock_cache",
    "get_api_cache",
    # Circuit breaker
    "CircuitBreaker",
    "CircuitState",
    "CircuitOpenError",
    "get_circuit_breaker",
    # Rate limiting
    "RateLimiter",
    "rate_limited",
    "get_yfinance_limiter",
    "get_sec_limiter",
    "get_ddgs_limiter",
    # Retry / fallback
    "retry",
    "async_retry",
    "with_fallback",
    "resilient",
    # Timeout
    "timeout",
    "TimeoutConfig",
    "timeout_context",
    "async_timeout_context",
    # Error handling
    "ErrorAggregator",
    "AggregatedError",
    "GracefulService",
    # Metrics
    "AIMetrics",
    "ai_metrics",
]
