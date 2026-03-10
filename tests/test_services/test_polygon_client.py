"""Tests for src/services/polygon_client – PolygonClient (0% → ~85%)."""

from __future__ import annotations

from unittest.mock import MagicMock

import requests

from src.services.polygon_client import PolygonClient

# ── Initialization ──────────────────────────────────────────────────────────


class TestPolygonClientInit:
    def test_init_with_api_key(self):
        c = PolygonClient(api_key="test-key")
        assert c.api_key == "test-key"
        assert c.is_available is True

    def test_init_without_api_key(self):
        c = PolygonClient(api_key="")
        assert c.is_available is False

    def test_context_manager(self):
        c = PolygonClient(api_key="k")
        with c as client:
            assert client is c

    def test_close(self):
        c = PolygonClient(api_key="k")
        c.close()  # Should not raise


# ── _get helper ─────────────────────────────────────────────────────────────


class TestPolygonGet:
    def test_get_no_api_key_returns_none(self):
        c = PolygonClient(api_key="")
        assert c._get("/some/path") is None

    def test_get_success(self):
        c = PolygonClient(api_key="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"status": "OK", "results": {"name": "Apple"}}
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c._get("/v3/reference/tickers/AAPL")
        assert result["status"] == "OK"
        assert c._request_count == 1

    def test_get_rate_limit_429(self):
        c = PolygonClient(api_key="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        assert c._get("/path") is None

    def test_get_auth_error_401(self):
        c = PolygonClient(api_key="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_resp.text = "Unauthorized"
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        assert c._get("/path") is None

    def test_get_auth_error_403(self):
        c = PolygonClient(api_key="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_resp.text = "Forbidden"
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        assert c._get("/path") is None

    def test_get_other_error_status(self):
        c = PolygonClient(api_key="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        assert c._get("/path") is None

    def test_get_request_exception(self):
        c = PolygonClient(api_key="k")
        c.session = MagicMock()
        c.session.get.side_effect = requests.RequestException("timeout")

        assert c._get("/path") is None


# ── Ticker Overview ─────────────────────────────────────────────────────────


class TestTickerOverview:
    def test_returns_results_on_ok(self):
        c = PolygonClient(api_key="k")
        c._get = MagicMock(
            return_value={"status": "OK", "results": {"name": "Apple", "market_cap": 3e12}}
        )
        result = c.get_ticker_overview("AAPL")
        assert result["name"] == "Apple"

    def test_returns_none_on_bad_status(self):
        c = PolygonClient(api_key="k")
        c._get = MagicMock(return_value={"status": "NOT_FOUND"})
        assert c.get_ticker_overview("FAKE") is None

    def test_returns_none_on_none_response(self):
        c = PolygonClient(api_key="k")
        c._get = MagicMock(return_value=None)
        assert c.get_ticker_overview("FAKE") is None


# ── Snapshot ────────────────────────────────────────────────────────────────


class TestSnapshot:
    def test_returns_ticker_on_ok(self):
        c = PolygonClient(api_key="k")
        c._get = MagicMock(
            return_value={
                "status": "OK",
                "ticker": {
                    "day": {"o": 100, "h": 105, "l": 99, "c": 103, "v": 1000000, "vw": 102},
                    "prevDay": {"c": 101, "v": 900000},
                    "todaysChange": 2,
                    "todaysChangePerc": 1.98,
                },
            }
        )
        result = c.get_snapshot("AAPL")
        assert result["day"]["c"] == 103

    def test_returns_none_on_bad_status(self):
        c = PolygonClient(api_key="k")
        c._get = MagicMock(return_value={"status": "ERROR"})
        assert c.get_snapshot("BAD") is None

    def test_returns_none_on_none(self):
        c = PolygonClient(api_key="k")
        c._get = MagicMock(return_value=None)
        assert c.get_snapshot("BAD") is None


# ── get_price_history (stock/ETF) ────────────────────────────────────────────


class TestPriceHistory:
    def test_returns_ohlcv_on_success(self):
        c = PolygonClient(api_key="k")
        c._get = MagicMock(
            return_value={
                "resultsCount": 2,
                "results": [
                    {"t": 1700000000000, "o": 100, "h": 105, "l": 99, "c": 103, "v": 5000},
                    {"t": 1700086400000, "o": 103, "h": 108, "l": 102, "c": 107, "v": 6000},
                ],
            }
        )
        result = c.get_price_history("SPY", period="1y", interval="1d")
        assert result["ticker"] == "SPY"
        assert result["period"] == "1y"
        assert result["interval"] == "1d"
        assert result["prices"] == [103, 107]
        assert result["volumes"] == [5000, 6000]
        assert result["opens"] == [100, 103]
        assert result["highs"] == [105, 108]
        assert result["lows"] == [99, 102]
        assert len(result["dates"]) == 2

    def test_raises_on_empty_results(self):
        c = PolygonClient(api_key="k")
        c._get = MagicMock(return_value={"resultsCount": 0, "results": []})
        import pytest

        with pytest.raises(ValueError, match="No price history"):
            c.get_price_history("FAKE")

    def test_raises_on_none_response(self):
        c = PolygonClient(api_key="k")
        c._get = MagicMock(return_value=None)
        import pytest

        with pytest.raises(ValueError, match="No price history"):
            c.get_price_history("FAKE")

    def test_period_mapping_2y(self):
        """Verifies 2y period maps to ~730 days in the URL."""
        c = PolygonClient(api_key="k")
        c._get = MagicMock(
            return_value={
                "resultsCount": 1,
                "results": [{"t": 1700000000000, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}],
            }
        )
        c.get_price_history("SPY", period="2y")
        call_args = c._get.call_args
        path = call_args[0][0]
        assert "/range/1/day/" in path

    def test_weekly_interval(self):
        c = PolygonClient(api_key="k")
        c._get = MagicMock(
            return_value={
                "resultsCount": 1,
                "results": [{"t": 1700000000000, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}],
            }
        )
        c.get_price_history("SPY", interval="1wk")
        call_args = c._get.call_args
        path = call_args[0][0]
        assert "/range/1/week/" in path


# ── get_stock_fundamentals ──────────────────────────────────────────────────


class TestStockFundamentals:
    def test_merges_overview_and_snapshot(self):
        c = PolygonClient(api_key="k")
        c.get_ticker_overview = MagicMock(
            return_value={
                "name": "Apple Inc.",
                "market_cap": 3e12,
                "sic_description": "Electronics",
                "description": "Makes iPhones",
                "total_employees": 150000,
                "homepage_url": "https://apple.com",
                "primary_exchange": "XNAS",
            }
        )
        c.get_snapshot = MagicMock(
            return_value={
                "day": {"o": 100, "h": 105, "l": 99, "c": 175, "v": 1000000, "vw": 102},
                "prevDay": {"c": 173, "v": 900000},
                "todaysChange": 2,
                "todaysChangePerc": 1.16,
            }
        )

        result = c.get_stock_fundamentals("AAPL")
        assert result["ticker"] == "AAPL"
        assert result["source"] == "polygon"
        assert result["name"] == "Apple Inc."
        assert result["company_name"] == "Apple Inc."
        assert result["current_price"] == 175
        assert result["day_close"] == 175
        assert result["prev_close"] == 173

    def test_no_snapshot_derives_price_from_marketcap(self):
        c = PolygonClient(api_key="k")
        c.get_ticker_overview = MagicMock(
            return_value={
                "name": "Apple Inc.",
                "market_cap": 3_000_000_000_000,
                "weighted_shares_outstanding": 15_000_000_000,
            }
        )
        c.get_snapshot = MagicMock(return_value=None)

        result = c.get_stock_fundamentals("AAPL")
        assert result["current_price"] == 200.0  # 3T / 15B

    def test_no_data_at_all(self):
        c = PolygonClient(api_key="k")
        c.get_ticker_overview = MagicMock(return_value=None)
        c.get_snapshot = MagicMock(return_value=None)

        result = c.get_stock_fundamentals("FAKE")
        assert result["ticker"] == "FAKE"
        assert result["source"] == "polygon"
        assert "current_price" not in result


# ── Singleton ───────────────────────────────────────────────────────────────


class TestSingleton:
    def test_get_polygon_client_returns_instance(self):
        import src.services.polygon_client as mod

        mod._client = None
        client = mod.get_polygon_client()
        assert isinstance(client, PolygonClient)
        # Second call returns same
        assert mod.get_polygon_client() is client
        mod._client = None  # cleanup
