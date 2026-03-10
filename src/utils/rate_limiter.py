"""
Rate Limiting Utilities

Provides rate limiting for API endpoints and internal services.
Uses a token bucket algorithm with Redis or in-memory fallback.

Features:
- Per-user rate limiting
- Per-IP rate limiting
- Configurable limits per endpoint/action
- Redis backend for production (shared across instances)
- In-memory fallback for development
"""

import hashlib
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from functools import wraps

logger = logging.getLogger(__name__)


class RateLimitExceeded(Exception):
    """Raised when rate limit is exceeded."""

    def __init__(self, message: str, retry_after: int = 60):
        self.message = message
        self.retry_after = retry_after
        super().__init__(message)


class RateLimitAction(StrEnum):
    """Predefined rate limit actions."""

    LOGIN = "login"
    REGISTER = "register"
    PASSWORD_RESET = "password_reset"
    API_CALL = "api_call"
    AI_ANALYSIS = "ai_analysis"
    TRADE_ORDER = "trade_order"
    EXPORT = "export"
    SEARCH = "search"


@dataclass
class RateLimitConfig:
    """Configuration for a rate limit."""

    max_requests: int
    window_seconds: int
    block_seconds: int = 0  # How long to block after limit exceeded (0 = no block)


# Default rate limits for different actions
DEFAULT_RATE_LIMITS: dict[str, RateLimitConfig] = {
    RateLimitAction.LOGIN: RateLimitConfig(
        max_requests=5, window_seconds=300, block_seconds=900
    ),  # 5 per 5 min, block 15 min
    RateLimitAction.REGISTER: RateLimitConfig(max_requests=3, window_seconds=3600),  # 3 per hour
    RateLimitAction.PASSWORD_RESET: RateLimitConfig(
        max_requests=3, window_seconds=3600
    ),  # 3 per hour
    RateLimitAction.API_CALL: RateLimitConfig(
        max_requests=100, window_seconds=60
    ),  # 100 per minute
    RateLimitAction.AI_ANALYSIS: RateLimitConfig(
        max_requests=10, window_seconds=60
    ),  # 10 per minute
    RateLimitAction.TRADE_ORDER: RateLimitConfig(
        max_requests=30, window_seconds=60
    ),  # 30 per minute
    RateLimitAction.EXPORT: RateLimitConfig(max_requests=10, window_seconds=300),  # 10 per 5 min
    RateLimitAction.SEARCH: RateLimitConfig(max_requests=30, window_seconds=60),  # 30 per minute
}


class RateLimitStore:
    """Abstract base for rate limit storage."""

    def get_request_count(self, key: str, window_start: float) -> int:
        raise NotImplementedError

    def increment(self, key: str, timestamp: float) -> int:
        raise NotImplementedError

    def is_blocked(self, key: str) -> float | None:
        """Returns unblock timestamp if blocked, None otherwise."""
        raise NotImplementedError

    def set_block(self, key: str, until: float):
        raise NotImplementedError


class InMemoryRateLimitStore(RateLimitStore):
    """In-memory rate limit storage for development/single instance."""

    def __init__(self):
        self._requests: dict[str, list] = {}  # key -> list of timestamps
        self._blocks: dict[str, float] = {}  # key -> unblock timestamp
        self._lock = threading.Lock()

    def get_request_count(self, key: str, window_start: float) -> int:
        with self._lock:
            if key not in self._requests:
                return 0
            # Count requests within window
            return sum(1 for ts in self._requests[key] if ts >= window_start)

    def increment(self, key: str, timestamp: float) -> int:
        with self._lock:
            if key not in self._requests:
                self._requests[key] = []

            # Add new request
            self._requests[key].append(timestamp)

            # Cleanup old entries (older than 1 hour)
            cutoff = timestamp - 3600
            self._requests[key] = [ts for ts in self._requests[key] if ts >= cutoff]

            return len(self._requests[key])

    def is_blocked(self, key: str) -> float | None:
        with self._lock:
            if key in self._blocks:
                if time.time() < self._blocks[key]:
                    return self._blocks[key]
                else:
                    del self._blocks[key]
            return None

    def set_block(self, key: str, until: float):
        with self._lock:
            self._blocks[key] = until


class RedisRateLimitStore(RateLimitStore):
    """Redis-backed rate limit storage for production."""

    def __init__(self, redis_client):
        self._redis = redis_client
        self._prefix = "ratelimit:"

    def get_request_count(self, key: str, window_start: float) -> int:
        try:
            full_key = f"{self._prefix}requests:{key}"
            # Use sorted set with timestamps as scores
            return self._redis.zcount(full_key, window_start, "+inf")
        except Exception as e:
            logger.error(f"Redis rate limit get error: {e}")
            return 0

    def increment(self, key: str, timestamp: float) -> int:
        try:
            full_key = f"{self._prefix}requests:{key}"
            pipe = self._redis.pipeline()

            # Add request with timestamp as score and unique member
            member = f"{timestamp}:{id(timestamp)}"
            pipe.zadd(full_key, {member: timestamp})

            # Cleanup old entries
            cutoff = timestamp - 3600
            pipe.zremrangebyscore(full_key, "-inf", cutoff)

            # Set expiry on key
            pipe.expire(full_key, 3600)

            # Get count
            pipe.zcard(full_key)

            results = pipe.execute()
            return results[-1]
        except Exception as e:
            logger.error(f"Redis rate limit increment error: {e}")
            return 0

    def is_blocked(self, key: str) -> float | None:
        try:
            full_key = f"{self._prefix}blocked:{key}"
            value = self._redis.get(full_key)
            if value:
                return float(value)
            return None
        except Exception as e:
            logger.error(f"Redis rate limit block check error: {e}")
            return None

    def set_block(self, key: str, until: float):
        try:
            full_key = f"{self._prefix}blocked:{key}"
            ttl = int(until - time.time()) + 1
            if ttl > 0:
                self._redis.setex(full_key, ttl, str(until))
        except Exception as e:
            logger.error(f"Redis rate limit set block error: {e}")


class RateLimiter:
    """
    Rate limiter with configurable limits per action.

    Usage:
        limiter = RateLimiter()

        # Check rate limit
        if not limiter.is_allowed("login", user_id="user123"):
            raise RateLimitExceeded("Too many login attempts")

        # Or use as decorator
        @limiter.limit("api_call", key_func=lambda: get_current_user_id())
        def my_api_function():
            ...
    """

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        """Singleton pattern."""
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._initialized = True
        self._store: RateLimitStore = InMemoryRateLimitStore()
        self._limits = DEFAULT_RATE_LIMITS.copy()

        # Try to use Redis if available
        self._init_redis()

    def _init_redis(self):
        """Initialize Redis store if available."""
        try:
            import os

            import redis

            redis_url = os.environ.get("REDIS_URL")
            if redis_url:
                client = redis.from_url(redis_url)
                client.ping()
                self._store = RedisRateLimitStore(client)
                logger.info("Rate limiter using Redis backend")
        except Exception as e:
            logger.debug(f"Redis not available for rate limiting, using in-memory: {e}")

    def configure(self, action: str, config: RateLimitConfig):
        """Configure rate limit for an action."""
        self._limits[action] = config

    def _get_key(self, action: str, user_id: str | None = None, ip: str | None = None) -> str:
        """Generate rate limit key."""
        parts = [action]
        if user_id:
            parts.append(f"user:{user_id}")
        if ip:
            # Hash IP for privacy
            ip_hash = hashlib.sha256(ip.encode()).hexdigest()[:16]
            parts.append(f"ip:{ip_hash}")
        return ":".join(parts)

    def is_allowed(
        self, action: str, user_id: str | None = None, ip: str | None = None, consume: bool = True
    ) -> bool:
        """
        Check if action is allowed under rate limit.

        Args:
            action: The action being rate limited
            user_id: Optional user identifier
            ip: Optional IP address
            consume: Whether to consume a request (default True)

        Returns:
            True if allowed, False if rate limited
        """
        config = self._limits.get(action, RateLimitConfig(max_requests=100, window_seconds=60))
        key = self._get_key(action, user_id, ip)

        now = time.time()

        # Check if blocked
        unblock_time = self._store.is_blocked(key)
        if unblock_time:
            return False

        # Check request count
        window_start = now - config.window_seconds
        count = self._store.get_request_count(key, window_start)

        if count >= config.max_requests:
            # Set block if configured
            if config.block_seconds > 0:
                self._store.set_block(key, now + config.block_seconds)
            return False

        # Increment counter if consuming
        if consume:
            self._store.increment(key, now)

        return True

    def get_remaining(self, action: str, user_id: str | None = None, ip: str | None = None) -> int:
        """Get remaining requests in current window."""
        config = self._limits.get(action, RateLimitConfig(max_requests=100, window_seconds=60))
        key = self._get_key(action, user_id, ip)

        window_start = time.time() - config.window_seconds
        count = self._store.get_request_count(key, window_start)

        return max(0, config.max_requests - count)

    def get_retry_after(
        self, action: str, user_id: str | None = None, ip: str | None = None
    ) -> int:
        """Get seconds until rate limit resets."""
        config = self._limits.get(action, RateLimitConfig(max_requests=100, window_seconds=60))
        key = self._get_key(action, user_id, ip)

        # Check if blocked
        unblock_time = self._store.is_blocked(key)
        if unblock_time:
            return max(0, int(unblock_time - time.time()))

        return config.window_seconds

    def limit(
        self,
        action: str,
        key_func: Callable[[], str] | None = None,
        error_message: str = "Rate limit exceeded. Please try again later.",
    ):
        """
        Decorator to rate limit a function.

        Args:
            action: The rate limit action type
            key_func: Optional function to get user/IP identifier
            error_message: Error message when limit exceeded
        """

        def decorator(func: Callable) -> Callable:
            @wraps(func)
            def wrapper(*args, **kwargs):
                user_id = key_func() if key_func else None

                if not self.is_allowed(action, user_id=user_id):
                    retry_after = self.get_retry_after(action, user_id=user_id)
                    raise RateLimitExceeded(error_message, retry_after=retry_after)

                return func(*args, **kwargs)

            return wrapper

        return decorator


# Global rate limiter instance
_rate_limiter: RateLimiter | None = None


def get_rate_limiter() -> RateLimiter:
    """Get the global rate limiter instance."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


def check_rate_limit(action: str, user_id: str | None = None, ip: str | None = None) -> bool:
    """
    Convenience function to check rate limit.

    Args:
        action: The action being rate limited
        user_id: Optional user identifier
        ip: Optional IP address

    Returns:
        True if allowed, False if rate limited
    """
    return get_rate_limiter().is_allowed(action, user_id, ip)


def rate_limit(
    action: str,
    key_func: Callable[[], str] | None = None,
    error_message: str = "Rate limit exceeded. Please try again later.",
):
    """
    Decorator to rate limit a function.

    Usage:
        @rate_limit("api_call", key_func=get_current_user_id)
        def my_function():
            ...
    """
    return get_rate_limiter().limit(action, key_func, error_message)
