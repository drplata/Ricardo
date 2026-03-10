"""
Polygon.io (Massive) API Client

Provides stock data from Polygon.io including:
- Ticker overview (company details, market cap, sector)
- Snapshot (real-time price, change, volume)
- Aggregates (OHLCV bars)

Polygon rebranded to "Massive" in 2025 but the API remains at api.polygon.io.
API docs: https://massive.com/docs (redirected from polygon.io/docs)

Usage:
    client = get_polygon_client()
    if client.is_available:
        overview = client.get_ticker_overview("AAPL")
        snapshot = client.get_snapshot("AAPL")
"""

import logging
import os
from datetime import UTC
from typing import Any

import requests

logger = logging.getLogger(__name__)

POLYGON_API_KEY = os.getenv("POLYGON_API_KEY", "")
POLYGON_BASE_URL = "https://api.polygon.io"


class PolygonClient:
    """
    Polygon.io API client for stock market data.

    Endpoints used:
    - GET /v3/reference/tickers/{ticker}   -> company overview
    - GET /v2/snapshot/locale/us/markets/stocks/tickers/{ticker} -> real-time snapshot
    - GET /v2/aggs/ticker/{ticker}/range/1/day/{from}/{to} -> historical bars
    """

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or POLYGON_API_KEY
        self.session = requests.Session()
        self.timeout = int(os.environ.get("POLYGON_TIMEOUT", "15"))
        self._request_count = 0

        if not self.api_key:
            logger.warning("POLYGON_API_KEY not set — Polygon features disabled")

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
        """Check if Polygon API is configured."""
        return bool(self.api_key)

    def _get(self, path: str, params: dict | None = None) -> Any:
        """Make GET request to Polygon API."""
        if not self.api_key:
            return None

        url = f"{POLYGON_BASE_URL}{path}"
        params = params or {}
        params["apiKey"] = self.api_key

        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
            self._request_count += 1

            if resp.status_code == 429:
                logger.warning("Polygon rate limit reached")
                return None

            if resp.status_code in (401, 403):
                logger.warning("Polygon auth error: %s", resp.text[:200])
                return None

            if resp.status_code != 200:
                logger.debug("Polygon %s returned %d", path, resp.status_code)
                return None

            return resp.json()
        except requests.RequestException as e:
            logger.warning("Polygon request error for %s: %s", path, e)
            return None

    # -----------------------------------------------------------------
    # Ticker overview — company details
    # -----------------------------------------------------------------

    def get_ticker_overview(self, ticker: str) -> dict[str, Any] | None:
        """
        GET /v3/reference/tickers/{ticker}

        Returns company name, market_cap, sic_code, description,
        total_employees, primary_exchange, etc.
        """
        data = self._get(f"/v3/reference/tickers/{ticker}")
        if data and data.get("status") == "OK":
            return data.get("results", {})
        return None

    # -----------------------------------------------------------------
    # Snapshot — real-time price data
    # -----------------------------------------------------------------

    def get_snapshot(self, ticker: str) -> dict[str, Any] | None:
        """
        GET /v2/snapshot/locale/us/markets/stocks/tickers/{ticker}

        Returns day bar (o,h,l,c,v), prevDay, todaysChange,
        todaysChangePerc, lastTrade, lastQuote.
        """
        data = self._get(f"/v2/snapshot/locale/us/markets/stocks/tickers/{ticker}")
        if data and data.get("status") == "OK":
            return data.get("ticker", {})
        return None

    # -----------------------------------------------------------------
    # Crypto — snapshot (real-time crypto price data)
    # -----------------------------------------------------------------

    def get_crypto_snapshot(self, ticker: str) -> dict[str, Any] | None:
        """
        GET /v2/snapshot/locale/global/markets/crypto/tickers/{ticker}

        ``ticker`` should be in Polygon crypto format, e.g. ``X:BTCUSD``.
        Returns day bar, prevDay, todaysChange, lastTrade, etc.
        """
        data = self._get(f"/v2/snapshot/locale/global/markets/crypto/tickers/{ticker}")
        if data and data.get("status") == "OK":
            return data.get("ticker", {})
        return None

    def get_crypto_price_history(
        self,
        ticker: str,
        period: str = "1y",
        interval: str = "1d",
    ) -> dict[str, Any]:
        """
        GET /v2/aggs/ticker/{ticker}/range/{mult}/{span}/{from}/{to}

        Fetches OHLCV bars for a crypto pair.
        ``ticker`` must be in ``X:BTCUSD`` format.
        """
        from datetime import datetime as _dt
        from datetime import timedelta as _td

        # Map period string to actual date range
        period_map = {"1d": 1, "5d": 5, "1mo": 30, "3mo": 90, "6mo": 180, "1y": 365, "2y": 730}
        days = period_map.get(period, 365)
        end = _dt.now()
        start = end - _td(days=days)

        # Map interval to Polygon mult/span
        interval_map = {
            "1m": ("1", "minute"),
            "5m": ("5", "minute"),
            "15m": ("15", "minute"),
            "1h": ("1", "hour"),
            "1d": ("1", "day"),
            "1wk": ("1", "week"),
            "1mo": ("1", "month"),
        }
        mult, span = interval_map.get(interval, ("1", "day"))

        path = (
            f"/v2/aggs/ticker/{ticker}/range/{mult}/{span}"
            f"/{start.strftime('%Y-%m-%d')}/{end.strftime('%Y-%m-%d')}"
        )
        data = self._get(path, params={"adjusted": "true", "sort": "asc", "limit": "5000"})

        if not data or data.get("resultsCount", 0) == 0:
            raise ValueError(f"No crypto history for {ticker}")

        results = data.get("results", [])

        return {
            "ticker": ticker,
            "period": period,
            "interval": interval,
            "prices": [r.get("c", 0) for r in results],
            "dates": [
                _dt.fromtimestamp(r["t"] / 1000, tz=UTC).isoformat() for r in results if "t" in r
            ],
            "volumes": [r.get("v", 0) for r in results],
            "opens": [r.get("o", 0) for r in results],
            "highs": [r.get("h", 0) for r in results],
            "lows": [r.get("l", 0) for r in results],
        }

    def get_crypto_quote(self, ticker: str) -> dict[str, Any]:
        """
        Fetch a real-time crypto quote via the snapshot endpoint.

        ``ticker`` in ``X:BTCUSD`` format.  Returns a normalised dict
        with ``price``, ``change_24h``, ``volume_24h``, etc.
        """
        snap = self.get_crypto_snapshot(ticker)
        if not snap:
            raise ValueError(f"No crypto quote for {ticker}")

        day = snap.get("day", {})
        prev = snap.get("prevDay", {})
        last_trade = snap.get("lastTrade", {})

        price = last_trade.get("p") or day.get("c") or 0
        prev_close = prev.get("c", price)
        change_abs = snap.get("todaysChange", price - prev_close)
        change_pct = snap.get("todaysChangePerc", 0)

        return {
            "ticker": ticker,
            "price": price,
            "open": day.get("o"),
            "high": day.get("h"),
            "low": day.get("l"),
            "close": day.get("c"),
            "volume": day.get("v"),
            "vwap": day.get("vw"),
            "prev_close": prev_close,
            "change": change_abs,
            "change_percent": change_pct,
            "source": "polygon",
        }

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
        GET /v2/aggs/ticker/{ticker}/range/{mult}/{span}/{from}/{to}

        Fetches historical OHLCV bars for an equity or ETF.
        Re-uses the same aggregates endpoint as crypto history.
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
        end = _dt.now()
        start = end - _td(days=days)

        interval_map = {
            "1m": ("1", "minute"),
            "5m": ("5", "minute"),
            "15m": ("15", "minute"),
            "1h": ("1", "hour"),
            "1d": ("1", "day"),
            "1wk": ("1", "week"),
            "1mo": ("1", "month"),
        }
        mult, span = interval_map.get(interval, ("1", "day"))

        path = (
            f"/v2/aggs/ticker/{ticker}/range/{mult}/{span}"
            f"/{start.strftime('%Y-%m-%d')}/{end.strftime('%Y-%m-%d')}"
        )
        data = self._get(path, params={"adjusted": "true", "sort": "asc", "limit": "5000"})

        if not data or data.get("resultsCount", 0) == 0:
            raise ValueError(f"No price history for {ticker}")

        results = data.get("results", [])

        return {
            "ticker": ticker,
            "period": period,
            "interval": interval,
            "prices": [r.get("c", 0) for r in results],
            "dates": [
                _dt.fromtimestamp(r["t"] / 1000, tz=UTC).isoformat() for r in results if "t" in r
            ],
            "volumes": [r.get("v", 0) for r in results],
            "opens": [r.get("o", 0) for r in results],
            "highs": [r.get("h", 0) for r in results],
            "lows": [r.get("l", 0) for r in results],
        }

    # -----------------------------------------------------------------
    # Combined fundamentals fetch (for DataProviderRouter)
    # -----------------------------------------------------------------

    def get_stock_fundamentals(self, ticker: str) -> dict[str, Any]:
        """
        Fetch and merge overview + snapshot data.

        Returns a flat dict with Polygon field names that the
        DataNormalizer will translate to canonical names via the
        provider_field_mappings table.
        """
        result: dict[str, Any] = {"ticker": ticker, "source": "polygon"}

        # --- overview endpoint ---
        overview = self.get_ticker_overview(ticker)
        if overview:
            result["_raw_overview"] = overview
            # Flatten relevant fields
            result["name"] = overview.get("name")
            result["market_cap"] = overview.get("market_cap")
            result["sic_description"] = overview.get("sic_description")
            result["description"] = overview.get("description")
            result["total_employees"] = overview.get("total_employees")
            result["homepage_url"] = overview.get("homepage_url")
            result["primary_exchange"] = overview.get("primary_exchange")

        # --- snapshot endpoint ---
        snapshot = self.get_snapshot(ticker)
        if snapshot:
            result["_raw_snapshot"] = snapshot
            day = snapshot.get("day", {})
            prev = snapshot.get("prevDay", {})
            result["day_close"] = day.get("c")
            result["day_open"] = day.get("o")
            result["day_high"] = day.get("h")
            result["day_low"] = day.get("l")
            result["day_volume"] = day.get("v")
            result["day_vwap"] = day.get("vw")
            result["prev_close"] = prev.get("c")
            result["prev_volume"] = prev.get("v")
            result["todays_change"] = snapshot.get("todaysChange")
            result["todays_change_perc"] = snapshot.get("todaysChangePerc")

        # Derive current_price from snapshot day close
        if result.get("day_close") is not None:
            result["current_price"] = result["day_close"]
        elif (
            overview and overview.get("market_cap") and overview.get("weighted_shares_outstanding")
        ):
            # Approximate price from market cap / shares
            shares = overview["weighted_shares_outstanding"]
            if shares > 0:
                result["current_price"] = overview["market_cap"] / shares

        # company_name alias
        if result.get("name"):
            result["company_name"] = result["name"]

        return result


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_client: PolygonClient | None = None


def get_polygon_client() -> PolygonClient:
    """Get the global Polygon client instance."""
    global _client
    if _client is None:
        _client = PolygonClient()
    return _client
