"""
API Dependencies

Common dependencies used across API routes:
- Database session
- Current user authentication
- Rate limiting
- Billing/credit checks
"""

import logging
from collections.abc import Generator
from datetime import UTC
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from src.auth.jwt_handler import TokenType, verify_token
from src.database.connection import SessionLocal
from src.database.models import User

logger = logging.getLogger(__name__)

# OAuth2 scheme for Bearer tokens
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login",
    auto_error=False,  # Don't auto-raise, let us handle it
)


# =============================================================================
# DATABASE DEPENDENCY
# =============================================================================


def get_db() -> Generator[Session]:
    """
    Database session dependency for FastAPI.

    Yields a database session and ensures it's closed after use.
    Rolls back any uncommitted transaction to prevent connection pool leaks (DB-003).
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.rollback()  # DB-003: rollback any uncommitted changes before returning to pool
        db.close()


# =============================================================================
# AUTHENTICATION DEPENDENCIES
# =============================================================================


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], db: Session = Depends(get_db)
) -> User:
    """
    Get current authenticated user from JWT token.

    Raises HTTPException 401 if not authenticated.
    """
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = verify_token(token, TokenType.ACCESS)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).get(int(payload.sub))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="User account is disabled"
        )

    # Set Sentry user context for error tracking
    from src.core.sentry import set_user

    set_user(str(user.id), email=user.email, username=user.username)

    return user


async def get_optional_user(
    token: Annotated[str | None, Depends(oauth2_scheme)], db: Session = Depends(get_db)
) -> User | None:
    """
    Get current user if authenticated, otherwise None.

    Used for endpoints that work with or without auth.
    """
    if not token:
        return None

    payload = verify_token(token, TokenType.ACCESS)
    if not payload:
        return None

    user = db.query(User).get(int(payload.sub))
    if not user or not user.is_active:
        return None

    return user


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Require admin privileges."""
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required"
        )
    return current_user


async def require_super_admin(current_user: User = Depends(get_current_user)) -> User:
    """Require super admin privileges."""
    if not current_user.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Super admin privileges required"
        )
    return current_user


# =============================================================================
# BILLING DEPENDENCIES
# =============================================================================


class CreditChecker:
    """
    Dependency class for checking and deducting credits.

    Usage:
        @router.post("/analyze")
        async def analyze(
            credit_check: CreditChecker = Depends(CreditChecker("fundamental_analysis"))
        ):
            # Credit already checked/deducted
            ...
    """

    def __init__(self, action_id: str, auto_deduct: bool = True):
        self.action_id = action_id
        self.auto_deduct = auto_deduct

    async def __call__(
        self, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
    ) -> dict:
        from src.services.billing_service import BillingService

        # Superadmins bypass all credit checks - unlimited access
        if current_user.is_super_admin:
            return {
                "can_perform": True,
                "reason": None,
                "current_balance": float("inf"),
                "cost": 0,
                "balance_after": float("inf"),
                "user_tier": "superadmin",
                "credits_deducted": 0,
                "is_unlimited": True,
            }

        billing = BillingService(db)

        # Check if user can perform action
        check = billing.check_credits_for_action(current_user.id, self.action_id)

        if not check["can_perform"]:
            # Ensure no Decimal objects leak into the JSON-serializable error detail
            balance = check["current_balance"]
            cost = check["cost"]
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={
                    "message": check["reason"],
                    "action": self.action_id,
                    "cost": float(cost) if cost is not None else 0,
                    "balance": float(balance) if balance is not None else 0,
                    "upgrade_url": "/billing/upgrade",
                },
            )

        # Auto-deduct if enabled (but not for unlimited tiers)
        if self.auto_deduct and check["cost"] > 0 and not check.get("is_unlimited"):
            result = billing.deduct_credits_for_action(
                user_id=current_user.id, action_id=self.action_id
            )
            if not result.success:
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED, detail=result.error
                )
            check["credits_deducted"] = result.credits_deducted
            check["new_balance"] = result.balance_after

        return check


def require_credits(action_id: str, auto_deduct: bool = True):
    """
    Dependency factory for credit checking.

    Usage:
        @router.post("/analyze")
        async def analyze(
            credit_info: dict = Depends(require_credits("fundamental_analysis"))
        ):
            ...
    """
    return CreditChecker(action_id, auto_deduct)


# =============================================================================
# TRADING MODE DEPENDENCIES
# =============================================================================


async def require_paper_mode(current_user: User = Depends(get_current_user)) -> User:
    """Ensure user is in paper trading mode."""
    if current_user.trading_mode != "paper":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This action requires paper trading mode",
        )
    return current_user


async def require_live_mode(current_user: User = Depends(get_current_user)) -> User:
    """Ensure user is in live trading mode with confirmation."""
    if current_user.trading_mode != "live":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="This action requires live trading mode"
        )

    # Check if live mode was recently confirmed (within 24 hours)
    from datetime import datetime, timedelta

    if current_user.trading_mode_confirmed_at:
        time_since = datetime.now(UTC) - current_user.trading_mode_confirmed_at
        if time_since > timedelta(hours=24):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please re-confirm live trading mode",
                headers={"X-Reconfirm-Required": "true"},
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please confirm live trading mode before placing trades",
        )

    return current_user


# =============================================================================
# JURISDICTION DEPENDENCIES
# =============================================================================


class JurisdictionChecker:
    """Check if user's jurisdiction allows certain features."""

    def __init__(self, allowed_jurisdictions: list[str]):
        self.allowed = allowed_jurisdictions

    async def __call__(self, current_user: User = Depends(get_current_user)) -> User:
        user_jurisdiction = (
            current_user.jurisdiction.value if current_user.jurisdiction else "other"
        )

        if user_jurisdiction not in self.allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This feature is not available in your jurisdiction ({user_jurisdiction})",
            )

        return current_user


def require_jurisdiction(allowed: list[str]):
    """
    Dependency factory for jurisdiction checking.

    Usage:
        @router.post("/tax-loss-harvest")
        async def tlh(
            user: User = Depends(require_jurisdiction(["us"]))
        ):
            ...
    """
    return JurisdictionChecker(allowed)


# =============================================================================
# RATE LIMITING
# =============================================================================

# Simple in-memory rate limiter (use Redis in production)
_rate_limit_store: dict = {}


class RateLimiter:
    """Simple rate limiter dependency."""

    def __init__(self, requests_per_minute: int = 60):
        self.limit = requests_per_minute

    async def __call__(self, current_user: User = Depends(get_current_user)):
        import time

        key = f"rate:{current_user.id}"
        now = time.time()
        minute_ago = now - 60

        # Clean old entries
        if key in _rate_limit_store:
            _rate_limit_store[key] = [t for t in _rate_limit_store[key] if t > minute_ago]
        else:
            _rate_limit_store[key] = []

        # Check limit
        if len(_rate_limit_store[key]) >= self.limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again later.",
                headers={"Retry-After": "60"},
            )

        # Record request
        _rate_limit_store[key].append(now)

        return True


def rate_limit(requests_per_minute: int = 60):
    """Rate limiter factory."""
    return RateLimiter(requests_per_minute)


# =============================================================================
# WEBSOCKET AUTHENTICATION
# =============================================================================


async def get_current_user_ws(token: str) -> User | None:
    """
    Authenticate a WebSocket connection from a token.

    Unlike HTTP auth, we receive the token directly (from query string).
    Returns User if valid, None otherwise.
    Expunges user from session before closing to avoid DetachedInstanceError (DB-005).
    """
    if not token:
        return None

    payload = verify_token(token, TokenType.ACCESS)
    if not payload:
        return None

    db = SessionLocal()
    try:
        user = db.query(User).get(int(payload.sub))
        if not user or not user.is_active:
            return None
        # DB-005: Detach user from session so attributes remain accessible after close
        from sqlalchemy.orm.session import make_transient

        db.expunge(user)
        make_transient(user)
        return user
    finally:
        db.close()


async def get_optional_user_ws(token: str | None) -> User | None:
    """
    Optionally authenticate a WebSocket connection.

    Returns User if valid token provided, None otherwise.
    """
    if not token:
        return None
    return await get_current_user_ws(token)


# Alias for consistency
require_auth = get_current_user


# =============================================================================
# REQUEST CONTEXT DEPENDENCY
# =============================================================================


def get_request_id_dep() -> str | None:
    """FastAPI dependency that returns the current request ID from contextvars.

    Usage in route handlers::

        @router.get("/example")
        async def example(request_id: str | None = Depends(get_request_id_dep)):
            ...

    The value is set automatically by the request_logging_middleware.
    """
    from src.core.request_context import get_request_id

    return get_request_id()


# =============================================================================
# PAGINATION DEPENDENCY (canonical implementation in src.api.pagination)
# =============================================================================

# Re-export so existing ``from src.api.dependencies import PaginationParams``
# continues to work.  New code should import from ``src.api.pagination``.
from src.api.pagination import PaginationParams, paginate_response  # noqa: F401
