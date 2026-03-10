"""
Enhanced Caching Layer

Production-ready caching with Redis backend and in-memory fallback.

Features:
- Redis primary cache with connection pooling
- In-memory fallback for development/testing
- Cache decorators for easy integration
- TTL management and cache invalidation
- Serialization handling (JSON, pickle)
- Namespace support for cache organization
- Cache statistics and monitoring
"""

import functools
import hashlib
import json
import logging
import random
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


# =============================================================================
# CONFIGURATION
# =============================================================================


class CacheBackend(StrEnum):
    """Supported cache backends."""

    REDIS = "redis"
    MEMORY = "memory"


@dataclass
class CacheConfig:
    """Cache configuration."""

    backend: CacheBackend = CacheBackend.MEMORY
    redis_url: str = "redis://localhost:6379/0"
    default_ttl: int = 300  # 5 minutes
    max_memory_items: int = 10000
    key_prefix: str = "si:"  # strategy-investor prefix
    serializer: str = "json"  # json or pickle
    jitter_pct: float = 0.1  # ±10 % TTL jitter to prevent stampede


def _jittered_ttl(ttl: int, jitter_pct: float = 0.1) -> int:
    """Apply random jitter to a TTL to prevent thundering-herd expiry."""
    if ttl <= 0 or jitter_pct <= 0:
        return ttl
    delta = int(ttl * jitter_pct)
    return max(1, ttl + random.randint(-delta, delta))


# ---------------------------------------------------------------------------
# Singleflight — deduplicate concurrent cache-fill calls for the same key
# ---------------------------------------------------------------------------


class Singleflight:
    """Ensures only one thread fills a given cache key at a time.

    Other callers for the same key block until the first caller finishes,
    then receive the same result — preventing a thundering herd on cache miss.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._in_flight: dict[str, threading.Event] = {}
        self._results: dict[str, Any] = {}

    def do(self, key: str, factory: Callable[[], T]) -> T:
        """Execute *factory* at most once per key concurrently."""
        with self._lock:
            if key in self._in_flight:
                # Another thread is already computing — grab its event
                event = self._in_flight[key]
                is_leader = False
            else:
                # We are the leader — register an event for followers
                event = threading.Event()
                self._in_flight[key] = event
                is_leader = True

        # Everything below is OUTSIDE the lock

        if is_leader:
            try:
                value = factory()
                self._results[key] = value
            finally:
                event.set()  # wake up any waiting followers
                with self._lock:
                    self._in_flight.pop(key, None)
            return value
        else:
            # Follower — wait for the leader to finish
            event.wait(timeout=30)
            return self._results.pop(key, None)


# =============================================================================
# CACHE BACKENDS
# =============================================================================


class BaseCacheBackend:
    """Base class for cache backends."""

    def get(self, key: str) -> Any | None:
        raise NotImplementedError

    def set(self, key: str, value: Any, ttl: int | None = None) -> bool:
        raise NotImplementedError

    def delete(self, key: str) -> bool:
        raise NotImplementedError

    def exists(self, key: str) -> bool:
        raise NotImplementedError

    def clear(self, pattern: str | None = None) -> int:
        raise NotImplementedError

    def get_stats(self) -> dict:
        raise NotImplementedError


class MemoryCacheBackend(BaseCacheBackend):
    """In-memory cache backend with TTL support."""

    def __init__(self, max_items: int = 10000):
        self.max_items = max_items
        self._cache: dict[str, tuple[Any, float]] = {}  # key -> (value, expires_at)
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Any | None:
        if key not in self._cache:
            self._misses += 1
            return None

        value, expires_at = self._cache[key]

        # Check expiration
        if expires_at and time.time() > expires_at:
            del self._cache[key]
            self._misses += 1
            return None

        self._hits += 1
        return value

    def set(self, key: str, value: Any, ttl: int | None = None) -> bool:
        # Enforce size limit
        if len(self._cache) >= self.max_items:
            self._evict_expired()
            if len(self._cache) >= self.max_items:
                # Remove oldest items
                to_remove = len(self._cache) - self.max_items + 100
                for k in list(self._cache.keys())[:to_remove]:
                    del self._cache[k]

        expires_at = time.time() + ttl if ttl else None
        self._cache[key] = (value, expires_at)
        return True

    def delete(self, key: str) -> bool:
        if key in self._cache:
            del self._cache[key]
            return True
        return False

    def exists(self, key: str) -> bool:
        if key not in self._cache:
            return False

        value, expires_at = self._cache[key]
        if expires_at and time.time() > expires_at:
            del self._cache[key]
            return False

        return True

    def clear(self, pattern: str | None = None) -> int:
        if pattern is None:
            count = len(self._cache)
            self._cache.clear()
            return count

        # Simple pattern matching (just prefix for now)
        count = 0
        for key in list(self._cache.keys()):
            if key.startswith(pattern.rstrip("*")):
                del self._cache[key]
                count += 1
        return count

    def get_stats(self) -> dict:
        total = self._hits + self._misses
        return {
            "backend": "memory",
            "items": len(self._cache),
            "max_items": self.max_items,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(self._hits / total * 100, 2) if total > 0 else 0,
        }

    def _evict_expired(self) -> int:
        """Remove expired items."""
        now = time.time()
        expired = [k for k, (v, exp) in self._cache.items() if exp and now > exp]
        for key in expired:
            del self._cache[key]
        return len(expired)


class RedisCacheBackend(BaseCacheBackend):
    """Redis cache backend."""

    def __init__(self, redis_url: str, serializer: str = "json"):
        self.redis_url = redis_url
        self.serializer = serializer
        self._redis = None
        self._hits = 0
        self._misses = 0

    @property
    def redis(self):
        """Lazy Redis connection via shared pool (PERF-007)."""
        if self._redis is None:
            try:
                from src.core.redis_pool import get_redis

                self._redis = get_redis(decode=False)
                if self._redis is None:
                    logger.error("Failed to connect to Redis via shared pool")
            except Exception as e:
                logger.error(f"Failed to connect to Redis: {e}")
                self._redis = None
        return self._redis

    def _serialize(self, value: Any) -> bytes:
        """Serialize value for storage."""
        # 12-04 PERF/SEC: always use JSON to avoid pickle RCE vector
        return json.dumps(value, default=str).encode("utf-8")

    def _deserialize(self, data: bytes) -> Any:
        """Deserialize value from storage."""
        try:
            return json.loads(data.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            logger.warning("Non-JSON value in Redis cache — skipping pickle fallback")
            return None

    def get(self, key: str) -> Any | None:
        if not self.redis:
            return None

        try:
            data = self.redis.get(key)
            if data is None:
                self._misses += 1
                return None

            self._hits += 1
            return self._deserialize(data)
        except Exception as e:
            logger.error(f"Redis get error: {e}")
            self._misses += 1
            return None

    def set(self, key: str, value: Any, ttl: int | None = None) -> bool:
        if not self.redis:
            return False

        try:
            data = self._serialize(value)
            if ttl:
                return self.redis.setex(key, ttl, data)
            else:
                return self.redis.set(key, data)
        except Exception as e:
            logger.error(f"Redis set error: {e}")
            return False

    def delete(self, key: str) -> bool:
        if not self.redis:
            return False

        try:
            return self.redis.delete(key) > 0
        except Exception as e:
            logger.error(f"Redis delete error: {e}")
            return False

    def exists(self, key: str) -> bool:
        if not self.redis:
            return False

        try:
            return self.redis.exists(key) > 0
        except Exception as e:
            logger.error(f"Redis exists error: {e}")
            return False

    def clear(self, pattern: str | None = None) -> int:
        if not self.redis:
            return 0

        try:
            if pattern is None:
                return self.redis.flushdb()

            # Use SCAN for pattern matching
            count = 0
            cursor = 0
            while True:
                cursor, keys = self.redis.scan(cursor, match=pattern, count=100)
                if keys:
                    count += self.redis.delete(*keys)
                if cursor == 0:
                    break
            return count
        except Exception as e:
            logger.error(f"Redis clear error: {e}")
            return 0

    def get_stats(self) -> dict:
        total = self._hits + self._misses
        stats = {
            "backend": "redis",
            "connected": self.redis is not None,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(self._hits / total * 100, 2) if total > 0 else 0,
        }

        if self.redis:
            try:
                info = self.redis.info("memory")
                stats["used_memory"] = info.get("used_memory_human", "unknown")
            except Exception as e:
                logger.warning("Unexpected error fetching Redis memory info: %s", e, exc_info=True)

        return stats


# =============================================================================
# CACHE SERVICE
# =============================================================================


class CacheService:
    """
    Main cache service with namespace support and statistics.

    Usage:
        cache = CacheService()

        # Basic operations
        cache.set("user:123", user_data, ttl=3600)
        user = cache.get("user:123")

        # With namespace
        cache.set("profile", data, namespace="user:123")

        # Delete by pattern
        cache.clear("user:123:*")
    """

    def __init__(self, config: CacheConfig | None = None):
        self.config = config or CacheConfig()

        # Initialize backend
        if self.config.backend == CacheBackend.REDIS:
            self._backend = RedisCacheBackend(
                self.config.redis_url,
                self.config.serializer,
            )
            # Fall back to memory if Redis unavailable
            if not self._backend.redis:
                logger.warning("Redis unavailable, falling back to memory cache")
                self._backend = MemoryCacheBackend(self.config.max_memory_items)
        else:
            self._backend = MemoryCacheBackend(self.config.max_memory_items)

    def _make_key(self, key: str, namespace: str | None = None) -> str:
        """Build full cache key with prefix and namespace."""
        parts = [self.config.key_prefix]
        if namespace:
            parts.append(namespace)
        parts.append(key)
        return ":".join(parts)

    def get(
        self,
        key: str,
        namespace: str | None = None,
        default: Any = None,
    ) -> Any:
        """Get value from cache."""
        full_key = self._make_key(key, namespace)
        value = self._backend.get(full_key)
        return value if value is not None else default

    def set(
        self,
        key: str,
        value: Any,
        ttl: int | None = None,
        namespace: str | None = None,
    ) -> bool:
        """Set value in cache with TTL jitter to prevent stampede."""
        full_key = self._make_key(key, namespace)
        ttl = ttl or self.config.default_ttl
        ttl = _jittered_ttl(ttl, self.config.jitter_pct)
        return self._backend.set(full_key, value, ttl)

    def delete(self, key: str, namespace: str | None = None) -> bool:
        """Delete value from cache."""
        full_key = self._make_key(key, namespace)
        return self._backend.delete(full_key)

    def exists(self, key: str, namespace: str | None = None) -> bool:
        """Check if key exists."""
        full_key = self._make_key(key, namespace)
        return self._backend.exists(full_key)

    def clear(self, pattern: str | None = None) -> int:
        """Clear cache entries matching pattern."""
        if pattern:
            pattern = self._make_key(pattern)
        return self._backend.clear(pattern)

    _singleflight = Singleflight()

    def get_or_set(
        self,
        key: str,
        factory: Callable[[], T],
        ttl: int | None = None,
        namespace: str | None = None,
    ) -> T:
        """Get value from cache or compute and store it.

        Uses singleflight to ensure only one caller fills the cache for a
        given key when multiple threads race on a cache miss.
        """
        value = self.get(key, namespace)
        if value is not None:
            return value

        full_key = self._make_key(key, namespace)

        def _fill() -> T:
            val = factory()
            self.set(key, val, ttl, namespace)
            return val

        return self._singleflight.do(full_key, _fill)

    def get_stats(self) -> dict:
        """Get cache statistics."""
        return self._backend.get_stats()


# =============================================================================
# CACHE DECORATORS
# =============================================================================


def cached(
    ttl: int = 300,
    namespace: str | None = None,
    key_builder: Callable[..., str] | None = None,
    cache_none: bool = False,
):
    """
    Decorator to cache function results.

    Args:
        ttl: Time-to-live in seconds
        namespace: Cache namespace
        key_builder: Custom function to build cache key
        cache_none: Whether to cache None results

    Usage:
        @cached(ttl=3600)
        def get_user(user_id: str) -> dict:
            return db.get_user(user_id)

        @cached(ttl=60, key_builder=lambda x, y: f"{x}:{y}")
        def get_data(x: int, y: int) -> dict:
            return expensive_computation(x, y)
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            cache = get_cache_service()

            # Build cache key
            if key_builder:
                key = key_builder(*args, **kwargs)
            else:
                # Default key from function name and arguments
                key_parts = [func.__name__]
                key_parts.extend(str(arg) for arg in args)
                key_parts.extend(f"{k}={v}" for k, v in sorted(kwargs.items()))
                key = ":".join(key_parts)

            # Hash long keys
            if len(key) > 200:
                key = hashlib.md5(key.encode()).hexdigest()

            # Try cache
            cached_value = cache.get(key, namespace=namespace)
            if cached_value is not None:
                return cached_value

            # Compute value
            value = func(*args, **kwargs)

            # Cache result
            if value is not None or cache_none:
                cache.set(key, value, ttl=ttl, namespace=namespace)

            return value

        return wrapper

    return decorator


def invalidate_cache(
    pattern: str,
    namespace: str | None = None,
):
    """
    Decorator to invalidate cache after function execution.

    Usage:
        @invalidate_cache("user:*")
        def update_user(user_id: str, data: dict):
            db.update_user(user_id, data)
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            result = func(*args, **kwargs)

            # Invalidate cache
            cache = get_cache_service()
            cache.clear(pattern)

            return result

        return wrapper

    return decorator


# =============================================================================
# SPECIALIZED CACHES
# =============================================================================


class QuoteCache:
    """Specialized cache for market quotes with short TTL."""

    def __init__(self, cache: CacheService):
        self.cache = cache
        self.namespace = "quotes"
        self.ttl = 15  # 15 seconds for real-time quotes

    def get_quote(self, symbol: str) -> dict | None:
        return self.cache.get(symbol, namespace=self.namespace)

    def set_quote(self, symbol: str, quote: dict) -> bool:
        return self.cache.set(symbol, quote, ttl=self.ttl, namespace=self.namespace)

    def get_quotes(self, symbols: list[str]) -> dict[str, dict | None]:
        return {s: self.get_quote(s) for s in symbols}

    def set_quotes(self, quotes: dict[str, dict]) -> None:
        for symbol, quote in quotes.items():
            self.set_quote(symbol, quote)


class FundamentalCache:
    """Cache for fundamental data with longer TTL."""

    def __init__(self, cache: CacheService):
        self.cache = cache
        self.namespace = "fundamentals"
        self.ttl = 3600  # 1 hour for fundamental data

    def get_fundamentals(self, symbol: str) -> dict | None:
        return self.cache.get(symbol, namespace=self.namespace)

    def set_fundamentals(self, symbol: str, data: dict) -> bool:
        return self.cache.set(symbol, data, ttl=self.ttl, namespace=self.namespace)

    def invalidate(self, symbol: str) -> bool:
        return self.cache.delete(symbol, namespace=self.namespace)


class AnalysisCache:
    """Cache for analysis results with medium TTL."""

    def __init__(self, cache: CacheService):
        self.cache = cache
        self.namespace = "analysis"
        self.ttl = 1800  # 30 minutes for analysis

    def get_analysis(self, key: str) -> dict | None:
        return self.cache.get(key, namespace=self.namespace)

    def set_analysis(self, key: str, result: dict) -> bool:
        return self.cache.set(key, result, ttl=self.ttl, namespace=self.namespace)

    def make_key(self, symbol: str, analysis_type: str, **params) -> str:
        """Build analysis cache key."""
        parts = [symbol, analysis_type]
        parts.extend(f"{k}={v}" for k, v in sorted(params.items()))
        return ":".join(parts)


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_cache_service: CacheService | None = None


def get_cache_service() -> CacheService:
    """Get the singleton cache service."""
    global _cache_service
    if _cache_service is None:
        # Auto-configure based on centralized config
        from src.config.settings import config as app_config

        redis_url = app_config.REDIS_URL
        if redis_url:
            cache_cfg = CacheConfig(
                backend=CacheBackend.REDIS,
                redis_url=redis_url,
            )
        else:
            cache_cfg = CacheConfig(backend=CacheBackend.MEMORY)

        _cache_service = CacheService(cache_cfg)

    return _cache_service


def get_quote_cache() -> QuoteCache:
    """Get quote cache instance."""
    return QuoteCache(get_cache_service())


def get_fundamental_cache() -> FundamentalCache:
    """Get fundamental cache instance."""
    return FundamentalCache(get_cache_service())


def get_analysis_cache() -> AnalysisCache:
    """Get analysis cache instance."""
    return AnalysisCache(get_cache_service())
