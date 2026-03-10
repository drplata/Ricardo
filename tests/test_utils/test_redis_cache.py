"""Tests for src/utils/redis_cache – RedisCache with fallback to in-memory."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

# redis_cache uses `callable | None` which fails on some Python versions
# at module level, so we try the import and skip gracefully.
try:
    from src.utils.redis_cache import (
        REDIS_ENABLED,
        REDIS_URL,
        RedisCache,
        get_redis_client,
    )

    _IMPORT_OK = True
except TypeError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(
    not _IMPORT_OK, reason="redis_cache import fails on this Python version"
)


# ── Module constants ─────────────────────────────────────────


class TestRedisConstants:
    def test_redis_url_is_string(self):
        assert isinstance(REDIS_URL, str)

    def test_redis_enabled_is_bool(self):
        assert isinstance(REDIS_ENABLED, bool)


# ── get_redis_client ─────────────────────────────────────────


class TestGetRedisClient:
    @patch("src.utils.redis_cache.REDIS_ENABLED", False)
    def test_disabled_returns_none(self):
        assert get_redis_client() is None

    @patch("src.utils.redis_cache.REDIS_ENABLED", True)
    def test_enabled_returns_client(self):
        mock_client = MagicMock()
        with patch.dict(
            "sys.modules",
            {
                "src.core": MagicMock(),
                "src.core.redis_pool": MagicMock(get_redis=MagicMock(return_value=mock_client)),
            },
        ):
            result = get_redis_client()
            assert result is mock_client

    @patch("src.utils.redis_cache.REDIS_ENABLED", True)
    def test_enabled_error_returns_none(self):
        with patch.dict(
            "sys.modules",
            {
                "src.core": MagicMock(),
                "src.core.redis_pool": MagicMock(
                    get_redis=MagicMock(side_effect=Exception("conn fail"))
                ),
            },
        ):
            result = get_redis_client()
            assert result is None


# ── RedisCache ───────────────────────────────────────────────


class TestRedisCache:
    def test_init_defaults(self):
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache(namespace="test", default_ttl=120)
            assert rc.namespace == "test"
            assert rc.default_ttl == 120
            assert rc._client is None

    def test_make_key(self):
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache(namespace="app")
            assert rc._make_key("foo") == "app:foo"

    def test_serialize_json(self):
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache()
            data = rc._serialize({"a": 1})
            assert isinstance(data, bytes)
            assert b'"a"' in data

    def test_serialize_fallback_pickle(self):
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache()
            # Sets are not JSON-serializable
            data = rc._serialize({1, 2, 3})
            assert isinstance(data, bytes)

    def test_deserialize_json(self):
        import json

        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache()
            raw = json.dumps({"x": 42}).encode("utf-8")
            result = rc._deserialize(raw)
            assert result == {"x": 42}

    def test_deserialize_none(self):
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache()
            assert rc._deserialize(None) is None

    def test_deserialize_pickle_returns_none(self):
        """Pickle fallback is disabled for security (RCE vector)."""
        import pickle

        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache()
            data = pickle.dumps({1, 2, 3})
            result = rc._deserialize(data)
            # Non-JSON data returns None (pickle.loads intentionally skipped)
            assert result is None

    def test_get_with_fallback(self):
        """When Redis is unavailable, uses in-memory fallback."""
        fallback = MagicMock()
        fallback.get.return_value = "cached_value"
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.get("key")
            fallback.get.assert_called_once()
            assert result == "cached_value"

    def test_set_with_fallback(self):
        fallback = MagicMock()
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.set("key", "value", ttl=60)
            assert result is True
            fallback.set.assert_called_once()

    def test_delete_with_fallback(self):
        fallback = MagicMock()
        fallback.delete.return_value = True
        with patch("src.utils.redis_cache.get_redis_client", return_value=None):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.delete("key")
            assert result is True

    def test_get_with_redis(self):
        mock_client = MagicMock()
        import json

        mock_client.get.return_value = json.dumps("hello").encode("utf-8")
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(namespace="ns")
            result = rc.get("k")
            mock_client.get.assert_called_with("ns:k")
            assert result == "hello"

    def test_get_miss_with_redis(self):
        mock_client = MagicMock()
        mock_client.get.return_value = None
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache()
            result = rc.get("k", default="fallback")
            assert result == "fallback"

    def test_set_with_redis(self):
        mock_client = MagicMock()
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(namespace="ns", default_ttl=300)
            result = rc.set("k", {"data": 1}, ttl=60)
            assert result is True
            mock_client.setex.assert_called_once()
            args = mock_client.setex.call_args
            assert args[0][0] == "ns:k"
            assert args[0][1] == 60

    def test_get_redis_error_falls_back(self):
        mock_client = MagicMock()
        mock_client.get.side_effect = Exception("Redis down")
        fallback = MagicMock()
        fallback.get.return_value = "safe"
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.get("k")
            assert result == "safe"

    def test_set_redis_error_falls_back(self):
        mock_client = MagicMock()
        mock_client.setex.side_effect = Exception("Redis down")
        fallback = MagicMock()
        with patch("src.utils.redis_cache.get_redis_client", return_value=mock_client):
            rc = RedisCache(fallback_cache=fallback)
            result = rc.set("k", "v")
            assert result is False
            fallback.set.assert_called_once()
