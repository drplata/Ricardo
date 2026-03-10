"""Tests for src/api/routes/currency.py — currency conversion API.

Covers: get_exchange_rate (validation, same-currency, success, error),
        list_supported_currencies endpoint.
"""

from unittest.mock import MagicMock, patch

import pytest

# ============================================================================
# Exchange rate endpoint
# ============================================================================


class TestGetExchangeRate:
    @patch("src.api.routes.currency.get_currency_service")
    @patch(
        "src.api.routes.currency.SUPPORTED_CURRENCIES",
        {"USD": ("$", "US Dollar"), "EUR": ("€", "Euro"), "GBP": ("£", "British Pound")},
    )
    @pytest.mark.asyncio
    async def test_same_currency_returns_1(self, mock_svc):
        from src.api.routes.currency import get_exchange_rate

        result = await get_exchange_rate(from_currency="USD", to="USD")
        assert result == {"from": "USD", "to": "USD", "rate": 1.0}
        mock_svc.assert_not_called()

    @patch("src.api.routes.currency.get_currency_service")
    @patch(
        "src.api.routes.currency.SUPPORTED_CURRENCIES",
        {"USD": ("$", "US Dollar"), "EUR": ("€", "Euro")},
    )
    @pytest.mark.asyncio
    async def test_successful_conversion(self, mock_svc):
        from src.api.routes.currency import get_exchange_rate

        svc = MagicMock()
        svc.convert.return_value = (0.85, 0.85)
        mock_svc.return_value = svc

        result = await get_exchange_rate(from_currency="USD", to="EUR")
        assert result["from"] == "USD"
        assert result["to"] == "EUR"
        assert result["rate"] == 0.85

    @patch("src.api.routes.currency.SUPPORTED_CURRENCIES", {"USD": ("$", "US Dollar")})
    @pytest.mark.asyncio
    async def test_unsupported_from_currency(self):
        from fastapi import HTTPException

        from src.api.routes.currency import get_exchange_rate

        with pytest.raises(HTTPException) as exc_info:
            await get_exchange_rate(from_currency="XYZ", to="USD")
        assert exc_info.value.status_code == 400
        assert "XYZ" in str(exc_info.value.detail)

    @patch("src.api.routes.currency.SUPPORTED_CURRENCIES", {"USD": ("$", "US Dollar")})
    @pytest.mark.asyncio
    async def test_unsupported_to_currency(self):
        from fastapi import HTTPException

        from src.api.routes.currency import get_exchange_rate

        with pytest.raises(HTTPException) as exc_info:
            await get_exchange_rate(from_currency="USD", to="XYZ")
        assert exc_info.value.status_code == 400

    @patch("src.api.routes.currency.get_currency_service")
    @patch(
        "src.api.routes.currency.SUPPORTED_CURRENCIES",
        {"USD": ("$", "US Dollar"), "EUR": ("€", "Euro")},
    )
    @pytest.mark.asyncio
    async def test_service_returns_none_rate(self, mock_svc):
        from fastapi import HTTPException

        from src.api.routes.currency import get_exchange_rate

        svc = MagicMock()
        svc.convert.return_value = (None, None)
        mock_svc.return_value = svc

        with pytest.raises(HTTPException) as exc_info:
            await get_exchange_rate(from_currency="USD", to="EUR")
        assert exc_info.value.status_code == 502

    @patch("src.api.routes.currency.get_currency_service")
    @patch(
        "src.api.routes.currency.SUPPORTED_CURRENCIES",
        {"USD": ("$", "US Dollar"), "EUR": ("€", "Euro")},
    )
    @pytest.mark.asyncio
    async def test_case_normalization(self, mock_svc):
        from src.api.routes.currency import get_exchange_rate

        svc = MagicMock()
        svc.convert.return_value = (0.85, 0.85)
        mock_svc.return_value = svc

        result = await get_exchange_rate(from_currency="usd", to="eur")
        assert result["from"] == "USD"
        assert result["to"] == "EUR"


# ============================================================================
# Supported currencies endpoint
# ============================================================================


class TestListSupportedCurrencies:
    @patch(
        "src.api.routes.currency.SUPPORTED_CURRENCIES",
        {
            "USD": ("$", "US Dollar"),
            "EUR": ("€", "Euro"),
        },
    )
    @pytest.mark.asyncio
    async def test_returns_currency_list(self):
        from src.api.routes.currency import list_supported_currencies

        result = await list_supported_currencies()
        assert "currencies" in result
        assert len(result["currencies"]) == 2

    @patch(
        "src.api.routes.currency.SUPPORTED_CURRENCIES",
        {
            "USD": ("$", "US Dollar"),
        },
    )
    @pytest.mark.asyncio
    async def test_currency_structure(self):
        from src.api.routes.currency import list_supported_currencies

        result = await list_supported_currencies()
        currency = result["currencies"][0]
        assert currency["code"] == "USD"
        assert currency["symbol"] == "$"
        assert currency["name"] == "US Dollar"
