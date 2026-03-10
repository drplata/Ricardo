"""
Community Signals API Routes (Phase N.2)

Endpoints for community trading via messaging:
- Create / list / view trade signals
- Follow signals
- Generate share links for WhatsApp, Telegram, etc.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func as sa_func
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db, require_credits
from src.api.rate_limit import limiter
from src.database.custom_strategy_models import CustomStrategy
from src.database.models import User
from src.database.signal_models import CommunitySignal, SignalFollow

logger = logging.getLogger(__name__)

router = APIRouter()

SIGNAL_EXPIRY_HOURS = 24
VALID_ACTIONS = {"buy", "sell", "hold"}
BASE_SIGNAL_URL = "https://strategy-investor.com/trade/from-signal"

from src.api.schemas.misc_schemas import (
    ShareLinksResponse,
    SignalCreateRequest,
    SignalFollowRequest,
    SignalFollowResponse,
    SignalResponse,
)

# =============================================================================
# HELPERS
# =============================================================================


def _signal_url(token: str) -> str:
    return f"{BASE_SIGNAL_URL}?token={token}"


def _signal_to_response(
    signal: CommunitySignal,
    db: Session | None = None,
    follow_count: int = 0,
) -> dict:
    leader_name = None
    if db and signal.leader_user_id:
        user = db.query(User).filter(User.id == signal.leader_user_id).first()
        if user:
            leader_name = (
                user.username
                or f"{user.first_name or ''} {user.last_name or ''}".strip()
                or "Anonymous"
            )
    return {
        "id": signal.id,
        "leader_user_id": signal.leader_user_id,
        "leader_name": leader_name,
        "ticker": signal.ticker,
        "action": signal.action,
        "allocation_pct": signal.allocation_pct,
        "rationale": signal.rationale,
        "strategy_id": signal.strategy_id,
        "deep_link_token": signal.deep_link_token,
        "signal_url": _signal_url(signal.deep_link_token),
        "follow_count": follow_count,
        "created_at": signal.created_at,
        "expires_at": signal.expires_at,
        "is_active": signal.is_active,
    }


# =============================================================================
# ENDPOINTS
# =============================================================================


@router.post(
    "",
    response_model=SignalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a community trade signal",
)
@limiter.limit("20/minute")
async def create_signal(
    request: Request,
    body: SignalCreateRequest,
    current_user: User = Depends(get_current_user),
    credit_info: dict = Depends(require_credits("create_signal")),
    db: Session = Depends(get_db),
):
    """
    Create a new community trade signal and generate a deep-link token.

    Costs 2 credits. The signal expires after 24 hours.
    """
    # Validate action
    if body.action.lower() not in VALID_ACTIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid action '{body.action}'. Must be one of: {', '.join(sorted(VALID_ACTIONS))}",
        )

    # Guard — user must have at least one published community strategy
    has_strategy = (
        db.query(CustomStrategy.id)
        .filter(
            CustomStrategy.user_id == current_user.id,
            CustomStrategy.is_published.is_(True),
            CustomStrategy.is_deleted.is_(False),
        )
        .first()
    )
    if not has_strategy:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You must publish at least one community strategy before creating signals.",
        )

    token = uuid.uuid4().hex
    now = datetime.now(UTC)

    signal = CommunitySignal(
        leader_user_id=current_user.id,
        ticker=body.ticker.upper(),
        action=body.action.lower(),
        allocation_pct=body.allocation_pct,
        rationale=body.rationale,
        strategy_id=body.strategy_id,
        deep_link_token=token,
        expires_at=now + timedelta(hours=SIGNAL_EXPIRY_HOURS),
    )
    db.add(signal)
    db.commit()
    db.refresh(signal)

    logger.info(
        "Signal %s created by user %s for %s %s",
        signal.id,
        current_user.id,
        signal.action,
        signal.ticker,
    )

    return _signal_to_response(signal, db=db)


@router.get(
    "",
    summary="List signals feed",
)
@limiter.limit("30/minute")
async def list_signals(
    request: Request,
    action: str | None = Query(None, description="Filter by action (buy/sell/hold)"),
    leader_id: int | None = Query(None, description="Filter by leader user ID"),
    ticker: str | None = Query(None, description="Filter by ticker symbol"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    limit: int = Query(50, ge=1, le=100, description="Page size"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return active, non-expired signals ordered by newest first."""
    now = datetime.now(UTC)
    query = db.query(CommunitySignal).filter(
        CommunitySignal.is_active.is_(True),
        CommunitySignal.expires_at > now,
    )

    if action:
        query = query.filter(CommunitySignal.action == action.lower())
    if leader_id:
        query = query.filter(CommunitySignal.leader_user_id == leader_id)
    if ticker:
        query = query.filter(CommunitySignal.ticker == ticker.upper())

    total = query.count()
    signals = query.order_by(CommunitySignal.created_at.desc()).offset(offset).limit(limit).all()

    results = []
    for s in signals:
        fc = (
            db.query(sa_func.count(SignalFollow.id)).filter(SignalFollow.signal_id == s.id).scalar()
        )
        results.append(_signal_to_response(s, db=db, follow_count=fc))

    return {"signals": results, "total": total}


@router.get(
    "/my/created",
    summary="List signals I created",
)
@limiter.limit("30/minute")
async def list_my_created_signals(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return signals created by the current user with follow counts."""
    signals = (
        db.query(CommunitySignal)
        .filter(CommunitySignal.leader_user_id == current_user.id)
        .order_by(CommunitySignal.created_at.desc())
        .all()
    )

    results = []
    for s in signals:
        follow_count = (
            db.query(sa_func.count(SignalFollow.id)).filter(SignalFollow.signal_id == s.id).scalar()
        )
        data = _signal_to_response(s, db=db, follow_count=follow_count)
        results.append(data)

    return {"signals": results}


@router.get(
    "/my/followed",
    summary="List signals I followed",
)
@limiter.limit("30/minute")
async def list_my_followed_signals(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the actual signal data for signals the current user has followed."""
    follows = (
        db.query(SignalFollow)
        .filter(SignalFollow.follower_user_id == current_user.id)
        .order_by(SignalFollow.created_at.desc())
        .all()
    )

    signal_ids = [f.signal_id for f in follows]
    if not signal_ids:
        return {"signals": []}

    signals = db.query(CommunitySignal).filter(CommunitySignal.id.in_(signal_ids)).all()

    # Preserve follow order
    signal_map = {s.id: s for s in signals}
    result = [_signal_to_response(signal_map[sid]) for sid in signal_ids if sid in signal_map]

    return {"signals": result}


@router.get(
    "/{token}",
    response_model=SignalResponse,
    summary="Get signal by deep link token",
)
@limiter.limit("30/minute")
async def get_signal_by_token(
    request: Request,
    token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Look up a signal by its deep-link token.

    Returns 410 Gone if the signal has expired.
    """
    signal = db.query(CommunitySignal).filter(CommunitySignal.deep_link_token == token).first()
    if not signal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signal not found",
        )

    now = datetime.now(UTC)
    if signal.expires_at.replace(tzinfo=UTC) < now or not signal.is_active:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="This signal has expired",
        )

    return _signal_to_response(signal)


@router.post(
    "/{signal_id}/follow",
    response_model=SignalFollowResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Follow (act on) a signal",
)
@limiter.limit("20/minute")
async def follow_signal(
    request: Request,
    signal_id: int,
    body: SignalFollowRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Record that the current user acted on a signal."""
    signal = db.query(CommunitySignal).filter(CommunitySignal.id == signal_id).first()
    if not signal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signal not found",
        )

    if signal.leader_user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot follow your own signal",
        )

    follow = SignalFollow(
        signal_id=signal_id,
        follower_user_id=current_user.id,
        shares_traded=body.shares_traded,
        execution_price=body.execution_price,
    )
    db.add(follow)
    db.commit()
    db.refresh(follow)

    logger.info(
        "User %s followed signal %s",
        current_user.id,
        signal_id,
    )

    return follow


@router.get(
    "/{signal_id}/share-links",
    response_model=ShareLinksResponse,
    summary="Generate share links for a signal",
)
@limiter.limit("30/minute")
async def get_share_links(
    request: Request,
    signal_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate WhatsApp, Telegram, and direct share links for a signal."""
    signal = db.query(CommunitySignal).filter(CommunitySignal.id == signal_id).first()
    if not signal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signal not found",
        )

    signal_url = _signal_url(signal.deep_link_token)

    # Build message text
    parts = [f"📊 Trade Signal: {signal.action.upper()} {signal.ticker}"]
    if signal.allocation_pct is not None:
        parts.append(f"Allocation: {signal.allocation_pct}%")
    if signal.rationale:
        parts.append(f"Rationale: {signal.rationale}")
    parts.append(f"Act now → {signal_url}")
    message_text = "\n".join(parts)

    summary = f"{signal.action.upper()} {signal.ticker}"
    if signal.allocation_pct is not None:
        summary += f" ({signal.allocation_pct}%)"

    whatsapp_url = f"https://wa.me/?text={quote(message_text)}"
    telegram_url = f"https://t.me/share/url?url={quote(signal_url)}&text={quote(summary)}"

    return ShareLinksResponse(
        whatsapp_url=whatsapp_url,
        telegram_url=telegram_url,
        signal_url=signal_url,
        message_text=message_text,
    )
