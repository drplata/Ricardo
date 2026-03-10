"""
KPI & Custom Strategy API Routes (§1 Custom Strategy Creator)

Endpoints for browsing KPIs, creating/managing custom strategies,
and community strategy discovery.
"""

import logging
import re
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from src.api.dependencies import CreditChecker, PaginationParams, get_current_user, get_db
from src.api.schemas import MessageResponse
from src.database.custom_strategy_models import (
    CustomStrategy,
    KPICategory,
    KPIDefinition,
    StrategyKPISelection,
)
from src.database.models import User

logger = logging.getLogger(__name__)
router = APIRouter()


# ============================================================================ #
#  Schemas                                                                      #
# ============================================================================ #


class KPISelectionIn(BaseModel):
    kpi_id: int
    operator: str = Field(..., pattern=r"^(>|<|>=|<=|between|==)$")
    threshold_value: float
    threshold_value_upper: float | None = None
    priority: int = Field(..., ge=1, le=4)


class CustomStrategyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    risk_level: int = Field(..., ge=1, le=10)
    time_horizon: str = Field(..., pattern=r"^(short|medium|long)$")
    investment_category: str = Field(..., max_length=30)
    kpi_selections: list[KPISelectionIn] = Field(..., min_length=1, max_length=4)
    is_published: bool = False


class CustomStrategyUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    risk_level: int | None = Field(None, ge=1, le=10)
    time_horizon: str | None = Field(None, pattern=r"^(short|medium|long)$")
    investment_category: str | None = Field(None, max_length=30)
    kpi_selections: list[KPISelectionIn] | None = Field(None, min_length=1, max_length=4)
    is_published: bool | None = None


# ============================================================================ #
#  Helpers                                                                      #
# ============================================================================ #


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _serialize_kpi(k: KPIDefinition) -> dict:
    return {
        "id": k.id,
        "name": k.name,
        "key": k.key,
        "category": k.category.value,
        "description": k.description,
        "unit": k.unit,
        "default_operator": k.default_operator,
        "default_threshold": k.default_threshold,
        "min_value": k.min_value,
        "max_value": k.max_value,
        "data_source": k.data_source,
    }


def _serialize_selection(s: StrategyKPISelection) -> dict:
    return {
        "id": s.id,
        "kpi_id": s.kpi_id,
        "kpi_name": s.kpi.name if s.kpi else None,
        "kpi_key": s.kpi.key if s.kpi else None,
        "kpi_category": s.kpi.category.value if s.kpi else None,
        "kpi_unit": s.kpi.unit if s.kpi else None,
        "operator": s.operator,
        "threshold_value": s.threshold_value,
        "threshold_value_upper": s.threshold_value_upper,
        "priority": s.priority,
    }


def _serialize_strategy(cs: CustomStrategy, include_kpis: bool = True) -> dict:
    data = {
        "id": cs.id,
        "user_id": str(cs.user_id),
        "name": cs.name,
        "slug": cs.slug,
        "description": cs.description,
        "risk_level": cs.risk_level,
        "time_horizon": cs.time_horizon,
        "investment_category": cs.investment_category,
        "is_published": cs.is_published,
        "is_approved": cs.is_approved,
        "used_count": cs.used_count,
        "created_at": cs.created_at.isoformat() if cs.created_at else None,
        "updated_at": cs.updated_at.isoformat() if cs.updated_at else None,
        # Phase L community fields
        "published_at": cs.published_at.isoformat() if cs.published_at else None,
        "copied_from_id": cs.copied_from_id,
        "view_count": cs.view_count or 0,
        "copy_count": cs.copy_count or 0,
        "avg_rating": cs.avg_rating,
        "rating_count": cs.rating_count or 0,
    }
    if include_kpis and cs.kpi_selections:
        data["kpi_selections"] = [_serialize_selection(s) for s in cs.kpi_selections]
    return data


# ============================================================================ #
#  KPI Endpoints                                                                #
# ============================================================================ #


@router.get("/kpis", response_model=dict[str, Any])
def list_kpis(
    category: str | None = Query(None, description="Filter by category"),
    search: str | None = Query(None, description="Search KPI name/key"),
    db: Session = Depends(get_db),
):
    """List all available KPIs (filterable by category)."""
    query = db.query(KPIDefinition).filter(KPIDefinition.is_active.is_(True))

    if category:
        try:
            query = query.filter(KPIDefinition.category == KPICategory(category))
        except ValueError as e:
            logger.debug("Invalid KPI category filter '%s' ignored: %s", category, e)

    if search:
        like = f"%{search.lower()}%"
        query = query.filter((KPIDefinition.name.ilike(like)) | (KPIDefinition.key.ilike(like)))

    kpis = query.order_by(KPIDefinition.category, KPIDefinition.name).all()
    return {
        "kpis": [_serialize_kpi(k) for k in kpis],
        "total": len(kpis),
    }


@router.get("/kpis/{kpi_id}", response_model=dict[str, Any])
def get_kpi(kpi_id: int, db: Session = Depends(get_db)):
    """Get a single KPI with its full description."""
    kpi = db.query(KPIDefinition).filter(KPIDefinition.id == kpi_id).first()
    if not kpi:
        raise HTTPException(status_code=404, detail="KPI not found")
    return _serialize_kpi(kpi)


# ============================================================================ #
#  Custom Strategy CRUD                                                         #
# ============================================================================ #


@router.post(
    "/strategies/custom",
    status_code=status.HTTP_201_CREATED,
    response_model=dict[str, Any],
    dependencies=[Depends(CreditChecker("custom_strategy_creation"))],
)
def create_custom_strategy(
    payload: CustomStrategyCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new custom strategy (costs 10 credits via CreditChecker dependency)."""
    # Check name uniqueness
    exists = (
        db.query(CustomStrategy)
        .filter(
            CustomStrategy.user_id == current_user.id,
            CustomStrategy.name == payload.name,
            CustomStrategy.is_deleted.is_(False),
        )
        .first()
    )
    if exists:
        raise HTTPException(status_code=400, detail="You already have a strategy with this name")

    # Validate KPI IDs exist
    kpi_ids = [s.kpi_id for s in payload.kpi_selections]
    existing_kpis = db.query(KPIDefinition.id).filter(KPIDefinition.id.in_(kpi_ids)).all()
    existing_kpi_ids = {k[0] for k in existing_kpis}
    missing = set(kpi_ids) - existing_kpi_ids
    if missing:
        raise HTTPException(status_code=400, detail=f"KPI IDs not found: {missing}")

    # Check priorities are unique 1-N
    priorities = [s.priority for s in payload.kpi_selections]
    if len(priorities) != len(set(priorities)):
        raise HTTPException(status_code=400, detail="KPI priorities must be unique")

    slug = _slugify(payload.name)
    cs = CustomStrategy(
        user_id=current_user.id,
        name=payload.name,
        slug=slug,
        description=payload.description,
        risk_level=payload.risk_level,
        time_horizon=payload.time_horizon,
        investment_category=payload.investment_category,
        is_published=payload.is_published,
    )
    db.add(cs)
    db.flush()  # get cs.id

    for sel in payload.kpi_selections:
        db.add(
            StrategyKPISelection(
                strategy_id=cs.id,
                kpi_id=sel.kpi_id,
                operator=sel.operator,
                threshold_value=sel.threshold_value,
                threshold_value_upper=sel.threshold_value_upper,
                priority=sel.priority,
            )
        )

    db.commit()
    db.refresh(cs)
    logger.info(f"Custom strategy created: {cs.id} by user {current_user.id}")
    return _serialize_strategy(cs)


@router.get("/strategies/custom", response_model=dict[str, Any])
def list_my_custom_strategies(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List the current user's custom strategies."""
    strategies = (
        db.query(CustomStrategy)
        .options(joinedload(CustomStrategy.kpi_selections).joinedload(StrategyKPISelection.kpi))
        .filter(
            CustomStrategy.user_id == current_user.id,
            CustomStrategy.is_deleted.is_(False),
        )
        .order_by(CustomStrategy.created_at.desc())
        .all()
    )
    return {
        "strategies": [_serialize_strategy(s) for s in strategies],
        "total": len(strategies),
    }


@router.get("/strategies/custom/{strategy_id}", response_model=dict[str, Any])
def get_custom_strategy(
    strategy_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get a custom strategy detail (owner or published)."""
    cs = (
        db.query(CustomStrategy)
        .options(joinedload(CustomStrategy.kpi_selections).joinedload(StrategyKPISelection.kpi))
        .filter(CustomStrategy.id == strategy_id, CustomStrategy.is_deleted.is_(False))
        .first()
    )
    if not cs:
        raise HTTPException(status_code=404, detail="Strategy not found")

    # Allow owner or published
    if cs.user_id != current_user.id and not cs.is_published:
        raise HTTPException(status_code=403, detail="Strategy is private")

    return _serialize_strategy(cs)


@router.patch("/strategies/custom/{strategy_id}", response_model=dict[str, Any])
def update_custom_strategy(
    strategy_id: int,
    payload: CustomStrategyUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update a custom strategy (name, KPIs, visibility)."""
    cs = (
        db.query(CustomStrategy)
        .filter(
            CustomStrategy.id == strategy_id,
            CustomStrategy.user_id == current_user.id,
            CustomStrategy.is_deleted.is_(False),
        )
        .first()
    )
    if not cs:
        raise HTTPException(status_code=404, detail="Strategy not found or not yours")

    if payload.name is not None:
        cs.name = payload.name
        cs.slug = _slugify(payload.name)
    if payload.description is not None:
        cs.description = payload.description
    if payload.risk_level is not None:
        cs.risk_level = payload.risk_level
    if payload.time_horizon is not None:
        cs.time_horizon = payload.time_horizon
    if payload.investment_category is not None:
        cs.investment_category = payload.investment_category
    if payload.is_published is not None:
        cs.is_published = payload.is_published

    # Replace KPI selections if provided
    if payload.kpi_selections is not None:
        # Validate
        kpi_ids = [s.kpi_id for s in payload.kpi_selections]
        existing = {
            k[0] for k in db.query(KPIDefinition.id).filter(KPIDefinition.id.in_(kpi_ids)).all()
        }
        missing = set(kpi_ids) - existing
        if missing:
            raise HTTPException(status_code=400, detail=f"KPI IDs not found: {missing}")

        # Delete old
        db.query(StrategyKPISelection).filter(StrategyKPISelection.strategy_id == cs.id).delete()
        # Add new
        for sel in payload.kpi_selections:
            db.add(
                StrategyKPISelection(
                    strategy_id=cs.id,
                    kpi_id=sel.kpi_id,
                    operator=sel.operator,
                    threshold_value=sel.threshold_value,
                    threshold_value_upper=sel.threshold_value_upper,
                    priority=sel.priority,
                )
            )

    cs.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(cs)
    return _serialize_strategy(cs)


@router.delete("/strategies/custom/{strategy_id}", response_model=MessageResponse)
def delete_custom_strategy(
    strategy_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Soft-delete a custom strategy."""
    cs = (
        db.query(CustomStrategy)
        .filter(
            CustomStrategy.id == strategy_id,
            CustomStrategy.user_id == current_user.id,
            CustomStrategy.is_deleted.is_(False),
        )
        .first()
    )
    if not cs:
        raise HTTPException(status_code=404, detail="Strategy not found or not yours")

    cs.is_deleted = True
    cs.updated_at = datetime.now(UTC)
    db.commit()
    return {"message": "Successfully deleted custom strategy"}


@router.post("/strategies/custom/{strategy_id}/publish", response_model=dict[str, Any])
def toggle_publish(
    strategy_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Toggle the published status of a custom strategy."""
    cs = (
        db.query(CustomStrategy)
        .filter(
            CustomStrategy.id == strategy_id,
            CustomStrategy.user_id == current_user.id,
            CustomStrategy.is_deleted.is_(False),
        )
        .first()
    )
    if not cs:
        raise HTTPException(status_code=404, detail="Strategy not found or not yours")

    cs.is_published = not cs.is_published
    # Track when first published (Phase L)
    if cs.is_published and not cs.published_at:
        cs.published_at = datetime.now(UTC)
    cs.updated_at = datetime.now(UTC)
    db.commit()
    return {"strategy_id": strategy_id, "is_published": cs.is_published}


# ============================================================================ #
#  Community Strategies                                                         #
# ============================================================================ #


@router.get("/strategies/community", response_model=dict[str, Any])
def list_community_strategies(
    category: str | None = Query(None),
    sort_by: str = Query("popular", description="popular, recent, name"),
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
):
    """List published community strategies."""
    query = (
        db.query(CustomStrategy)
        .options(joinedload(CustomStrategy.kpi_selections).joinedload(StrategyKPISelection.kpi))
        .filter(
            CustomStrategy.is_published.is_(True),
            CustomStrategy.is_approved.is_(True),
            CustomStrategy.is_deleted.is_(False),
        )
    )

    if category:
        query = query.filter(CustomStrategy.investment_category == category)

    if sort_by == "popular":
        query = query.order_by(CustomStrategy.used_count.desc())
    elif sort_by == "recent":
        query = query.order_by(CustomStrategy.created_at.desc())
    else:
        query = query.order_by(CustomStrategy.name)

    total = query.count()
    strategies = query.offset(pagination.offset).limit(pagination.page_size).all()

    # Enrich with author usernames
    user_ids = list({cs.user_id for cs in strategies})
    from src.database.models import User as UserModel

    users = {u.id: u for u in db.query(UserModel).filter(UserModel.id.in_(user_ids)).all()}

    results = []
    for cs in strategies:
        data = _serialize_strategy(cs)
        user = users.get(cs.user_id)
        data["author_username"] = user.username if user else "Unknown"
        results.append(data)

    return pagination.response(results, total, key="strategies")


# ============================================================================ #
#  Preview Backtest (Phase 4A)                                                  #
# ============================================================================ #


class PreviewBacktestRequest(BaseModel):
    """Run a backtest against a virtual strategy before saving it."""

    name: str = Field("Preview Strategy", min_length=1, max_length=100)
    investment_category: str = Field(..., max_length=30)
    tickers: list[str] | None = Field(
        None,
        description="Explicit tickers to backtest. If omitted, category basket is used.",
        max_length=10,
    )
    kpi_selections: list[KPISelectionIn] | None = Field(
        None, description="KPI criteria (for context only — screening done client-side)"
    )
    start_date: str = Field(..., description="Start date YYYY-MM-DD")
    end_date: str = Field(..., description="End date YYYY-MM-DD")
    initial_capital: float = Field(10000, ge=100, le=10_000_000)
    benchmark: str = Field("SPY")
    mode: str = Field("buy_and_hold")
    weighting: str = Field("equal")


@router.post("/strategies/custom/preview-backtest", response_model=dict)
async def preview_backtest(
    payload: PreviewBacktestRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Run a backtest preview without saving a strategy.

    Accepts an investment category + optional ticker list and backtest config.
    Returns the same result shape as the regular backtest endpoint.
    No credits are charged.
    """
    from datetime import date

    try:
        start_date = date.fromisoformat(payload.start_date)
        end_date = date.fromisoformat(payload.end_date)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid date format. Use YYYY-MM-DD",
        )

    if start_date >= end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start date must be before end date",
        )

    # Validate tickers if provided
    if payload.tickers:
        import re as _re

        for t in payload.tickers:
            if not _re.match(r"^[A-Z0-9.\-]{1,10}$", t.upper()):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid ticker symbol: {t}",
                )

    from src.services.backtest_service import BacktestService

    service = BacktestService()
    results = await service.run_preview(
        name=payload.name,
        category=payload.investment_category,
        tickers=[t.upper() for t in payload.tickers] if payload.tickers else None,
        start_date=start_date,
        end_date=end_date,
        initial_capital=payload.initial_capital,
        benchmark=payload.benchmark,
        mode=payload.mode,
        weighting=payload.weighting,
    )

    if "error" in results:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=results["error"]
        )

    return {
        "strategy_name": payload.name,
        "category": payload.investment_category,
        "period": {
            "start": payload.start_date,
            "end": payload.end_date,
            "days": (end_date - start_date).days,
        },
        "initial_capital": payload.initial_capital,
        "results": results,
    }


# ============================================================================ #
#  Strategy Forking (Phase 4B)                                                  #
# ============================================================================ #


class ForkRequest(BaseModel):
    """Optional customisations when forking a strategy."""

    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)


@router.post("/strategies/{slug_or_id}/fork", response_model=dict)
def fork_strategy(
    slug_or_id: str,
    payload: ForkRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Fork a curated or community strategy into the user's custom strategies.

    Copies the strategy's metadata (name, category, risk level, time horizon)
    into a new CustomStrategy owned by the requesting user.
    No credits are charged.
    """
    from src.database.strategy_models import InvestmentStrategy

    # ---------- Resolve source strategy ----------
    # Try as numeric ID first, then slug
    source = None
    try:
        source_id = int(slug_or_id)
        source = db.query(InvestmentStrategy).filter(InvestmentStrategy.id == source_id).first()
    except ValueError:
        source = db.query(InvestmentStrategy).filter(InvestmentStrategy.slug == slug_or_id).first()

    # Also check community custom strategies
    source_custom = None
    if source is None:
        try:
            source_custom = (
                db.query(CustomStrategy)
                .options(
                    joinedload(CustomStrategy.kpi_selections).joinedload(StrategyKPISelection.kpi)
                )
                .filter(
                    CustomStrategy.id == int(slug_or_id),
                    CustomStrategy.is_published.is_(True),
                    CustomStrategy.is_deleted.is_(False),
                )
                .first()
            )
        except ValueError:
            pass

    if source is None and source_custom is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found")

    # ---------- Build fork metadata ----------
    if source is not None:
        # Forking a curated InvestmentStrategy
        original_name = source.name
        fork_name = payload.name if payload and payload.name else f"{original_name} (Fork)"
        fork_desc = (
            payload.description
            if payload and payload.description
            else (source.description or "")[:500]
        )
        # Map enums to simple values
        risk_map = {
            "very_low": 2,
            "low": 3,
            "moderate": 5,
            "high": 7,
            "very_high": 9,
        }
        risk_val = risk_map.get(source.risk_level.value if source.risk_level else "moderate", 5)
        time_map = {
            "intraday": "short",
            "short_term": "short",
            "medium_term": "medium",
            "long_term": "long",
            "multi_year": "long",
        }
        time_val = time_map.get(
            source.time_horizon.value if source.time_horizon else "medium_term", "medium"
        )
        category_val = source.category.value if source.category else "growth"
        copied_from_id = None  # curated strategies use InvestmentStrategy IDs
    else:
        # Forking a community CustomStrategy
        original_name = source_custom.name
        fork_name = payload.name if payload and payload.name else f"{original_name} (Fork)"
        fork_desc = (
            payload.description
            if payload and payload.description
            else (source_custom.description or "")
        )
        risk_val = source_custom.risk_level
        time_val = source_custom.time_horizon
        category_val = source_custom.investment_category
        copied_from_id = source_custom.id

    # ---------- Check name uniqueness ----------
    existing = (
        db.query(CustomStrategy)
        .filter(
            CustomStrategy.user_id == current_user.id,
            CustomStrategy.name == fork_name,
            CustomStrategy.is_deleted.is_(False),
        )
        .first()
    )
    if existing:
        # Append a numeric suffix to avoid collision
        fork_name = f"{fork_name} {datetime.now(UTC).strftime('%H%M%S')}"

    slug = _slugify(fork_name)
    forked = CustomStrategy(
        user_id=current_user.id,
        name=fork_name,
        slug=slug,
        description=fork_desc,
        risk_level=risk_val,
        time_horizon=time_val,
        investment_category=category_val,
        is_published=False,
        copied_from_id=copied_from_id,
    )
    db.add(forked)
    db.flush()  # get forked.id

    # ---------- Copy KPI selections (if forking a community strategy) ----------
    kpis_copied = 0
    if source_custom is not None and source_custom.kpi_selections:
        for sel in source_custom.kpi_selections:
            db.add(
                StrategyKPISelection(
                    strategy_id=forked.id,
                    kpi_id=sel.kpi_id,
                    operator=sel.operator,
                    threshold_value=sel.threshold_value,
                    threshold_value_upper=sel.threshold_value_upper,
                    priority=sel.priority,
                )
            )
            kpis_copied += 1

        # Increment the source's copy count
        source_custom.copy_count = (source_custom.copy_count or 0) + 1

    db.commit()
    db.refresh(forked)

    logger.info(
        "Strategy forked: %s -> %s (user %s, %d KPIs copied)",
        slug_or_id,
        forked.id,
        current_user.id,
        kpis_copied,
    )

    return {
        "message": "Strategy forked successfully",
        "strategy": _serialize_strategy(forked),
        "source_name": original_name,
        "kpis_copied": kpis_copied,
    }
