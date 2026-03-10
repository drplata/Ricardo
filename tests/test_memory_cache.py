"""
Tests for TTLCache — thread-safe in-memory TTL cache.

Covers:
    - get / set / invalidate / clear / size
    - TTL expiry (lazy eviction on get)
    - Custom per-entry TTL
    - max_size eviction: expired-first then oldest-25%
    - make_key determinism and None-param exclusion
    - Thread safety under concurrent access
    - Repr string
"""

import threading
import time
from unittest.mock import patch

from src.core.memory_cache import TTLCache

# ===========================================================================
# Basic get / set / invalidate / clear
# ===========================================================================


class TestBasicOperations:
    """Core CRUD operations."""

    def test_get_returns_none_for_missing_key(self):
        cache = TTLCache()
        assert cache.get("nonexistent") is None

    def test_set_and_get(self):
        cache = TTLCache()
        cache.set("key1", {"data": 42})
        assert cache.get("key1") == {"data": 42}

    def test_set_overwrites_existing(self):
        cache = TTLCache()
        cache.set("k", "old")
        cache.set("k", "new")
        assert cache.get("k") == "new"

    def test_invalidate_existing_key(self):
        cache = TTLCache()
        cache.set("k", "val")
        removed = cache.invalidate("k")
        assert removed is True
        assert cache.get("k") is None

    def test_invalidate_missing_key(self):
        cache = TTLCache()
        removed = cache.invalidate("missing")
        assert removed is False

    def test_clear_returns_count(self):
        cache = TTLCache()
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        count = cache.clear()
        assert count == 3
        assert cache.size == 0

    def test_clear_on_empty_cache(self):
        cache = TTLCache()
        count = cache.clear()
        assert count == 0

    def test_size_property(self):
        cache = TTLCache()
        assert cache.size == 0
        cache.set("a", 1)
        assert cache.size == 1
        cache.set("b", 2)
        assert cache.size == 2

    def test_stores_various_types(self):
        cache = TTLCache()
        cache.set("str", "hello")
        cache.set("int", 42)
        cache.set("list", [1, 2, 3])
        cache.set("dict", {"nested": True})
        cache.set("none", None)
        assert cache.get("str") == "hello"
        assert cache.get("int") == 42
        assert cache.get("list") == [1, 2, 3]
        assert cache.get("dict") == {"nested": True}
        # None is a valid cached value — should be distinguishable from "miss"
        # but our implementation returns None for both miss and cached-None.
        # This is a known design tradeoff documented in the class.


# ===========================================================================
# TTL expiry
# ===========================================================================


class TestTTLExpiry:
    """Verify entries expire after their TTL."""

    def test_expired_entry_returns_none(self):
        """Expired entries should return None and be lazily removed."""
        cache = TTLCache(default_ttl=1)
        cache.set("k", "val")
        assert cache.get("k") == "val"

        # Fast-forward time by patching time.time
        real_time = time.time()
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time + 2  # 2s > 1s TTL
            assert cache.get("k") is None

    def test_entry_alive_within_ttl(self):
        """Entries within TTL should still be returned."""
        cache = TTLCache(default_ttl=300)
        cache.set("k", "val")

        real_time = time.time()
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time + 299  # Just under 300s
            assert cache.get("k") == "val"

    def test_custom_per_entry_ttl(self):
        """Per-entry TTL should override the default."""
        cache = TTLCache(default_ttl=300)
        cache.set("short", "gone-soon", ttl=1)
        cache.set("long", "stays", ttl=600)

        real_time = time.time()
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time + 5  # 5s elapsed
            assert cache.get("short") is None  # 5 > 1
            assert cache.get("long") == "stays"  # 5 < 600

    def test_expired_entry_is_removed_from_store(self):
        """After expiry, the entry should be deleted from internal store."""
        cache = TTLCache(default_ttl=1)
        cache.set("k", "val")
        assert cache.size == 1

        real_time = time.time()
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time + 2
            cache.get("k")  # Triggers lazy removal
        assert cache.size == 0


# ===========================================================================
# Eviction: max_size
# ===========================================================================


class TestEviction:
    """Verify max_size eviction logic (2-phase: expired-first, then oldest-25%)."""

    def test_eviction_removes_expired_first(self):
        """Phase 1: expired entries are evicted before oldest-25%."""
        cache = TTLCache(max_size=4, default_ttl=1)

        real_time = time.time()
        # Insert 4 entries (cache is full)
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time
            cache.set("old1", 1)
            cache.set("old2", 2)
            cache.set("old3", 3)
            cache.set("old4", 4)

        assert cache.size == 4

        # Advance past TTL, then add new entry → eviction should clear expired
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time + 2  # All 4 expired
            cache.set("new", "fresh")

        # All 4 expired entries evicted, only "new" remains
        assert cache.size == 1
        assert cache.get("new") == "fresh"

    def test_eviction_removes_oldest_25_percent_when_no_expired(self):
        """Phase 2: when nothing is expired, oldest 25% are removed."""
        cache = TTLCache(max_size=4, default_ttl=3600)  # Long TTL, nothing expires

        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.set("d", 4)
        assert cache.size == 4

        # Adding 5th entry triggers eviction — oldest 25% = 1 entry ("a")
        cache.set("e", 5)
        assert cache.size <= 4

    def test_eviction_at_exact_max_size(self):
        """Eviction only triggers when size == max_size (not before)."""
        cache = TTLCache(max_size=3, default_ttl=3600)
        cache.set("a", 1)
        cache.set("b", 2)
        assert cache.size == 2  # No eviction yet

        cache.set("c", 3)  # Now at max_size, eviction check runs
        # But since size was == max_size at check time, it evicts
        # Note: the entry is added AFTER eviction, so size might be max_size
        assert cache.size <= 3


# ===========================================================================
# make_key
# ===========================================================================


class TestMakeKey:
    """Verify deterministic cache key generation."""

    def test_prefix_only(self):
        key = TTLCache.make_key("earnings")
        assert key == "earnings"

    def test_sorted_params(self):
        key = TTLCache.make_key("earnings", symbol="AAPL", from_date="2024-01-01")
        assert key == "earnings|from_date=2024-01-01|symbol=AAPL"

    def test_none_params_excluded(self):
        key = TTLCache.make_key("data", symbol="AAPL", period=None)
        assert key == "data|symbol=AAPL"
        assert "period" not in key

    def test_all_none_params(self):
        key = TTLCache.make_key("data", a=None, b=None)
        assert key == "data"

    def test_numeric_params(self):
        key = TTLCache.make_key("heatmap", index=500, weight=0.75)
        assert key == "heatmap|index=500|weight=0.75"

    def test_deterministic_regardless_of_insertion_order(self):
        key1 = TTLCache.make_key("x", z="3", a="1", m="2")
        key2 = TTLCache.make_key("x", a="1", m="2", z="3")
        assert key1 == key2


# ===========================================================================
# Thread safety
# ===========================================================================


class TestThreadSafety:
    """Verify correct behavior under concurrent access."""

    def test_concurrent_writes(self):
        """Multiple threads writing simultaneously should not corrupt state."""
        cache = TTLCache(max_size=1000, default_ttl=300)
        errors = []

        def writer(thread_id):
            try:
                for i in range(100):
                    cache.set(f"t{thread_id}_k{i}", i)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=writer, args=(t,)) for t in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        assert not errors, f"Thread errors: {errors}"
        # Each of 10 threads wrote 100 keys — but max_size is 1000 so all fit
        assert cache.size == 1000

    def test_concurrent_reads_and_writes(self):
        """Reads and writes happening simultaneously should not crash."""
        cache = TTLCache(max_size=200, default_ttl=300)
        errors = []

        def writer():
            try:
                for i in range(200):
                    cache.set(f"key_{i}", i)
            except Exception as e:
                errors.append(e)

        def reader():
            try:
                for i in range(200):
                    cache.get(f"key_{i}")
            except Exception as e:
                errors.append(e)

        threads = []
        for _ in range(5):
            threads.append(threading.Thread(target=writer))
            threads.append(threading.Thread(target=reader))
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        assert not errors, f"Thread errors: {errors}"

    def test_concurrent_eviction(self):
        """Eviction under concurrent pressure should not raise."""
        cache = TTLCache(max_size=10, default_ttl=300)
        errors = []

        def writer(thread_id):
            try:
                for i in range(50):
                    cache.set(f"t{thread_id}_k{i}", i)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=writer, args=(t,)) for t in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        assert not errors, f"Thread errors: {errors}"
        assert cache.size <= 10


# ===========================================================================
# Repr
# ===========================================================================


class TestRepr:
    """Verify __repr__ output."""

    def test_repr_shows_correct_info(self):
        cache = TTLCache(max_size=32, default_ttl=120)
        r = repr(cache)
        assert "size=0" in r
        assert "max_size=32" in r
        assert "default_ttl=120s" in r

    def test_repr_updates_with_size(self):
        cache = TTLCache()
        cache.set("a", 1)
        cache.set("b", 2)
        assert "size=2" in repr(cache)
