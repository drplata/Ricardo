#!/usr/bin/env python3
"""
Fundamental Analysis Cache Management Script

Provides CLI commands for:
- Initializing the cache for watchlist stocks
- Refreshing stale/outdated entries
- Checking earnings calendar
- Running the earnings monitor

Usage:
    python scripts/refresh_fundamental_cache.py init --universe sp500
    python scripts/refresh_fundamental_cache.py refresh --ticker AAPL
    python scripts/refresh_fundamental_cache.py refresh-all
    python scripts/refresh_fundamental_cache.py earnings --days 14
    python scripts/refresh_fundamental_cache.py monitor --continuous
"""

import argparse
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agents.earnings_monitor import EarningsMonitorAgent
from src.agents.fundamental_analyst import FundamentalAnalyst
from src.database.connection import get_db_session, init_db
from src.services.fundamental_cache import (
    FundamentalAnalysisCache,
    get_fundamental_cache_service,
)

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


# Stock universes
UNIVERSES = {
    "sp500_top": [
        "AAPL",
        "MSFT",
        "AMZN",
        "NVDA",
        "GOOGL",
        "META",
        "TSLA",
        "BRK.B",
        "UNH",
        "JNJ",
        "V",
        "XOM",
        "JPM",
        "WMT",
        "MA",
        "PG",
        "HD",
        "CVX",
        "LLY",
        "MRK",
        "ABBV",
        "PFE",
        "KO",
        "PEP",
        "COST",
        "TMO",
        "AVGO",
        "MCD",
        "DIS",
        "CSCO",
    ],
    "nasdaq_top": [
        "AAPL",
        "MSFT",
        "AMZN",
        "NVDA",
        "GOOGL",
        "META",
        "TSLA",
        "AVGO",
        "COST",
        "CSCO",
        "ADBE",
        "PEP",
        "NFLX",
        "AMD",
        "INTC",
        "CMCSA",
        "TMUS",
        "INTU",
        "TXN",
        "AMGN",
    ],
    "blue_chip": [
        "AAPL",
        "MSFT",
        "JNJ",
        "JPM",
        "V",
        "PG",
        "UNH",
        "HD",
        "MA",
        "DIS",
        "VZ",
        "MRK",
        "KO",
        "PFE",
        "WMT",
        "CSCO",
        "XOM",
        "CVX",
        "IBM",
        "MMM",
    ],
    "growth": [
        "NVDA",
        "TSLA",
        "AMD",
        "CRM",
        "NOW",
        "SNOW",
        "DDOG",
        "NET",
        "CRWD",
        "ZS",
        "SHOP",
        "SQ",
        "PYPL",
        "ROKU",
        "TTD",
        "U",
        "RBLX",
        "COIN",
        "ABNB",
        "DASH",
    ],
    "dividend": [
        "JNJ",
        "PG",
        "KO",
        "PEP",
        "VZ",
        "T",
        "MO",
        "PM",
        "XOM",
        "CVX",
        "MMM",
        "IBM",
        "ABBV",
        "MRK",
        "PFE",
        "CAT",
        "EMR",
        "CLX",
        "SYY",
        "KMB",
    ],
    "tech_mega": [
        "AAPL",
        "MSFT",
        "GOOGL",
        "AMZN",
        "META",
        "NVDA",
        "TSLA",
    ],
}


def init_cache(universe: str, max_workers: int = 3):
    """Initialize cache with stocks from a universe."""
    if universe not in UNIVERSES:
        logger.error(f"Unknown universe: {universe}. Available: {list(UNIVERSES.keys())}")
        return

    tickers = UNIVERSES[universe]
    logger.info(f"Initializing cache for {len(tickers)} tickers from {universe}")

    cache_service = get_fundamental_cache_service()
    analyst = FundamentalAnalyst()

    success_count = 0
    error_count = 0

    def process_ticker(ticker: str):
        try:
            logger.info(f"Analyzing {ticker}...")
            analysis = analyst.analyze(ticker)
            fiscal_info = cache_service.get_latest_fiscal_info(ticker)
            cache_service.save_analysis_to_cache(
                ticker=ticker, analysis_data=analysis.to_dict(), fiscal_info=fiscal_info
            )
            return True, ticker, None
        except Exception as e:
            return False, ticker, str(e)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(process_ticker, t): t for t in tickers}

        for future in as_completed(futures):
            success, ticker, error = future.result()
            if success:
                success_count += 1
                logger.info(f"✓ Cached {ticker}")
            else:
                error_count += 1
                logger.error(f"✗ Failed {ticker}: {error}")

    logger.info(f"\nCompleted: {success_count} success, {error_count} errors")


def refresh_ticker(ticker: str, force: bool = False):
    """Refresh cache for a single ticker."""
    ticker = ticker.upper()
    logger.info(f"Refreshing fundamental analysis for {ticker}...")

    cache_service = get_fundamental_cache_service()
    analyst = FundamentalAnalyst()

    if not force:
        # Check if refresh is needed
        needs_update, fiscal_info = cache_service.check_for_new_statements(ticker)
        if not needs_update:
            cached = cache_service.get_cached_analysis(ticker)
            if cached:
                logger.info(
                    f"Cache is up-to-date for {ticker} (last analyzed: {cached.last_full_analysis_at})"
                )
                return

    try:
        analysis = analyst.analyze(ticker)
        fiscal_info = cache_service.get_latest_fiscal_info(ticker)
        cache_service.save_analysis_to_cache(
            ticker=ticker, analysis_data=analysis.to_dict(), fiscal_info=fiscal_info
        )

        logger.info(f"✓ Refreshed {ticker}")
        logger.info(f"  Intrinsic Value: ${analysis.intrinsic_value:.2f}")
        logger.info(f"  Current Price: ${analysis.current_price:.2f}")
        logger.info(f"  Verdict: {analysis.verdict}")
        logger.info(f"  Confidence: {analysis.confidence:.1f}%")

    except Exception as e:
        logger.error(f"Error refreshing {ticker}: {e}")


def refresh_all(max_workers: int = 3):
    """Refresh all tickers that need updating."""
    logger.info("Checking for tickers needing refresh...")

    cache_service = get_fundamental_cache_service()
    tickers = cache_service.get_tickers_needing_refresh(limit=100)

    if not tickers:
        logger.info("No tickers need refreshing")
        return

    logger.info(f"Found {len(tickers)} tickers needing refresh")

    agent = EarningsMonitorAgent(watchlist=tickers, max_workers=max_workers)
    results = agent.run_once()

    refreshed = sum(1 for v in results.values() if v)
    logger.info(f"Refreshed {refreshed}/{len(results)} tickers")


def show_earnings(days: int = 14, universe: str | None = None):
    """Show upcoming earnings calendar."""
    watchlist = UNIVERSES.get(universe, []) if universe else None

    agent = EarningsMonitorAgent(watchlist=watchlist) if watchlist else EarningsMonitorAgent()
    events = agent.fetch_upcoming_earnings(days_ahead=days)

    if not events:
        logger.info(f"No earnings found in next {days} days")
        return

    print(f"\n📅 Upcoming Earnings (next {days} days):")
    print("-" * 60)

    # Group by date
    by_date = {}
    for event in events:
        date_str = event.earnings_date.strftime("%Y-%m-%d")
        if date_str not in by_date:
            by_date[date_str] = []
        by_date[date_str].append(event)

    for date_str in sorted(by_date.keys()):
        print(f"\n{date_str}:")
        for event in sorted(by_date[date_str], key=lambda e: e.ticker):
            est_str = f" (Est EPS: ${event.eps_estimated:.2f})" if event.eps_estimated else ""
            print(f"  • {event.ticker} - {event.fiscal_quarter}{est_str}")

    print()


def show_cache_status(ticker: str | None = None):
    """Show cache status for tickers."""
    session = next(get_db_session())

    if ticker:
        # Show single ticker
        cached = (
            session.query(FundamentalAnalysisCache)
            .filter(FundamentalAnalysisCache.ticker == ticker.upper())
            .first()
        )

        if not cached:
            print(f"No cache entry for {ticker}")
            return

        print(f"\n📊 Cache Status for {ticker}:")
        print("-" * 50)
        print(
            f"  Intrinsic Value: ${cached.intrinsic_value:.2f}"
            if cached.intrinsic_value
            else "  Intrinsic Value: N/A"
        )
        print(
            f"  Current Price: ${cached.current_price:.2f}"
            if cached.current_price
            else "  Current Price: N/A"
        )
        print(f"  Verdict: {cached.verdict}")
        print(
            f"  Confidence: {cached.confidence:.1f}%" if cached.confidence else "  Confidence: N/A"
        )
        print(f"  Rating: {cached.company_rating or 'N/A'}")
        print(f"  Last Fiscal Period: {cached.last_fiscal_year} {cached.last_fiscal_quarter or ''}")
        print(f"  Last Full Analysis: {cached.last_full_analysis_at}")
        print(f"  Needs Refresh: {cached.needs_refresh}")
        print()
    else:
        # Show summary
        total = session.query(FundamentalAnalysisCache).count()
        needs_refresh = (
            session.query(FundamentalAnalysisCache)
            .filter(FundamentalAnalysisCache.needs_refresh.is_(True))
            .count()
        )

        print("\n📊 Cache Summary:")
        print("-" * 50)
        print(f"  Total cached tickers: {total}")
        print(f"  Needing refresh: {needs_refresh}")

        # Show recent entries
        recent = (
            session.query(FundamentalAnalysisCache)
            .order_by(FundamentalAnalysisCache.updated_at.desc())
            .limit(10)
            .all()
        )

        if recent:
            print("\n  Recent entries:")
            for entry in recent:
                age = ""
                if entry.updated_at:
                    now = datetime.now(UTC)
                    if entry.updated_at.tzinfo is None:
                        entry.updated_at = entry.updated_at.replace(tzinfo=UTC)
                    delta = now - entry.updated_at
                    age = f"({delta.days}d ago)" if delta.days > 0 else "(today)"
                print(f"    • {entry.ticker}: {entry.verdict or 'N/A'} {age}")
        print()


def run_monitor(continuous: bool = False, interval: int = 24):
    """Run the earnings monitor."""
    agent = EarningsMonitorAgent(check_interval_hours=interval)

    if continuous:
        logger.info(f"Starting continuous monitor (interval: {interval}h)")
        logger.info("Press Ctrl+C to stop")
        try:
            agent.run_continuous()
        except KeyboardInterrupt:
            agent.stop()
    else:
        agent.run_once()


def main():
    parser = argparse.ArgumentParser(
        description="Fundamental Analysis Cache Management",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s init --universe sp500_top      Initialize cache with S&P 500 top stocks
  %(prog)s refresh --ticker AAPL          Refresh single ticker
  %(prog)s refresh --ticker AAPL --force  Force refresh even if not needed
  %(prog)s refresh-all                    Refresh all stale entries
  %(prog)s earnings --days 14             Show upcoming earnings
  %(prog)s status                         Show cache status summary
  %(prog)s status --ticker AAPL           Show cache status for ticker
  %(prog)s monitor                        Run earnings monitor once
  %(prog)s monitor --continuous           Run monitor continuously
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Init command
    init_parser = subparsers.add_parser("init", help="Initialize cache with universe")
    init_parser.add_argument(
        "--universe",
        "-u",
        choices=list(UNIVERSES.keys()),
        default="sp500_top",
        help="Stock universe to cache",
    )
    init_parser.add_argument("--workers", "-w", type=int, default=3, help="Max parallel workers")

    # Refresh command
    refresh_parser = subparsers.add_parser("refresh", help="Refresh ticker cache")
    refresh_parser.add_argument("--ticker", "-t", required=True, help="Ticker symbol to refresh")
    refresh_parser.add_argument(
        "--force", "-f", action="store_true", help="Force refresh even if not needed"
    )

    # Refresh-all command
    refresh_all_parser = subparsers.add_parser("refresh-all", help="Refresh all stale entries")
    refresh_all_parser.add_argument(
        "--workers", "-w", type=int, default=3, help="Max parallel workers"
    )

    # Earnings command
    earnings_parser = subparsers.add_parser("earnings", help="Show upcoming earnings")
    earnings_parser.add_argument("--days", "-d", type=int, default=14, help="Days to look ahead")
    earnings_parser.add_argument(
        "--universe", "-u", choices=list(UNIVERSES.keys()), help="Filter to specific universe"
    )

    # Status command
    status_parser = subparsers.add_parser("status", help="Show cache status")
    status_parser.add_argument("--ticker", "-t", help="Show status for specific ticker")

    # Monitor command
    monitor_parser = subparsers.add_parser("monitor", help="Run earnings monitor")
    monitor_parser.add_argument("--continuous", "-c", action="store_true", help="Run continuously")
    monitor_parser.add_argument(
        "--interval", "-i", type=int, default=24, help="Check interval in hours"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    # Initialize database
    init_db()

    # Execute command
    if args.command == "init":
        init_cache(args.universe, args.workers)
    elif args.command == "refresh":
        refresh_ticker(args.ticker, args.force)
    elif args.command == "refresh-all":
        refresh_all(args.workers)
    elif args.command == "earnings":
        show_earnings(args.days, args.universe)
    elif args.command == "status":
        show_cache_status(args.ticker)
    elif args.command == "monitor":
        run_monitor(args.continuous, args.interval)


if __name__ == "__main__":
    main()
