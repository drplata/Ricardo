"""
Cache Utilities with TTL and LRU Support

Provides thread-safe caching with time-to-live (TTL) expiration
for expensive API calls and computed data.
"""

import hashlib
import json
import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import wraps
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass
class CacheEntry[T]:
    """Single cache entry with value and expiration."""

    value: T
    expires_at: float
    created_at: float = field(default_factory=time.time)
    access_count: int = 0

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    def touch(self):
        """Update access count."""
        self.access_count += 1


class TTLCache:
    """
    Thread-safe cache with Time-To-Live (TTL) expiration.

    Features:
    - Automatic expiration of stale entries
    - Maximum size limit with LRU eviction
    - Thread-safe operations
    - Cache statistics
    """

    def __init__(
        self,
        default_ttl: float = 300.0,  # 5 minutes default
        max_size: int = 1000,
        cleanup_interval: float = 60.0,  # Cleanup every 60 seconds
    ):
        """
        Initialize TTL cache.

        Args:
            default_ttl: Default time-to-live in seconds
            max_size: Maximum number of entries
            cleanup_interval: How often to run cleanup (seconds)
        """
        self.default_ttl = default_ttl
        self.max_size = max_size
        self.cleanup_interval = cleanup_interval

        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.RLock()
        self._last_cleanup = time.time()

        # Statistics
        self._hits = 0
        self._misses = 0

    def get(self, key: str, default: Any = None) -> Any | None:
        """
        Get value from cache.

        Args:
            key: Cache key
            default: Default value if not found or expired

        Returns:
            Cached value or default
        """
        with self._lock:
            self._maybe_cleanup()

            entry = self._cache.get(key)
            if entry is None:
                self._misses += 1
                return default

            if entry.is_expired:
                del self._cache[key]
                self._misses += 1
                return default

            # Move to end (LRU update)
            self._cache.move_to_end(key)
            entry.touch()
            self._hits += 1

            return entry.value

    def set(self, key: str, value: Any, ttl: float | None = None) -> None:
        """
        Set value in cache.

        Args:
            key: Cache key
            value: Value to cache
            ttl: Time-to-live in seconds (uses default if not specified)
        """
        ttl = ttl if ttl is not None else self.default_ttl

        with self._lock:
            # Evict oldest if at capacity
            while len(self._cache) >= self.max_size:
                self._cache.popitem(last=False)

            self._cache[key] = CacheEntry(value=value, expires_at=time.time() + ttl)

    def delete(self, key: str) -> bool:
        """Delete entry from cache."""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False

    def clear(self) -> None:
        """Clear all entries."""
        with self._lock:
            self._cache.clear()

    def _maybe_cleanup(self) -> None:
        """Run cleanup if needed."""
        now = time.time()
        if now - self._last_cleanup < self.cleanup_interval:
            return

        self._last_cleanup = now
        expired_keys = [key for key, entry in self._cache.items() if entry.is_expired]
        for key in expired_keys:
            del self._cache[key]

        if expired_keys:
            logger.debug(f"Cache cleanup: removed {len(expired_keys)} expired entries")

    @property
    def stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        with self._lock:
            total = self._hits + self._misses
            hit_rate = self._hits / total if total > 0 else 0
            return {
                "size": len(self._cache),
                "max_size": self.max_size,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": hit_rate,
                "default_ttl": self.default_ttl,
            }

    def __contains__(self, key: str) -> bool:
        """Check if key exists and is not expired."""
        return self.get(key) is not None

    def __len__(self) -> int:
        return len(self._cache)


def cached(ttl: float = 300.0, key_prefix: str = "", cache: TTLCache = None):
    """
    Decorator for caching function results.

    Args:
        ttl: Time-to-live in seconds
        key_prefix: Prefix for cache keys
        cache: TTLCache instance (creates new if not provided)

    Example:
        @cached(ttl=60, key_prefix="stock_data")
        def fetch_stock_data(ticker: str):
            return yfinance.download(ticker)
    """
    _cache = cache or TTLCache(default_ttl=ttl)

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Create cache key from function name and arguments
            key_data = {"func": func.__name__, "args": args, "kwargs": sorted(kwargs.items())}
            key_str = json.dumps(key_data, default=str, sort_keys=True)
            cache_key = f"{key_prefix}:{hashlib.md5(key_str.encode()).hexdigest()}"

            # Try cache first
            cached_value = _cache.get(cache_key)
            if cached_value is not None:
                logger.debug(f"Cache hit for {func.__name__}")
                return cached_value

            # Call function and cache result
            result = func(*args, **kwargs)
            _cache.set(cache_key, result, ttl)

            return result

        # Attach cache for manual management
        wrapper.cache = _cache
        wrapper.clear_cache = _cache.clear

        return wrapper

    return decorator


class RateLimiter:
    """
    Token bucket rate limiter for API calls.

    Limits the rate of operations to prevent API throttling.
    """

    def __init__(
        self,
        rate: float = 1.0,  # Operations per second
        burst: int = 10,  # Maximum burst size
        name: str = "default",
    ):
        """
        Initialize rate limiter.

        Args:
            rate: Allowed operations per second
            burst: Maximum burst (bucket size)
            name: Limiter name for logging
        """
        self.rate = rate
        self.burst = burst
        self.name = name

        self._tokens = float(burst)
        self._last_update = time.time()
        self._lock = threading.Lock()

        # Statistics
        self._total_requests = 0
        self._throttled_requests = 0

    def acquire(self, timeout: float = None) -> bool:
        """
        Acquire a token (blocking).

        Args:
            timeout: Maximum time to wait (None = wait forever)

        Returns:
            True if token acquired, False if timeout
        """
        start = time.time()

        while True:
            with self._lock:
                self._refill()

                if self._tokens >= 1:
                    self._tokens -= 1
                    self._total_requests += 1
                    return True

                self._throttled_requests += 1

            # Calculate wait time
            wait_time = (1 - self._tokens) / self.rate

            if timeout is not None:
                elapsed = time.time() - start
                if elapsed + wait_time > timeout:
                    return False
                wait_time = min(wait_time, timeout - elapsed)

            # Sync sleep: use async_acquire() from async contexts instead
            time.sleep(wait_time)

    async def async_acquire(self, timeout: float = None) -> bool:
        """
        Async version of acquire that uses asyncio.sleep instead of time.sleep.

        Use this from async contexts to avoid blocking the event loop.
        """
        import asyncio

        start = time.time()

        while True:
            with self._lock:
                self._refill()

                if self._tokens >= 1:
                    self._tokens -= 1
                    self._total_requests += 1
                    return True

                self._throttled_requests += 1

            # Calculate wait time
            wait_time = (1 - self._tokens) / self.rate

            if timeout is not None:
                elapsed = time.time() - start
                if elapsed + wait_time > timeout:
                    return False
                wait_time = min(wait_time, timeout - elapsed)

            await asyncio.sleep(wait_time)

    def try_acquire(self) -> bool:
        """
        Try to acquire a token (non-blocking).

        Returns:
            True if token acquired, False otherwise
        """
        with self._lock:
            self._refill()

            if self._tokens >= 1:
                self._tokens -= 1
                self._total_requests += 1
                return True

            self._throttled_requests += 1
            return False

    def _refill(self) -> None:
        """Refill tokens based on elapsed time."""
        now = time.time()
        elapsed = now - self._last_update
        self._tokens = min(self.burst, self._tokens + elapsed * self.rate)
        self._last_update = now

    @property
    def stats(self) -> dict[str, Any]:
        """Get rate limiter statistics."""
        with self._lock:
            throttle_rate = (
                self._throttled_requests / self._total_requests if self._total_requests > 0 else 0
            )
            return {
                "name": self.name,
                "rate": self.rate,
                "burst": self.burst,
                "total_requests": self._total_requests,
                "throttled_requests": self._throttled_requests,
                "throttle_rate": throttle_rate,
                "available_tokens": self._tokens,
            }


def rate_limited(rate: float = 1.0, burst: int = 10, limiter: RateLimiter = None):
    """
    Decorator for rate-limiting function calls.

    Args:
        rate: Allowed calls per second
        burst: Maximum burst size
        limiter: RateLimiter instance (creates new if not provided)

    Example:
        @rate_limited(rate=2.0, burst=5)  # Max 2 calls/second, burst of 5
        def call_api(endpoint: str):
            return requests.get(endpoint)
    """
    _limiter = limiter or RateLimiter(rate=rate, burst=burst)

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            _limiter.acquire()
            return func(*args, **kwargs)

        wrapper.limiter = _limiter

        return wrapper

    return decorator


# Global cache instances for common use cases
_stock_data_cache = TTLCache(default_ttl=300, max_size=500)  # 5 min TTL
_api_cache = TTLCache(default_ttl=60, max_size=100)  # 1 min TTL

# Global rate limiters
_yfinance_limiter = RateLimiter(rate=2.0, burst=10, name="yfinance")
_sec_limiter = RateLimiter(rate=0.1, burst=3, name="sec_edgar")  # SEC rate limit
_ddgs_limiter = RateLimiter(rate=0.5, burst=5, name="duckduckgo")


def get_stock_cache() -> TTLCache:
    """Get the global stock data cache."""
    return _stock_data_cache


def get_api_cache() -> TTLCache:
    """Get the global API cache."""
    return _api_cache


def get_yfinance_limiter() -> RateLimiter:
    """Get the yfinance rate limiter."""
    return _yfinance_limiter


def get_sec_limiter() -> RateLimiter:
    """Get the SEC EDGAR rate limiter."""
    return _sec_limiter


def get_ddgs_limiter() -> RateLimiter:
    """Get the DuckDuckGo rate limiter."""
    return _ddgs_limiter
