"""
Caching and Error Handling Utilities

Provides:
- In-memory LRU caching with TTL
- Redis caching (optional)
- Circuit breaker pattern
- Retry with exponential backoff
- Graceful degradation
- Timeout handling (cross-platform)

Based on resilience patterns from "Release It!" by Michael Nygard
"""

from __future__ import annotations

import logging
import os
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from functools import wraps
from threading import Lock
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


# =============================================================================
# In-Memory Cache with TTL
# =============================================================================


class TTLCache:
    """
    Thread-safe in-memory cache with TTL and LRU eviction.

    Features:
    - Automatic expiration
    - LRU eviction when max size reached
    - Thread-safe operations
    - Statistics tracking
    """

    def __init__(
        self,
        max_size: int = 1000,
        default_ttl: int = 300,  # 5 minutes
        name: str = "cache",
    ) -> None:
        self.max_size = max_size
        self.default_ttl = default_ttl
        self.name = name
        self._cache: OrderedDict[str, tuple[Any, float]] = OrderedDict()
        self._lock = Lock()
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Any | None:
        """Get value from cache if exists and not expired."""
        with self._lock:
            if key not in self._cache:
                self._misses += 1
                return None

            value, expires_at = self._cache[key]

            if time.time() > expires_at:
                # Expired
                del self._cache[key]
                self._misses += 1
                return None

            # Move to end (most recently used)
            self._cache.move_to_end(key)
            self._hits += 1
            return value

    def set(self, key: str, value: Any, ttl: int = None) -> None:
        """Set value in cache with TTL."""
        ttl = ttl or self.default_ttl
        expires_at = time.time() + ttl

        with self._lock:
            # Remove if exists
            if key in self._cache:
                del self._cache[key]

            # Evict oldest if at capacity
            while len(self._cache) >= self.max_size:
                self._cache.popitem(last=False)

            self._cache[key] = (value, expires_at)

    def delete(self, key: str) -> bool:
        """Delete key from cache."""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False

    def clear(self) -> None:
        """Clear all cache entries."""
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0

    def cleanup(self) -> int:
        """Remove expired entries. Returns count removed."""
        now = time.time()
        removed = 0

        with self._lock:
            expired_keys = [k for k, (_, expires_at) in self._cache.items() if now > expires_at]
            for k in expired_keys:
                del self._cache[k]
                removed += 1

        return removed

    @property
    def stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        total = self._hits + self._misses
        hit_rate = self._hits / total if total > 0 else 0

        return {
            "name": self.name,
            "size": len(self._cache),
            "max_size": self.max_size,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": f"{hit_rate:.1%}",
        }


# Global cache instances
_market_data_cache = TTLCache(max_size=500, default_ttl=60, name="market_data")
_stock_info_cache = TTLCache(max_size=200, default_ttl=300, name="stock_info")
_valuation_cache = TTLCache(max_size=100, default_ttl=600, name="valuation")


def get_cache(name: str) -> TTLCache:
    """Get cache by name."""
    caches = {
        "market_data": _market_data_cache,
        "stock_info": _stock_info_cache,
        "valuation": _valuation_cache,
    }
    return caches.get(name, _market_data_cache)


# =============================================================================
# Caching Decorator
# =============================================================================


def cached(cache_name: str = "market_data", ttl: int = None, key_prefix: str = "") -> Callable:
    """
    Decorator for caching function results.

    Usage:
        @cached(cache_name="stock_info", ttl=300)
        def get_stock_data(ticker: str) -> dict:
            ...
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            # Generate cache key
            cache = get_cache(cache_name)

            # Create key from function name and arguments
            key_parts = [key_prefix, func.__name__]
            key_parts.extend(str(a) for a in args)
            key_parts.extend(f"{k}={v}" for k, v in sorted(kwargs.items()))
            key = ":".join(key_parts)

            # Try cache
            result = cache.get(key)
            if result is not None:
                logger.debug(f"Cache hit: {key}")
                return result

            # Execute function
            result = func(*args, **kwargs)

            # Store in cache
            if result is not None:
                cache.set(key, result, ttl)

            return result

        return wrapper

    return decorator


# =============================================================================
# Circuit Breaker Pattern
# =============================================================================


class CircuitState(Enum):
    """Circuit breaker states."""

    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Failing, reject calls
    HALF_OPEN = "half_open"  # Testing recovery


@dataclass
class CircuitBreaker:
    """
    Circuit breaker for external service calls.

    Prevents cascading failures by:
    1. Tracking failure rate
    2. Opening circuit when threshold exceeded
    3. Allowing test calls after cooldown
    4. Closing circuit on success

    Based on Michael Nygard's "Release It!" patterns.
    """

    name: str
    failure_threshold: int = 5  # Failures before opening
    reset_timeout: int = 30  # Seconds before trying again
    half_open_max_calls: int = 3  # Test calls in half-open

    # State
    state: CircuitState = CircuitState.CLOSED
    failures: int = 0
    successes: int = 0
    last_failure_time: float = 0
    half_open_calls: int = 0

    _lock: Lock = field(default_factory=Lock)

    def __call__(self, func: Callable) -> Callable:
        """Use as decorator."""

        @wraps(func)
        def wrapper(*args, **kwargs):
            return self.call(func, *args, **kwargs)

        return wrapper

    def call(self, func: Callable, *args, **kwargs) -> Any:
        """Execute function through circuit breaker."""
        with self._lock:
            if not self._can_proceed():
                raise CircuitOpenError(f"Circuit {self.name} is open. Try again later.")

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception:
            self._on_failure()
            raise

    def _can_proceed(self) -> bool:
        """Check if call is allowed."""
        if self.state == CircuitState.CLOSED:
            return True

        if self.state == CircuitState.OPEN:
            # Check if cooldown has passed
            if time.time() - self.last_failure_time >= self.reset_timeout:
                self.state = CircuitState.HALF_OPEN
                self.half_open_calls = 0
                logger.info(f"Circuit {self.name} entering half-open state")
                return True
            return False

        # Half-open: allow limited test calls
        if self.half_open_calls < self.half_open_max_calls:
            self.half_open_calls += 1
            return True

        return False

    def _on_success(self) -> None:
        """Handle successful call."""
        with self._lock:
            self.successes += 1
            self.failures = 0

            if self.state == CircuitState.HALF_OPEN:
                # Success in half-open: close circuit
                self.state = CircuitState.CLOSED
                logger.info(f"Circuit {self.name} closed after recovery")

    def _on_failure(self) -> None:
        """Handle failed call."""
        with self._lock:
            self.failures += 1
            self.last_failure_time = time.time()

            if self.state == CircuitState.HALF_OPEN:
                # Failure in half-open: reopen
                self.state = CircuitState.OPEN
                logger.warning(f"Circuit {self.name} reopened after half-open failure")

            elif self.state == CircuitState.CLOSED:
                if self.failures >= self.failure_threshold:
                    self.state = CircuitState.OPEN
                    logger.warning(f"Circuit {self.name} opened after {self.failures} failures")

    def reset(self) -> None:
        """Manually reset circuit."""
        with self._lock:
            self.state = CircuitState.CLOSED
            self.failures = 0
            self.successes = 0
            self.half_open_calls = 0

    # ── Public API (compatible with unified_ai_service / sdlc_ai_service) ──

    def can_execute(self) -> tuple[bool, str]:
        """Check if request can proceed. Returns (allowed, reason)."""
        with self._lock:
            allowed = self._can_proceed()
            if allowed:
                return True, ""
            if self.state == CircuitState.OPEN:
                return False, f"Circuit {self.name} is OPEN"
            if self.state == CircuitState.HALF_OPEN:
                return False, f"Circuit {self.name} is HALF_OPEN (max calls reached)"
            return False, f"Circuit {self.name} unknown state"

    def record_success(self) -> None:
        """Record a successful call (public alias for _on_success)."""
        self._on_success()

    def record_failure(self, error: str = "") -> None:
        """Record a failed call (public alias for _on_failure)."""
        if error:
            logger.debug("Circuit %s failure: %s", self.name, error[:200])
        self._on_failure()

    @property
    def failure_count(self) -> int:
        """Alias for failures (backward compatibility)."""
        return self.failures

    @failure_count.setter
    def failure_count(self, value: int) -> None:
        """Allow setting failure count (backward compatibility)."""
        self.failures = value

    @property
    def recovery_timeout(self) -> int:
        """Alias for reset_timeout (backward compatibility)."""
        return self.reset_timeout


class CircuitOpenError(Exception):
    """Raised when circuit is open."""

    pass


# Pre-configured circuit breakers
_yfinance_breaker = CircuitBreaker(name="yfinance", failure_threshold=5, reset_timeout=60)
_api_breaker = CircuitBreaker(name="api", failure_threshold=3, reset_timeout=30)


def get_circuit_breaker(name: str) -> CircuitBreaker:
    """Get circuit breaker by name."""
    breakers = {
        "yfinance": _yfinance_breaker,
        "api": _api_breaker,
    }
    return breakers.get(name, CircuitBreaker(name=name))


# =============================================================================
# Retry with Exponential Backoff
# =============================================================================


def retry(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    exceptions: tuple = (Exception,),
    on_retry: Callable[[Exception, int], None] = None,
) -> Callable:
    """
    Retry decorator with exponential backoff.

    Usage:
        @retry(max_attempts=3, base_delay=1.0)
        def fetch_data():
            ...
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception = None

            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt == max_attempts:
                        logger.error(f"{func.__name__} failed after {max_attempts} attempts: {e}")
                        raise

                    # Calculate delay with jitter
                    delay = min(base_delay * (exponential_base ** (attempt - 1)), max_delay)
                    # Add jitter (±25%)
                    import random

                    delay *= 0.75 + random.random() * 0.5

                    logger.warning(
                        f"{func.__name__} attempt {attempt} failed: {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )

                    if on_retry:
                        on_retry(e, attempt)

                    # Sync sleep: this is the sync retry decorator; use async_retry for async functions
                    time.sleep(delay)

            raise last_exception

        return wrapper

    return decorator


def async_retry(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    exceptions: tuple = (Exception,),
    on_retry: Callable[[Exception, int], None] = None,
) -> Callable:
    """
    Async retry decorator with exponential backoff.

    Uses asyncio.sleep instead of time.sleep to avoid blocking the event loop.

    Usage:
        @async_retry(max_attempts=3, base_delay=1.0)
        async def fetch_data():
            ...
    """
    import asyncio
    import random

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            last_exception = None

            for attempt in range(1, max_attempts + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt == max_attempts:
                        logger.error(f"{func.__name__} failed after {max_attempts} attempts: {e}")
                        raise

                    # Calculate delay with jitter
                    delay = min(base_delay * (exponential_base ** (attempt - 1)), max_delay)
                    delay *= 0.75 + random.random() * 0.5

                    logger.warning(
                        f"{func.__name__} attempt {attempt} failed: {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )

                    if on_retry:
                        on_retry(e, attempt)

                    await asyncio.sleep(delay)

            raise last_exception

        return wrapper

    return decorator


# =============================================================================
# Fallback Pattern
# =============================================================================


def with_fallback(fallback_value: Any = None, fallback_func: Callable = None) -> Callable:
    """
    Decorator to provide fallback on failure.

    Usage:
        @with_fallback(fallback_value={"status": "unavailable"})
        def get_market_status():
            ...
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            try:
                return func(*args, **kwargs)
            except Exception as e:
                logger.warning(f"{func.__name__} failed, using fallback: {e}")

                if fallback_func:
                    return fallback_func(*args, **kwargs)
                return fallback_value

        return wrapper

    return decorator


# =============================================================================
# Rate Limiter
# =============================================================================


@dataclass
class RateLimiter:
    """
    Token bucket rate limiter.

    Limits the rate of operations to prevent API throttling.
    """

    rate: float  # Tokens per second
    capacity: int  # Maximum tokens

    tokens: float = field(default=None)
    last_update: float = field(default_factory=time.time)
    _lock: Lock = field(default_factory=Lock)

    def __post_init__(self) -> None:
        if self.tokens is None:
            self.tokens = self.capacity

    def acquire(self, tokens: int = 1, block: bool = True) -> bool:
        """
        Acquire tokens. Returns True if acquired, False if not available.

        If block=True, waits until tokens are available.
        """
        with self._lock:
            self._refill()

            if self.tokens >= tokens:
                self.tokens -= tokens
                return True

            if not block:
                return False

            # Calculate wait time
            needed = tokens - self.tokens
            wait_time = needed / self.rate

        # Wait outside lock
        # Sync sleep: use async_acquire() from async contexts instead
        time.sleep(wait_time)

        with self._lock:
            self._refill()
            self.tokens -= tokens
            return True

    async def async_acquire(self, tokens: int = 1, block: bool = True) -> bool:
        """
        Async version of acquire that uses asyncio.sleep instead of time.sleep.

        Use this from async contexts to avoid blocking the event loop.
        """
        import asyncio

        with self._lock:
            self._refill()

            if self.tokens >= tokens:
                self.tokens -= tokens
                return True

            if not block:
                return False

            # Calculate wait time
            needed = tokens - self.tokens
            wait_time = needed / self.rate

        # Wait outside lock — non-blocking
        await asyncio.sleep(wait_time)

        with self._lock:
            self._refill()
            self.tokens -= tokens
            return True

    def _refill(self) -> None:
        """Refill tokens based on elapsed time."""
        now = time.time()
        elapsed = now - self.last_update
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
        self.last_update = now


def rate_limited(rate: float = 1.0, capacity: int = 10) -> Callable:
    """
    Decorator for rate-limited functions.

    Usage:
        @rate_limited(rate=2.0, capacity=10)  # 2 calls/sec, burst of 10
        def call_api():
            ...
    """
    limiter = RateLimiter(rate=rate, capacity=capacity)

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            limiter.acquire()
            return func(*args, **kwargs)

        return wrapper

    return decorator


# =============================================================================
# Timeout Decorator
# =============================================================================

import concurrent.futures
import signal


class TimeoutConfig:
    """
    Centralized timeout configuration for external services.

    All timeouts in seconds. Can be overridden via environment variables.
    """

    # API timeouts
    ANTHROPIC_TIMEOUT: int = int(os.environ.get("ANTHROPIC_TIMEOUT", "120"))
    GROK_TIMEOUT: int = int(os.environ.get("GROK_TIMEOUT", "60"))

    # Market data
    YFINANCE_TIMEOUT: int = int(os.environ.get("YFINANCE_TIMEOUT", "30"))
    FMP_TIMEOUT: int = int(os.environ.get("FMP_TIMEOUT", "30"))
    ALPHA_VANTAGE_TIMEOUT: int = int(os.environ.get("ALPHA_VANTAGE_TIMEOUT", "30"))

    # Trading (SnapTrade)
    SNAPTRADE_TIMEOUT: int = int(os.environ.get("SNAPTRADE_TIMEOUT", "30"))

    # Payment
    STRIPE_TIMEOUT: int = int(os.environ.get("STRIPE_TIMEOUT", "30"))

    # Database
    DB_QUERY_TIMEOUT: int = int(os.environ.get("DB_QUERY_TIMEOUT", "60"))

    # News/sentiment
    NEWS_API_TIMEOUT: int = int(os.environ.get("NEWS_API_TIMEOUT", "15"))

    # Default for unspecified services
    DEFAULT_TIMEOUT: int = int(os.environ.get("DEFAULT_API_TIMEOUT", "30"))

    @classmethod
    def get(cls, service_name: str) -> int:
        """Get timeout for a service by name."""
        attr_name = f"{service_name.upper()}_TIMEOUT"
        return getattr(cls, attr_name, cls.DEFAULT_TIMEOUT)


def timeout(seconds: int, error_message: str = "Operation timed out") -> Callable:
    """
    Decorator to limit function execution time.

    Uses signal-based timeout on Unix, thread-based on Windows.

    Usage:
        @timeout(30)
        def long_running_operation():
            ...
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            # Try signal-based timeout (Unix only)
            if hasattr(signal, "SIGALRM"):
                return _signal_timeout(func, seconds, error_message, *args, **kwargs)
            else:
                # Use thread-based timeout for Windows/other
                return _thread_timeout(func, seconds, error_message, *args, **kwargs)

        return wrapper

    return decorator


def _signal_timeout(func, seconds, error_message, *args, **kwargs) -> Any:
    """Signal-based timeout (Unix)."""

    def _handler(signum, frame):
        raise TimeoutError(error_message)

    old_handler = signal.signal(signal.SIGALRM, _handler)
    signal.alarm(seconds)

    try:
        result = func(*args, **kwargs)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)

    return result


def _thread_timeout(func, seconds, error_message, *args, **kwargs) -> Any:
    """Thread-based timeout (cross-platform)."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(func, *args, **kwargs)
        try:
            return future.result(timeout=seconds)
        except concurrent.futures.TimeoutError:
            raise TimeoutError(error_message)


def timeout_context(seconds: int, error_message: str = "Operation timed out") -> Any:
    """
    Context manager for timeout.

    Usage:
        with timeout_context(30):
            long_running_operation()
    """
    import contextlib

    @contextlib.contextmanager
    def _timeout_cm():
        if hasattr(signal, "SIGALRM"):

            def _handler(signum, frame):
                raise TimeoutError(error_message)

            old_handler = signal.signal(signal.SIGALRM, _handler)
            signal.alarm(seconds)
            try:
                yield
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)
        else:
            # On Windows, just yield without timeout (context manager style)
            # The caller should use the decorator for functions
            logger.warning("Signal-based timeout not available, proceeding without timeout")
            yield

    return _timeout_cm()


# Legacy wrapper for compatibility
def timeout_legacy(seconds: int, error_message: str = "Operation timed out") -> Callable:
    """
    Legacy signal-based timeout decorator.

    Note: Only works on Unix systems with signal support.
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        def _handler(signum, frame):
            raise TimeoutError(error_message)

        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            # Set alarm
            old_handler = signal.signal(signal.SIGALRM, _handler)
            signal.alarm(seconds)

            try:
                result = func(*args, **kwargs)
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)

            return result

        return wrapper

    return decorator


# =============================================================================
# Error Aggregation
# =============================================================================


class ErrorAggregator:
    """
    Collects and aggregates errors for batch operations.

    Useful for operations that should continue despite individual failures.
    """

    def __init__(self, max_errors: int = 100) -> None:
        self.max_errors = max_errors
        self.errors: list[tuple[str, Exception]] = []
        self._lock = Lock()

    def add(self, context: str, error: Exception) -> None:
        """Add an error with context."""
        with self._lock:
            if len(self.errors) < self.max_errors:
                self.errors.append((context, error))
                logger.error(f"Error in {context}: {error}")

    def has_errors(self) -> bool:
        """Check if any errors occurred."""
        return len(self.errors) > 0

    @property
    def count(self) -> int:
        """Number of errors."""
        return len(self.errors)

    def clear(self) -> None:
        """Clear all errors."""
        with self._lock:
            self.errors.clear()

    def summary(self) -> str:
        """Get error summary."""
        if not self.errors:
            return "No errors"

        summary = [f"Total errors: {len(self.errors)}"]
        for context, error in self.errors[:10]:
            summary.append(f"  - {context}: {type(error).__name__}: {error}")

        if len(self.errors) > 10:
            summary.append(f"  ... and {len(self.errors) - 10} more")

        return "\n".join(summary)

    def raise_if_errors(self, message: str = "Multiple errors occurred") -> None:
        """Raise an exception if any errors occurred."""
        if self.errors:
            raise AggregatedError(message, self.errors)


class AggregatedError(Exception):
    """Exception containing multiple errors."""

    def __init__(self, message: str, errors: list) -> None:
        self.errors = errors
        super().__init__(f"{message}: {len(errors)} errors")


# =============================================================================
# Graceful Degradation Helper
# =============================================================================


class GracefulService:
    """
    Helper for services that should degrade gracefully.

    Provides healthy/degraded/unhealthy status tracking.
    """

    def __init__(self, name: str, health_check: Callable[[], bool] = None) -> None:
        self.name = name
        self.health_check = health_check
        self._status = "unknown"
        self._last_check = 0
        self._check_interval = 60  # seconds
        self._consecutive_failures = 0

    def is_healthy(self) -> bool:
        """Check if service is healthy."""
        now = time.time()

        if now - self._last_check < self._check_interval:
            return self._status == "healthy"

        self._last_check = now

        if self.health_check:
            try:
                if self.health_check():
                    self._status = "healthy"
                    self._consecutive_failures = 0
                    return True
            except Exception as e:
                logger.warning("Health check failed: %s", e, exc_info=True)

        self._consecutive_failures += 1

        if self._consecutive_failures >= 3:
            self._status = "unhealthy"
        else:
            self._status = "degraded"

        return False

    @property
    def status(self) -> str:
        """Get current status."""
        return self._status


# =============================================================================
# Combined Resilient Decorator
# =============================================================================

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


@asynccontextmanager
async def async_timeout_context(
    seconds: float, error_message: str = "Operation timed out"
) -> AsyncIterator[None]:
    """
    Async context manager for timeout.

    Usage:
        async with async_timeout_context(30):
            await long_running_operation()

    Or with the Director:
        async with async_timeout_context(300, "Analysis timed out"):
            result = await director.analyze(goal, capital, risk_tolerance)
    """

    async def _timeout_task():
        await asyncio.sleep(seconds)
        raise TimeoutError(error_message)

    timeout_task = asyncio.create_task(_timeout_task())
    try:
        yield
        timeout_task.cancel()
    except asyncio.CancelledError:
        raise
    finally:
        if not timeout_task.done():
            timeout_task.cancel()
            try:
                await timeout_task
            except asyncio.CancelledError as e:
                logger.debug("Timeout task cancelled during cleanup (expected): %s", e)


# =============================================================================
# Prometheus Metrics (Optional)
# =============================================================================

try:
    from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False


class AIMetrics:
    """
    Prometheus metrics for AI service monitoring.

    Usage:
        from src.utils.resilience import ai_metrics

        ai_metrics.record_request("claude", "analysis", success=True, latency=1.5, cost=0.02)
    """

    def __init__(self) -> None:
        if not PROMETHEUS_AVAILABLE:
            self._enabled = False
            return

        self._enabled = True

        # Request counters
        self.requests_total = Counter(
            "ai_requests_total", "Total AI API requests", ["provider", "request_type", "status"]
        )

        # Latency histogram
        self.request_latency = Histogram(
            "ai_request_latency_seconds",
            "AI request latency in seconds",
            ["provider", "request_type"],
            buckets=(0.5, 1, 2, 5, 10, 30, 60, 120, 300),
        )

        # Token counters
        self.tokens_total = Counter(
            "ai_tokens_total",
            "Total tokens used",
            ["provider", "direction"],  # direction: input/output
        )

        # Cost tracking
        self.cost_total = Counter("ai_cost_usd_total", "Total AI cost in USD", ["provider"])

        # Daily budget gauges
        self.daily_budget_used = Gauge(
            "ai_daily_budget_used_usd", "Daily budget used in USD", ["provider"]
        )

        self.daily_budget_remaining = Gauge(
            "ai_daily_budget_remaining_usd", "Daily budget remaining in USD", ["provider"]
        )

        # Circuit breaker state
        self.circuit_state = Gauge(
            "ai_circuit_breaker_state",
            "Circuit breaker state (0=closed, 1=half-open, 2=open)",
            ["provider"],
        )

        # Cache metrics
        self.cache_hits = Counter("ai_cache_hits_total", "AI response cache hits", ["cache_type"])

        self.cache_misses = Counter(
            "ai_cache_misses_total", "AI response cache misses", ["cache_type"]
        )

        # Fallback usage
        self.fallback_used = Counter(
            "ai_fallback_used_total",
            "Times fallback provider was used",
            ["primary_provider", "fallback_provider", "reason"],
        )

    def record_request(
        self,
        provider: str,
        request_type: str,
        success: bool,
        latency: float = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost: float = 0,
    ) -> None:
        """Record an AI request."""
        if not self._enabled:
            return

        status = "success" if success else "error"
        self.requests_total.labels(provider, request_type, status).inc()

        if latency > 0:
            self.request_latency.labels(provider, request_type).observe(latency)

        if input_tokens > 0:
            self.tokens_total.labels(provider, "input").inc(input_tokens)

        if output_tokens > 0:
            self.tokens_total.labels(provider, "output").inc(output_tokens)

        if cost > 0:
            self.cost_total.labels(provider).inc(cost)

    def update_budget(self, provider: str, used: float, remaining: float) -> None:
        """Update budget gauges."""
        if not self._enabled:
            return

        self.daily_budget_used.labels(provider).set(used)
        self.daily_budget_remaining.labels(provider).set(remaining)

    def set_circuit_state(self, provider: str, state: str) -> None:
        """Update circuit breaker state gauge."""
        if not self._enabled:
            return

        state_map = {"closed": 0, "half_open": 1, "half-open": 1, "open": 2}
        self.circuit_state.labels(provider).set(state_map.get(state.lower(), 0))

    def record_cache(self, cache_type: str, hit: bool) -> None:
        """Record cache hit/miss."""
        if not self._enabled:
            return

        if hit:
            self.cache_hits.labels(cache_type).inc()
        else:
            self.cache_misses.labels(cache_type).inc()

    def record_fallback(self, primary: str, fallback: str, reason: str) -> None:
        """Record fallback usage."""
        if not self._enabled:
            return

        self.fallback_used.labels(primary, fallback, reason).inc()

    def get_metrics(self) -> bytes:
        """Get Prometheus metrics in text format."""
        if not self._enabled:
            return b"# Prometheus client not installed"
        return generate_latest()

    @property
    def content_type(self) -> str:
        """Get content type for metrics endpoint."""
        if PROMETHEUS_AVAILABLE:
            return CONTENT_TYPE_LATEST
        return "text/plain"


# Global metrics instance
ai_metrics = AIMetrics()


def resilient(
    cache_name: str = None,
    cache_ttl: int = 300,
    circuit_name: str = None,
    max_retries: int = 3,
    fallback_value: Any = None,
    timeout_seconds: int = None,
) -> Callable:
    """
    Combined resilience decorator.

    Applies caching, circuit breaker, retry, and fallback in optimal order.

    Usage:
        @resilient(
            cache_name="stock_info",
            cache_ttl=300,
            circuit_name="yfinance",
            max_retries=3,
            fallback_value={}
        )
        def get_stock_info(ticker: str) -> dict:
            ...
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        # Build the decorator chain
        wrapped = func

        # 1. Timeout (innermost)
        if timeout_seconds:
            wrapped = timeout(timeout_seconds)(wrapped)

        # 2. Retry
        if max_retries > 1:
            wrapped = retry(max_attempts=max_retries)(wrapped)

        # 3. Circuit breaker
        if circuit_name:
            breaker = get_circuit_breaker(circuit_name)
            original_wrapped = wrapped

            @wraps(func)
            def with_circuit(*args, **kwargs):
                return breaker.call(original_wrapped, *args, **kwargs)

            wrapped = with_circuit

        # 4. Fallback
        if fallback_value is not None:
            wrapped = with_fallback(fallback_value=fallback_value)(wrapped)

        # 5. Cache (outermost)
        if cache_name:
            wrapped = cached(cache_name=cache_name, ttl=cache_ttl)(wrapped)

        return wrapped

    return decorator
