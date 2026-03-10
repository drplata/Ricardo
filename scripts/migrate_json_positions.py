"""
Migrate portfolio positions from JSON blobs to relational Investment rows.

This script is idempotent — it checks for existing Investment rows before
creating new ones, so it can safely be re-run.

Usage:
    # Dry run (default) — shows what would be migrated without writing
    python scripts/migrate_json_positions.py

    # Execute the migration
    python scripts/migrate_json_positions.py --execute

    # Migrate a specific portfolio only
    python scripts/migrate_json_positions.py --execute --portfolio-id 42
"""

import argparse
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.database.connection import SessionLocal  # noqa: E402
from src.database.models import UserPortfolio  # noqa: E402
from src.services.position_service import PositionService  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def migrate_all(*, dry_run: bool = True, portfolio_id: int | None = None) -> None:
    """Migrate JSON blob positions to relational Investment rows."""
    db = SessionLocal()
    try:
        query = db.query(UserPortfolio).filter(UserPortfolio.positions.isnot(None))
        if portfolio_id:
            query = query.filter(UserPortfolio.id == portfolio_id)

        portfolios = query.all()
        logger.info(f"Found {len(portfolios)} portfolios with JSON positions")

        total_migrated = 0
        total_skipped = 0
        errors = 0

        for portfolio in portfolios:
            raw = portfolio.positions if isinstance(portfolio.positions, dict) else {}
            position_count = len(raw)

            if position_count == 0:
                continue

            if dry_run:
                logger.info(
                    f"  [DRY RUN] Portfolio {portfolio.id} "
                    f"({portfolio.portfolio_name}): {position_count} positions — "
                    f"tickers: {', '.join(raw.keys())}"
                )
                total_migrated += position_count
            else:
                try:
                    migrated = PositionService.migrate_json_to_relational(db, portfolio)
                    total_migrated += migrated
                    total_skipped += position_count - migrated
                    logger.info(
                        f"  Portfolio {portfolio.id} ({portfolio.portfolio_name}): "
                        f"migrated {migrated}, skipped {position_count - migrated}"
                    )
                except Exception as e:
                    errors += 1
                    logger.error(
                        f"  ERROR migrating portfolio {portfolio.id} "
                        f"({portfolio.portfolio_name}): {e}"
                    )
                    db.rollback()
                    continue

        if not dry_run:
            db.commit()
            logger.info(
                f"\nMigration complete: {total_migrated} positions migrated, "
                f"{total_skipped} already existed (skipped), {errors} errors"
            )
        else:
            logger.info(
                f"\n[DRY RUN] Would migrate ~{total_migrated} positions "
                f"across {len(portfolios)} portfolios. "
                f"Run with --execute to apply."
            )

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate JSON positions to relational table")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually execute the migration (default is dry run)",
    )
    parser.add_argument(
        "--portfolio-id",
        type=int,
        default=None,
        help="Migrate a specific portfolio only",
    )
    args = parser.parse_args()

    migrate_all(dry_run=not args.execute, portfolio_id=args.portfolio_id)
