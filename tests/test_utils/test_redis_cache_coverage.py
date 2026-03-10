"""
Coverage tests for src/utils/redis_cache.py — deeper coverage.

Covers exists, clear_namespace, get_stats, mget, mset methods
with both Redis client and fallback paths, plus the redis_cached
decorator and convenience instances.
"""

import json
from unittest.mock import MagicMock, patch

import pytest

try:
    from src.utils.redis_cache import (
        RedisCache,
        analysis_cache,
        redis_cached,
        stock_cache,
        user_cache,
    )

    _IMPORT_OK = True
except (TypeError, ImportError):
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(
    not _IMPORT_OK, reason="redis_cache import fails on this Python version"
)


# ---------------------------------------------------------------------------
# exists
# ---------------------------------------------------------------------------


class TestExists:
    def test_exists_fallback(self):
        fallback = MagicMock()
        fallback.__contains__ = MagicMock(return_value=True)
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache(fallback_cache=fallback)
            assert rc.exists("key") is True

    def test_exists_redis_true(self):
        mock_client = MagicMock()
        mock_client.exists.return_value = 1
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(namespace="ns")
            assert rc.exists("key") is True
            mock_client.exists.assert_called_with("ns:key")

    def test_exists_redis_false(self):
        mock_client = MagicMock()
        mock_client.exists.return_value = 0
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(namespace="ns")
            assert rc.exists("key") is False

    def test_exists_redis_error_fallback(self):
        mock_client = MagicMock()
        mock_client.exists.side_effect = Exception("fail")
        fallback = MagicMock()
        fallback.__contains__ = MagicMock(return_value=False)
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(fallback_cache=fallback)
            assert rc.exists("key") is False


# ---------------------------------------------------------------------------
# clear_namespace
# ---------------------------------------------------------------------------


class TestClearNamespace:
    def test_clear_fallback(self):
        fallback = MagicMock()
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.clear_namespace()
            assert result == 0
            fallback.clear.assert_called_once()

    def test_clear_redis_with_keys(self):
        mock_client = MagicMock()
        mock_client.keys.return_value = [b"ns:a", b"ns:b"]
        mock_client.delete.return_value = 2
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(namespace="ns")
            result = rc.clear_namespace()
            assert result == 2

    def test_clear_redis_no_keys(self):
        mock_client = MagicMock()
        mock_client.keys.return_value = []
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(namespace="ns")
            result = rc.clear_namespace()
            assert result == 0

    def test_clear_redis_error_fallback(self):
        mock_client = MagicMock()
        mock_client.keys.side_effect = Exception("fail")
        fallback = MagicMock()
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.clear_namespace()
            assert result == 0
            fallback.clear.assert_called_once()


# ---------------------------------------------------------------------------
# get_stats
# ---------------------------------------------------------------------------


class TestGetStats:
    def test_stats_fallback(self):
        fallback = MagicMock()
        fallback.stats = {"size": 10, "hits": 5}
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache(fallback_cache=fallback)
            stats = rc.get_stats()
            assert stats["backend"] == "memory"

    def test_stats_redis(self):
        mock_client = MagicMock()
        mock_client.info.side_effect = [
            {"keyspace_hits": 100, "keyspace_misses": 20},
            {"used_memory_human": "5M"},
        ]
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache()
            stats = rc.get_stats()
            assert stats["backend"] == "redis"
            assert stats["hits"] == 100
            assert stats["connected"] is True

    def test_stats_redis_error(self):
        mock_client = MagicMock()
        mock_client.info.side_effect = Exception("fail")
        fallback = MagicMock()
        fallback.stats = {"size": 0}
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(fallback_cache=fallback)
            stats = rc.get_stats()
            assert stats["backend"] == "redis"
            assert "error" in stats


# ---------------------------------------------------------------------------
# mget
# ---------------------------------------------------------------------------


class TestMget:
    def test_mget_fallback(self):
        fallback = MagicMock()
        fallback.get.side_effect = lambda k, *a: {"a": 1, "b": 2}.get(k)
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.mget(["a", "b", "c"])
            assert "a" in result
            assert "c" not in result

    def test_mget_redis(self):
        mock_client = MagicMock()
        mock_client.mget.return_value = [
            json.dumps({"val": 1}).encode(),
            None,
            json.dumps("hello").encode(),
        ]
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(namespace="ns")
            result = rc.mget(["a", "b", "c"])
            assert result["a"] == {"val": 1}
            assert "b" not in result
            assert result["c"] == "hello"

    def test_mget_redis_error_fallback(self):
        mock_client = MagicMock()
        mock_client.mget.side_effect = Exception("fail")
        fallback = MagicMock()
        fallback.get.return_value = None
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.mget(["a"])
            assert isinstance(result, dict)


# ---------------------------------------------------------------------------
# mset
# ---------------------------------------------------------------------------


class TestMset:
    def test_mset_fallback(self):
        fallback = MagicMock()
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.mset({"a": 1, "b": 2}, ttl=60)
            assert result is True
            assert fallback.set.call_count == 2

    def test_mset_redis(self):
        mock_client = MagicMock()
        mock_pipe = MagicMock()
        mock_client.pipeline.return_value = mock_pipe
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(namespace="ns", default_ttl=300)
            result = rc.mset({"a": 1, "b": 2})
            assert result is True
            mock_pipe.execute.assert_called_once()

    def test_mset_redis_error_fallback(self):
        mock_client = MagicMock()
        mock_pipe = MagicMock()
        mock_pipe.execute.side_effect = Exception("fail")
        mock_client.pipeline.return_value = mock_pipe
        fallback = MagicMock()
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.mset({"a": 1})
            assert result is False
            fallback.set.assert_called_once()


# ---------------------------------------------------------------------------
# delete — redis path
# ---------------------------------------------------------------------------


class TestDeleteRedis:
    def test_delete_redis_success(self):
        mock_client = MagicMock()
        mock_client.delete.return_value = 1
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(namespace="ns")
            assert rc.delete("key") is True

    def test_delete_redis_error_fallback(self):
        mock_client = MagicMock()
        mock_client.delete.side_effect = Exception("fail")
        fallback = MagicMock()
        fallback.delete.return_value = True
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(fallback_cache=fallback)
            assert rc.delete("key") is True


# ---------------------------------------------------------------------------
# redis_cached decorator
# ---------------------------------------------------------------------------


class TestRedisCachedDecorator:
    def test_decorator_caches_result(self):
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            call_count = 0

            @redis_cached(ttl=60, namespace="test")
            def my_func(x):
                nonlocal call_count
                call_count += 1
                return x * 2

            result1 = my_func(5)
            result2 = my_func(5)
            assert result1 == 10
            assert result2 == 10
            assert call_count == 1  # cached on second call

    def test_decorator_with_custom_key_builder(self):
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):

            @redis_cached(ttl=60, namespace="test", key_builder=lambda x: f"custom:{x}")
            def my_func(x):
                return x + 1

            result = my_func(5)
            assert result == 6

    def test_decorator_invalidate(self):
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):

            @redis_cached(ttl=60, namespace="test", key_builder=lambda x: f"k:{x}")
            def my_func(x):
                return x * 3

            my_func(2)
            my_func.invalidate(2)
            # After invalidation, next call should re-execute


# ---------------------------------------------------------------------------
# Convenience instances
# ---------------------------------------------------------------------------


class TestConvenienceInstances:
    def test_stock_cache_exists(self):
        assert stock_cache is not None
        assert stock_cache.namespace == "stocks"

    def test_analysis_cache_exists(self):
        assert analysis_cache is not None
        assert analysis_cache.namespace == "analysis"

    def test_user_cache_exists(self):
        assert user_cache is not None
        assert user_cache.namespace == "users"
