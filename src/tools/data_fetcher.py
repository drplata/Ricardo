"""
Data Fetcher Module

Fetches financial data from Yahoo Finance with caching and rate limiting.
Includes retry logic with exponential backoff for transient failures.
"""

import logging
import time

import yfinance as yf

from src.core.resilience import (
    TimeoutConfig,
    get_stock_cache,
    get_yfinance_limiter,
    rate_limited,
    timeout,
)

logger = logging.getLogger(__name__)

# Retry configuration
MAX_RETRIES = 3
BASE_DELAY = 1.0  # seconds
RETRYABLE_ERRORS = (ConnectionError, TimeoutError, OSError)

# Module-level cache and rate limiter
_cache = get_stock_cache()
_limiter = get_yfinance_limiter()


@timeout(TimeoutConfig.YFINANCE_TIMEOUT, error_message="Yahoo Finance request timed out")
@rate_limited(rate=2.0, burst=10, limiter=_limiter)
def _fetch_raw_ticker(ticker: str, period: str = "5y") -> dict | None:
    """Internal function that actually fetches data (rate limited + timeout)."""
    stock = yf.Ticker(ticker)
    return {
        "ticker": ticker,
        "info": stock.info,
        "history": stock.history(period=period),
        "dividends": stock.dividends,
        "splits": stock.splits,
    }


def fetch_ticker_data(ticker: str, use_cache: bool = True, cache_ttl: float = 300.0) -> dict:
    """
    Fetches financial data for a given ticker symbol using yfinance.

    Uses caching to avoid redundant API calls, rate limiting to prevent
    being blocked by Yahoo Finance, and retry with exponential backoff
    for transient failures.

    Args:
        ticker: The stock ticker symbol.
        use_cache: Whether to use cached data if available.
        cache_ttl: Cache time-to-live in seconds (default 5 minutes).

    Returns:
        Dictionary containing financial data for the ticker.
    """
    cache_key = f"ticker:{ticker}"

    # Try cache first
    if use_cache:
        cached_data = _cache.get(cache_key)
        if cached_data is not None:
            logger.debug(f"Cache hit for {ticker}")
            return cached_data

    # Fetch with rate limiting and retry with exponential backoff
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            data = _fetch_raw_ticker(ticker)

            if data and data.get("info"):
                _cache.set(cache_key, data, ttl=cache_ttl)
                return data
            else:
                logger.warning(f"No data returned for {ticker}")
                return {"ticker": ticker, "error": "No data available"}

        except RETRYABLE_ERRORS as e:
            last_error = e
            delay = BASE_DELAY * (2**attempt)  # Exponential backoff: 1s, 2s, 4s
            logger.warning(
                f"Retryable error for {ticker} (attempt {attempt + 1}/{MAX_RETRIES}): {e}. Retrying in {delay}s..."
            )
            # Sync sleep: fetch_ticker_data is sync and wraps blocking yfinance calls
            time.sleep(delay)

        except Exception as e:
            # Non-retryable error, fail immediately
            logger.error(f"Error fetching data for {ticker}: {e}")
            return {"ticker": ticker, "error": str(e)}

    # All retries exhausted
    logger.error(f"All {MAX_RETRIES} retries exhausted for {ticker}: {last_error}")
    return {"ticker": ticker, "error": str(last_error)}


def fetch_multiple_tickers_data(
    tickers: list[str], use_batch: bool = True, use_cache: bool = True
) -> list[dict]:
    """
    Fetches financial data for multiple ticker symbols.

    Uses yfinance batch fetching when possible for better performance.

    Args:
        tickers: List of stock ticker symbols.
        use_batch: Use batch API for history (faster).
        use_cache: Whether to use cached data.

    Returns:
        List of dictionaries containing financial data for each ticker.
    """
    if not tickers:
        return []

    results = []
    uncached_tickers = []

    # Check cache first
    if use_cache:
        for ticker in tickers:
            cached_data = _cache.get(f"ticker:{ticker}")
            if cached_data is not None:
                results.append(cached_data)
            else:
                uncached_tickers.append(ticker)
    else:
        uncached_tickers = list(tickers)

    # Fetch uncached tickers
    if uncached_tickers:
        if use_batch and len(uncached_tickers) > 1:
            # Batch fetch history (more efficient)
            try:
                _limiter.acquire()  # Rate limit the batch call
                batch_history = yf.download(
                    uncached_tickers, period="5y", group_by="ticker", progress=False, threads=True
                )

                for ticker in uncached_tickers:
                    try:
                        _limiter.acquire()  # Rate limit individual info calls
                        stock = yf.Ticker(ticker)

                        # Extract ticker's history from batch result
                        if len(
                            uncached_tickers
                        ) > 1 and ticker in batch_history.columns.get_level_values(0):
                            history = batch_history[ticker]
                        else:
                            history = batch_history

                        data = {
                            "ticker": ticker,
                            "info": stock.info,
                            "history": history,
                            "dividends": stock.dividends,
                            "splits": stock.splits,
                        }

                        if use_cache:
                            _cache.set(f"ticker:{ticker}", data)

                        results.append(data)

                    except Exception as e:
                        logger.error(f"Error fetching {ticker}: {e}")
                        results.append({"ticker": ticker, "error": str(e)})

            except Exception as e:
                logger.error(f"Batch fetch failed: {e}")
                # Fall back to individual fetches
                for ticker in uncached_tickers:
                    results.append(fetch_ticker_data(ticker, use_cache=use_cache))
        else:
            # Fetch individually
            for ticker in uncached_tickers:
                results.append(fetch_ticker_data(ticker, use_cache=use_cache))

    return results


def clear_cache() -> None:
    """Clear the data fetcher cache."""
    _cache.clear()
    logger.info("Data fetcher cache cleared")


def get_cache_stats() -> dict:
    """Get cache statistics."""
    return _cache.stats
