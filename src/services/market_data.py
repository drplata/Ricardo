"""
Unified Market Data Service

Single source of truth for all market data fetching.
Wraps yfinance with caching, rate limiting, and error handling.

Usage:
    from src.services.market_data import market_data

    # Get stock info
    info = market_data.get_stock_info("AAPL")

    # Get historical prices
    hist = market_data.get_historical("AAPL", period="1y")

    # Batch fetch for multiple tickers
    quotes = market_data.get_batch_quotes(["AAPL", "MSFT", "GOOGL"])
"""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd
import yfinance as yf

from src.config.constants import (
    CACHE_TTL_MEDIUM,
    CACHE_TTL_SHORT,
    sanitize_ticker,
    sanitize_tickers,
)
from src.tools.data_fetcher import _cache, _limiter, fetch_multiple_tickers_data, fetch_ticker_data

logger = logging.getLogger(__name__)


@dataclass
class StockQuote:
    """Real-time stock quote data."""

    ticker: str
    price: float
    change: float
    change_percent: float
    volume: int
    market_cap: float | None = None
    pe_ratio: float | None = None
    dividend_yield: float | None = None
    fifty_two_week_high: float | None = None
    fifty_two_week_low: float | None = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class StockInfo:
    """Comprehensive stock information."""

    ticker: str
    company_name: str
    sector: str
    industry: str
    description: str

    # Price data
    current_price: float
    previous_close: float
    open_price: float
    day_high: float
    day_low: float

    # Fundamentals
    market_cap: float | None = None
    pe_ratio: float | None = None
    forward_pe: float | None = None
    peg_ratio: float | None = None
    price_to_book: float | None = None

    # Profitability
    profit_margin: float | None = None
    operating_margin: float | None = None
    roe: float | None = None
    roa: float | None = None

    # Growth
    revenue_growth: float | None = None
    earnings_growth: float | None = None

    # Dividends
    dividend_yield: float | None = None
    dividend_rate: float | None = None
    payout_ratio: float | None = None

    # Debt
    debt_to_equity: float | None = None
    current_ratio: float | None = None

    # Other
    beta: float | None = None
    avg_volume: int | None = None
    shares_outstanding: int | None = None

    # Raw data for additional fields
    raw: dict[str, Any] = field(default_factory=dict)


class MarketDataService:
    """
    Unified market data service.

    Provides a clean interface for fetching stock data with:
    - Automatic caching
    - Rate limiting
    - Input validation
    - Error handling
    - Typed responses
    """

    def __init__(self):
        self._cache = _cache
        self._limiter = _limiter

    def get_stock_info(self, ticker: str) -> StockInfo | None:
        """
        Get comprehensive stock information.

        Args:
            ticker: Stock ticker symbol

        Returns:
            StockInfo object or None if not found
        """
        ticker = sanitize_ticker(ticker)
        if not ticker:
            logger.warning("Invalid ticker provided")
            return None

        try:
            data = fetch_ticker_data(ticker, use_cache=True, cache_ttl=CACHE_TTL_MEDIUM)

            if "error" in data:
                logger.warning(f"Error fetching {ticker}: {data['error']}")
                return None

            info = data.get("info", {})
            if not info:
                return None

            return StockInfo(
                ticker=ticker,
                company_name=info.get("shortName", info.get("longName", ticker)),
                sector=info.get("sector", "Unknown"),
                industry=info.get("industry", "Unknown"),
                description=info.get("longBusinessSummary", ""),
                current_price=info.get("currentPrice") or info.get("regularMarketPrice", 0),
                previous_close=info.get("previousClose", 0),
                open_price=info.get("open", 0),
                day_high=info.get("dayHigh", 0),
                day_low=info.get("dayLow", 0),
                market_cap=info.get("marketCap"),
                pe_ratio=info.get("trailingPE"),
                forward_pe=info.get("forwardPE"),
                peg_ratio=info.get("pegRatio"),
                price_to_book=info.get("priceToBook"),
                profit_margin=info.get("profitMargins"),
                operating_margin=info.get("operatingMargins"),
                roe=info.get("returnOnEquity"),
                roa=info.get("returnOnAssets"),
                revenue_growth=info.get("revenueGrowth"),
                earnings_growth=info.get("earningsGrowth"),
                dividend_yield=info.get("dividendYield"),
                dividend_rate=info.get("dividendRate"),
                payout_ratio=info.get("payoutRatio"),
                debt_to_equity=info.get("debtToEquity"),
                current_ratio=info.get("currentRatio"),
                beta=info.get("beta"),
                avg_volume=info.get("averageVolume"),
                shares_outstanding=info.get("sharesOutstanding"),
                raw=info,
            )

        except Exception as e:
            logger.error(f"Error getting stock info for {ticker}: {e}")
            return None

    def get_quote(self, ticker: str) -> StockQuote | None:
        """
        Get real-time stock quote.

        Args:
            ticker: Stock ticker symbol

        Returns:
            StockQuote object or None if not found
        """
        ticker = sanitize_ticker(ticker)
        if not ticker:
            return None

        try:
            # Use shorter cache for quotes
            data = fetch_ticker_data(ticker, use_cache=True, cache_ttl=CACHE_TTL_SHORT)

            if "error" in data:
                return None

            info = data.get("info", {})

            current = info.get("currentPrice") or info.get("regularMarketPrice", 0)
            prev_close = info.get("previousClose", current)
            change = current - prev_close if current and prev_close else 0
            change_pct = (change / prev_close * 100) if prev_close else 0

            return StockQuote(
                ticker=ticker,
                price=current,
                change=change,
                change_percent=change_pct,
                volume=info.get("volume", 0),
                market_cap=info.get("marketCap"),
                pe_ratio=info.get("trailingPE"),
                dividend_yield=info.get("dividendYield"),
                fifty_two_week_high=info.get("fiftyTwoWeekHigh"),
                fifty_two_week_low=info.get("fiftyTwoWeekLow"),
            )

        except Exception as e:
            logger.error(f"Error getting quote for {ticker}: {e}")
            return None

    def get_historical(
        self, ticker: str, period: str = "1y", interval: str = "1d"
    ) -> pd.DataFrame | None:
        """
        Get historical price data.

        Args:
            ticker: Stock ticker symbol
            period: Time period (1d, 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y, 10y, ytd, max)
            interval: Data interval (1m, 2m, 5m, 15m, 30m, 60m, 90m, 1h, 1d, 5d, 1wk, 1mo, 3mo)

        Returns:
            DataFrame with OHLCV data or None if not found
        """
        ticker = sanitize_ticker(ticker)
        if not ticker:
            return None

        cache_key = f"hist:{ticker}:{period}:{interval}"

        # Check cache
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            self._limiter.acquire()
            stock = yf.Ticker(ticker)
            hist = stock.history(period=period, interval=interval)

            if hist is not None and not hist.empty:
                self._cache.set(cache_key, hist, ttl=CACHE_TTL_SHORT)
                return hist

            return None

        except Exception as e:
            logger.error(f"Error getting historical data for {ticker}: {e}")
            return None

    def get_batch_quotes(self, tickers: list[str]) -> dict[str, StockQuote | None]:
        """
        Get quotes for multiple tickers efficiently.

        Args:
            tickers: List of ticker symbols

        Returns:
            Dictionary mapping ticker to StockQuote
        """
        tickers = sanitize_tickers(tickers)
        if not tickers:
            return {}

        results = {}

        try:
            # Use batch fetching
            data_list = fetch_multiple_tickers_data(tickers, use_batch=True)

            for data in data_list:
                ticker = data.get("ticker", "")
                if "error" in data:
                    results[ticker] = None
                    continue

                info = data.get("info", {})
                current = info.get("currentPrice") or info.get("regularMarketPrice", 0)
                prev_close = info.get("previousClose", current)
                change = current - prev_close if current and prev_close else 0
                change_pct = (change / prev_close * 100) if prev_close else 0

                results[ticker] = StockQuote(
                    ticker=ticker,
                    price=current,
                    change=change,
                    change_percent=change_pct,
                    volume=info.get("volume", 0),
                    market_cap=info.get("marketCap"),
                    pe_ratio=info.get("trailingPE"),
                    dividend_yield=info.get("dividendYield"),
                    fifty_two_week_high=info.get("fiftyTwoWeekHigh"),
                    fifty_two_week_low=info.get("fiftyTwoWeekLow"),
                )

        except Exception as e:
            logger.error(f"Error in batch quote fetch: {e}")
            # Fall back to individual fetches
            for ticker in tickers:
                results[ticker] = self.get_quote(ticker)

        return results

    def get_returns(self, ticker: str, period: str = "1y") -> pd.Series | None:
        """
        Get daily returns for a ticker.

        Args:
            ticker: Stock ticker symbol
            period: Time period

        Returns:
            Series of daily returns or None
        """
        hist = self.get_historical(ticker, period)

        if hist is None or hist.empty:
            return None

        returns = hist["Close"].pct_change().dropna()
        return returns

    def get_market_returns(self, period: str = "1y", benchmark: str = "SPY") -> pd.Series | None:
        """
        Get market benchmark returns.

        Args:
            period: Time period
            benchmark: Benchmark ticker (default SPY)

        Returns:
            Series of benchmark returns or None
        """
        return self.get_returns(benchmark, period)

    def get_market_movers(self) -> dict[str, list[dict]]:
        """
        Get daily market gainers, losers, and most active stocks.

        Uses FMP API for accurate market-wide data.

        Returns:
            {
                "gainers": [...],
                "losers": [...],
                "actives": [...]
            }
        """
        try:
            from src.services.fmp_client import get_fmp_client

            fmp = get_fmp_client()

            if fmp.is_available:
                return fmp.get_market_movers()
        except Exception as e:
            logger.debug(f"FMP market movers not available: {e}")

        # Fallback: return empty
        return {"gainers": [], "losers": [], "actives": []}

    def get_sector_performance(self) -> list[dict]:
        """
        Get sector performance data.

        Returns list of sectors with performance metrics:
            [{"sector": "Technology", "changesPercentage": "1.23"}, ...]
        """
        try:
            from src.services.fmp_client import get_fmp_client

            fmp = get_fmp_client()

            if fmp.is_available:
                return fmp.get_sector_performance()
        except Exception as e:
            logger.debug(f"FMP sector performance not available: {e}")

        return []

    def get_earnings_calendar(
        self, from_date: str = None, to_date: str = None, symbol: str = None
    ) -> list[dict]:
        """
        Get upcoming earnings announcements.

        Args:
            from_date: Start date (YYYY-MM-DD)
            to_date: End date (YYYY-MM-DD)
            symbol: Filter by specific ticker

        Returns:
            List of upcoming earnings with dates and estimates
        """
        try:
            from src.services.fmp_client import get_fmp_client

            fmp = get_fmp_client()

            if fmp.is_available:
                # Default to next 7 days if no dates provided
                if not from_date:
                    from_date = datetime.now(UTC).strftime("%Y-%m-%d")
                if not to_date:
                    to_date = (datetime.now(UTC) + timedelta(days=7)).strftime("%Y-%m-%d")

                return fmp.get_earnings_calendar(from_date, to_date, symbol)
        except Exception as e:
            logger.debug(f"FMP earnings calendar not available: {e}")

        return []

    def get_stock_news(self, tickers: list[str] = None, limit: int = 20) -> list[dict]:
        """
        Get stock-related news articles.

        Args:
            tickers: List of tickers to filter by (optional)
            limit: Max articles to return

        Returns:
            List of news articles with title, url, publishedDate, etc.
        """
        try:
            from src.services.fmp_client import get_fmp_client

            fmp = get_fmp_client()

            if fmp.is_available:
                return fmp.get_stock_news(tickers, limit)
        except Exception as e:
            logger.debug(f"FMP stock news not available: {e}")

        return []

    def get_economic_calendar(self, from_date: str = None, to_date: str = None) -> list[dict]:
        """
        Get economic events calendar (FOMC, CPI, Jobs reports, etc.).

        Args:
            from_date: Start date (YYYY-MM-DD)
            to_date: End date (YYYY-MM-DD)

        Returns:
            List of economic events
        """
        try:
            from src.services.fmp_client import get_fmp_client

            fmp = get_fmp_client()

            if fmp.is_available:
                if not from_date:
                    from_date = datetime.now(UTC).strftime("%Y-%m-%d")
                if not to_date:
                    to_date = (datetime.now(UTC) + timedelta(days=30)).strftime("%Y-%m-%d")

                return fmp.get_economic_calendar(from_date, to_date)
        except Exception as e:
            logger.debug(f"FMP economic calendar not available: {e}")

        return []

    def get_bulk_quotes_fast(self, tickers: list[str]) -> list[dict]:
        """
        Get quotes for multiple tickers efficiently using FMP.

        FMP allows up to 50 tickers per request, much faster than yfinance.
        """
        try:
            from src.services.fmp_client import get_fmp_client

            fmp = get_fmp_client()

            if fmp.is_available and tickers:
                return fmp.get_bulk_quotes(tickers[:50])
        except Exception as e:
            logger.debug(f"FMP bulk quotes not available: {e}")

        # Fallback to yfinance
        return []

    def clear_cache(self) -> None:
        """Clear the data cache."""
        self._cache.clear()
        logger.info("Market data cache cleared")

    def get_cache_stats(self) -> dict:
        """Get cache statistics."""
        return self._cache.stats


# Global instance for convenience
market_data = MarketDataService()


# Convenience functions
def get_stock_info(ticker: str) -> StockInfo | None:
    """Get stock info (convenience wrapper)."""
    return market_data.get_stock_info(ticker)


def get_quote(ticker: str) -> StockQuote | None:
    """Get stock quote (convenience wrapper)."""
    return market_data.get_quote(ticker)


def get_historical(ticker: str, period: str = "1y") -> pd.DataFrame | None:
    """Get historical data (convenience wrapper)."""
    return market_data.get_historical(ticker, period)
