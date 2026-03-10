"""
Currency Conversion Service

Provides real-time currency conversion using free APIs.
Uses frankfurter.app (free, no API key required) as primary source.
Falls back to exchangerate-api.com as backup.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import requests

logger = logging.getLogger(__name__)

# Supported currencies with symbols and names
SUPPORTED_CURRENCIES = {
    "USD": ("$", "US Dollar"),
    "EUR": ("€", "Euro"),
    "GBP": ("£", "British Pound"),
    "JPY": ("¥", "Japanese Yen"),
    "CNY": ("¥", "Chinese Yuan"),
    "CHF": ("CHF", "Swiss Franc"),
    "CAD": ("C$", "Canadian Dollar"),
    "AUD": ("A$", "Australian Dollar"),
    "INR": ("₹", "Indian Rupee"),
    "MXN": ("MX$", "Mexican Peso"),
    "BRL": ("R$", "Brazilian Real"),
    "KRW": ("₩", "South Korean Won"),
    "SGD": ("S$", "Singapore Dollar"),
    "HKD": ("HK$", "Hong Kong Dollar"),
    "SEK": ("kr", "Swedish Krona"),
    "NOK": ("kr", "Norwegian Krone"),
    "NZD": ("NZ$", "New Zealand Dollar"),
    "ZAR": ("R", "South African Rand"),
}


@dataclass
class ExchangeRates:
    """Exchange rates data."""

    base: str
    rates: dict[str, float]
    timestamp: datetime

    def get_rate(self, target: str) -> float | None:
        """Get exchange rate for target currency."""
        if target == self.base:
            return 1.0
        return self.rates.get(target)

    def is_stale(self, max_age_minutes: int = 60) -> bool:
        """Check if rates are older than max_age_minutes."""
        age = datetime.now(UTC) - self.timestamp
        return age > timedelta(minutes=max_age_minutes)


class CurrencyService:
    """
    Currency conversion service with caching.

    Uses frankfurter.app as primary API (free, no key needed).
    Caches rates for 1 hour to minimize API calls.
    """

    # API endpoints
    FRANKFURTER_API = "https://api.frankfurter.app/latest"
    EXCHANGERATE_API = "https://open.er-api.com/v6/latest"

    def __init__(self):
        self._cache: dict[str, ExchangeRates] = {}
        self._last_fetch: datetime | None = None
        self._fetch_interval = timedelta(minutes=30)

    def get_rates(self, base: str = "USD") -> ExchangeRates | None:
        """
        Get exchange rates for a base currency.

        Args:
            base: Base currency code (default: USD)

        Returns:
            ExchangeRates object or None if fetch fails
        """
        base = base.upper()

        # Check cache
        if base in self._cache and not self._cache[base].is_stale():
            return self._cache[base]

        # Try frankfurter.app first
        rates = self._fetch_frankfurter(base)

        # Fallback to exchangerate-api
        if rates is None:
            rates = self._fetch_exchangerate_api(base)

        if rates:
            self._cache[base] = rates
            self._last_fetch = datetime.now(UTC)

        return rates

    def _fetch_frankfurter(self, base: str) -> ExchangeRates | None:
        """Fetch rates from frankfurter.app."""
        try:
            response = requests.get(self.FRANKFURTER_API, params={"from": base}, timeout=5)
            response.raise_for_status()
            data = response.json()

            return ExchangeRates(
                base=data.get("base", base),
                rates=data.get("rates", {}),
                timestamp=datetime.now(UTC),
            )
        except Exception as e:
            logger.warning(f"Frankfurter API failed: {e}")
            return None

    def _fetch_exchangerate_api(self, base: str) -> ExchangeRates | None:
        """Fetch rates from exchangerate-api.com (backup)."""
        try:
            response = requests.get(f"{self.EXCHANGERATE_API}/{base}", timeout=5)
            response.raise_for_status()
            data = response.json()

            if data.get("result") != "success":
                return None

            return ExchangeRates(
                base=data.get("base_code", base),
                rates=data.get("rates", {}),
                timestamp=datetime.now(UTC),
            )
        except Exception as e:
            logger.warning(f"ExchangeRate API failed: {e}")
            return None

    def convert(
        self, amount: float, from_currency: str, to_currency: str
    ) -> tuple[float | None, float | None]:
        """
        Convert amount from one currency to another.

        Args:
            amount: Amount to convert
            from_currency: Source currency code
            to_currency: Target currency code

        Returns:
            Tuple of (converted_amount, exchange_rate) or (None, None) if conversion fails
        """
        from_currency = from_currency.upper()
        to_currency = to_currency.upper()

        if from_currency == to_currency:
            return amount, 1.0

        # Get rates with USD as base for consistency
        rates = self.get_rates("USD")
        if not rates:
            return None, None

        # Calculate cross rate
        try:
            if from_currency == "USD":
                rate = rates.get_rate(to_currency)
            elif to_currency == "USD":
                from_rate = rates.get_rate(from_currency)
                rate = 1.0 / from_rate if from_rate else None
            else:
                from_rate = rates.get_rate(from_currency)
                to_rate = rates.get_rate(to_currency)
                if from_rate and to_rate:
                    rate = to_rate / from_rate
                else:
                    rate = None

            if rate is None:
                return None, None

            return amount * rate, rate
        except Exception as e:
            logger.error(f"Currency conversion error: {e}")
            return None, None

    def format_currency(
        self, amount: float, currency: str, decimal_places: int = 2, include_symbol: bool = True
    ) -> str:
        """
        Format amount with currency symbol.

        Args:
            amount: Amount to format
            currency: Currency code
            decimal_places: Number of decimal places
            include_symbol: Whether to include currency symbol

        Returns:
            Formatted currency string
        """
        currency = currency.upper()
        symbol, _ = SUPPORTED_CURRENCIES.get(currency, (currency, currency))

        # Handle special formatting for certain currencies
        if currency in ("JPY", "KRW"):
            decimal_places = 0

        if include_symbol:
            if currency in ("EUR", "GBP", "INR", "BRL", "ZAR"):
                return f"{symbol}{amount:,.{decimal_places}f}"
            else:
                return f"{symbol}{amount:,.{decimal_places}f}"

        return f"{amount:,.{decimal_places}f}"

    def get_currency_info(self, currency: str) -> tuple[str, str]:
        """Get symbol and name for a currency."""
        return SUPPORTED_CURRENCIES.get(currency.upper(), (currency, currency))


# Global service instance
_currency_service: CurrencyService | None = None


def get_currency_service() -> CurrencyService:
    """Get the global currency service instance."""
    global _currency_service
    if _currency_service is None:
        _currency_service = CurrencyService()
    return _currency_service


def convert_price(amount: float, from_currency: str = "USD", to_currency: str = None) -> float:
    """
    Quick conversion helper.

    Args:
        amount: Amount to convert
        from_currency: Source currency (default USD)
        to_currency: Target currency (uses session state if None)

    Returns:
        Converted amount or original if conversion fails
    """
    if to_currency is None:
        to_currency = "USD"

    if from_currency == to_currency:
        return amount

    service = get_currency_service()
    converted, _ = service.convert(amount, from_currency, to_currency)
    return converted if converted is not None else amount


def format_price(amount: float, currency: str = None, decimal_places: int = 2) -> str:
    """
    Quick formatting helper.

    Args:
        amount: Amount to format
        currency: Currency code (uses session state if None)
        decimal_places: Number of decimal places

    Returns:
        Formatted price string
    """
    if currency is None:
        currency = "USD"

    service = get_currency_service()
    return service.format_currency(amount, currency, decimal_places)
