"""
Portfolio Management API Routes

Provides endpoints for:
- Portfolio CRUD operations
- Asset management (add/remove positions)
- Portfolio optimization
- Rebalancing suggestions
"""

import io
import json
import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db, require_credits
from src.api.pagination import PaginationParams
from src.api.rate_limit import limiter
from src.api.schemas import (
    MessageResponse,
    PortfolioAnalysisWrapperResponse,
    PortfolioPerformanceResponse,
    PortfolioPositionAddResponse,
    PortfolioPositionRemoveResponse,
    PortfolioPositionsResponse,
    RebalanceAnalysisResponse,
    RebalanceSuggestionsResponse,
)
from src.database.models import PositionSource, RiskTolerance, User
from src.database.models import UserPortfolio as Portfolio
from src.database.query_helpers import get_owned_portfolio
from src.services.position_service import PositionService

logger = logging.getLogger(__name__)
router = APIRouter()


# =============================================================================
# SCHEMAS
# =============================================================================


class PortfolioCreate(BaseModel):
    """Create a new portfolio."""

    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    capital: float = Field(..., ge=100, le=100_000_000, description="Initial capital in USD")
    risk_tolerance: str | None = Field(
        None, description="Risk tolerance override for this portfolio"
    )
    target_allocation: dict[str, float] | None = Field(
        None, description="Target allocation percentages by symbol, e.g. {'AAPL': 40, 'MSFT': 30}"
    )
    strategy_ids: list[str] | None = Field(
        None, description="Strategy IDs to associate and generate allocation from"
    )


class PortfolioUpdate(BaseModel):
    """Update portfolio details."""

    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    risk_tolerance: str | None = None
    is_active: bool | None = None


class PositionAdd(BaseModel):
    """Add a position to portfolio."""

    symbol: str = Field(..., min_length=1, max_length=10)
    quantity: float = Field(..., gt=0)
    entry_price: float | None = Field(
        None, gt=0, description="Manual entry price, defaults to current market price"
    )
    notes: str | None = Field(None, max_length=500)


class PositionRemove(BaseModel):
    """Remove a position from portfolio."""

    symbol: str = Field(..., min_length=1, max_length=10)
    quantity: float | None = Field(
        None, gt=0, description="Partial sell quantity, omit for full position"
    )


class RebalanceRequest(BaseModel):
    """Request portfolio rebalancing suggestions."""

    target_allocation: dict[str, float] | None = Field(
        None, description="Target allocation percentages by symbol"
    )
    use_strategy: str | None = Field(None, description="Strategy ID to derive allocation from")


# =============================================================================
# RESPONSE MODELS
# =============================================================================


class PortfolioSummary(BaseModel):
    """Portfolio summary in list view."""

    id: str
    name: str
    description: str | None = None
    capital: float = 0
    current_value: float = 0
    total_return: float = 0
    total_gain_loss: float = 0
    total_gain_loss_percent: float = 0
    risk_tolerance: str | None = None
    is_active: bool = True
    holdings_count: int = 0
    target_allocation: dict[str, float] = Field(default_factory=dict)
    created_at: str | None = None


class PortfolioListResponse(BaseModel):
    """Response for listing portfolios (paginated)."""

    portfolios: list[PortfolioSummary]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool


class PortfolioCreateResponse(BaseModel):
    """Response after creating a portfolio."""

    id: str
    name: str
    capital: float
    message: str


class GuidedPortfolioCreate(BaseModel):
    """Wizard payload for strategy-driven portfolio creation.

    Accepts the full wizard state: risk profile answers, investment goal,
    capital, time horizon, preferences, and the user's selected strategy.
    """

    # Step 1: Risk profile (5 answers → aggregated risk_score)
    risk_score: int = Field(..., ge=1, le=10, description="Risk score 1-10 from questionnaire")

    # Step 2: Investment goal
    investment_goal: str = Field(
        ...,
        description="Investment goal: growth, income, preservation, balanced, retirement, education",
    )

    # Step 3: Capital & timeline
    capital: float = Field(..., ge=100, le=100_000_000, description="Initial capital in USD")
    time_horizon_years: int = Field(
        ..., ge=1, le=50, description="Investment time horizon in years"
    )

    # Step 4: Market preferences
    preferred_sectors: list[str] = Field(
        default_factory=list, max_length=20, description="Preferred sectors (e.g. Technology)"
    )
    excluded_sectors: list[str] = Field(
        default_factory=list, max_length=20, description="Sectors to exclude"
    )
    esg_only: bool = Field(False, description="Only ESG-compliant strategies")
    experience_level: str = Field("intermediate", description="beginner, intermediate, advanced")

    # Step 5: Selected strategy (user picks after seeing recommendations)
    strategy_id: int = Field(..., description="Selected strategy ID from recommendations")

    # Optional overrides
    portfolio_name: str = Field(
        "My Portfolio", min_length=1, max_length=100, description="Portfolio name"
    )
    max_positions: int = Field(10, ge=3, le=50, description="Maximum number of positions to hold")


class GuidedPortfolioResponse(BaseModel):
    """Response from guided portfolio creation."""

    portfolio_id: str
    portfolio_name: str
    strategy_id: int
    strategy_name: str
    capital: float
    positions_created: int
    target_allocation: dict[str, float]
    message: str


class PositionDetail(BaseModel):
    """Detailed position information."""

    symbol: str
    quantity: float = 0
    entry_price: float = 0
    current_price: float = 0
    market_value: float = 0
    unrealized_pnl: float = 0
    unrealized_pnl_percent: float = 0
    weight: float = 0
    notes: str = ""


class PortfolioDetailResponse(BaseModel):
    """Response for detailed portfolio view."""

    id: str
    name: str
    description: str | None = None
    capital: float = 0
    current_value: float = 0
    cash: float = 0
    total_return: float = 0
    total_return_percent: float = 0
    risk_tolerance: str = "moderate"
    is_active: bool = True
    positions: list[PositionDetail] = Field(default_factory=list)
    position_count: int = 0
    created_at: str | None = None
    updated_at: str | None = None


# =============================================================================
# HELPERS
# =============================================================================


def _compute_portfolio_value(portfolio) -> tuple[float, float, float]:
    """Compute (current_value, gain_loss_amount, gain_loss_pct) from positions.

    Reads from the relational ``investments`` relationship (preferred) with
    fallback to the legacy ``positions`` JSON blob during migration.  Remaining
    cash is inferred as ``capital − total_cost_basis``.
    """
    capital = float(portfolio.capital) if portfolio.capital else 0

    # Prefer relational investments (Phase 0 migration target)
    active_investments = [inv for inv in (portfolio.investments or []) if not inv.is_deleted]

    if active_investments:
        total_positions_value = sum(
            float(inv.quantity) * float(inv.current_price or inv.purchase_price or 0)
            for inv in active_investments
        )
        total_cost_basis = sum(
            float(inv.quantity) * float(inv.avg_cost or inv.purchase_price or 0)
            for inv in active_investments
        )
    else:
        # Fallback to legacy JSON blob
        positions = portfolio.positions or {}
        if not positions:
            return (capital, 0.0, 0.0)

        total_positions_value = sum(
            pos.get("quantity", 0) * (pos.get("current_price") or pos.get("entry_price", 0))
            for pos in positions.values()
        )
        total_cost_basis = sum(
            pos.get("quantity", 0) * pos.get("entry_price", 0) for pos in positions.values()
        )

    remaining_cash = capital - total_cost_basis
    current_value = total_positions_value + max(remaining_cash, 0)
    gain_loss = current_value - capital
    gain_pct = ((current_value / capital) - 1) * 100 if capital > 0 else 0
    return (round(current_value, 2), round(gain_loss, 2), round(gain_pct, 2))


# =============================================================================
# TIER-BASED PORTFOLIO LIMITS
# =============================================================================

_DEFAULT_MAX_PORTFOLIOS = 3  # Free tier fallback


def _get_max_portfolios(user: User, db: Session) -> int:
    """Return the portfolio limit from the user's subscription tier.

    Falls back to the Free tier's ``max_portfolios`` (or ``_DEFAULT_MAX_PORTFOLIOS``
    if no Free tier row exists).  A return value of ``-1`` means unlimited.
    """
    try:
        if user.subscription and user.subscription.tier:
            limit = user.subscription.tier.max_portfolios
            if isinstance(limit, int):
                return limit
    except Exception:
        pass

    # Fallback: look up Free tier directly
    from src.database.billing_models import SubscriptionTier

    try:
        free_tier = db.query(SubscriptionTier).filter(SubscriptionTier.name == "Free").first()
        if free_tier and isinstance(free_tier.max_portfolios, int):
            return free_tier.max_portfolios
    except Exception:
        pass
    return _DEFAULT_MAX_PORTFOLIOS


def _get_tier_name(user: User) -> str:
    """Return the human-readable tier name for error messages."""
    try:
        if user.subscription and user.subscription.tier:
            return user.subscription.tier.name
    except Exception:
        pass
    return "Free"


# =============================================================================
# PORTFOLIO CRUD
# =============================================================================


@router.get("", response_model=PortfolioListResponse)
@router.get("/", response_model=PortfolioListResponse)
@limiter.limit("100/minute")
def list_portfolios(
    request: Request,
    include_inactive: bool = Query(False, description="Include inactive portfolios"),
    pagination: PaginationParams = Depends(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List all portfolios for the current user (paginated)."""
    query = db.query(Portfolio).filter(Portfolio.user_id == current_user.id)

    if not include_inactive:
        query = query.filter(Portfolio.is_active.is_(True))

    total = query.count()
    portfolios = (
        query.order_by(Portfolio.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
        .all()
    )

    items = []
    for p in portfolios:
        current_value, gain_loss, gain_pct = _compute_portfolio_value(p)
        items.append(
            {
                "id": str(p.id),
                "name": p.portfolio_name,
                "description": p.description,
                "capital": float(p.capital) if p.capital else 0,
                "current_value": current_value,
                "total_return": gain_loss,
                "total_gain_loss": gain_loss,
                "total_gain_loss_percent": gain_pct,
                "risk_tolerance": p.risk_tolerance.value if p.risk_tolerance else None,
                "is_active": p.is_active,
                "holdings_count": len([inv for inv in (p.investments or []) if not inv.is_deleted])
                or (len(p.positions) if p.positions and isinstance(p.positions, dict) else 0),
                "target_allocation": p.target_allocation if p.target_allocation else {},
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
        )

    return pagination.response(items, total, key="portfolios")


@router.post("/", status_code=status.HTTP_201_CREATED, response_model=PortfolioCreateResponse)
@limiter.limit("100/minute")
def create_portfolio(
    request: Request,
    portfolio: PortfolioCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create a new portfolio."""
    # Check tier-based portfolio limit
    existing_count = db.query(Portfolio).filter(Portfolio.user_id == current_user.id).count()
    max_portfolios = _get_max_portfolios(current_user, db)
    tier_name = _get_tier_name(current_user)

    if max_portfolios != -1 and existing_count >= max_portfolios:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Your {tier_name} plan allows up to {max_portfolios} portfolio(s). "
                f"You currently have {existing_count}. "
                f"Upgrade your plan to create more."
            ),
        )

    # Validate risk tolerance if provided
    risk_tolerance = None
    if portfolio.risk_tolerance:
        try:
            risk_tolerance = RiskTolerance(portfolio.risk_tolerance)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid risk tolerance. Must be: {[r.value for r in RiskTolerance]}",
            )

    # Auto-increment name on duplicates (e.g. "My Portfolio" → "My Portfolio (2)")
    base_name = portfolio.name
    existing_names = {
        row[0]
        for row in db.query(Portfolio.portfolio_name)
        .filter(Portfolio.user_id == current_user.id)
        .all()
    }
    final_name = base_name
    if final_name in existing_names:
        counter = 2
        while f"{base_name} ({counter})" in existing_names:
            counter += 1
        final_name = f"{base_name} ({counter})"

    new_portfolio = Portfolio(
        user_id=current_user.id,
        portfolio_name=final_name,
        description=portfolio.description,
        capital=Decimal(str(portfolio.capital)),
        current_value=Decimal(str(portfolio.capital)),  # Initially equals capital
        total_return=Decimal("0"),
        positions={},  # Empty positions dict
        target_allocation=portfolio.target_allocation or {},
        risk_tolerance=risk_tolerance or current_user.risk_tolerance,
        is_active=True,
        created_at=datetime.now(UTC),
    )

    db.add(new_portfolio)
    try:
        db.commit()
    except IntegrityError:
        # Race condition: another request created the same name concurrently
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A portfolio named '{final_name}' already exists — please retry",
        )
    db.refresh(new_portfolio)

    logger.info(f"Portfolio created: {new_portfolio.id} by user {current_user.username}")

    return {
        "id": str(new_portfolio.id),
        "name": new_portfolio.portfolio_name,
        "capital": float(new_portfolio.capital),
        "message": "Portfolio created successfully",
    }


# Register POST on "" (no trailing slash) – stacking decorators loses the first
router.add_api_route(
    "",
    create_portfolio,
    methods=["POST"],
    status_code=status.HTTP_201_CREATED,
    response_model=PortfolioCreateResponse,
)


@router.post("/guided", status_code=status.HTTP_201_CREATED, response_model=GuidedPortfolioResponse)
@limiter.limit("20/minute")
def create_guided_portfolio(
    request: Request,
    payload: GuidedPortfolioCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_info: dict = Depends(require_credits("guided_portfolio")),
) -> dict[str, Any]:
    """Create a portfolio via the guided wizard.

    Workflow:
    1. Validate the selected strategy exists and is suitable
    2. Check tier-based portfolio limit
    3. Resolve aligned stocks for the strategy (from ``StockStrategyAlignment``)
    4. Compute equal-weight or score-weighted allocation
    5. Create portfolio + Investment positions via ``PositionService``
    6. Return portfolio summary with created positions
    """
    from src.database.models import PortfolioType
    from src.database.strategy_models import InvestmentStrategy
    from src.services.strategy_alignment import StrategyAlignmentService

    # 1. Load strategy
    strategy = (
        db.query(InvestmentStrategy).filter(InvestmentStrategy.id == payload.strategy_id).first()
    )
    if not strategy:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Strategy with ID {payload.strategy_id} not found",
        )

    # 2. Tier-based portfolio limit
    existing_count = db.query(Portfolio).filter(Portfolio.user_id == current_user.id).count()
    max_portfolios = _get_max_portfolios(current_user, db)
    tier_name = _get_tier_name(current_user)

    if max_portfolios != -1 and existing_count >= max_portfolios:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Your {tier_name} plan allows up to {max_portfolios} portfolio(s). "
                f"You currently have {existing_count}. "
                f"Upgrade your plan to create more."
            ),
        )

    # 3. Get aligned stocks
    alignment_svc = StrategyAlignmentService(db_session=db)
    aligned_stocks = alignment_svc.get_aligned_stocks(
        strategy_id=strategy.id,
        strategy_slug=strategy.slug,
        limit=payload.max_positions,
        min_alignment=40.0,
    )

    if not aligned_stocks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No aligned stocks found for this strategy. Try a different strategy.",
        )

    # 4. Compute allocation (score-weighted)
    total_score = sum(float(s.get("alignment_score", 50)) for s in aligned_stocks)
    target_allocation: dict[str, float] = {}
    for stock in aligned_stocks:
        ticker = stock.get("ticker", "").upper()
        score = float(stock.get("alignment_score", 50))
        weight = round((score / total_score) * 100, 2) if total_score > 0 else 0
        if ticker and weight > 0:
            target_allocation[ticker] = weight

    # Normalise to exactly 100%
    alloc_sum = sum(target_allocation.values())
    if alloc_sum > 0 and abs(alloc_sum - 100) > 0.01:
        scale = 100.0 / alloc_sum
        target_allocation = {t: round(w * scale, 2) for t, w in target_allocation.items()}

    # 5. Deduplicate portfolio name
    base_name = payload.portfolio_name
    existing_names = {
        row[0]
        for row in db.query(Portfolio.portfolio_name)
        .filter(Portfolio.user_id == current_user.id)
        .all()
    }
    final_name = base_name
    if final_name in existing_names:
        counter = 2
        while f"{base_name} ({counter})" in existing_names:
            counter += 1
        final_name = f"{base_name} ({counter})"

    # 6. Create portfolio
    risk_tolerance = _map_risk_score_to_tolerance(payload.risk_score)
    new_portfolio = Portfolio(
        user_id=current_user.id,
        portfolio_name=final_name,
        description=f"Guided portfolio using {strategy.name} strategy",
        capital=Decimal(str(payload.capital)),
        current_value=Decimal(str(payload.capital)),
        total_return=Decimal("0"),
        positions={},
        target_allocation=target_allocation,
        risk_tolerance=risk_tolerance,
        is_active=True,
        portfolio_type=PortfolioType.STANDARD,
        created_at=datetime.now(UTC),
    )
    db.add(new_portfolio)
    db.flush()  # Get the portfolio ID

    # 7. Create positions via PositionService
    svc = PositionService(db)
    positions_created = 0
    for ticker, weight_pct in target_allocation.items():
        # Calculate position size from weight and capital
        position_value = payload.capital * (weight_pct / 100.0)
        if position_value < 1:
            continue

        # Try to get current price for accurate quantity
        price = _fetch_price_for_guided(ticker)
        if price <= 0:
            continue

        quantity = round(position_value / price, 4)
        if quantity <= 0:
            continue

        svc.add_position(
            portfolio_id=new_portfolio.id,
            ticker=ticker,
            quantity=quantity,
            price=price,
            source=PositionSource.STRATEGY,
            is_paper=True,
            strategy_id=strategy.id,
            target_weight=weight_pct,
        )
        positions_created += 1

    # 8. Recalculate portfolio value from created positions
    positions = svc.list_positions(new_portfolio.id)
    total_value = sum(float(p.current_value or 0) for p in positions)
    total_cost = sum(float(p.cost_basis or 0) for p in positions)
    remaining_cash = float(new_portfolio.capital) - total_cost
    new_value = total_value + max(remaining_cash, 0)
    new_portfolio.current_value = Decimal(str(round(new_value, 2)))
    new_portfolio.total_return = new_portfolio.current_value - new_portfolio.capital

    # Recalculate weights
    svc.update_weights(new_portfolio.id)

    db.commit()

    logger.info(
        f"Guided portfolio '{final_name}' (id={new_portfolio.id}) created "
        f"with {positions_created} positions from strategy '{strategy.name}' "
        f"for user {current_user.id}"
    )

    return {
        "portfolio_id": str(new_portfolio.id),
        "portfolio_name": final_name,
        "strategy_id": strategy.id,
        "strategy_name": strategy.name,
        "capital": payload.capital,
        "positions_created": positions_created,
        "target_allocation": target_allocation,
        "message": (
            f"Portfolio '{final_name}' created with {positions_created} positions "
            f"using the {strategy.name} strategy"
        ),
    }


def _map_risk_score_to_tolerance(score: int) -> RiskTolerance:
    """Map a 1-10 risk questionnaire score to RiskTolerance enum."""
    if score <= 3:
        return RiskTolerance.CONSERVATIVE
    elif score <= 7:
        return RiskTolerance.MODERATE
    else:
        return RiskTolerance.AGGRESSIVE


def _fetch_price_for_guided(ticker: str) -> float:
    """Fetch current price for position sizing (best-effort, no failure)."""
    try:
        from src.services.fmp_client import FMPClient

        client = FMPClient()
        quote = client.get_quote(ticker)
        if quote and isinstance(quote, dict):
            price = quote.get("price") or quote.get("current_price", 0)
            if price and float(price) > 0:
                return float(price)
    except Exception:
        pass
    return 0.0


@router.get("/{portfolio_id}", response_model=PortfolioDetailResponse)
@limiter.limit("100/minute")
def get_portfolio(
    request: Request,
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get detailed portfolio information."""
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)

    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    # Read from relational investments (preferred) with JSON fallback
    active_investments = [inv for inv in (portfolio.investments or []) if not inv.is_deleted]

    if active_investments:
        positions = [
            {
                "symbol": inv.ticker,
                "quantity": float(inv.quantity),
                "entry_price": float(inv.avg_cost or inv.purchase_price),
                "current_price": float(inv.current_price or inv.purchase_price),
                "market_value": float(inv.current_value or 0),
                "unrealized_pnl": float(inv.unrealized_pnl or 0),
                "unrealized_pnl_percent": (
                    float(
                        (inv.current_price - (inv.avg_cost or inv.purchase_price))
                        / (inv.avg_cost or inv.purchase_price)
                        * 100
                    )
                    if inv.current_price and (inv.avg_cost or inv.purchase_price)
                    else 0
                ),
                "weight": inv.weight or 0,
                "notes": inv.notes or "",
                "source": inv.source.value if inv.source else "manual",
                "is_paper": inv.is_paper,
            }
            for inv in active_investments
        ]
    else:
        # Legacy JSON fallback
        positions = []
        if portfolio.positions:
            positions_data = (
                portfolio.positions
                if isinstance(portfolio.positions, dict)
                else json.loads(portfolio.positions)
            )
            positions = [
                {
                    "symbol": symbol,
                    "quantity": pos.get("quantity", 0),
                    "entry_price": pos.get("entry_price", 0),
                    "current_price": pos.get("current_price", pos.get("entry_price", 0)),
                    "market_value": pos.get("market_value", 0),
                    "unrealized_pnl": pos.get("unrealized_pnl", 0),
                    "unrealized_pnl_percent": pos.get("unrealized_pnl_percent", 0),
                    "weight": pos.get("weight", 0),
                    "notes": pos.get("notes", ""),
                }
                for symbol, pos in positions_data.items()
            ]

    # Compute live value from positions (avoids stale current_value column)
    current_value, gain_loss, gain_pct = _compute_portfolio_value(portfolio)
    capital = float(portfolio.capital) if portfolio.capital else 0
    total_cost_basis = sum(p.get("entry_price", 0) * p.get("quantity", 0) for p in positions)
    cash = capital - total_cost_basis

    return {
        "id": str(portfolio.id),
        "name": portfolio.portfolio_name,
        "description": portfolio.description,
        "capital": capital,
        "current_value": current_value,
        "cash": max(0, cash),
        "total_return": gain_loss,
        "total_return_percent": gain_pct,
        "risk_tolerance": portfolio.risk_tolerance.value
        if portfolio.risk_tolerance
        else "moderate",
        "is_active": portfolio.is_active,
        "positions": positions,
        "position_count": len(positions),
        "created_at": portfolio.created_at.isoformat() if portfolio.created_at else None,
        "updated_at": portfolio.updated_at.isoformat() if portfolio.updated_at else None,
    }


@router.patch("/{portfolio_id}", response_model=MessageResponse)
@limiter.limit("100/minute")
def update_portfolio(
    request: Request,
    portfolio_id: str,
    update: PortfolioUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update portfolio details."""
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)

    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    if update.name is not None:
        portfolio.portfolio_name = update.name

    if update.description is not None:
        portfolio.description = update.description

    if update.risk_tolerance is not None:
        try:
            portfolio.risk_tolerance = RiskTolerance(update.risk_tolerance)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid risk tolerance. Must be: {[r.value for r in RiskTolerance]}",
            )

    if update.is_active is not None:
        portfolio.is_active = update.is_active

    portfolio.updated_at = datetime.now(UTC)
    db.commit()

    return {"message": "Portfolio updated successfully"}


@router.delete("/{portfolio_id}", response_model=MessageResponse)
@limiter.limit("100/minute")
def delete_portfolio(
    request: Request,
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a portfolio (soft delete - marks as inactive)."""
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)

    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    # Check for open positions (relational first, JSON fallback)
    active_investments = [inv for inv in (portfolio.investments or []) if not inv.is_deleted]
    if active_investments:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete portfolio with open positions. Close all positions first.",
        )
    # Also check legacy JSON in case migration hasn't run yet
    if not active_investments and portfolio.positions:
        positions_data = (
            portfolio.positions
            if isinstance(portfolio.positions, dict)
            else json.loads(portfolio.positions)
        )
        if positions_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot delete portfolio with open positions. Close all positions first.",
            )

    # Soft delete
    portfolio.is_active = False
    portfolio.updated_at = datetime.now(UTC)
    db.commit()

    logger.info(f"Portfolio deleted: {portfolio_id} by user {current_user.username}")

    return {"message": "Portfolio deleted successfully"}


# =============================================================================
# POSITION MANAGEMENT
# =============================================================================


@router.get("/{portfolio_id}/positions", response_model=PortfolioPositionsResponse)
@limiter.limit("100/minute")
def get_positions(
    request: Request,
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get all positions in a portfolio."""
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)

    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    # Read from relational investments (preferred) with JSON fallback
    svc = PositionService(db)
    investments = svc.list_positions(portfolio.id)

    if investments:
        positions = [
            {
                "symbol": inv.ticker,
                "quantity": float(inv.quantity),
                "entry_price": float(inv.avg_cost or inv.purchase_price),
                "current_price": float(inv.current_price or inv.purchase_price),
                "market_value": float(inv.current_value or 0),
                "unrealized_pnl": float(inv.unrealized_pnl or 0),
                "unrealized_pnl_percent": (
                    float(
                        (inv.current_price - (inv.avg_cost or inv.purchase_price))
                        / (inv.avg_cost or inv.purchase_price)
                        * 100
                    )
                    if inv.current_price and (inv.avg_cost or inv.purchase_price)
                    else 0
                ),
                "weight": inv.weight or 0,
                "notes": inv.notes or "",
                "source": inv.source.value if inv.source else "manual",
                "is_paper": inv.is_paper,
            }
            for inv in investments
        ]
    else:
        # Legacy JSON fallback
        positions = []
        if portfolio.positions:
            positions_data = (
                portfolio.positions
                if isinstance(portfolio.positions, dict)
                else json.loads(portfolio.positions)
            )
            positions = [
                {
                    "symbol": symbol,
                    "quantity": pos.get("quantity", 0),
                    "entry_price": pos.get("entry_price", 0),
                    "current_price": pos.get("current_price", pos.get("entry_price", 0)),
                    "market_value": pos.get("market_value", 0),
                    "unrealized_pnl": pos.get("unrealized_pnl", 0),
                    "unrealized_pnl_percent": pos.get("unrealized_pnl_percent", 0),
                    "weight": pos.get("weight", 0),
                    "notes": pos.get("notes", ""),
                }
                for symbol, pos in positions_data.items()
            ]

    return {"positions": positions, "count": len(positions)}


@router.post(
    "/{portfolio_id}/positions", response_model=PortfolioPositionAddResponse, status_code=201
)
@limiter.limit("100/minute")
async def add_position(
    request: Request,
    portfolio_id: str,
    position: PositionAdd,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Add a position to the portfolio."""
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)

    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    if not portfolio.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot modify inactive portfolio"
        )

    # Get market price if entry_price not provided
    entry_price = position.entry_price
    if entry_price is None:
        from src.services.market_service import MarketService

        try:
            market = MarketService()
            quote = await market.get_quote(position.symbol)
            entry_price = quote.get("price", 0)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Could not get market price for {position.symbol}. Please provide entry_price."
                ),
            )

    # Check available cash using PositionService
    svc = PositionService(db)
    existing_positions = svc.list_positions(portfolio.id)
    current_invested = sum(
        float(inv.quantity) * float(inv.avg_cost or inv.purchase_price)
        for inv in existing_positions
    )
    # Fallback to JSON if no relational positions yet
    if not existing_positions and portfolio.positions:
        json_positions = (
            portfolio.positions
            if isinstance(portfolio.positions, dict)
            else json.loads(portfolio.positions)
        )
        current_invested = sum(
            p.get("quantity", 0) * p.get("entry_price", 0) for p in json_positions.values()
        )

    cost = position.quantity * entry_price
    available_cash = float(portfolio.capital) - current_invested

    if cost > available_cash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient funds. Available: ${available_cash:,.2f}, Required: ${cost:,.2f}",
        )

    # Add position via PositionService (handles cost averaging + dual-write)
    symbol = position.symbol.upper()
    investment = svc.add_position(
        portfolio.id,
        ticker=symbol,
        quantity=position.quantity,
        price=entry_price,
        notes=position.notes,
        source=PositionSource.MANUAL,
        is_paper=True,
    )

    portfolio.updated_at = datetime.now(UTC)
    db.commit()

    logger.info(
        f"Position added: {symbol} x{position.quantity} @ ${entry_price} "
        f"to portfolio {portfolio_id}"
    )

    return {
        "message": f"Added {position.quantity} shares of {symbol} at ${entry_price:.2f}",
        "position": {
            "quantity": float(investment.quantity),
            "entry_price": float(investment.avg_cost or investment.purchase_price),
            "current_price": float(investment.current_price or entry_price),
            "market_value": float(investment.current_value or 0),
            "unrealized_pnl": float(investment.unrealized_pnl or 0),
            "unrealized_pnl_percent": 0,
            "notes": investment.notes or "",
            "source": investment.source.value if investment.source else "manual",
        },
    }


@router.delete("/{portfolio_id}/positions/{symbol}", response_model=PortfolioPositionRemoveResponse)
@limiter.limit("100/minute")
def remove_position(
    request: Request,
    portfolio_id: str,
    symbol: str,
    quantity: float | None = Query(None, gt=0, description="Partial sell quantity"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Remove a position from the portfolio."""
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)

    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    symbol = symbol.upper()

    # Use PositionService (handles relational + dual-write to JSON)
    svc = PositionService(db)
    investment = svc.get_position(portfolio.id, symbol)

    if not investment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Position {symbol} not found in portfolio",
        )

    result = svc.remove_position(portfolio.id, symbol, sell_quantity=quantity)

    # Update total return with realized PnL
    realized_pnl = result.get("realized_pnl", 0)
    portfolio.total_return = Decimal(str(float(portfolio.total_return or 0) + realized_pnl))
    portfolio.updated_at = datetime.now(UTC)
    db.commit()

    logger.info(f"Position removed: {symbol} from portfolio {portfolio_id}")

    return {"message": result["message"], "realized_pnl": realized_pnl}


# =============================================================================
# PORTFOLIO ANALYSIS (CREDIT-BASED)
# =============================================================================


@router.get("/{portfolio_id}/analysis", response_model=PortfolioAnalysisWrapperResponse)
@limiter.limit("100/minute")
def analyze_portfolio(
    request: Request,
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("portfolio_analysis")),
) -> dict[str, Any]:
    """
    Perform comprehensive portfolio analysis.

    **Cost: 5 credits**

    Returns:
    - Risk metrics (volatility, Sharpe, beta)
    - Diversification score
    - Sector allocation
    - Optimization suggestions
    """
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)

    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    # Deduct credits
    # Credits already checked by dependency
    # Run analysis
    from src.agents.risk_manager import RiskManager

    try:
        risk_agent = RiskManager()

        # Prefer relational investments, fall back to JSON blob
        svc = PositionService(db)
        investments = svc.list_positions(portfolio.id)

        if investments:
            positions = {
                inv.ticker: {
                    "quantity": float(inv.quantity),
                    "entry_price": float(inv.avg_cost or inv.purchase_price),
                    "current_price": float(inv.current_price or inv.purchase_price),
                    "market_value": float(inv.current_value or 0),
                    "unrealized_pnl": float(inv.unrealized_pnl or 0),
                }
                for inv in investments
            }
        else:
            positions = (
                portfolio.positions
                if isinstance(portfolio.positions, dict)
                else (json.loads(portfolio.positions) if portfolio.positions else {})
            )

        if not positions:
            return {
                "portfolio_id": portfolio_id,
                "message": "Portfolio has no positions to analyze",
                "credits_used": credit_check.get("credits_deducted", 0),
            }

        # Build holdings weights
        symbols = list(positions.keys())
        total_value = (
            float(portfolio.current_value) if portfolio.current_value else float(portfolio.capital)
        )
        weights = {}
        for s, p in positions.items():
            mv = p.get("market_value", 0) if isinstance(p, dict) else 0
            weights[s] = mv / total_value if total_value > 0 else 1.0 / len(positions)

        # Run full risk assessment through the risk engine
        risk_data = risk_agent.assess_portfolio(
            holdings=weights, capital=total_value, risk_tolerance=5
        )

        analysis = {
            "portfolio_id": portfolio_id,
            "symbols": symbols,
            "weights": weights,
            "metrics": {
                "total_value": total_value,
                "position_count": len(positions),
                "largest_position": max(weights.values()) if weights else 0,
            },
            "risk_metrics": {
                "risk_score": risk_data.get("risk_score", 0),
                "recommendation": risk_data.get("recommendation", ""),
                "var_95": round(risk_data.get("var_95", 0), 2),
                "var_99": round(risk_data.get("var_99", 0), 2),
                "parametric_var_95": round(risk_data.get("parametric_var_95", 0), 2),
                "parametric_var_99": round(risk_data.get("parametric_var_99", 0), 2),
                "cvar_95": round(risk_data.get("cvar_95", 0), 2),
                "max_drawdown": round(risk_data.get("max_drawdown", 0), 4),
                "avg_drawdown": round(risk_data.get("avg_drawdown", 0), 4),
                "recovery_time_days": round(risk_data.get("recovery_time_days", 0), 1),
                "portfolio_volatility": round(risk_data.get("portfolio_volatility", 0), 4),
                "portfolio_beta": round(risk_data.get("portfolio_beta", 0), 3),
                "sharpe_ratio": round(risk_data.get("sharpe_ratio", 0), 3),
                "sortino_ratio": round(risk_data.get("sortino_ratio", 0), 3),
                "treynor_ratio": round(risk_data.get("treynor_ratio", 0), 3),
                "calmar_ratio": round(risk_data.get("calmar_ratio", 0), 3),
                "r_squared": round(risk_data.get("r_squared", 0), 3),
            },
            "stress_tests": risk_data.get("stress_test_results", {}),
            "position_limits": risk_data.get("position_limits", {}),
            "credits_used": credit_check.get("credits_deducted", 0),
            "credits_remaining": credit_check.get("balance_after", 0),
        }

        return analysis

    except Exception as e:
        logger.error(f"Portfolio analysis error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to analyze portfolio"
        )


# ── C6: Dry-Run Rebalance Analysis ──────────────────────────────────────────


@router.get("/{portfolio_id}/rebalance/analysis", response_model=RebalanceAnalysisResponse)
@limiter.limit("100/minute")
def get_rebalance_analysis(
    request: Request,
    portfolio_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Dry-run rebalance analysis — returns the full plan without executing.

    **Cost: 0 credits** (read-only analysis)

    Shows drift per position, proposed actions, suitability scores, and
    substitute candidates (if applicable). Use this before committing to
    an actual rebalance.
    """
    from src.agents.rebalancing_agent import RebalancingAgent

    agent = RebalancingAgent(db)
    plan = agent.evaluate(
        portfolio_id=portfolio_id,
        user_id=current_user.id,
        trigger_type="manual",
    )

    return {
        "portfolio_id": portfolio_id,
        "needs_rebalance": plan.needs_rebalance,
        "max_drift": round(plan.max_drift, 6),
        "total_trade_value": round(plan.total_trade_value, 2),
        "actions": plan.actions,
        "analyzed_at": datetime.now(UTC).isoformat(),
    }


@router.post("/{portfolio_id}/rebalance", response_model=RebalanceSuggestionsResponse)
@limiter.limit("100/minute")
def get_rebalance_suggestions(
    request: Request,
    portfolio_id: str,
    body: RebalanceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("portfolio_optimization")),
) -> dict[str, Any]:
    """
    Get portfolio rebalancing suggestions.

    **Cost: 10 credits**

    Provides trade suggestions to rebalance portfolio to target allocation.
    """
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)

    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    # Deduct credits
    # Credits already checked by dependency

    # Prefer relational investments, fall back to JSON blob
    svc = PositionService(db)
    investments = svc.list_positions(portfolio.id)

    if investments:
        positions = {
            inv.ticker: {
                "quantity": float(inv.quantity),
                "entry_price": float(inv.avg_cost or inv.purchase_price),
                "current_price": float(inv.current_price or inv.purchase_price),
                "market_value": float(inv.current_value or 0),
            }
            for inv in investments
        }
    else:
        positions = (
            portfolio.positions
            if isinstance(portfolio.positions, dict)
            else (json.loads(portfolio.positions) if portfolio.positions else {})
        )

    current_value = (
        float(portfolio.current_value) if portfolio.current_value else float(portfolio.capital)
    )

    # Calculate current allocation
    current_allocation = {
        s: (p.get("market_value", 0) / current_value) * 100 for s, p in positions.items()
    }

    # Get target allocation
    target_allocation = body.target_allocation
    if not target_allocation and body.use_strategy:
        # Strategy-based rebalancing is a planned future feature
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Strategy-based rebalancing not yet implemented",
        )

    if not target_allocation:
        # Default to equal weight
        target_allocation = {s: 100 / len(positions) for s in positions.keys()}

    # Validate target sums to ~100%
    total_target = sum(target_allocation.values())
    if abs(total_target - 100) > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Target allocation must sum to 100%, got {total_target:.1f}%",
        )

    # Calculate trades needed
    trades = []
    for symbol in set(list(current_allocation.keys()) + list(target_allocation.keys())):
        current_pct = current_allocation.get(symbol, 0)
        target_pct = target_allocation.get(symbol, 0)
        diff_pct = target_pct - current_pct

        if abs(diff_pct) > 0.5:  # Only suggest if difference > 0.5%
            diff_value = (diff_pct / 100) * current_value
            trades.append(
                {
                    "symbol": symbol,
                    "action": "BUY" if diff_pct > 0 else "SELL",
                    "current_weight": round(current_pct, 2),
                    "target_weight": round(target_pct, 2),
                    "difference_pct": round(diff_pct, 2),
                    "estimated_value": round(abs(diff_value), 2),
                }
            )

    # Sort by absolute difference
    trades.sort(key=lambda x: abs(x["difference_pct"]), reverse=True)

    return {
        "portfolio_id": portfolio_id,
        "current_value": current_value,
        "trades": trades,
        "trade_count": len(trades),
        "total_turnover": sum(abs(t["estimated_value"]) for t in trades),
        "credits_used": credit_check.get("credits_deducted", 0),
        "credits_remaining": credit_check.get("balance_after", 0),
        "disclaimer": "These are suggestions only. Review carefully before executing.",
    }


# =============================================================================
# PERFORMANCE & EXPORT
# =============================================================================


@router.get("/{portfolio_id}/performance", response_model=PortfolioPerformanceResponse)
@limiter.limit("100/minute")
def get_portfolio_performance(
    request: Request,
    portfolio_id: str,
    period: str = Query("1M", description="Period: 1W, 1M, 3M, 6M, 1Y, ALL"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Get portfolio performance over time.

    Returns time-series data of portfolio value and per-position returns.
    """
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)

    if not portfolio:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Portfolio not found",
        )

    capital = float(portfolio.capital) if portfolio.capital else 0
    current_value = float(portfolio.current_value) if portfolio.current_value else capital
    total_return = float(portfolio.total_return) if portfolio.total_return else 0

    # Prefer relational investments, fall back to JSON blob
    svc = PositionService(db)
    investments = svc.list_positions(portfolio.id)

    if investments:
        positions = {
            inv.ticker: {
                "quantity": float(inv.quantity),
                "entry_price": float(inv.avg_cost or inv.purchase_price),
                "current_price": float(inv.current_price or inv.purchase_price),
                "market_value": float(inv.current_value or 0),
                "unrealized_pnl": float(inv.unrealized_pnl or 0),
                "unrealized_pnl_percent": (
                    float(
                        (inv.current_price - (inv.avg_cost or inv.purchase_price))
                        / (inv.avg_cost or inv.purchase_price)
                        * 100
                    )
                    if inv.current_price and (inv.avg_cost or inv.purchase_price)
                    else 0
                ),
            }
            for inv in investments
        }
    else:
        positions = (
            portfolio.positions
            if isinstance(portfolio.positions, dict)
            else (json.loads(portfolio.positions) if portfolio.positions else {})
        )

    position_returns = []
    for symbol, pos in positions.items():
        entry = pos.get("entry_price", 0)
        current = pos.get("current_price", entry)
        qty = pos.get("quantity", 0)
        mv = pos.get("market_value", qty * current)
        pnl = pos.get("unrealized_pnl", (current - entry) * qty)
        pnl_pct = pos.get("unrealized_pnl_percent", ((current / entry - 1) * 100) if entry else 0)

        position_returns.append(
            {
                "symbol": symbol,
                "entry_price": entry,
                "current_price": current,
                "quantity": qty,
                "market_value": mv,
                "unrealized_pnl": round(pnl, 2),
                "unrealized_pnl_percent": round(pnl_pct, 2),
                "weight": round((mv / current_value * 100) if current_value else 0, 2),
            }
        )

    return {
        "portfolio_id": portfolio_id,
        "period": period,
        "capital": capital,
        "current_value": current_value,
        "total_return": total_return,
        "total_return_percent": round((current_value / capital - 1) * 100, 2) if capital > 0 else 0,
        "positions": position_returns,
        "generated_at": datetime.now(UTC).isoformat(),
    }


@router.get("/{portfolio_id}/export")
@limiter.limit("100/minute")
def export_portfolio(
    request: Request,
    portfolio_id: str,
    format: str = Query("pdf", description="Export format: pdf, csv, excel"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """
    Export portfolio report as PDF, CSV, or Excel.

    Returns a downloadable file.
    """
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)

    if not portfolio:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Portfolio not found",
        )

    # Validate format
    allowed_formats = {"pdf", "csv", "excel"}
    if format not in allowed_formats:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid format. Supported: {sorted(allowed_formats)}",
        )

    # Build analysis results dict for ReportExporter
    capital = float(portfolio.capital) if portfolio.capital else 0
    current_value = float(portfolio.current_value) if portfolio.current_value else capital

    # Prefer relational investments, fall back to JSON blob
    svc = PositionService(db)
    investments = svc.list_positions(portfolio.id)

    if investments:
        positions = {
            inv.ticker: {
                "quantity": float(inv.quantity),
                "entry_price": float(inv.avg_cost or inv.purchase_price),
                "current_price": float(inv.current_price or inv.purchase_price),
                "market_value": float(inv.current_value or 0),
            }
            for inv in investments
        }
    else:
        positions = (
            portfolio.positions
            if isinstance(portfolio.positions, dict)
            else (json.loads(portfolio.positions) if portfolio.positions else {})
        )

    holdings = []
    for symbol, pos in positions.items():
        entry = pos.get("entry_price", 0)
        current = pos.get("current_price", entry)
        qty = pos.get("quantity", 0)
        mv = pos.get("market_value", qty * current)
        weight = (mv / current_value) if current_value else 0

        holdings.append(
            {
                "ticker": symbol,
                "name": symbol,
                "shares": qty,
                "current_price": current,
                "market_value": mv,
                "weight": weight,
                "sector": pos.get("sector", "N/A"),
                "verdict": "N/A",
                "confidence": 0,
            }
        )

    analysis_results = {
        "portfolio_value": current_value,
        "holdings": holdings,
        "status": "completed",
        "risk_profile": portfolio.risk_tolerance.value if portfolio.risk_tolerance else "moderate",
        "risk_metrics": {},
        "allocation": {},
        "recommendations": [],
    }

    try:
        from src.utils.exports import ReportExporter

        exporter = ReportExporter(analysis_results)

        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        safe_name = (
            portfolio.portfolio_name.replace(" ", "_")[:30]
            if portfolio.portfolio_name
            else "portfolio"
        )

        if format == "pdf":
            content = exporter.to_pdf()
            media_type = "application/pdf"
            filename = f"{safe_name}_{timestamp}.pdf"
        elif format == "csv":
            csv_files = exporter.to_csv()
            if csv_files:
                # Return first CSV (holdings)
                key = next(iter(csv_files))
                content = csv_files[key]
            else:
                content = b"No data available"
            media_type = "text/csv"
            filename = f"{safe_name}_{timestamp}.csv"
        elif format == "excel":
            content = exporter.to_excel()
            media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            filename = f"{safe_name}_{timestamp}.xlsx"
        else:
            raise HTTPException(status_code=400, detail="Invalid format")

        return StreamingResponse(
            io.BytesIO(content),
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    except Exception:
        logger.exception("Portfolio export error")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Export service temporarily unavailable",
        )


# =============================================================================
# AI-POWERED ALLOCATION SUGGESTIONS
# =============================================================================


class SuggestAllocationRequest(BaseModel):
    """Request AI-generated allocation suggestions."""

    strategy_ids: list[str] = Field(
        ..., min_length=1, max_length=5, description="Strategy IDs to base allocation on"
    )


@router.post(
    "/{portfolio_id}/suggest-allocation",
    response_model=dict[str, Any],
)
@limiter.limit("100/minute")
def suggest_allocation(
    request: Request,
    portfolio_id: str,
    body: SuggestAllocationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Use AI agents to suggest a target allocation based on selected strategies.

    The AssetFinder screens for tickers matching each strategy's category,
    then distributes weights across strategies and candidates.
    """
    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)
    if not portfolio:
        raise HTTPException(status_code=404, detail="Portfolio not found")

    from src.agents.asset_finder import AssetFinder
    from src.database.strategy_models import InvestmentStrategy

    # Load requested strategies
    strategy_ids_int = []
    for sid in body.strategy_ids:
        try:
            strategy_ids_int.append(int(sid))
        except (ValueError, TypeError):
            continue

    strategies = (
        db.query(InvestmentStrategy).filter(InvestmentStrategy.id.in_(strategy_ids_int)).all()
    )

    if not strategies:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No valid strategies found for the given IDs",
        )

    # Use AssetFinder to screen candidates per strategy
    asset_finder = AssetFinder(universe="sp500")
    allocation: dict[str, float] = {}
    strategy_details: list[dict[str, Any]] = []
    weight_per_strategy = round(100.0 / len(strategies), 2)

    for strategy in strategies:
        category = strategy.category.value if strategy.category else "balanced"
        # Map category to AssetFinder filter key
        filter_key = _map_category_to_filter(category)
        tickers = asset_finder.find_assets(
            strategy=filter_key,
            max_results=5,
            fast_mode=True,
        )

        if not tickers:
            continue

        weight_per_ticker = round(weight_per_strategy / len(tickers), 2)
        for ticker in tickers:
            allocation[ticker] = allocation.get(ticker, 0) + weight_per_ticker

        strategy_details.append(
            {
                "strategy_id": str(strategy.id),
                "strategy_name": strategy.name,
                "category": category,
                "weight": weight_per_strategy,
                "tickers": tickers,
            }
        )

    # Normalize to 100%
    total = sum(allocation.values())
    if total > 0:
        allocation = {k: round(v / total * 100, 2) for k, v in allocation.items()}

    return {
        "portfolio_id": str(portfolio.id),
        "suggested_allocation": allocation,
        "strategies_used": strategy_details,
        "total_tickers": len(allocation),
    }


# =============================================================================
# COMPARISON
# =============================================================================


class CompareRequest(BaseModel):
    """Request body for portfolio comparison."""

    portfolio_ids: list[int] = Field(
        ..., min_length=2, max_length=5, description="2-5 portfolio IDs to compare"
    )


@router.post("/compare")
@limiter.limit("30/minute")
def compare_portfolios(
    request: Request,
    body: CompareRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Compare 2-5 portfolios side-by-side.

    Returns summary metrics, holdings overlap, and allocation breakdown
    for each portfolio. Zero credit cost — uses stored portfolio data.
    """
    # Fetch all requested portfolios (owned by user)
    portfolios = (
        db.query(Portfolio)
        .filter(
            Portfolio.id.in_(body.portfolio_ids),
            Portfolio.user_id == current_user.id,
            Portfolio.is_active.is_(True),
        )
        .all()
    )

    found_ids = {p.id for p in portfolios}
    missing = set(body.portfolio_ids) - found_ids
    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Portfolio(s) not found: {sorted(missing)}",
        )

    # Build comparison data for each portfolio
    summaries = []
    all_symbols: list[set[str]] = []

    for portfolio in portfolios:
        capital = float(portfolio.capital) if portfolio.capital else 0
        current_value = float(portfolio.current_value) if portfolio.current_value else capital
        total_return = float(portfolio.total_return) if portfolio.total_return else 0
        return_pct = round((current_value / capital - 1) * 100, 2) if capital > 0 else 0

        # Prefer relational investments, fall back to JSON blob
        svc = PositionService(db)
        inv_list = svc.list_positions(portfolio.id)

        if inv_list:
            positions = {
                inv.ticker: {
                    "quantity": float(inv.quantity),
                    "entry_price": float(inv.avg_cost or inv.purchase_price),
                    "current_price": float(inv.current_price or inv.purchase_price),
                    "market_value": float(inv.current_value or 0),
                }
                for inv in inv_list
            }
        else:
            positions = (
                portfolio.positions
                if isinstance(portfolio.positions, dict)
                else (json.loads(portfolio.positions) if portfolio.positions else {})
            )

        holdings: list[dict[str, Any]] = []
        symbols: set[str] = set()
        for symbol, pos in positions.items():
            symbols.add(symbol)
            entry = pos.get("entry_price", 0)
            current = pos.get("current_price", entry)
            qty = pos.get("quantity", 0)
            mv = pos.get("market_value", qty * current)
            weight = round((mv / current_value * 100) if current_value else 0, 2)
            pnl_pct = round(((current / entry - 1) * 100) if entry else 0, 2)
            holdings.append(
                {
                    "symbol": symbol,
                    "weight": weight,
                    "market_value": round(mv, 2),
                    "pnl_percent": pnl_pct,
                }
            )

        all_symbols.append(symbols)

        # Sort holdings by weight descending
        holdings.sort(key=lambda h: h["weight"], reverse=True)

        # Concentration: weight of top holding
        top_weight = holdings[0]["weight"] if holdings else 0

        summaries.append(
            {
                "portfolio_id": portfolio.id,
                "name": portfolio.portfolio_name,
                "capital": capital,
                "current_value": round(current_value, 2),
                "total_return": round(total_return, 2),
                "total_return_percent": return_pct,
                "holdings_count": len(holdings),
                "top_holding_weight": top_weight,
                "risk_tolerance": portfolio.risk_tolerance.value
                if portfolio.risk_tolerance
                else None,
                "holdings": holdings[:10],  # Top 10 by weight
                "created_at": portfolio.created_at.isoformat() if portfolio.created_at else None,
            }
        )

    # Compute holdings overlap (Jaccard similarity between each pair)
    overlap_matrix: list[dict[str, Any]] = []
    for i in range(len(all_symbols)):
        for j in range(i + 1, len(all_symbols)):
            intersection = all_symbols[i] & all_symbols[j]
            union = all_symbols[i] | all_symbols[j]
            jaccard = round(len(intersection) / len(union), 3) if union else 0
            overlap_matrix.append(
                {
                    "portfolio_a": summaries[i]["portfolio_id"],
                    "portfolio_b": summaries[j]["portfolio_id"],
                    "shared_symbols": sorted(intersection),
                    "shared_count": len(intersection),
                    "jaccard_similarity": jaccard,
                }
            )

    # Aggregate stats
    all_unique = set()
    for s in all_symbols:
        all_unique |= s

    return {
        "portfolios": summaries,
        "overlap": overlap_matrix,
        "aggregate": {
            "total_capital": round(sum(s["capital"] for s in summaries), 2),
            "total_value": round(sum(s["current_value"] for s in summaries), 2),
            "unique_symbols": len(all_unique),
            "avg_return_percent": round(
                sum(s["total_return_percent"] for s in summaries) / len(summaries), 2
            ),
        },
        "generated_at": datetime.now(UTC).isoformat(),
    }


def _map_category_to_filter(category: str) -> str:
    """Map a StrategyCategory value to an AssetFinder filter key."""
    mapping = {
        "value": "value",
        "growth": "growth",
        "momentum": "growth",  # momentum uses growth-like screening
        "income": "dividend",
        "quality": "balanced",
        "volatility": "defensive",
        "arbitrage": "balanced",
        "macro": "balanced",
        "quantitative": "balanced",
        "event_driven": "balanced",
        "alternative": "balanced",
        "multi_factor": "balanced",
        "sector": "balanced",
        "thematic": "tech_growth",
        "esg": "balanced",
    }
    return mapping.get(category, "balanced")
