"""Coverage tests for src/api/routes/sec_edgar.py — cache helpers + constants."""

from src.api.routes.sec_edgar import _cache
from src.core.memory_cache import TTLCache


class TestConstants:
    def test_cache_default_ttl(self):
        assert _cache._default_ttl == 300

    def test_cache_max_size(self):
        assert _cache._max_size == 256


class TestCacheKey:
    def test_simple(self):
        key = TTLCache.make_key("sec", endpoint="filings", ticker="AAPL")
        assert "sec" in key
        assert "endpoint=filings" in key
        assert "ticker=AAPL" in key

    def test_with_kwargs(self):
        key = TTLCache.make_key(
            "sec", endpoint="filings", ticker="MSFT", count=10, filing_type="10-K"
        )
        assert "ticker=MSFT" in key
        assert "count=10" in key
        assert "filing_type=10-K" in key

    def test_kwargs_sorted(self):
        key1 = TTLCache.make_key("sec", a="1", b="2")
        key2 = TTLCache.make_key("sec", b="2", a="1")
        assert key1 == key2


class TestGetCached:
    def setup_method(self):
        _cache.clear()

    def teardown_method(self):
        _cache.clear()

    def test_miss(self):
        assert _cache.get("nonexistent") is None

    def test_hit(self):
        _cache.set("key1", {"data": 123})
        assert _cache.get("key1") == {"data": 123}

    def test_expired(self):
        import time

        _cache.set("old", {"stale": True}, ttl=1)
        time.sleep(1.1)
        result = _cache.get("old")
        assert result is None


class TestSetCache:
    def setup_method(self):
        _cache.clear()

    def teardown_method(self):
        _cache.clear()

    def test_basic_set(self):
        _cache.set("k1", "v1")
        assert _cache.get("k1") == "v1"
