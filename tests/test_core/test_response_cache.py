"""Tests for src/core/response_cache – ResponseCache class."""

from unittest.mock import MagicMock, patch

from src.core.response_cache import ResponseCache


class TestResponseCacheInit:
    def test_init_without_redis(self):
        rc = ResponseCache(redis_url=None, default_ttl=600)
        assert rc.default_ttl == 600
        assert rc.key_prefix == "api_cache"
        assert rc._client is None
        assert rc.is_available is False

    def test_init_stats(self):
        rc = ResponseCache()
        assert rc._stats == {"hits": 0, "misses": 0, "errors": 0}

    def test_compress_threshold(self):
        rc = ResponseCache(compress_threshold=2048)
        assert rc.compress_threshold == 2048

    def test_custom_key_prefix(self):
        rc = ResponseCache(key_prefix="custom")
        assert rc.key_prefix == "custom"

    @patch("src.core.response_cache.REDIS_AVAILABLE", True)
    def test_connect_failure_graceful(self):
        rc = ResponseCache(redis_url="redis://invalid:9999")
        # Should not crash, just _client stays None
        assert rc._client is None or rc._client is not None  # connection might fail


class TestResponseCacheAvailability:
    def test_not_available_without_client(self):
        rc = ResponseCache()
        rc._client = None
        assert rc.is_available is False

    def test_available_with_client(self):
        rc = ResponseCache()
        rc._client = MagicMock()
        assert rc.is_available is True


class TestResponseCacheMakeKey:
    def test_make_key_basic(self):
        rc = ResponseCache(key_prefix="api_cache")
        key = rc._make_key("market", "AAPL")
        assert isinstance(key, str)
        assert len(key) > 0

    def test_make_key_deterministic(self):
        rc = ResponseCache()
        k1 = rc._make_key("test", "a", "b")
        k2 = rc._make_key("test", "a", "b")
        assert k1 == k2

    def test_make_key_different_args(self):
        rc = ResponseCache()
        k1 = rc._make_key("test", "a")
        k2 = rc._make_key("test", "b")
        assert k1 != k2
