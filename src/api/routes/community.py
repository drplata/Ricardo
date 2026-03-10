"""
Community Investing API Routes (Phase L.2 + L.3)

Endpoints for:
- L.2.1  Strategy performance
- L.2.2  Copy strategy
- L.2.3  Ratings & reviews
- L.2.4  Creator profiles
- L.2.5  Leaderboard
- L.3.1  DRIP configuration
- L.3.2  Recurring investments
"""

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.schemas import MessageResponse
from src.database.community_models import (
    DividendEvent,
    DividendReinvestmentConfig,
    DRIPMode,
    RecurringFrequency,
    RecurringInvestment,
)
from src.database.custom_strategy_models import CustomStrategy
from src.database.models import User
from src.services.community_service import (
    copy_strategy,
    delete_rating,
    get_creator_profile,
    get_leaderboard,
    get_ratings,
    get_strategy_performance,
    increment_view_count,
    upsert_rating,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# ============================================================================ #
#  Schemas                                                                      #
# ============================================================================ #


class RatingIn(BaseModel):
    stars: int = Field(..., ge=1, le=5)
    review_text: str | None = Field(None, max_length=500)


class DRIPConfigIn(BaseModel):
    is_enabled: bool = True
    mode: str = Field("same_position", pattern=r"^(same_position|strategy_allocation)$")


class RecurringInvestmentIn(BaseModel):
    portfolio_id: int
    strategy_id: int | None = None
    amount: float = Field(..., gt=0)
    frequency: str = Field(..., pattern=r"^(weekly|biweekly|monthly)$")
    start_date: date | None = None  # defaults to next period


class RecurringInvestmentUpdate(BaseModel):
    amount: float | None = Field(None, gt=0)
    frequency: str | None = Field(None, pattern=r"^(weekly|biweekly|monthly)$")
    is_active: bool | None = None


# ============================================================================ #
#  L.2.2 — Copy Strategy                                                       #
# ============================================================================ #


@router.post(
    "/strategies/community/{strategy_id}/copy",
    status_code=status.HTTP_201_CREATED,
    response_model=dict[str, Any],
)
def copy_community_strategy(
    strategy_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Copy a published community strategy into the current user's strategies."""
    result = copy_strategy(strategy_id, current_user, db)

    if result is None:
        raise HTTPException(status_code=404, detail="Strategy not found or not published")
    if result == "own_strategy":
        raise HTTPException(status_code=400, detail="Cannot copy your own strategy")

    from src.api.routes.custom_strategies import _serialize_strategy

    return {
        "message": "Strategy copied successfully",
        "strategy": _serialize_strategy(result),
    }


# ============================================================================ #
#  L.2.3 — Ratings & Reviews                                                   #
# ============================================================================ #


@router.post(
    "/strategies/community/{strategy_id}/ratings",
    status_code=status.HTTP_201_CREATED,
    response_model=dict[str, Any],
)
def rate_strategy(
    strategy_id: int,
    payload: RatingIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rate a community strategy (1–5 stars) with optional review text."""
    # Verify strategy exists and is published
    cs = (
        db.query(CustomStrategy)
        .filter(
            CustomStrategy.id == strategy_id,
            CustomStrategy.is_published.is_(True),
            CustomStrategy.is_deleted.is_(False),
        )
        .first()
    )
    if not cs:
        raise HTTPException(status_code=404, detail="Strategy not found or not published")

    if cs.user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot rate your own strategy")

    rating = upsert_rating(strategy_id, current_user.id, payload.stars, payload.review_text, db)
    return {
        "id": rating.id,
        "strategy_id": rating.strategy_id,
        "stars": rating.stars,
        "review_text": rating.review_text,
        "created_at": rating.created_at.isoformat() if rating.created_at else None,
    }


@router.get(
    "/strategies/community/{strategy_id}/ratings",
    response_model=dict[str, Any],
)
def list_strategy_ratings(
    strategy_id: int,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Get ratings for a community strategy."""
    ratings, total = get_ratings(strategy_id, db, limit=limit, offset=offset)
    return {"ratings": ratings, "total": total}


@router.delete(
    "/strategies/community/{strategy_id}/ratings",
    response_model=MessageResponse,
)
def remove_my_rating(
    strategy_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove the current user's rating for a strategy."""
    if not delete_rating(strategy_id, current_user.id, db):
        raise HTTPException(status_code=404, detail="No rating found to delete")
    return {"message": "Successfully deleted rating"}


# ============================================================================ #
#  L.2.1 — Strategy Performance                                                #
# ============================================================================ #


@router.get(
    "/strategies/community/{strategy_id}/performance",
    response_model=dict[str, Any],
)
def strategy_performance(
    strategy_id: int,
    period: str = Query("1Y", description="1M, 3M, 6M, 1Y, ALL"),
    db: Session = Depends(get_db),
):
    """Get performance data for a community strategy."""
    return get_strategy_performance(strategy_id, db, period=period)


# ============================================================================ #
#  L.2.4 — Creator Profiles                                                    #
# ============================================================================ #


@router.get(
    "/strategies/creators/{username}",
    response_model=dict[str, Any],
)
def creator_profile(
    username: str,
    db: Session = Depends(get_db),
):
    """Get a creator's public profile with published strategies."""
    profile = get_creator_profile(username, db)
    if not profile:
        raise HTTPException(status_code=404, detail="Creator not found")
    return profile


# ============================================================================ #
#  L.2.5 — Leaderboard                                                         #
# ============================================================================ #


@router.get(
    "/strategies/leaderboard",
    response_model=dict[str, Any],
)
def strategy_leaderboard(
    sort_by: str = Query("returns", description="returns, sharpe, most_copied, most_viewed"),
    period: str = Query("1Y", description="1M, 3M, 6M, 1Y, ALL"),
    category: str | None = Query(None, description="investment category filter"),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Get the strategy leaderboard."""
    strategies = get_leaderboard(
        db,
        sort_by=sort_by,
        period=period,
        category=category,
        limit=limit,
    )
    return {"leaderboard": strategies, "sort_by": sort_by, "period": period}


# ============================================================================ #
#  Strategy detail with view tracking                                           #
# ============================================================================ #


@router.get(
    "/strategies/community/{strategy_id}",
    response_model=dict[str, Any],
)
def get_community_strategy_detail(
    strategy_id: int,
    db: Session = Depends(get_db),
):
    """Get a community strategy's full details. Increments view count."""
    from sqlalchemy.orm import joinedload

    from src.api.routes.custom_strategies import _serialize_strategy
    from src.database.custom_strategy_models import StrategyKPISelection

    cs = (
        db.query(CustomStrategy)
        .options(joinedload(CustomStrategy.kpi_selections).joinedload(StrategyKPISelection.kpi))
        .filter(
            CustomStrategy.id == strategy_id,
            CustomStrategy.is_published.is_(True),
            CustomStrategy.is_approved.is_(True),
            CustomStrategy.is_deleted.is_(False),
        )
        .first()
    )
    if not cs:
        raise HTTPException(status_code=404, detail="Strategy not found")

    # Increment view count
    increment_view_count(strategy_id, db)

    data = _serialize_strategy(cs)

    # Add community-specific fields
    data["view_count"] = (cs.view_count or 0) + 1  # include the just-incremented count
    data["copy_count"] = cs.copy_count or 0
    data["avg_rating"] = cs.avg_rating
    data["rating_count"] = cs.rating_count or 0
    data["published_at"] = cs.published_at.isoformat() if cs.published_at else None
    data["copied_from_id"] = cs.copied_from_id

    # Author info
    user = db.query(User).filter(User.id == cs.user_id).first()
    data["author_username"] = user.username if user else "Unknown"

    return data


# ============================================================================ #
#  L.3.1 — DRIP Configuration                                                  #
# ============================================================================ #


@router.get(
    "/portfolios/{portfolio_id}/drip",
    response_model=dict[str, Any],
)
def get_drip_config(
    portfolio_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get DRIP configuration for a portfolio."""
    config = (
        db.query(DividendReinvestmentConfig)
        .filter(
            DividendReinvestmentConfig.user_id == current_user.id,
            DividendReinvestmentConfig.portfolio_id == portfolio_id,
        )
        .first()
    )
    if not config:
        return {
            "portfolio_id": portfolio_id,
            "is_enabled": False,
            "mode": "same_position",
        }
    return {
        "id": config.id,
        "portfolio_id": config.portfolio_id,
        "is_enabled": config.is_enabled,
        "mode": config.mode.value if hasattr(config.mode, "value") else config.mode,
        "created_at": config.created_at.isoformat() if config.created_at else None,
    }


@router.put(
    "/portfolios/{portfolio_id}/drip",
    response_model=dict[str, Any],
)
def set_drip_config(
    portfolio_id: int,
    payload: DRIPConfigIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create or update DRIP configuration for a portfolio."""
    config = (
        db.query(DividendReinvestmentConfig)
        .filter(
            DividendReinvestmentConfig.user_id == current_user.id,
            DividendReinvestmentConfig.portfolio_id == portfolio_id,
        )
        .first()
    )

    if config:
        config.is_enabled = payload.is_enabled
        config.mode = DRIPMode(payload.mode)
        config.updated_at = datetime.now(UTC)
    else:
        config = DividendReinvestmentConfig(
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            is_enabled=payload.is_enabled,
            mode=DRIPMode(payload.mode),
        )
        db.add(config)

    db.commit()
    db.refresh(config)
    return {
        "id": config.id,
        "portfolio_id": config.portfolio_id,
        "is_enabled": config.is_enabled,
        "mode": config.mode.value if hasattr(config.mode, "value") else config.mode,
    }


@router.get(
    "/portfolios/{portfolio_id}/dividends",
    response_model=dict[str, Any],
)
def list_dividend_events(
    portfolio_id: int,
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List dividend events for a portfolio."""
    events = (
        db.query(DividendEvent)
        .filter(
            DividendEvent.user_id == current_user.id,
            DividendEvent.portfolio_id == portfolio_id,
        )
        .order_by(DividendEvent.detected_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "dividends": [
            {
                "id": e.id,
                "ticker": e.ticker,
                "amount": e.amount,
                "shares_held": e.shares_held,
                "ex_date": e.ex_date.isoformat() if e.ex_date else None,
                "pay_date": e.pay_date.isoformat() if e.pay_date else None,
                "reinvested": e.reinvested,
                "detected_at": e.detected_at.isoformat() if e.detected_at else None,
            }
            for e in events
        ],
        "total": len(events),
    }


# ============================================================================ #
#  L.3.2 — Recurring Investments                                                #
# ============================================================================ #


def _next_execution_date(frequency: str, from_date: date | None = None) -> date:
    """Calculate the next execution date based on frequency."""
    base = from_date or date.today()
    if frequency == "weekly":
        return base + timedelta(weeks=1)
    elif frequency == "biweekly":
        return base + timedelta(weeks=2)
    else:  # monthly
        # Next month same day
        month = base.month + 1
        year = base.year
        if month > 12:
            month = 1
            year += 1
        day = min(base.day, 28)  # safe for all months
        return date(year, month, day)


@router.post(
    "/recurring-investments",
    status_code=status.HTTP_201_CREATED,
    response_model=dict[str, Any],
)
def create_recurring_investment(
    payload: RecurringInvestmentIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new recurring investment schedule."""
    next_date = payload.start_date or _next_execution_date(payload.frequency)

    ri = RecurringInvestment(
        user_id=current_user.id,
        portfolio_id=payload.portfolio_id,
        strategy_id=payload.strategy_id,
        amount=payload.amount,
        frequency=RecurringFrequency(payload.frequency),
        next_execution_date=next_date,
    )
    db.add(ri)
    db.commit()
    db.refresh(ri)
    return _serialize_recurring(ri)


@router.get(
    "/recurring-investments",
    response_model=dict[str, Any],
)
def list_recurring_investments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all recurring investments for the current user."""
    investments = (
        db.query(RecurringInvestment)
        .filter(RecurringInvestment.user_id == current_user.id)
        .order_by(RecurringInvestment.created_at.desc())
        .all()
    )
    return {
        "recurring_investments": [_serialize_recurring(ri) for ri in investments],
        "total": len(investments),
    }


@router.patch(
    "/recurring-investments/{investment_id}",
    response_model=dict[str, Any],
)
def update_recurring_investment(
    investment_id: int,
    payload: RecurringInvestmentUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update a recurring investment."""
    ri = (
        db.query(RecurringInvestment)
        .filter(
            RecurringInvestment.id == investment_id,
            RecurringInvestment.user_id == current_user.id,
        )
        .first()
    )
    if not ri:
        raise HTTPException(status_code=404, detail="Recurring investment not found")

    if payload.amount is not None:
        ri.amount = payload.amount
    if payload.frequency is not None:
        ri.frequency = RecurringFrequency(payload.frequency)
        ri.next_execution_date = _next_execution_date(payload.frequency)
    if payload.is_active is not None:
        ri.is_active = payload.is_active

    ri.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(ri)
    return _serialize_recurring(ri)


@router.delete(
    "/recurring-investments/{investment_id}",
    response_model=MessageResponse,
)
def delete_recurring_investment(
    investment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a recurring investment."""
    ri = (
        db.query(RecurringInvestment)
        .filter(
            RecurringInvestment.id == investment_id,
            RecurringInvestment.user_id == current_user.id,
        )
        .first()
    )
    if not ri:
        raise HTTPException(status_code=404, detail="Recurring investment not found")

    db.delete(ri)
    db.commit()
    return {"message": "Successfully deleted recurring investment"}


def _serialize_recurring(ri: RecurringInvestment) -> dict:
    return {
        "id": ri.id,
        "portfolio_id": ri.portfolio_id,
        "strategy_id": ri.strategy_id,
        "amount": ri.amount,
        "frequency": ri.frequency.value if hasattr(ri.frequency, "value") else ri.frequency,
        "is_active": ri.is_active,
        "next_execution_date": ri.next_execution_date.isoformat()
        if ri.next_execution_date
        else None,
        "last_executed_at": ri.last_executed_at.isoformat() if ri.last_executed_at else None,
        "total_invested": ri.total_invested or 0,
        "execution_count": ri.execution_count or 0,
        "created_at": ri.created_at.isoformat() if ri.created_at else None,
    }
