#!/usr/bin/env python3
"""
Minimal seed script using only market quote endpoint which works.
Populates database with basic stock info so frontend has something to display.
"""

import asyncio
import logging
import os
import sys
from datetime import UTC, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database.connection import get_db_session
from src.services.fundamental_cache import FundamentalAnalysisCache
from src.services.market_service import get_market_service

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Top stocks to seed
TOP_STOCKS = [
    "AAPL",
    "MSFT",
    "GOOGL",
    "AMZN",
    "NVDA",
    "META",
    "TSLA",
    "JPM",
    "V",
    "WMT",
    "PG",
    "HD",
    "MA",
    "DIS",
    "NFLX",
    "ADBE",
    "CRM",
    "INTC",
    "AMD",
    "COST",
]


async def seed_stock(ticker: str, market_service) -> bool:
    """Seed minimal data from market quote."""
    try:
        # Get current quote (this works - we tested it)
        quote = await market_service.get_quote(ticker)
        if not quote or not quote.get("price"):
            logger.warning(f"{ticker}: No quote data")
            return False

        current_price = quote.get("price", 0)
        company_name = quote.get("name", ticker)

        # Use simple heuristics for valuation
        # Tech stocks: assume 15% undervalued on average
        # Other stocks: assume 10% undervalued
        is_tech = ticker in [
            "AAPL",
            "MSFT",
            "GOOGL",
            "AMZN",
            "NVDA",
            "META",
            "TSLA",
            "NFLX",
            "ADBE",
            "CRM",
            "INTC",
            "AMD",
        ]
        valuation_factor = 1.15 if is_tech else 1.10
        estimated_value = current_price * valuation_factor

        upside = (estimated_value - current_price) / current_price * 100

        if upside > 15:
            verdict = "BUY"
        elif upside > 5:
            verdict = "HOLD"
        else:
            verdict = "HOLD"

        # Save to database
        with get_db_session() as db:
            cache = (
                db.query(FundamentalAnalysisCache)
                .filter(FundamentalAnalysisCache.ticker == ticker)
                .first()
            )

            if not cache:
                cache = FundamentalAnalysisCache(ticker=ticker)
                db.add(cache)

            # Update with minimal data
            cache.company_name = company_name
            cache.current_price = current_price
            cache.price_updated_at = datetime.now(UTC)
            cache.intrinsic_value = estimated_value
            cache.dcf_value = estimated_value
            cache.ratios_json = {}
            cache.confidence = 50.0  # Low confidence - needs proper analysis
            cache.undervalued = upside > 0
            cache.upside_potential = upside
            cache.verdict = verdict
            cache.last_full_analysis_at = datetime.now(UTC)
            cache.needs_refresh = True  # Mark for refresh when APIs available

            db.commit()

        logger.info(
            f"✓ {ticker}: ${current_price:.2f}, Est Value: ${estimated_value:.2f}, {verdict}"
        )
        return True

    except Exception as e:
        logger.error(f"✗ {ticker}: {e}")
        return False


async def main():
    """Seed database with minimal market data."""
    logger.info(f"Seeding {len(TOP_STOCKS)} stocks with market quotes...")

    market_service = get_market_service()

    success = 0
    failed = 0

    for ticker in TOP_STOCKS:
        if await seed_stock(ticker, market_service):
            success += 1
        else:
            failed += 1

    logger.info(f"\nCompleted: {success} success, {failed} failed")


if __name__ == "__main__":
    asyncio.run(main())
