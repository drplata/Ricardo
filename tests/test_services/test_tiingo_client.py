"""Tests for src/services/tiingo_client – TiingoClient (0% → ~85%)."""

from __future__ import annotations

from unittest.mock import MagicMock

import requests

from src.services.tiingo_client import TiingoClient

# ── Initialization ──────────────────────────────────────────────────────────


class TestTiingoClientInit:
    def test_init_with_token(self):
        c = TiingoClient(api_token="test-token")
        assert c.api_token == "test-token"
        assert c.is_available is True
        assert "Authorization" in c.session.headers

    def test_init_without_token(self):
        c = TiingoClient(api_token="")
        assert c.is_available is False

    def test_context_manager(self):
        c = TiingoClient(api_token="k")
        with c as client:
            assert client is c

    def test_close(self):
        c = TiingoClient(api_token="k")
        c.close()  # should not raise


# ── _get helper ─────────────────────────────────────────────────────────────


class TestTiingoGet:
    def test_no_token_returns_none(self):
        c = TiingoClient(api_token="")
        assert c._get("/some/path") is None

    def test_success_200(self):
        c = TiingoClient(api_token="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"ticker": "AAPL", "name": "Apple"}
        c.session = MagicMock()
        c.session.get.return_value = mock_resp

        result = c._get("/tiingo/daily/AAPL")
        assert result["ticker"] == "AAPL"
        assert c._request_count == 1

    def test_rate_limit_429(self):
        c = TiingoClient(api_token="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        c.session = MagicMock()
        c.session.get.return_value = mock_resp
        assert c._get("/path") is None

    def test_auth_error_401(self):
        c = TiingoClient(api_token="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_resp.text = "Unauthorized"
        c.session = MagicMock()
        c.session.get.return_value = mock_resp
        assert c._get("/path") is None

    def test_auth_error_403(self):
        c = TiingoClient(api_token="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_resp.text = "Forbidden"
        c.session = MagicMock()
        c.session.get.return_value = mock_resp
        assert c._get("/path") is None

    def test_not_found_404(self):
        c = TiingoClient(api_token="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        c.session = MagicMock()
        c.session.get.return_value = mock_resp
        assert c._get("/tiingo/daily/FAKE") is None

    def test_server_error_500(self):
        c = TiingoClient(api_token="k")
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        c.session = MagicMock()
        c.session.get.return_value = mock_resp
        assert c._get("/path") is None

    def test_request_exception(self):
        c = TiingoClient(api_token="k")
        c.session = MagicMock()
        c.session.get.side_effect = requests.RequestException("timeout")
        assert c._get("/path") is None


# ── Ticker metadata ────────────────────────────────────────────────────────


class TestTickerMeta:
    def test_returns_data_on_success(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value={"ticker": "AAPL", "name": "Apple Inc."})
        result = c.get_ticker_meta("AAPL")
        assert result["name"] == "Apple Inc."

    def test_returns_none_on_empty(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=None)
        assert c.get_ticker_meta("FAKE") is None

    def test_returns_none_on_non_dict(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=[])
        assert c.get_ticker_meta("FAKE") is None

    def test_returns_none_on_missing_ticker_key(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value={"name": "Apple"})
        assert c.get_ticker_meta("AAPL") is None


# ── EOD prices ──────────────────────────────────────────────────────────────


class TestEodPrices:
    def test_returns_first_entry(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(
            return_value=[
                {"close": 175.5, "open": 174.0, "volume": 50000000},
                {"close": 174.0, "open": 173.5, "volume": 45000000},
            ]
        )
        result = c.get_eod_prices("AAPL")
        assert result["close"] == 175.5

    def test_returns_none_on_empty_list(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=[])
        assert c.get_eod_prices("FAKE") is None

    def test_returns_none_on_none(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=None)
        assert c.get_eod_prices("FAKE") is None

    def test_returns_none_on_non_list(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value="error")
        assert c.get_eod_prices("FAKE") is None


# ── Daily fundamentals ─────────────────────────────────────────────────────


class TestDailyFundamentals:
    def test_returns_last_entry(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(
            return_value=[
                {"marketCap": 2.5e12, "peRatio": 28},
                {"marketCap": 2.6e12, "peRatio": 29},
            ]
        )
        result = c.get_daily_fundamentals("AAPL")
        assert result["marketCap"] == 2.6e12

    def test_returns_none_on_empty(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=[])
        assert c.get_daily_fundamentals("FAKE") is None

    def test_returns_none_on_none(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=None)
        assert c.get_daily_fundamentals("FAKE") is None


# ── Statements ──────────────────────────────────────────────────────────────


class TestStatements:
    def test_returns_list(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=[{"statementData": {}}])
        result = c.get_statements("AAPL")
        assert len(result) == 1

    def test_with_start_date(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=[{"statementData": {}}])
        result = c.get_statements("AAPL", start_date="2025-01-01")
        assert result is not None
        c._get.assert_called_once_with(
            "/tiingo/fundamentals/AAPL/statements", params={"startDate": "2025-01-01"}
        )

    def test_returns_none_on_none(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=None)
        assert c.get_statements("FAKE") is None

    def test_returns_none_on_non_list(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value="error")
        assert c.get_statements("FAKE") is None


# ── get_price_history (stock/ETF) ────────────────────────────────────────────


class TestPriceHistory:
    def test_returns_ohlcv_on_success(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(
            return_value=[
                {
                    "date": "2025-01-02T00:00:00+00:00",
                    "close": 175.5,
                    "adjClose": 175.0,
                    "open": 174.0,
                    "adjOpen": 173.5,
                    "high": 176.0,
                    "adjHigh": 175.5,
                    "low": 173.0,
                    "adjLow": 172.5,
                    "volume": 50000000,
                },
                {
                    "date": "2025-01-03T00:00:00+00:00",
                    "close": 177.0,
                    "adjClose": 176.5,
                    "open": 175.5,
                    "adjOpen": 175.0,
                    "high": 178.0,
                    "adjHigh": 177.5,
                    "low": 175.0,
                    "adjLow": 174.5,
                    "volume": 55000000,
                },
            ]
        )
        result = c.get_price_history("SPY", period="1y", interval="1d")
        assert result["ticker"] == "SPY"
        assert result["period"] == "1y"
        assert result["interval"] == "1d"
        # Should prefer adjClose over close
        assert result["prices"] == [175.0, 176.5]
        assert result["volumes"] == [50000000, 55000000]
        assert len(result["dates"]) == 2

    def test_raises_on_empty_list(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=[])
        import pytest

        with pytest.raises(ValueError, match="No price history"):
            c.get_price_history("FAKE")

    def test_raises_on_none_response(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(return_value=None)
        import pytest

        with pytest.raises(ValueError, match="No price history"):
            c.get_price_history("FAKE")

    def test_weekly_interval_uses_weekly_freq(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(
            return_value=[
                {
                    "date": "2025-01-06",
                    "close": 175.0,
                    "open": 174.0,
                    "high": 176.0,
                    "low": 173.0,
                    "volume": 100000000,
                }
            ]
        )
        c.get_price_history("SPY", interval="1wk")
        call_params = c._get.call_args[1].get(
            "params", c._get.call_args[0][1] if len(c._get.call_args[0]) > 1 else {}
        )
        # Check the resampleFreq parameter
        assert call_params.get("resampleFreq") == "weekly"

    def test_fallback_to_close_when_no_adjclose(self):
        c = TiingoClient(api_token="k")
        c._get = MagicMock(
            return_value=[
                {
                    "date": "2025-01-02",
                    "close": 175.5,
                    "open": 174.0,
                    "high": 176.0,
                    "low": 173.0,
                    "volume": 50000000,
                }
            ]
        )
        result = c.get_price_history("SPY")
        assert result["prices"] == [175.5]


# ── get_stock_fundamentals ──────────────────────────────────────────────────


class TestStockFundamentals:
    def test_full_merge(self):
        c = TiingoClient(api_token="k")
        c.get_ticker_meta = MagicMock(
            return_value={
                "ticker": "AAPL",
                "name": "Apple Inc.",
                "exchangeCode": "XNAS",
                "description": "Tech company",
            }
        )
        c.get_eod_prices = MagicMock(
            return_value={
                "close": 175.5,
                "open": 174.0,
                "high": 176.0,
                "low": 173.5,
                "volume": 50000000,
                "adjClose": 175.5,
                "adjOpen": 174.0,
                "adjHigh": 176.0,
                "adjLow": 173.5,
                "divCash": 0.24,
                "splitFactor": 1.0,
            }
        )
        c.get_daily_fundamentals = MagicMock(
            return_value={
                "marketCap": 2.8e12,
                "peRatio": 29,
                "pbRatio": 45,
                "enterpriseVal": 3e12,
                "trailingPEG1Y": 2.1,
            }
        )

        result = c.get_stock_fundamentals("AAPL")
        assert result["source"] == "tiingo"
        assert result["company_name"] == "Apple Inc."
        assert result["current_price"] == 175.5
        assert result["market_cap"] == 2.8e12
        assert result["peRatio"] == 29
        assert result["divCash"] == 0.24

    def test_no_data(self):
        c = TiingoClient(api_token="k")
        c.get_ticker_meta = MagicMock(return_value=None)
        c.get_eod_prices = MagicMock(return_value=None)
        c.get_daily_fundamentals = MagicMock(return_value=None)

        result = c.get_stock_fundamentals("FAKE")
        assert result["ticker"] == "FAKE"
        assert result["source"] == "tiingo"
        assert "current_price" not in result

    def test_daily_overrides_market_cap(self):
        c = TiingoClient(api_token="k")
        c.get_ticker_meta = MagicMock(return_value=None)
        c.get_eod_prices = MagicMock(return_value=None)
        c.get_daily_fundamentals = MagicMock(return_value={"marketCap": 5e12})

        result = c.get_stock_fundamentals("MSFT")
        assert result["market_cap"] == 5e12


# ── Singleton ───────────────────────────────────────────────────────────────


class TestSingleton:
    def test_get_tiingo_client_returns_instance(self):
        import src.services.tiingo_client as mod

        mod._client = None
        client = mod.get_tiingo_client()
        assert isinstance(client, TiingoClient)
        assert mod.get_tiingo_client() is client
        mod._client = None  # cleanup
