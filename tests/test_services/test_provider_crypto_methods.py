"""
Tests for Polygon and Tiingo crypto-specific methods (Phase I.3)

These test the new crypto methods added to each client.
All API calls are mocked — no real network requests.
"""

from unittest.mock import patch

import pytest

from src.services.polygon_client import PolygonClient
from src.services.tiingo_client import TiingoClient

# =============================================================================
# Polygon crypto methods
# =============================================================================


class TestPolygonCryptoSnapshot:
    """Test PolygonClient.get_crypto_snapshot."""

    def test_returns_ticker_data(self):
        client = PolygonClient(api_key="test_key")
        mock_response = {
            "status": "OK",
            "ticker": {
                "day": {"c": 95000, "o": 93000, "h": 96000, "l": 92000, "v": 50000},
                "prevDay": {"c": 93000},
                "todaysChange": 2000,
                "todaysChangePerc": 2.15,
                "lastTrade": {"p": 95000, "s": 0.1},
            },
        }
        with patch.object(client, "_get", return_value=mock_response):
            result = client.get_crypto_snapshot("X:BTCUSD")
            assert result is not None
            assert result["day"]["c"] == 95000

    def test_returns_none_on_failure(self):
        client = PolygonClient(api_key="test_key")
        with patch.object(client, "_get", return_value=None):
            result = client.get_crypto_snapshot("X:BTCUSD")
            assert result is None


class TestPolygonCryptoQuote:
    """Test PolygonClient.get_crypto_quote."""

    def test_returns_normalised_quote(self):
        client = PolygonClient(api_key="test_key")
        mock_snapshot = {
            "day": {"c": 95000, "o": 93000, "h": 96000, "l": 92000, "v": 50000, "vw": 94500},
            "prevDay": {"c": 93000},
            "todaysChange": 2000,
            "todaysChangePerc": 2.15,
            "lastTrade": {"p": 95000},
        }
        with patch.object(client, "get_crypto_snapshot", return_value=mock_snapshot):
            result = client.get_crypto_quote("X:BTCUSD")
            assert result["price"] == 95000
            assert result["change"] == 2000
            assert result["change_percent"] == 2.15
            assert result["source"] == "polygon"

    def test_raises_when_no_snapshot(self):
        client = PolygonClient(api_key="test_key")
        with patch.object(client, "get_crypto_snapshot", return_value=None):
            with pytest.raises(ValueError, match="No crypto quote"):
                client.get_crypto_quote("X:BTCUSD")


class TestPolygonCryptoPriceHistory:
    """Test PolygonClient.get_crypto_price_history."""

    def test_returns_ohlcv_data(self):
        client = PolygonClient(api_key="test_key")
        mock_response = {
            "resultsCount": 3,
            "results": [
                {"c": 90000, "o": 89000, "h": 91000, "l": 88000, "v": 1000, "t": 1704067200000},
                {"c": 91000, "o": 90000, "h": 92000, "l": 89500, "v": 1100, "t": 1704153600000},
                {"c": 92000, "o": 91000, "h": 93000, "l": 90000, "v": 1200, "t": 1704240000000},
            ],
        }
        with patch.object(client, "_get", return_value=mock_response):
            result = client.get_crypto_price_history("X:BTCUSD", period="1mo", interval="1d")
            assert result["ticker"] == "X:BTCUSD"
            assert len(result["prices"]) == 3
            assert result["prices"][0] == 90000
            assert len(result["dates"]) == 3
            assert len(result["volumes"]) == 3

    def test_raises_on_empty_results(self):
        client = PolygonClient(api_key="test_key")
        with patch.object(client, "_get", return_value={"resultsCount": 0}):
            with pytest.raises(ValueError, match="No crypto history"):
                client.get_crypto_price_history("X:BTCUSD")


# =============================================================================
# Tiingo crypto methods
# =============================================================================


class TestTiingoCryptoPrices:
    """Test TiingoClient.get_crypto_prices."""

    def test_returns_price_data(self):
        client = TiingoClient(api_token="test_token")
        mock_response = [
            {
                "ticker": "btcusd",
                "priceData": [
                    {
                        "close": 95000,
                        "open": 93000,
                        "high": 96000,
                        "low": 92000,
                        "volume": 50000,
                        "volumeNotional": 4750000000,
                        "lastPrice": 95000,
                    }
                ],
            }
        ]
        with patch.object(client, "_get", return_value=mock_response):
            result = client.get_crypto_prices("btcusd")
            assert result is not None
            assert result["lastPrice"] == 95000

    def test_returns_none_on_empty(self):
        client = TiingoClient(api_token="test_token")
        with patch.object(client, "_get", return_value=[]):
            result = client.get_crypto_prices("btcusd")
            assert result is None


class TestTiingoCryptoQuote:
    """Test TiingoClient.get_crypto_quote."""

    def test_returns_normalised_quote(self):
        client = TiingoClient(api_token="test_token")
        mock_prices = {
            "lastPrice": 95000,
            "close": 95000,
            "open": 93000,
            "high": 96000,
            "low": 92000,
            "volume": 50000,
            "volumeNotional": 4750000000,
        }
        with patch.object(client, "get_crypto_prices", return_value=mock_prices):
            result = client.get_crypto_quote("btcusd")
            assert result["price"] == 95000
            assert result["source"] == "tiingo"

    def test_raises_when_no_data(self):
        client = TiingoClient(api_token="test_token")
        with patch.object(client, "get_crypto_prices", return_value=None):
            with pytest.raises(ValueError, match="No crypto quote"):
                client.get_crypto_quote("btcusd")


class TestTiingoCryptoPriceHistory:
    """Test TiingoClient.get_crypto_price_history."""

    def test_returns_historical_data(self):
        client = TiingoClient(api_token="test_token")
        mock_response = [
            {
                "ticker": "btcusd",
                "priceData": [
                    {
                        "close": 90000,
                        "open": 89000,
                        "high": 91000,
                        "low": 88000,
                        "volume": 1000,
                        "date": "2026-01-01",
                    },
                    {
                        "close": 91000,
                        "open": 90000,
                        "high": 92000,
                        "low": 89500,
                        "volume": 1100,
                        "date": "2026-01-02",
                    },
                ],
            }
        ]
        with patch.object(client, "_get", return_value=mock_response):
            result = client.get_crypto_price_history("btcusd", period="1mo", interval="1d")
            assert result["ticker"] == "btcusd"
            assert len(result["prices"]) == 2
            assert result["prices"][0] == 90000

    def test_raises_on_empty(self):
        client = TiingoClient(api_token="test_token")
        with patch.object(client, "_get", return_value=None):
            with pytest.raises(ValueError, match="No crypto history"):
                client.get_crypto_price_history("btcusd")
