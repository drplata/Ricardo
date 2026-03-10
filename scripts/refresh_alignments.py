#!/usr/bin/env python3
"""
Refresh Strategy-Stock Alignment Cache

Run this script daily (via cron or scheduler) to keep alignment data fresh.

Usage:
    python scripts/refresh_alignments.py [--full]

Options:
    --full    Run full analysis across all strategy universes (slower, use weekly).
              Each strategy is routed to its own universe (sp500, nasdaq100, crypto, etc.).
              Without --full, uses S&P 100 (faster, use daily).
"""

import logging
import os
import sys
from datetime import datetime

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database.connection import get_db_session, init_db
from src.services.strategy_alignment import get_alignment_service

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def snapshot_strategy_performance(db, started_at: datetime) -> int:
    """
    After alignments are refreshed, record a performance snapshot for
    every active strategy using its current dynamic_expected_return and
    aligned-stock statistics.

    Returns the number of performance records created.
    """
    from src.database.models import StockStrategyAlignment
    from src.database.strategy_models import InvestmentStrategy, StrategyPerformance

    strategies = db.query(InvestmentStrategy).filter_by(is_active=True).all()
    created = 0
    now = datetime.now()

    for strat in strategies:
        # Get alignment stats for this strategy
        alignments = (
            db.query(StockStrategyAlignment)
            .filter(
                StockStrategyAlignment.strategy_id == strat.id,
                StockStrategyAlignment.is_active.is_(True),
            )
            .all()
        )

        if not alignments:
            continue

        scores = [a.alignment_score for a in alignments if a.alignment_score is not None]
        avg_score = sum(scores) / len(scores) if scores else None

        perf = StrategyPerformance(
            strategy_id=strat.id,
            period_start=started_at,
            period_end=now,
            period_type="daily",
            return_pct=strat.dynamic_expected_return,
            benchmark_return_pct=strat.expected_annual_return,
            alpha=(
                (strat.dynamic_expected_return or 0) - (strat.expected_annual_return or 0)
                if strat.dynamic_expected_return is not None
                else None
            ),
            sharpe_ratio=strat.expected_sharpe_ratio,
            volatility=strat.expected_volatility,
            max_drawdown=strat.expected_max_drawdown,
            num_trades=len(alignments),
            win_rate=avg_score / 100 if avg_score else None,
        )
        db.add(perf)
        created += 1

    db.commit()
    return created


def main():
    """Run alignment cache refresh."""
    full_refresh = "--full" in sys.argv

    logger.info("=" * 50)
    logger.info("Strategy-Stock Alignment Cache Refresh")
    logger.info("=" * 50)
    logger.info(f"Mode: {'FULL (all universes)' if full_refresh else 'DAILY (S&P 100)'}")
    logger.info(f"Started at: {datetime.now()}")

    # Initialize database
    init_db()

    started_at = datetime.now()

    try:
        with get_db_session() as db:
            service = get_alignment_service(db)

            if full_refresh:
                # Full weekly analysis — routes each strategy to its own universe
                logger.info("Running full analysis (strategies grouped by universe)...")
                result = service.run_weekly_analysis()
            else:
                # Daily refresh (smaller universe)
                logger.info("Running daily S&P 100 analysis...")
                result = service.run_daily_cache_refresh()

            logger.info(f"\nResults: {result}")

            # Show summary
            if result.get("status") == "skipped":
                logger.info("Cache is still fresh - no refresh needed")
            else:
                logger.info(f"Strategies processed: {result.get('strategies_processed', 0)}")
                logger.info(f"Stocks analyzed: {result.get('stocks_analyzed', 0)}")
                logger.info(f"Alignments created: {result.get('alignments_created', 0)}")

                # Record strategy performance snapshots
                logger.info("Recording strategy performance snapshots...")
                perf_count = snapshot_strategy_performance(db, started_at)
                logger.info(f"Performance records created: {perf_count}")

        logger.info(f"\nCompleted at: {datetime.now()}")
        return 0

    except Exception as e:
        logger.error(f"Error during refresh: {e}")
        import traceback

        traceback.print_exc()
        return 1


def refresh_all_alignments() -> dict:
    """Entry point for Celery task — runs full weekly analysis.

    Called by ``src.tasks.analysis_tasks.refresh_strategy_alignments``.
    Returns a summary dict suitable for JSON serialisation.
    """
    init_db()
    started_at = datetime.now()

    with get_db_session() as db:
        service = get_alignment_service(db)
        result = service.run_weekly_analysis()

        # Record performance snapshots
        perf_count = snapshot_strategy_performance(db, started_at)
        result["performance_records_created"] = perf_count

    return result


if __name__ == "__main__":
    sys.exit(main())
