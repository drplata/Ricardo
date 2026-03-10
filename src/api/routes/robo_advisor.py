"""
Robo-Advisor API Routes (Phase K.7a)

Endpoints for the adaptive robo-advisor system:

    POST /robo-advisor/analyse       – Run full regime detection + allocation
    GET  /robo-advisor/status        – Current regime + profile summary
    GET  /robo-advisor/history       – Paginated regime snapshot history
    PATCH /robo-advisor/preferences  – Update robo-advisor preferences
    POST /robo-advisor/rebalance     – Trigger rebalance for a portfolio
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter()


# ── Request / Response Schemas ──────────────────────────────────────────────


class AnalyseRequest(BaseModel):
    """Request body for POST /robo-advisor/analyse."""

    portfolio_id: int | None = Field(
        None, description="Portfolio to analyse — omit for regime-only analysis"
    )
    force_refresh: bool = Field(
        False, description="Force re-detection even if a recent snapshot exists"
    )


class RebalanceRequest(BaseModel):
    """Request body for POST /robo-advisor/rebalance."""

    portfolio_id: int = Field(..., description="Portfolio to rebalance")


class PreferencesUpdate(BaseModel):
    """Request body for PATCH /robo-advisor/preferences."""

    risk_scale: float | None = Field(None, ge=0.2, le=2.0, description="Risk multiplier (0.2–2.0)")
    rebalance_frequency: str | None = Field(
        None, description="daily | weekly | monthly | quarterly"
    )
    drift_threshold: float | None = Field(
        None, ge=0.01, le=0.50, description="Drift % that triggers rebalance"
    )
    auto_rebalance: bool | None = Field(None, description="Enable automatic rebalancing")
    asset_constraints: dict | None = Field(
        None,
        description='Per-class bounds, e.g. {"equities": {"min": 0.2, "max": 0.8}}',
    )
    excluded_symbols: list[str] | None = Field(None, description="Symbols to never hold")
    benchmark_symbol: str | None = Field(None, description="Benchmark ticker (default: SPY)")


# ── Endpoints ───────────────────────────────────────────────────────────────


@router.post("/robo-advisor/analyse")
@limiter.limit("20/minute")
async def analyse(
    request: Request,
    body: AnalyseRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Run the full adaptive robo-advisor pipeline:
    detect regime → adjust allocation → generate rebalance plan.
    """
    from src.services.adaptive_strategy_service import AdaptiveStrategyService

    svc = AdaptiveStrategyService(db)
    try:
        result = await svc.analyse(
            user_id=user.id,
            portfolio_id=body.portfolio_id,
            force_refresh=body.force_refresh,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error("Robo-advisor analyse failed: %s", e, exc_info=True)
        raise HTTPException(
            status_code=500, detail="Analysis failed — please try again later"
        ) from e


@router.get("/robo-advisor/status")
@limiter.limit("60/minute")
async def get_status(
    request: Request,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return current regime state and robo-advisor profile."""
    from src.services.adaptive_strategy_service import AdaptiveStrategyService

    svc = AdaptiveStrategyService(db)
    try:
        return await svc.get_status(user_id=user.id)
    except Exception as e:
        logger.error("Robo-advisor status failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load status") from e


@router.get("/robo-advisor/history")
@limiter.limit("60/minute")
async def get_history(
    request: Request,
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return paginated regime detection history."""
    from src.services.adaptive_strategy_service import AdaptiveStrategyService

    svc = AdaptiveStrategyService(db)
    try:
        return await svc.get_history(user_id=user.id, limit=limit, offset=offset)
    except Exception as e:
        logger.error("Robo-advisor history failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load history") from e


@router.patch("/robo-advisor/preferences")
@limiter.limit("30/minute")
async def update_preferences(
    request: Request,
    body: PreferencesUpdate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update robo-advisor preferences (risk scale, rebalance frequency, etc.)."""
    from src.services.adaptive_strategy_service import AdaptiveStrategyService

    svc = AdaptiveStrategyService(db)
    try:
        result = svc.update_preferences(
            user_id=user.id,
            risk_scale=body.risk_scale,
            rebalance_frequency=body.rebalance_frequency,
            drift_threshold=body.drift_threshold,
            auto_rebalance=body.auto_rebalance,
            asset_constraints=body.asset_constraints,
            excluded_symbols=body.excluded_symbols,
            benchmark_symbol=body.benchmark_symbol,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error("Preferences update failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update preferences") from e


@router.post("/robo-advisor/rebalance")
@limiter.limit("10/minute")
async def trigger_rebalance(
    request: Request,
    body: RebalanceRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Trigger a rebalance analysis for a specific portfolio.

    This runs the full pipeline (regime detection + allocation +
    rebalance plan) scoped to the given portfolio.
    """
    from src.services.adaptive_strategy_service import AdaptiveStrategyService

    svc = AdaptiveStrategyService(db)
    try:
        result = await svc.analyse(
            user_id=user.id,
            portfolio_id=body.portfolio_id,
            force_refresh=True,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error("Rebalance trigger failed: %s", e, exc_info=True)
        raise HTTPException(
            status_code=500, detail="Rebalance failed — please try again later"
        ) from e
