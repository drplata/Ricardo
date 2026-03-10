"""
Trading API Routes

Provides endpoints for:
- Order creation and management
- Trade execution (paper and live)
- Order history
- Position management
"""

import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import (
    PaginationParams,
    get_current_user,
    get_db,
    require_credits,
    require_live_mode,
)
from src.api.rate_limit import limiter
from src.api.schemas import (
    OrderCancelResponse,
    OrderCreateResponse,
    OrderDetailResponse,
    PositionsResponse,
)
from src.database.models import Order, OrderSide, OrderStatus, OrderType, PositionSource, User
from src.services.audit_service import AuditAction, AuditEventCategory, audit_log

logger = logging.getLogger(__name__)
router = APIRouter()


# =============================================================================
# SCHEMAS
# =============================================================================


class OrderCreate(BaseModel):
    """Create a new order."""

    symbol: str = Field(..., min_length=1, max_length=10, description="Stock symbol")
    side: str = Field(..., pattern="^(buy|sell)$", description="Order side: buy or sell")
    quantity: float = Field(..., gt=0, description="Number of shares")
    order_type: str = Field(
        "market", pattern="^(market|limit|stop|stop_limit)$", description="Order type"
    )
    limit_price: float | None = Field(
        None, gt=0, description="Limit price (required for limit orders)"
    )
    stop_price: float | None = Field(
        None, gt=0, description="Stop price (required for stop orders)"
    )
    time_in_force: str = Field("day", pattern="^(day|gtc|ioc|fok)$", description="Time in force")
    portfolio_id: str | None = Field(
        None, description="Portfolio to associate with (paper trading)"
    )
    extended_hours: bool = Field(False, description="Allow extended hours trading")
    client_order_id: str | None = Field(
        None, max_length=48, description="Client-specified order ID"
    )


class OrderCancel(BaseModel):
    """Cancel an order."""

    order_id: str = Field(..., description="Order ID to cancel")


# =============================================================================
# ORDER MANAGEMENT
# =============================================================================


@router.post("/orders", response_model=OrderCreateResponse, status_code=201)
@limiter.limit("10/minute")
async def create_order(
    order: OrderCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Create a new order.

    **Cost: 1 credit (paper) or 3 credits (live)**

    Order will be executed in user's current trading mode (paper/live).
    """
    # Determine credit cost based on trading mode
    is_live = current_user.trading_mode == "live"
    action = "execute_trade_live" if is_live else "execute_trade_paper"

    # Check credits
    from src.services.billing_service import BillingService
    from src.services.credit_costs import get_action_cost

    billing = BillingService(db)
    cost = get_action_cost(action)
    credit_result = billing.check_credits_for_action(current_user.id, action)

    if not credit_result["can_perform"]:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "message": credit_result.get("reason", "Insufficient credits"),
                "credits_required": cost,
                "credits_available": credit_result.get("current_balance", 0),
            },
        )

    # Validate order parameters
    symbol = order.symbol.upper()

    if order.order_type in ("limit", "stop_limit") and order.limit_price is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Limit price required for limit and stop-limit orders",
        )

    if order.order_type in ("stop", "stop_limit") and order.stop_price is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Stop price required for stop and stop-limit orders",
        )

    # Check market hours (for live trading)
    if is_live and not order.extended_hours:
        from src.services.market_service import MarketService

        market = MarketService()
        if not market.is_market_open():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Market is closed. Enable extended_hours or wait for market open.",
            )

    # Create order record
    order_record = Order(
        user_id=current_user.id,
        symbol=symbol,
        side=OrderSide(order.side),
        order_type=OrderType(order.order_type),
        quantity=Decimal(str(order.quantity)),
        limit_price=Decimal(str(order.limit_price)) if order.limit_price else None,
        stop_price=Decimal(str(order.stop_price)) if order.stop_price else None,
        time_in_force=order.time_in_force,
        status=OrderStatus.pending,
        is_paper=not is_live,
        extended_hours=order.extended_hours,
        client_order_id=order.client_order_id,
        created_at=datetime.now(UTC),
    )

    db.add(order_record)
    db.flush()  # Get the ID

    # Execute order
    try:
        if is_live:
            # Live trading via SnapTrade — pass caller's DB session to avoid dual-session
            result = await _execute_live_order(order_record, current_user, db)
        else:
            # Paper trading
            result = await _execute_paper_order(order_record, current_user, db, order.portfolio_id)

        order_record.status = OrderStatus(result.get("status", "pending"))
        order_record.broker_order_id = result.get("broker_order_id")
        order_record.filled_quantity = Decimal(str(result.get("filled_quantity", 0)))
        order_record.filled_price = (
            Decimal(str(result.get("filled_price", 0))) if result.get("filled_price") else None
        )
        order_record.executed_at = datetime.now(UTC) if result.get("status") == "filled" else None

        # Deduct credits AFTER successful execution (atomic with order commit)
        billing.deduct_credits_for_action(current_user.id, action)

        db.commit()

        logger.info(
            f"Order created: {order_record.id} - {symbol} {order.side} {order.quantity} ({result.get('status')})"
        )

        audit_log(
            category=AuditEventCategory.TRADING,
            action=AuditAction.ORDER_PLACED,
            user_id=str(current_user.id),
            username=current_user.username,
            ip_address=request.client.host if request.client else None,
            resource_type="order",
            resource_id=str(order_record.id),
            details={
                "symbol": symbol,
                "side": order.side,
                "quantity": order.quantity,
                "order_type": order.order_type,
                "status": result.get("status"),
                "is_paper": not is_live,
            },
        )

        return {
            "order_id": str(order_record.id),
            "broker_order_id": order_record.broker_order_id,
            "symbol": symbol,
            "side": order.side,
            "quantity": order.quantity,
            "order_type": order.order_type,
            "status": result.get("status", "pending"),
            "is_paper": not is_live,
            "filled_quantity": float(order_record.filled_quantity)
            if order_record.filled_quantity
            else 0,
            "filled_price": float(order_record.filled_price) if order_record.filled_price else None,
            "credits_used": cost,
        }

    except Exception:
        db.rollback()
        logger.exception("Order execution failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Order execution failed. Please try again.",
        )


@router.get("/orders", response_model=dict[str, Any])
@limiter.limit("30/minute")
def list_orders(
    request: Request,
    status_filter: str | None = Query(None, description="Filter by status"),
    side: str | None = Query(None, pattern="^(buy|sell)$"),
    symbol: str | None = Query(None, max_length=10),
    is_paper: bool | None = Query(None, description="Filter by paper (true) or live (false) mode"),
    pagination: PaginationParams = Depends(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List orders for the current user."""
    query = db.query(Order).filter(Order.user_id == current_user.id, Order.is_deleted.is_(False))

    if status_filter:
        try:
            query = query.filter(Order.status == OrderStatus(status_filter))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status. Must be: {[s.value for s in OrderStatus]}",
            )

    if side:
        query = query.filter(Order.side == OrderSide(side))

    if symbol:
        query = query.filter(Order.symbol == symbol.upper())

    if is_paper is not None:
        query = query.filter(Order.is_paper == is_paper)

    total = query.count()
    orders = (
        query.order_by(Order.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
        .all()
    )

    return pagination.response(
        [
            {
                "id": str(o.id),
                "symbol": o.symbol,
                "side": o.side.value,
                "order_type": o.order_type.value,
                "quantity": float(o.quantity),
                "limit_price": float(o.limit_price) if o.limit_price else None,
                "stop_price": float(o.stop_price) if o.stop_price else None,
                "status": o.status.value,
                "is_paper": o.is_paper,
                "filled_quantity": float(o.filled_quantity) if o.filled_quantity else 0,
                "filled_price": float(o.filled_price) if o.filled_price else None,
                "created_at": o.created_at.isoformat() if o.created_at else None,
                "executed_at": o.executed_at.isoformat() if o.executed_at else None,
            }
            for o in orders
        ],
        total,
        key="orders",
    )


@router.get("/orders/{order_id}", response_model=OrderDetailResponse)
@limiter.limit("30/minute")
def get_order(
    request: Request,
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get order details."""
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == current_user.id, Order.is_deleted.is_(False))
        .first()
    )

    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")

    return {
        "id": str(order.id),
        "broker_order_id": order.broker_order_id,
        "symbol": order.symbol,
        "side": order.side.value,
        "order_type": order.order_type.value,
        "quantity": float(order.quantity),
        "limit_price": float(order.limit_price) if order.limit_price else None,
        "stop_price": float(order.stop_price) if order.stop_price else None,
        "time_in_force": order.time_in_force,
        "status": order.status.value,
        "is_paper": order.is_paper,
        "extended_hours": order.extended_hours,
        "filled_quantity": float(order.filled_quantity) if order.filled_quantity else 0,
        "filled_price": float(order.filled_price) if order.filled_price else None,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "executed_at": order.executed_at.isoformat() if order.executed_at else None,
        "client_order_id": order.client_order_id,
    }


@router.delete("/orders/{order_id}", response_model=OrderCancelResponse)
@limiter.limit("30/minute")
async def cancel_order(
    request: Request,
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("cancel_order")),
):
    """
    Cancel an open order.

    **Cost: 1 credit**
    """
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == current_user.id, Order.is_deleted.is_(False))
        .first()
    )

    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")

    if order.status not in (OrderStatus.pending, OrderStatus.open, OrderStatus.partial):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel order with status: {order.status.value}",
        )

    # Deduct credits
    # Credits already checked by dependency
    try:
        if order.is_paper:
            # Paper order - just update status
            order.status = OrderStatus.cancelled
            order.updated_at = datetime.now(UTC)
        else:
            # Live order - cancel via SnapTrade broker adapter
            from src.services.broker_adapter import get_adapter

            adapter = get_adapter(current_user.id, db)
            await adapter.cancel_order(order.broker_order_id)
            order.status = OrderStatus.cancelled
            order.updated_at = datetime.now(UTC)

        db.commit()
        logger.info(f"Order cancelled: {order_id}")

        audit_log(
            category=AuditEventCategory.TRADING,
            action=AuditAction.ORDER_CANCELLED,
            user_id=str(current_user.id),
            username=current_user.username,
            ip_address=request.client.host if request.client else None,
            resource_type="order",
            resource_id=str(order.id),
            details={
                "symbol": order.symbol,
                "is_paper": order.is_paper,
                "previous_status": order.status.value if order.status else None,
            },
        )

        return {
            "message": "Order cancelled successfully",
            "order_id": str(order.id),
            "status": "cancelled",
        }

    except Exception:
        logger.exception("Failed to cancel order")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel order. Please try again.",
        )


# =============================================================================
# LIVE TRADING SPECIFIC
# =============================================================================


@router.get("/account", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_trading_account(
    request: Request,
    current_user: User = Depends(require_live_mode),
    db: Session = Depends(get_db),
):
    """
    Get live trading account details via SnapTrade.

    **Requires live trading mode.**
    """
    try:
        from src.services.broker_adapter import get_adapter

        adapter = get_adapter(current_user.id, db)
        account = await adapter.get_account()

        return account

    except Exception as e:
        logger.error(f"Failed to get trading account: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve account information",
        )


@router.get("/positions", response_model=PositionsResponse)
@limiter.limit("30/minute")
async def get_live_positions(
    request: Request,
    current_user: User = Depends(require_live_mode),
    db: Session = Depends(get_db),
):
    """
    Get live positions via SnapTrade.

    **Requires live trading mode.**
    """
    try:
        from src.services.broker_adapter import get_adapter

        adapter = get_adapter(current_user.id, db)
        positions = await adapter.get_positions()

        return {
            "positions": positions,
            "count": len(positions),
        }

    except Exception as e:
        logger.error(f"Failed to get positions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to retrieve positions"
        )


@router.get("/paper-positions")
@limiter.limit("60/minute")
async def get_paper_positions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return paper trading positions (broker-level).

    These are the positions tracked by the paper trading engine, which may include
    shares bought outside of any portfolio.  Useful for showing users their full
    holdings inventory.
    """
    from src.database.broker_models import PaperTradingAccount, PaperTradingPosition

    account = (
        db.query(PaperTradingAccount).filter(PaperTradingAccount.user_id == current_user.id).first()
    )

    if not account:
        return {"positions": [], "total_value": 0}

    positions = (
        db.query(PaperTradingPosition)
        .filter(
            PaperTradingPosition.account_id == account.id,
            PaperTradingPosition.shares > 0,
        )
        .all()
    )

    items = [
        {
            "symbol": pos.ticker,
            "quantity": float(pos.shares),
            "average_price": float(pos.avg_cost),
            "market_value": float(pos.shares * pos.avg_cost),
        }
        for pos in positions
    ]
    total = sum(i["market_value"] for i in items)
    return {"positions": items, "total_value": round(total, 2)}


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================


async def _execute_live_order(order: Order, user: User, db: Session) -> dict:
    """Execute order via SnapTrade broker adapter.

    Uses the caller's DB session to avoid dual-session data inconsistency.
    """
    from src.services.broker_adapter import get_adapter

    adapter = get_adapter(user.id, db)
    result = await adapter.place_order(
        symbol=order.symbol,
        qty=float(order.quantity),
        side=order.side.value,
        order_type=order.order_type.value,
        time_in_force=order.time_in_force,
        limit_price=float(order.limit_price) if order.limit_price else None,
        stop_price=float(order.stop_price) if order.stop_price else None,
    )

    return {
        "broker_order_id": result.get("id"),
        "status": result.get("status", "pending"),
        "filled_quantity": float(result.get("filled_qty", 0)),
        "filled_price": float(result.get("filled_avg_price"))
        if result.get("filled_avg_price")
        else None,
    }


async def _execute_paper_order(
    order: Order, user: User, db: Session, portfolio_id: str | None
) -> dict:
    """Execute paper order by simulating fill at market price.

    If ``portfolio_id`` is None, the order is placed into the user's implicit
    "All Positions" default portfolio (auto-created on first use).  Position
    updates are done via ``PositionService`` (relational-first, dual-write).
    """
    from src.services.market_service import MarketService
    from src.services.position_service import PositionService

    market = MarketService()

    # Get current price
    quote = await market.get_quote(order.symbol)
    current_price = quote.get("price", 0)

    if current_price == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not get market price for {order.symbol}",
        )

    # Simulate fill
    if order.order_type == OrderType.market:
        fill_price = current_price
        status_result = "filled"
    elif order.order_type == OrderType.limit:
        # For paper trading, simulate immediate fill if limit is favorable
        if order.side == OrderSide.buy:
            if float(order.limit_price) >= current_price:
                fill_price = min(float(order.limit_price), current_price)
                status_result = "filled"
            else:
                status_result = "open"
                fill_price = None
        else:  # sell
            if float(order.limit_price) <= current_price:
                fill_price = max(float(order.limit_price), current_price)
                status_result = "filled"
            else:
                status_result = "open"
                fill_price = None
    else:
        # For stop orders, leave open
        status_result = "open"
        fill_price = None

    # Update portfolio if filled
    if status_result == "filled":
        portfolio = _get_or_create_default_portfolio(db, user, portfolio_id)

        if portfolio:
            svc = PositionService(db)
            symbol = order.symbol.upper()

            if order.side == OrderSide.buy:
                svc.add_position(
                    portfolio_id=portfolio.id,
                    ticker=symbol,
                    quantity=float(order.quantity),
                    price=fill_price,
                    source=PositionSource.MANUAL,
                    is_paper=True,
                )
            else:  # sell
                svc.remove_position(
                    portfolio_id=portfolio.id,
                    ticker=symbol,
                    sell_quantity=float(order.quantity),
                    sell_price=fill_price,
                )

            # Recalculate portfolio value from positions
            positions = svc.list_positions(portfolio.id)
            total_value = sum(float(p.current_value or 0) for p in positions)
            total_cost = sum(float(p.cost_basis or 0) for p in positions)
            remaining_cash = float(portfolio.capital or 0) - total_cost
            new_value = total_value + max(remaining_cash, 0)
            portfolio.current_value = Decimal(str(round(new_value, 2)))
            portfolio.total_return = portfolio.current_value - (portfolio.capital or Decimal("0"))

    return {
        "broker_order_id": f"paper_{order.id}",
        "status": status_result,
        "filled_quantity": float(order.quantity) if status_result == "filled" else 0,
        "filled_price": fill_price,
    }


def _get_or_create_default_portfolio(db: Session, user: User, portfolio_id: str | None) -> Any:
    """Resolve the target portfolio for a trade.

    If ``portfolio_id`` is provided, look it up.  Otherwise, find or create
    the user's implicit "All Positions" default portfolio
    (``is_default=True, portfolio_type=DEFAULT``).
    """
    from src.database.models import PortfolioType
    from src.database.models import UserPortfolio as Portfolio

    if portfolio_id:
        return (
            db.query(Portfolio)
            .filter(Portfolio.id == portfolio_id, Portfolio.user_id == user.id)
            .first()
        )

    # Find existing default portfolio
    default = (
        db.query(Portfolio)
        .filter(Portfolio.user_id == user.id, Portfolio.is_default.is_(True))
        .first()
    )

    if default:
        return default

    # Auto-create "All Positions" default portfolio
    default = Portfolio(
        user_id=user.id,
        portfolio_name="All Positions",
        description="Auto-created default portfolio for standalone trades",
        capital=Decimal("0"),
        current_value=Decimal("0"),
        total_return=Decimal("0"),
        positions={},
        is_active=True,
        is_default=True,
        portfolio_type=PortfolioType.DEFAULT,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db.add(default)
    db.flush()  # Get the ID
    logger.info(f"Auto-created default portfolio (id={default.id}) for user {user.id}")
    return default
