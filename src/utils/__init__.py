"""
Utilities Module

Provides common utilities for the application:
- Caching (TTL, LRU)
- Error handling (circuit breaker, retry, fallback)
- Rate limiting
- Request timeouts
- Input validation
- Formatters
"""

from .resilience import (
    AggregatedError,
    # Circuit Breaker
    CircuitBreaker,
    CircuitOpenError,
    CircuitState,
    # Error Aggregation
    ErrorAggregator,
    # Graceful Degradation
    GracefulService,
    # Rate Limiting
    RateLimiter,
    TimeoutConfig,
    # Caching
    TTLCache,
    cached,
    get_cache,
    get_circuit_breaker,
    rate_limited,
    # Combined Decorator
    resilient,
    # Retry
    retry,
    # Timeout
    timeout,
    timeout_context,
    # Fallback
    with_fallback,
)

__all__ = [
    # Caching
    "TTLCache",
    "get_cache",
    "cached",
    # Circuit Breaker
    "CircuitBreaker",
    "CircuitState",
    "CircuitOpenError",
    "get_circuit_breaker",
    # Retry
    "retry",
    # Fallback
    "with_fallback",
    # Rate Limiting
    "RateLimiter",
    "rate_limited",
    # Timeout
    "timeout",
    "TimeoutConfig",
    "timeout_context",
    # Error Aggregation
    "ErrorAggregator",
    "AggregatedError",
    # Graceful Degradation
    "GracefulService",
    # Combined Decorator
    "resilient",
]
