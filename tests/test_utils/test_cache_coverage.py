"""
Coverage tests for src/utils/cache.py — TTLCache, CacheEntry, RateLimiter,
cached decorator, rate_limited decorator, and global instances.
"""

import time

from src.utils.cache import (
    CacheEntry,
    RateLimiter,
    TTLCache,
    cached,
    get_api_cache,
    get_ddgs_limiter,
    get_sec_limiter,
    get_stock_cache,
    get_yfinance_limiter,
    rate_limited,
)

# ---------------------------------------------------------------------------
# CacheEntry
# ---------------------------------------------------------------------------


class TestCacheEntry:
    def test_not_expired(self):
        entry = CacheEntry(value="hello", expires_at=time.time() + 100)
        assert not entry.is_expired
        assert entry.value == "hello"

    def test_expired(self):
        entry = CacheEntry(value="old", expires_at=time.time() - 1)
        assert entry.is_expired

    def test_touch_increments(self):
        entry = CacheEntry(value="x", expires_at=time.time() + 100)
        assert entry.access_count == 0
        entry.touch()
        assert entry.access_count == 1
        entry.touch()
        assert entry.access_count == 2

    def test_created_at(self):
        before = time.time()
        entry = CacheEntry(value="x", expires_at=time.time() + 100)
        assert entry.created_at >= before


# ---------------------------------------------------------------------------
# TTLCache
# ---------------------------------------------------------------------------


class TestTTLCache:
    def test_set_and_get(self):
        cache = TTLCache(default_ttl=60)
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_get_default_miss(self):
        cache = TTLCache(default_ttl=60)
        assert cache.get("missing", default="fallback") == "fallback"

    def test_expired_key_returns_default(self):
        cache = TTLCache(default_ttl=0.001)
        cache.set("key1", "value1")
        time.sleep(0.01)
        assert cache.get("key1") is None

    def test_delete(self):
        cache = TTLCache()
        cache.set("key1", "value1")
        assert cache.delete("key1") is True
        assert cache.get("key1") is None

    def test_delete_missing(self):
        cache = TTLCache()
        assert cache.delete("nonexistent") is False

    def test_clear(self):
        cache = TTLCache()
        cache.set("a", 1)
        cache.set("b", 2)
        cache.clear()
        assert len(cache) == 0

    def test_contains(self):
        cache = TTLCache(default_ttl=60)
        cache.set("key1", "val")
        assert "key1" in cache
        assert "key2" not in cache

    def test_len(self):
        cache = TTLCache()
        cache.set("a", 1)
        cache.set("b", 2)
        assert len(cache) == 2

    def test_max_size_eviction(self):
        cache = TTLCache(default_ttl=60, max_size=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.set("d", 4)  # Should evict "a"
        assert cache.get("a") is None
        assert cache.get("d") == 4

    def test_stats(self):
        cache = TTLCache(default_ttl=60)
        cache.set("a", 1)
        cache.get("a")  # hit
        cache.get("b")  # miss
        stats = cache.stats
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["size"] == 1
        assert 0 <= stats["hit_rate"] <= 1

    def test_custom_ttl(self):
        cache = TTLCache(default_ttl=60)
        cache.set("key1", "value1", ttl=0.001)
        time.sleep(0.01)
        assert cache.get("key1") is None

    def test_cleanup_runs(self):
        cache = TTLCache(default_ttl=0.001, cleanup_interval=0.001)
        cache.set("a", 1)
        time.sleep(0.02)
        # Cleanup happens during next get
        cache.get("anything")
        assert len(cache) == 0

    def test_lru_behavior(self):
        cache = TTLCache(default_ttl=60, max_size=2)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.get("a")  # Access "a" — moves to end
        cache.set("c", 3)  # Should evict "b" (least recently used)
        assert cache.get("a") == 1
        assert cache.get("b") is None
        assert cache.get("c") == 3


# ---------------------------------------------------------------------------
# cached decorator
# ---------------------------------------------------------------------------


class TestCachedDecorator:
    def test_caches_function_result(self):
        call_count = 0

        @cached(ttl=60, key_prefix="test")
        def expensive_func(x):
            nonlocal call_count
            call_count += 1
            return x * 2

        assert expensive_func(5) == 10
        assert expensive_func(5) == 10
        assert call_count == 1

    def test_different_args_different_cache(self):
        @cached(ttl=60)
        def square(x):
            return x**2

        assert square(3) == 9
        assert square(4) == 16

    def test_clear_cache(self):
        call_count = 0

        @cached(ttl=60)
        def my_func(x):
            nonlocal call_count
            call_count += 1
            return x

        my_func(1)
        my_func.clear_cache()
        my_func(1)
        assert call_count == 2

    def test_kwargs_in_cache_key(self):
        @cached(ttl=60)
        def func_with_kwargs(a, b=10):
            return a + b

        assert func_with_kwargs(1, b=2) == 3
        assert func_with_kwargs(1, b=3) == 4


# ---------------------------------------------------------------------------
# RateLimiter
# ---------------------------------------------------------------------------


class TestRateLimiter:
    def test_acquire_success(self):
        limiter = RateLimiter(rate=10.0, burst=10)
        assert limiter.acquire(timeout=1.0) is True

    def test_try_acquire_success(self):
        limiter = RateLimiter(rate=10.0, burst=5)
        assert limiter.try_acquire() is True

    def test_try_acquire_exhausted(self):
        limiter = RateLimiter(rate=0.001, burst=1)
        assert limiter.try_acquire() is True
        assert limiter.try_acquire() is False  # No more tokens

    def test_stats(self):
        limiter = RateLimiter(rate=10.0, burst=10, name="test")
        limiter.try_acquire()
        stats = limiter.stats
        assert stats["name"] == "test"
        assert stats["total_requests"] == 1
        assert stats["rate"] == 10.0

    def test_refill(self):
        limiter = RateLimiter(rate=100.0, burst=5)
        # Exhaust all tokens
        for _ in range(5):
            limiter.try_acquire()
        assert limiter.try_acquire() is False
        # Wait for refill
        time.sleep(0.1)
        assert limiter.try_acquire() is True

    def test_acquire_with_timeout(self):
        limiter = RateLimiter(rate=0.001, burst=1)
        limiter.try_acquire()  # exhaust
        result = limiter.acquire(timeout=0.01)
        assert result is False


# ---------------------------------------------------------------------------
# rate_limited decorator
# ---------------------------------------------------------------------------


class TestRateLimitedDecorator:
    def test_decorated_function_runs(self):
        @rate_limited(rate=100.0, burst=10)
        def api_call(x):
            return x + 1

        assert api_call(5) == 6

    def test_limiter_attached(self):
        @rate_limited(rate=5.0, burst=3)
        def api_call():
            return "ok"

        assert hasattr(api_call, "limiter")
        assert api_call.limiter.rate == 5.0


# ---------------------------------------------------------------------------
# Global instances
# ---------------------------------------------------------------------------


class TestGlobalInstances:
    def test_stock_cache(self):
        cache = get_stock_cache()
        assert isinstance(cache, TTLCache)
        assert cache.default_ttl == 300

    def test_api_cache(self):
        cache = get_api_cache()
        assert isinstance(cache, TTLCache)
        assert cache.default_ttl == 60

    def test_yfinance_limiter(self):
        limiter = get_yfinance_limiter()
        assert isinstance(limiter, RateLimiter)
        assert limiter.name == "yfinance"

    def test_sec_limiter(self):
        limiter = get_sec_limiter()
        assert isinstance(limiter, RateLimiter)
        assert limiter.name == "sec_edgar"

    def test_ddgs_limiter(self):
        limiter = get_ddgs_limiter()
        assert isinstance(limiter, RateLimiter)
        assert limiter.name == "duckduckgo"
