"""
RL Model Training Celery Tasks

Asynchronous training of reinforcement learning portfolio optimization models.
Uses deferred imports inside function bodies to prevent circular import issues
at Celery worker startup (same pattern as src/tasks/sdlc_tasks.py).

Tasks:
1. train_rl_model — train a model (30-min hard limit)
"""

import logging
from typing import Any

from src.core.celery_app import celery_task

logger = logging.getLogger(__name__)


# =============================================================================
# RL MODEL TRAINING TASK
# =============================================================================


@celery_task(
    name="src.tasks.rl_tasks.train_rl_model",
    bind=True,
    max_retries=0,
    time_limit=1800,  # 30-minute hard limit
    soft_time_limit=1500,  # 25-minute soft limit (allows graceful shutdown)
)
def train_rl_model(self, rl_model_id: int) -> dict[str, Any]:
    """
    Train an RL portfolio optimization model.

    Fetches price data for the model's symbols, runs the RLTrainingService
    pipeline, and persists the evaluation metrics back to the database.

    Lifecycle: pending → training → validating → ready (or failed)

    Args:
        rl_model_id: Primary key of the RLModel to train.

    Returns:
        Dict with status, model_id, and summary metrics.
    """
    from dataclasses import asdict
    from datetime import UTC, datetime

    from src.database.connection import SessionLocal
    from src.database.rl_models import RLModel, RLModelStatus

    db = SessionLocal()
    model = None
    try:
        model = db.query(RLModel).filter(RLModel.id == rl_model_id).first()
        if not model:
            logger.error("RL model %d not found", rl_model_id)
            return {"status": "error", "model_id": rl_model_id, "error": "Model not found"}

        # Mark as training
        model.status = RLModelStatus.TRAINING
        model.celery_task_id = self.request.id if self.request else None
        model.progress_pct = 5
        model.error_message = None
        db.commit()

        logger.info(
            "Starting RL training for model %d (%s) — symbols: %s",
            rl_model_id,
            model.name,
            model.symbols,
        )

        # ── Fetch price data ─────────────────────────────────────────────
        import pandas as pd

        from src.services.fmp_client import FMPClient

        fmp = FMPClient()
        symbols = model.symbols or []
        training_params = model.training_params or {}
        lookback_days = training_params.get("lookback", 252)  # Default 1 year

        price_frames = []
        for symbol in symbols:
            try:
                prices = fmp.get_price_history(symbol, limit=lookback_days + 100)
                if prices and len(prices) > 0:
                    df = pd.DataFrame(prices)
                    if "close" in df.columns and "date" in df.columns:
                        df["date"] = pd.to_datetime(df["date"])
                        df = df.set_index("date").sort_index()
                        price_frames.append(df["close"].rename(symbol))
            except Exception as e:
                logger.warning("Failed to fetch prices for %s: %s", symbol, e)

        if len(price_frames) < 2:
            raise ValueError(f"Need at least 2 symbols with price data, got {len(price_frames)}")

        prices = pd.concat(price_frames, axis=1).dropna()
        if len(prices) < 60:
            raise ValueError(f"Insufficient price history: {len(prices)} bars (need ≥60)")

        model.progress_pct = 20
        db.commit()

        # ── Run training pipeline ────────────────────────────────────────
        from src.services.rl_training_service import RLTrainingService

        service = RLTrainingService()
        total_timesteps = training_params.get("total_timesteps", 100_000)
        learning_rate = training_params.get("learning_rate", 3e-4)

        model.status = RLModelStatus.TRAINING
        model.progress_pct = 30
        db.commit()

        report = service.run_pipeline(
            prices=prices,
            total_timesteps=total_timesteps,
            learning_rate=learning_rate,
        )

        model.progress_pct = 80
        model.status = RLModelStatus.VALIDATING
        db.commit()

        # ── Persist results ──────────────────────────────────────────────
        model.train_metrics = asdict(report.train_rl) if report.train_rl else None
        model.val_metrics = asdict(report.val_rl) if report.val_rl else None
        model.test_metrics = asdict(report.test_rl) if report.test_rl else None
        model.model_path = str(report.model_path) if report.model_path else None
        model.trained_at = datetime.now(UTC)
        model.progress_pct = 100
        model.status = RLModelStatus.READY
        db.commit()

        logger.info(
            "RL model %d training complete — val Sharpe: %.3f, test Sharpe: %.3f",
            rl_model_id,
            report.val_rl.sharpe_ratio if report.val_rl else 0,
            report.test_rl.sharpe_ratio if report.test_rl else 0,
        )

        return {
            "status": "ready",
            "model_id": rl_model_id,
            "val_sharpe": report.val_rl.sharpe_ratio if report.val_rl else None,
            "test_sharpe": report.test_rl.sharpe_ratio if report.test_rl else None,
        }

    except Exception as e:
        logger.exception("RL model %d training failed: %s", rl_model_id, e)
        if model:
            model.status = RLModelStatus.FAILED
            model.error_message = str(e)[:1000]
            model.progress_pct = 0
            try:
                db.commit()
            except Exception:
                db.rollback()
        return {
            "status": "failed",
            "model_id": rl_model_id,
            "error": str(e)[:500],
        }
    finally:
        db.close()
