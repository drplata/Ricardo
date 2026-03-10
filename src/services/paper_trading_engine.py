"""
Paper Trading Engine & Adapter (§3 SnapTrade Broker Integration)

Built-in paper trading simulator with:
- Virtual $100 000 starting balance
- Market orders filled at current FMP quote
- Limit orders queued and checked on refresh
- Real-time P&L via live quotes
- Full order / position tracking
- Account reset capability
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from src.database.broker_models import (
    PaperOrderSide,
    PaperOrderStatus,
    PaperOrderType,
    PaperTradingAccount,
    PaperTradingOrder,
    PaperTradingPosition,
)
from src.services.broker_adapter import (
    AccountInfo,
    BrokerAdapter,
    OrderImpact,
    OrderRecord,
    OrderRequest,
    OrderResponse,
    Position,
)

logger = logging.getLogger(__name__)

DEFAULT_BALANCE = Decimal("100000.00")


# ── helpers ──────────────────────────────────────────────────────────────────


async def _get_quote_price(ticker: str) -> float:
    """Get current market price from FMP / market service."""
    try:
        from src.services.market_service import MarketService

        svc = MarketService()
        q = await svc.get_quote(ticker.upper())
        price = q.get("price") or q.get("c") or q.get("current_price") or 0
        return float(price)
    except Exception as e:
        logger.warning(f"Quote lookup failed for {ticker}: {e}")
        return 0.0


def _ensure_account(db: Session, user_id: int) -> PaperTradingAccount:
    """Get or create a paper trading account for user."""
    acct = db.query(PaperTradingAccount).filter(PaperTradingAccount.user_id == user_id).first()
    if not acct:
        acct = PaperTradingAccount(
            user_id=user_id,
            balance=DEFAULT_BALANCE,
            initial_balance=DEFAULT_BALANCE,
        )
        db.add(acct)
        db.flush()
    return acct


# ── Paper Trading Engine ─────────────────────────────────────────────────────


class PaperTradingEngine:
    """Core execution logic for paper trades."""

    def __init__(self, db: Session):
        self.db = db

    async def execute_order(self, order: PaperTradingOrder) -> PaperTradingOrder:
        """Execute a single paper trading order."""
        # Row-level lock to prevent concurrent balance overwrites
        acct = (
            self.db.query(PaperTradingAccount)
            .filter(PaperTradingAccount.id == order.account_id)
            .with_for_update()
            .first()
        )
        if not acct:
            order.status = PaperOrderStatus.REJECTED
            return order

        price = await _get_quote_price(order.ticker)
        if price <= 0:
            order.status = PaperOrderStatus.REJECTED
            return order

        if order.order_type == PaperOrderType.MARKET:
            return await self._fill_at_price(order, acct, Decimal(str(price)))

        if order.order_type == PaperOrderType.LIMIT:
            lp = order.limit_price or Decimal("0")
            if order.side == PaperOrderSide.BUY and Decimal(str(price)) <= lp:
                return await self._fill_at_price(order, acct, Decimal(str(price)))
            if order.side == PaperOrderSide.SELL and Decimal(str(price)) >= lp:
                return await self._fill_at_price(order, acct, Decimal(str(price)))
            # Not triggered — remain pending
            return order

        return order

    async def _fill_at_price(
        self,
        order: PaperTradingOrder,
        acct: PaperTradingAccount,
        fill_price: Decimal,
    ) -> PaperTradingOrder:
        """Attempt to fill the order at `fill_price`."""
        total_cost = fill_price * order.quantity

        if order.side == PaperOrderSide.BUY:
            if acct.balance < total_cost:
                order.status = PaperOrderStatus.REJECTED
                return order
            acct.balance -= total_cost
            self._update_position_buy(acct.id, order.ticker, order.quantity, fill_price)

        elif order.side == PaperOrderSide.SELL:
            pos = (
                self.db.query(PaperTradingPosition)
                .filter(
                    PaperTradingPosition.account_id == acct.id,
                    PaperTradingPosition.ticker == order.ticker.upper(),
                )
                .first()
            )
            if not pos or pos.shares < order.quantity:
                order.status = PaperOrderStatus.REJECTED
                return order
            acct.balance += total_cost
            self._update_position_sell(pos, order.quantity)

        order.filled_price = fill_price
        order.status = PaperOrderStatus.FILLED
        order.filled_at = datetime.now(UTC)
        self.db.flush()
        return order

    def _update_position_buy(self, account_id: int, ticker: str, qty: Decimal, price: Decimal):
        ticker = ticker.upper()
        pos = (
            self.db.query(PaperTradingPosition)
            .filter(
                PaperTradingPosition.account_id == account_id,
                PaperTradingPosition.ticker == ticker,
            )
            .first()
        )
        if pos:
            new_shares = pos.shares + qty
            pos.avg_cost = ((pos.avg_cost * pos.shares) + (price * qty)) / new_shares
            pos.shares = new_shares
            pos.updated_at = datetime.now(UTC)
        else:
            pos = PaperTradingPosition(
                account_id=account_id,
                ticker=ticker,
                shares=qty,
                avg_cost=price,
            )
            self.db.add(pos)
        self.db.flush()

    def _update_position_sell(self, pos: PaperTradingPosition, qty: Decimal):
        remaining = pos.shares - qty
        if remaining <= 0:
            self.db.delete(pos)
        else:
            pos.shares = remaining
            pos.updated_at = datetime.now(UTC)
        self.db.flush()

    async def check_pending_limits(self, account_id: int) -> list[PaperTradingOrder]:
        """Check and fill any pending limit orders."""
        pending = (
            self.db.query(PaperTradingOrder)
            .filter(
                PaperTradingOrder.account_id == account_id,
                PaperTradingOrder.status == PaperOrderStatus.PENDING,
                PaperTradingOrder.order_type == PaperOrderType.LIMIT,
            )
            .all()
        )
        filled: list[PaperTradingOrder] = []
        for order in pending:
            result = await self.execute_order(order)
            if result.status == PaperOrderStatus.FILLED:
                filled.append(result)
        if filled:
            self.db.flush()
        return filled

    async def get_portfolio_value(self, account_id: int) -> float:
        """Cash + Σ(shares × current_price)."""
        acct = self.db.query(PaperTradingAccount).get(account_id)
        if not acct:
            return 0.0
        total = float(acct.balance)
        positions = (
            self.db.query(PaperTradingPosition)
            .filter(PaperTradingPosition.account_id == account_id)
            .all()
        )
        for p in positions:
            price = await _get_quote_price(p.ticker)
            total += float(p.shares) * price
        return round(total, 2)

    def reset_account(self, account_id: int) -> PaperTradingAccount:
        """Reset paper account to initial balance, delete positions & orders."""
        acct = self.db.query(PaperTradingAccount).get(account_id)
        if not acct:
            raise ValueError("Account not found")
        acct.balance = acct.initial_balance
        acct.updated_at = datetime.now(UTC)
        self.db.query(PaperTradingPosition).filter(
            PaperTradingPosition.account_id == account_id
        ).delete()
        self.db.query(PaperTradingOrder).filter(PaperTradingOrder.account_id == account_id).delete()
        self.db.flush()
        return acct


# ── Paper Trading Adapter (implements BrokerAdapter) ─────────────────────────


class PaperTradingAdapter(BrokerAdapter):
    """BrokerAdapter that delegates to the PaperTradingEngine."""

    def __init__(self, user_id: int, db: Session):
        self.user_id = user_id
        self.db = db
        self.engine = PaperTradingEngine(db)
        self.acct = _ensure_account(db, user_id)

    async def get_account(self) -> AccountInfo:
        pv = await self.engine.get_portfolio_value(self.acct.id)
        return AccountInfo(
            account_id=f"paper_{self.acct.id}",
            status="active",
            currency=self.acct.currency,
            cash=float(self.acct.balance),
            portfolio_value=pv,
            buying_power=float(self.acct.balance),
            equity=pv,
        )

    async def get_positions(self) -> list[Position]:
        db_positions = (
            self.db.query(PaperTradingPosition)
            .filter(PaperTradingPosition.account_id == self.acct.id)
            .all()
        )
        positions: list[Position] = []
        for p in db_positions:
            price = await _get_quote_price(p.ticker)
            mv = float(p.shares) * price
            cb = float(p.shares) * float(p.avg_cost)
            pnl = mv - cb
            positions.append(
                Position(
                    symbol=p.ticker,
                    quantity=float(p.shares),
                    side="long",
                    market_value=mv,
                    cost_basis=cb,
                    unrealized_pnl=pnl,
                    unrealized_pnl_pct=(pnl / cb * 100) if cb else 0,
                    current_price=price,
                    avg_entry_price=float(p.avg_cost),
                )
            )
        return positions

    async def place_order(self, order: OrderRequest) -> OrderResponse:
        db_order = PaperTradingOrder(
            account_id=self.acct.id,
            ticker=order.symbol.upper(),
            side=PaperOrderSide(order.side),
            order_type=PaperOrderType(order.order_type),
            quantity=Decimal(str(order.qty)),
            limit_price=Decimal(str(order.limit_price)) if order.limit_price else None,
        )
        self.db.add(db_order)
        self.db.flush()

        result = await self.engine.execute_order(db_order)
        self.db.flush()

        return OrderResponse(
            order_id=str(result.id),
            status=result.status.value,
            filled_qty=float(result.quantity) if result.status == PaperOrderStatus.FILLED else 0,
            filled_price=float(result.filled_price) if result.filled_price else None,
        )

    async def get_order_impact(self, order: OrderRequest) -> OrderImpact:
        """Simulate order impact for paper trading."""
        import uuid

        price = await _get_quote_price(order.symbol)
        total = round(order.qty * price, 2)
        bp_before = float(self.acct.balance)

        if order.side == "buy":
            bp_after = bp_before - total
        else:
            bp_after = bp_before + total

        warnings: list[str] = ["Paper trading — no real money involved"]
        if order.side == "buy" and total > bp_before:
            warnings.append("Insufficient buying power for this order")

        return OrderImpact(
            trade_id=f"paper-{uuid.uuid4().hex[:12]}",
            symbol=order.symbol,
            side=order.side,
            qty=order.qty,
            estimated_price=price,
            estimated_total=total,
            estimated_commission=0,
            currency=self.acct.currency,
            buying_power_before=bp_before,
            buying_power_after=bp_after,
            warnings=warnings,
        )

    async def get_order_history(self, limit: int = 50) -> list[OrderRecord]:
        orders = (
            self.db.query(PaperTradingOrder)
            .filter(PaperTradingOrder.account_id == self.acct.id)
            .order_by(PaperTradingOrder.submitted_at.desc())
            .limit(limit)
            .all()
        )
        return [
            OrderRecord(
                order_id=str(o.id),
                symbol=o.ticker,
                side=o.side.value,
                order_type=o.order_type.value,
                qty=float(o.quantity),
                filled_qty=float(o.quantity) if o.status == PaperOrderStatus.FILLED else 0,
                filled_price=float(o.filled_price) if o.filled_price else None,
                status=o.status.value,
                submitted_at=o.submitted_at.isoformat() if o.submitted_at else "",
                filled_at=o.filled_at.isoformat() if o.filled_at else None,
            )
            for o in orders
        ]

    async def cancel_order(self, order_id: str) -> bool:
        order = (
            self.db.query(PaperTradingOrder)
            .filter(
                PaperTradingOrder.id == int(order_id),
                PaperTradingOrder.account_id == self.acct.id,
                PaperTradingOrder.status == PaperOrderStatus.PENDING,
            )
            .first()
        )
        if not order:
            return False
        order.status = PaperOrderStatus.CANCELLED
        self.db.flush()
        return True
