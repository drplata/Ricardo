"""
Unified Position Service — single source of truth for portfolio holdings.

Replaces direct JSON blob manipulation in portfolio routes with a proper service
layer backed by the `investments` table. During the dual-write transition period,
writes go to BOTH the relational table AND the legacy JSON blob so that existing
code continues to work while new code reads exclusively from the relational table.

Usage:
    from src.services.position_service import PositionService

    svc = PositionService(db)
    positions = svc.list_positions(portfolio_id)
    svc.add_position(portfolio_id, ticker="AAPL", quantity=10, price=150.0)
    svc.remove_position(portfolio_id, ticker="AAPL", sell_quantity=5)
"""

import json
import logging
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from src.database.models import Investment, PositionSource, UserPortfolio

logger = logging.getLogger(__name__)


class PositionService:
    """
    CRUD service for unified portfolio positions.

    All reads come from the `investments` table. During the dual-write transition,
    writes also update the legacy `positions` JSON blob on `UserPortfolio`.
    """

    # Set to False once JSON blob migration is verified and we want to stop dual-writing
    DUAL_WRITE_ENABLED = True

    def __init__(self, db: Session):
        self.db = db

    # ─── Read Operations ──────────────────────────────────────────────────────

    def list_positions(
        self,
        portfolio_id: int,
        *,
        include_deleted: bool = False,
    ) -> list[Investment]:
        """List all active positions in a portfolio."""
        query = self.db.query(Investment).filter(Investment.portfolio_id == portfolio_id)
        if not include_deleted:
            query = query.filter(Investment.is_deleted.is_(False))
        return query.order_by(Investment.ticker).all()

    def get_position(
        self,
        portfolio_id: int,
        ticker: str,
    ) -> Investment | None:
        """Get a specific active position by ticker."""
        return (
            self.db.query(Investment)
            .filter(
                Investment.portfolio_id == portfolio_id,
                Investment.ticker == ticker.upper(),
                Investment.is_deleted.is_(False),
            )
            .first()
        )

    def get_position_by_id(self, position_id: int) -> Investment | None:
        """Get a position by its ID."""
        return (
            self.db.query(Investment)
            .filter(Investment.id == position_id, Investment.is_deleted.is_(False))
            .first()
        )

    def list_user_positions(
        self,
        user_id: int,
        *,
        include_deleted: bool = False,
    ) -> list[Investment]:
        """List ALL positions across ALL portfolios for a user (flat list)."""
        query = (
            self.db.query(Investment)
            .join(UserPortfolio, Investment.portfolio_id == UserPortfolio.id)
            .filter(UserPortfolio.user_id == user_id)
        )
        if not include_deleted:
            query = query.filter(Investment.is_deleted.is_(False))
        return query.order_by(Investment.ticker).all()

    def get_positions_dict(self, portfolio_id: int) -> dict[str, dict[str, Any]]:
        """
        Return positions in the legacy JSON blob format for backward compatibility.

        This bridges old code that expects {"AAPL": {"quantity": 10, ...}} with the
        new relational model. Use during the transition period.
        """
        positions = self.list_positions(portfolio_id)
        return {
            inv.ticker: {
                "quantity": float(inv.quantity),
                "entry_price": float(inv.purchase_price),
                "current_price": float(inv.current_price) if inv.current_price else 0,
                "market_value": float(inv.current_value) if inv.current_value else 0,
                "unrealized_pnl": float(inv.unrealized_pnl) if inv.unrealized_pnl else 0,
                "unrealized_pnl_percent": (
                    float((inv.current_price - inv.purchase_price) / inv.purchase_price * 100)
                    if inv.current_price and inv.purchase_price
                    else 0
                ),
                "notes": inv.notes or "",
                "added_at": inv.created_at.isoformat() if inv.created_at else "",
                "source": inv.source.value if inv.source else "manual",
                "is_paper": inv.is_paper,
            }
            for inv in positions
        }

    # ─── Write Operations ─────────────────────────────────────────────────────

    def add_position(
        self,
        portfolio_id: int,
        *,
        ticker: str,
        quantity: float,
        price: float,
        purchase_date: date | None = None,
        company_name: str | None = None,
        notes: str | None = None,
        source: PositionSource = PositionSource.MANUAL,
        is_paper: bool = True,
        strategy_id: int | None = None,
        rl_model_id: str | None = None,
        side: str = "long",
        target_weight: float | None = None,
    ) -> Investment:
        """
        Add a new position or average into an existing one.

        If a position for `ticker` already exists in the portfolio, this computes
        a weighted average cost and increases the quantity (cost averaging).
        """
        ticker = ticker.upper().strip()
        purchase_date = purchase_date or date.today()

        existing = self.get_position(portfolio_id, ticker)

        if existing:
            # Cost averaging into existing position
            old_qty = float(existing.quantity)
            new_qty = old_qty + quantity
            old_avg = float(existing.avg_cost or existing.purchase_price)
            new_avg = (old_qty * old_avg + quantity * price) / new_qty

            existing.quantity = Decimal(str(new_qty))
            existing.avg_cost = Decimal(str(round(new_avg, 4)))
            existing.cost_basis = Decimal(str(round(new_qty * new_avg, 2)))
            existing.current_price = Decimal(str(price))
            existing.current_value = Decimal(str(round(new_qty * price, 2)))
            existing.updated_at = datetime.now(UTC)
            if notes:
                existing.notes = notes

            investment = existing
            logger.info(
                f"Position averaged: {ticker} +{quantity} @ ${price:.2f} "
                f"(new avg: ${new_avg:.4f}, total: {new_qty})"
            )
        else:
            # New position
            cost_basis = round(quantity * price, 2)
            investment = Investment(
                portfolio_id=portfolio_id,
                ticker=ticker,
                company_name=company_name,
                quantity=Decimal(str(quantity)),
                purchase_price=Decimal(str(price)),
                purchase_date=purchase_date,
                current_price=Decimal(str(price)),
                current_value=Decimal(str(cost_basis)),
                source=source,
                side=side,
                avg_cost=Decimal(str(price)),
                cost_basis=Decimal(str(cost_basis)),
                unrealized_pnl=Decimal("0"),
                is_paper=is_paper,
                strategy_id=strategy_id,
                rl_model_id=rl_model_id,
                target_weight=target_weight,
                notes=notes,
            )
            self.db.add(investment)
            source_label = source.value if hasattr(source, "value") else str(source)
            logger.info(
                f"Position created: {ticker} x{quantity} @ ${price:.2f} "
                f"(source={source_label}, paper={is_paper})"
            )

        # Dual-write to legacy JSON blob
        if self.DUAL_WRITE_ENABLED:
            self._sync_to_json_blob(portfolio_id)

        self.db.flush()
        return investment

    def remove_position(
        self,
        portfolio_id: int,
        ticker: str,
        *,
        sell_quantity: float | None = None,
        sell_price: float | None = None,
    ) -> dict[str, Any]:
        """
        Remove (sell) a position fully or partially.

        Args:
            portfolio_id: The portfolio containing the position.
            ticker: Stock ticker to sell.
            sell_quantity: Number of shares to sell. If None or >= current quantity,
                          the entire position is closed (soft-deleted).
            sell_price: Actual fill price for P&L calculation. If None, uses the
                        position's current_price.

        Returns:
            dict with "message", "realized_pnl", and "remaining_quantity".
        """
        ticker = ticker.upper().strip()
        investment = self.get_position(portfolio_id, ticker)

        if not investment:
            return {"message": f"Position {ticker} not found", "realized_pnl": 0}

        current_qty = float(investment.quantity)
        entry_price = float(investment.avg_cost or investment.purchase_price)
        current_price = (
            sell_price if sell_price is not None else float(investment.current_price or entry_price)
        )

        if sell_quantity is None or sell_quantity >= current_qty:
            # Full close — soft delete
            realized = (current_price - entry_price) * current_qty
            investment.realized_pnl = Decimal(str(float(investment.realized_pnl or 0) + realized))
            investment.is_deleted = True
            investment.deleted_at = datetime.now(UTC)
            investment.quantity = Decimal("0")
            investment.current_value = Decimal("0")

            result = {
                "message": f"Closed position in {ticker}",
                "realized_pnl": round(realized, 2),
                "remaining_quantity": 0,
            }
            logger.info(f"Position closed: {ticker}, realized P&L: ${realized:.2f}")
        else:
            # Partial sell
            remaining = current_qty - sell_quantity
            realized = (current_price - entry_price) * sell_quantity

            investment.quantity = Decimal(str(remaining))
            investment.cost_basis = Decimal(str(round(remaining * entry_price, 2)))
            investment.current_value = Decimal(str(round(remaining * current_price, 2)))
            investment.unrealized_pnl = Decimal(
                str(round((current_price - entry_price) * remaining, 2))
            )
            investment.realized_pnl = Decimal(str(float(investment.realized_pnl or 0) + realized))
            investment.updated_at = datetime.now(UTC)

            result = {
                "message": f"Sold {sell_quantity} shares of {ticker}, {remaining} remaining",
                "realized_pnl": round(realized, 2),
                "remaining_quantity": remaining,
            }
            logger.info(
                f"Position reduced: {ticker} -{sell_quantity}, "
                f"remaining: {remaining}, realized P&L: ${realized:.2f}"
            )

        # Dual-write to legacy JSON blob
        if self.DUAL_WRITE_ENABLED:
            self._sync_to_json_blob(portfolio_id)

        self.db.flush()
        return result

    def update_prices(
        self,
        portfolio_id: int,
        prices: dict[str, float],
    ) -> int:
        """
        Bulk-update current prices and recalculate P&L for positions.

        Args:
            portfolio_id: Portfolio to update.
            prices: Mapping of ticker → current price.

        Returns:
            Number of positions updated.
        """
        positions = self.list_positions(portfolio_id)
        updated = 0

        for inv in positions:
            if inv.ticker in prices:
                price = prices[inv.ticker]
                qty = float(inv.quantity)
                entry = float(inv.avg_cost or inv.purchase_price)

                inv.current_price = Decimal(str(price))
                inv.current_value = Decimal(str(round(qty * price, 2)))
                inv.unrealized_pnl = Decimal(str(round((price - entry) * qty, 2)))
                inv.last_updated = datetime.now(UTC)
                updated += 1

        if updated and self.DUAL_WRITE_ENABLED:
            self._sync_to_json_blob(portfolio_id)

        self.db.flush()
        return updated

    def update_weights(self, portfolio_id: int) -> None:
        """Recalculate position weights based on current portfolio value."""
        positions = self.list_positions(portfolio_id)
        total_value = sum(float(inv.current_value or 0) for inv in positions)

        if total_value <= 0:
            return

        for inv in positions:
            inv.weight = float(inv.current_value or 0) / total_value

        self.db.flush()

    def move_positions(
        self,
        position_ids: list[int],
        target_portfolio_id: int,
    ) -> int:
        """
        Move positions from their current portfolio to a target portfolio.

        Used by Path 4 portfolio bundling — user selects positions and groups
        them into a new named portfolio.

        Returns:
            Number of positions moved.
        """
        moved = 0
        for pid in position_ids:
            inv = self.get_position_by_id(pid)
            if inv and inv.portfolio_id != target_portfolio_id:
                old_portfolio_id = inv.portfolio_id
                inv.portfolio_id = target_portfolio_id
                inv.updated_at = datetime.now(UTC)
                moved += 1

                # Sync both source and target JSON blobs
                if self.DUAL_WRITE_ENABLED:
                    self._sync_to_json_blob(old_portfolio_id)

        if moved and self.DUAL_WRITE_ENABLED:
            self._sync_to_json_blob(target_portfolio_id)

        self.db.flush()
        return moved

    # ─── Legacy JSON Blob Sync ────────────────────────────────────────────────

    def _sync_to_json_blob(self, portfolio_id: int) -> None:
        """
        Sync relational positions back to the legacy JSON blob on UserPortfolio.

        This is the dual-write mechanism that keeps the old JSON blob in sync
        during the transition period. Once migration is verified, set
        DUAL_WRITE_ENABLED = False to stop.
        """
        try:
            portfolio = (
                self.db.query(UserPortfolio).filter(UserPortfolio.id == portfolio_id).first()
            )
            if portfolio:
                portfolio.positions = self.get_positions_dict(portfolio_id)
                portfolio.updated_at = datetime.now(UTC)
        except Exception as e:
            logger.warning(f"Failed to sync JSON blob for portfolio {portfolio_id}: {e}")

    # ─── Migration Helpers ────────────────────────────────────────────────────

    @classmethod
    def migrate_json_to_relational(
        cls,
        db: Session,
        portfolio: UserPortfolio,
    ) -> int:
        """
        Migrate a portfolio's JSON blob positions to relational Investment rows.

        Idempotent — checks if positions already exist before creating.
        Returns the number of positions migrated.
        """
        if not portfolio.positions:
            return 0

        raw = (
            portfolio.positions
            if isinstance(portfolio.positions, dict)
            else json.loads(portfolio.positions)
        )

        migrated = 0
        for ticker, data in raw.items():
            ticker = ticker.upper().strip()
            if not ticker:
                continue

            # Check if already migrated
            existing = (
                db.query(Investment)
                .filter(
                    Investment.portfolio_id == portfolio.id,
                    Investment.ticker == ticker,
                    Investment.is_deleted.is_(False),
                )
                .first()
            )
            if existing:
                continue

            quantity = data.get("quantity", 0)
            entry_price = data.get("entry_price", data.get("purchase_price", 0))
            current_price = data.get("current_price", entry_price)

            if quantity <= 0 or entry_price <= 0:
                logger.warning(
                    f"Skipping invalid position {ticker} in portfolio {portfolio.id}: "
                    f"quantity={quantity}, entry_price={entry_price}"
                )
                continue

            market_value = quantity * current_price
            unrealized_pnl = (current_price - entry_price) * quantity

            inv = Investment(
                portfolio_id=portfolio.id,
                ticker=ticker,
                quantity=Decimal(str(quantity)),
                purchase_price=Decimal(str(entry_price)),
                purchase_date=portfolio.created_at.date() if portfolio.created_at else date.today(),
                current_price=Decimal(str(current_price)) if current_price else None,
                current_value=Decimal(str(round(market_value, 2))) if market_value else None,
                source=PositionSource.MANUAL,
                side="long",
                avg_cost=Decimal(str(entry_price)),
                cost_basis=Decimal(str(round(quantity * entry_price, 2))),
                unrealized_pnl=Decimal(str(round(unrealized_pnl, 2))),
                is_paper=True,
                notes=data.get("notes", ""),
            )
            db.add(inv)
            migrated += 1

        if migrated:
            db.flush()
            logger.info(
                f"Migrated {migrated} positions from JSON to relational "
                f"for portfolio {portfolio.id}"
            )

        return migrated
