#!/usr/bin/env python3
"""
Refresh Stock Universes from FMP

Updates the SP500, NASDAQ100, and other stock universes using
real-time constituent data from Financial Modeling Prep API.

Run periodically (weekly/monthly) to keep universes current.

Usage:
    python scripts/refresh_universes.py
    python scripts/refresh_universes.py --universe sp500
"""

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.services.fmp_client import get_fmp_client

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# Universe file paths
UNIVERSES_DIR = Path(__file__).parent.parent / "data" / "universes"


def refresh_sp500():
    """Refresh S&P 500 constituents from FMP."""
    fmp = get_fmp_client()
    if not fmp.is_available:
        logger.error("FMP API key not configured")
        return False

    logger.info("Fetching S&P 500 constituents from FMP...")
    constituents = fmp.get_sp500_constituents()

    if not constituents:
        logger.error("Failed to fetch S&P 500 constituents")
        return False

    # Format data
    stocks = []
    for c in constituents:
        stocks.append(
            {
                "ticker": c.get("symbol"),
                "name": c.get("name"),
                "sector": c.get("sector"),
                "subSector": c.get("subSector"),
                "headQuarter": c.get("headQuarter"),
                "dateAdded": c.get("dateAdded"),
                "cik": c.get("cik"),
                "founded": c.get("founded"),
            }
        )

    # Sort by ticker
    stocks.sort(key=lambda x: x["ticker"])

    # Save to file
    output = {
        "name": "S&P 500",
        "description": "Standard & Poor's 500 Index constituents",
        "updated_at": datetime.now().isoformat(),
        "source": "Financial Modeling Prep API",
        "count": len(stocks),
        "stocks": stocks,
    }

    output_path = UNIVERSES_DIR / "sp500.json"
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)

    logger.info(f"✓ Updated SP500: {len(stocks)} stocks -> {output_path}")
    return True


def refresh_nasdaq100():
    """Refresh NASDAQ 100 constituents from FMP."""
    fmp = get_fmp_client()
    if not fmp.is_available:
        logger.error("FMP API key not configured")
        return False

    logger.info("Fetching NASDAQ 100 constituents from FMP...")
    constituents = fmp.get_nasdaq_constituents()

    if not constituents:
        logger.error("Failed to fetch NASDAQ 100 constituents")
        return False

    stocks = []
    for c in constituents:
        stocks.append(
            {
                "ticker": c.get("symbol"),
                "name": c.get("name"),
                "sector": c.get("sector"),
                "subSector": c.get("subSector"),
                "headQuarter": c.get("headQuarter"),
            }
        )

    stocks.sort(key=lambda x: x["ticker"])

    output = {
        "name": "NASDAQ 100",
        "description": "NASDAQ 100 Index constituents",
        "updated_at": datetime.now().isoformat(),
        "source": "Financial Modeling Prep API",
        "count": len(stocks),
        "stocks": stocks,
    }

    output_path = UNIVERSES_DIR / "nasdaq100.json"
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)

    logger.info(f"✓ Updated NASDAQ100: {len(stocks)} stocks -> {output_path}")
    return True


def refresh_dow_jones():
    """Refresh Dow Jones constituents from FMP."""
    fmp = get_fmp_client()
    if not fmp.is_available:
        logger.error("FMP API key not configured")
        return False

    logger.info("Fetching Dow Jones constituents from FMP...")
    constituents = fmp.get_dowjones_constituents()

    if not constituents:
        logger.error("Failed to fetch Dow Jones constituents")
        return False

    stocks = []
    for c in constituents:
        stocks.append(
            {
                "ticker": c.get("symbol"),
                "name": c.get("name"),
                "sector": c.get("sector"),
                "subSector": c.get("subSector"),
                "headQuarter": c.get("headQuarter"),
            }
        )

    stocks.sort(key=lambda x: x["ticker"])

    output = {
        "name": "Dow Jones Industrial Average",
        "description": "DJIA constituents",
        "updated_at": datetime.now().isoformat(),
        "source": "Financial Modeling Prep API",
        "count": len(stocks),
        "stocks": stocks,
    }

    output_path = UNIVERSES_DIR / "dow30.json"
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)

    logger.info(f"✓ Updated DOW30: {len(stocks)} stocks -> {output_path}")
    return True


def refresh_sp100():
    """Generate SP100 from top 100 SP500 by market cap."""
    fmp = get_fmp_client()
    if not fmp.is_available:
        logger.error("FMP API key not configured")
        return False

    logger.info("Generating SP100 (top 100 S&P 500 by market cap)...")

    # Get full SP500
    constituents = fmp.get_sp500_constituents()
    if not constituents:
        logger.error("Failed to fetch S&P 500 constituents")
        return False

    # Get market caps for sorting
    tickers = [c.get("symbol") for c in constituents[:200]]  # Check top 200

    # Fetch quotes in batches of 50
    stocks_with_cap = []
    for i in range(0, len(tickers), 50):
        batch = tickers[i : i + 50]
        quotes = fmp.get_bulk_quotes(batch)

        for q in quotes:
            if q.get("marketCap"):
                stocks_with_cap.append(
                    {
                        "ticker": q.get("symbol"),
                        "name": q.get("name"),
                        "sector": next(
                            (
                                c.get("sector")
                                for c in constituents
                                if c.get("symbol") == q.get("symbol")
                            ),
                            "Unknown",
                        ),
                        "marketCap": q.get("marketCap"),
                    }
                )

    # Sort by market cap and take top 100
    stocks_with_cap.sort(key=lambda x: x.get("marketCap", 0), reverse=True)
    top100 = stocks_with_cap[:100]

    # Format output
    stocks = []
    for s in top100:
        stocks.append(
            {
                "ticker": s["ticker"],
                "name": s["name"],
                "sector": s["sector"],
                "marketCap": s["marketCap"],
            }
        )

    output = {
        "name": "S&P 100",
        "description": "Top 100 S&P 500 companies by market cap",
        "updated_at": datetime.now().isoformat(),
        "source": "Financial Modeling Prep API",
        "count": len(stocks),
        "stocks": stocks,
    }

    output_path = UNIVERSES_DIR / "sp100.json"
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)

    logger.info(f"✓ Updated SP100: {len(stocks)} stocks -> {output_path}")
    return True


def main():
    parser = argparse.ArgumentParser(description="Refresh stock universes from FMP API")
    parser.add_argument(
        "--universe",
        choices=["sp500", "nasdaq100", "dow30", "sp100", "all"],
        default="all",
        help="Which universe to refresh",
    )
    args = parser.parse_args()

    # Ensure universes directory exists
    UNIVERSES_DIR.mkdir(parents=True, exist_ok=True)

    fmp = get_fmp_client()
    if not fmp.is_available:
        print("❌ FMP_API_KEY not configured. Set it in your .env file.")
        print("   Get a free key at: https://financialmodelingprep.com/")
        sys.exit(1)

    success = True

    if args.universe in ["sp500", "all"]:
        success = refresh_sp500() and success

    if args.universe in ["nasdaq100", "all"]:
        success = refresh_nasdaq100() and success

    if args.universe in ["dow30", "all"]:
        success = refresh_dow_jones() and success

    if args.universe in ["sp100", "all"]:
        success = refresh_sp100() and success

    if success:
        print("\n✅ Universe refresh completed successfully!")
    else:
        print("\n⚠️ Some updates failed. Check logs for details.")
        sys.exit(1)


if __name__ == "__main__":
    main()
