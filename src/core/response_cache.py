"""
API Response Caching Layer

Provides Redis-based response caching for expensive API endpoints
like market data, portfolio calculations, and AI analysis results.

Features:
- TTL-based expiration
- Cache invalidation patterns
- Request-based cache keys
- Compression for large responses
- Cache statistics
"""

import hashlib
import json
import logging
import zlib
from collections.abc import Callable
from functools import wraps
from typing import Any

logger = logging.getLogger(__name__)

# Check Redis availability
try:
    import redis

    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    logger.warning("redis not installed. Response caching disabled.")


class ResponseCache:
    """
    Redis-based response cache for API endpoints.

    Usage:
        cache = ResponseCache(redis_url="redis://localhost:6379/1")

        @cache.cached(ttl=300, prefix="market")
        async def get_market_data(symbol: str):
            ...
    """

    def __init__(
        self,
        redis_url: str | None = None,
        default_ttl: int = 300,
        compress_threshold: int = 1024,
        key_prefix: str = "api_cache",
    ) -> None:
        """
        Initialize the response cache.

        Args:
            redis_url: Redis connection URL
            default_ttl: Default TTL in seconds (5 minutes)
            compress_threshold: Compress responses larger than this (bytes)
            key_prefix: Prefix for all cache keys
        """
        self.default_ttl = default_ttl
        self.compress_threshold = compress_threshold
        self.key_prefix = key_prefix
        self._client: redis.Redis | None = None
        self._redis_url = redis_url
        self._stats = {"hits": 0, "misses": 0, "errors": 0}

        if REDIS_AVAILABLE and redis_url:
            self._connect(redis_url)

    def _connect(self, redis_url: str) -> bool:
        """Connect to Redis via shared pool (PERF-007)."""
        try:
            from src.core.redis_pool import get_redis

            self._client = get_redis(decode=False)
            if self._client:
                logger.info("✅ Response cache connected to Redis (shared pool)")
                return True
            else:
                logger.warning("Failed to connect to Redis for caching")
                return False
        except Exception as e:
            logger.warning(f"Failed to connect to Redis for caching: {e}")
            self._client = None
            return False

    @property
    def is_available(self) -> bool:
        """Check if cache is available."""
        return self._client is not None

    def _make_key(self, prefix: str, *args, **kwargs) -> str:
        """Generate a cache key from prefix and arguments."""
        # Create a deterministic hash of the arguments
        key_data = json.dumps(
            {"args": args, "kwargs": kwargs},
            sort_keys=True,
            default=str,
        )
        key_hash = hashlib.md5(key_data.encode()).hexdigest()[:16]
        return f"{self.key_prefix}:{prefix}:{key_hash}"

    def _serialize(self, value: Any) -> bytes:
        """Serialize value for storage."""
        data = json.dumps(value, default=str).encode("utf-8")

        # Compress if large
        if len(data) > self.compress_threshold:
            compressed = zlib.compress(data, level=6)
            # Only use compression if it actually saves space
            if len(compressed) < len(data):
                return b"Z" + compressed

        return b"R" + data  # R for raw

    def _deserialize(self, data: bytes) -> Any:
        """Deserialize value from storage."""
        if data[0:1] == b"Z":
            # Compressed
            data = zlib.decompress(data[1:])
        else:
            # Raw (skip the 'R' marker)
            data = data[1:]

        return json.loads(data.decode("utf-8"))

    def get(self, key: str) -> Any | None:
        """Get a value from cache."""
        if not self._client:
            return None

        try:
            data = self._client.get(key)
            if data:
                self._stats["hits"] += 1
                return self._deserialize(data)
            self._stats["misses"] += 1
            return None
        except Exception as e:
            self._stats["errors"] += 1
            logger.debug(f"Cache get error: {e}")
            return None

    def set(self, key: str, value: Any, ttl: int | None = None) -> bool:
        """Set a value in cache."""
        if not self._client:
            return False

        try:
            data = self._serialize(value)
            self._client.setex(key, ttl or self.default_ttl, data)
            return True
        except Exception as e:
            self._stats["errors"] += 1
            logger.debug(f"Cache set error: {e}")
            return False

    def delete(self, key: str) -> bool:
        """Delete a value from cache."""
        if not self._client:
            return False

        try:
            self._client.delete(key)
            return True
        except Exception:
            return False

    def invalidate_pattern(self, pattern: str) -> int:
        """
        Invalidate all keys matching a pattern.

        Args:
            pattern: Glob pattern (e.g., "api_cache:market:*")

        Returns:
            Number of keys deleted
        """
        if not self._client:
            return 0

        try:
            full_pattern = f"{self.key_prefix}:{pattern}"
            keys = list(self._client.scan_iter(match=full_pattern, count=100))
            if keys:
                return self._client.delete(*keys)
            return 0
        except Exception as e:
            logger.debug(f"Cache invalidate error: {e}")
            return 0

    def cached(
        self,
        ttl: int | None = None,
        prefix: str = "default",
        key_builder: Callable | None = None,
        condition: Callable | None = None,
    ) -> Callable:
        """
        Decorator to cache function results.

        Args:
            ttl: Cache TTL in seconds
            prefix: Key prefix for this function
            key_builder: Custom function to build cache key
            condition: Function to determine if result should be cached

        Usage:
            @cache.cached(ttl=300, prefix="market")
            async def get_market_data(symbol: str):
                # Expensive operation
                return data
        """

        def decorator(func: Callable) -> Callable:
            @wraps(func)
            async def async_wrapper(*args, **kwargs) -> Any:
                # Skip cache if not available
                if not self._client:
                    return await func(*args, **kwargs)

                # Build cache key
                if key_builder:
                    cache_key = key_builder(*args, **kwargs)
                else:
                    cache_key = self._make_key(prefix, *args, **kwargs)

                # Try to get from cache
                cached_result = self.get(cache_key)
                if cached_result is not None:
                    logger.debug(f"Cache HIT: {cache_key}")
                    return cached_result

                # Execute function
                result = await func(*args, **kwargs)

                # Cache result if condition is met
                should_cache = condition(result) if condition else True
                if should_cache and result is not None:
                    self.set(cache_key, result, ttl)
                    logger.debug(f"Cache SET: {cache_key}")

                return result

            @wraps(func)
            def sync_wrapper(*args, **kwargs) -> Any:
                # Skip cache if not available
                if not self._client:
                    return func(*args, **kwargs)

                # Build cache key
                if key_builder:
                    cache_key = key_builder(*args, **kwargs)
                else:
                    cache_key = self._make_key(prefix, *args, **kwargs)

                # Try to get from cache
                cached_result = self.get(cache_key)
                if cached_result is not None:
                    logger.debug(f"Cache HIT: {cache_key}")
                    return cached_result

                # Execute function
                result = func(*args, **kwargs)

                # Cache result if condition is met
                should_cache = condition(result) if condition else True
                if should_cache and result is not None:
                    self.set(cache_key, result, ttl)
                    logger.debug(f"Cache SET: {cache_key}")

                return result

            # Return appropriate wrapper based on function type
            import asyncio

            if asyncio.iscoroutinefunction(func):
                return async_wrapper
            return sync_wrapper

        return decorator

    def get_stats(self) -> dict:
        """Get cache statistics."""
        total = self._stats["hits"] + self._stats["misses"]
        hit_rate = (self._stats["hits"] / total * 100) if total > 0 else 0

        return {
            **self._stats,
            "total_requests": total,
            "hit_rate_percent": round(hit_rate, 2),
            "available": self.is_available,
        }

    def clear_stats(self) -> None:
        """Reset statistics."""
        self._stats = {"hits": 0, "misses": 0, "errors": 0}


# =============================================================================
# CACHE INSTANCES
# =============================================================================

# Global cache instances with different TTLs
from src.config.settings import config as app_config

_redis_url = app_config.REDIS_URL

# Short-lived cache for real-time data (1 minute)
realtime_cache = ResponseCache(
    redis_url=_redis_url,
    default_ttl=60,
    key_prefix="rt_cache",
)

# Medium cache for market data (5 minutes)
market_cache = ResponseCache(
    redis_url=_redis_url,
    default_ttl=300,
    key_prefix="mkt_cache",
)

# Long cache for expensive calculations (30 minutes)
analysis_cache = ResponseCache(
    redis_url=_redis_url,
    default_ttl=1800,
    key_prefix="analysis_cache",
)

# Very long cache for static data (1 hour)
static_cache = ResponseCache(
    redis_url=_redis_url,
    default_ttl=3600,
    key_prefix="static_cache",
)


# =============================================================================
# CONVENIENCE DECORATORS
# =============================================================================


def cache_market_data(ttl: int = 300) -> Callable:
    """Cache market data responses (5 min default)."""
    return market_cache.cached(ttl=ttl, prefix="market")


def cache_portfolio(ttl: int = 300) -> Callable:
    """Cache portfolio calculations (5 min default)."""
    return analysis_cache.cached(ttl=ttl, prefix="portfolio")


def cache_analysis(ttl: int = 1800) -> Callable:
    """Cache AI analysis results (30 min default)."""
    return analysis_cache.cached(ttl=ttl, prefix="ai_analysis")


def cache_strategies(ttl: int = 3600) -> Callable:
    """Cache strategy data (1 hour default)."""
    return static_cache.cached(ttl=ttl, prefix="strategies")


# =============================================================================
# CACHE INVALIDATION HELPERS
# =============================================================================


def invalidate_user_cache(user_id: str) -> None:
    """Invalidate all cache entries for a user."""
    patterns = [
        f"portfolio:*{user_id}*",
        f"ai_analysis:*{user_id}*",
    ]
    for pattern in patterns:
        analysis_cache.invalidate_pattern(pattern)
        market_cache.invalidate_pattern(pattern)


def invalidate_market_cache(symbol: str | None = None) -> None:
    """Invalidate market data cache, optionally for a specific symbol."""
    if symbol:
        market_cache.invalidate_pattern(f"market:*{symbol}*")
    else:
        market_cache.invalidate_pattern("market:*")
