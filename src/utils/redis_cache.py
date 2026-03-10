"""
Redis Cache Layer

Production-ready caching with Redis backend.
Falls back to in-memory TTL cache if Redis is unavailable.
"""

import hashlib
import json
import logging
import os
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from functools import wraps
from typing import Any

logger = logging.getLogger(__name__)

# Redis configuration
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
REDIS_ENABLED = os.environ.get("REDIS_ENABLED", "false").lower() == "true"


def get_redis_client():
    """
    Get Redis client from the shared connection pool.

    Uses the centralised pool from src.core.redis_pool rather than opening
    a separate TCP connection — fixes the duplicate-connection issue.

    Returns:
        Redis client or None if unavailable/disabled
    """
    if not REDIS_ENABLED:
        return None

    try:
        from src.core.redis_pool import get_redis

        client = get_redis(decode=False)  # Returns pool-backed client (bytes mode)
        return client
    except Exception as e:
        logger.warning("Failed to get shared Redis client: %s. Using in-memory cache.", e)
        return None


class RedisCache:
    """
    Redis-backed cache with TTL support.

    Features:
    - Automatic serialization/deserialization
    - Fallback to in-memory cache
    - Namespace support for key isolation
    - Atomic operations
    """

    def __init__(
        self,
        namespace: str = "robo_advisor",
        default_ttl: int = 300,  # 5 minutes
        fallback_cache=None,
    ):
        """
        Initialize Redis cache.

        Args:
            namespace: Key namespace for isolation
            default_ttl: Default TTL in seconds
            fallback_cache: TTLCache instance for fallback
        """
        self.namespace = namespace
        self.default_ttl = default_ttl
        self._client = get_redis_client()

        # Import here to avoid circular dependency
        if fallback_cache is None:
            from src.utils.cache import TTLCache

            fallback_cache = TTLCache(default_ttl=default_ttl)

        self._fallback = fallback_cache

    def _make_key(self, key: str) -> str:
        """Create namespaced key."""
        return f"{self.namespace}:{key}"

    @staticmethod
    def _json_default(obj: object) -> str | float | int | list | None:
        """Custom JSON encoder for types not natively serialisable."""
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, date):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, set):
            return list(obj)
        raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

    def _serialize(self, value: Any) -> bytes:
        """Serialize value for storage. Uses JSON only — never pickle."""
        return json.dumps(value, default=self._json_default).encode("utf-8")

    def _deserialize(self, data: bytes) -> Any:
        """Deserialize stored value."""
        if data is None:
            return None
        try:
            # Try JSON first
            return json.loads(data.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            # 12-04 PERF/SEC: pickle.loads on untrusted Redis data is an RCE
            # vector. Log and discard instead of deserializing.
            logger.warning("Non-JSON value in Redis cache — skipping pickle fallback")
            return None

    def get(self, key: str, default: Any = None) -> Any | None:
        """
        Get value from cache.

        Args:
            key: Cache key
            default: Default if not found

        Returns:
            Cached value or default
        """
        if self._client is None:
            return self._fallback.get(key, default)

        try:
            full_key = self._make_key(key)
            data = self._client.get(full_key)
            if data is None:
                return default
            return self._deserialize(data)
        except Exception as e:
            logger.warning(f"Redis GET error: {e}")
            return self._fallback.get(key, default)

    def set(self, key: str, value: Any, ttl: int | None = None) -> bool:
        """
        Set value in cache.

        Args:
            key: Cache key
            value: Value to store
            ttl: Time-to-live in seconds

        Returns:
            True if successful
        """
        ttl = ttl if ttl is not None else self.default_ttl

        if self._client is None:
            self._fallback.set(key, value, ttl)
            return True

        try:
            full_key = self._make_key(key)
            data = self._serialize(value)
            self._client.setex(full_key, ttl, data)
            return True
        except Exception as e:
            logger.warning(f"Redis SET error: {e}")
            self._fallback.set(key, value, ttl)
            return False

    def delete(self, key: str) -> bool:
        """Delete key from cache."""
        if self._client is None:
            return self._fallback.delete(key)

        try:
            full_key = self._make_key(key)
            return bool(self._client.delete(full_key))
        except Exception as e:
            logger.warning(f"Redis DELETE error: {e}")
            return self._fallback.delete(key)

    def exists(self, key: str) -> bool:
        """Check if key exists."""
        if self._client is None:
            return key in self._fallback

        try:
            full_key = self._make_key(key)
            return bool(self._client.exists(full_key))
        except Exception as e:
            logger.warning(f"Redis EXISTS error: {e}")
            return key in self._fallback

    def clear_namespace(self) -> int:
        """Clear all keys in namespace."""
        if self._client is None:
            self._fallback.clear()
            return 0

        try:
            pattern = f"{self.namespace}:*"
            keys = self._client.keys(pattern)
            if keys:
                return self._client.delete(*keys)
            return 0
        except Exception as e:
            logger.warning(f"Redis CLEAR error: {e}")
            self._fallback.clear()
            return 0

    def get_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        if self._client is None:
            return {"backend": "memory", "stats": self._fallback.stats}

        try:
            info = self._client.info("stats")
            memory = self._client.info("memory")
            return {
                "backend": "redis",
                "hits": info.get("keyspace_hits", 0),
                "misses": info.get("keyspace_misses", 0),
                "memory_used": memory.get("used_memory_human", "unknown"),
                "connected": True,
            }
        except Exception as e:
            logger.warning(f"Redis STATS error: {e}")
            return {"backend": "redis", "error": str(e), "fallback_stats": self._fallback.stats}

    def mget(self, keys: list) -> dict[str, Any]:
        """
        Get multiple values at once.

        Args:
            keys: List of cache keys

        Returns:
            Dict of key -> value (missing keys not included)
        """
        if self._client is None:
            return {k: self._fallback.get(k) for k in keys if self._fallback.get(k) is not None}

        try:
            full_keys = [self._make_key(k) for k in keys]
            values = self._client.mget(full_keys)
            result = {}
            for key, value in zip(keys, values):
                if value is not None:
                    result[key] = self._deserialize(value)
            return result
        except Exception as e:
            logger.warning(f"Redis MGET error: {e}")
            return {k: self._fallback.get(k) for k in keys if self._fallback.get(k) is not None}

    def mset(self, mapping: dict[str, Any], ttl: int | None = None) -> bool:
        """
        Set multiple values at once.

        Args:
            mapping: Dict of key -> value
            ttl: TTL for all keys

        Returns:
            True if successful
        """
        ttl = ttl if ttl is not None else self.default_ttl

        if self._client is None:
            for k, v in mapping.items():
                self._fallback.set(k, v, ttl)
            return True

        try:
            pipe = self._client.pipeline()
            for key, value in mapping.items():
                full_key = self._make_key(key)
                data = self._serialize(value)
                pipe.setex(full_key, ttl, data)
            pipe.execute()
            return True
        except Exception as e:
            logger.warning(f"Redis MSET error: {e}")
            for k, v in mapping.items():
                self._fallback.set(k, v, ttl)
            return False


def redis_cached(
    ttl: int = 300, namespace: str = "func_cache", key_builder: Callable | None = None
):
    """
    Decorator for caching function results in Redis.

    Args:
        ttl: Time-to-live in seconds
        namespace: Cache namespace
        key_builder: Custom function to build cache key from args/kwargs

    Example:
        @redis_cached(ttl=3600, namespace="stock_data")
        def get_stock_price(ticker: str) -> float:
            ...
    """
    cache = RedisCache(namespace=namespace, default_ttl=ttl)

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Build cache key
            if key_builder:
                cache_key = key_builder(*args, **kwargs)
            else:
                # Default key: function name + args hash
                key_parts = [func.__name__]
                if args:
                    key_parts.append(str(args))
                if kwargs:
                    key_parts.append(str(sorted(kwargs.items())))
                raw_key = ":".join(key_parts)
                cache_key = hashlib.md5(raw_key.encode()).hexdigest()

            # Try cache
            cached_value = cache.get(cache_key)
            if cached_value is not None:
                logger.debug(f"Cache hit for {func.__name__}")
                return cached_value

            # Call function
            result = func(*args, **kwargs)

            # Store in cache
            cache.set(cache_key, result, ttl)

            return result

        # Expose cache operations
        wrapper.cache = cache
        wrapper.invalidate = lambda *a, **kw: cache.delete(
            key_builder(*a, **kw)
            if key_builder
            else hashlib.md5(
                ":".join([func.__name__, str(a), str(sorted(kw.items()))]).encode()
            ).hexdigest()
        )

        return wrapper

    return decorator


# Convenience instances for common use cases
stock_cache = RedisCache(namespace="stocks", default_ttl=300)
analysis_cache = RedisCache(namespace="analysis", default_ttl=1800)
user_cache = RedisCache(namespace="users", default_ttl=3600)
