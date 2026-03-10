"""
User Alerts API Routes

Endpoints:
  POST   /alerts/           — create a new alert
  GET    /alerts/           — list alerts (paginated, filterable by status)
  GET    /alerts/{alert_id} — get a single alert
  PATCH  /alerts/{alert_id} — update an alert
  DELETE /alerts/{alert_id} — delete an alert

All endpoints require a valid JWT (``get_current_user``) and are rate-limited
via ``limiter.limit()``.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.api.schemas import MessageResponse
from src.api.schemas.alert_schemas import (
    AlertCreateSchema,
    AlertListResponse,
    AlertResponse,
    AlertUpdateSchema,
)
from src.database.alert_models import AlertStatus
from src.database.models import User
from src.services.alert_service import (
    AlertCreateRequest,
    AlertUpdateRequest,
    IndicatorParamsData,
    alert_service,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["alerts"])


# =============================================================================
# HELPERS
# =============================================================================


def _not_found(alert_id: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Alert {alert_id} not found",
    )


# Map frontend/notifications-style alert type names → DB enum values.
# The in-memory NotificationsService uses slightly different names; this
# bridge ensures the frontend can use *either* naming convention when
# creating alerts via the DB-backed CRUD endpoints.
_ALERT_TYPE_ALIASES: dict[str, str] = {
    "price_change_pct": "pct_change",
    "pct_change_pct": "pct_change",
    # Frontend convenience aliases for indicator alerts
    "rsi_overbought": "rsi_above",
    "rsi_oversold": "rsi_below",
    "macd_cross": "macd_crossover",
    "sma_crossover_above": "sma_cross_above",
    "sma_crossover_below": "sma_cross_below",
    "bb_upper": "bollinger_upper",
    "bb_lower": "bollinger_lower",
}


def _normalise_alert_type(raw: str) -> str:
    """Normalise alert type string to match the DB enum."""
    from src.database.alert_models import AlertType

    normalised = _ALERT_TYPE_ALIASES.get(raw, raw)
    try:
        AlertType(normalised)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Invalid alert_type '{raw}'. Valid types: {', '.join(t.value for t in AlertType)}"
            ),
        )
    return normalised


# =============================================================================
# ROUTES
# =============================================================================


@router.post("/", response_model=AlertResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
async def create_alert(
    request: Request,
    body: AlertCreateSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AlertResponse:
    """Create a new price / news alert for the authenticated user."""
    # Convert indicator params from schema to service dataclass
    ind_params: IndicatorParamsData | None = None
    if body.indicator_params is not None:
        ind_params = IndicatorParamsData(
            period=body.indicator_params.period,
            sma_short=body.indicator_params.sma_short,
            sma_long=body.indicator_params.sma_long,
            bb_window=body.indicator_params.bb_window,
            bb_std=body.indicator_params.bb_std,
        )

    req = AlertCreateRequest(
        ticker=body.ticker,
        alert_type=_normalise_alert_type(body.alert_type),
        threshold=float(body.threshold) if body.threshold is not None else None,
        keyword=body.keyword,
        delivery=body.delivery,
        note=body.note,
        expires_at=body.expires_at,
        indicator_params=ind_params,
    )
    alert = alert_service.create_alert(db, current_user, req)
    logger.info("Alert created id=%s user=%s", alert.id, current_user.id)
    return AlertResponse.model_validate(alert)


@router.get("/", response_model=AlertListResponse)
@limiter.limit("60/minute")
async def list_alerts(
    request: Request,
    alert_status: AlertStatus | None = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AlertListResponse:
    """List alerts for the authenticated user, optionally filtered by status."""
    alerts = alert_service.get_alerts(db, current_user.id, alert_status, skip, limit)
    total = alert_service.count_alerts(db, current_user.id, alert_status)
    return AlertListResponse(
        alerts=[AlertResponse.model_validate(a) for a in alerts],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{alert_id}", response_model=AlertResponse)
@limiter.limit("60/minute")
async def get_alert(
    request: Request,
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AlertResponse:
    """Fetch a single alert by ID.  Returns 404 if not owned by the caller."""
    alert = alert_service.get_alert_by_id(db, alert_id, current_user.id)
    if alert is None:
        raise _not_found(alert_id)
    return AlertResponse.model_validate(alert)


@router.patch("/{alert_id}", response_model=AlertResponse)
@limiter.limit("20/minute")
async def update_alert(
    request: Request,
    alert_id: int,
    body: AlertUpdateSchema,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AlertResponse:
    """Partially update an alert.  Returns 404 if not owned by the caller."""
    req = AlertUpdateRequest(
        status=body.status,
        threshold=float(body.threshold) if body.threshold is not None else None,
        delivery=body.delivery,
        note=body.note,
        expires_at=body.expires_at,
    )
    try:
        alert = alert_service.update_alert(db, alert_id, current_user.id, req)
    except ValueError:
        raise _not_found(alert_id)
    logger.info("Alert updated id=%s user=%s", alert_id, current_user.id)
    return AlertResponse.model_validate(alert)


@router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("20/minute")
async def delete_alert(
    request: Request,
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete an alert.  Returns 404 if not owned by the caller."""
    try:
        alert_service.delete_alert(db, alert_id, current_user.id)
    except ValueError:
        raise _not_found(alert_id)
    logger.info("Alert deleted id=%s user=%s", alert_id, current_user.id)


@router.post("/{alert_id}/acknowledge", response_model=MessageResponse)
@limiter.limit("30/minute")
async def acknowledge_alert(
    request: Request,
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """
    Acknowledge a triggered alert.

    Re-arms the alert so it can fire again on future price moves.
    Only affects alerts in TRIGGERED status; otherwise returns success
    without modification (idempotent).
    """
    try:
        alert_service.acknowledge_alert(db, alert_id, current_user.id)
    except ValueError:
        raise _not_found(alert_id)
    return MessageResponse(message="Alert acknowledged")


@router.post("/{alert_id}/dismiss", response_model=MessageResponse)
@limiter.limit("30/minute")
async def dismiss_alert(
    request: Request,
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """
    Dismiss an alert.

    Pauses the alert so it no longer triggers. The user can later
    reactivate it via a PATCH with ``status=active``.
    """
    try:
        alert_service.dismiss_alert(db, alert_id, current_user.id)
    except ValueError:
        raise _not_found(alert_id)
    return MessageResponse(message="Alert dismissed")
