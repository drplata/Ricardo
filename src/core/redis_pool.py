"""
Shared Redis Connection Pool — PERF-007

Provides a single Redis ConnectionPool shared by all subsystems (cache,
rate-limiter, response-cache, market routes, etc.) to avoid opening
duplicate TCP connections to the same Redis server.

Usage:
    from src.core.redis_pool import get_redis

    r = get_redis()              # decoded responses (strings)
    r_raw = get_redis(decode=False)  # raw bytes
"""

import logging

from src.config.settings import config

logger = logging.getLogger(__name__)

_pool = None  # redis.ConnectionPool (decode_responses=True)
_pool_raw = None  # redis.ConnectionPool (decode_responses=False)
_REDIS_URL: str | None = None


def _ensure_pools():
    """Lazily create shared connection pools (once)."""
    global _pool, _pool_raw, _REDIS_URL
    if _pool is not None:
        return

    try:
        import redis
    except ImportError:
        logger.warning("redis package not installed — shared pool disabled")
        return

    _REDIS_URL = config.REDIS_URL
    try:
        _pool = redis.ConnectionPool.from_url(
            _REDIS_URL,
            decode_responses=True,
            max_connections=20,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        _pool_raw = redis.ConnectionPool.from_url(
            _REDIS_URL,
            decode_responses=False,
            max_connections=10,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        logger.info("✅ Shared Redis connection pool created (%s)", _REDIS_URL)
    except Exception as e:
        logger.warning("Failed to create shared Redis pool: %s", e)
        _pool = None
        _pool_raw = None


def get_redis(*, decode: bool = True):
    """
    Return a ``redis.Redis`` client backed by the shared pool.

    Args:
        decode: If True (default) strings are decoded; if False raw bytes.

    Returns:
        ``redis.Redis`` instance or ``None`` if Redis is unavailable.
    """
    _ensure_pools()
    pool = _pool if decode else _pool_raw
    if pool is None:
        return None
    try:
        import redis

        client = redis.Redis(connection_pool=pool)
        client.ping()
        return client
    except Exception as e:
        logger.debug("Redis health-check failed: %s", e)
        return None


def close_pools():
    """Disconnect all shared pool connections (call on shutdown)."""
    global _pool, _pool_raw
    for p in (_pool, _pool_raw):
        if p is not None:
            try:
                p.disconnect()
            except Exception as e:
                logger.debug("Error disconnecting Redis pool during shutdown: %s", e)
    _pool = None
    _pool_raw = None
    logger.info("Shared Redis pools closed")
