"""Tests for heatmap helpers and endpoint in src/api/routes/market_movers.py.

Covers:
    - _safe_float() unit tests
    - _build_heatmap() unit tests
    - Cache with per-entry TTL
    - GET /market-movers/heatmap endpoint tests
"""

from unittest.mock import patch

import pytest

from src.api.routes.market_movers import (
    _build_heatmap,
    _cache,
    _safe_float,
)

# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture(autouse=True)
def _clear_cache():
    """Ensure a clean in-memory cache for every test."""
    _cache.clear()
    yield
    _cache.clear()


def _make_app():
    """Create a minimal FastAPI app with auth + rate-limiter overrides."""
    from fastapi import FastAPI

    from src.api.dependencies import get_current_user
    from src.api.routes.market_movers import router

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: {"user_id": 1}
    return app


# ============================================================================
# _safe_float() unit tests
# ============================================================================


class TestSafeFloat:
    def test_normal_float(self):
        assert _safe_float(3.14) == 3.14

    def test_none_returns_default(self):
        assert _safe_float(None) == 0.0

    def test_string_abc_returns_default(self):
        assert _safe_float("abc") == 0.0

    def test_nan_returns_default(self):
        result = _safe_float(float("nan"))
        assert result == 0.0

    def test_inf_returns_default(self):
        assert _safe_float(float("inf")) == 0.0
        assert _safe_float(float("-inf")) == 0.0

    def test_custom_default_value(self):
        assert _safe_float(None, default=-1.0) == -1.0
        assert _safe_float("bad", default=99.9) == 99.9

    def test_integer_coercion(self):
        assert _safe_float(42) == 42.0

    def test_string_number(self):
        assert _safe_float("12.5") == 12.5


# ============================================================================
# _build_heatmap() unit tests
# ============================================================================


def _sample_constituents():
    """Two stocks in different sectors."""
    return [
        {"symbol": "AAPL", "name": "Apple Inc.", "sector": "Technology"},
        {"symbol": "XOM", "name": "Exxon Mobil", "sector": "Energy"},
        {"symbol": "MSFT", "name": "Microsoft", "sector": "Technology"},
    ]


def _sample_quotes():
    return [
        {
            "symbol": "AAPL",
            "marketCap": 3_000_000_000_000,
            "changesPercentage": 1.5,
            "price": 195.0,
            "change": 2.88,
        },
        {
            "symbol": "XOM",
            "marketCap": 450_000_000_000,
            "changesPercentage": -0.8,
            "price": 105.0,
            "change": -0.85,
        },
        {
            "symbol": "MSFT",
            "marketCap": 2_800_000_000_000,
            "changesPercentage": 0.5,
            "price": 415.0,
            "change": 2.05,
        },
    ]


class TestBuildHeatmap:
    def test_normal_input_multiple_sectors(self):
        result = _build_heatmap(_sample_constituents(), _sample_quotes(), "S&P 500")

        assert result["index"] == "S&P 500"
        assert result["sectorCount"] == 2
        assert result["stockCount"] == 3
        assert result["totalMarketCap"] > 0

        sector_names = [s["name"] for s in result["sectors"]]
        assert "Technology" in sector_names
        assert "Energy" in sector_names

    def test_empty_constituents_returns_empty(self):
        result = _build_heatmap([], _sample_quotes(), "Test")

        assert result["sectors"] == []
        assert result["stockCount"] == 0
        assert result["sectorCount"] == 0
        assert result["totalMarketCap"] == 0

    def test_empty_quotes_returns_empty_stocks(self):
        result = _build_heatmap(_sample_constituents(), [], "Test")

        assert result["sectors"] == []
        assert result["stockCount"] == 0

    def test_zero_market_cap_filtered_out(self):
        constituents = [{"symbol": "BAD", "name": "Bad Co", "sector": "Finance"}]
        quotes = [
            {
                "symbol": "BAD",
                "marketCap": 0,
                "changesPercentage": 5.0,
                "price": 1.0,
                "change": 0.05,
            }
        ]
        result = _build_heatmap(constituents, quotes, "Test")

        assert result["stockCount"] == 0
        assert result["sectors"] == []

    def test_weighted_average_calculation(self):
        """Two stocks in same sector: AAPL (cap 3T, +1.5%) and MSFT (cap 2.8T, +0.5%)."""
        constituents = [
            {"symbol": "AAPL", "name": "Apple", "sector": "Technology"},
            {"symbol": "MSFT", "name": "Microsoft", "sector": "Technology"},
        ]
        quotes = [
            {
                "symbol": "AAPL",
                "marketCap": 3_000_000_000_000,
                "changesPercentage": 1.5,
                "price": 195.0,
                "change": 2.88,
            },
            {
                "symbol": "MSFT",
                "marketCap": 2_800_000_000_000,
                "changesPercentage": 0.5,
                "price": 415.0,
                "change": 2.05,
            },
        ]
        result = _build_heatmap(constituents, quotes, "Test")

        tech_sector = result["sectors"][0]
        expected = round(
            (1.5 * 3_000_000_000_000 + 0.5 * 2_800_000_000_000)
            / (3_000_000_000_000 + 2_800_000_000_000),
            2,
        )
        assert tech_sector["changesPercentage"] == expected

    def test_sorting_sectors_by_market_cap_desc(self):
        result = _build_heatmap(_sample_constituents(), _sample_quotes(), "Test")

        assert result["sectors"][0]["name"] == "Technology"
        assert result["sectors"][1]["name"] == "Energy"

    def test_sorting_stocks_within_sector_by_market_cap_desc(self):
        result = _build_heatmap(_sample_constituents(), _sample_quotes(), "Test")

        tech_sector = next(s for s in result["sectors"] if s["name"] == "Technology")
        symbols = [st["symbol"] for st in tech_sector["stocks"]]
        assert symbols == ["AAPL", "MSFT"]

    def test_missing_sector_defaults_to_other(self):
        constituents = [{"symbol": "ZZZ", "name": "Mystery"}]
        quotes = [
            {
                "symbol": "ZZZ",
                "marketCap": 1_000_000,
                "changesPercentage": 0.1,
                "price": 10.0,
                "change": 0.01,
            }
        ]
        result = _build_heatmap(constituents, quotes, "Test")

        assert result["sectors"][0]["name"] == "Other"


# ============================================================================
# Cache with per-entry TTL
# ============================================================================


class TestCacheCustomTTL:
    def test_cache_hit_within_ttl(self):
        """Entry set with a long TTL should still be valid immediately."""
        _cache.set("heat_key", {"warm": True}, ttl=300)
        result = _cache.get("heat_key")
        assert result == {"warm": True}

    def test_cache_miss_after_short_ttl(self):
        """Entry set with 1s TTL should expire after sleep."""
        import time

        _cache.set("stale_key", {"old": True}, ttl=1)
        time.sleep(1.1)
        result = _cache.get("stale_key")
        assert result is None


# ============================================================================
# Heatmap endpoint tests
# ============================================================================


class TestHeatmapEndpoint:
    def _make_client(self):
        from fastapi.testclient import TestClient

        return TestClient(_make_app())

    @patch("src.api.routes.market_movers._fmp")
    def test_heatmap_returns_200_with_valid_structure(self, mock_fmp):
        mock_fmp.get_sp500_constituents.return_value = [
            {"symbol": "AAPL", "name": "Apple", "sector": "Technology"},
        ]
        mock_fmp.get_bulk_quotes.return_value = [
            {
                "symbol": "AAPL",
                "marketCap": 3_000_000_000_000,
                "changesPercentage": 1.5,
                "price": 195.0,
                "change": 2.88,
            },
        ]

        client = self._make_client()
        resp = client.get("/market-movers/heatmap")
        assert resp.status_code == 200

        data = resp.json()
        assert data["index"] == "S&P 500"
        assert "sectors" in data
        assert "totalMarketCap" in data
        assert "stockCount" in data
        assert "sectorCount" in data

    @patch("src.api.routes.market_movers._fmp")
    def test_invalid_index_returns_400(self, mock_fmp):
        client = self._make_client()
        resp = client.get("/market-movers/heatmap?index=russel2000")
        assert resp.status_code == 400
        assert "Invalid index" in resp.json()["detail"]

    @patch("src.api.routes.market_movers._load_constituents_from_db", return_value=[])
    @patch("src.api.routes.market_movers._fmp")
    def test_cache_hit_on_second_request(self, mock_fmp, _mock_db):
        mock_fmp.get_sp500_constituents.return_value = [
            {"symbol": "AAPL", "name": "Apple", "sector": "Tech"},
        ]
        mock_fmp.get_bulk_quotes.return_value = [
            {
                "symbol": "AAPL",
                "marketCap": 3_000_000_000_000,
                "changesPercentage": 1.0,
                "price": 195.0,
                "change": 1.93,
            },
        ]

        client = self._make_client()
        resp1 = client.get("/market-movers/heatmap?index=sp500")
        resp2 = client.get("/market-movers/heatmap?index=sp500")

        assert resp1.status_code == 200
        assert resp2.status_code == 200
        assert mock_fmp.get_sp500_constituents.call_count == 1

    @patch("src.api.routes.market_movers._fmp")
    def test_nasdaq_and_dowjones_parameters_work(self, mock_fmp):
        mock_fmp.get_nasdaq_constituents.return_value = [
            {"symbol": "GOOG", "name": "Alphabet", "sector": "Technology"},
        ]
        mock_fmp.get_dowjones_constituents.return_value = [
            {"symbol": "UNH", "name": "UnitedHealth", "sector": "Health Care"},
        ]
        mock_fmp.get_bulk_quotes.return_value = [
            {
                "symbol": "GOOG",
                "marketCap": 2_000_000_000_000,
                "changesPercentage": 0.3,
                "price": 175.0,
                "change": 0.52,
            },
        ]

        client = self._make_client()

        resp_nasdaq = client.get("/market-movers/heatmap?index=nasdaq")
        assert resp_nasdaq.status_code == 200
        assert resp_nasdaq.json()["index"] == "NASDAQ 100"

        # Clear cache so the dowjones request hits FMP
        _cache.clear()

        mock_fmp.get_bulk_quotes.return_value = [
            {
                "symbol": "UNH",
                "marketCap": 500_000_000_000,
                "changesPercentage": -0.2,
                "price": 530.0,
                "change": -1.06,
            },
        ]

        resp_dj = client.get("/market-movers/heatmap?index=dowjones")
        assert resp_dj.status_code == 200
        assert resp_dj.json()["index"] == "Dow Jones"

    @patch("src.api.routes.market_movers._load_constituents_from_db", return_value=[])
    @patch("src.api.routes.market_movers._fmp")
    def test_fmp_error_returns_500(self, mock_fmp, _mock_db):
        mock_fmp.get_sp500_constituents.side_effect = RuntimeError("FMP API down")

        client = self._make_client()
        resp = client.get("/market-movers/heatmap?index=sp500")
        assert resp.status_code == 500
        assert "Failed to build sector heatmap" in resp.json()["detail"]

    @patch("src.api.routes.market_movers._load_constituents_from_db", return_value=[])
    @patch("src.api.routes.market_movers._fmp")
    def test_empty_constituents_returns_graceful_empty(self, mock_fmp, _mock_db):
        """When FMP returns empty AND DB cache is empty, return 200 with empty heatmap."""
        mock_fmp.get_sp500_constituents.return_value = []

        client = self._make_client()
        resp = client.get("/market-movers/heatmap?index=sp500")
        assert resp.status_code == 200
        data = resp.json()
        assert data["index"] == "S&P 500"
        assert data["sectors"] == []
        assert data["stockCount"] == 0
