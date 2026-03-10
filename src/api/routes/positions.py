"""
Unified Positions API Routes

Provides a flat, cross-portfolio view of all user positions plus bundling
operations. Positions live in the `investments` table; this router reads
exclusively via `PositionService`.

Endpoints:
  GET    /positions              — list ALL user positions across portfolios
  GET    /positions/{id}         — single position detail
  POST   /positions/bundle       — move selected positions into a new portfolio
  PATCH  /positions/{id}         — update position metadata (notes, target_weight)
  POST   /positions/prices       — batch-refresh current prices for user positions
"""

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.database.models import (
    PortfolioType,
    PositionSource,
    User,
)
from src.database.models import UserPortfolio as Portfolio
from src.services.position_service import PositionService
from src.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api/v1/positions", tags=["Positions"])


# =============================================================================
# SCHEMAS
# =============================================================================


class BundleRequest(BaseModel):
    """Bundle selected positions into a new portfolio."""

    name: str = Field(..., min_length=1, max_length=100, description="New portfolio name")
    description: str = Field("", max_length=500, description="Portfolio description")
    position_ids: list[int] = Field(
        ..., min_length=1, max_length=100, description="Position IDs to bundle"
    )


class PositionUpdateRequest(BaseModel):
    """Update position metadata."""

    notes: str | None = Field(None, max_length=500, description="Position notes")
    target_weight: float | None = Field(
        None, ge=0, le=100, description="Target weight in portfolio (%)"
    )


class PriceRefreshRequest(BaseModel):
    """Batch-refresh prices for positions."""

    tickers: list[str] | None = Field(
        None, max_length=100, description="Tickers to refresh (all if omitted)"
    )


# =============================================================================
# ENDPOINTS
# =============================================================================


@router.get("")
@limiter.limit("60/minute")
def list_all_positions(
    request: Request,
    source: str | None = Query(None, description="Filter by source (manual, strategy, rl_model)"),
    is_paper: bool | None = Query(None, description="Filter paper vs live"),
    portfolio_id: int | None = Query(None, description="Filter by portfolio"),
    include_deleted: bool = Query(False, description="Include soft-deleted positions"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List ALL positions for the current user across all portfolios."""
    svc = PositionService(db)
    positions = svc.list_user_positions(current_user.id, include_deleted=include_deleted)

    # Apply optional filters
    if source:
        try:
            source_enum = PositionSource(source)
            positions = [p for p in positions if p.source == source_enum]
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid source: {source}. Valid: {[s.value for s in PositionSource]}",
            )

    if is_paper is not None:
        positions = [p for p in positions if p.is_paper == is_paper]

    if portfolio_id is not None:
        positions = [p for p in positions if p.portfolio_id == portfolio_id]

    # Aggregate stats
    total_value = sum(float(p.current_value or 0) for p in positions)
    total_cost = sum(float(p.cost_basis or 0) for p in positions)
    total_unrealized_pnl = sum(float(p.unrealized_pnl or 0) for p in positions)

    return {
        "positions": [_serialise_position(p) for p in positions],
        "count": len(positions),
        "total_value": round(total_value, 2),
        "total_cost_basis": round(total_cost, 2),
        "total_unrealized_pnl": round(total_unrealized_pnl, 2),
        "total_unrealized_pnl_pct": (
            round((total_unrealized_pnl / total_cost) * 100, 2) if total_cost > 0 else 0
        ),
    }


@router.get("/{position_id}")
@limiter.limit("60/minute")
def get_position_detail(
    position_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get a single position by ID."""
    svc = PositionService(db)
    position = svc.get_position_by_id(position_id)

    if not position:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found",
        )

    # Verify ownership via the portfolio
    portfolio = db.query(Portfolio).filter(Portfolio.id == position.portfolio_id).first()
    if not portfolio or portfolio.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found",
        )

    return _serialise_position(position)


@router.post("/bundle", status_code=201)
@limiter.limit("10/minute")
def bundle_positions(
    payload: BundleRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Bundle selected positions into a new named portfolio.

    Validates that all positions belong to the current user, creates a new
    portfolio with type=BUNDLED, then moves the positions.
    """
    svc = PositionService(db)

    # Verify all positions belong to the user
    all_user_positions = svc.list_user_positions(current_user.id)
    user_position_ids = {p.id for p in all_user_positions}

    invalid_ids = set(payload.position_ids) - user_position_ids
    if invalid_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Position IDs not found: {sorted(invalid_ids)}",
        )

    # Create new portfolio
    new_portfolio = Portfolio(
        user_id=current_user.id,
        portfolio_name=payload.name,
        description=payload.description,
        capital=Decimal("0"),
        current_value=Decimal("0"),
        total_return=Decimal("0"),
        positions={},
        is_active=True,
        portfolio_type=PortfolioType.BUNDLED,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    db.add(new_portfolio)
    db.flush()  # Get the ID

    # Move positions into new portfolio
    moved = svc.move_positions(payload.position_ids, new_portfolio.id)

    # Update portfolio value from moved positions
    moved_positions = svc.list_positions(new_portfolio.id)
    total_value = sum(float(p.current_value or 0) for p in moved_positions)
    total_cost = sum(float(p.cost_basis or 0) for p in moved_positions)
    new_portfolio.current_value = Decimal(str(round(total_value, 2)))
    new_portfolio.capital = Decimal(str(round(total_cost, 2)))
    new_portfolio.total_return = new_portfolio.current_value - new_portfolio.capital

    # Recalculate weights
    svc.update_weights(new_portfolio.id)

    db.commit()

    logger.info(
        f"Bundled {moved} positions into portfolio '{payload.name}' "
        f"(id={new_portfolio.id}) for user {current_user.id}"
    )

    return {
        "portfolio_id": new_portfolio.id,
        "portfolio_name": payload.name,
        "positions_moved": moved,
        "total_value": round(total_value, 2),
        "message": f"Created portfolio '{payload.name}' with {moved} positions",
    }


@router.patch("/{position_id}")
@limiter.limit("30/minute")
def update_position_metadata(
    position_id: int,
    payload: PositionUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update position metadata (notes, target_weight)."""
    svc = PositionService(db)
    position = svc.get_position_by_id(position_id)

    if not position:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found",
        )

    # Verify ownership
    portfolio = db.query(Portfolio).filter(Portfolio.id == position.portfolio_id).first()
    if not portfolio or portfolio.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found",
        )

    if payload.notes is not None:
        position.notes = payload.notes
    if payload.target_weight is not None:
        position.target_weight = payload.target_weight

    position.updated_at = datetime.now(UTC)
    db.commit()

    return _serialise_position(position)


@router.post("/prices")
@limiter.limit("10/minute")
def refresh_prices(
    payload: PriceRefreshRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Batch-refresh current prices for user positions."""
    svc = PositionService(db)
    positions = svc.list_user_positions(current_user.id)

    if not positions:
        return {"updated": 0, "message": "No positions to update"}

    # Get unique tickers
    if payload.tickers:
        tickers = [t.upper().strip() for t in payload.tickers]
    else:
        tickers = list({p.ticker for p in positions})

    # Fetch current prices from data provider
    prices = _fetch_current_prices(tickers)

    if not prices:
        return {"updated": 0, "message": "Could not fetch prices"}

    # Update across all user portfolios
    portfolio_ids = {p.portfolio_id for p in positions}
    updated = 0
    for pid in portfolio_ids:
        updated += svc.update_prices(pid, prices)

    db.commit()

    return {
        "updated": updated,
        "tickers": list(prices.keys()),
        "message": f"Updated {updated} positions across {len(portfolio_ids)} portfolios",
    }


# =============================================================================
# PORTFOLIO ANALYTICS
# =============================================================================


@router.post("/{portfolio_id}/analytics")
@limiter.limit("20/minute")
def get_portfolio_analytics(
    portfolio_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get portfolio-level analytics: sector concentration, diversification, risk metrics."""
    from src.database.query_helpers import get_owned_portfolio

    portfolio = get_owned_portfolio(db, portfolio_id, current_user.id)
    if not portfolio:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Portfolio not found",
        )

    svc = PositionService(db)
    investments = svc.list_positions(portfolio.id)

    if not investments:
        # Fallback to JSON blob
        raw = portfolio.positions
        if isinstance(raw, str):
            raw = json.loads(raw)
        if not raw:
            return {
                "portfolio_id": portfolio_id,
                "holdings_count": 0,
                "sector_allocation": {},
                "concentration": {},
                "risk_metrics": {},
            }
        positions_data = {
            ticker: {
                "quantity": float(pos.get("quantity", 0)),
                "market_value": float(pos.get("market_value", 0)),
                "entry_price": float(pos.get("entry_price", 0)),
            }
            for ticker, pos in raw.items()
        }
    else:
        positions_data = {
            inv.ticker: {
                "quantity": float(inv.quantity),
                "market_value": float(inv.current_value or 0),
                "entry_price": float(inv.avg_cost or inv.purchase_price),
            }
            for inv in investments
        }

    total_value = sum(p["market_value"] for p in positions_data.values())
    if total_value <= 0:
        return {
            "portfolio_id": portfolio_id,
            "holdings_count": len(positions_data),
            "sector_allocation": {},
            "concentration": {"hhi": 0, "top_5_pct": 0},
            "risk_metrics": {},
        }

    # Calculate weight distribution
    weights = {}
    for ticker, pos in positions_data.items():
        weights[ticker] = pos["market_value"] / total_value if total_value > 0 else 0

    # Concentration metrics (HHI)
    hhi = sum(w**2 for w in weights.values()) * 10000  # HHI scale (0-10000)
    sorted_weights = sorted(weights.values(), reverse=True)
    top_5_pct = sum(sorted_weights[:5]) * 100

    # Sector allocation (fetch from data provider)
    sector_allocation = _fetch_sector_allocation(list(positions_data.keys()), weights)

    return {
        "portfolio_id": portfolio_id,
        "holdings_count": len(positions_data),
        "total_value": round(total_value, 2),
        "weights": {t: round(w * 100, 2) for t, w in weights.items()},
        "sector_allocation": sector_allocation,
        "concentration": {
            "hhi": round(hhi, 2),
            "hhi_label": (
                "Highly Concentrated" if hhi > 2500 else "Moderate" if hhi > 1500 else "Diversified"
            ),
            "top_5_pct": round(top_5_pct, 2),
        },
    }


# =============================================================================
# HELPERS
# =============================================================================


def _serialise_position(inv) -> dict[str, Any]:
    """Convert an Investment ORM object to an API-friendly dict."""
    return {
        "id": inv.id,
        "portfolio_id": inv.portfolio_id,
        "ticker": inv.ticker,
        "company_name": getattr(inv, "company_name", None),
        "quantity": float(inv.quantity),
        "avg_cost": float(inv.avg_cost or inv.purchase_price),
        "current_price": float(inv.current_price or inv.purchase_price),
        "market_value": float(inv.current_value or 0),
        "cost_basis": float(inv.cost_basis or 0),
        "unrealized_pnl": float(inv.unrealized_pnl or 0),
        "unrealized_pnl_pct": (
            round(
                float(inv.unrealized_pnl or 0) / float(inv.cost_basis) * 100,
                2,
            )
            if inv.cost_basis and float(inv.cost_basis) > 0
            else 0
        ),
        "realized_pnl": float(inv.realized_pnl or 0),
        "weight": float(inv.weight or 0),
        "target_weight": float(inv.target_weight) if inv.target_weight else None,
        "source": inv.source.value if inv.source else "manual",
        "side": inv.side or "long",
        "is_paper": inv.is_paper if inv.is_paper is not None else True,
        "notes": inv.notes or "",
        "created_at": inv.created_at.isoformat() if inv.created_at else None,
        "updated_at": inv.updated_at.isoformat() if inv.updated_at else None,
    }


def _fetch_current_prices(tickers: list[str]) -> dict[str, float]:
    """Fetch current prices from the data provider (best-effort, no failure)."""
    prices = {}
    try:
        from src.services.fmp_client import FMPClient

        client = FMPClient()
        for ticker in tickers:
            try:
                quote = client.get_quote(ticker)
                if quote and isinstance(quote, dict):
                    price = quote.get("price") or quote.get("current_price", 0)
                    if price and float(price) > 0:
                        prices[ticker] = float(price)
            except Exception:
                continue
    except Exception:
        logger.warning("Could not initialise FMPClient for price refresh")
    return prices


def _fetch_sector_allocation(tickers: list[str], weights: dict[str, float]) -> dict[str, float]:
    """Fetch sector info and compute weighted sector allocation."""
    sector_alloc: dict[str, float] = {}
    try:
        from src.services.fmp_client import FMPClient

        client = FMPClient()
        for ticker in tickers:
            try:
                profile = client.get_company_profile(ticker)
                sector = "Unknown"
                if profile and isinstance(profile, dict):
                    sector = profile.get("sector") or "Unknown"
                elif profile and isinstance(profile, list) and profile:
                    sector = profile[0].get("sector") or "Unknown"
                sector_alloc[sector] = sector_alloc.get(sector, 0) + weights.get(ticker, 0) * 100
            except Exception:
                sector_alloc["Unknown"] = (
                    sector_alloc.get("Unknown", 0) + weights.get(ticker, 0) * 100
                )
    except Exception:
        logger.warning("Could not fetch sector data")
    return {k: round(v, 2) for k, v in sector_alloc.items()}
