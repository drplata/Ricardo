"""
Tests for TTLCache stale-while-revalidate (SWR) support.

Covers:
    - get_swr fresh / stale / expired semantics
    - mark_refreshing / clear_refreshing race protection
    - refresh_in_background end-to-end
    - Edge cases: zero soft_ttl, default soft_ttl, missing keys
"""

import asyncio
import time
from unittest.mock import patch

import pytest

from src.core.memory_cache import TTLCache

# ===========================================================================
# get_swr
# ===========================================================================


class TestGetSWR:
    """Stale-while-revalidate read semantics."""

    def test_miss_returns_none_and_stale_true(self):
        cache = TTLCache()
        data, is_stale = cache.get_swr("nonexistent")
        assert data is None
        assert is_stale is True

    def test_fresh_hit(self):
        """Within soft_ttl → (data, False)."""
        cache = TTLCache(default_ttl=100)
        cache.set("k", "value", ttl=100)

        data, is_stale = cache.get_swr("k", soft_ttl=50)
        assert data == "value"
        assert is_stale is False

    def test_stale_hit(self):
        """Between soft_ttl and hard_ttl → (data, True)."""
        cache = TTLCache(default_ttl=100)
        cache.set("k", "value", ttl=100)

        real_time = time.time()
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time + 60  # past soft(50), within hard(100)
            data, is_stale = cache.get_swr("k", soft_ttl=50)

        assert data == "value"
        assert is_stale is True

    def test_expired_returns_none(self):
        """Past hard_ttl → (None, True) and entry evicted."""
        cache = TTLCache(default_ttl=100)
        cache.set("k", "value", ttl=100)

        real_time = time.time()
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time + 101  # past hard TTL
            data, is_stale = cache.get_swr("k", soft_ttl=50)

        assert data is None
        assert is_stale is True
        assert cache.size == 0  # Evicted

    def test_default_soft_ttl_is_half_hard(self):
        """When soft_ttl not specified, defaults to hard_ttl // 2."""
        cache = TTLCache()
        cache.set("k", "value", ttl=200)

        real_time = time.time()
        # At 80s: less than half of 200=100 → fresh
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time + 80
            data, is_stale = cache.get_swr("k")
        assert data == "value"
        assert is_stale is False

        # At 120s: past half of 200=100, within 200 → stale
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time + 120
            data, is_stale = cache.get_swr("k")
        assert data == "value"
        assert is_stale is True

    def test_soft_ttl_zero_means_always_stale(self):
        """A soft_ttl of 0 means even a 0-age entry is stale."""
        cache = TTLCache()
        cache.set("k", "value", ttl=100)
        data, is_stale = cache.get_swr("k", soft_ttl=0)
        assert data == "value"
        assert is_stale is True

    def test_soft_ttl_equals_hard_ttl(self):
        """When soft_ttl == hard_ttl, there's no stale window — fresh or miss."""
        cache = TTLCache()
        cache.set("k", "value", ttl=100)

        data, is_stale = cache.get_swr("k", soft_ttl=100)
        assert data == "value"
        assert is_stale is False

        real_time = time.time()
        with patch("src.core.memory_cache.time") as mock_time:
            mock_time.time.return_value = real_time + 100
            data, is_stale = cache.get_swr("k", soft_ttl=100)
        assert data is None
        assert is_stale is True


# ===========================================================================
# mark_refreshing / clear_refreshing
# ===========================================================================


class TestRefreshGuard:
    """Atomic refresh ownership."""

    def test_mark_refreshing_first_caller_wins(self):
        cache = TTLCache()
        assert cache.mark_refreshing("k") is True
        assert cache.mark_refreshing("k") is False  # Second caller loses

    def test_clear_refreshing_allows_next_caller(self):
        cache = TTLCache()
        cache.mark_refreshing("k")
        cache.clear_refreshing("k")
        assert cache.mark_refreshing("k") is True  # Can claim again

    def test_clear_refreshing_on_unknown_key(self):
        """Clearing a non-refreshing key is a no-op."""
        cache = TTLCache()
        cache.clear_refreshing("nonexistent")  # Should not raise

    def test_set_clears_refreshing(self):
        """After a successful set(), the refreshing flag is cleared."""
        cache = TTLCache()
        cache.mark_refreshing("k")
        cache.set("k", "new_value")
        # Now another caller should be able to claim
        assert cache.mark_refreshing("k") is True

    def test_independent_keys(self):
        """Refreshing one key shouldn't block a different key."""
        cache = TTLCache()
        cache.mark_refreshing("a")
        assert cache.mark_refreshing("b") is True


# ===========================================================================
# refresh_in_background
# ===========================================================================


class TestRefreshInBackground:
    """Async background refresh integration."""

    @pytest.mark.asyncio
    async def test_background_refresh_updates_cache(self):
        cache = TTLCache()
        cache.set("k", "old", ttl=100)

        async def factory():
            return "new"

        await cache.refresh_in_background("k", factory, ttl=100)
        # Let the fire-and-forget task run
        await asyncio.sleep(0.05)

        assert cache.get("k") == "new"

    @pytest.mark.asyncio
    async def test_duplicate_refresh_suppressed(self):
        """Only one refresh per key should run at a time."""
        cache = TTLCache()
        cache.set("k", "old", ttl=100)
        call_count = 0

        async def slow_factory():
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.1)
            return "new"

        # Fire two refreshes for the same key
        await cache.refresh_in_background("k", slow_factory, ttl=100)
        await cache.refresh_in_background("k", slow_factory, ttl=100)
        await asyncio.sleep(0.2)

        assert call_count == 1  # Second was suppressed

    @pytest.mark.asyncio
    async def test_refresh_failure_clears_flag(self):
        """Even if the factory raises, the refreshing flag is cleared."""
        cache = TTLCache()
        cache.set("k", "old", ttl=100)

        async def failing_factory():
            raise RuntimeError("boom")

        await cache.refresh_in_background("k", failing_factory, ttl=100)
        await asyncio.sleep(0.05)

        # Original data still there
        assert cache.get("k") == "old"
        # And the flag is cleared — another refresh can be attempted
        assert cache.mark_refreshing("k") is True

    @pytest.mark.asyncio
    async def test_refresh_different_keys_in_parallel(self):
        """Refreshes for different keys can run concurrently."""
        cache = TTLCache()
        cache.set("a", "old_a", ttl=100)
        cache.set("b", "old_b", ttl=100)

        async def factory_a():
            return "new_a"

        async def factory_b():
            return "new_b"

        await cache.refresh_in_background("a", factory_a, ttl=100)
        await cache.refresh_in_background("b", factory_b, ttl=100)
        await asyncio.sleep(0.05)

        assert cache.get("a") == "new_a"
        assert cache.get("b") == "new_b"
