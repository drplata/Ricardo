"""
Production Rate Limiter

Redis-backed rate limiting with multiple strategies:
- Token bucket (for smooth rate limiting)
- Fixed window (for simple request counting)
- Sliding window (for more accurate limiting)

Supports:
- Per-user limits
- Per-endpoint limits
- Per-tier limits (free, pro, enterprise)
- IP-based limits for unauthenticated requests
- Burst allowances

Configuration via environment or per-endpoint decorators.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from functools import wraps

from fastapi import HTTPException, Request, status

logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURATION
# =============================================================================


class RateLimitTier(StrEnum):
    """Rate limit tiers based on subscription."""

    FREE = "free"
    BASIC = "basic"
    PRO = "pro"
    ENTERPRISE = "enterprise"
    UNLIMITED = "unlimited"  # For internal/admin


# Default limits per tier (requests per minute)
DEFAULT_TIER_LIMITS = {
    RateLimitTier.FREE: 30,
    RateLimitTier.BASIC: 100,
    RateLimitTier.PRO: 300,
    RateLimitTier.ENTERPRISE: 1000,
    RateLimitTier.UNLIMITED: 100000,
}

# Analysis endpoint limits (more expensive operations)
ANALYSIS_TIER_LIMITS = {
    RateLimitTier.FREE: 5,
    RateLimitTier.BASIC: 20,
    RateLimitTier.PRO: 60,
    RateLimitTier.ENTERPRISE: 200,
    RateLimitTier.UNLIMITED: 100000,
}

# Trading endpoint limits
TRADING_TIER_LIMITS = {
    RateLimitTier.FREE: 10,
    RateLimitTier.BASIC: 50,
    RateLimitTier.PRO: 150,
    RateLimitTier.ENTERPRISE: 500,
    RateLimitTier.UNLIMITED: 100000,
}


@dataclass
class RateLimitResult:
    """Result of a rate limit check."""

    allowed: bool
    remaining: int
    limit: int
    reset_at: float  # Unix timestamp
    retry_after: int | None = None  # Seconds until retry allowed

    def to_headers(self) -> dict:
        """Generate rate limit headers."""
        headers = {
            "X-RateLimit-Limit": str(self.limit),
            "X-RateLimit-Remaining": str(max(0, self.remaining)),
            "X-RateLimit-Reset": str(int(self.reset_at)),
        }
        if self.retry_after:
            headers["Retry-After"] = str(self.retry_after)
        return headers


# =============================================================================
# REDIS RATE LIMITER
# =============================================================================


class RedisRateLimiter:
    """
    Redis-backed rate limiter using sliding window algorithm.

    Falls back to in-memory limiting if Redis is unavailable.
    """

    def __init__(self):
        self._redis = None
        self._fallback_store: dict[str, list[float]] = {}
        self._init_redis()

    def _init_redis(self):
        """Initialize Redis connection via shared pool (PERF-007)."""
        try:
            from src.core.redis_pool import get_redis

            self._redis = get_redis()
            if self._redis:
                logger.info("Rate limiter connected to Redis (shared pool)")
            else:
                logger.warning("Redis unavailable for rate limiting, using in-memory fallback")
        except Exception as e:
            logger.warning(f"Redis unavailable for rate limiting, using in-memory fallback: {e}")
            self._redis = None

    def check_rate_limit(
        self,
        key: str,
        limit: int,
        window_seconds: int = 60,
    ) -> RateLimitResult:
        """
        Check if request is within rate limit.

        Uses sliding window log algorithm for accuracy.

        Args:
            key: Unique identifier (user_id, IP, etc.)
            limit: Maximum requests allowed in window
            window_seconds: Time window in seconds

        Returns:
            RateLimitResult with allowed status and metadata
        """
        now = time.time()
        window_start = now - window_seconds
        reset_at = now + window_seconds

        if self._redis:
            return self._check_redis(key, limit, window_seconds, now, window_start, reset_at)
        else:
            return self._check_memory(key, limit, window_seconds, now, window_start, reset_at)

    def _check_redis(
        self,
        key: str,
        limit: int,
        window_seconds: int,
        now: float,
        window_start: float,
        reset_at: float,
    ) -> RateLimitResult:
        """Check rate limit using Redis sorted set."""
        redis_key = f"ratelimit:{key}"

        try:
            pipe = self._redis.pipeline()

            # Remove old entries outside the window
            pipe.zremrangebyscore(redis_key, 0, window_start)

            # Count current requests in window
            pipe.zcard(redis_key)

            # Add current request
            pipe.zadd(redis_key, {str(now): now})

            # Set expiry on the key
            pipe.expire(redis_key, window_seconds + 1)

            results = pipe.execute()
            current_count = results[1]

            remaining = limit - current_count - 1
            allowed = current_count < limit

            if not allowed:
                # Get oldest request timestamp to calculate retry_after
                oldest = self._redis.zrange(redis_key, 0, 0, withscores=True)
                if oldest:
                    retry_after = int(oldest[0][1] + window_seconds - now) + 1
                else:
                    retry_after = window_seconds

                # Remove the request we just added since it's not allowed
                self._redis.zrem(redis_key, str(now))

                return RateLimitResult(
                    allowed=False,
                    remaining=0,
                    limit=limit,
                    reset_at=reset_at,
                    retry_after=retry_after,
                )

            return RateLimitResult(
                allowed=True,
                remaining=max(0, remaining),
                limit=limit,
                reset_at=reset_at,
            )

        except Exception as e:
            logger.error(f"Redis rate limit error: {e}")
            # Fall back to in-memory rate limiting (fail closed, not open)
            return self._check_memory(key, limit, window_seconds, now, window_start, reset_at)

    def _check_memory(
        self,
        key: str,
        limit: int,
        window_seconds: int,
        now: float,
        window_start: float,
        reset_at: float,
    ) -> RateLimitResult:
        """Check rate limit using in-memory storage."""
        # Clean old entries
        if key in self._fallback_store:
            self._fallback_store[key] = [
                ts for ts in self._fallback_store[key] if ts > window_start
            ]
        else:
            self._fallback_store[key] = []

        current_count = len(self._fallback_store[key])

        if current_count >= limit:
            # Calculate retry_after from oldest request
            oldest = min(self._fallback_store[key]) if self._fallback_store[key] else now
            retry_after = int(oldest + window_seconds - now) + 1

            return RateLimitResult(
                allowed=False,
                remaining=0,
                limit=limit,
                reset_at=reset_at,
                retry_after=max(1, retry_after),
            )

        # Add current request
        self._fallback_store[key].append(now)

        return RateLimitResult(
            allowed=True,
            remaining=limit - current_count - 1,
            limit=limit,
            reset_at=reset_at,
        )

    def get_usage(self, key: str, window_seconds: int = 60) -> int:
        """Get current usage count for a key."""
        now = time.time()
        window_start = now - window_seconds

        if self._redis:
            redis_key = f"ratelimit:{key}"
            try:
                return self._redis.zcount(redis_key, window_start, now)
            except Exception:
                return 0
        else:
            if key in self._fallback_store:
                return len([ts for ts in self._fallback_store[key] if ts > window_start])
            return 0

    def reset(self, key: str) -> bool:
        """Reset rate limit for a key (admin function)."""
        if self._redis:
            try:
                self._redis.delete(f"ratelimit:{key}")
                return True
            except Exception:
                return False
        else:
            if key in self._fallback_store:
                del self._fallback_store[key]
            return True


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_rate_limiter: RedisRateLimiter | None = None


def get_rate_limiter() -> RedisRateLimiter:
    """Get the singleton rate limiter instance."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RedisRateLimiter()
    return _rate_limiter


# =============================================================================
# FASTAPI MIDDLEWARE AND DEPENDENCIES
# =============================================================================


def get_client_identifier(request: Request) -> str:
    """
    Get a unique identifier for the client.

    Uses user_id if authenticated, otherwise IP address.
    """
    # Check for authenticated user (set by auth middleware)
    if hasattr(request.state, "user") and request.state.user:
        return f"user:{request.state.user.id}"

    # Fall back to IP address
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
    else:
        ip = request.client.host if request.client else "unknown"

    return f"ip:{ip}"


def get_user_tier(request: Request) -> RateLimitTier:
    """
    Get the rate limit tier for the current user.

    Based on subscription level or admin status.
    """
    if hasattr(request.state, "user") and request.state.user:
        user = request.state.user

        # Admins get unlimited
        if getattr(user, "is_admin", False) or getattr(user, "is_super_admin", False):
            return RateLimitTier.UNLIMITED

        # Check subscription tier
        subscription_tier = getattr(user, "subscription_tier", "free")
        tier_map = {
            "free": RateLimitTier.FREE,
            "basic": RateLimitTier.BASIC,
            "starter": RateLimitTier.BASIC,
            "pro": RateLimitTier.PRO,
            "professional": RateLimitTier.ENTERPRISE,
            "enterprise": RateLimitTier.ENTERPRISE,
        }
        return tier_map.get(subscription_tier, RateLimitTier.FREE)

    # Unauthenticated users get free tier
    return RateLimitTier.FREE


class RateLimitMiddleware:
    """
    FastAPI middleware for rate limiting.

    Applies rate limits based on endpoint and user tier.
    """

    def __init__(
        self,
        app,
        default_limit: int = 60,
        window_seconds: int = 60,
        exclude_paths: list[str] | None = None,
    ):
        self.app = app
        self.default_limit = default_limit
        self.window_seconds = window_seconds
        self.exclude_paths = exclude_paths or ["/health", "/api/docs", "/api/redoc"]
        self.limiter = get_rate_limiter()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        path = request.url.path

        # Skip excluded paths
        if any(path.startswith(p) for p in self.exclude_paths):
            await self.app(scope, receive, send)
            return

        # Get client identifier and tier
        client_id = get_client_identifier(request)
        tier = get_user_tier(request)

        # Determine limit based on endpoint type
        limit = self._get_limit_for_path(path, tier)

        # Check rate limit
        key = f"{client_id}:{path.split('/')[3] if len(path.split('/')) > 3 else 'default'}"
        result = self.limiter.check_rate_limit(key, limit, self.window_seconds)

        if not result.allowed:
            # Return 429 response
            response_body = {
                "detail": "Rate limit exceeded",
                "retry_after": result.retry_after,
            }

            import json

            body = json.dumps(response_body).encode()

            headers = [
                (b"content-type", b"application/json"),
            ]
            for k, v in result.to_headers().items():
                headers.append((k.lower().encode(), str(v).encode()))

            await send(
                {
                    "type": "http.response.start",
                    "status": 429,
                    "headers": headers,
                }
            )
            await send(
                {
                    "type": "http.response.body",
                    "body": body,
                }
            )
            return

        # Add rate limit headers to response
        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                for k, v in result.to_headers().items():
                    headers.append((k.lower().encode(), str(v).encode()))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)

    def _get_limit_for_path(self, path: str, tier: RateLimitTier) -> int:
        """Get the appropriate limit for a path and tier."""
        path_lower = path.lower()

        if "/analysis" in path_lower:
            return ANALYSIS_TIER_LIMITS.get(tier, ANALYSIS_TIER_LIMITS[RateLimitTier.FREE])
        elif "/trading" in path_lower:
            return TRADING_TIER_LIMITS.get(tier, TRADING_TIER_LIMITS[RateLimitTier.FREE])
        else:
            return DEFAULT_TIER_LIMITS.get(tier, DEFAULT_TIER_LIMITS[RateLimitTier.FREE])


# =============================================================================
# DECORATOR FOR CUSTOM LIMITS
# =============================================================================


def rate_limit(
    limit: int | None = None,
    window_seconds: int = 60,
    key_func: Callable[[Request], str] | None = None,
    tier_limits: dict[RateLimitTier, int] | None = None,
):
    """
    Decorator for applying custom rate limits to endpoints.

    Usage:
        @router.get("/expensive-operation")
        @rate_limit(limit=10, window_seconds=60)
        async def expensive_operation():
            ...

        # Or with tier-based limits:
        @rate_limit(tier_limits={
            RateLimitTier.FREE: 5,
            RateLimitTier.PRO: 50,
        })
        async def tiered_endpoint():
            ...
    """

    def decorator(func):
        @wraps(func)
        async def wrapper(*args, request: Request = None, **kwargs):
            # Find request in args or kwargs
            if request is None:
                for arg in args:
                    if isinstance(arg, Request):
                        request = arg
                        break

            if request is None:
                # Can't rate limit without request
                return await func(*args, **kwargs)

            limiter = get_rate_limiter()

            # Determine key
            if key_func:
                key = key_func(request)
            else:
                key = f"{get_client_identifier(request)}:{func.__name__}"

            # Determine limit
            if tier_limits:
                tier = get_user_tier(request)
                actual_limit = tier_limits.get(tier, tier_limits.get(RateLimitTier.FREE, 60))
            elif limit:
                actual_limit = limit
            else:
                actual_limit = 60

            # Check limit
            result = limiter.check_rate_limit(key, actual_limit, window_seconds)

            if not result.allowed:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={
                        "message": "Rate limit exceeded",
                        "retry_after": result.retry_after,
                        "limit": result.limit,
                    },
                    headers=result.to_headers(),
                )

            # Call the actual function
            response = await func(*args, request=request, **kwargs)

            # Note: Headers would need to be added differently for non-Response returns
            return response

        return wrapper

    return decorator
