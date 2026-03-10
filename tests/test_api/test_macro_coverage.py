"""Tests for src/api/routes/macro.py — TTLCache integration and serialisation.

Covers: TTLCache.make_key (replaces old _cache_key), cache get/set,
_serialise_dashboard, module-level cache instance.

Updated to use centralized TTLCache API (Phase B refactor removed the
old _cache / _cache_lock / _get_cached / _set_cache / _CACHE_TTL /
_CACHE_MAX_SIZE private helpers).
"""

from src.api.routes.macro import (
    _cache,
    _serialise_dashboard,
)
from src.core.memory_cache import TTLCache

# ============================================================================
# Module-level cache instance
# ============================================================================


class TestModuleCache:
    def test_cache_is_ttl_cache_instance(self):
        assert isinstance(_cache, TTLCache)

    def test_cache_default_ttl(self):
        assert _cache._default_ttl == 300

    def test_cache_max_size(self):
        assert _cache._max_size == 256


# ============================================================================
# TTLCache.make_key (replaces old _cache_key)
# ============================================================================


class TestCacheKey:
    def test_simple_key(self):
        assert TTLCache.make_key("dashboard") == "dashboard"

    def test_with_kwargs(self):
        result = TTLCache.make_key("macro", series_id="DFF", limit=100)
        assert "macro" in result
        assert "limit=100" in result
        assert "series_id=DFF" in result

    def test_kwargs_sorted(self):
        r1 = TTLCache.make_key("test", a="1", b="2")
        r2 = TTLCache.make_key("test", b="2", a="1")
        assert r1 == r2

    def test_no_kwargs(self):
        assert TTLCache.make_key("endpoint") == "endpoint"


# ============================================================================
# Cache operations via TTLCache
# ============================================================================


class TestCacheOperations:
    def setup_method(self):
        _cache.clear()

    def test_get_returns_none_on_miss(self):
        assert _cache.get("nonexistent") is None

    def test_set_and_get(self):
        _cache.set("key1", {"data": "hello"})
        result = _cache.get("key1")
        assert result == {"data": "hello"}

    def test_invalidate(self):
        _cache.set("k", "v")
        assert _cache.invalidate("k") is True
        assert _cache.get("k") is None

    def teardown_method(self):
        _cache.clear()


# ============================================================================
# _serialise_dashboard
# ============================================================================


class TestSerialiseDashboard:
    def test_empty_dashboard(self):
        result = _serialise_dashboard({})
        assert "recession_probability" in result
        assert result["recession_probability"] == 0
        assert result["signals"] == []
        assert result["indicators"] == {}
        assert "last_updated" in result

    def test_with_indicators(self):
        dashboard = {
            "recession_probability": 0.25,
            "signals": ["yield_curve_inverted"],
            "indicators": {
                "DFF": {
                    "name": "Fed Funds Rate",
                    "current": 5.33,
                    "prev_month": 5.25,
                    "prev_year": 4.5,
                    "percentile": 0.85,
                }
            },
        }
        result = _serialise_dashboard(dashboard)
        assert result["recession_probability"] == 0.25
        assert result["signals"] == ["yield_curve_inverted"]
        assert "DFF" in result["indicators"]
        ind = result["indicators"]["DFF"]
        assert ind["name"] == "Fed Funds Rate"
        assert ind["current"] == 5.33
        assert ind["value"] == 5.33
        assert "date" in ind

    def test_nan_values_become_none(self):
        dashboard = {
            "indicators": {"TEST": {"name": "Test", "current": float("nan"), "prev_month": None}}
        }
        result = _serialise_dashboard(dashboard)
        assert result["indicators"]["TEST"]["current"] is None

    def test_inf_values_become_none(self):
        dashboard = {
            "indicators": {
                "TEST": {"name": "Test", "current": float("inf"), "prev_month": float("-inf")}
            }
        }
        result = _serialise_dashboard(dashboard)
        assert result["indicators"]["TEST"]["current"] is None
        assert result["indicators"]["TEST"]["prev_month"] is None

    def test_non_numeric_values_become_none(self):
        dashboard = {"indicators": {"TEST": {"name": "Test", "current": "not_a_number"}}}
        result = _serialise_dashboard(dashboard)
        assert result["indicators"]["TEST"]["current"] is None

    def test_value_alias_defaults_to_zero(self):
        dashboard = {"indicators": {"X": {"name": "X"}}}
        result = _serialise_dashboard(dashboard)
        assert result["indicators"]["X"]["value"] == 0

    def test_none_current_gives_zero_value(self):
        dashboard = {"indicators": {"X": {"name": "X", "current": None}}}
        result = _serialise_dashboard(dashboard)
        assert result["indicators"]["X"]["value"] == 0

    def teardown_method(self):
        _cache.clear()
