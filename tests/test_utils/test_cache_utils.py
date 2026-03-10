"""Tests for src/utils/cache.py — TTLCache, RateLimiter, decorators.

Covers CacheEntry, TTLCache, RateLimiter, cached(), rate_limited(),
and global instances.
"""

import time

import pytest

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

# ============================================================================
# CacheEntry
# ============================================================================


class TestCacheEntry:
    def test_not_expired(self):
        entry = CacheEntry(value="hello", expires_at=time.time() + 60)
        assert entry.is_expired is False

    def test_expired(self):
        entry = CacheEntry(value="hello", expires_at=time.time() - 1)
        assert entry.is_expired is True

    def test_touch_increments(self):
        entry = CacheEntry(value=42, expires_at=time.time() + 60)
        assert entry.access_count == 0
        entry.touch()
        assert entry.access_count == 1
        entry.touch()
        assert entry.access_count == 2

    def test_created_at_set(self):
        before = time.time()
        entry = CacheEntry(value="test", expires_at=time.time() + 60)
        after = time.time()
        assert before <= entry.created_at <= after

    @pytest.mark.parametrize(
        "value",
        [
            42,
            "string",
            [1, 2, 3],
            {"key": "val"},
            None,
            True,
        ],
    )
    def test_various_value_types(self, value):
        entry = CacheEntry(value=value, expires_at=time.time() + 60)
        assert entry.value == value


# ============================================================================
# TTLCache
# ============================================================================


class TestTTLCache:
    def test_set_and_get(self):
        cache = TTLCache(default_ttl=60)
        cache.set("key", "value")
        assert cache.get("key") == "value"

    def test_get_missing_returns_default(self):
        cache = TTLCache()
        assert cache.get("missing") is None
        assert cache.get("missing", "fallback") == "fallback"

    def test_expired_entry_returns_default(self):
        cache = TTLCache(default_ttl=0.01)
        cache.set("key", "value")
        time.sleep(0.05)
        assert cache.get("key") is None

    def test_custom_ttl_per_key(self):
        cache = TTLCache(default_ttl=60)
        cache.set("short", "val", ttl=0.01)
        cache.set("long", "val", ttl=60)
        time.sleep(0.05)
        assert cache.get("short") is None
        assert cache.get("long") == "val"

    def test_overwrite_key(self):
        cache = TTLCache()
        cache.set("k", "v1")
        cache.set("k", "v2")
        assert cache.get("k") == "v2"

    def test_delete(self):
        cache = TTLCache()
        cache.set("k", "v")
        assert cache.delete("k") is True
        assert cache.get("k") is None

    def test_delete_missing(self):
        cache = TTLCache()
        assert cache.delete("nope") is False

    def test_clear(self):
        cache = TTLCache()
        cache.set("a", 1)
        cache.set("b", 2)
        cache.clear()
        assert cache.get("a") is None
        assert cache.get("b") is None

    def test_max_size_eviction(self):
        cache = TTLCache(default_ttl=60, max_size=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.set("d", 4)  # Should evict 'a' (oldest)
        assert cache.get("a") is None
        assert cache.get("d") == 4

    def test_len(self):
        cache = TTLCache()
        assert len(cache) == 0
        cache.set("a", 1)
        cache.set("b", 2)
        assert len(cache) == 2

    def test_contains(self):
        cache = TTLCache()
        cache.set("key", "value")
        assert "key" in cache
        assert "missing" not in cache

    def test_stats(self):
        cache = TTLCache(default_ttl=60, max_size=100)
        cache.set("a", 1)
        cache.get("a")  # hit
        cache.get("b")  # miss
        stats = cache.stats
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["size"] == 1
        assert stats["max_size"] == 100
        assert stats["hit_rate"] == 0.5

    def test_stats_empty(self):
        cache = TTLCache()
        stats = cache.stats
        assert stats["hits"] == 0
        assert stats["misses"] == 0
        assert stats["hit_rate"] == 0

    def test_lru_ordering(self):
        """Accessing a key moves it to end, protecting from eviction."""
        cache = TTLCache(default_ttl=60, max_size=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.get("a")  # Touch 'a' — now 'b' is oldest
        cache.set("d", 4)  # Should evict 'b'
        assert cache.get("a") == 1
        assert cache.get("b") is None
        assert cache.get("d") == 4

    @pytest.mark.parametrize("size", [1, 5, 10, 50, 100])
    def test_various_max_sizes(self, size):
        cache = TTLCache(default_ttl=60, max_size=size)
        for i in range(size + 5):
            cache.set(f"key_{i}", i)
        assert len(cache) <= size

    def test_cleanup_runs(self):
        cache = TTLCache(default_ttl=0.01, cleanup_interval=0.01)
        cache.set("a", 1)
        cache.set("b", 2)
        time.sleep(0.05)
        # Trigger cleanup via get
        cache.get("anything")
        # Expired entries should have been cleaned
        assert len(cache) == 0


# ============================================================================
# RateLimiter
# ============================================================================


class TestRateLimiter:
    def test_basic_acquire(self):
        limiter = RateLimiter(rate=10.0, burst=5)
        assert limiter.try_acquire() is True

    def test_burst_limit(self):
        limiter = RateLimiter(rate=1.0, burst=3)
        assert limiter.try_acquire() is True
        assert limiter.try_acquire() is True
        assert limiter.try_acquire() is True
        # Burst exhausted
        assert limiter.try_acquire() is False

    def test_tokens_refill(self):
        limiter = RateLimiter(rate=100.0, burst=5)
        # Exhaust all tokens
        for _ in range(5):
            limiter.try_acquire()
        assert limiter.try_acquire() is False
        # Wait for refill
        time.sleep(0.05)
        assert limiter.try_acquire() is True

    def test_acquire_with_timeout(self):
        limiter = RateLimiter(rate=100.0, burst=1)
        limiter.try_acquire()  # exhaust burst
        result = limiter.acquire(timeout=0.1)
        assert result is True

    def test_acquire_timeout_exceeded(self):
        limiter = RateLimiter(rate=0.1, burst=1)
        limiter.try_acquire()  # exhaust burst
        result = limiter.acquire(timeout=0.01)
        assert result is False

    def test_stats(self):
        limiter = RateLimiter(rate=10.0, burst=5, name="test")
        limiter.try_acquire()
        limiter.try_acquire()
        stats = limiter.stats
        assert stats["name"] == "test"
        assert stats["rate"] == 10.0
        assert stats["burst"] == 5
        assert stats["total_requests"] == 2

    def test_stats_throttle_rate(self):
        limiter = RateLimiter(rate=1.0, burst=1)
        limiter.try_acquire()  # success
        limiter.try_acquire()  # throttled
        stats = limiter.stats
        assert stats["throttled_requests"] >= 1

    @pytest.mark.asyncio
    async def test_async_acquire(self):
        limiter = RateLimiter(rate=100.0, burst=5)
        result = await limiter.async_acquire(timeout=1.0)
        assert result is True

    @pytest.mark.asyncio
    async def test_async_acquire_timeout(self):
        limiter = RateLimiter(rate=0.1, burst=1)
        limiter.try_acquire()
        result = await limiter.async_acquire(timeout=0.01)
        assert result is False


# ============================================================================
# cached() decorator
# ============================================================================


class TestCachedDecorator:
    def test_caches_result(self):
        call_count = 0

        @cached(ttl=60, key_prefix="test")
        def expensive(x):
            nonlocal call_count
            call_count += 1
            return x * 2

        assert expensive(5) == 10
        assert expensive(5) == 10  # cached
        assert call_count == 1

    def test_different_args_different_cache(self):
        @cached(ttl=60, key_prefix="test2")
        def fn(x):
            return x + 1

        assert fn(1) == 2
        assert fn(2) == 3

    def test_clear_cache(self):
        call_count = 0

        @cached(ttl=60, key_prefix="test3")
        def fn(x):
            nonlocal call_count
            call_count += 1
            return x

        fn(1)
        fn.clear_cache()
        fn(1)
        assert call_count == 2

    def test_expiry(self):
        call_count = 0

        @cached(ttl=0.01, key_prefix="test4")
        def fn():
            nonlocal call_count
            call_count += 1
            return "value"

        fn()
        time.sleep(0.05)
        fn()
        assert call_count == 2


# ============================================================================
# rate_limited() decorator
# ============================================================================


class TestRateLimitedDecorator:
    def test_calls_through(self):
        @rate_limited(rate=100.0, burst=10)
        def fn(x):
            return x * 2

        assert fn(5) == 10

    def test_has_limiter_attr(self):
        @rate_limited(rate=5.0, burst=3)
        def fn():
            pass

        assert hasattr(fn, "limiter")
        assert isinstance(fn.limiter, RateLimiter)


# ============================================================================
# Global instances
# ============================================================================


class TestGlobalInstances:
    def test_stock_cache(self):
        cache = get_stock_cache()
        assert isinstance(cache, TTLCache)
        assert cache.default_ttl == 300
        assert cache.max_size == 500

    def test_api_cache(self):
        cache = get_api_cache()
        assert isinstance(cache, TTLCache)
        assert cache.default_ttl == 60
        assert cache.max_size == 100

    def test_yfinance_limiter(self):
        limiter = get_yfinance_limiter()
        assert isinstance(limiter, RateLimiter)
        assert limiter.rate == 2.0

    def test_sec_limiter(self):
        limiter = get_sec_limiter()
        assert isinstance(limiter, RateLimiter)
        assert limiter.rate == 0.1

    def test_ddgs_limiter(self):
        limiter = get_ddgs_limiter()
        assert isinstance(limiter, RateLimiter)
        assert limiter.rate == 0.5
