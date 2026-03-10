"""Tests for src/utils/resilience – TTLCache, CircuitBreaker, RateLimiter, decorators, AIMetrics."""

from __future__ import annotations

import time

from src.utils.resilience import (
    CircuitBreaker,
    CircuitState,
    GracefulService,
    RateLimiter,
    TimeoutConfig,
    TTLCache,
    ai_metrics,
    cached,
    get_cache,
    get_circuit_breaker,
    retry,
    with_fallback,
)


class TestTTLCache:
    def test_set_get(self):
        c = TTLCache(max_size=100, default_ttl=300)
        c.set("k1", "v1")
        assert c.get("k1") == "v1"

    def test_get_missing(self):
        c = TTLCache(max_size=100, default_ttl=300)
        assert c.get("miss") is None

    def test_delete(self):
        c = TTLCache(max_size=100, default_ttl=300)
        c.set("k", "v")
        c.delete("k")
        assert c.get("k") is None

    def test_clear(self):
        c = TTLCache(max_size=100, default_ttl=300)
        c.set("a", 1)
        c.set("b", 2)
        c.clear()
        assert c.get("a") is None

    def test_overwrite(self):
        c = TTLCache(max_size=100, default_ttl=300)
        c.set("k", 1)
        c.set("k", 2)
        assert c.get("k") == 2

    def test_stats_is_dict(self):
        c = TTLCache(max_size=100, default_ttl=300)
        c.set("x", 1)
        c.get("x")
        c.get("y")
        # stats is a dict property, not a callable
        assert isinstance(c.stats, dict)
        assert "hits" in c.stats
        assert "misses" in c.stats

    def test_ttl_expiry(self):
        c = TTLCache(max_size=100, default_ttl=1)
        c.set("k", "v", ttl=1)
        time.sleep(1.1)
        assert c.get("k") is None

    def test_cleanup(self):
        c = TTLCache(max_size=100, default_ttl=300)
        c.set("a", 1)
        c.cleanup()

    def test_named(self):
        c = TTLCache(max_size=10, default_ttl=60, name="test_cache")
        assert c.name == "test_cache"

    def test_stats_hit_rate(self):
        c = TTLCache(max_size=10, default_ttl=60, name="rate_test")
        c.set("a", 1)
        c.get("a")  # hit
        c.get("b")  # miss
        assert "hit_rate" in c.stats


class TestCircuitState:
    def test_members(self):
        assert CircuitState.CLOSED is not None
        assert CircuitState.OPEN is not None
        assert CircuitState.HALF_OPEN is not None

    def test_values(self):
        assert CircuitState.CLOSED.value == "closed"


class TestCircuitBreaker:
    def test_initial_closed(self):
        cb = CircuitBreaker("test_init", failure_threshold=3, reset_timeout=10)
        assert cb.state == CircuitState.CLOSED

    def test_call_success(self):
        cb = CircuitBreaker("test_success", failure_threshold=3, reset_timeout=10)
        result = cb.call(lambda: 42)
        assert result == 42

    def test_call_failure_opens(self):
        cb = CircuitBreaker("test_open", failure_threshold=2, reset_timeout=60)
        for _ in range(2):
            try:
                cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
            except (ValueError, Exception):
                pass
        assert cb.state == CircuitState.OPEN

    def test_reset(self):
        cb = CircuitBreaker("test_reset", failure_threshold=1, reset_timeout=60)
        try:
            cb.call(lambda: (_ for _ in ()).throw(ValueError("fail")))
        except Exception:
            pass
        cb.reset()
        assert cb.state == CircuitState.CLOSED

    def test_failures_tracked(self):
        cb = CircuitBreaker("test_track", failure_threshold=5, reset_timeout=10)
        try:
            cb.call(lambda: (_ for _ in ()).throw(RuntimeError("x")))
        except Exception:
            pass
        assert cb.failures >= 1

    def test_successes_tracked(self):
        cb = CircuitBreaker("test_succ", failure_threshold=5, reset_timeout=10)
        cb.call(lambda: "ok")
        assert cb.successes >= 1


class TestRateLimiter:
    def test_acquire(self):
        rl = RateLimiter(rate=10.0, capacity=10)
        assert rl.acquire() is True

    def test_acquire_exhausted(self):
        # rate=0 means no refill, capacity=1, acquire once then block=False
        rl = RateLimiter(rate=0.0, capacity=1)
        rl.acquire()
        assert rl.acquire(block=False) is False

    def test_tokens_refill(self):
        rl = RateLimiter(rate=100.0, capacity=10)
        rl.acquire()
        time.sleep(0.05)
        assert rl.acquire() is True

    def test_capacity(self):
        rl = RateLimiter(rate=10.0, capacity=5)
        assert rl.capacity == 5


class TestTimeoutConfig:
    def test_exists(self):
        tc = TimeoutConfig()
        assert tc is not None


class TestAIMetricsSingleton:
    """Use the module-level ai_metrics singleton to avoid prometheus duplicate registration."""

    def test_creation(self):
        assert ai_metrics is not None

    def test_record_request(self):
        ai_metrics.record_request(
            provider="claude",
            request_type="completion",
            success=True,
            latency=0.5,
            input_tokens=100,
            output_tokens=50,
            cost=0.01,
        )

    def test_record_cache(self):
        ai_metrics.record_cache(cache_type="response", hit=True)

    def test_record_fallback(self):
        ai_metrics.record_fallback(
            primary="claude",
            fallback="grok",
            reason="rate_limited",
        )

    def test_get_metrics(self):
        data = ai_metrics.get_metrics()
        assert isinstance(data, (bytes, str))


class TestGracefulService:
    def test_creation(self):
        gs = GracefulService("test_gs")
        assert gs is not None

    def test_is_healthy_default(self):
        gs = GracefulService("test_default")
        # is_healthy is a method, not a property
        result = gs.is_healthy()
        assert isinstance(result, bool)

    def test_with_health_check(self):
        gs = GracefulService("test_healthy", health_check=lambda: True)
        assert gs.is_healthy() is True

    def test_unhealthy(self):
        gs = GracefulService("test_unhealthy", health_check=lambda: False)
        assert gs.is_healthy() is False

    def test_status(self):
        gs = GracefulService("test_status")
        assert isinstance(gs.status, str)

    def test_name(self):
        gs = GracefulService("my_service")
        assert gs.name == "my_service"


class TestFactories:
    def test_get_cache(self):
        c = get_cache("test_factory")
        assert isinstance(c, TTLCache)

    def test_get_cache_same_name(self):
        c1 = get_cache("shared")
        c2 = get_cache("shared")
        assert c1 is c2

    def test_get_circuit_breaker(self):
        cb = get_circuit_breaker("test_cb_factory")
        assert isinstance(cb, CircuitBreaker)


class TestDecorators:
    def test_retry_decorator_exists(self):
        assert callable(retry)

    def test_cached_decorator_exists(self):
        assert callable(cached)

    def test_with_fallback_decorator_exists(self):
        assert callable(with_fallback)

    def test_retry_usage(self):
        @retry(max_attempts=2, base_delay=0.01)
        def flaky():
            return "ok"

        assert flaky() == "ok"
