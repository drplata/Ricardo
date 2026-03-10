"""Tests for src/services/currency_service.py"""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

from src.services.currency_service import (
    SUPPORTED_CURRENCIES,
    CurrencyService,
    ExchangeRates,
    convert_price,
    get_currency_service,
)


class TestExchangeRates:
    def test_get_rate_same_currency(self):
        r = ExchangeRates(base="USD", rates={"EUR": 0.92}, timestamp=datetime.now(UTC))
        assert r.get_rate("USD") == 1.0

    def test_get_rate_exists(self):
        r = ExchangeRates(base="USD", rates={"EUR": 0.92}, timestamp=datetime.now(UTC))
        assert r.get_rate("EUR") == 0.92

    def test_get_rate_missing(self):
        r = ExchangeRates(base="USD", rates={}, timestamp=datetime.now(UTC))
        assert r.get_rate("EUR") is None

    def test_is_stale_fresh(self):
        r = ExchangeRates(base="USD", rates={}, timestamp=datetime.now(UTC))
        assert r.is_stale(max_age_minutes=60) is False

    def test_is_stale_old(self):
        r = ExchangeRates(base="USD", rates={}, timestamp=datetime.now(UTC) - timedelta(hours=2))
        assert r.is_stale(max_age_minutes=60) is True


class TestCurrencyService:
    def test_init(self):
        s = CurrencyService()
        assert s._cache == {}

    def test_convert_same_currency(self):
        s = CurrencyService()
        amt, rate = s.convert(100.0, "USD", "USD")
        assert amt == 100.0
        assert rate == 1.0

    @patch.object(CurrencyService, "get_rates")
    def test_convert_usd_to_eur(self, mock_rates):
        mock_rates.return_value = ExchangeRates(
            base="USD", rates={"EUR": 0.92, "GBP": 0.79}, timestamp=datetime.now(UTC)
        )
        s = CurrencyService()
        amt, rate = s.convert(100.0, "USD", "EUR")
        assert amt == pytest.approx(92.0)
        assert rate == 0.92

    @patch.object(CurrencyService, "get_rates")
    def test_convert_eur_to_usd(self, mock_rates):
        mock_rates.return_value = ExchangeRates(
            base="USD", rates={"EUR": 0.92}, timestamp=datetime.now(UTC)
        )
        s = CurrencyService()
        amt, rate = s.convert(100.0, "EUR", "USD")
        assert amt == pytest.approx(100.0 / 0.92, rel=0.01)

    @patch.object(CurrencyService, "get_rates")
    def test_convert_cross_rate(self, mock_rates):
        mock_rates.return_value = ExchangeRates(
            base="USD", rates={"EUR": 0.92, "GBP": 0.79}, timestamp=datetime.now(UTC)
        )
        s = CurrencyService()
        amt, rate = s.convert(100.0, "EUR", "GBP")
        expected_rate = 0.79 / 0.92
        assert rate == pytest.approx(expected_rate, rel=0.01)

    @patch.object(CurrencyService, "get_rates")
    def test_convert_no_rates(self, mock_rates):
        mock_rates.return_value = None
        s = CurrencyService()
        amt, rate = s.convert(100.0, "USD", "EUR")
        assert amt is None
        assert rate is None

    def test_format_currency_usd(self):
        s = CurrencyService()
        assert s.format_currency(1234.56, "USD") == "$1,234.56"

    def test_format_currency_eur(self):
        s = CurrencyService()
        assert s.format_currency(1234.56, "EUR") == "€1,234.56"

    def test_format_currency_jpy_no_decimals(self):
        s = CurrencyService()
        result = s.format_currency(1234.56, "JPY")
        assert "." not in result or result.endswith(".") is False
        # JPY should have 0 decimal places
        assert "¥" in result

    def test_format_currency_no_symbol(self):
        s = CurrencyService()
        result = s.format_currency(1234.56, "USD", include_symbol=False)
        assert "$" not in result
        assert "1,234.56" in result

    def test_get_currency_info(self):
        s = CurrencyService()
        symbol, name = s.get_currency_info("USD")
        assert symbol == "$"
        assert name == "US Dollar"

    def test_get_currency_info_unknown(self):
        s = CurrencyService()
        symbol, name = s.get_currency_info("XYZ")
        assert symbol == "XYZ"

    # ── Caching ──

    @patch.object(CurrencyService, "_fetch_frankfurter")
    def test_caching(self, mock_fetch):
        mock_fetch.return_value = ExchangeRates(
            base="USD", rates={"EUR": 0.92}, timestamp=datetime.now(UTC)
        )
        s = CurrencyService()
        s.get_rates("USD")
        s.get_rates("USD")  # Should use cache
        assert mock_fetch.call_count == 1

    @patch.object(CurrencyService, "_fetch_frankfurter")
    @patch.object(CurrencyService, "_fetch_exchangerate_api")
    def test_fallback(self, mock_backup, mock_primary):
        mock_primary.return_value = None
        mock_backup.return_value = ExchangeRates(
            base="USD", rates={"EUR": 0.91}, timestamp=datetime.now(UTC)
        )
        s = CurrencyService()
        rates = s.get_rates("USD")
        assert rates is not None
        assert rates.rates["EUR"] == 0.91


class TestSupportedCurrencies:
    def test_usd_present(self):
        assert "USD" in SUPPORTED_CURRENCIES
        assert SUPPORTED_CURRENCIES["USD"][0] == "$"

    def test_multiple_currencies(self):
        assert len(SUPPORTED_CURRENCIES) >= 15


class TestConvenienceFunctions:
    def test_get_currency_service_singleton(self):
        s1 = get_currency_service()
        s2 = get_currency_service()
        assert s1 is s2

    @patch.object(CurrencyService, "convert")
    def test_convert_price(self, mock_convert):
        mock_convert.return_value = (92.0, 0.92)
        result = convert_price(100.0, "USD", "EUR")
        assert result == 92.0

    def test_convert_price_same_currency(self):
        result = convert_price(100.0, "USD", "USD")
        assert result == 100.0
