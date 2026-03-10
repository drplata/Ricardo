"""
Tests for CryptoTickerTranslator (src/services/crypto_ticker.py)

Covers:
- Forward translation: bare symbol → provider-specific format
- Reverse translation: provider format → bare symbol
- Normalisation of already-formatted tickers
"""

import pytest

from src.services.crypto_ticker import (
    CRYPTO_METADATA,
    from_provider,
    to_fmp,
    to_polygon,
    to_provider,
    to_tiingo,
    to_yfinance,
)


class TestForwardTranslation:
    """Test bare symbol → provider format."""

    def test_to_polygon(self):
        assert to_polygon("BTC") == "X:BTCUSD"
        assert to_polygon("ETH") == "X:ETHUSD"
        assert to_polygon("sol") == "X:SOLUSD"

    def test_to_tiingo(self):
        assert to_tiingo("BTC") == "btcusd"
        assert to_tiingo("ETH") == "ethusd"
        assert to_tiingo("SOL") == "solusd"

    def test_to_yfinance(self):
        assert to_yfinance("BTC") == "BTC-USD"
        assert to_yfinance("ETH") == "ETH-USD"
        assert to_yfinance("doge") == "DOGE-USD"

    def test_to_fmp(self):
        assert to_fmp("BTC") == "BTCUSD"
        assert to_fmp("ETH") == "ETHUSD"

    def test_to_provider_dispatch(self):
        assert to_provider("polygon", "BTC") == "X:BTCUSD"
        assert to_provider("tiingo", "BTC") == "btcusd"
        assert to_provider("yfinance", "BTC") == "BTC-USD"
        assert to_provider("fmp", "BTC") == "BTCUSD"

    def test_to_provider_unknown_raises(self):
        with pytest.raises(ValueError, match="Unknown provider"):
            to_provider("binance", "BTC")

    def test_custom_quote_currency(self):
        assert to_polygon("BTC", "EUR") == "X:BTCEUR"
        assert to_yfinance("ETH", "GBP") == "ETH-GBP"

    def test_already_formatted_input(self):
        """Passing an already-formatted ticker should still work."""
        assert to_polygon("BTC-USD") == "X:BTCUSD"
        assert to_tiingo("X:BTCUSD") == "btcusd"
        assert to_yfinance("BTCUSD") == "BTC-USD"


class TestReverseTranslation:
    """Test provider format → bare symbol."""

    def test_from_polygon(self):
        assert from_provider("X:BTCUSD") == "BTC"
        assert from_provider("X:ETHUSD") == "ETH"

    def test_from_tiingo(self):
        assert from_provider("btcusd") == "BTC"
        assert from_provider("ethusd") == "ETH"

    def test_from_yfinance(self):
        assert from_provider("BTC-USD") == "BTC"
        assert from_provider("ETH-USD") == "ETH"

    def test_from_fmp(self):
        assert from_provider("BTCUSD") == "BTC"

    def test_bare_symbol_passthrough(self):
        """A bare symbol should return itself uppercased."""
        assert from_provider("BTC") == "BTC"
        assert from_provider("eth") == "ETH"

    def test_unknown_symbol(self):
        """Unknown symbol returns uppercased input."""
        result = from_provider("XYZUSD")
        assert isinstance(result, str)


class TestCryptoMetadata:
    """Test that metadata covers major assets."""

    def test_major_assets_present(self):
        for sym in ("BTC", "ETH", "SOL", "LINK", "AVAX", "ADA", "DOT", "DOGE"):
            assert sym in CRYPTO_METADATA, f"{sym} missing from CRYPTO_METADATA"

    def test_metadata_fields(self):
        btc = CRYPTO_METADATA["BTC"]
        assert btc["name"] == "Bitcoin"
        assert btc["network"] == "bitcoin"
        assert btc["category"] == "layer_1"

    def test_defi_assets(self):
        for sym in ("UNI", "AAVE", "MKR", "CRV"):
            assert CRYPTO_METADATA[sym]["category"] == "defi"

    def test_l2_assets(self):
        for sym in ("ARB", "OP", "MATIC"):
            assert CRYPTO_METADATA[sym]["category"] == "layer_2"
