"""
Tests for Rate Limiting Module

Comprehensive tests for:
- Rate limit enforcement
- Token bucket algorithm
- Per-user and per-IP limiting
- Redis and in-memory backends
"""

import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from src.utils.rate_limiter import (
    InMemoryRateLimitStore,
    RateLimitAction,
    RateLimitConfig,
    RateLimiter,
    RateLimitExceeded,
    check_rate_limit,
    get_rate_limiter,
    rate_limit,
)


class TestInMemoryRateLimitStore:
    """Tests for in-memory rate limit storage."""

    def test_increment_and_count(self):
        """Should track request counts."""
        store = InMemoryRateLimitStore()
        key = "test:user:1"
        now = time.time()

        # Add requests
        store.increment(key, now)
        store.increment(key, now + 1)
        store.increment(key, now + 2)

        # Count within window
        count = store.get_request_count(key, now - 10)
        assert count == 3

    def test_window_filtering(self):
        """Should only count requests within window."""
        store = InMemoryRateLimitStore()
        key = "test:user:1"
        now = time.time()

        # Add old requests
        store.increment(key, now - 120)  # 2 minutes ago
        store.increment(key, now - 90)  # 1.5 minutes ago

        # Add recent requests
        store.increment(key, now)

        # Count within 60 second window
        count = store.get_request_count(key, now - 60)
        assert count == 1

    def test_block_and_unblock(self):
        """Should track blocked keys."""
        store = InMemoryRateLimitStore()
        key = "test:user:1"
        now = time.time()

        # Not blocked initially
        assert store.is_blocked(key) is None

        # Set block
        store.set_block(key, now + 60)
        assert store.is_blocked(key) is not None

        # Block should auto-expire
        store.set_block(key, now - 1)
        assert store.is_blocked(key) is None


class TestRateLimiter:
    """Tests for main RateLimiter class."""

    @pytest.fixture
    def limiter(self):
        """Create fresh rate limiter for each test."""
        # Fully reset singleton state
        RateLimiter._instance = None
        RateLimiter._initialized = False
        limiter = RateLimiter()
        # Force in-memory store (tests should not depend on Redis)
        limiter._store = InMemoryRateLimitStore()
        return limiter

    def test_allows_requests_under_limit(self, limiter):
        """Should allow requests under the limit."""
        limiter.configure("test_action", RateLimitConfig(max_requests=5, window_seconds=60))

        for _ in range(5):
            assert limiter.is_allowed("test_action", user_id="user1") is True

    def test_blocks_requests_over_limit(self, limiter):
        """Should block requests over the limit."""
        limiter.configure("test_action", RateLimitConfig(max_requests=3, window_seconds=60))

        # Use up the limit
        for _ in range(3):
            assert limiter.is_allowed("test_action", user_id="user1") is True

        # Next request should be blocked
        assert limiter.is_allowed("test_action", user_id="user1") is False

    def test_separate_limits_per_user(self, limiter):
        """Each user should have separate limits."""
        limiter.configure("test_action", RateLimitConfig(max_requests=2, window_seconds=60))

        # User 1 uses limit
        assert limiter.is_allowed("test_action", user_id="user1") is True
        assert limiter.is_allowed("test_action", user_id="user1") is True
        assert limiter.is_allowed("test_action", user_id="user1") is False

        # User 2 should still have limit
        assert limiter.is_allowed("test_action", user_id="user2") is True

    def test_get_remaining(self, limiter):
        """Should return remaining requests."""
        limiter.configure("test_action", RateLimitConfig(max_requests=5, window_seconds=60))

        assert limiter.get_remaining("test_action", user_id="user1") == 5

        limiter.is_allowed("test_action", user_id="user1")
        assert limiter.get_remaining("test_action", user_id="user1") == 4

    def test_consume_false_doesnt_count(self, limiter):
        """consume=False should check without counting."""
        limiter.configure("test_action", RateLimitConfig(max_requests=1, window_seconds=60))

        # Check without consuming
        assert limiter.is_allowed("test_action", user_id="user1", consume=False) is True
        assert limiter.is_allowed("test_action", user_id="user1", consume=False) is True

        # Still have full limit
        assert limiter.get_remaining("test_action", user_id="user1") == 1

    def test_block_on_limit_exceeded(self, limiter):
        """Should apply block when limit exceeded and block_seconds > 0."""
        limiter.configure(
            "test_action", RateLimitConfig(max_requests=2, window_seconds=60, block_seconds=300)
        )

        # Use up limit
        limiter.is_allowed("test_action", user_id="user1")
        limiter.is_allowed("test_action", user_id="user1")

        # Trigger block
        assert limiter.is_allowed("test_action", user_id="user1") is False

        # Retry should still be blocked
        retry_after = limiter.get_retry_after("test_action", user_id="user1")
        assert retry_after > 60  # Should be blocked for longer than window


class TestRateLimitDecorator:
    """Tests for rate limit decorator."""

    def _reset_limiter(self):
        """Fully reset rate limiter singleton and force in-memory store."""
        RateLimiter._instance = None
        RateLimiter._initialized = False
        limiter = get_rate_limiter()
        limiter._store = InMemoryRateLimitStore()
        return limiter

    def test_decorator_allows_calls(self):
        """Decorated function should work under limit."""
        limiter = self._reset_limiter()
        limiter.configure("test_func", RateLimitConfig(max_requests=5, window_seconds=60))

        @rate_limit("test_func")
        def my_function():
            return "success"

        assert my_function() == "success"

    def test_decorator_raises_on_limit(self):
        """Decorated function should raise when limit exceeded."""
        limiter = self._reset_limiter()
        limiter.configure("test_func2", RateLimitConfig(max_requests=1, window_seconds=60))

        @rate_limit("test_func2")
        def my_function():
            return "success"

        # First call succeeds
        assert my_function() == "success"

        # Second call raises
        with pytest.raises(RateLimitExceeded):
            my_function()

    def test_decorator_with_key_func(self):
        """Decorator should use key_func for user identification."""
        limiter = self._reset_limiter()
        limiter.configure("test_func3", RateLimitConfig(max_requests=1, window_seconds=60))

        current_user = {"id": "user1"}

        @rate_limit("test_func3", key_func=lambda: current_user["id"])
        def my_function():
            return "success"

        # User 1 uses their limit
        assert my_function() == "success"

        # User 2 should have their own limit
        current_user["id"] = "user2"
        assert my_function() == "success"


class TestDefaultRateLimits:
    """Tests for default rate limit configurations."""

    def _reset_limiter(self):
        """Fully reset rate limiter singleton and force in-memory store."""
        RateLimiter._instance = None
        RateLimiter._initialized = False
        limiter = get_rate_limiter()
        limiter._store = InMemoryRateLimitStore()
        return limiter

    def test_login_rate_limit(self):
        """Login should have strict rate limit."""
        limiter = self._reset_limiter()

        # Login should be limited (default: 5 per 5 minutes)
        for i in range(5):
            assert limiter.is_allowed(RateLimitAction.LOGIN, ip="1.2.3.4") is True

        assert limiter.is_allowed(RateLimitAction.LOGIN, ip="1.2.3.4") is False

    def test_api_call_rate_limit(self):
        """API calls should have higher limit."""
        limiter = self._reset_limiter()

        # API should allow more requests (default: 100 per minute)
        for i in range(50):
            assert limiter.is_allowed(RateLimitAction.API_CALL, user_id="user1") is True


class TestConvenienceFunctions:
    """Tests for convenience functions."""

    def test_check_rate_limit(self):
        """check_rate_limit convenience function."""
        # Fully reset singleton
        RateLimiter._instance = None
        RateLimiter._initialized = False

        limiter = get_rate_limiter()
        limiter._store = InMemoryRateLimitStore()

        result = check_rate_limit("test_action", user_id="user1")
        assert result is True

    def test_get_rate_limiter_singleton(self):
        """get_rate_limiter should return singleton."""
        # Fully reset singleton
        RateLimiter._instance = None
        RateLimiter._initialized = False

        limiter1 = get_rate_limiter()
        limiter2 = get_rate_limiter()

        assert limiter1 is limiter2
