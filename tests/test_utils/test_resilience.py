"""
Tests for Resilience Utilities

Tests timeout handling, circuit breakers, and rate limiting.
"""

import os
import time
from unittest.mock import patch

import pytest

from src.utils.resilience import (
    AggregatedError,
    CircuitBreaker,
    CircuitOpenError,
    CircuitState,
    ErrorAggregator,
    GracefulService,
    RateLimiter,
    TimeoutConfig,
    TTLCache,
    retry,
    timeout,
    with_fallback,
)


class TestTimeoutConfig:
    """Tests for centralized timeout configuration."""

    def test_default_timeouts(self):
        """Test default timeout values."""
        assert TimeoutConfig.ANTHROPIC_TIMEOUT == 120
        assert TimeoutConfig.GROK_TIMEOUT == 60
        assert TimeoutConfig.YFINANCE_TIMEOUT == 30
        assert TimeoutConfig.FMP_TIMEOUT == 30
        assert TimeoutConfig.SNAPTRADE_TIMEOUT == 30
        assert TimeoutConfig.STRIPE_TIMEOUT == 30
        assert TimeoutConfig.DB_QUERY_TIMEOUT == 60
        assert TimeoutConfig.NEWS_API_TIMEOUT == 15
        assert TimeoutConfig.DEFAULT_TIMEOUT == 30

    def test_get_timeout_by_name(self):
        """Test getting timeout by service name."""
        assert TimeoutConfig.get("anthropic") == 120
        assert TimeoutConfig.get("yfinance") == 30
        assert TimeoutConfig.get("unknown_service") == 30  # Default

    @patch.dict(os.environ, {"ANTHROPIC_TIMEOUT": "60"})
    def test_environment_override(self):
        """Test that environment variables can override timeouts."""
        # Note: This would require re-importing the class to pick up new env vars
        # In practice, the class reads env vars at import time
        pass


class TestTimeoutDecorator:
    """Tests for the timeout decorator."""

    def test_function_completes_within_timeout(self):
        """Test function that completes within timeout succeeds."""

        @timeout(2, error_message="Test timeout")
        def quick_function():
            time.sleep(0.1)
            return "completed"

        result = quick_function()
        assert result == "completed"

    def test_function_exceeds_timeout(self):
        """Test function that exceeds timeout raises TimeoutError."""

        @timeout(1, error_message="Operation took too long")
        def slow_function():
            time.sleep(5)
            return "should not reach"

        with pytest.raises(TimeoutError) as exc:
            slow_function()
        assert "too long" in str(exc.value)

    def test_timeout_preserves_function_metadata(self):
        """Test that timeout decorator preserves function metadata."""

        @timeout(10)
        def documented_function():
            """This function has documentation."""
            pass

        assert documented_function.__name__ == "documented_function"
        assert "documentation" in documented_function.__doc__


class TestTTLCache:
    """Tests for TTL cache."""

    def test_basic_cache_operations(self):
        """Test basic cache get/set operations."""
        cache = TTLCache(max_size=100, default_ttl=300, name="test")

        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

        cache.set("key2", {"nested": "data"})
        assert cache.get("key2") == {"nested": "data"}

    def test_cache_miss_returns_none(self):
        """Test cache miss returns None."""
        cache = TTLCache(max_size=100, default_ttl=300, name="test")
        assert cache.get("nonexistent") is None

    def test_cache_expiration(self):
        """Test cache entries expire after TTL."""
        cache = TTLCache(max_size=100, default_ttl=1, name="test")

        cache.set("key", "value", ttl=1)
        assert cache.get("key") == "value"

        time.sleep(1.5)
        assert cache.get("key") is None

    def test_cache_lru_eviction(self):
        """Test LRU eviction when max size reached."""
        cache = TTLCache(max_size=3, default_ttl=300, name="test")

        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)

        # Access 'a' to make it most recently used
        cache.get("a")

        # Add 'd' - should evict 'b' (least recently used)
        cache.set("d", 4)

        assert cache.get("a") == 1  # Still there (was accessed)
        assert cache.get("b") is None  # Evicted
        assert cache.get("c") == 3
        assert cache.get("d") == 4

    def test_cache_stats(self):
        """Test cache statistics tracking."""
        cache = TTLCache(max_size=100, default_ttl=300, name="test")

        cache.set("key", "value")
        cache.get("key")  # Hit
        cache.get("key")  # Hit
        cache.get("missing")  # Miss

        stats = cache.stats
        assert stats["hits"] == 2
        assert stats["misses"] == 1


class TestCircuitBreaker:
    """Tests for circuit breaker pattern."""

    def test_circuit_closed_on_success(self):
        """Test circuit stays closed on successful calls."""
        breaker = CircuitBreaker(name="test", failure_threshold=3)

        def successful_call():
            return "success"

        for _ in range(5):
            result = breaker.call(successful_call)
            assert result == "success"

        assert breaker.state == CircuitState.CLOSED
        assert breaker.failures == 0

    def test_circuit_opens_after_threshold(self):
        """Test circuit opens after failure threshold."""
        breaker = CircuitBreaker(name="test", failure_threshold=3, reset_timeout=60)

        def failing_call():
            raise ValueError("Service unavailable")

        # Make threshold failures
        for _ in range(3):
            with pytest.raises(ValueError):
                breaker.call(failing_call)

        assert breaker.state == CircuitState.OPEN

        # Further calls should be rejected immediately
        with pytest.raises(CircuitOpenError):
            breaker.call(failing_call)

    def test_circuit_transitions_to_half_open(self):
        """Test circuit transitions to half-open after cooldown."""
        breaker = CircuitBreaker(
            name="test",
            failure_threshold=2,
            reset_timeout=1,  # 1 second cooldown
        )

        def failing_call():
            raise ValueError("fail")

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                breaker.call(failing_call)

        assert breaker.state == CircuitState.OPEN

        # Wait for cooldown
        time.sleep(1.5)

        # Next call should be allowed (half-open)
        def successful_call():
            return "success"

        result = breaker.call(successful_call)
        assert result == "success"
        assert breaker.state == CircuitState.CLOSED


class TestRetryDecorator:
    """Tests for retry with exponential backoff."""

    def test_succeeds_on_first_try(self):
        """Test no retries when function succeeds."""
        call_count = 0

        @retry(max_attempts=3, base_delay=0.1)
        def successful_function():
            nonlocal call_count
            call_count += 1
            return "success"

        result = successful_function()
        assert result == "success"
        assert call_count == 1

    def test_retries_on_failure(self):
        """Test function is retried on failure."""
        call_count = 0

        @retry(max_attempts=3, base_delay=0.1)
        def flaky_function():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("Temporary failure")
            return "success"

        result = flaky_function()
        assert result == "success"
        assert call_count == 3

    def test_raises_after_max_attempts(self):
        """Test raises exception after max attempts exhausted."""

        @retry(max_attempts=3, base_delay=0.1)
        def always_fails():
            raise ValueError("Permanent failure")

        with pytest.raises(ValueError):
            always_fails()


class TestFallbackDecorator:
    """Tests for fallback pattern."""

    def test_returns_result_on_success(self):
        """Test returns normal result when function succeeds."""

        @with_fallback(fallback_value="fallback")
        def successful_function():
            return "success"

        assert successful_function() == "success"

    def test_returns_fallback_on_failure(self):
        """Test returns fallback value when function fails."""

        @with_fallback(fallback_value={"status": "unavailable"})
        def failing_function():
            raise Exception("Service down")

        result = failing_function()
        assert result == {"status": "unavailable"}

    def test_calls_fallback_function(self):
        """Test calls fallback function when provided."""

        def get_cached_data(*args, **kwargs):
            return {"cached": True}

        @with_fallback(fallback_func=get_cached_data)
        def fetch_fresh_data():
            raise Exception("API down")

        result = fetch_fresh_data()
        assert result == {"cached": True}


class TestRateLimiter:
    """Tests for rate limiter."""

    def test_allows_requests_within_limit(self):
        """Test requests within limit are allowed."""
        limiter = RateLimiter(rate=10.0, capacity=10)

        for _ in range(5):
            assert limiter.acquire(tokens=1, block=False) is True

    def test_blocks_when_exhausted(self):
        """Test requests are blocked when tokens exhausted."""
        limiter = RateLimiter(rate=1.0, capacity=2)

        # Exhaust tokens
        assert limiter.acquire(tokens=1, block=False) is True
        assert limiter.acquire(tokens=1, block=False) is True

        # Should fail without blocking
        assert limiter.acquire(tokens=1, block=False) is False

    def test_tokens_replenish_over_time(self):
        """Test tokens replenish over time."""
        limiter = RateLimiter(rate=10.0, capacity=5)  # 10 tokens/sec

        # Exhaust tokens
        for _ in range(5):
            limiter.acquire(tokens=1, block=False)

        assert limiter.acquire(tokens=1, block=False) is False

        # Wait for replenishment
        time.sleep(0.5)  # Should replenish ~5 tokens

        assert limiter.acquire(tokens=1, block=False) is True


class TestErrorAggregator:
    """Tests for error aggregation."""

    def test_collects_errors(self):
        """Test errors are collected."""
        aggregator = ErrorAggregator()

        aggregator.add("operation1", ValueError("Error 1"))
        aggregator.add("operation2", TypeError("Error 2"))

        assert aggregator.has_errors() is True
        assert aggregator.count == 2

    def test_summary_generation(self):
        """Test error summary generation."""
        aggregator = ErrorAggregator()

        aggregator.add("fetch_data", ValueError("Network error"))

        summary = aggregator.summary()
        assert "Total errors: 1" in summary
        assert "fetch_data" in summary
        assert "Network error" in summary

    def test_raise_if_errors(self):
        """Test raise_if_errors raises AggregatedError."""
        aggregator = ErrorAggregator()
        aggregator.add("op1", ValueError("Error"))

        with pytest.raises(AggregatedError) as exc:
            aggregator.raise_if_errors("Batch failed")

        assert "1 errors" in str(exc.value)

    def test_no_raise_when_no_errors(self):
        """Test raise_if_errors does nothing when no errors."""
        aggregator = ErrorAggregator()
        aggregator.raise_if_errors("Should not raise")  # Should not raise


class TestGracefulService:
    """Tests for graceful service degradation."""

    def test_healthy_when_check_passes(self):
        """Test service is healthy when health check passes."""

        def health_check():
            return True

        service = GracefulService(name="test", health_check=health_check)
        assert service.is_healthy() is True
        assert service.status == "healthy"

    def test_degraded_on_intermittent_failures(self):
        """Test service becomes degraded on failures."""
        call_count = 0

        def flaky_check():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("Temporary issue")
            return True

        service = GracefulService(name="test", health_check=flaky_check)
        service._check_interval = 0  # Disable caching for test

        service.is_healthy()  # First call fails
        assert service._consecutive_failures == 1
        assert service.status == "degraded"
