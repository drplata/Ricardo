"""
Enhanced Financial Modeling Prep (FMP) API Client

Comprehensive client for FMP API with support for:
- Stock screening
- DCF valuations
- Financial statements
- Analyst data
- Market data
- News and sentiment
- Index constituents

Uses the new FMP Stable API (2025+).
FMP Plan: 300 requests/minute (upgraded)
"""

import logging
import os
import threading
import time
from typing import Any

import requests

from src.config.settings import config

logger = logging.getLogger(__name__)

FMP_API_KEY = config.FMP_API_KEY
FMP_STABLE_URL = config.FMP_STABLE_URL
FMP_BASE_URL = config.FMP_V3_URL
FMP_V4_URL = config.FMP_V4_URL

# ---------------------------------------------------------------------------
# Rate limiter — shared across all FMPClient instances in the process.
#
# FMP Starter plan: 300 req/min.  We budget 270 req/min for bulk methods
# (heatmap, bulk profiles) and reserve ~30 for sporadic single-symbol
# calls from analysis / trading / market routes.
# ---------------------------------------------------------------------------

_FMP_MAX_PER_MINUTE = int(os.environ.get("FMP_RATE_LIMIT", "270"))
_FMP_MAX_RETRIES = 3


class _FMPRateLimiter:
    """Sliding-window token bucket — thread-safe, shared per process."""

    def __init__(self, max_per_minute: int = _FMP_MAX_PER_MINUTE):
        self._max = max_per_minute
        self._lock = threading.Lock()
        self._timestamps: list[float] = []

    def acquire(self) -> None:
        """Block until a request slot is available."""
        while True:
            with self._lock:
                now = time.monotonic()
                cutoff = now - 60.0
                self._timestamps = [t for t in self._timestamps if t > cutoff]
                if len(self._timestamps) < self._max:
                    self._timestamps.append(now)
                    return
            # Window full — back-pressure 200 ms then retry
            time.sleep(0.2)


_fmp_rate_limiter = _FMPRateLimiter()


class FMPClient:
    """
    Comprehensive FMP API client for financial data.

    Usage:
        client = FMPClient()
        dcf = client.get_dcf("AAPL")
        rating = client.get_rating("AAPL")
        screened = client.screen_stocks(marketCapMoreThan=1e10, peLowerThan=20)
    """

    def __init__(self, api_key: str = None):
        self.api_key = api_key or FMP_API_KEY
        self.session = requests.Session()
        self.timeout = int(os.environ.get("FMP_TIMEOUT", "15"))
        self._request_count = 0

        if not self.api_key:
            logger.warning("FMP_API_KEY not set - FMP features will be disabled")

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
        """Check if FMP API is configured."""
        return bool(self.api_key)

    def _get(
        self, endpoint: str, params: dict = None, v4: bool = False, stable: bool = False
    ) -> Any:
        """Make GET request to FMP API."""
        if not self.api_key:
            return None

        # Choose the right base URL
        if stable:
            base = FMP_STABLE_URL
        elif v4:
            base = FMP_V4_URL
        else:
            base = FMP_BASE_URL

        url = f"{base}/{endpoint}"
        params = params or {}
        params["apikey"] = self.api_key

        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
            self._request_count += 1

            if resp.status_code == 429:
                logger.warning("FMP rate limit reached")
                return None

            if resp.status_code in [402, 403]:
                # Try stable API as fallback
                if not stable and "Error" in resp.text:
                    logger.debug(f"Trying stable API for {endpoint}")
                    return self._get_stable(endpoint, params)
                return None

            resp.raise_for_status()
            data = resp.json()

            # FMP returns error messages in response body
            if isinstance(data, dict) and "Error Message" in data:
                logger.debug(f"FMP error: {data['Error Message']}")
                return None

            # Empty list means not found
            if isinstance(data, list) and len(data) == 0:
                return None

            return data
        except requests.exceptions.Timeout:
            logger.warning(f"FMP timeout for {endpoint}")
            return None
        except Exception as e:
            logger.debug(f"FMP API error for {endpoint}: {e}")
            return None

    def _get_stable(self, endpoint: str, params: dict = None) -> Any:
        """Make GET request to FMP Stable API (new 2025+ format)."""
        if not self.api_key:
            return None

        # Convert endpoint path to stable API format
        # e.g., "profile/AAPL" -> "profile?symbol=AAPL"
        parts = endpoint.split("/")
        if len(parts) >= 2:
            endpoint_name = parts[0]
            symbol = parts[1]
            url = f"{FMP_STABLE_URL}/{endpoint_name}"
            params = params or {}
            params["symbol"] = symbol
        else:
            url = f"{FMP_STABLE_URL}/{endpoint}"
            params = params or {}

        params["apikey"] = self.api_key

        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
            self._request_count += 1

            if resp.status_code != 200:
                return None

            data = resp.json()
            if isinstance(data, list) and len(data) == 0:
                return None
            if isinstance(data, dict) and "Error Message" in data:
                return None

            return data
        except Exception as e:
            logger.debug(f"FMP stable API error: {e}")
            return None

    # =========================================================================
    # VALUATION ENDPOINTS (using stable API)
    # =========================================================================

    def get_dcf(self, symbol: str) -> dict | None:
        """
        Get discounted cash flow intrinsic valuation.

        Returns:
            {"symbol": "AAPL", "date": "2026-03-08", "dcf": 185.23, "Stock Price": 190.50}
        """
        # Use stable API directly
        url = f"{FMP_STABLE_URL}/discounted-cash-flow"
        params = {"symbol": symbol, "apikey": self.api_key}

        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list) and len(data) > 0:
                    return data[0]
        except Exception as e:
            logger.debug(f"FMP DCF error: {e}")
        return None

    def get_historical_dcf(self, symbol: str, period: str = "annual", limit: int = 5) -> list[dict]:
        """Get historical DCF valuations."""
        return (
            self._get(
                f"historical-discounted-cash-flow-statement/{symbol}",
                {"period": period, "limit": limit},
            )
            or []
        )

    def get_rating(self, symbol: str) -> dict | None:
        """
        Get company rating (A++, A+, A, A-, B+, etc.).

        Note: Rating endpoint may require premium subscription on new API.
        Returns None if not available.
        """
        result = self._get(f"rating/{symbol}")
        if result and isinstance(result, list) and len(result) > 0:
            return result[0]
        return None

    def get_enterprise_value(
        self, symbol: str, period: str = "annual", limit: int = 5
    ) -> list[dict]:
        """Get enterprise value components."""
        return self._get(f"enterprise-values/{symbol}", {"period": period, "limit": limit}) or []

    # =========================================================================
    # SYMBOL SEARCH
    # =========================================================================

    def search(self, query: str, limit: int = 20) -> list[dict]:
        """
        Search for stocks/ETFs by symbol or company name using FMP Stable API.

        Uses search-symbol first, then search-name if no results.
        Returns list of dicts with keys: symbol, name, exchange, type
        """
        # Try symbol search first (fastest, most relevant)
        data = self._get_stable("search-symbol", params={"query": query, "limit": limit})
        if not data or (isinstance(data, list) and len(data) == 0):
            # Fall back to name search
            data = self._get_stable("search-name", params={"query": query, "limit": limit})

        if not data:
            return []
        results = data if isinstance(data, list) else []
        return [
            {
                "symbol": item.get("symbol", ""),
                "name": item.get("name", ""),
                "exchange": item.get("exchangeShortName", item.get("exchange", "")),
                "type": item.get("type", "stock"),
            }
            for item in results
            if item.get("symbol")
        ]

    # =========================================================================
    # STOCK SCREENING
    # =========================================================================

    # Screener parameter mappings: (kwarg_name, api_param_name, transform_fn or None)
    _SCREENER_PARAM_MAP: list[tuple[str, str, Any]] = [
        ("market_cap_more_than", "marketCapMoreThan", int),
        ("market_cap_lower_than", "marketCapLowerThan", int),
        ("price_more_than", "priceMoreThan", None),
        ("price_lower_than", "priceLowerThan", None),
        ("beta_more_than", "betaMoreThan", None),
        ("beta_lower_than", "betaLowerThan", None),
        ("volume_more_than", "volumeMoreThan", None),
        ("volume_lower_than", "volumeLowerThan", None),
        ("dividend_more_than", "dividendMoreThan", None),
        ("dividend_lower_than", "dividendLowerThan", None),
        ("pe_more_than", "peMoreThan", None),
        ("pe_lower_than", "peLowerThan", None),
        ("sector", "sector", None),
        ("industry", "industry", None),
        ("country", "country", None),
        ("exchange", "exchange", None),
    ]

    def screen_stocks(
        self,
        market_cap_more_than: float = None,
        market_cap_lower_than: float = None,
        price_more_than: float = None,
        price_lower_than: float = None,
        beta_more_than: float = None,
        beta_lower_than: float = None,
        volume_more_than: int = None,
        volume_lower_than: int = None,
        dividend_more_than: float = None,
        dividend_lower_than: float = None,
        pe_more_than: float = None,
        pe_lower_than: float = None,
        sector: str = None,
        industry: str = None,
        country: str = None,
        exchange: str = None,
        is_etf: bool = False,
        is_actively_trading: bool = True,
        limit: int = 100,
    ) -> list[dict]:
        """
        Screen stocks using FMP's server-side filtering.

        Much faster than fetching all stocks and filtering locally.

        Args:
            market_cap_more_than: Minimum market cap (e.g., 1e9 for $1B)
            pe_lower_than: Maximum P/E ratio
            dividend_more_than: Minimum dividend yield (e.g., 0.02 for 2%)
            sector: Sector filter (Technology, Healthcare, etc.)
            limit: Max results to return

        Returns:
            List of matching stocks with full profile data
        """
        locals_map = locals()
        params = {"limit": limit}

        for kwarg_name, api_key, transform in self._SCREENER_PARAM_MAP:
            val = locals_map.get(kwarg_name)
            if val:
                params[api_key] = transform(val) if transform else val

        if is_etf is not None:
            params["isEtf"] = str(is_etf).lower()
        if is_actively_trading is not None:
            params["isActivelyTrading"] = str(is_actively_trading).lower()

        return self._get("stock-screener", params) or []

    # =========================================================================
    # MARKET DATA
    # =========================================================================

    # NOTE: get_quote and get_bulk_quotes are defined below in the
    # "COMPANY INFO (using stable API)" section, using the 2025+ stable API.

    def get_market_movers(self) -> dict[str, list[dict]]:
        """Get daily gainers, losers, and most active stocks.

        Uses stable API endpoints (post-Aug-2025 migration):
            biggest-gainers, biggest-losers, most-actives
        """
        return {
            "gainers": self._get("biggest-gainers", stable=True) or [],
            "losers": self._get("biggest-losers", stable=True) or [],
            "actives": self._get("most-actives", stable=True) or [],
        }

    def get_sector_performance(self) -> list[dict]:
        """Get sector performance snapshot for the most recent trading day.

        Uses the stable ``sector-performance-snapshot`` endpoint (requires
        a ``date`` parameter). Falls back to yesterday if today returns
        empty (weekends / before market close).
        """
        from datetime import date, timedelta

        today = date.today()
        # Try today first, then the 3 most recent days (covers weekends)
        for offset in range(4):
            d = today - timedelta(days=offset)
            data = self._get(
                "sector-performance-snapshot",
                params={"date": d.isoformat()},
                stable=True,
            )
            if data:
                # Deduplicate: the endpoint returns per-exchange rows;
                # aggregate across exchanges into a single sector entry.
                sector_map: dict[str, float] = {}
                sector_counts: dict[str, int] = {}
                for row in data:
                    sector = row.get("sector", "Unknown")
                    avg_change = row.get("averageChange", 0.0)
                    try:
                        avg_change = float(avg_change)
                    except (TypeError, ValueError):
                        avg_change = 0.0
                    sector_map[sector] = sector_map.get(sector, 0.0) + avg_change
                    sector_counts[sector] = sector_counts.get(sector, 0) + 1

                return [
                    {
                        "sector": s,
                        "changesPercentage": round(sector_map[s] / sector_counts[s], 2),
                    }
                    for s in sorted(sector_map)
                ]
        return []

    # =========================================================================
    # FINANCIAL STATEMENTS
    # =========================================================================

    def get_income_statement(
        self, symbol: str, period: str = "annual", limit: int = 5
    ) -> list[dict]:
        """Get income statements (annual or quarterly)."""
        return self._get(f"income-statement/{symbol}", {"period": period, "limit": limit}) or []

    def get_balance_sheet(self, symbol: str, period: str = "annual", limit: int = 5) -> list[dict]:
        """Get balance sheet statements."""
        return (
            self._get(f"balance-sheet-statement/{symbol}", {"period": period, "limit": limit}) or []
        )

    def get_cash_flow(self, symbol: str, period: str = "annual", limit: int = 5) -> list[dict]:
        """Get cash flow statements."""
        return self._get(f"cash-flow-statement/{symbol}", {"period": period, "limit": limit}) or []

    def get_financial_ratios(
        self, symbol: str, period: str = "annual", limit: int = 5
    ) -> list[dict]:
        """Get historical financial ratios."""
        return self._get(f"ratios/{symbol}", {"period": period, "limit": limit}) or []

    def get_key_metrics(self, symbol: str, period: str = "annual", limit: int = 5) -> list[dict]:
        """Get historical key metrics."""
        return self._get(f"key-metrics/{symbol}", {"period": period, "limit": limit}) or []

    def get_financial_growth(
        self, symbol: str, period: str = "annual", limit: int = 5
    ) -> list[dict]:
        """Get financial growth rates."""
        return self._get(f"financial-growth/{symbol}", {"period": period, "limit": limit}) or []

    # =========================================================================
    # ANALYST DATA
    # =========================================================================

    def get_analyst_estimates(
        self, symbol: str, period: str = "annual", limit: int = 5
    ) -> list[dict]:
        """
        Get analyst earnings estimates.

        Returns estimated EPS, revenue, EBITDA for future periods.
        """
        return self._get(f"analyst-estimates/{symbol}", {"period": period, "limit": limit}) or []

    def get_analyst_recommendations(self, symbol: str) -> list[dict]:
        """
        Get analyst buy/sell recommendations.

        Returns analyst firm, rating date, and recommendation (buy/hold/sell).
        """
        return self._get(f"analyst-stock-recommendations/{symbol}") or []

    def get_price_target(self, symbol: str) -> dict | None:
        """Get average analyst price target."""
        result = self._get(f"price-target/{symbol}")
        if result and len(result) > 0:
            return result[0]
        return None

    def get_price_target_summary(self, symbol: str) -> dict | None:
        """Get price target consensus summary."""
        result = self._get("price-target-summary", {"symbol": symbol})
        if result and len(result) > 0:
            return result[0]
        return None

    # =========================================================================
    # CALENDAR / EVENTS
    # =========================================================================

    def get_earnings_calendar(
        self, from_date: str = None, to_date: str = None, symbol: str = None
    ) -> list[dict]:
        """Get earnings calendar using stable API.

        Args:
            from_date: Start date (YYYY-MM-DD)
            to_date: End date (YYYY-MM-DD)
            symbol: Filter by specific symbol

        Note: Stable endpoint name is ``earnings-calendar`` (plural),
        NOT ``earning_calendar`` (v3 legacy).
        """
        params = {}
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date
        if symbol:
            params["symbol"] = symbol
        return self._get("earnings-calendar", params, stable=True) or []

    def get_dividend_calendar(self, from_date: str = None, to_date: str = None) -> list[dict]:
        """Get upcoming dividend dates using stable API.

        Note: Stable endpoint is ``dividends-calendar`` (plural),
        NOT ``stock_dividend_calendar`` (v3 legacy).
        """
        params = {}
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date
        return self._get("dividends-calendar", params, stable=True) or []

    def get_ipo_calendar(self, from_date: str = None, to_date: str = None) -> list[dict]:
        """Get IPO calendar using stable API.

        Note: Stable endpoint is ``ipos-calendar`` (plural),
        NOT ``ipo_calendar`` (v3 legacy).
        """
        params = {}
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date
        return self._get("ipos-calendar", params, stable=True) or []

    def get_economic_calendar(self, from_date: str = None, to_date: str = None) -> list[dict]:
        """Get economic events calendar using stable API."""
        params = {}
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date
        return self._get("economic-calendar", params, stable=True) or []

    # =========================================================================
    # NEWS & SENTIMENT
    # =========================================================================

    def get_stock_news(self, symbols: list[str] = None, limit: int = 50) -> list[dict]:
        """
        Get stock-related news articles.

        Args:
            symbols: List of tickers to filter by
            limit: Max articles to return
        """
        params = {"limit": limit}
        if symbols:
            params["tickers"] = ",".join(symbols)
        return self._get("stock_news", params) or []

    def get_press_releases(self, symbol: str, limit: int = 20) -> list[dict]:
        """Get company press releases."""
        return self._get(f"press-releases/{symbol}", {"limit": limit}) or []

    def get_sec_filings(self, symbol: str, type_filter: str = None, limit: int = 20) -> list[dict]:
        """
        Get SEC filings.

        Args:
            symbol: Stock ticker
            type_filter: Filing type (10-K, 10-Q, 8-K, etc.)
            limit: Max filings to return
        """
        params = {"limit": limit}
        if type_filter:
            params["type"] = type_filter
        return self._get(f"sec_filings/{symbol}", params) or []

    # =========================================================================
    # INDEX CONSTITUENTS
    # =========================================================================

    def get_sp500_constituents(self) -> list[dict]:
        """Get S&P 500 index constituents.

        Tries FMP stable API first; falls back to Wikipedia parsing
        if the endpoint is restricted (402) on the current plan.
        """
        result = self._get("sp500-constituent", stable=True)
        if result:
            return result
        logger.info("FMP sp500-constituent restricted, falling back to Wikipedia")
        return _wiki_sp500()

    def get_nasdaq_constituents(self) -> list[dict]:
        """Get NASDAQ 100 index constituents.

        Tries FMP stable API first; falls back to Wikipedia.
        """
        result = self._get("nasdaq-constituent", stable=True)
        if result:
            return result
        logger.info("FMP nasdaq-constituent restricted, falling back to Wikipedia")
        return _wiki_nasdaq100()

    def get_dowjones_constituents(self) -> list[dict]:
        """Get Dow Jones constituents.

        Tries FMP stable API first; falls back to Wikipedia.
        """
        result = self._get("dowjones-constituent", stable=True)
        if result:
            return result
        logger.info("FMP dowjones-constituent restricted, falling back to Wikipedia")
        return _wiki_dowjones()

    # =========================================================================
    # COMPANY INFO (using stable API)
    # =========================================================================

    def get_profile(self, symbol: str) -> dict | None:
        """Get company profile using stable API."""
        url = f"{FMP_STABLE_URL}/profile"
        params = {"symbol": symbol, "apikey": self.api_key}

        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list) and len(data) > 0:
                    return data[0]
        except Exception as e:
            logger.debug(f"FMP profile error: {e}")
        return None

    def get_quote(self, symbol: str) -> dict | None:
        """Get real-time quote using stable API.

        Normalises the stable-API ``changePercentage`` field to the v3 name
        ``changesPercentage`` so downstream callers don't need updating.
        """
        url = f"{FMP_STABLE_URL}/quote"
        params = {"symbol": symbol, "apikey": self.api_key}

        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list) and len(data) > 0:
                    q = data[0]
                    if "changePercentage" in q and "changesPercentage" not in q:
                        q["changesPercentage"] = q["changePercentage"]
                    return q
        except Exception as e:
            logger.debug(f"FMP quote error: {e}")
        return None

    def get_bulk_quotes(self, symbols: list[str]) -> list[dict]:
        """Get quotes for multiple symbols with rate limiting.

        The FMP stable ``/quote`` endpoint only accepts **one** symbol per
        call — comma-separated lists silently return ``[]``.  We fire
        parallel requests via ``ThreadPoolExecutor`` gated by
        ``_fmp_rate_limiter`` (270 req/min by default, leaving 30 headroom
        for other FMP features).  Requests that receive a 429 are retried
        with exponential back-off (up to ``_FMP_MAX_RETRIES`` attempts).

        For 503 S&P 500 symbols at 270 req/min ≈ 4.5 req/s this takes
        ~112 s — comfortably within the heatmap's 300 s cache TTL.
        """
        if not symbols:
            return []

        import concurrent.futures

        url = f"{FMP_STABLE_URL}/quote"
        results: list[dict] = []

        def _fetch_one(sym: str) -> dict | None:
            for attempt in range(_FMP_MAX_RETRIES):
                _fmp_rate_limiter.acquire()
                try:
                    resp = self.session.get(
                        url,
                        params={"symbol": sym, "apikey": self.api_key},
                        timeout=self.timeout,
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        if isinstance(data, list) and data:
                            q = data[0]
                            if "changePercentage" in q and "changesPercentage" not in q:
                                q["changesPercentage"] = q["changePercentage"]
                            return q
                        return None
                    if resp.status_code == 429:
                        wait = 1.0 * (2**attempt)
                        logger.debug(
                            "FMP 429 for %s, retry %d in %.1fs",
                            sym,
                            attempt + 1,
                            wait,
                        )
                        time.sleep(wait)
                        continue
                    # Non-retryable HTTP error
                    return None
                except Exception as e:
                    logger.debug("FMP quote error for %s: %s", sym, e)
                    return None
            return None  # exhausted retries

        with concurrent.futures.ThreadPoolExecutor(max_workers=15) as pool:
            futures = {pool.submit(_fetch_one, s): s for s in symbols}
            for fut in concurrent.futures.as_completed(futures):
                quote = fut.result()
                if quote:
                    results.append(quote)

        logger.info("get_bulk_quotes: %d/%d symbols fetched", len(results), len(symbols))
        return results

    def get_bulk_profiles(self, symbols: list[str]) -> list[dict]:
        """Get profiles for multiple symbols with rate limiting.

        Same rate-limiting + retry pattern as :meth:`get_bulk_quotes`.
        """
        if not symbols:
            return []

        import concurrent.futures

        url = f"{FMP_STABLE_URL}/profile"
        results: list[dict] = []

        def _fetch_one(sym: str) -> dict | None:
            for attempt in range(_FMP_MAX_RETRIES):
                _fmp_rate_limiter.acquire()
                try:
                    resp = self.session.get(
                        url,
                        params={"symbol": sym, "apikey": self.api_key},
                        timeout=self.timeout,
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        if isinstance(data, list) and data:
                            return data[0]
                        return None
                    if resp.status_code == 429:
                        wait = 1.0 * (2**attempt)
                        logger.debug(
                            "FMP 429 for profile %s, retry %d in %.1fs",
                            sym,
                            attempt + 1,
                            wait,
                        )
                        time.sleep(wait)
                        continue
                    return None
                except Exception as e:
                    logger.debug("FMP profile error for %s: %s", sym, e)
                    return None
            return None

        with concurrent.futures.ThreadPoolExecutor(max_workers=15) as pool:
            futures = {pool.submit(_fetch_one, s): s for s in symbols}
            for fut in concurrent.futures.as_completed(futures):
                profile = fut.result()
                if profile:
                    results.append(profile)

        logger.info("get_bulk_profiles: %d/%d symbols fetched", len(results), len(symbols))
        return results

    def get_company_outlook(self, symbol: str) -> dict | None:
        """Get comprehensive company outlook (profile + metrics + ratios)."""
        return self._get("company-outlook", {"symbol": symbol}, v4=True)

    # =========================================================================
    # HISTORICAL PRICE DATA
    # =========================================================================

    def get_historical_prices(
        self, symbol: str, from_date: str = None, to_date: str = None
    ) -> list[dict]:
        """
        Get historical daily price data for a stock.

        Args:
            symbol: Stock ticker
            from_date: Start date (YYYY-MM-DD)
            to_date: End date (YYYY-MM-DD)

        Returns:
            List of {date, open, high, low, close, volume, ...}
        """
        params = {}
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date

        # Try stable API first
        result = self._get("historical-price-eod/full", {"symbol": symbol, **params}, stable=True)
        if result:
            return result if isinstance(result, list) else result.get("historical", [])

        # Fallback to v3 API
        result = self._get(f"historical-price-full/{symbol}", params)
        if result and "historical" in result:
            return result["historical"]

        return []

    def get_stock_price_change(self, symbol: str) -> dict | None:
        """
        Get stock price change statistics (1D, 5D, 1M, 3M, 6M, YTD, 1Y, 3Y, 5Y, 10Y, max).

        Returns:
            {symbol, 1D, 5D, 1M, 3M, 6M, ytd, 1Y, 3Y, 5Y, 10Y, max}
        """
        result = self._get(f"stock-price-change/{symbol}")
        if result and isinstance(result, list) and len(result) > 0:
            return result[0]
        return None

    # =========================================================================
    # INSIDER & INSTITUTIONAL
    # =========================================================================

    def get_insider_trading(self, symbol: str, limit: int = 20) -> list[dict]:
        """Get insider trading activity."""
        return self._get("insider-trading", {"symbol": symbol, "limit": limit}, v4=True) or []

    def get_institutional_holders(self, symbol: str) -> list[dict]:
        """Get institutional holders (13F filings)."""
        return self._get(f"institutional-holder/{symbol}") or []

    # =========================================================================
    # ESG DATA
    # =========================================================================

    def get_esg_ratings(self, symbol: str) -> dict | None:
        """
        Get ESG ratings for a company.

        Returns:
            Dict with environmentScore, socialScore, governanceScore,
            ESGScore, ESGRiskRating, industry, etc.
        """
        result = self._get("esg-ratings", {"symbol": symbol}, stable=True)
        if result and isinstance(result, list) and len(result) > 0:
            return result[0]
        return None

    def get_esg_disclosures(self, symbol: str) -> dict | None:
        """
        Get ESG disclosures including controversies and business involvement.

        Returns:
            Detailed ESG disclosure data with environmental, social,
            governance metrics and controversy scores.
        """
        result = self._get("esg-disclosures", {"symbol": symbol}, stable=True)
        if result and isinstance(result, list) and len(result) > 0:
            return result[0]
        return None

    def get_esg_benchmark(self, symbol: str) -> dict | None:
        """
        Get ESG benchmark comparison against industry peers.

        Returns:
            ESG scores compared to industry average.
        """
        result = self._get("esg-benchmark", {"symbol": symbol}, stable=True)
        if result and isinstance(result, list) and len(result) > 0:
            return result[0]
        return None


# Global singleton
_fmp_client: FMPClient | None = None


def get_fmp_client() -> FMPClient:
    """Get or create the global FMP client instance."""
    global _fmp_client
    if _fmp_client is None:
        _fmp_client = FMPClient()
    return _fmp_client


# =========================================================================
# Wikipedia fallback for index constituents
# =========================================================================
#
# FMP restricts the sp500-constituent / nasdaq-constituent / dowjones-
# constituent endpoints to Premium+ plans (402 Payment Required on
# Starter). Wikipedia maintains well-structured, up-to-date tables of
# all three indices that we can parse via the MediaWiki API at zero cost.
#
# Constituent lists change only on quarterly rebalance dates (3rd Friday
# of Mar / Jun / Sep / Dec), so even if Wikipedia has a ~24h lag, it's
# more than adequate for heatmap sizing.

import re
import urllib.request

_WIKI_UA = "StrategyInvestor/1.0 (https://strategy-investor.com)"
_WIKI_TIMEOUT = 10  # seconds


def _wiki_fetch_section(page: str, section: int) -> str:
    """Fetch the HTML of a specific section from a Wikipedia article."""
    url = (
        f"https://en.wikipedia.org/w/api.php?action=parse"
        f"&page={page}&prop=text&section={section}&format=json"
    )
    req = urllib.request.Request(url, headers={"User-Agent": _WIKI_UA})
    with urllib.request.urlopen(req, timeout=_WIKI_TIMEOUT) as resp:
        import json

        return json.loads(resp.read().decode())["parse"]["text"]["*"]


def _wiki_find_section(page: str, keyword: str) -> int:
    """Find the section index whose heading contains *keyword*."""
    url = f"https://en.wikipedia.org/w/api.php?action=parse&page={page}&prop=sections&format=json"
    req = urllib.request.Request(url, headers={"User-Agent": _WIKI_UA})
    with urllib.request.urlopen(req, timeout=_WIKI_TIMEOUT) as resp:
        import json

        sections = json.loads(resp.read().decode())["parse"]["sections"]
    for sec in sections:
        if keyword.lower() in sec["line"].lower():
            return int(sec["index"])
    return 1  # fallback to first section


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text).strip()


def _wiki_parse_rows(html: str) -> list[list[str]]:
    """Extract table rows as lists of cell texts."""
    rows = re.findall(r"<tr>(.*?)</tr>", html, re.DOTALL)
    result = []
    for row in rows[1:]:  # skip header
        cells = re.findall(r"<t[dh][^>]*>(.*?)\n*</t[dh]>", row, re.DOTALL)
        result.append([_strip_html(c) for c in cells])
    return result


def _wiki_sp500() -> list[dict]:
    """Parse S&P 500 constituents from Wikipedia.

    Page: List_of_S&P_500_companies, section 1 (main table).
    Columns: Symbol | Company | Sector | Sub-Industry | HQ | DateAdded | CIK | Founded
    """
    try:
        html = _wiki_fetch_section("List_of_S%26P_500_companies", 1)
        constituents: list[dict] = []
        for cells in _wiki_parse_rows(html):
            if len(cells) >= 4 and cells[0] and len(cells[0]) <= 6:
                constituents.append(
                    {
                        "symbol": cells[0],
                        "name": cells[1],
                        "sector": cells[2],
                        "subSector": cells[3],
                    }
                )
        logger.info("Wikipedia: parsed %d S&P 500 constituents", len(constituents))
        return constituents
    except Exception:
        logger.warning("Failed to parse S&P 500 from Wikipedia", exc_info=True)
        return []


def _wiki_nasdaq100() -> list[dict]:
    """Parse NASDAQ-100 constituents from Wikipedia.

    Page: Nasdaq-100, section "Current components".
    Columns: Ticker | Company | GICS Sector | GICS Sub-Industry
    """
    try:
        section = _wiki_find_section("Nasdaq-100", "Current components")
        html = _wiki_fetch_section("Nasdaq-100", section)
        constituents: list[dict] = []
        for cells in _wiki_parse_rows(html):
            if len(cells) >= 3 and cells[0] and len(cells[0]) <= 6:
                constituents.append(
                    {
                        "symbol": cells[0],
                        "name": cells[1],
                        "sector": cells[2],
                        "subSector": cells[3] if len(cells) > 3 else "",
                    }
                )
        logger.info("Wikipedia: parsed %d NASDAQ-100 constituents", len(constituents))
        return constituents
    except Exception:
        logger.warning("Failed to parse NASDAQ-100 from Wikipedia", exc_info=True)
        return []


def _wiki_dowjones() -> list[dict]:
    """Parse Dow Jones Industrial Average constituents from Wikipedia.

    Page: Dow_Jones_Industrial_Average, section 1 (Components table).
    Columns: Company | Exchange | Symbol | Industry | DateAdded | Notes | Weight
    """
    try:
        html = _wiki_fetch_section("Dow_Jones_Industrial_Average", 1)
        constituents: list[dict] = []
        for cells in _wiki_parse_rows(html):
            if len(cells) >= 4:
                company = cells[0]
                symbol = cells[2]
                industry = cells[3]
                if symbol and len(symbol) <= 5 and symbol not in ("NYSE", "NASDAQ"):
                    constituents.append(
                        {
                            "symbol": symbol,
                            "name": company,
                            "sector": industry,
                            "subSector": "",
                        }
                    )
        logger.info("Wikipedia: parsed %d Dow Jones constituents", len(constituents))
        return constituents
    except Exception:
        logger.warning("Failed to parse Dow Jones from Wikipedia", exc_info=True)
        return []
