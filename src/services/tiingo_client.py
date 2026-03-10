"""
Tiingo API Client

Provides stock data from Tiingo including:
- End-of-day prices (open, high, low, close, volume, adjClose)
- Ticker metadata (name, description, exchangeCode)
- Daily fundamentals (marketCap, peRatio, pbRatio, enterpriseVal)
- Statement data (income, balance sheet, cash flow — fundamentals add-on)

API docs: https://www.tiingo.com/documentation/end-of-day
          https://www.tiingo.com/documentation/fundamentals

Usage:
    client = get_tiingo_client()
    if client.is_available:
        meta = client.get_ticker_meta("AAPL")
        prices = client.get_eod_prices("AAPL")
        daily = client.get_daily_fundamentals("AAPL")
"""

import logging
import os
from typing import Any

import requests

logger = logging.getLogger(__name__)

TIINGO_API_TOKEN = os.getenv("TIINGO_API_TOKEN", "")
TIINGO_BASE_URL = "https://api.tiingo.com"


class TiingoClient:
    """
    Tiingo REST API client for stock market data.

    Endpoints used:
    - GET /tiingo/daily/{ticker}        -> ticker metadata
    - GET /tiingo/daily/{ticker}/prices  -> end-of-day prices
    - GET /tiingo/fundamentals/{ticker}/daily -> daily fundamental metrics
    - GET /tiingo/fundamentals/{ticker}/statements -> quarterly/annual statements
    """

    def __init__(self, api_token: str | None = None):
        self.api_token = api_token or TIINGO_API_TOKEN
        self.session = requests.Session()
        self.timeout = int(os.environ.get("TIINGO_TIMEOUT", "15"))
        self._request_count = 0

        if self.api_token:
            # Tiingo uses Authorization header
            self.session.headers.update(
                {
                    "Content-Type": "application/json",
                    "Authorization": f"Token {self.api_token}",
                }
            )
        else:
            logger.warning("TIINGO_API_TOKEN not set — Tiingo features disabled")

    def close(self) -> None:
        """Close the underlying HTTP session."""
        if self.session:
            self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    @property
    def is_available(self) -> bool:
        """Check if Tiingo API is configured."""
        return bool(self.api_token)

    def _get(self, path: str, params: dict | None = None) -> Any:
        """Make GET request to Tiingo API."""
        if not self.api_token:
            return None

        url = f"{TIINGO_BASE_URL}{path}"
        params = params or {}

        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
            self._request_count += 1

            if resp.status_code == 429:
                logger.warning("Tiingo rate limit reached")
                return None

            if resp.status_code in (401, 403):
                logger.warning("Tiingo auth error: %s", resp.text[:200])
                return None

            if resp.status_code == 404:
                logger.debug("Tiingo ticker not found: %s", path)
                return None

            if resp.status_code != 200:
                logger.debug("Tiingo %s returned %d", path, resp.status_code)
                return None

            return resp.json()
        except requests.RequestException as e:
            logger.warning("Tiingo request error for %s: %s", path, e)
            return None

    # -----------------------------------------------------------------
    # Ticker metadata
    # -----------------------------------------------------------------

    def get_ticker_meta(self, ticker: str) -> dict[str, Any] | None:
        """
        GET /tiingo/daily/{ticker}

        Returns: ticker, name, exchangeCode, description,
        startDate, endDate.
        """
        data = self._get(f"/tiingo/daily/{ticker}")
        if data and isinstance(data, dict) and data.get("ticker"):
            return data
        return None

    # -----------------------------------------------------------------
    # End-of-day prices (latest)
    # -----------------------------------------------------------------

    def get_eod_prices(self, ticker: str) -> dict[str, Any] | None:
        """
        GET /tiingo/daily/{ticker}/prices

        Returns latest EOD bar: date, close, high, low, open,
        volume, adjClose, adjHigh, adjLow, adjOpen, adjVolume,
        divCash, splitFactor.
        """
        data = self._get(f"/tiingo/daily/{ticker}/prices")
        if data and isinstance(data, list) and len(data) > 0:
            return data[0]  # Most recent day
        return None

    # -----------------------------------------------------------------
    # Daily fundamentals (marketCap, peRatio, etc.)
    # -----------------------------------------------------------------

    def get_daily_fundamentals(self, ticker: str) -> dict[str, Any] | None:
        """
        GET /tiingo/fundamentals/{ticker}/daily

        Returns latest daily metrics: date, marketCap, peRatio,
        pbRatio, enterpriseVal, trailingPEG1Y.
        """
        data = self._get(f"/tiingo/fundamentals/{ticker}/daily")
        if data and isinstance(data, list) and len(data) > 0:
            return data[-1]  # Most recent entry
        return None

    # -----------------------------------------------------------------
    # Statement data (income, balance sheet, cash flow)
    # -----------------------------------------------------------------

    def get_statements(
        self, ticker: str, start_date: str | None = None
    ) -> list[dict[str, Any]] | None:
        """
        GET /tiingo/fundamentals/{ticker}/statements

        Returns quarterly/annual statements with statementData
        broken into balanceSheet, incomeStatement, cashFlow, overview.
        """
        params = {}
        if start_date:
            params["startDate"] = start_date

        data = self._get(f"/tiingo/fundamentals/{ticker}/statements", params=params)
        if data and isinstance(data, list):
            return data
        return None

    # -----------------------------------------------------------------
    # Stock price history (for DataProviderRouter)
    # -----------------------------------------------------------------

    def get_price_history(
        self,
        ticker: str,
        period: str = "1y",
        interval: str = "1d",
    ) -> dict[str, Any]:
        """
        GET /tiingo/daily/{ticker}/prices?startDate=...&resampleFreq=...

        Fetches historical end-of-day OHLCV data for equities / ETFs.
        """
        from datetime import datetime as _dt
        from datetime import timedelta as _td

        period_map = {
            "1d": 1,
            "5d": 5,
            "1mo": 30,
            "3mo": 90,
            "6mo": 180,
            "1y": 365,
            "2y": 730,
            "5y": 1826,
            "10y": 3652,
        }
        days = period_map.get(period, 365)
        start = (_dt.now() - _td(days=days)).strftime("%Y-%m-%d")

        # Tiingo EOD only supports daily frequency
        freq_map = {
            "1d": "daily",
            "1wk": "weekly",
            "1mo": "monthly",
        }
        resample = freq_map.get(interval, "daily")

        data = self._get(
            f"/tiingo/daily/{ticker}/prices",
            params={
                "startDate": start,
                "resampleFreq": resample,
            },
        )

        if not data or not isinstance(data, list) or len(data) == 0:
            raise ValueError(f"No price history for {ticker}")

        return {
            "ticker": ticker,
            "period": period,
            "interval": interval,
            "prices": [p.get("adjClose") or p.get("close", 0) for p in data],
            "dates": [p.get("date", "") for p in data],
            "volumes": [p.get("volume", 0) for p in data],
            "opens": [p.get("adjOpen") or p.get("open", 0) for p in data],
            "highs": [p.get("adjHigh") or p.get("high", 0) for p in data],
            "lows": [p.get("adjLow") or p.get("low", 0) for p in data],
        }

    # -----------------------------------------------------------------
    # Crypto — real-time prices via /tiingo/crypto/prices
    # -----------------------------------------------------------------

    def get_crypto_prices(self, ticker: str) -> dict[str, Any] | None:
        """
        GET /tiingo/crypto/prices?tickers={ticker}

        ``ticker`` in Tiingo crypto format (lowercase, no separator),
        e.g. ``btcusd``, ``ethusd``.

        Returns latest top-of-book and last trade data.
        """
        data = self._get("/tiingo/crypto/prices", params={"tickers": ticker})
        if data and isinstance(data, list) and len(data) > 0:
            top = data[0]
            # Tiingo wraps inner data in priceData list
            price_data = top.get("priceData", [{}])
            if price_data:
                return {**top, **price_data[0]}
            return top
        return None

    def get_crypto_price_history(
        self,
        ticker: str,
        period: str = "1y",
        interval: str = "1d",
    ) -> dict[str, Any]:
        """
        GET /tiingo/crypto/prices?tickers={ticker}&startDate=...&resampleFreq=...

        Fetches historical crypto OHLCV data from Tiingo.
        ``ticker`` must be lowercase, e.g. ``btcusd``.
        """
        from datetime import datetime as _dt
        from datetime import timedelta as _td

        period_map = {"1d": 1, "5d": 5, "1mo": 30, "3mo": 90, "6mo": 180, "1y": 365, "2y": 730}
        days = period_map.get(period, 365)
        start = (_dt.now() - _td(days=days)).strftime("%Y-%m-%d")

        # Map interval to Tiingo resampleFreq
        freq_map = {
            "1m": "1min",
            "5m": "5min",
            "15m": "15min",
            "1h": "1hour",
            "1d": "1day",
            "1wk": "1week",
        }
        resample = freq_map.get(interval, "1day")

        data = self._get(
            "/tiingo/crypto/prices",
            params={
                "tickers": ticker,
                "startDate": start,
                "resampleFreq": resample,
            },
        )

        if not data or not isinstance(data, list) or len(data) == 0:
            raise ValueError(f"No crypto history for {ticker}")

        price_data = data[0].get("priceData", [])
        if not price_data:
            raise ValueError(f"No crypto price data for {ticker}")

        return {
            "ticker": ticker,
            "period": period,
            "interval": interval,
            "prices": [p.get("close", 0) for p in price_data],
            "dates": [p.get("date", "") for p in price_data],
            "volumes": [p.get("volume", 0) for p in price_data],
            "opens": [p.get("open", 0) for p in price_data],
            "highs": [p.get("high", 0) for p in price_data],
            "lows": [p.get("low", 0) for p in price_data],
        }

    def get_crypto_quote(self, ticker: str) -> dict[str, Any]:
        """
        Fetch a crypto quote from Tiingo's crypto endpoint.

        ``ticker`` in lowercase format, e.g. ``btcusd``.
        """
        data = self.get_crypto_prices(ticker)
        if not data:
            raise ValueError(f"No crypto quote for {ticker}")

        price = data.get("lastPrice") or data.get("close", 0)
        return {
            "ticker": ticker,
            "price": price,
            "open": data.get("open"),
            "high": data.get("high"),
            "low": data.get("low"),
            "close": data.get("close"),
            "volume": data.get("volumeNotional") or data.get("volume"),
            "last_size": data.get("lastSizeNotional"),
            "source": "tiingo",
        }

    # -----------------------------------------------------------------
    # Combined fundamentals fetch (for DataProviderRouter)
    # -----------------------------------------------------------------

    def get_stock_fundamentals(self, ticker: str) -> dict[str, Any]:
        """
        Fetch and merge metadata + EOD prices + daily fundamentals.

        Returns a flat dict with Tiingo field names that the
        DataNormalizer will translate to canonical names via the
        provider_field_mappings table.
        """
        result: dict[str, Any] = {"ticker": ticker, "source": "tiingo"}

        # --- metadata ---
        meta = self.get_ticker_meta(ticker)
        if meta:
            result["_raw_meta"] = meta
            result["name"] = meta.get("name")
            result["company_name"] = meta.get("name")
            result["exchangeCode"] = meta.get("exchangeCode")
            result["description"] = meta.get("description")

        # --- latest EOD prices ---
        eod = self.get_eod_prices(ticker)
        if eod:
            result["_raw_eod"] = eod
            result["close"] = eod.get("close")
            result["open"] = eod.get("open")
            result["high"] = eod.get("high")
            result["low"] = eod.get("low")
            result["volume"] = eod.get("volume")
            result["adjClose"] = eod.get("adjClose")
            result["adjOpen"] = eod.get("adjOpen")
            result["adjHigh"] = eod.get("adjHigh")
            result["adjLow"] = eod.get("adjLow")
            result["divCash"] = eod.get("divCash")
            result["splitFactor"] = eod.get("splitFactor")
            # current_price = latest close
            result["current_price"] = eod.get("close")

        # --- daily fundamentals (may require add-on subscription) ---
        daily = self.get_daily_fundamentals(ticker)
        if daily:
            result["_raw_daily"] = daily
            result["marketCap"] = daily.get("marketCap")
            result["peRatio"] = daily.get("peRatio")
            result["pbRatio"] = daily.get("pbRatio")
            result["enterpriseVal"] = daily.get("enterpriseVal")
            result["trailingPEG1Y"] = daily.get("trailingPEG1Y")

            # Override market_cap from daily fundamentals
            if daily.get("marketCap"):
                result["market_cap"] = daily["marketCap"]

        return result


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_client: TiingoClient | None = None


def get_tiingo_client() -> TiingoClient:
    """Get the global Tiingo client instance."""
    global _client
    if _client is None:
        _client = TiingoClient()
    return _client
