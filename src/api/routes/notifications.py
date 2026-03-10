"""
Notifications API Routes

Endpoints for managing user notifications and watchlists.

Note: Alert CRUD has been consolidated into /api/v1/alerts (DB-backed).
This module handles only notifications (read/unread inbox) and watchlists.
"""

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from src.api.dependencies import PaginationParams, require_auth
from src.api.rate_limit import limiter
from src.api.schemas import MessageResponse
from src.database.models import User
from src.services.notifications_service import (
    NotificationsService,
    get_notifications_service,
)

router = APIRouter()


# =============================================================================
# PYDANTIC MODELS
# =============================================================================


class AddToWatchlistRequest(BaseModel):
    """Request to add symbol to watchlist."""

    symbol: str = Field(..., min_length=1, max_length=10, description="Stock symbol")
    notes: str | None = Field(None, max_length=500, description="Personal notes")
    target_buy_price: float | None = Field(None, gt=0, description="Target buy price")
    target_sell_price: float | None = Field(None, gt=0, description="Target sell price")
    create_alerts: bool = Field(True, description="Auto-create price alerts for targets")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "NVDA",
                "notes": "AI play, buy on dips",
                "target_buy_price": 700.0,
                "target_sell_price": 900.0,
                "create_alerts": True,
            }
        }
    )


class UpdateWatchlistRequest(BaseModel):
    """Request to update watchlist item."""

    notes: str | None = Field(None, max_length=500)
    target_buy_price: float | None = Field(None, gt=0)
    target_sell_price: float | None = Field(None, gt=0)
    alerts_enabled: bool | None = Field(None)


# =============================================================================
# NOTIFICATIONS ENDPOINTS
# =============================================================================


@router.get("/", response_model=dict[str, Any])
@limiter.limit("30/minute")
def list_notifications(
    request: Request,
    unread_only: bool = Query(False, description="Only return unread notifications"),
    pagination: PaginationParams = Depends(),
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, Any]:
    """
    List notifications for the current user.

    Returns most recent notifications first.
    """
    notifications = service.get_user_notifications(
        user_id=current_user.id,
        unread_only=unread_only,
        limit=pagination.page_size,
        offset=pagination.offset,
    )

    total = service.get_total_count(current_user.id, unread_only=unread_only)
    unread_count = service.get_unread_count(current_user.id)

    result = pagination.response([n.to_dict() for n in notifications], total, key="notifications")
    result["unread_count"] = unread_count
    return result


@router.get("/unread-count", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_unread_count(
    request: Request,
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, int]:
    """Get count of unread notifications."""
    count = service.get_unread_count(current_user.id)
    return {"unread_count": count}


@router.post("/{notification_id}/read", response_model=MessageResponse)
@limiter.limit("20/minute")
def mark_notification_read(
    request: Request,
    notification_id: str = Path(..., description="Notification ID"),
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, str]:
    """Mark a notification as read."""
    notification = service.get_notification(notification_id)

    if not notification or notification.user_id != current_user.id:
        raise HTTPException(404, "Notification not found")

    service.mark_notification_read(notification_id)
    return {"message": "Notification marked as read"}


@router.post("/read-all", response_model=dict[str, Any])
@limiter.limit("20/minute")
def mark_all_read(
    request: Request,
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, Any]:
    """Mark all notifications as read."""
    count = service.mark_all_read(current_user.id)
    return {"message": f"Marked {count} notifications as read", "count": count}


@router.delete("/{notification_id}", response_model=MessageResponse)
@limiter.limit("20/minute")
def delete_notification(
    request: Request,
    notification_id: str = Path(..., description="Notification ID"),
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, str]:
    """Delete a notification."""
    notification = service.get_notification(notification_id)

    if not notification or notification.user_id != current_user.id:
        raise HTTPException(404, "Notification not found")

    service.delete_notification(notification_id)
    return {"message": "Notification deleted"}


# =============================================================================
# WATCHLIST ENDPOINTS
# =============================================================================


@router.get("/watchlist", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_watchlist(
    request: Request,
    pagination: PaginationParams = Depends(),
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, Any]:
    """Get user's watchlist (paginated)."""
    all_items = service.get_watchlist(current_user.id)

    total = len(all_items)
    page_slice = all_items[pagination.offset : pagination.offset + pagination.limit]

    return pagination.response(
        [item.to_dict() for item in page_slice],
        total,
        key="watchlist",
    )


@router.post("/watchlist", response_model=dict[str, Any], status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def add_to_watchlist(
    request: Request,
    body: AddToWatchlistRequest,
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, Any]:
    """Add a symbol to the watchlist."""
    # Check if already in watchlist
    if service.is_in_watchlist(current_user.id, body.symbol):
        raise HTTPException(400, f"{body.symbol.upper()} is already in your watchlist")

    item = service.add_to_watchlist(
        user_id=current_user.id,
        symbol=body.symbol,
        notes=body.notes,
        target_buy_price=body.target_buy_price,
        target_sell_price=body.target_sell_price,
        create_alerts=body.create_alerts,
    )

    return {
        "message": f"Added {body.symbol.upper()} to watchlist",
        "item": item.to_dict(),
    }


@router.get("/watchlist/{symbol}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_watchlist_item(
    request: Request,
    symbol: str = Path(..., description="Stock symbol"),
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, Any]:
    """Get a specific watchlist item."""
    item = service.get_watchlist_item(current_user.id, symbol)

    if not item:
        raise HTTPException(404, f"{symbol.upper()} is not in your watchlist")

    return {"item": item.to_dict()}


@router.patch("/watchlist/{symbol}", response_model=dict[str, Any])
@limiter.limit("20/minute")
def update_watchlist_item(
    request: Request,
    symbol: str = Path(..., description="Stock symbol"),
    body: UpdateWatchlistRequest = Body(...),
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, Any]:
    """Update a watchlist item."""
    item = service.update_watchlist_item(
        user_id=current_user.id,
        symbol=symbol,
        notes=body.notes,
        target_buy_price=body.target_buy_price,
        target_sell_price=body.target_sell_price,
        alerts_enabled=body.alerts_enabled,
    )

    if not item:
        raise HTTPException(404, f"{symbol.upper()} is not in your watchlist")

    return {"message": "Watchlist item updated", "item": item.to_dict()}


@router.delete("/watchlist/{symbol}", response_model=MessageResponse)
@limiter.limit("20/minute")
def remove_from_watchlist(
    request: Request,
    symbol: str = Path(..., description="Stock symbol"),
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, str]:
    """Remove a symbol from the watchlist."""
    if not service.remove_from_watchlist(current_user.id, symbol):
        raise HTTPException(404, f"{symbol.upper()} is not in your watchlist")

    return {"message": f"Removed {symbol.upper()} from watchlist"}


@router.get("/watchlist/{symbol}/check", response_model=dict[str, Any])
@limiter.limit("30/minute")
def check_watchlist(
    request: Request,
    symbol: str = Path(..., description="Stock symbol"),
    current_user: User = Depends(require_auth),
    service: NotificationsService = Depends(get_notifications_service),
) -> dict[str, Any]:
    """Check if a symbol is in the watchlist."""
    in_watchlist = service.is_in_watchlist(current_user.id, symbol)

    return {
        "symbol": symbol.upper(),
        "in_watchlist": in_watchlist,
    }
