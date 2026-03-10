"""
Signal Distribution API Routes

Endpoints for managing distribution lists, members, and sending
trade signals via WhatsApp to list members.

Includes the WhatsApp webhook handler for incoming replies.
"""

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.api.schemas import MessageResponse
from src.database.models import User

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Schemas ──────────────────────────────────────────────────────


class CreateListRequest(BaseModel):
    """Create a new distribution list."""

    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)


class UpdateListRequest(BaseModel):
    """Update a distribution list."""

    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)


class AddMemberRequest(BaseModel):
    """Add a member to a distribution list."""

    name: str = Field(..., min_length=1, max_length=100)
    whatsapp_number: str = Field(
        ...,
        pattern=r"^\+[1-9]\d{1,14}$",
        description="E.164 format phone number (e.g. +14155552671)",
    )
    email: str | None = None


class SendSignalRequest(BaseModel):
    """Send a signal to distribution list(s)."""

    signal_id: int
    list_ids: list[str] = Field(..., min_length=1, max_length=10)


# ── Distribution List CRUD ───────────────────────────────────────


@router.post("/signal-distribution/lists", response_model=dict[str, Any], status_code=201)
@limiter.limit("20/minute")
def create_distribution_list(
    request: Request,
    body: CreateListRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create a new distribution list for the authenticated user."""
    from src.services.signal_distribution_service import SignalDistributionService

    svc = SignalDistributionService(db)
    result = svc.create_list(
        user_id=current_user.id,
        name=body.name,
        description=body.description,
    )
    return result


@router.get("/signal-distribution/lists", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_distribution_lists(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get all distribution lists for the authenticated user."""
    from src.services.signal_distribution_service import SignalDistributionService

    svc = SignalDistributionService(db)
    lists = svc.get_user_lists(current_user.id)
    return {"lists": lists}


@router.get("/signal-distribution/lists/{list_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_distribution_list(
    request: Request,
    list_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get a single distribution list with all members."""
    from src.services.signal_distribution_service import SignalDistributionService

    svc = SignalDistributionService(db)
    result = svc.get_list_with_members(list_id, current_user.id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Distribution list not found",
        )
    return result


@router.patch("/signal-distribution/lists/{list_id}", response_model=dict[str, Any])
@limiter.limit("20/minute")
def update_distribution_list(
    request: Request,
    list_id: str,
    body: UpdateListRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update a distribution list."""
    from src.services.signal_distribution_service import SignalDistributionService

    svc = SignalDistributionService(db)
    result = svc.update_list(
        list_id=list_id,
        user_id=current_user.id,
        name=body.name,
        description=body.description,
    )
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Distribution list not found",
        )
    return result


@router.delete(
    "/signal-distribution/lists/{list_id}",
    response_model=MessageResponse,
)
@limiter.limit("10/minute")
def delete_distribution_list(
    request: Request,
    list_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a distribution list and all its members."""
    from src.services.signal_distribution_service import SignalDistributionService

    svc = SignalDistributionService(db)
    deleted = svc.delete_list(list_id, current_user.id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Distribution list not found",
        )
    return {"message": "Successfully deleted distribution list"}


# ── Member Management ────────────────────────────────────────────


@router.post(
    "/signal-distribution/lists/{list_id}/members",
    response_model=dict[str, Any],
    status_code=201,
)
@limiter.limit("30/minute")
def add_member(
    request: Request,
    list_id: str,
    body: AddMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Add a member to a distribution list."""
    from src.services.signal_distribution_service import SignalDistributionService

    svc = SignalDistributionService(db)
    try:
        result = svc.add_member(
            list_id=list_id,
            user_id=current_user.id,
            name=body.name,
            whatsapp_number=body.whatsapp_number,
            email=body.email,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Distribution list not found",
        )
    return result


@router.delete(
    "/signal-distribution/lists/{list_id}/members/{member_id}",
    response_model=MessageResponse,
)
@limiter.limit("20/minute")
def remove_member(
    request: Request,
    list_id: str,
    member_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Remove a member from a distribution list."""
    from src.services.signal_distribution_service import SignalDistributionService

    svc = SignalDistributionService(db)
    removed = svc.remove_member(member_id, list_id, current_user.id)
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found",
        )
    return {"message": "Successfully deleted member"}


# ── Signal Sending ───────────────────────────────────────────────


@router.post("/signal-distribution/send", response_model=dict[str, Any])
@limiter.limit("10/minute")
def send_signal(
    request: Request,
    body: SendSignalRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Send a community signal to one or more distribution lists."""
    from src.services.signal_distribution_service import SignalDistributionService

    svc = SignalDistributionService(db)
    results = []

    for list_id in body.list_ids:
        try:
            loop = asyncio.new_event_loop()
            try:
                result = loop.run_until_complete(
                    svc.send_signal_to_list(body.signal_id, list_id, current_user.id)
                )
            finally:
                loop.close()
            results.append(result)
        except ValueError as e:
            results.append({"list_id": list_id, "error": str(e)})

    total_sent = sum(r.get("sent", 0) for r in results)
    total_failed = sum(r.get("failed", 0) for r in results)

    return {
        "signal_id": body.signal_id,
        "total_sent": total_sent,
        "total_failed": total_failed,
        "results": results,
    }


@router.get(
    "/signal-distribution/sends/{signal_id}",
    response_model=dict[str, Any],
)
@limiter.limit("30/minute")
def get_delivery_status(
    request: Request,
    signal_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get delivery status for a signal across all distribution lists."""
    from src.services.signal_distribution_service import SignalDistributionService

    svc = SignalDistributionService(db)
    return svc.get_delivery_status(signal_id, current_user.id)


# ── WhatsApp Webhook ─────────────────────────────────────────────


@router.get("/signals/whatsapp/webhook")
def whatsapp_webhook_verify(
    request: Request,
) -> Any:
    """
    Meta webhook verification endpoint.

    Meta sends a GET request with hub.mode, hub.verify_token, hub.challenge.
    We must return the challenge if the token matches.
    """
    from src.services.whatsapp_service import WhatsAppService

    mode = request.query_params.get("hub.mode", "")
    token = request.query_params.get("hub.verify_token", "")
    challenge = request.query_params.get("hub.challenge", "")

    wa = WhatsAppService()
    result = wa.verify_challenge(mode, token, challenge)

    if result is not None:
        return int(result) if result.isdigit() else result

    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/signals/whatsapp/webhook")
async def whatsapp_webhook_incoming(
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """
    Process incoming WhatsApp messages (replies to signals).

    Verifies HMAC-SHA256 signature, extracts message content,
    and delegates to SignalDistributionService for processing.
    """
    from src.services.whatsapp_service import WhatsAppService

    wa = WhatsAppService()

    # Verify signature
    signature = request.headers.get("x-hub-signature-256", "")
    body = await request.body()

    if wa.webhook_secret and not wa.verify_webhook_signature(body, signature):
        raise HTTPException(status_code=403, detail="Invalid signature")

    # Parse the webhook payload
    try:
        import json

        payload = json.loads(body)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    # Extract message from Meta webhook structure
    try:
        entry = payload.get("entry", [{}])[0]
        changes = entry.get("changes", [{}])[0]
        value = changes.get("value", {})
        messages = value.get("messages", [])

        if not messages:
            # Status update or other non-message event
            return {"status": "ok"}

        message = messages[0]
        from_number = message.get("from", "")
        text_body = message.get("text", {}).get("body", "")

        if not from_number or not text_body:
            return {"status": "ok"}

    except (IndexError, KeyError):
        return {"status": "ok"}

    # Process the reply
    from src.services.signal_distribution_service import SignalDistributionService

    svc = SignalDistributionService(db)
    result = await svc.process_whatsapp_reply(from_number, text_body)

    logger.info(f"WhatsApp reply processed from {from_number}: {result}")
    return {"status": "ok"}
