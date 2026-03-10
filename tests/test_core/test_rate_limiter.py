"""Tests for src/core/rate_limiter – RedisRateLimiter, RateLimitTier, RateLimitResult."""

from __future__ import annotations

import pytest

from src.core.rate_limiter import (
    ANALYSIS_TIER_LIMITS,
    DEFAULT_TIER_LIMITS,
    TRADING_TIER_LIMITS,
    RateLimitResult,
    RateLimitTier,
    RedisRateLimiter,
    get_rate_limiter,
)

try:
    from src.core.rate_limiter import RateLimitMiddleware  # noqa: F401

    HAS_MIDDLEWARE = True
except ImportError:
    HAS_MIDDLEWARE = False

try:
    from src.core.rate_limiter import rate_limit

    HAS_DECORATOR = True
except ImportError:
    HAS_DECORATOR = False


class TestRateLimitTier:
    def test_members(self):
        assert RateLimitTier.FREE is not None
        assert RateLimitTier.BASIC is not None
        assert RateLimitTier.PRO is not None
        assert RateLimitTier.ENTERPRISE is not None
        assert RateLimitTier.UNLIMITED is not None

    def test_values(self):
        assert RateLimitTier.FREE.value == "free"


class TestTierLimits:
    def test_default_limits(self):
        assert isinstance(DEFAULT_TIER_LIMITS, dict)
        assert len(DEFAULT_TIER_LIMITS) > 0

    def test_analysis_limits(self):
        assert isinstance(ANALYSIS_TIER_LIMITS, dict)

    def test_trading_limits(self):
        assert isinstance(TRADING_TIER_LIMITS, dict)


class TestRateLimitResult:
    def test_creation(self):
        r = RateLimitResult(allowed=True, remaining=99, limit=100, reset_at=0, retry_after=0)
        assert r.allowed is True
        assert r.remaining == 99

    def test_denied(self):
        r = RateLimitResult(allowed=False, remaining=0, limit=100, reset_at=1000, retry_after=30)
        assert r.allowed is False
        assert r.retry_after == 30


class TestRedisRateLimiter:
    def test_creation(self):
        rl = RedisRateLimiter()
        assert rl is not None

    def test_check_rate_limit(self):
        rl = RedisRateLimiter()
        result = rl.check_rate_limit("test:user1", limit=100, window_seconds=60)
        assert isinstance(result, RateLimitResult)
        assert result.allowed is True

    def test_check_rate_limit_multiple(self):
        rl = RedisRateLimiter()
        for _ in range(5):
            result = rl.check_rate_limit("test:multi", limit=100, window_seconds=60)
        assert result.allowed is True

    def test_get_usage(self):
        rl = RedisRateLimiter()
        usage = rl.get_usage("test:usage", window_seconds=60)
        assert isinstance(usage, int)

    def test_reset(self):
        rl = RedisRateLimiter()
        ok = rl.reset("test:reset")
        assert isinstance(ok, bool)


class TestFactory:
    def test_get_rate_limiter(self):
        rl = get_rate_limiter()
        assert isinstance(rl, RedisRateLimiter)


class TestDecorator:
    @pytest.mark.skipif(not HAS_DECORATOR, reason="No rate_limit decorator")
    def test_exists(self):
        assert callable(rate_limit)
