"""
Tests for DataProviderRouter crypto call paths (Phase I.3)

Covers:
- Ticker translation in _call_provider, _call_price_history, _call_quote
- Polygon and Tiingo crypto method dispatch
- asset_class propagation through get_fundamentals / get_quote / get_price_history
"""

from unittest.mock import MagicMock, patch

import pytest

from src.services.data_provider_router import DataProviderRouter


@pytest.fixture
def router():
    """Fresh router with all circuits closed."""
    return DataProviderRouter()


class TestCallProviderCrypto:
    """Test _call_provider with asset_class='crypto'."""

    def test_polygon_crypto_uses_crypto_quote(self, router):
        """Polygon should use get_crypto_quote for crypto."""
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_crypto_quote.return_value = {
            "ticker": "X:BTCUSD",
            "price": 95000.0,
            "volume": 30000000000,
        }

        with patch(
            "src.services.polygon_client.get_polygon_client",
            return_value=mock_client,
        ):
            result = router._call_provider("polygon", "BTC", asset_class="crypto")
            mock_client.get_crypto_quote.assert_called_once_with("X:BTCUSD")
            assert result["price"] == 95000.0
            assert result["current_price"] == 95000.0

    def test_tiingo_crypto_uses_crypto_quote(self, router):
        """Tiingo should use get_crypto_quote for crypto."""
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_crypto_quote.return_value = {
            "ticker": "btcusd",
            "price": 95000.0,
        }

        with patch(
            "src.services.tiingo_client.get_tiingo_client",
            return_value=mock_client,
        ):
            result = router._call_provider("tiingo", "BTC", asset_class="crypto")
            mock_client.get_crypto_quote.assert_called_once_with("btcusd")
            assert result["price"] == 95000.0

    def test_yfinance_crypto_uses_btc_usd_format(self, router):
        """yfinance should receive BTC-USD format for crypto."""
        mock_info = {
            "regularMarketPrice": 95000.0,
            "shortName": "Bitcoin USD",
            "marketCap": 1870000000000,
            "volume": 30000000000,
        }
        mock_ticker = MagicMock()
        mock_ticker.info = mock_info

        with patch("yfinance.Ticker", return_value=mock_ticker) as mock_yf:
            result = router._call_provider("yfinance", "BTC", asset_class="crypto")
            mock_yf.assert_called_once_with("BTC-USD")
            assert result["price"] == 95000.0
            assert result["current_price"] == 95000.0

    def test_equity_not_translated(self, router):
        """Equity tickers should NOT be translated."""
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_stock_fundamentals.return_value = {"ticker": "AAPL", "current_price": 200}

        with patch(
            "src.services.polygon_client.get_polygon_client",
            return_value=mock_client,
        ):
            router._call_provider("polygon", "AAPL", asset_class="equity")
            mock_client.get_stock_fundamentals.assert_called_once_with("AAPL")


class TestCallPriceHistoryCrypto:
    """Test _call_price_history with crypto tickers."""

    def test_polygon_crypto_price_history(self, router):
        """Polygon should use get_crypto_price_history for crypto."""
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_crypto_price_history.return_value = {
            "ticker": "X:BTCUSD",
            "prices": [90000, 91000, 92000],
            "dates": ["2026-01-01", "2026-01-02", "2026-01-03"],
        }

        with patch(
            "src.services.polygon_client.get_polygon_client",
            return_value=mock_client,
        ):
            result = router._call_price_history("polygon", "BTC", "1mo", "1d", asset_class="crypto")
            mock_client.get_crypto_price_history.assert_called_once_with(
                "X:BTCUSD", period="1mo", interval="1d"
            )
            assert len(result["prices"]) == 3

    def test_tiingo_crypto_price_history(self, router):
        """Tiingo should use get_crypto_price_history for crypto."""
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_crypto_price_history.return_value = {
            "ticker": "btcusd",
            "prices": [90000, 91000],
        }

        with patch(
            "src.services.tiingo_client.get_tiingo_client",
            return_value=mock_client,
        ):
            result = router._call_price_history("tiingo", "BTC", "1y", "1d", asset_class="crypto")
            mock_client.get_crypto_price_history.assert_called_once_with(
                "btcusd", period="1y", interval="1d"
            )
            assert result is not None

    def test_yfinance_crypto_price_history(self, router):
        """yfinance should receive BTC-USD for crypto price history."""
        import pandas as pd

        mock_hist = pd.DataFrame(
            {"Close": [90000, 91000], "Volume": [1000, 2000]},
            index=pd.to_datetime(["2026-01-01", "2026-01-02"]),
        )
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = mock_hist

        with patch("yfinance.Ticker", return_value=mock_ticker) as mock_yf:
            result = router._call_price_history(
                "yfinance", "BTC", "1mo", "1d", asset_class="crypto"
            )
            mock_yf.assert_called_once_with("BTC-USD")
            assert result["ticker"] == "BTC"


class TestCallQuoteCrypto:
    """Test _call_quote with crypto tickers."""

    def test_polygon_crypto_quote(self, router):
        """Polygon should use get_crypto_quote for crypto quotes."""
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_crypto_quote.return_value = {
            "ticker": "X:ETHUSD",
            "price": 3500.0,
        }

        with patch(
            "src.services.polygon_client.get_polygon_client",
            return_value=mock_client,
        ):
            result = router._call_quote("polygon", "ETH", asset_class="crypto")
            mock_client.get_crypto_quote.assert_called_once_with("X:ETHUSD")
            assert result["price"] == 3500.0

    def test_tiingo_crypto_quote(self, router):
        """Tiingo should use get_crypto_quote for crypto."""
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_crypto_quote.return_value = {
            "ticker": "ethusd",
            "price": 3500.0,
        }

        with patch(
            "src.services.tiingo_client.get_tiingo_client",
            return_value=mock_client,
        ):
            result = router._call_quote("tiingo", "ETH", asset_class="crypto")
            mock_client.get_crypto_quote.assert_called_once_with("ethusd")
            assert result["price"] == 3500.0


class TestGetFundamentalsCryptoIntegration:
    """Test get_fundamentals end-to-end with crypto."""

    def test_get_fundamentals_crypto_routes_correctly(self, router):
        """get_fundamentals with asset_class=crypto should use crypto call path."""
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_crypto_quote.return_value = {
            "ticker": "X:SOLUSD",
            "price": 175.0,
            "current_price": 175.0,
            "volume": 3500000000,
            "name": "SOL",
            "company_name": "SOL",
        }

        with patch(
            "src.services.polygon_client.get_polygon_client",
            return_value=mock_client,
        ):
            result = router.get_fundamentals("SOL", asset_class="crypto")
            assert result.get("price") == 175.0 or result.get("current_price") == 175.0
            assert result.get("_provider") == "polygon"


class TestProviderOrderCrypto:
    """Test that crypto provider ordering skips FMP."""

    def test_crypto_skips_fmp(self, router):
        order = router._get_provider_order("crypto")
        assert "fmp" not in order
        assert order[0] == "polygon"

    def test_equity_includes_fmp_first(self, router):
        order = router._get_provider_order("equity")
        assert order[0] == "fmp"
