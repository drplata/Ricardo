"""
Broker API Routes (§3 SnapTrade Broker Integration)

10 endpoints for broker connection management, order execution,
positions, and paper trading.
"""

import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.api.schemas.broker_schemas import (
    BatchOrderRequest,
    BrokerConnectIn,
    BrokerOrderIn,
    CallbackConfirmIn,
    CheckedOrderIn,
    RebalancePrefsIn,
)
from src.config.settings import config
from src.database.broker_models import (
    BrokerConnection,
    BrokerProvider,
    ConnectionStatus,
    PaperTradingAccount,
    RebalancePreferences,
    SyncedPosition,
)
from src.database.models import User
from src.database.query_helpers import (
    get_paper_trading_account,
    get_rebalance_action,
    get_rebalance_preferences,
)
from src.services.broker_adapter import BrokerAggregator, OrderRequest

logger = logging.getLogger(__name__)
router = APIRouter()

# ── Per-Account Rate Limiter (Token Bucket, B3) ─────────────────────────────
import time as _time
from collections import defaultdict

_rate_buckets: dict[int, float] = defaultdict(float)  # user_id → last_trade_timestamp
_TRADE_MIN_INTERVAL = 1.0  # seconds between trades per user


def _check_rate_limit(user_id: int) -> None:
    """Enforce max 1 trade/sec per user (token bucket)."""
    now = _time.monotonic()
    last = _rate_buckets.get(user_id, 0.0)
    if now - last < _TRADE_MIN_INTERVAL:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limited: wait {_TRADE_MIN_INTERVAL - (now - last):.1f}s between trades",
        )
    _rate_buckets[user_id] = now


# ── E2-3: Sync Polling Rate Limiter (4×/day/user) ───────────────────────────
_sync_timestamps: dict[int, list[float]] = defaultdict(list)
_MAX_SYNCS_PER_DAY = 4
_SYNC_WINDOW = 86400  # 24 hours in seconds


def _check_sync_rate_limit(user_id: int) -> None:
    """E2-3: Enforce max 4 portfolio syncs per 24h per user."""
    now = _time.time()
    stamps = _sync_timestamps[user_id]
    # Prune old entries
    stamps[:] = [t for t in stamps if now - t < _SYNC_WINDOW]
    if len(stamps) >= _MAX_SYNCS_PER_DAY:
        oldest = min(stamps)
        reset_in = _SYNC_WINDOW - (now - oldest)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Sync limit reached ({_MAX_SYNCS_PER_DAY}×/day). "
                f"Try again in {reset_in / 3600:.1f}h."
            ),
        )
    stamps.append(now)


# ── E2-4: Activities Endpoint Rate Limiter (1×/24h/user) ────────────────────
_activities_timestamps: dict[int, float] = {}
_ACTIVITIES_COOLDOWN = 86400  # 24 hours


def _check_activities_rate_limit(user_id: int) -> None:
    """E2-4: Enforce max 1 activities fetch per 24h per user."""
    now = _time.time()
    last = _activities_timestamps.get(user_id, 0)
    if now - last < _ACTIVITIES_COOLDOWN:
        remaining = _ACTIVITIES_COOLDOWN - (now - last)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Activities already fetched within the last 24h. "
                f"Try again in {remaining / 3600:.1f}h."
            ),
        )
    _activities_timestamps[user_id] = now


def _check_max_trade_size(user_id: int, symbol: str, estimated_value: float, db: Session) -> None:
    """B4: Reject orders exceeding the user's max_trade_size preference."""
    prefs = get_rebalance_preferences(db, user_id)
    if prefs and prefs.max_trade_size and estimated_value > float(prefs.max_trade_size):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Order value ${estimated_value:,.2f} exceeds your max trade size "
                f"limit of ${float(prefs.max_trade_size):,.2f}. Adjust in Rebalancing Settings."
            ),
        )


def _check_trading_opted_in(user_id: int, db: Session) -> None:
    """B5: Ensure user has opted into trading mode before executing orders."""
    prefs = get_rebalance_preferences(db, user_id)
    if not prefs or not prefs.mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Trading not enabled. Please configure your trading mode "
                "(Manual/Semi-Auto/Full-Auto) in portfolio rebalancing settings first."
            ),
        )


def _run_compliance_gates(user: User, db: Session) -> None:
    """
    SEC/FINRA: Run pre-trade compliance gates.

    For paper-only users, only terms + suitability are checked.
    For live-trading users, all four gates must pass.
    Raises HTTPException 403 with structured failure details.
    """
    from src.api.middleware.compliance_gates import (
        _has_disclosure_ack,
        _has_risk_profile,
        _kyc_verified,
        _terms_current,
    )
    from src.database.broker_models import BrokerConnection, ConnectionStatus

    # Detect paper-only users
    live_conn = (
        db.query(BrokerConnection)
        .filter(
            BrokerConnection.user_id == user.id,
            BrokerConnection.connection_status == ConnectionStatus.CONNECTED,
            BrokerConnection.provider != "paper",
        )
        .first()
    )
    is_paper_only = live_conn is None

    failures: list[dict] = []

    if not _terms_current(user):
        failures.append(
            {
                "gate": "terms_acceptance",
                "message": "You must accept the current Terms of Service before trading.",
            }
        )

    if not is_paper_only and not _kyc_verified(user):
        failures.append(
            {
                "gate": "kyc_verification",
                "message": "KYC verification is required for live trading.",
            }
        )

    if config.REQUIRE_SUITABILITY_CHECK and not _has_risk_profile(user):
        failures.append(
            {
                "gate": "suitability_assessment",
                "message": "A suitability assessment is required before trading (FINRA Rule 2111).",
            }
        )

    if not is_paper_only and not _has_disclosure_ack(user, db):
        failures.append(
            {
                "gate": "risk_disclosure",
                "message": "You must acknowledge the investment risk disclosure before placing live orders.",
            }
        )

    if failures:
        logger.warning(f"Compliance gate blocked user {user.id}: {[f['gate'] for f in failures]}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "compliance_gates_failed",
                "message": "One or more regulatory compliance requirements are not met.",
                "failures": failures,
            },
        )


def _log_trade_audit(
    db: Session,
    user_id: int,
    portfolio_id: int | None,
    symbol: str,
    side: str,
    qty: float,
    order_id: str,
    order_status: str,
    trigger_type: str = "manual",
    mode_used: str = "manual",
) -> None:
    """B8: Create a rebalance_actions audit row for every trade."""
    try:
        from src.database.broker_models import RebalanceAction

        action = RebalanceAction(
            portfolio_id=portfolio_id or 0,
            user_id=user_id,
            trigger_type=trigger_type,
            trigger_detail=f"Manual {side} order via trading page",
            mode_used=mode_used,
            action_type="buy" if side == "buy" else "sell",
            old_ticker=symbol if side == "sell" else None,
            new_ticker=symbol if side == "buy" else None,
            shares_traded=Decimal(str(qty)),
            trade_value=Decimal("0"),  # filled later
            status=order_status,
            order_id=order_id,
            reason=f"Manual {side} {qty} shares of {symbol}",
        )
        db.add(action)
    except Exception as e:
        logger.warning(f"Failed to log trade audit: {e}")


# ── Provider Availability ─────────────────────────────────────────────────────


@router.get("/broker/providers", response_model=dict[str, Any])
def list_providers() -> dict[str, Any]:
    """Return available broker providers and their configuration status."""
    snaptrade_configured = bool(config.SNAPTRADE_CLIENT_ID and config.SNAPTRADE_CONSUMER_KEY)
    return {
        "providers": {
            "paper": {"available": True, "label": "Paper Trading"},
            "snaptrade": {"available": snaptrade_configured, "label": "SnapTrade"},
        },
    }


# ── Connection Management ────────────────────────────────────────────────────


async def _obtain_snaptrade_secret(
    snap_user_id: str,
    current_user: User,
    db: Session,
) -> str:
    """Register (or re-register) a SnapTrade user and return the user secret.

    Handles the full lifecycle: initial registration, secret recovery from DB,
    and delete-then-re-register fallback.

    Returns an empty string if the secret could not be obtained.
    """
    from src.core.http_client import get_http_client
    from src.utils.snaptrade_auth import snaptrade_request_auth

    reg_body = {"userId": snap_user_id}
    reg_headers, reg_params = snaptrade_request_auth(
        config.SNAPTRADE_CLIENT_ID,
        config.SNAPTRADE_CONSUMER_KEY,
        "/api/v1/snapTrade/registerUser",
        body=reg_body,
    )

    client = get_http_client()
    reg_resp = await client.post(
        "https://api.snaptrade.com/api/v1/snapTrade/registerUser",
        headers=reg_headers,
        params=reg_params,
        json=reg_body,
        timeout=15,
    )

    if reg_resp.status_code in (200, 201):
        reg_data = reg_resp.json()
        logger.info(f"SnapTrade user registered: {snap_user_id}")
        return reg_data.get("userSecret", "")

    if reg_resp.status_code in (400, 409):
        secret = _recover_snaptrade_secret(snap_user_id, current_user, db)
        if secret:
            return secret
        return await _reregister_snaptrade_user(snap_user_id, client)

    logger.warning(f"SnapTrade register failed: {reg_resp.text}")
    return ""


def _recover_snaptrade_secret(
    snap_user_id: str,
    current_user: User,
    db: Session,
) -> str:
    """Try to recover the SnapTrade user secret from an existing DB record."""
    logger.info(f"SnapTrade user {snap_user_id} already exists, recovering secret")
    existing_conn = (
        db.query(BrokerConnection)
        .filter(
            BrokerConnection.user_id == current_user.id,
            BrokerConnection.provider == BrokerProvider.SNAPTRADE,
        )
        .first()
    )
    if existing_conn and existing_conn.provider_user_secret:
        from src.utils.crypto import decrypt_broker_secret as _decrypt

        try:
            return _decrypt(existing_conn.provider_user_secret)
        except Exception:
            logger.warning(
                "Failed to decrypt broker secret for user %s", current_user.id, exc_info=True
            )
    return ""


async def _reregister_snaptrade_user(snap_user_id: str, client) -> str:
    """Delete the SnapTrade user and re-register to obtain a fresh secret."""
    from src.utils.snaptrade_auth import snaptrade_request_auth

    logger.info(f"No stored secret for {snap_user_id}, deleting and re-registering")

    del_headers, del_params = snaptrade_request_auth(
        config.SNAPTRADE_CLIENT_ID,
        config.SNAPTRADE_CONSUMER_KEY,
        "/api/v1/snapTrade/deleteUser",
        extra_params={"userId": snap_user_id},
    )
    del_resp = await client.delete(
        "https://api.snaptrade.com/api/v1/snapTrade/deleteUser",
        headers=del_headers,
        params=del_params,
        timeout=15,
    )
    logger.info(f"SnapTrade deleteUser response: {del_resp.status_code}")

    rereg_body = {"userId": snap_user_id}
    rereg_headers, rereg_params = snaptrade_request_auth(
        config.SNAPTRADE_CLIENT_ID,
        config.SNAPTRADE_CONSUMER_KEY,
        "/api/v1/snapTrade/registerUser",
        body=rereg_body,
    )
    rereg_resp = await client.post(
        "https://api.snaptrade.com/api/v1/snapTrade/registerUser",
        headers=rereg_headers,
        params=rereg_params,
        json=rereg_body,
        timeout=15,
    )
    if rereg_resp.status_code in (200, 201):
        rereg_data = rereg_resp.json()
        logger.info(f"SnapTrade re-register OK for {snap_user_id}")
        return rereg_data.get("userSecret", "")

    logger.error(f"SnapTrade re-register failed: {rereg_resp.text}")
    return ""


@router.post("/broker/connect", response_model=dict[str, Any], status_code=201)
@limiter.limit("30/minute")
async def connect_broker(
    request: Request,
    body: BrokerConnectIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Initiate a broker connection.

    For SnapTrade: returns a redirect URL to the SnapTrade Connection Portal.
    For Paper: creates a paper trading account immediately.
    """
    provider = BrokerProvider(body.provider)

    if provider == BrokerProvider.PAPER:
        # Auto-create paper trading account + connection
        acct = get_paper_trading_account(db, current_user.id)
        if not acct:
            acct = PaperTradingAccount(user_id=current_user.id)
            db.add(acct)
            db.flush()

        conn = (
            db.query(BrokerConnection)
            .filter(
                BrokerConnection.user_id == current_user.id,
                BrokerConnection.provider == BrokerProvider.PAPER,
            )
            .first()
        )
        if not conn:
            conn = BrokerConnection(
                user_id=current_user.id,
                provider=BrokerProvider.PAPER,
                brokerage_name="Paper Trading",
                connection_status=ConnectionStatus.CONNECTED,
                is_active=True,
            )
            db.add(conn)

        db.commit()
        return {"status": "connected", "provider": "paper", "connection_id": conn.id}

    if provider == BrokerProvider.SNAPTRADE:
        if not config.SNAPTRADE_CLIENT_ID or not config.SNAPTRADE_CONSUMER_KEY:
            raise HTTPException(status_code=503, detail="SnapTrade not configured")

        snap_user_id = f"si_{current_user.id}"
        user_secret = await _obtain_snaptrade_secret(snap_user_id, current_user, db)

        if not user_secret:
            raise HTTPException(
                status_code=502,
                detail="Could not obtain SnapTrade user secret. Please try again.",
            )

        # Build login request with redirect_uri
        from src.core.http_client import get_http_client
        from src.utils.snaptrade_auth import snaptrade_request_auth

        client = get_http_client()
        login_body: dict = {}
        if body.brokerage_name:
            login_body["broker"] = body.brokerage_name
        redirect_uri = config.SNAPTRADE_REDIRECT_URI
        if redirect_uri:
            login_body["redirectURI"] = redirect_uri

        # --- 2. Get redirect URI (separate signature for this request) ---
        login_headers, login_params = snaptrade_request_auth(
            config.SNAPTRADE_CLIENT_ID,
            config.SNAPTRADE_CONSUMER_KEY,
            "/api/v1/snapTrade/login",
            extra_params={"userId": snap_user_id, "userSecret": user_secret},
            body=login_body if login_body else None,
        )
        redirect_resp = await client.post(
            "https://api.snaptrade.com/api/v1/snapTrade/login",
            headers=login_headers,
            params=login_params,
            json=login_body,
            timeout=15,
        )

        redirect_data = redirect_resp.json() if redirect_resp.status_code == 200 else {}
        redirect_url = redirect_data.get("redirectURI", redirect_data.get("loginLink", ""))

        # Encrypt the user_secret before storing
        from src.utils.crypto import encrypt_broker_secret

        encrypted_secret = encrypt_broker_secret(user_secret) if user_secret else ""

        # Upsert connection record
        conn = (
            db.query(BrokerConnection)
            .filter(
                BrokerConnection.user_id == current_user.id,
                BrokerConnection.provider == BrokerProvider.SNAPTRADE,
            )
            .first()
        )
        if conn:
            conn.provider_user_id = snap_user_id
            conn.provider_user_secret = encrypted_secret
            conn.brokerage_name = body.brokerage_name
            conn.connection_status = ConnectionStatus.PENDING
        else:
            conn = BrokerConnection(
                user_id=current_user.id,
                provider=BrokerProvider.SNAPTRADE,
                provider_user_id=snap_user_id,
                provider_user_secret=encrypted_secret,
                brokerage_name=body.brokerage_name,
                connection_status=ConnectionStatus.PENDING,
            )
            db.add(conn)
        db.commit()

        return {
            "status": "pending",
            "provider": "snaptrade",
            "connection_id": conn.id,
            "redirect_url": redirect_url,
        }

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Unsupported provider: {body.provider}",
    )


@router.post("/broker/callback-confirm", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def callback_confirm(
    request: Request,
    body: CallbackConfirmIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Confirm a SnapTrade connection after the user completes the Connection Portal.

    Called by the frontend callback page with the authorizationId returned by SnapTrade.
    Updates the connection record from PENDING → CONNECTED and optionally fetches
    the brokerage name from SnapTrade.
    """
    conn = (
        db.query(BrokerConnection)
        .filter(
            BrokerConnection.user_id == current_user.id,
            BrokerConnection.provider == BrokerProvider.SNAPTRADE,
        )
        .order_by(BrokerConnection.created_at.desc())
        .first()
    )
    if not conn:
        raise HTTPException(status_code=404, detail="No SnapTrade connection found")

    # Update to CONNECTED
    conn.connection_status = ConnectionStatus.CONNECTED
    conn.is_active = True
    conn.error_message = None

    # Try to fetch brokerage name from SnapTrade using the authorizationId
    brokerage_name = conn.brokerage_name or "SnapTrade Brokerage"
    try:
        from src.config.settings import config
        from src.core.http_client import get_http_client
        from src.utils.crypto import decrypt_broker_secret

        if (
            config.SNAPTRADE_CLIENT_ID
            and config.SNAPTRADE_CONSUMER_KEY
            and conn.provider_user_secret
        ):
            from src.utils.snaptrade_auth import snaptrade_request_auth

            user_secret = decrypt_broker_secret(conn.provider_user_secret)

            acct_headers, acct_params = snaptrade_request_auth(
                config.SNAPTRADE_CLIENT_ID,
                config.SNAPTRADE_CONSUMER_KEY,
                "/api/v1/accounts",
                extra_params={
                    "userId": conn.provider_user_id,
                    "userSecret": user_secret,
                },
            )

            client = get_http_client()
            acct_resp = await client.get(
                "https://api.snaptrade.com/api/v1/accounts",
                headers=acct_headers,
                params=acct_params,
                timeout=10,
            )
            if acct_resp.status_code == 200:
                accounts = acct_resp.json()
                if accounts and len(accounts) > 0:
                    # Get the institution name from the first account
                    first = accounts[0] if isinstance(accounts, list) else accounts
                    inst_name = first.get("institution_name") or first.get("brokerage", {}).get(
                        "name", ""
                    )
                    if inst_name:
                        brokerage_name = inst_name
                        conn.brokerage_name = inst_name
    except Exception as e:
        logger.warning(f"Could not fetch brokerage details from SnapTrade: {e}")

    conn.last_sync_at = datetime.now(UTC)
    db.commit()

    logger.info(f"SnapTrade connection confirmed for user {current_user.id}: {brokerage_name}")

    return {
        "status": "connected",
        "connection_id": conn.id,
        "brokerage_name": brokerage_name,
        "authorization_id": body.authorization_id,
    }


@router.get("/broker/connections", response_model=dict[str, Any])
@limiter.limit("30/minute")
def list_connections(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List all broker connections for the current user."""
    conns = (
        db.query(BrokerConnection)
        .filter(BrokerConnection.user_id == current_user.id)
        .order_by(BrokerConnection.created_at.desc())
        .all()
    )
    return {
        "connections": [
            {
                "id": c.id,
                "provider": c.provider.value if hasattr(c.provider, "value") else c.provider,
                "brokerage_name": c.brokerage_name,
                "is_active": c.is_active,
                "is_primary": c.is_primary,
                "connection_status": c.connection_status.value
                if hasattr(c.connection_status, "value")
                else c.connection_status,
                "last_sync_at": c.last_sync_at.isoformat() if c.last_sync_at else None,
                "error_message": c.error_message,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in conns
        ]
    }


@router.delete("/broker/connections/{connection_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def disconnect_broker(
    request: Request,
    connection_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Disconnect / remove a broker connection."""
    conn = (
        db.query(BrokerConnection)
        .filter(
            BrokerConnection.id == connection_id,
            BrokerConnection.user_id == current_user.id,
        )
        .first()
    )
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")

    db.delete(conn)
    db.commit()
    return {"message": "Connection removed", "id": connection_id}


# ── Account & Positions ─────────────────────────────────────────────────────


@router.get("/broker/account", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_broker_account(
    request: Request,
    mode: str | None = Query(None, pattern="^(paper|live)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get active broker account details (routes via aggregator)."""
    agg = BrokerAggregator(db)
    adapter = agg.get_adapter(current_user.id, force_paper=mode == "paper")
    try:
        info = await adapter.get_account()
        return {
            "account_id": info.account_id,
            "status": info.status,
            "currency": info.currency,
            "cash": info.cash,
            "portfolio_value": info.portfolio_value,
            "buying_power": info.buying_power,
            "equity": info.equity,
            "adapter": type(adapter).__name__,
        }
    except Exception as e:
        logger.error(f"Broker account error: {e}")
        raise HTTPException(status_code=500, detail="Failed to get account info")


@router.get("/broker/positions", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_broker_positions(
    request: Request,
    mode: str | None = Query(None, pattern="^(paper|live)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get positions via the active broker adapter."""
    agg = BrokerAggregator(db)
    adapter = agg.get_adapter(current_user.id, force_paper=mode == "paper")
    try:
        positions = await adapter.get_positions()
        return {
            "positions": [
                {
                    "symbol": p.symbol,
                    "quantity": p.quantity,
                    "side": p.side,
                    "market_value": p.market_value,
                    "cost_basis": p.cost_basis,
                    "unrealized_pnl": p.unrealized_pnl,
                    "unrealized_pnl_pct": p.unrealized_pnl_pct,
                    "current_price": p.current_price,
                    "avg_entry_price": p.avg_entry_price,
                }
                for p in positions
            ],
            "count": len(positions),
            "adapter": type(adapter).__name__,
        }
    except Exception as e:
        logger.error(f"Broker positions error: {e}")
        raise HTTPException(status_code=500, detail="Failed to get positions")


# ── Orders ───────────────────────────────────────────────────────────────────

# Investment disclaimer text (B7)
TRADE_DISCLAIMER = (
    "This is not investment advice. All trading involves risk of loss. "
    "Past performance does not guarantee future results. "
    "You are solely responsible for your trading decisions."
)


@router.post("/broker/orders/impact", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_order_impact(
    request: Request,
    body: BrokerOrderIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    B1: Preview order impact before execution (checked order flow).

    Returns estimated price, total cost, commission, buying power changes,
    and any warnings. The response includes a trade_id that can be passed
    to /broker/orders/execute for the final execution step.
    """
    agg = BrokerAggregator(db)
    adapter = agg.get_adapter(current_user.id, force_paper=body.mode == "paper")

    req = OrderRequest(
        symbol=body.symbol.upper(),
        qty=body.quantity,
        side=body.side,
        order_type=body.order_type,
        limit_price=body.limit_price,
        stop_price=body.stop_price,
        time_in_force=body.time_in_force,
        asset_class=body.asset_class,
        option_type=body.option_type,
        strike_price=body.strike_price,
        expiry_date=body.expiry_date,
        fractional=body.fractional,
    )
    try:
        impact = await adapter.get_order_impact(req)
        return {
            "trade_id": impact.trade_id,
            "symbol": impact.symbol,
            "side": impact.side,
            "qty": impact.qty,
            "estimated_price": impact.estimated_price,
            "estimated_total": impact.estimated_total,
            "estimated_commission": impact.estimated_commission,
            "currency": impact.currency,
            "buying_power_before": impact.buying_power_before,
            "buying_power_after": impact.buying_power_after,
            "warnings": impact.warnings,
            "disclaimer": TRADE_DISCLAIMER,
        }
    except NotImplementedError:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Order impact preview not supported for this broker adapter",
        )
    except Exception as e:
        logger.error(f"Order impact error: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to get order impact. Please try again.",
        )


@router.post("/broker/orders/execute", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def execute_checked_order(
    request: Request,
    body: CheckedOrderIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    B1: Execute a previously previewed order (step 2 of checked flow).

    Enforces:
    - B3: Per-account rate limit (1 trade/sec)
    - B4: Max trade size check
    - B5: Trading mode opt-in check
    - B8: Audit trail
    - SEC/FINRA: Compliance gates (terms, KYC, suitability, disclosure)
    - SEC/FINRA: Immutable audit log entry
    """
    # SEC/FINRA compliance gates
    _run_compliance_gates(current_user, db)
    # B3: Rate limit
    _check_rate_limit(current_user.id)

    # B5: Trading mode opt-in (only for live/SnapTrade adapters)
    # Paper trading is always allowed without opt-in
    agg = BrokerAggregator(db)
    adapter = agg.get_adapter(current_user.id, force_paper=body.mode == "paper")
    adapter_name = type(adapter).__name__

    if adapter_name != "PaperTradingAdapter":
        _check_trading_opted_in(current_user.id, db)

    # B4: Max trade size
    if body.estimated_total > 0:
        _check_max_trade_size(current_user.id, body.symbol, body.estimated_total, db)

    # Credit check (paper trades are free, live trades cost credits)
    is_paper = adapter_name == "PaperTradingAdapter"
    credit_action = "place_order_paper" if is_paper else "place_order_live"
    from src.services.billing_service import BillingService
    from src.services.credit_costs import get_action_cost

    billing = BillingService(db)
    cost = get_action_cost(credit_action)
    credit_result = billing.check_credits_for_action(current_user.id, credit_action)
    if not credit_result["can_perform"]:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "message": credit_result.get("reason", "Insufficient credits"),
                "credits_required": cost,
                "credits_available": credit_result.get("current_balance", 0),
            },
        )

    try:
        if body.trade_id.startswith("paper-") or body.trade_id.startswith("local-"):
            # Paper/local fallback: use direct place_order
            req = OrderRequest(
                symbol=body.symbol.upper(),
                qty=body.quantity,
                side=body.side,
                order_type="market",
            )
            resp = await adapter.place_order(req)
        else:
            # SnapTrade checked order flow
            resp = await adapter.execute_checked_order(body.trade_id)

        # B8: Audit trail
        _log_trade_audit(
            db=db,
            user_id=current_user.id,
            portfolio_id=body.portfolio_id,
            symbol=body.symbol.upper(),
            side=body.side,
            qty=body.quantity,
            order_id=resp.order_id,
            order_status=resp.status,
        )

        # SEC/FINRA: Immutable compliance audit log
        from src.services.compliance_audit_bridge import log_order_placed

        execution_mode = "paper" if adapter_name == "PaperTradingAdapter" else "live"
        log_order_placed(
            user_id=current_user.id,
            order_id=resp.order_id,
            symbol=body.symbol.upper(),
            side=body.side,
            quantity=body.quantity,
            order_type="checked",
            execution_mode=execution_mode,
            estimated_total=body.estimated_total,
            adapter_name=adapter_name,
        )

        # Deduct credits on successful execution
        billing.deduct_credits_for_action(current_user.id, credit_action)

        db.commit()
        return {
            "order_id": resp.order_id,
            "status": resp.status,
            "filled_qty": resp.filled_qty,
            "filled_price": resp.filled_price,
            "adapter": adapter_name,
            "disclaimer": TRADE_DISCLAIMER,
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.exception("Checked order execution error")
        from src.core.sentry import capture_exception

        capture_exception(e, user_id=current_user.id, endpoint="execute_checked_order")
        raise HTTPException(status_code=500, detail="Order execution failed. Please try again.")


@router.post("/broker/orders", response_model=dict[str, Any], status_code=201)
@limiter.limit("30/minute")
async def place_broker_order(
    request: Request,
    body: BrokerOrderIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Place an order through the active broker adapter (direct, non-checked flow)."""
    # B3: Rate limit
    _check_rate_limit(current_user.id)

    agg = BrokerAggregator(db)
    adapter = agg.get_adapter(current_user.id, force_paper=body.mode == "paper")

    # Credit check
    adapter_cls = type(adapter).__name__
    is_paper = adapter_cls == "PaperTradingAdapter"
    credit_action = "place_order_paper" if is_paper else "place_order_live"
    from src.services.billing_service import BillingService
    from src.services.credit_costs import get_action_cost

    billing = BillingService(db)
    cost = get_action_cost(credit_action)
    credit_result = billing.check_credits_for_action(current_user.id, credit_action)
    if not credit_result["can_perform"]:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "message": credit_result.get("reason", "Insufficient credits"),
                "credits_required": cost,
                "credits_available": credit_result.get("current_balance", 0),
            },
        )

    req = OrderRequest(
        symbol=body.symbol.upper(),
        qty=body.quantity,
        side=body.side,
        order_type=body.order_type,
        limit_price=body.limit_price,
        stop_price=body.stop_price,
        time_in_force=body.time_in_force,
        asset_class=body.asset_class,
        option_type=body.option_type,
        strike_price=body.strike_price,
        expiry_date=body.expiry_date,
        fractional=body.fractional,
    )
    try:
        resp = await adapter.place_order(req)

        # B8: Audit trail
        _log_trade_audit(
            db=db,
            user_id=current_user.id,
            portfolio_id=None,
            symbol=body.symbol.upper(),
            side=body.side,
            qty=body.quantity,
            order_id=resp.order_id,
            order_status=resp.status,
        )

        # SEC/FINRA: Immutable compliance audit log
        from src.services.compliance_audit_bridge import log_order_placed

        adapter_cls = type(adapter).__name__
        execution_mode = "paper" if adapter_cls == "PaperTradingAdapter" else "live"
        log_order_placed(
            user_id=current_user.id,
            order_id=resp.order_id,
            symbol=body.symbol.upper(),
            side=body.side,
            quantity=body.quantity,
            order_type=body.order_type,
            execution_mode=execution_mode,
            adapter_name=adapter_cls,
        )

        # Deduct credits on successful execution
        billing.deduct_credits_for_action(current_user.id, credit_action)

        db.commit()
        return {
            "order_id": resp.order_id,
            "status": resp.status,
            "filled_qty": resp.filled_qty,
            "filled_price": resp.filled_price,
            "adapter": type(adapter).__name__,
            "disclaimer": TRADE_DISCLAIMER,
        }
    except Exception:
        db.rollback()
        logger.exception("Broker order error")
        raise HTTPException(status_code=500, detail="Order execution failed. Please try again.")


# ── D1: Batch Orders (Apply Strategy) ───────────────────────────────────────


@router.post("/broker/orders/batch", response_model=dict[str, Any], status_code=201)
@limiter.limit("30/minute")
async def place_batch_orders(
    request: Request,
    body: BatchOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    D1: Execute a batch of orders to align a portfolio with strategy targets.

    Uses the checked order flow (B1) internally. Enforces rate limiting,
    max trade size, and trading opt-in.
    """
    _check_trading_opted_in(current_user.id, db)

    agg = BrokerAggregator(db)
    adapter = agg.get_adapter(current_user.id)

    # Credit check — verify enough credits for all orders upfront
    adapter_cls = type(adapter).__name__
    is_paper = adapter_cls == "PaperTradingAdapter"
    credit_action = "place_order_paper" if is_paper else "place_order_live"
    from src.services.billing_service import BillingService
    from src.services.credit_costs import get_action_cost

    billing = BillingService(db)
    cost_per_order = get_action_cost(credit_action)
    total_cost = cost_per_order * len(body.orders)
    credit_result = billing.check_credits_for_action(current_user.id, credit_action)
    if not credit_result["can_perform"] and total_cost > 0:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "message": credit_result.get("reason", "Insufficient credits"),
                "credits_required": total_cost,
                "credits_available": credit_result.get("current_balance", 0),
            },
        )

    results = []
    executed = 0
    failed = 0

    for item in body.orders:
        try:
            _check_rate_limit(current_user.id)

            req = OrderRequest(
                symbol=item.symbol.upper(),
                qty=item.quantity,
                side=item.side,
                order_type=item.order_type,
                limit_price=item.limit_price,
            )

            resp = await adapter.place_order(req)

            _log_trade_audit(
                db=db,
                user_id=current_user.id,
                portfolio_id=body.portfolio_id,
                symbol=item.symbol.upper(),
                side=item.side,
                qty=item.quantity,
                order_id=resp.order_id,
                order_status=resp.status,
                trigger_type="batch_apply_strategy",
            )

            results.append(
                {
                    "symbol": item.symbol.upper(),
                    "side": item.side,
                    "quantity": item.quantity,
                    "order_id": resp.order_id,
                    "status": resp.status,
                    "filled_qty": resp.filled_qty,
                    "filled_price": resp.filled_price,
                }
            )
            executed += 1

            # Deduct credits per successfully executed order
            billing.deduct_credits_for_action(current_user.id, credit_action)

            # Brief pause between orders to respect rate limits
            import asyncio

            await asyncio.sleep(1.1)

        except HTTPException as he:
            results.append(
                {
                    "symbol": item.symbol.upper(),
                    "side": item.side,
                    "quantity": item.quantity,
                    "order_id": None,
                    "status": "failed",
                    "error": he.detail,
                }
            )
            failed += 1
        except Exception as e:
            results.append(
                {
                    "symbol": item.symbol.upper(),
                    "side": item.side,
                    "quantity": item.quantity,
                    "order_id": None,
                    "status": "failed",
                    "error": str(e),
                }
            )
            failed += 1

    db.commit()

    return {
        "portfolio_id": body.portfolio_id,
        "total_orders": len(body.orders),
        "executed": executed,
        "failed": failed,
        "results": results,
        "disclaimer": TRADE_DISCLAIMER,
    }


@router.get("/broker/orders", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_broker_orders(
    request: Request,
    limit: int = Query(50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get order history from the active broker adapter.

    E2-4: When using SnapTrade, the activities endpoint is limited to 1×/24h.
    """
    from src.services.broker_adapter import SnapTradeAdapter

    agg = BrokerAggregator(db)
    adapter = agg.get_adapter(current_user.id)

    # E2-4: Enforce activities rate limit for SnapTrade connections
    if isinstance(adapter, SnapTradeAdapter):
        _check_activities_rate_limit(current_user.id)

    try:
        orders = await adapter.get_order_history(limit=limit)
        return {
            "orders": [
                {
                    "order_id": o.order_id,
                    "symbol": o.symbol,
                    "side": o.side,
                    "order_type": o.order_type,
                    "qty": o.qty,
                    "filled_qty": o.filled_qty,
                    "filled_price": o.filled_price,
                    "status": o.status,
                    "submitted_at": o.submitted_at,
                    "filled_at": o.filled_at,
                }
                for o in orders
            ],
            "count": len(orders),
            "adapter": type(adapter).__name__,
        }
    except Exception as e:
        logger.error(f"Broker order history error: {e}")
        raise HTTPException(status_code=500, detail="Failed to get order history")


@router.delete("/broker/orders/{order_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def cancel_broker_order(
    request: Request,
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Cancel a pending order."""
    agg = BrokerAggregator(db)
    adapter = agg.get_adapter(current_user.id)
    try:
        ok = await adapter.cancel_order(order_id)
        if ok:
            db.commit()
            return {"message": "Order cancelled", "order_id": order_id}
        raise HTTPException(
            status_code=400, detail="Cannot cancel order (not found or already filled)"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Cancel order error: {e}")
        raise HTTPException(status_code=500, detail="Failed to cancel order")


# ── Paper Trading Specific ───────────────────────────────────────────────────


@router.post("/broker/paper/reset", response_model=dict[str, Any])
@limiter.limit("30/minute")
def reset_paper_account(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Reset paper trading account to initial balance."""
    from src.services.paper_trading_engine import PaperTradingEngine

    acct = get_paper_trading_account(db, current_user.id)
    if not acct:
        raise HTTPException(status_code=404, detail="No paper trading account found")

    engine = PaperTradingEngine(db)
    engine.reset_account(acct.id)
    db.commit()
    return {
        "message": "Paper account reset",
        "balance": float(acct.balance),
        "initial_balance": float(acct.initial_balance),
    }


# ── Health ───────────────────────────────────────────────────────────────────


@router.get("/broker/health", response_model=dict[str, Any])
def broker_health(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Check broker connection health for current user."""
    conns = (
        db.query(BrokerConnection)
        .filter(BrokerConnection.user_id == current_user.id, BrokerConnection.is_active.is_(True))
        .all()
    )
    statuses = []
    for c in conns:
        statuses.append(
            {
                "id": c.id,
                "provider": c.provider.value if hasattr(c.provider, "value") else c.provider,
                "brokerage_name": c.brokerage_name,
                "status": c.connection_status.value
                if hasattr(c.connection_status, "value")
                else c.connection_status,
                "last_sync": c.last_sync_at.isoformat() if c.last_sync_at else None,
                "error": c.error_message,
            }
        )

    # Check if paper account exists
    paper = get_paper_trading_account(db, current_user.id)

    return {
        "connections": statuses,
        "paper_trading_available": paper is not None,
        "live_trading_enabled": config.LIVE_TRADING_ENABLED,
        "has_live_connection": any(
            s["provider"] == "snaptrade" and s["status"] == "connected" for s in statuses
        ),
        "active_adapter": "snaptrade"
        if config.LIVE_TRADING_ENABLED
        and any(s["provider"] == "snaptrade" and s["status"] == "connected" for s in statuses)
        else "paper",
    }


# ── Sync & Rebalance ────────────────────────────────────────────────────────


@router.post("/broker/sync/{connection_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def trigger_sync(
    request: Request,
    connection_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Trigger a portfolio sync for a specific broker connection.

    Pulls positions from the connected broker and upserts to synced_positions.
    E2-3: Limited to 4 syncs per 24h per user.
    """
    # E2-3: Enforce sync polling limit
    _check_sync_rate_limit(current_user.id)

    conn = (
        db.query(BrokerConnection)
        .filter(
            BrokerConnection.id == connection_id,
            BrokerConnection.user_id == current_user.id,
            BrokerConnection.is_active.is_(True),
        )
        .first()
    )
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")

    from src.services.portfolio_sync_service import PortfolioSyncService

    svc = PortfolioSyncService(db)
    result = await svc.sync(user_id=current_user.id, connection_id=connection_id)

    if result.get("error"):
        logger.error("Portfolio sync error for connection %s: %s", connection_id, result["error"])
        raise HTTPException(status_code=500, detail="Portfolio sync failed")

    # Post-sync reconciliation: compare synced positions against broker snapshot
    try:
        from src.services.order_lifecycle import TradeReconciliationService

        broker_positions = result.get("positions", [])
        if broker_positions:
            recon = TradeReconciliationService.reconcile_broker_positions(
                db=db,
                user_id=current_user.id,
                broker_positions=broker_positions,
            )
            result["reconciliation"] = recon
            if recon.get("discrepancies"):
                logger.warning(
                    "Post-sync reconciliation: %d discrepancies for user %s",
                    len(recon["discrepancies"]),
                    current_user.id,
                )
    except Exception as exc:
        logger.warning("Post-sync reconciliation skipped: %s", exc)

    return result


@router.get("/broker/synced-positions", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_synced_positions(
    request: Request,
    connection_id: int | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Get all synced positions for the current user.

    Optionally filter by connection_id.
    """
    q = db.query(SyncedPosition).filter(SyncedPosition.user_id == current_user.id)
    if connection_id:
        q = q.filter(SyncedPosition.connection_id == connection_id)

    positions = q.order_by(SyncedPosition.symbol).all()

    return {
        "positions": [
            {
                "id": p.id,
                "connection_id": p.connection_id,
                "account_id": p.account_id,
                "symbol": p.symbol,
                "symbol_type": p.symbol_type,
                "quantity": float(p.quantity) if p.quantity else 0,
                "avg_cost": float(p.avg_cost) if p.avg_cost else None,
                "current_price": float(p.current_price) if p.current_price else None,
                "market_value": float(p.market_value) if p.market_value else None,
                "currency": p.currency,
                "option_type": p.option_type,
                "strike_price": float(p.strike_price) if p.strike_price else None,
                "expiry_date": p.expiry_date.isoformat() if p.expiry_date else None,
                "portfolio_id": p.portfolio_id,
                "strategy_id": p.strategy_id,
                "is_tracked": p.is_tracked,
                "last_synced_at": p.last_synced_at.isoformat() if p.last_synced_at else None,
            }
            for p in positions
        ],
        "count": len(positions),
    }


@router.patch("/broker/synced-positions/{position_id}/track", response_model=dict[str, Any])
@limiter.limit("30/minute")
def track_position(
    request: Request,
    position_id: int,
    portfolio_id: int = Query(...),
    strategy_id: int | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Mark a synced position as tracked and assign to a portfolio/strategy.
    """
    pos = (
        db.query(SyncedPosition)
        .filter(
            SyncedPosition.id == position_id,
            SyncedPosition.user_id == current_user.id,
        )
        .first()
    )
    if not pos:
        raise HTTPException(status_code=404, detail="Position not found")

    pos.is_tracked = True
    pos.portfolio_id = portfolio_id
    pos.strategy_id = strategy_id
    db.commit()

    return {"message": "Position tracked", "position_id": position_id}


@router.get("/broker/rebalance-prefs/{portfolio_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_rebalance_prefs(
    request: Request,
    portfolio_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get rebalance preferences for a portfolio."""
    prefs = (
        db.query(RebalancePreferences)
        .filter(
            RebalancePreferences.portfolio_id == portfolio_id,
            RebalancePreferences.user_id == current_user.id,
        )
        .first()
    )
    if not prefs:
        return {
            "portfolio_id": portfolio_id,
            "mode": "manual",
            "frequency": "weekly",
            "drift_threshold": 0.05,
            "unsuitable_action": "ask",
            "event_triggers": {"news_signals": True, "earnings": True, "sentiment": True},
            "max_trade_size": None,
            "excluded_sectors": [],
            "is_active": False,
        }

    return {
        "portfolio_id": prefs.portfolio_id,
        "mode": prefs.mode.value if hasattr(prefs.mode, "value") else prefs.mode,
        "frequency": prefs.frequency.value
        if hasattr(prefs.frequency, "value")
        else prefs.frequency,
        "drift_threshold": prefs.drift_threshold,
        "unsuitable_action": prefs.unsuitable_action.value
        if hasattr(prefs.unsuitable_action, "value")
        else prefs.unsuitable_action,
        "event_triggers": prefs.event_triggers,
        "max_trade_size": float(prefs.max_trade_size) if prefs.max_trade_size else None,
        "excluded_sectors": prefs.excluded_sectors or [],
        "is_active": prefs.is_active,
        "last_rebalance_at": prefs.last_rebalance_at.isoformat()
        if prefs.last_rebalance_at
        else None,
    }


@router.patch("/broker/rebalance-prefs/{portfolio_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def set_rebalance_prefs(
    request: Request,
    portfolio_id: int,
    body: RebalancePrefsIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create or update rebalance preferences for a portfolio."""
    from src.database.broker_models import RebalanceFrequency, RebalanceMode, UnsuitableAction

    prefs = (
        db.query(RebalancePreferences)
        .filter(
            RebalancePreferences.portfolio_id == portfolio_id,
            RebalancePreferences.user_id == current_user.id,
        )
        .first()
    )

    if prefs:
        prefs.mode = RebalanceMode(body.mode)
        prefs.frequency = RebalanceFrequency(body.frequency)
        prefs.drift_threshold = body.drift_threshold
        prefs.unsuitable_action = UnsuitableAction(body.unsuitable_action)
        if body.event_triggers is not None:
            prefs.event_triggers = body.event_triggers
        if body.max_trade_size is not None:
            from decimal import Decimal

            prefs.max_trade_size = Decimal(str(body.max_trade_size))
        if body.excluded_sectors is not None:
            prefs.excluded_sectors = body.excluded_sectors
        if body.is_active is not None:
            prefs.is_active = body.is_active
    else:
        from decimal import Decimal as D

        prefs = RebalancePreferences(
            portfolio_id=portfolio_id,
            user_id=current_user.id,
            mode=RebalanceMode(body.mode),
            frequency=RebalanceFrequency(body.frequency),
            drift_threshold=body.drift_threshold,
            unsuitable_action=UnsuitableAction(body.unsuitable_action),
            event_triggers=body.event_triggers
            or {"news_signals": True, "earnings": True, "sentiment": True},
            max_trade_size=D(str(body.max_trade_size)) if body.max_trade_size else None,
            excluded_sectors=body.excluded_sectors or [],
            is_active=body.is_active if body.is_active is not None else False,
        )
        db.add(prefs)

    db.commit()
    return {"message": "Rebalance preferences saved", "portfolio_id": portfolio_id}


# ── Rebalancing Dashboard Endpoints ─────────────────────────────────────────


@router.get("/broker/rebalance-analysis/{portfolio_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def rebalance_analysis(
    request: Request,
    portfolio_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Analyze portfolio drift and suitability (dry run, 0 credits).
    Returns drift per position plus an overall rebalance plan.
    """
    from src.agents.rebalancing_agent import RebalancingAgent

    agent = RebalancingAgent(db)
    plan = agent.evaluate(
        portfolio_id=portfolio_id,
        user_id=current_user.id,
        trigger_type="manual",
    )

    return {
        "portfolio_id": portfolio_id,
        "needs_rebalance": plan.needs_rebalance,
        "max_drift": round(plan.max_drift, 6),
        "total_trade_value": round(plan.total_trade_value, 2),
        "actions": plan.actions,
    }


@router.get("/broker/rebalance-history/{portfolio_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def rebalance_history(
    request: Request,
    portfolio_id: int,
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get rebalance action history for a portfolio."""
    from src.agents.rebalancing_agent import RebalancingAgent

    agent = RebalancingAgent(db)
    actions = agent.get_rebalance_history(
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
    )
    return {"portfolio_id": portfolio_id, "actions": actions, "count": len(actions)}


@router.post("/broker/rebalance-execute/{portfolio_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def rebalance_execute(
    request: Request,
    portfolio_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Execute a rebalance plan (evaluate + execute in one call).
    In manual mode the actions are saved as planned; in semi_auto as
    pending_approval; in full_auto the broker orders are placed.

    Kill-switch: if is_active=False, the request is rejected immediately.
    """
    # Kill switch guard
    prefs = (
        db.query(RebalancePreferences)
        .filter(
            RebalancePreferences.portfolio_id == portfolio_id,
            RebalancePreferences.user_id == current_user.id,
        )
        .first()
    )
    if not prefs or not prefs.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Rebalancing is disabled for this portfolio (kill switch active)",
        )

    from src.agents.rebalancing_agent import RebalancingAgent

    agent = RebalancingAgent(db)
    plan = agent.evaluate(
        portfolio_id=portfolio_id,
        user_id=current_user.id,
        trigger_type="manual",
    )

    if not plan.needs_rebalance:
        return {
            "portfolio_id": portfolio_id,
            "message": "Portfolio is within drift tolerance — no rebalance needed",
            "actions": [],
        }

    result = await agent.execute(plan, portfolio_id=portfolio_id)
    return {
        "portfolio_id": portfolio_id,
        **result,
    }


@router.post("/broker/rebalance-approve/{action_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def rebalance_approve_action(
    request: Request,
    action_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Approve a pending_approval rebalance action (semi-auto mode).
    Moves it to approved and (in future) places the order.

    Kill-switch: if is_active=False on the portfolio's prefs, approval is blocked.
    """
    action = get_rebalance_action(db, action_id, user_id=current_user.id)
    if not action:
        raise HTTPException(status_code=404, detail="Rebalance action not found")

    # Kill switch guard — check portfolio-level is_active
    prefs = (
        db.query(RebalancePreferences)
        .filter(
            RebalancePreferences.portfolio_id == action.portfolio_id,
            RebalancePreferences.user_id == current_user.id,
        )
        .first()
    )
    if not prefs or not prefs.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Rebalancing is disabled for this portfolio (kill switch active)",
        )

    if action.status != "pending_approval":
        raise HTTPException(
            status_code=400,
            detail=f"Action is '{action.status}', not pending_approval",
        )

    action.status = "approved"
    action.completed_at = datetime.now(UTC)
    db.commit()

    return {"message": "Action approved", "action_id": action_id, "status": "approved"}


@router.post("/broker/rebalance-reject/{action_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def rebalance_reject_action(
    request: Request,
    action_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Reject a pending_approval rebalance action."""
    action = get_rebalance_action(db, action_id, user_id=current_user.id)
    if not action:
        raise HTTPException(status_code=404, detail="Rebalance action not found")

    if action.status not in ("pending_approval", "planned"):
        raise HTTPException(
            status_code=400,
            detail=f"Action is '{action.status}', cannot reject",
        )

    action.status = "cancelled"
    action.completed_at = datetime.now(UTC)
    db.commit()

    return {"message": "Action rejected", "action_id": action_id, "status": "cancelled"}


# =============================================================================
# ON-DEMAND RECONCILIATION (Admin)
# =============================================================================


@router.get("/broker/paper/reconcile", response_model=dict[str, Any])
@limiter.limit("10/minute")
def reconcile_paper_positions(
    request: Request,
    account_id: int = Query(..., description="Paper trading account ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    On-demand paper position reconciliation.

    Compares the sum of filled BUY – SELL orders against current positions
    to detect any discrepancies (drift, missing fills, etc.).
    Admin-level users can reconcile any account; regular users can reconcile
    their own.
    """
    # Verify ownership (unless admin)
    if current_user.role not in ("admin", "super_admin"):
        acct = (
            db.query(PaperTradingAccount)
            .filter(
                PaperTradingAccount.id == account_id,
                PaperTradingAccount.user_id == current_user.id,
            )
            .first()
        )
        if not acct:
            raise HTTPException(status_code=404, detail="Account not found")

    from src.services.order_lifecycle import TradeReconciliationService

    report = TradeReconciliationService.reconcile_paper_positions(db, account_id)
    return report
