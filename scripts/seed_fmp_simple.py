#!/usr/bin/env python3
"""
Simple FMP-based database seeding script

Populates fundamental cache using only FMP free tier data (profile + DCF).
Avoids yfinance completely due to rate limiting.
"""

import logging
import os
import sys
from datetime import UTC, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database.connection import get_db_session
from src.services.data_providers import get_data_provider
from src.services.fundamental_cache import FundamentalAnalysisCache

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
    "AVGO",
    "TMO",
    "MCD",
    "CSCO",
    "ABT",
]


def seed_stock(ticker: str, provider) -> bool:
    """Seed fundamental data for a single stock."""
    try:
        # Get fundamental data (includes profile + metrics)
        fund_data = provider.get_stock_fundamentals(ticker)
        if not fund_data:
            logger.warning(f"{ticker}: No fundamental data")
            return False

        # Get DCF valuation
        val_data = provider.get_valuation_data(ticker)
        dcf_value = val_data.get("dcf_value") if val_data else None

        # Get current price from fundamentals or quote
        current_price = fund_data.get("current_price", 0)

        # Calculate simple metrics
        intrinsic_value = dcf_value if dcf_value else current_price
        undervalued = dcf_value > current_price if dcf_value and current_price else False
        upside = (
            ((dcf_value - current_price) / current_price * 100)
            if dcf_value and current_price > 0
            else 0
        )

        # Determine verdict
        if upside > 20:
            verdict = "STRONG BUY"
        elif upside > 10:
            verdict = "BUY"
        elif upside < -20:
            verdict = "SELL"
        elif upside < -10:
            verdict = "HOLD"
        else:
            verdict = "HOLD"

        confidence = 70.0  # Moderate confidence with FMP data only

        # Create ratios dict with available data
        ratios = {
            "pe_ratio": fund_data.get("pe_ratio"),
            "pb_ratio": fund_data.get("pb_ratio"),
            "market_cap": fund_data.get("market_cap"),
            "beta": fund_data.get("beta"),
            "roe": fund_data.get("roe"),
            "gross_margin": fund_data.get("gross_margin"),
            "debt_to_equity": fund_data.get("debt_to_equity"),
            "dividend_yield": fund_data.get("dividend_yield"),
        }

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

            # Update fields
            cache.company_name = fund_data.get("company_name", ticker)
            cache.sector = fund_data.get("sector")
            cache.industry = fund_data.get("industry")
            cache.current_price = current_price
            cache.price_updated_at = datetime.now(UTC)
            cache.intrinsic_value = intrinsic_value
            cache.fmp_dcf_value = dcf_value
            cache.dcf_value = dcf_value  # Use FMP DCF as our DCF
            cache.ratios_json = ratios
            cache.confidence = confidence
            cache.undervalued = undervalued
            cache.upside_potential = upside
            cache.verdict = verdict
            cache.last_full_analysis_at = datetime.now(UTC)
            cache.needs_refresh = False

            db.commit()

        logger.info(
            f"✓ {ticker}: ${current_price:.2f}, DCF: ${dcf_value if dcf_value else 0:.2f}, {verdict}"
        )
        return True

    except Exception as e:
        logger.error(f"✗ {ticker}: {e}")
        return False


def main():
    """Seed database with FMP data."""
    logger.info(f"Seeding {len(TOP_STOCKS)} stocks with FMP data...")

    provider = get_data_provider()

    success = 0
    failed = 0

    for ticker in TOP_STOCKS:
        if seed_stock(ticker, provider):
            success += 1
        else:
            failed += 1

    logger.info(f"\nCompleted: {success} success, {failed} failed")


if __name__ == "__main__":
    main()
