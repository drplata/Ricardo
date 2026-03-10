"""
Market Data Tasks

Background tasks for fetching and processing market data.
"""

import logging
from datetime import UTC, datetime

from src.core.celery_app import celery_task, task_tracker

logger = logging.getLogger(__name__)


@celery_task(name="src.tasks.market_tasks.update_active_quotes", bind=True)
def update_active_quotes(self) -> dict:
    """
    Update quotes for all symbols with active subscriptions.

    Scheduled to run every minute during market hours.
    """
    from src.services.websocket_service import get_websocket_service

    logger.debug("Updating active quotes")

    try:
        ws_service = get_websocket_service()

        # Get symbols with active subscribers
        symbols = ws_service.manager.get_subscribed_symbols()

        if not symbols:
            return {"symbols_updated": 0, "updated_at": datetime.now(UTC).isoformat()}

        # Fetch latest prices (would use yfinance or data providers)
        # For now, just return the count

        return {
            "symbols_updated": len(symbols),
            "symbols": symbols[:20],  # First 20 for logging
            "updated_at": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"Quote update failed: {e}")
        raise


@celery_task(name="src.tasks.market_tasks.fetch_market_data", bind=True, max_retries=3)
def fetch_market_data(
    self,
    symbol: str,
    period: str = "1d",
    interval: str = "1m",
) -> dict:
    """
    Fetch historical market data for a symbol.

    Uses yfinance for historical data.
    """
    logger.info(f"Fetching market data for {symbol}: {period}, {interval}")

    try:
        import yfinance as yf

        ticker = yf.Ticker(symbol)
        hist = ticker.history(period=period, interval=interval)

        if hist.empty:
            return {"symbol": symbol, "data": None, "error": "No data available"}

        # Convert to list of dicts
        data = hist.reset_index().to_dict(orient="records")

        return {
            "symbol": symbol,
            "period": period,
            "interval": interval,
            "data_points": len(data),
            "fetched_at": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"Market data fetch failed for {symbol}: {e}")
        raise self.retry(exc=e, countdown=30)


@celery_task(name="src.tasks.market_tasks.refresh_fundamental_cache", bind=True)
def refresh_fundamental_cache(self) -> dict:
    """
    Refresh the fundamental data cache for all tracked stocks.

    Scheduled to run daily at 6 AM UTC.
    """
    task_id = self.request.id
    task_tracker.update_status(task_id, "STARTED")

    logger.info("Starting fundamental cache refresh")

    try:
        from scripts.refresh_fundamental_cache import refresh_cache

        result = refresh_cache()

        task_tracker.update_status(task_id, "SUCCESS", result=result)
        logger.info(f"Fundamental cache refresh complete: {result}")

        return result

    except Exception as e:
        logger.error(f"Fundamental cache refresh failed: {e}")
        task_tracker.update_status(task_id, "FAILURE", error=str(e))
        raise


@celery_task(name="src.tasks.market_tasks.fetch_news", bind=True)
def fetch_news(
    self,
    symbols: list[str] | None = None,
    limit: int = 50,
) -> dict:
    """
    Fetch latest news for symbols or general market news.

    Uses Finnhub or similar news API.
    """
    logger.info(f"Fetching news for {len(symbols) if symbols else 'market'}")

    try:
        # In production, would use Finnhub, Alpha Vantage, etc.

        news_items = []

        return {
            "symbols": symbols,
            "news_count": len(news_items),
            "fetched_at": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"News fetch failed: {e}")
        raise


@celery_task(name="src.tasks.market_tasks.update_market_status", bind=True)
def update_market_status(self) -> dict:
    """
    Update market status (open/closed) and publish to subscribers.
    """

    try:
        # Determine market status based on current time
        now = datetime.now(UTC)
        hour = now.hour
        weekday = now.weekday()

        # Simple check: US markets open M-F 14:30-21:00 UTC (9:30 AM - 4:00 PM ET)
        is_open = (
            weekday < 5  # Monday-Friday
            and 14 <= hour < 21  # Simplified hours
        )

        status = {
            "us_market": {
                "is_open": is_open,
                "next_open": None,
                "next_close": None,
            },
            "updated_at": now.isoformat(),
        }

        # Broadcast to news channel subscribers
        # ws_service = get_websocket_service()
        # ...broadcast logic...

        return status

    except Exception as e:
        logger.error(f"Market status update failed: {e}")
        raise


@celery_task(name="src.tasks.market_tasks.validate_universe", bind=True)
def validate_universe(
    self,
    universe_name: str = "sp500",
) -> dict:
    """
    Validate a stock universe (check for delisted, changed tickers, etc.).

    Scheduled to run weekly.
    """
    task_id = self.request.id
    task_tracker.update_status(task_id, "STARTED")

    logger.info(f"Validating universe: {universe_name}")

    try:
        from scripts.validate_universe import validate_universe_file

        result = validate_universe_file(universe_name)

        task_tracker.update_status(task_id, "SUCCESS", result=result)
        return result

    except Exception as e:
        logger.error(f"Universe validation failed: {e}")
        task_tracker.update_status(task_id, "FAILURE", error=str(e))
        raise


@celery_task(name="src.tasks.market_tasks.fetch_earnings_calendar", bind=True)
def fetch_earnings_calendar(
    self,
    days_ahead: int = 14,
) -> dict:
    """
    Fetch upcoming earnings dates for tracked stocks.

    Creates alerts for users holding those stocks.
    """
    logger.info(f"Fetching earnings calendar for next {days_ahead} days")

    try:
        # In production, would use earnings calendar API

        earnings = []

        return {
            "days_ahead": days_ahead,
            "earnings_count": len(earnings),
            "fetched_at": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"Earnings calendar fetch failed: {e}")
        raise
