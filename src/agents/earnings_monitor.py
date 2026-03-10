"""
Earnings Monitor Agent

Background agent that monitors for new financial statement releases
and triggers fundamental analysis updates when needed.

Can be run as:
1. A scheduled task (cron job)
2. A background thread
3. A celery task
"""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Optional

from src.services.fmp_client import get_fmp_client
from src.services.fundamental_cache import FundamentalCacheService, get_fundamental_cache_service

logger = logging.getLogger(__name__)


def utc_now():
    """Return current UTC time (timezone-aware)."""
    return datetime.now(UTC)


@dataclass
class EarningsEvent:
    """Represents an earnings announcement event."""

    ticker: str
    earnings_date: datetime
    fiscal_year: int
    fiscal_quarter: str
    eps_estimated: float | None = None
    eps_actual: float | None = None
    revenue_estimated: float | None = None
    revenue_actual: float | None = None
    has_reported: bool = False

    @classmethod
    def from_fmp(cls, data: dict) -> Optional["EarningsEvent"]:
        """Create from FMP earnings calendar data."""
        try:
            date_str = data.get("date")
            if not date_str:
                return None

            earnings_date = datetime.strptime(date_str, "%Y-%m-%d")
            earnings_date = earnings_date.replace(tzinfo=UTC)

            return cls(
                ticker=data.get("symbol", "").upper(),
                earnings_date=earnings_date,
                fiscal_year=data.get("fiscalDateEnding", "")[:4]
                if data.get("fiscalDateEnding")
                else None,
                fiscal_quarter=f"Q{data.get('quarter', '')}" if data.get("quarter") else "",
                eps_estimated=data.get("epsEstimated"),
                eps_actual=data.get("eps"),
                revenue_estimated=data.get("revenueEstimated"),
                revenue_actual=data.get("revenue"),
                has_reported=data.get("eps") is not None,
            )
        except Exception as e:
            logger.debug(f"Error parsing earnings event: {e}")
            return None


class EarningsMonitorAgent:
    """
    Agent that monitors for new earnings releases and triggers analysis updates.

    Key features:
    - Fetches earnings calendar from FMP
    - Detects when new statements are available
    - Triggers refresh of fundamental analysis
    - Can be run continuously or as scheduled task
    """

    # Default watchlist (can be customized)
    DEFAULT_UNIVERSE = [
        # Top tech
        "AAPL",
        "MSFT",
        "GOOGL",
        "AMZN",
        "META",
        "NVDA",
        "TSLA",
        # Financials
        "JPM",
        "BAC",
        "WFC",
        "GS",
        "MS",
        "BRK.B",
        "V",
        "MA",
        # Healthcare
        "JNJ",
        "UNH",
        "PFE",
        "MRK",
        "ABBV",
        "LLY",
        # Consumer
        "WMT",
        "PG",
        "KO",
        "PEP",
        "COST",
        "HD",
        "MCD",
        # Industrial
        "CAT",
        "BA",
        "HON",
        "UNP",
        "RTX",
        # Energy
        "XOM",
        "CVX",
        "COP",
        # Communication
        "DIS",
        "NFLX",
        "CMCSA",
        "VZ",
        "T",
    ]

    def __init__(
        self, watchlist: list[str] = None, check_interval_hours: int = 24, max_workers: int = 5
    ):
        """
        Initialize the earnings monitor.

        Args:
            watchlist: List of tickers to monitor (defaults to top stocks)
            check_interval_hours: How often to check for new earnings
            max_workers: Max parallel workers for analysis
        """
        self.watchlist = watchlist or self.DEFAULT_UNIVERSE
        self.check_interval_hours = check_interval_hours
        self.max_workers = max_workers
        self.fmp = get_fmp_client()
        self._stop_event = threading.Event()
        self._is_running = False

    def fetch_upcoming_earnings(self, days_ahead: int = 14) -> list[EarningsEvent]:
        """
        Fetch upcoming earnings for watchlist tickers.

        Args:
            days_ahead: How many days to look ahead

        Returns:
            List of upcoming earnings events
        """
        if not self.fmp.is_available:
            logger.warning("FMP not available, cannot fetch earnings calendar")
            return []

        today = datetime.now(UTC).strftime("%Y-%m-%d")
        end_date = (datetime.now(UTC) + timedelta(days=days_ahead)).strftime("%Y-%m-%d")

        events = []
        try:
            earnings = self.fmp.get_earnings_calendar(from_date=today, to_date=end_date)

            # Filter to watchlist
            watchlist_upper = set(t.upper() for t in self.watchlist)

            for e in earnings:
                if e.get("symbol", "").upper() in watchlist_upper:
                    event = EarningsEvent.from_fmp(e)
                    if event:
                        events.append(event)

            logger.info(f"Found {len(events)} upcoming earnings in next {days_ahead} days")

        except Exception as e:
            logger.error(f"Error fetching earnings calendar: {e}")

        return events

    def fetch_recent_earnings(self, days_back: int = 7) -> list[EarningsEvent]:
        """
        Fetch recent earnings that may need analysis update.

        Args:
            days_back: How many days to look back

        Returns:
            List of recent earnings events
        """
        if not self.fmp.is_available:
            logger.warning("FMP not available, cannot fetch earnings calendar")
            return []

        today = datetime.now(UTC).strftime("%Y-%m-%d")
        start_date = (datetime.now(UTC) - timedelta(days=days_back)).strftime("%Y-%m-%d")

        events = []
        try:
            earnings = self.fmp.get_earnings_calendar(from_date=start_date, to_date=today)

            # Filter to watchlist and reported earnings
            watchlist_upper = set(t.upper() for t in self.watchlist)

            for e in earnings:
                if e.get("symbol", "").upper() in watchlist_upper:
                    event = EarningsEvent.from_fmp(e)
                    if event and event.has_reported:
                        events.append(event)

            logger.info(f"Found {len(events)} recent earnings in last {days_back} days")

        except Exception as e:
            logger.error(f"Error fetching recent earnings: {e}")

        return events

    def check_and_refresh(self) -> dict[str, bool]:
        """
        Check all watchlist tickers and refresh analysis where needed.

        Returns:
            Dict mapping ticker -> was_refreshed
        """
        results = {}
        cache_service = get_fundamental_cache_service()

        # Get tickers needing refresh based on earnings
        tickers_to_refresh = set()

        # Check recent earnings (last 7 days)
        recent_earnings = self.fetch_recent_earnings(days_back=7)
        for event in recent_earnings:
            needs_update, _ = cache_service.check_for_new_statements(event.ticker)
            if needs_update:
                tickers_to_refresh.add(event.ticker)

        # Also check tickers marked for refresh in cache
        db_refresh_needed = cache_service.get_tickers_needing_refresh(limit=50)
        tickers_to_refresh.update(db_refresh_needed)

        logger.info(f"Found {len(tickers_to_refresh)} tickers needing refresh")

        if not tickers_to_refresh:
            return results

        # Import here to avoid circular import
        from src.agents.fundamental_analyst import FundamentalAnalyst

        # Run analysis in parallel
        analyst = FundamentalAnalyst()

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {}
            for ticker in tickers_to_refresh:
                future = executor.submit(self._refresh_single, ticker, analyst, cache_service)
                futures[future] = ticker

            for future in as_completed(futures):
                ticker = futures[future]
                try:
                    was_refreshed = future.result()
                    results[ticker] = was_refreshed
                except Exception as e:
                    logger.error(f"Error refreshing {ticker}: {e}")
                    results[ticker] = False

        logger.info(f"Refreshed {sum(1 for v in results.values() if v)} tickers")
        return results

    def _refresh_single(self, ticker: str, analyst, cache_service: FundamentalCacheService) -> bool:
        """Refresh analysis for a single ticker."""
        try:
            logger.info(f"Refreshing fundamental analysis for {ticker}")

            # Run analysis
            analysis = analyst.analyze(ticker)

            # Get fiscal info
            fiscal_info = cache_service.get_latest_fiscal_info(ticker)

            # Convert analysis to dict
            analysis_dict = {
                "ticker": analysis.ticker,
                "current_price": analysis.current_price,
                "intrinsic_value": analysis.intrinsic_value,
                "dcf_value": analysis.dcf_value,
                "fmp_dcf_value": analysis.fmp_dcf_value,
                "ddm_value": analysis.ddm_value,
                "comparable_value": analysis.comparable_value,
                "residual_income_value": analysis.residual_income_value,
                "company_rating": analysis.company_rating,
                "rating_recommendation": analysis.rating_recommendation,
                "analyst_target": analysis.analyst_target,
                "analyst_count": analysis.analyst_count,
                "confidence": analysis.confidence,
                "verdict": analysis.verdict,
                "undervalued": analysis.undervalued,
                "upside_potential": analysis.upside_potential,
                "ratios": analysis.ratios,
                "errors": analysis.errors,
            }

            # Save to cache
            cache_service.save_analysis_to_cache(ticker, analysis_dict, fiscal_info)

            return True

        except Exception as e:
            logger.error(f"Error analyzing {ticker}: {e}")
            return False

    def run_once(self) -> dict[str, bool]:
        """
        Run a single check and refresh cycle.

        Use this for scheduled tasks (cron, etc.)
        """
        logger.info("Starting earnings monitor check...")
        start = time.time()

        results = self.check_and_refresh()

        elapsed = time.time() - start
        logger.info(f"Earnings monitor check completed in {elapsed:.1f}s")

        return results

    def run_continuous(self):
        """
        Run the monitor continuously in a background loop.

        Call stop() to gracefully stop the loop.
        """
        self._is_running = True
        self._stop_event.clear()

        logger.info(
            f"Starting continuous earnings monitor (interval: {self.check_interval_hours}h)"
        )

        while not self._stop_event.is_set():
            try:
                self.run_once()
            except Exception as e:
                logger.error(f"Error in earnings monitor: {e}")

            # Wait for next check
            logger.info(f"Next check in {self.check_interval_hours} hours")
            self._stop_event.wait(self.check_interval_hours * 3600)

        self._is_running = False
        logger.info("Earnings monitor stopped")

    def stop(self):
        """Stop the continuous monitor."""
        logger.info("Stopping earnings monitor...")
        self._stop_event.set()

    @property
    def is_running(self) -> bool:
        """Check if monitor is currently running."""
        return self._is_running


def start_earnings_monitor_background(
    watchlist: list[str] = None, check_interval_hours: int = 24
) -> EarningsMonitorAgent:
    """
    Start the earnings monitor in a background thread.

    Returns the agent instance (call agent.stop() to stop).
    """
    agent = EarningsMonitorAgent(watchlist=watchlist, check_interval_hours=check_interval_hours)

    thread = threading.Thread(target=agent.run_continuous, name="EarningsMonitor", daemon=True)
    thread.start()

    return agent


# CLI interface for manual runs
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Earnings Monitor Agent")
    parser.add_argument(
        "--mode",
        choices=["check", "continuous", "upcoming"],
        default="check",
        help="Run mode: check (single), continuous, or upcoming (show calendar)",
    )
    parser.add_argument("--days", type=int, default=14, help="Days ahead/back to check")
    parser.add_argument(
        "--interval", type=int, default=24, help="Check interval in hours (for continuous mode)"
    )

    args = parser.parse_args()

    # Setup logging
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    agent = EarningsMonitorAgent(check_interval_hours=args.interval)

    if args.mode == "check":
        results = agent.run_once()
        print(f"\nRefreshed {sum(1 for v in results.values() if v)} tickers:")
        for ticker, refreshed in sorted(results.items()):
            status = "✓" if refreshed else "✗"
            print(f"  {status} {ticker}")

    elif args.mode == "upcoming":
        print(f"\nUpcoming earnings (next {args.days} days):")
        events = agent.fetch_upcoming_earnings(days_ahead=args.days)
        for event in sorted(events, key=lambda e: e.earnings_date):
            print(
                f"  {event.earnings_date.strftime('%Y-%m-%d')} - {event.ticker} ({event.fiscal_quarter})"
            )

    elif args.mode == "continuous":
        print("Starting continuous monitor (Ctrl+C to stop)...")
        try:
            agent.run_continuous()
        except KeyboardInterrupt:
            agent.stop()
