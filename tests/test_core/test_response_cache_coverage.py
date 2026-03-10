"""Tests for src/core/response_cache.py — ResponseCache class methods.

Covers: _make_key, _serialize/_deserialize, get/set/delete,
invalidate_pattern, cached decorator, get_stats/clear_stats,
convenience functions, cache instances.
"""

import json
from unittest.mock import MagicMock

import pytest

from src.core.response_cache import ResponseCache

# ============================================================================
# ResponseCache initialisation
# ============================================================================


class TestResponseCacheInit:
    def test_defaults(self):
        cache = ResponseCache()
        assert cache.default_ttl == 300
        assert cache.compress_threshold == 1024
        assert cache.key_prefix == "api_cache"
        assert cache._client is None
        assert cache.is_available is False

    def test_custom_params(self):
        cache = ResponseCache(default_ttl=60, compress_threshold=512, key_prefix="test")
        assert cache.default_ttl == 60
        assert cache.compress_threshold == 512
        assert cache.key_prefix == "test"


# ============================================================================
# _make_key
# ============================================================================


class TestMakeKey:
    def test_deterministic(self):
        cache = ResponseCache()
        k1 = cache._make_key("pfx", "arg1", key="val")
        k2 = cache._make_key("pfx", "arg1", key="val")
        assert k1 == k2

    def test_different_args_different_keys(self):
        cache = ResponseCache()
        k1 = cache._make_key("pfx", "a")
        k2 = cache._make_key("pfx", "b")
        assert k1 != k2

    def test_includes_prefix(self):
        cache = ResponseCache(key_prefix="myapp")
        key = cache._make_key("market", "AAPL")
        assert key.startswith("myapp:market:")


# ============================================================================
# _serialize / _deserialize
# ============================================================================


class TestSerialization:
    def test_small_data_raw(self):
        cache = ResponseCache(compress_threshold=10000)
        data = {"key": "value"}
        serialized = cache._serialize(data)
        assert serialized[0:1] == b"R"  # Raw marker
        deserialized = cache._deserialize(serialized)
        assert deserialized == data

    def test_large_data_compressed(self):
        cache = ResponseCache(compress_threshold=10)
        data = {"key": "x" * 1000}
        serialized = cache._serialize(data)
        assert serialized[0:1] == b"Z"  # Compressed marker
        deserialized = cache._deserialize(serialized)
        assert deserialized == data

    def test_roundtrip_various_types(self):
        cache = ResponseCache()
        for value in [42, "hello", [1, 2, 3], {"nested": {"a": 1}}, None, True]:
            serialized = cache._serialize(value)
            deserialized = cache._deserialize(serialized)
            assert deserialized == value


# ============================================================================
# get / set / delete (no client)
# ============================================================================


class TestCacheNoClient:
    def test_get_returns_none(self):
        cache = ResponseCache()
        assert cache.get("key") is None

    def test_set_returns_false(self):
        cache = ResponseCache()
        assert cache.set("key", "val") is False

    def test_delete_returns_false(self):
        cache = ResponseCache()
        assert cache.delete("key") is False

    def test_invalidate_pattern_returns_zero(self):
        cache = ResponseCache()
        assert cache.invalidate_pattern("*") == 0


# ============================================================================
# get / set / delete (with mocked client)
# ============================================================================


class TestCacheWithClient:
    def setup_method(self):
        self.cache = ResponseCache()
        self.cache._client = MagicMock()

    def test_get_hit(self):
        self.cache._client.get.return_value = b"R" + json.dumps({"hit": True}).encode()
        result = self.cache.get("key")
        assert result == {"hit": True}
        assert self.cache._stats["hits"] == 1

    def test_get_miss(self):
        self.cache._client.get.return_value = None
        result = self.cache.get("key")
        assert result is None
        assert self.cache._stats["misses"] == 1

    def test_get_error(self):
        self.cache._client.get.side_effect = Exception("redis down")
        result = self.cache.get("key")
        assert result is None
        assert self.cache._stats["errors"] == 1

    def test_set_success(self):
        result = self.cache.set("key", {"data": 1}, ttl=60)
        assert result is True
        self.cache._client.setex.assert_called_once()

    def test_set_error(self):
        self.cache._client.setex.side_effect = Exception("fail")
        result = self.cache.set("key", "val")
        assert result is False
        assert self.cache._stats["errors"] == 1

    def test_delete_success(self):
        result = self.cache.delete("key")
        assert result is True
        self.cache._client.delete.assert_called_once_with("key")

    def test_delete_error(self):
        self.cache._client.delete.side_effect = Exception("fail")
        result = self.cache.delete("key")
        assert result is False


# ============================================================================
# invalidate_pattern
# ============================================================================


class TestInvalidatePattern:
    def test_deletes_matching_keys(self):
        cache = ResponseCache(key_prefix="test")
        cache._client = MagicMock()
        cache._client.scan_iter.return_value = [b"test:market:abc", b"test:market:def"]
        cache._client.delete.return_value = 2

        result = cache.invalidate_pattern("market:*")
        assert result == 2

    def test_no_matching_keys(self):
        cache = ResponseCache(key_prefix="test")
        cache._client = MagicMock()
        cache._client.scan_iter.return_value = []
        result = cache.invalidate_pattern("missing:*")
        assert result == 0

    def test_error_returns_zero(self):
        cache = ResponseCache()
        cache._client = MagicMock()
        cache._client.scan_iter.side_effect = Exception("fail")
        result = cache.invalidate_pattern("*")
        assert result == 0


# ============================================================================
# get_stats / clear_stats
# ============================================================================


class TestStats:
    def test_initial_stats(self):
        cache = ResponseCache()
        stats = cache.get_stats()
        assert stats["hits"] == 0
        assert stats["misses"] == 0
        assert stats["errors"] == 0
        assert stats["total_requests"] == 0
        assert stats["hit_rate_percent"] == 0
        assert stats["available"] is False

    def test_stats_after_operations(self):
        cache = ResponseCache()
        cache._stats["hits"] = 8
        cache._stats["misses"] = 2
        stats = cache.get_stats()
        assert stats["total_requests"] == 10
        assert stats["hit_rate_percent"] == 80.0

    def test_clear_stats(self):
        cache = ResponseCache()
        cache._stats["hits"] = 100
        cache.clear_stats()
        assert cache._stats["hits"] == 0


# ============================================================================
# cached decorator (sync)
# ============================================================================


class TestCachedDecorator:
    def test_sync_no_client_calls_func(self):
        cache = ResponseCache()

        @cache.cached(ttl=60, prefix="test")
        def my_func(x):
            return x * 2

        result = my_func(5)
        assert result == 10

    def test_sync_cache_hit(self):
        cache = ResponseCache()
        cache._client = MagicMock()
        cache._client.get.return_value = b"R" + json.dumps(42).encode()

        call_count = 0

        @cache.cached(ttl=60, prefix="test")
        def my_func(x):
            nonlocal call_count
            call_count += 1
            return x * 2

        result = my_func(5)
        assert result == 42
        assert call_count == 0  # Function not called — cache hit

    @pytest.mark.asyncio
    async def test_async_no_client_calls_func(self):
        cache = ResponseCache()

        @cache.cached(ttl=60, prefix="test")
        async def my_func(x):
            return x * 3

        result = await my_func(5)
        assert result == 15

    def test_condition_false_skips_caching(self):
        cache = ResponseCache()
        cache._client = MagicMock()
        cache._client.get.return_value = None

        @cache.cached(ttl=60, prefix="test", condition=lambda r: False)
        def my_func():
            return "data"

        result = my_func()
        assert result == "data"
        cache._client.setex.assert_not_called()

    def test_custom_key_builder(self):
        cache = ResponseCache()
        cache._client = MagicMock()
        cache._client.get.return_value = None

        @cache.cached(ttl=60, prefix="test", key_builder=lambda x: f"custom:{x}")
        def my_func(x):
            return x

        my_func("abc")
        cache._client.get.assert_called_with("custom:abc")
