"""
RL Model API Routes (Phase 3)

REST endpoints for the reinforcement learning portfolio optimization lab.

Endpoints:
    POST   /rl/models           – Create model + start async training
    GET    /rl/models           – List user's models
    GET    /rl/models/{id}      – Model details + metrics
    GET    /rl/models/{id}/status – Training progress (poll-friendly)
    POST   /rl/models/{id}/deploy – Deploy to a new portfolio
    POST   /rl/models/{id}/predict – Get allocation recommendation
    DELETE /rl/models/{id}      – Soft-delete (archive)
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter()


# =============================================================================
# REQUEST / RESPONSE SCHEMAS
# =============================================================================


class RLModelCreateRequest(BaseModel):
    """Request body for POST /rl/models."""

    name: str = Field(..., min_length=1, max_length=100, description="Model name")
    description: str | None = Field(None, max_length=500)
    symbols: list[str] = Field(
        ..., min_length=2, max_length=20, description="Ticker symbols (2-20)"
    )
    reward_config: dict[str, float] = Field(
        default_factory=lambda: {
            "sharpe": 0.4,
            "sortino": 0.3,
            "max_drawdown": 0.2,
            "txn_cost": 0.1,
        },
        description="Reward component weights",
    )
    training_params: dict[str, Any] = Field(
        default_factory=lambda: {"total_timesteps": 100_000, "learning_rate": 3e-4, "lookback": 60},
        description="Training hyperparameters",
    )

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, v: list[str]) -> list[str]:
        """Uppercase and deduplicate symbols."""
        cleaned = list(dict.fromkeys(s.upper().strip() for s in v if s.strip()))
        if len(cleaned) < 2:
            raise ValueError("At least 2 unique symbols required")
        if len(cleaned) > 20:
            raise ValueError("Maximum 20 symbols allowed")
        return cleaned


class RLModelCreateResponse(BaseModel):
    id: int
    celery_task_id: str | None
    status: str


class RLModelStatusResponse(BaseModel):
    status: str
    progress_pct: int
    error_message: str | None = None


class RLModelMetrics(BaseModel):
    total_return: float | None = None
    annualised_return: float | None = None
    annualised_volatility: float | None = None
    sharpe_ratio: float | None = None
    max_drawdown: float | None = None
    calmar_ratio: float | None = None


class RLModelResponse(BaseModel):
    id: int
    name: str
    description: str | None = None
    status: str
    symbols: list[str]
    reward_config: dict
    training_params: dict
    train_metrics: dict | None = None
    val_metrics: dict | None = None
    test_metrics: dict | None = None
    model_path: str | None = None
    deployed_portfolio_id: int | None = None
    celery_task_id: str | None = None
    progress_pct: int = 0
    error_message: str | None = None
    created_at: str
    trained_at: str | None = None
    deployed_at: str | None = None


class RLPredictResponse(BaseModel):
    weights: dict[str, float]
    method: str = "rl_ppo"


class RLDeployResponse(BaseModel):
    portfolio_id: int
    portfolio_name: str
    positions: list[dict]


# =============================================================================
# HELPER: Fetch model owned by current user
# =============================================================================


def _check_table_exists(db: Session) -> bool:
    """Check if the rl_models table exists (migration 041 may not have run yet)."""
    from sqlalchemy import text

    try:
        result = db.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM information_schema.tables "
                "WHERE table_name = 'rl_models')"
            )
        ).scalar()
        return bool(result)
    except Exception:
        return False


def _require_table(db: Session):
    """Raise 503 if rl_models table doesn't exist."""
    if not _check_table_exists(db):
        raise HTTPException(
            status_code=503,
            detail="RL Lab is not yet available — database migration pending. "
            "Please contact your administrator.",
        )


def _get_user_model(db: Session, model_id: int, user_id: int):
    """Fetch an RLModel by ID, verifying ownership."""
    from src.database.rl_models import RLModel

    _require_table(db)
    model = (
        db.query(RLModel)
        .filter(RLModel.id == model_id, RLModel.user_id == user_id, RLModel.is_deleted.is_(False))
        .first()
    )
    if not model:
        raise HTTPException(status_code=404, detail="RL model not found")
    return model


def _model_to_dict(model) -> dict:
    """Convert an RLModel ORM instance to a response dict."""
    return {
        "id": model.id,
        "name": model.name,
        "description": model.description,
        "status": model.status.value if hasattr(model.status, "value") else str(model.status),
        "symbols": model.symbols or [],
        "reward_config": model.reward_config or {},
        "training_params": model.training_params or {},
        "train_metrics": model.train_metrics,
        "val_metrics": model.val_metrics,
        "test_metrics": model.test_metrics,
        "model_path": model.model_path,
        "deployed_portfolio_id": model.deployed_portfolio_id,
        "celery_task_id": model.celery_task_id,
        "progress_pct": model.progress_pct or 0,
        "error_message": model.error_message,
        "created_at": model.created_at.isoformat() if model.created_at else None,
        "trained_at": model.trained_at.isoformat() if model.trained_at else None,
        "deployed_at": model.deployed_at.isoformat() if model.deployed_at else None,
    }


# =============================================================================
# ENDPOINTS
# =============================================================================


@router.post("/rl/models")
@limiter.limit("10/minute")
async def create_rl_model(
    request: Request,
    body: RLModelCreateRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Create a new RL portfolio optimization model and start async training.

    Deducts 5 credits (rl_train). Returns model ID and Celery task ID for polling.
    """
    from src.database.rl_models import RLModel, RLModelStatus
    from src.services.billing_service import BillingService

    _require_table(db)

    # Deduct training credits
    billing = BillingService(db)
    billing.deduct_credits_for_action(user.id, "rl_train")

    # Create the model record
    model = RLModel(
        user_id=user.id,
        name=body.name,
        description=body.description,
        status=RLModelStatus.PENDING,
        symbols=body.symbols,
        reward_config=body.reward_config,
        training_params=body.training_params,
        progress_pct=0,
    )
    db.add(model)
    db.commit()
    db.refresh(model)

    # Kick off async training
    celery_task_id = None
    try:
        from src.tasks.rl_tasks import train_rl_model

        result = train_rl_model.delay(model.id)
        celery_task_id = result.id if hasattr(result, "id") else None

        model.celery_task_id = celery_task_id
        db.commit()
    except Exception as e:
        logger.warning("Could not dispatch Celery task (running sync?): %s", e)

    logger.info(
        "Created RL model %d for user %d — symbols: %s, task: %s",
        model.id,
        user.id,
        body.symbols,
        celery_task_id,
    )

    return {
        "id": model.id,
        "celery_task_id": celery_task_id,
        "status": "pending",
    }


@router.get("/rl/models")
@limiter.limit("30/minute")
async def list_rl_models(
    request: Request,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all RL models for the authenticated user."""
    from src.database.rl_models import RLModel

    _require_table(db)
    models = (
        db.query(RLModel)
        .filter(RLModel.user_id == user.id, RLModel.is_deleted.is_(False))
        .order_by(RLModel.created_at.desc())
        .all()
    )
    return [_model_to_dict(m) for m in models]


@router.get("/rl/models/{model_id}")
@limiter.limit("30/minute")
async def get_rl_model(
    model_id: int,
    request: Request,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get detailed information about a specific RL model."""
    model = _get_user_model(db, model_id, user.id)
    return _model_to_dict(model)


@router.get("/rl/models/{model_id}/status")
@limiter.limit("60/minute")
async def get_rl_model_status(
    model_id: int,
    request: Request,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Lightweight status endpoint for training progress polling.

    Frontend polls this every 5s while status is 'training' or 'validating'.
    """
    model = _get_user_model(db, model_id, user.id)
    return {
        "status": model.status.value if hasattr(model.status, "value") else str(model.status),
        "progress_pct": model.progress_pct or 0,
        "error_message": model.error_message,
    }


@router.post("/rl/models/{model_id}/deploy")
@limiter.limit("10/minute")
async def deploy_rl_model(
    model_id: int,
    request: Request,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Deploy a trained RL model to a new portfolio.

    Creates a portfolio with type 'rl_managed' and positions reflecting
    the model's latest allocation weights. Deducts 1 credit (rl_predict).
    """
    from datetime import UTC, datetime

    from src.database.models import Portfolio
    from src.database.rl_models import RLModelStatus
    from src.services.billing_service import BillingService

    model = _get_user_model(db, model_id, user.id)

    # Validate model status
    status_val = model.status.value if hasattr(model.status, "value") else str(model.status)
    if status_val != "ready":
        raise HTTPException(
            status_code=400,
            detail=f"Model must be in 'ready' status to deploy (current: {status_val})",
        )

    if model.deployed_portfolio_id is not None:
        raise HTTPException(
            status_code=409, detail="Model is already deployed. Archive and retrain to redeploy."
        )

    # Deduct credits
    billing = BillingService(db)
    billing.deduct_credits_for_action(user.id, "rl_predict")

    # Get allocation weights via the RL model
    weights = _predict_weights(model, db)

    # Create portfolio
    portfolio_name = f"RL: {model.name}"
    portfolio = Portfolio(
        user_id=user.id,
        name=portfolio_name,
        portfolio_type="rl_managed",
    )
    db.add(portfolio)
    db.flush()  # Get the portfolio ID

    # Create positions from weights
    positions_data = []
    for symbol, weight in weights.items():
        if weight > 0.001:  # Skip negligible allocations
            positions_data.append({"ticker": symbol, "weight": round(weight, 4), "quantity": 0})

    # Store positions in the portfolio's stocks JSON
    portfolio.stocks = [
        {"ticker": p["ticker"], "weight": p["weight"], "shares": 0} for p in positions_data
    ]

    # Update model deployment state
    model.deployed_portfolio_id = portfolio.id
    model.deployed_at = datetime.now(UTC)
    model.status = RLModelStatus.DEPLOYED
    db.commit()

    logger.info(
        "Deployed RL model %d to portfolio %d for user %d",
        model_id,
        portfolio.id,
        user.id,
    )

    return {
        "portfolio_id": portfolio.id,
        "portfolio_name": portfolio_name,
        "positions": positions_data,
    }


@router.post("/rl/models/{model_id}/predict")
@limiter.limit("20/minute")
async def predict_rl_model(
    model_id: int,
    request: Request,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Get the latest allocation recommendation from a trained RL model.

    Returns portfolio weights as a dict of symbol → weight. Deducts 1 credit.
    """
    from src.services.billing_service import BillingService

    model = _get_user_model(db, model_id, user.id)

    # Validate model has been trained
    status_val = model.status.value if hasattr(model.status, "value") else str(model.status)
    if status_val not in ("ready", "deployed"):
        raise HTTPException(
            status_code=400,
            detail=f"Model must be trained (ready/deployed) to predict (current: {status_val})",
        )

    # Deduct credits
    billing = BillingService(db)
    billing.deduct_credits_for_action(user.id, "rl_predict")

    weights = _predict_weights(model, db)

    return {"weights": weights, "method": "rl_ppo"}


@router.delete("/rl/models/{model_id}")
@limiter.limit("10/minute")
async def delete_rl_model(
    model_id: int,
    request: Request,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Soft-delete (archive) an RL model."""
    from src.database.rl_models import RLModelStatus

    model = _get_user_model(db, model_id, user.id)
    model.is_deleted = True
    model.status = RLModelStatus.ARCHIVED
    db.commit()

    logger.info("Archived RL model %d for user %d", model_id, user.id)
    return {"detail": "Model archived", "id": model_id}


# =============================================================================
# INTERNAL HELPERS
# =============================================================================


def _predict_weights(model, db: Session) -> dict[str, float]:
    """Run RL model prediction to get allocation weights.

    If the model file is not accessible (e.g. Celery ran on a different
    machine), falls back to equal-weight allocation.
    """
    import pandas as pd

    from src.services.fmp_client import FMPClient

    symbols = model.symbols or []
    if not symbols:
        raise HTTPException(status_code=400, detail="Model has no symbols configured")

    # Fetch recent price data for observation construction
    fmp = FMPClient()
    training_params = model.training_params or {}
    lookback = training_params.get("lookback", 60)

    price_frames = []
    for symbol in symbols:
        try:
            prices = fmp.get_price_history(symbol, limit=lookback + 50)
            if prices and len(prices) > 0:
                df = pd.DataFrame(prices)
                if "close" in df.columns and "date" in df.columns:
                    df["date"] = pd.to_datetime(df["date"])
                    df = df.set_index("date").sort_index()
                    price_frames.append(df["close"].rename(symbol))
        except Exception as e:
            logger.warning("Failed to fetch prices for %s: %s", symbol, e)

    if len(price_frames) < 2:
        # Fallback to equal-weight
        logger.warning("Insufficient price data — falling back to equal-weight allocation")
        equal_w = 1.0 / len(symbols)
        return {s: round(equal_w, 4) for s in symbols}

    prices_df = pd.concat(price_frames, axis=1).dropna()

    if model.model_path:
        try:
            from src.services.rl_training_service import RLTrainingService

            service = RLTrainingService(n_assets=len(symbols), lookback=lookback)
            return service.load_and_predict(
                model_path=model.model_path,
                symbols=symbols,
                prices=prices_df.values,
            )
        except Exception as e:
            logger.warning("RL model prediction failed, falling back to equal-weight: %s", e)

    # Fallback: equal weight
    equal_w = 1.0 / len(symbols)
    return {s: round(equal_w, 4) for s in symbols}
