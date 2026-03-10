"""
Strategy Parameter Preset API Routes (Phase J.1)

Provides CRUD for parameter presets and a screening preview endpoint.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db, require_credits
from src.database.models import User
from src.database.query_helpers import get_strategy_by_id_or_slug
from src.database.strategy_models import (
    StrategyParameterPreset,
)

logger = logging.getLogger(__name__)
router = APIRouter()

from src.api.schemas.misc_schemas import PresetCreate, PresetUpdate, PreviewRequest

# ---------------------------------------------------------------------------
# GET  /strategies/{strategy_id}/parameters
# ---------------------------------------------------------------------------


@router.get("/{strategy_id}/parameters", response_model=dict[str, Any])
def get_strategy_parameters(
    strategy_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return the parameter definitions and current defaults for a strategy."""
    strategy = get_strategy_by_id_or_slug(db, strategy_id)
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    params = strategy.parameters or {}
    defaults = {k: v.get("default") for k, v in params.items() if isinstance(v, dict)}

    return {
        "strategy_id": strategy.id,
        "strategy_slug": strategy.slug,
        "parameters": params,
        "defaults": defaults,
    }


# ---------------------------------------------------------------------------
# GET  /strategies/{strategy_id}/presets
# ---------------------------------------------------------------------------


@router.get("/{strategy_id}/presets", response_model=dict[str, Any])
def list_presets(
    strategy_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List parameter presets for a strategy."""
    strategy = get_strategy_by_id_or_slug(db, strategy_id)
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    presets = (
        db.query(StrategyParameterPreset)
        .filter(StrategyParameterPreset.strategy_id == strategy.id)
        .order_by(StrategyParameterPreset.is_default.desc(), StrategyParameterPreset.name)
        .all()
    )

    return {
        "strategy_id": strategy.id,
        "presets": [p.to_dict() for p in presets],
    }


# ---------------------------------------------------------------------------
# POST /strategies/{strategy_id}/presets
# ---------------------------------------------------------------------------


@router.post("/{strategy_id}/presets", response_model=dict[str, Any], status_code=201)
def create_preset(
    strategy_id: str,
    body: PresetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Create a custom parameter preset (authenticated)."""
    strategy = get_strategy_by_id_or_slug(db, strategy_id)
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    # If the new preset is default, unset existing defaults
    if body.is_default:
        db.query(StrategyParameterPreset).filter(
            StrategyParameterPreset.strategy_id == strategy.id,
            StrategyParameterPreset.is_default.is_(True),
        ).update({"is_default": False})

    preset = StrategyParameterPreset(
        strategy_id=strategy.id,
        name=body.name,
        description=body.description,
        parameter_values=body.parameter_values,
        is_default=body.is_default,
        created_by_user_id=current_user.id,
    )
    db.add(preset)
    db.commit()
    db.refresh(preset)

    return {"preset": preset.to_dict()}


# ---------------------------------------------------------------------------
# PUT /strategies/{strategy_id}/presets/{preset_id}
# ---------------------------------------------------------------------------


@router.patch("/{strategy_id}/presets/{preset_id}", response_model=dict[str, Any])
def update_preset(
    strategy_id: str,
    preset_id: int,
    body: PresetUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Update a preset (owner only)."""
    strategy = get_strategy_by_id_or_slug(db, strategy_id)
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    preset = (
        db.query(StrategyParameterPreset)
        .filter(
            StrategyParameterPreset.id == preset_id,
            StrategyParameterPreset.strategy_id == strategy.id,
        )
        .first()
    )
    if not preset:
        raise HTTPException(status_code=404, detail="Preset not found")

    if preset.created_by_user_id is not None and preset.created_by_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only edit your own presets")

    if body.name is not None:
        preset.name = body.name
    if body.description is not None:
        preset.description = body.description
    if body.parameter_values is not None:
        preset.parameter_values = body.parameter_values
    if body.is_default is not None:
        if body.is_default:
            db.query(StrategyParameterPreset).filter(
                StrategyParameterPreset.strategy_id == strategy.id,
                StrategyParameterPreset.is_default.is_(True),
                StrategyParameterPreset.id != preset_id,
            ).update({"is_default": False})
        preset.is_default = body.is_default

    db.commit()
    db.refresh(preset)

    return {"preset": preset.to_dict()}


# ---------------------------------------------------------------------------
# DELETE /strategies/{strategy_id}/presets/{preset_id}
# ---------------------------------------------------------------------------


@router.delete("/{strategy_id}/presets/{preset_id}", status_code=204)
def delete_preset(
    strategy_id: str,
    preset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete a preset (owner only)."""
    strategy = get_strategy_by_id_or_slug(db, strategy_id)
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    preset = (
        db.query(StrategyParameterPreset)
        .filter(
            StrategyParameterPreset.id == preset_id,
            StrategyParameterPreset.strategy_id == strategy.id,
        )
        .first()
    )
    if not preset:
        raise HTTPException(status_code=404, detail="Preset not found")

    if preset.created_by_user_id is not None and preset.created_by_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only delete your own presets")

    db.delete(preset)
    db.commit()


# ---------------------------------------------------------------------------
# POST /strategies/{strategy_id}/preview  (2 credits)
# ---------------------------------------------------------------------------


@router.post("/{strategy_id}/preview", response_model=dict[str, Any])
def preview_screening(
    strategy_id: str,
    body: PreviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    credit_info: dict = Depends(require_credits("strategy_preview")),
) -> dict[str, Any]:
    """Preview screening results with parameter overrides (2 credits).

    Returns a simulated list of matching tickers based on the
    strategy screening criteria merged with the provided parameter overrides.
    """
    strategy = get_strategy_by_id_or_slug(db, strategy_id)
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    effective = strategy.get_effective_parameters(body.parameter_overrides)
    screening = strategy.screening_criteria or {}

    # Build a simplified preview result from the effective parameters
    # In production this would hit a stock screener / data provider
    preview_criteria: dict[str, Any] = {}
    for key, value in effective.items():
        if key.endswith("_max"):
            metric = key.replace("_max", "")
            preview_criteria[metric] = {"max": value}
        elif key.endswith("_min"):
            metric = key.replace("_min", "")
            preview_criteria[metric] = {"min": value}
        else:
            preview_criteria[key] = value

    return {
        "strategy_id": strategy.id,
        "effective_parameters": effective,
        "screening_criteria": {**screening, **preview_criteria},
        "universe": strategy.universe or "sp500",
        "note": "Full screening preview requires market data connection",
    }
