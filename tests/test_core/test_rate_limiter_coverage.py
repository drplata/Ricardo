"""Coverage tests for src/core/rate_limiter.py — enums, dataclasses, in-memory limiter."""

import time
from unittest.mock import patch

from src.core.rate_limiter import (
    ANALYSIS_TIER_LIMITS,
    DEFAULT_TIER_LIMITS,
    TRADING_TIER_LIMITS,
    RateLimitResult,
    RateLimitTier,
    RedisRateLimiter,
)

# ============================================================================
# RateLimitTier enum
# ============================================================================


class TestRateLimitTier:
    def test_values(self):
        assert RateLimitTier.FREE == "free"
        assert RateLimitTier.BASIC == "basic"
        assert RateLimitTier.PRO == "pro"
        assert RateLimitTier.ENTERPRISE == "enterprise"
        assert RateLimitTier.UNLIMITED == "unlimited"

    def test_all_tiers_in_default_limits(self):
        for tier in RateLimitTier:
            assert tier in DEFAULT_TIER_LIMITS

    def test_all_tiers_in_analysis_limits(self):
        for tier in RateLimitTier:
            assert tier in ANALYSIS_TIER_LIMITS

    def test_all_tiers_in_trading_limits(self):
        for tier in RateLimitTier:
            assert tier in TRADING_TIER_LIMITS

    def test_limits_ordering(self):
        # Higher tiers should have higher limits
        assert DEFAULT_TIER_LIMITS[RateLimitTier.FREE] < DEFAULT_TIER_LIMITS[RateLimitTier.PRO]
        assert (
            DEFAULT_TIER_LIMITS[RateLimitTier.PRO] < DEFAULT_TIER_LIMITS[RateLimitTier.ENTERPRISE]
        )


# ============================================================================
# RateLimitResult
# ============================================================================


class TestRateLimitResult:
    def test_allowed(self):
        r = RateLimitResult(allowed=True, remaining=9, limit=10, reset_at=time.time() + 60)
        assert r.allowed is True
        assert r.retry_after is None

    def test_denied(self):
        r = RateLimitResult(
            allowed=False, remaining=0, limit=10, reset_at=time.time() + 60, retry_after=30
        )
        assert r.allowed is False
        assert r.retry_after == 30

    def test_to_headers_allowed(self):
        r = RateLimitResult(allowed=True, remaining=5, limit=10, reset_at=1700000000.0)
        headers = r.to_headers()
        assert headers["X-RateLimit-Limit"] == "10"
        assert headers["X-RateLimit-Remaining"] == "5"
        assert headers["X-RateLimit-Reset"] == "1700000000"
        assert "Retry-After" not in headers

    def test_to_headers_denied(self):
        r = RateLimitResult(
            allowed=False, remaining=-1, limit=10, reset_at=1700000000.0, retry_after=15
        )
        headers = r.to_headers()
        assert headers["X-RateLimit-Remaining"] == "0"  # max(0, -1) = 0
        assert headers["Retry-After"] == "15"


# ============================================================================
# RedisRateLimiter — in-memory fallback
# ============================================================================


class TestRedisRateLimiterMemory:
    """Test the in-memory fallback path (Redis unavailable)."""

    def setup_method(self):
        with patch("src.core.redis_pool.get_redis", return_value=None):
            self.limiter = RedisRateLimiter()
        # Ensure it's using memory fallback
        self.limiter._redis = None
        self.limiter._fallback_store.clear()

    def test_first_request_allowed(self):
        result = self.limiter.check_rate_limit("user:1", limit=10)
        assert result.allowed is True
        assert result.remaining == 9

    def test_multiple_requests_allowed(self):
        for i in range(5):
            result = self.limiter.check_rate_limit("user:2", limit=10)
        assert result.allowed is True
        assert result.remaining == 5  # limit(10) - count_before_add(4) - 1

    def test_limit_exceeded(self):
        for i in range(10):
            self.limiter.check_rate_limit("user:3", limit=10)
        result = self.limiter.check_rate_limit("user:3", limit=10)
        assert result.allowed is False
        assert result.remaining == 0
        assert result.retry_after is not None
        assert result.retry_after >= 1

    def test_different_keys_independent(self):
        for i in range(10):
            self.limiter.check_rate_limit("user:4", limit=10)
        # Different key should still be allowed
        result = self.limiter.check_rate_limit("user:5", limit=10)
        assert result.allowed is True

    def test_get_usage_memory(self):
        self.limiter.check_rate_limit("user:6", limit=100)
        self.limiter.check_rate_limit("user:6", limit=100)
        usage = self.limiter.get_usage("user:6")
        assert usage == 2

    def test_get_usage_empty(self):
        usage = self.limiter.get_usage("nonexistent")
        assert usage == 0

    def test_reset_memory(self):
        self.limiter.check_rate_limit("user:7", limit=10)
        assert self.limiter.get_usage("user:7") == 1
        result = self.limiter.reset("user:7")
        assert result is True
        assert self.limiter.get_usage("user:7") == 0

    def test_check_cleans_old_entries(self):
        # Manually add old timestamps
        self.limiter._fallback_store["user:8"] = [time.time() - 120, time.time() - 90]
        result = self.limiter.check_rate_limit("user:8", limit=10, window_seconds=60)
        assert result.allowed is True
        # Old entries should be cleaned, only new one remains
        assert len(self.limiter._fallback_store["user:8"]) == 1
