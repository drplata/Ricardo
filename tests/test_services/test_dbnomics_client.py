"""
Tests for DBnomics Client — Circuit breaker, TTL cache, series fetch, dashboard.

All external API calls are mocked; no real network traffic.
"""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from src.services.dbnomics_client import (
    REGION_INDICATORS,
    SERIES_CATALOGUE,
    CircuitBreaker,
    DBnomicsClient,
    DBnomicsSeries,
    TTLCache,
)

# ─── DBnomicsSeries dataclass ──────────────────────────────────────────────


class TestDBnomicsSeries:
    def test_full_id(self):
        spec = DBnomicsSeries(provider="ECB", dataset="FM", series="M.U2.EUR", name="test")
        assert spec.full_id == "ECB/FM/M.U2.EUR"

    def test_frozen(self):
        spec = DBnomicsSeries(provider="A", dataset="B", series="C", name="test")
        with pytest.raises(AttributeError):
            spec.provider = "X"  # type: ignore[misc]

    def test_defaults(self):
        spec = DBnomicsSeries(provider="A", dataset="B", series="C", name="test")
        assert spec.frequency == "M"
        assert spec.unit == "percent"


# ─── Circuit Breaker ───────────────────────────────────────────────────────


class TestCircuitBreaker:
    def test_starts_closed(self):
        cb = CircuitBreaker()
        assert cb.is_open is False

    def test_opens_after_threshold(self):
        cb = CircuitBreaker(failure_threshold=3)
        for _ in range(3):
            cb.record_failure()
        assert cb.is_open is True

    def test_stays_closed_below_threshold(self):
        cb = CircuitBreaker(failure_threshold=5)
        for _ in range(4):
            cb.record_failure()
        assert cb.is_open is False

    def test_success_resets_count(self):
        cb = CircuitBreaker(failure_threshold=3)
        cb.record_failure()
        cb.record_failure()
        cb.record_success()
        cb.record_failure()
        cb.record_failure()
        assert cb.is_open is False

    def test_resets_after_timeout(self):
        cb = CircuitBreaker(failure_threshold=2, reset_timeout=1)
        cb.record_failure()
        cb.record_failure()
        assert cb.is_open is True
        time.sleep(1.1)
        assert cb.is_open is False  # Half-open → reset


# ─── TTL Cache ─────────────────────────────────────────────────────────────


class TestTTLCache:
    def test_get_set(self):
        cache = TTLCache(default_ttl=60)
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_miss(self):
        cache = TTLCache()
        assert cache.get("nonexistent") is None

    def test_expiry(self):
        cache = TTLCache(default_ttl=1)
        cache.set("k", "v", ttl=0)
        time.sleep(0.05)
        assert cache.get("k") is None

    def test_custom_ttl(self):
        cache = TTLCache(default_ttl=1)
        cache.set("k", "v", ttl=600)
        assert cache.get("k") == "v"

    def test_max_size_eviction(self):
        cache = TTLCache(default_ttl=3600, max_size=4)
        for i in range(5):
            cache.set(f"k{i}", f"v{i}")
        # After eviction, the newest key should still be present
        assert cache.get("k4") == "v4"

    def test_expired_entries_evicted_first(self):
        cache = TTLCache(default_ttl=3600, max_size=3)
        cache.set("old", "val", ttl=0)
        time.sleep(0.05)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)  # triggers eviction — "old" is expired → removed first
        assert cache.get("c") == 3


# ─── DBnomicsClient ───────────────────────────────────────────────────────


class TestDBnomicsClient:
    """Tests for the main client — all HTTP calls mocked."""

    @pytest.fixture()
    def client(self):
        return DBnomicsClient(timeout=5, cache_ttl=60)

    def _make_response(self, periods, values, status_code=200):
        """Create a mock requests.Response with DBnomics JSON structure."""
        resp = MagicMock()
        resp.status_code = status_code
        resp.raise_for_status = MagicMock()
        resp.json.return_value = {
            "series": {
                "docs": [
                    {
                        "period": periods,
                        "value": values,
                    }
                ]
            }
        }
        resp.elapsed.total_seconds.return_value = 0.15
        return resp

    # ── get_series ──────────────────────────────────────────────────────

    def test_get_series_known_indicator(self, client):
        resp = self._make_response(["2025-01", "2025-02"], [3.5, 3.7])
        with patch.object(client._session, "get", return_value=resp):
            result = client.get_series("ECB_RATE")
        assert isinstance(result, pd.Series)
        assert len(result) == 2
        assert result.iloc[-1] == pytest.approx(3.7)

    def test_get_series_raw_id(self, client):
        resp = self._make_response(["2025-06"], [1.23])
        with patch.object(client._session, "get", return_value=resp):
            result = client.get_series("ECB/FM/M.U2.EUR.RT.MM")
        assert len(result) == 1

    def test_get_series_unknown_key(self, client):
        result = client.get_series("UNKNOWN_KEY")
        assert isinstance(result, pd.Series)
        assert result.empty

    def test_get_series_cache_hit(self, client):
        resp = self._make_response(["2025-01"], [5.0])
        with patch.object(client._session, "get", return_value=resp) as mock_get:
            client.get_series("ECB_RATE")
            client.get_series("ECB_RATE")  # second call should be cached
        assert mock_get.call_count == 1

    def test_get_series_circuit_breaker_open(self, client):
        # Force circuit open
        client._circuit._is_open = True
        client._circuit._last_failure = time.time()
        result = client.get_series("ECB_RATE")
        assert result.empty

    def test_get_series_api_error_records_failure(self, client):
        with patch.object(client._session, "get", side_effect=Exception("timeout")):
            result = client.get_series("ECB_RATE")
        assert result.empty
        assert client._circuit._failure_count == 1

    def test_get_series_empty_response(self, client):
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        resp.json.return_value = {"series": {"docs": []}}
        with patch.object(client._session, "get", return_value=resp):
            result = client.get_series("ECB_RATE")
        assert result.empty

    # ── get_multiple_series ─────────────────────────────────────────────

    def test_get_multiple_series(self, client):
        resp = self._make_response(["2025-01"], [3.5])
        with patch.object(client._session, "get", return_value=resp):
            df = client.get_multiple_series(["ECB_RATE", "EU_CPI"])
        assert isinstance(df, pd.DataFrame)

    # ── get_economic_dashboard ──────────────────────────────────────────

    def test_dashboard_eurozone(self, client):
        resp = self._make_response(
            [f"2024-{m:02d}" for m in range(1, 13)] + ["2025-01"],
            list(range(1, 14)),
        )
        with patch.object(client._session, "get", return_value=resp):
            result = client.get_economic_dashboard(region="eurozone")
        assert result["region"] == "eurozone"
        assert "indicators" in result
        assert "signals" in result

    def test_dashboard_unknown_region_falls_back(self, client):
        resp = self._make_response(["2025-01"], [1.0])
        with patch.object(client._session, "get", return_value=resp):
            result = client.get_economic_dashboard(region="mars")
        # Falls back to eurozone indicators
        assert result["region"] == "mars"

    # ── list_indicators ─────────────────────────────────────────────────

    def test_list_all_indicators(self, client):
        indicators = client.list_indicators()
        assert len(indicators) == len(SERIES_CATALOGUE)

    def test_list_regional_indicators(self, client):
        indicators = client.list_indicators(region="uk")
        assert len(indicators) == len(REGION_INDICATORS["uk"])

    # ── get_provider_status ─────────────────────────────────────────────

    def test_provider_status_healthy(self, client):
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        resp.elapsed.total_seconds.return_value = 0.12
        with patch.object(client._session, "get", return_value=resp):
            status = client.get_provider_status()
        assert status["status"] == "healthy"
        assert status["circuit_breaker"] == "closed"

    def test_provider_status_unhealthy(self, client):
        with patch.object(client._session, "get", side_effect=Exception("conn refused")):
            status = client.get_provider_status()
        assert status["status"] == "unhealthy"
        assert "conn refused" in status["error"]


# ─── Catalogue consistency ─────────────────────────────────────────────────


class TestCatalogue:
    def test_all_region_keys_exist_in_catalogue(self):
        for region, keys in REGION_INDICATORS.items():
            for key in keys:
                assert key in SERIES_CATALOGUE, (
                    f"{key} in region '{region}' not in SERIES_CATALOGUE"
                )

    def test_catalogue_has_full_ids(self):
        for key, spec in SERIES_CATALOGUE.items():
            assert "/" in spec.full_id
            assert len(spec.full_id.split("/")) == 3
