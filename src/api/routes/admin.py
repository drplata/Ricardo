"""
Admin API Routes

Provides endpoints for:
- User management
- System monitoring
- Billing administration
- AI operations oversight
- SDLC agent management
"""

import logging
import os
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import Integer, and_
from sqlalchemy.orm import Session

from src.api.dependencies import PaginationParams, get_current_user, get_db
from src.api.rate_limit import limiter
from src.api.schemas import MessageResponse
from src.database.billing_models import Subscription
from src.database.models import DeadLetterEntry, Order, User
from src.database.query_helpers import get_user_by_id
from src.services.audit_service import (
    AuditAction,
    AuditEventCategory,
    AuditEventSeverity,
    audit_log,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# Role constants (roles are stored as strings in the database)
VALID_ROLES = ("guest", "user", "premium_user", "analyst", "admin", "super_admin")


class UserRole:
    GUEST = "guest"
    USER = "user"
    PREMIUM_USER = "premium_user"
    ANALYST = "analyst"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Require admin role for access."""
    if current_user.role not in (UserRole.ADMIN, UserRole.SUPER_ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return current_user


def require_super_admin(current_user: User = Depends(get_current_user)) -> User:
    """Require super admin role for access."""
    if current_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Super admin access required"
        )
    return current_user


# =============================================================================
# SCHEMAS
# =============================================================================


class UserUpdate(BaseModel):
    """Admin user update."""

    role: str | None = None
    is_active: bool | None = None
    email_verified: bool | None = None


class SystemAlert(BaseModel):
    """Create system alert."""

    title: str = Field(..., max_length=200)
    message: str = Field(..., max_length=2000)
    severity: str = Field("info", pattern="^(info|warning|error|critical)$")
    target_users: list[str] | None = None  # User IDs or "all"


class GrantCreditsRequest(BaseModel):
    """Grant credits to a user (super admin only)."""

    user_id: str
    amount: int = Field(..., ge=1, le=10000)
    reason: str = Field(..., max_length=500)


# =============================================================================
# USER MANAGEMENT
# =============================================================================


@router.get("/users", response_model=dict[str, Any])
@limiter.limit("30/minute")
def list_users(
    request: Request,
    pagination: PaginationParams = Depends(),
    role: str | None = None,
    search: str | None = None,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List all users with pagination (PERF-011: window function pagination)."""
    from sqlalchemy import func

    query = db.query(User)

    if role:
        if role not in VALID_ROLES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid role. Must be: {list(VALID_ROLES)}",
            )
        query = query.filter(User.role == role)

    if search:
        search_filter = f"%{search}%"
        query = query.filter(
            (User.username.ilike(search_filter)) | (User.email.ilike(search_filter))
        )

    # Single query with window function for total count
    count_col = func.count().over().label("_total")
    rows = (
        query.add_columns(count_col)
        .order_by(User.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
        .all()
    )

    total = rows[0]._total if rows else 0
    users = [r[0] for r in rows]

    return pagination.response(
        [
            {
                "id": str(u.id),
                "username": u.username,
                "email": u.email,
                "role": u.role or "user",
                "is_active": u.is_active,
                "email_verified": u.email_verified,
                "trading_mode": u.trading_mode,
                "jurisdiction": u.jurisdiction.value if u.jurisdiction else None,
                "created_at": u.created_at.isoformat() if u.created_at else None,
                "last_login": u.last_login.isoformat() if u.last_login else None,
            }
            for u in users
        ],
        total,
        key="users",
    )


@router.get("/users/{user_id}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_user_details(
    request: Request,
    user_id: str,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get detailed user information."""
    user = get_user_by_id(db, user_id)

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # Get subscription
    from src.services.billing_service import BillingService

    billing = BillingService(db)
    subscription = billing.get_subscription(user.id)

    # Get order stats
    order_count = (
        db.query(Order).filter(Order.user_id == user.id, Order.is_deleted.is_(False)).count()
    )

    return {
        "id": str(user.id),
        "username": user.username,
        "email": user.email,
        "role": user.role or "user",
        "profile": {
            "first_name": user.first_name,
            "last_name": user.last_name,
            "phone": user.phone,
        },
        "compliance": {
            "country_code": user.country_code,
            "jurisdiction": user.jurisdiction.value if user.jurisdiction else None,
            "tax_residency": user.tax_residency,
            "kyc_status": user.kyc_status,
            "accepted_terms_version": user.accepted_terms_version,
        },
        "security": {
            "is_active": user.is_active,
            "email_verified": user.email_verified,
            "totp_enabled": user.totp_enabled,
            "failed_login_attempts": user.failed_login_attempts,
            "last_login": user.last_login.isoformat() if user.last_login else None,
        },
        "trading": {
            "mode": user.trading_mode,
            "order_count": order_count,
        },
        "subscription": {
            "tier": subscription.tier.name if subscription and subscription.tier else "Free",
            "status": subscription.status if subscription else "none",
            "credits": billing.get_credit_balance(user.id),
        }
        if subscription
        else None,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.patch("/users/{user_id}", response_model=MessageResponse)
@limiter.limit("10/minute")
def update_user(
    request: Request,
    user_id: str,
    update: UserUpdate,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Update user (super admin only)."""
    user = get_user_by_id(db, user_id)

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if update.role is not None:
        if update.role not in VALID_ROLES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid role. Must be: {list(VALID_ROLES)}",
            )
        new_role = update.role
        # Prevent demoting other super admins
        if user.role == UserRole.SUPER_ADMIN and new_role != UserRole.SUPER_ADMIN:
            # Count super admins
            super_admin_count = db.query(User).filter(User.role == UserRole.SUPER_ADMIN).count()
            if super_admin_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot demote the only super admin",
                )
        user.role = new_role

    if update.is_active is not None:
        user.is_active = update.is_active
        if not update.is_active:
            logger.warning(f"User {user.username} deactivated by {current_user.username}")

    if update.email_verified is not None:
        user.email_verified = update.email_verified

    db.commit()

    changes = {}
    if update.role is not None:
        changes["role"] = update.role
    if update.is_active is not None:
        changes["is_active"] = update.is_active
    if update.email_verified is not None:
        changes["email_verified"] = update.email_verified

    audit_log(
        category=AuditEventCategory.USER_MANAGEMENT,
        action=AuditAction.USER_UPDATED,
        user_id=str(current_user.id),
        username=current_user.username,
        ip_address=request.client.host if request.client else None,
        resource_type="user",
        resource_id=user_id,
        details={"changes": changes, "target_username": user.username},
        severity=AuditEventSeverity.WARNING
        if update.is_active is False
        else AuditEventSeverity.INFO,
    )

    return {"message": "User updated successfully"}


# =============================================================================
# SYSTEM OVERVIEW
# =============================================================================


@router.get("/system/stats", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_system_stats(
    request: Request, current_user: User = Depends(require_admin), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Get system statistics (PERF-008: consolidated into minimal queries)."""
    from sqlalchemy import case, func

    now = datetime.now(UTC)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    this_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    # Single query for all User stats using conditional aggregation
    user_stats = db.query(
        func.count(User.id).label("total"),
        func.count(case((User.is_active.is_(True), 1))).label("active"),
        func.count(case((User.created_at >= today, 1))).label("new_today"),
        func.count(case((User.created_at >= this_month, 1))).label("new_month"),
    ).one()

    # Single query for all Order stats using conditional aggregation
    order_stats = db.query(
        func.count(Order.id).label("total"),
        func.count(case((Order.created_at >= today, 1))).label("today"),
        func.count(case((and_(Order.created_at >= today, Order.is_paper.is_(False)), 1))).label(
            "live_today"
        ),
    ).one()

    # Subscription count (separate table, single query)
    active_subscriptions = (
        db.query(func.count(Subscription.subscription_id))
        .filter(Subscription.status == "active")
        .scalar()
    )

    return {
        "timestamp": now.isoformat(),
        "users": {
            "total": user_stats.total,
            "active": user_stats.active,
            "new_today": user_stats.new_today,
            "new_this_month": user_stats.new_month,
        },
        "subscriptions": {
            "active": active_subscriptions,
        },
        "orders": {
            "total": order_stats.total,
            "today": order_stats.today,
            "live_today": order_stats.live_today,
        },
    }


@router.get("/system/health", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_system_health(
    request: Request, current_user: User = Depends(require_admin), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Get system health status."""
    health = {"status": "healthy", "timestamp": datetime.now(UTC).isoformat(), "components": {}}

    # Database check
    try:
        from sqlalchemy import text

        db.execute(text("SELECT 1"))  # DB-008: wrap in text() for SQLAlchemy 2.x
        health["components"]["database"] = {"status": "healthy"}
    except Exception:
        health["status"] = "degraded"
        logger.exception("Health check: database unhealthy")
        health["components"]["database"] = {"status": "unhealthy", "error": "connection_error"}

    # Redis check
    try:
        import redis

        from src.config.settings import config

        r = redis.from_url(config.REDIS_URL)
        r.ping()
        health["components"]["redis"] = {"status": "healthy"}
    except Exception:
        health["status"] = "degraded"
        logger.exception("Health check: redis unhealthy")
        health["components"]["redis"] = {"status": "unhealthy", "error": "connection_error"}

    # Macro data providers (FRED + DBnomics)
    try:
        from src.services.macro_data_service import MacroDataService

        macro = MacroDataService()
        provider_status = macro.get_provider_status()
        for provider, status_val in provider_status.items():
            is_healthy = isinstance(status_val, str) and status_val in ("healthy", "ok")
            health["components"][f"macro_{provider}"] = {
                "status": "healthy" if is_healthy else "degraded",
                "detail": status_val if isinstance(status_val, str) else str(status_val),
            }
            if not is_healthy:
                health["status"] = "degraded"
    except Exception:
        logger.debug("Health check: macro providers unavailable")
        health["components"]["macro_fred"] = {"status": "unknown", "detail": "check_failed"}
        health["components"]["macro_dbnomics"] = {"status": "unknown", "detail": "check_failed"}

    return health


# =============================================================================
# BILLING ADMIN
# =============================================================================


@router.get("/billing/revenue", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_revenue_stats(
    request: Request,
    days: int = Query(30, ge=1, le=365),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get revenue statistics."""
    from src.database.billing_models import CreditTransaction

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=days)

    # Credit purchases (would need Stripe data for actual revenue)
    credit_transactions = (
        db.query(CreditTransaction)
        .filter(and_(CreditTransaction.created_at >= start_date, CreditTransaction.amount > 0))
        .count()
    )

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat(), "days": days},
        "metrics": {
            "credit_transactions": credit_transactions,
            "note": "Full revenue data requires Stripe API integration",
        },
    }


@router.post("/billing/grant-credits", response_model=dict[str, Any])
@limiter.limit("5/minute")
def grant_credits(
    request: Request,
    body: GrantCreditsRequest,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Grant credits to a user (super admin only)."""
    user = get_user_by_id(db, body.user_id)

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    from src.services.billing_service import BillingService

    billing = BillingService(db)
    billing.add_credits(user.id, body.amount, f"Admin grant: {body.reason}")

    audit_log(
        category=AuditEventCategory.BILLING,
        action=AuditAction.CREDITS_ADDED,
        user_id=str(current_user.id),
        username=current_user.username,
        ip_address=request.client.host if request.client else None,
        resource_type="credits",
        resource_id=str(user.id),
        details={
            "amount": body.amount,
            "reason": body.reason,
            "target_user": user.username,
            "method": "admin_grant",
        },
    )

    logger.info(
        f"Admin {current_user.username} granted {body.amount} credits to {user.username}: {body.reason}"
    )

    return {
        "message": f"Granted {body.amount} credits to {user.username}",
        "new_balance": billing.get_credit_balance(user.id),
    }


# =============================================================================
# AI OPERATIONS
# =============================================================================


@router.get("/ai/usage", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_ai_usage(
    request: Request,
    days: int = Query(7, ge=1, le=30),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get AI agent usage statistics from actual provider logs."""
    from sqlalchemy import func

    from src.database.ai_models import AIResponse, LLMResponseCache

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=days)

    # Real AI response stats
    total_requests = (
        db.query(func.count(AIResponse.response_id))
        .filter(AIResponse.created_at >= start_date)
        .scalar()
        or 0
    )

    successful = (
        db.query(func.count(AIResponse.response_id))
        .filter(AIResponse.created_at >= start_date, AIResponse.success.is_(True))
        .scalar()
        or 0
    )

    total_cost = (
        db.query(func.sum(AIResponse.estimated_cost_usd))
        .filter(AIResponse.created_at >= start_date)
        .scalar()
        or 0.0
    )

    total_tokens_used = (
        db.query(func.sum(AIResponse.total_tokens))
        .filter(AIResponse.created_at >= start_date)
        .scalar()
        or 0
    )

    avg_latency = (
        db.query(func.avg(AIResponse.latency_ms))
        .filter(AIResponse.created_at >= start_date, AIResponse.success.is_(True))
        .scalar()
        or 0
    )

    # Per-provider breakdown
    provider_stats = (
        db.query(
            AIResponse.provider,
            func.count(AIResponse.response_id),
            func.avg(AIResponse.latency_ms),
            func.sum(AIResponse.total_tokens),
            func.sum(AIResponse.estimated_cost_usd),
        )
        .filter(AIResponse.created_at >= start_date)
        .group_by(AIResponse.provider)
        .all()
    )

    by_provider = {}
    for prov, cnt, avg_lat, tokens, cost in provider_stats:
        by_provider[prov.value if prov else "unknown"] = {
            "requests": cnt,
            "avg_latency_ms": round(avg_lat or 0, 1),
            "total_tokens": tokens or 0,
            "estimated_cost_usd": round(cost or 0, 4),
        }

    # Per-request-type breakdown
    type_stats = (
        db.query(
            AIResponse.request_type,
            func.count(AIResponse.response_id),
        )
        .filter(AIResponse.created_at >= start_date)
        .group_by(AIResponse.request_type)
        .all()
    )

    by_type = {t.value if t else "other": c for t, c in type_stats}

    # Fallback usage
    fallback_count = (
        db.query(func.count(AIResponse.response_id))
        .filter(AIResponse.created_at >= start_date, AIResponse.was_fallback.is_(True))
        .scalar()
        or 0
    )

    # Cache stats
    cache_hits = db.query(func.sum(LLMResponseCache.hit_count)).scalar() or 0
    cache_entries = (
        db.query(func.count(LLMResponseCache.id))
        .filter(LLMResponseCache.expires_at > datetime.now(UTC))
        .scalar()
        or 0
    )

    return {
        "period": {
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
            "days": days,
        },
        "totals": {
            "requests": total_requests,
            "successful": successful,
            "failed": total_requests - successful,
            "fallbacks": fallback_count,
            "tokens_used": total_tokens_used,
            "estimated_cost_usd": round(total_cost, 4),
            "avg_latency_ms": round(avg_latency, 1),
        },
        "by_provider": by_provider,
        "by_request_type": by_type,
        "cache": {
            "active_entries": cache_entries,
            "total_hits": cache_hits,
        },
    }


@router.get("/ai/providers", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_ai_providers(
    request: Request,
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Get real-time status of all AI providers including circuit breaker state."""
    from src.services.unified_ai_service import get_ai_service

    ai_service = get_ai_service()
    provider_status = ai_service.get_provider_status()
    cache_stats = ai_service.get_cache_stats()

    return {
        "providers": provider_status,
        "provider_priority": ai_service.settings.llm_provider_priority,
        "cache_enabled": ai_service.settings.llm_cache_enabled,
        "cache_stats": cache_stats,
        "fallback_enabled": ai_service.settings.ai_fallback_enabled,
    }


@router.post("/ai/providers/{provider_name}/reset-circuit", response_model=MessageResponse)
@limiter.limit("10/minute")
def reset_provider_circuit(
    request: Request,
    provider_name: str,
    current_user: User = Depends(require_super_admin),
) -> dict[str, str]:
    """Reset circuit breaker for a specific AI provider (super admin only)."""
    from src.database.ai_models import AIProvider
    from src.services.unified_ai_service import get_ai_service

    try:
        provider = AIProvider(provider_name)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid provider. Must be one of: {[p.value for p in AIProvider]}",
        )

    ai_service = get_ai_service()
    ai_service.reset_circuit(provider)

    return {"message": f"Circuit breaker for {provider_name} reset to CLOSED"}


@router.get("/ai/provider-config", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_ai_provider_config(
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get the current AI provider configuration from database."""
    from src.database.ai_models import AIProviderConfig

    configs = db.query(AIProviderConfig).all()
    return {
        "configs": [
            {
                "config_id": c.config_id,
                "scope": c.scope,
                "user_id": c.user_id,
                "primary_provider": c.primary_provider.value if c.primary_provider else None,
                "fallback_provider": c.fallback_provider.value if c.fallback_provider else None,
                "fallback_enabled": c.fallback_enabled,
                "max_tokens": c.max_tokens,
                "temperature": c.temperature,
                "gemini_model": c.gemini_model,
                "claude_model": c.claude_model,
                "grok_model": c.grok_model,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            }
            for c in configs
        ]
    }


class AIProviderConfigUpdate(BaseModel):
    """Update AI provider configuration."""

    primary_provider: str = Field(..., pattern="^(gemini|claude|grok)$")
    fallback_provider: str | None = Field(None, pattern="^(gemini|claude|grok)$")
    fallback_enabled: bool = True
    max_tokens: int = Field(4000, ge=100, le=32000)
    temperature: float = Field(0.7, ge=0.0, le=2.0)

    # Per-provider model selection (null → use env/default)
    gemini_model: str | None = Field(None, max_length=100)
    claude_model: str | None = Field(None, max_length=100)
    grok_model: str | None = Field(None, max_length=100)


@router.patch("/ai/provider-config", response_model=MessageResponse)
@limiter.limit("10/minute")
def update_ai_provider_config(
    request: Request,
    config: AIProviderConfigUpdate,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Update the app-wide AI provider configuration (super admin only)."""
    from src.database.ai_models import AIProvider, AIProviderConfig

    app_config = db.query(AIProviderConfig).filter(AIProviderConfig.scope == "app").first()

    primary = AIProvider(config.primary_provider)
    fallback = AIProvider(config.fallback_provider) if config.fallback_provider else None

    if app_config:
        app_config.primary_provider = primary
        app_config.fallback_provider = fallback
        app_config.fallback_enabled = config.fallback_enabled
        app_config.max_tokens = config.max_tokens
        app_config.temperature = config.temperature
        app_config.gemini_model = config.gemini_model
        app_config.claude_model = config.claude_model
        app_config.grok_model = config.grok_model
        app_config.updated_at = datetime.now(UTC)
    else:
        app_config = AIProviderConfig(
            scope="app",
            primary_provider=primary,
            fallback_provider=fallback,
            fallback_enabled=config.fallback_enabled,
            max_tokens=config.max_tokens,
            temperature=config.temperature,
            gemini_model=config.gemini_model,
            claude_model=config.claude_model,
            grok_model=config.grok_model,
        )
        db.add(app_config)

    db.commit()

    audit_log(
        category=AuditEventCategory.SYSTEM,
        action=AuditAction.CONFIG_CHANGED,
        user_id=str(current_user.id),
        username=current_user.username,
        ip_address=request.client.host if request.client else None,
        resource_type="ai_provider_config",
        details={
            "primary_provider": config.primary_provider,
            "fallback_provider": config.fallback_provider,
            "fallback_enabled": config.fallback_enabled,
            "max_tokens": config.max_tokens,
            "temperature": config.temperature,
            "gemini_model": config.gemini_model,
            "claude_model": config.claude_model,
            "grok_model": config.grok_model,
        },
    )

    logger.info(
        f"AI provider config updated by {current_user.username}: "
        f"primary={config.primary_provider}, fallback={config.fallback_provider}"
    )

    return {"message": "AI provider configuration updated"}


# ── Available Models ────────────────────────────────────────────────────────

# Curated list of models per provider — kept short to avoid stale entries.
# Extend when providers release new models worth exposing to admins.
AVAILABLE_MODELS: dict[str, list[dict[str, str]]] = {
    "gemini": [
        {"id": "gemini-2.0-flash", "label": "Gemini 2.0 Flash (default)"},
        {"id": "gemini-2.0-flash-lite", "label": "Gemini 2.0 Flash Lite"},
        {"id": "gemini-2.5-flash-preview-05-20", "label": "Gemini 2.5 Flash Preview"},
        {"id": "gemini-2.5-pro-preview-05-06", "label": "Gemini 2.5 Pro Preview"},
    ],
    "claude": [
        {"id": "claude-sonnet-4-20250514", "label": "Claude Sonnet 4 (default)"},
        {"id": "claude-haiku-4-20250514", "label": "Claude Haiku 4"},
        {"id": "claude-3-5-sonnet-20241022", "label": "Claude 3.5 Sonnet"},
        {"id": "claude-3-5-haiku-20241022", "label": "Claude 3.5 Haiku"},
    ],
    "grok": [
        {"id": "grok-2-latest", "label": "Grok 2 (default)"},
        {"id": "grok-3-mini-fast-latest", "label": "Grok 3 Mini Fast"},
        {"id": "grok-3-fast-latest", "label": "Grok 3 Fast"},
        {"id": "grok-3-mini-latest", "label": "Grok 3 Mini"},
    ],
}


@router.get("/ai/available-models", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_available_models(
    request: Request,
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Return the list of selectable models per provider."""
    return {"models": AVAILABLE_MODELS}


@router.get("/ai/health-logs", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_ai_health_logs(
    request: Request,
    provider: str | None = None,
    hours: int = Query(24, ge=1, le=168),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get recent AI provider health logs for monitoring."""
    from sqlalchemy import func

    from src.database.ai_models import LLMProviderHealthLog

    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    query = db.query(LLMProviderHealthLog).filter(LLMProviderHealthLog.created_at >= cutoff)

    if provider:
        query = query.filter(LLMProviderHealthLog.provider_name == provider)

    logs = query.order_by(LLMProviderHealthLog.created_at.desc()).limit(200).all()

    # Compute summary
    summary_query = (
        db.query(
            LLMProviderHealthLog.provider_name,
            func.count(LLMProviderHealthLog.id),
            func.sum(LLMProviderHealthLog.is_success.cast(Integer)),
            func.avg(LLMProviderHealthLog.latency_ms),
        )
        .filter(LLMProviderHealthLog.created_at >= cutoff)
        .group_by(LLMProviderHealthLog.provider_name)
        .all()
    )

    summary = {}
    for pname, total, successes, avg_lat in summary_query:
        successes = successes or 0
        summary[pname] = {
            "total": total,
            "successes": successes,
            "failures": total - successes,
            "success_rate": round(successes / total * 100, 1) if total else 0,
            "avg_latency_ms": round(avg_lat or 0, 1),
        }

    return {
        "hours": hours,
        "summary": summary,
        "recent_logs": [
            {
                "id": log.id,
                "provider": log.provider_name,
                "model": log.model,
                "success": log.is_success,
                "latency_ms": log.latency_ms,
                "error_type": log.error_type,
                "error_message": log.error_message,
                "tokens_used": log.tokens_used,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs[:50]
        ],
    }


# =============================================================================
# AUDIT LOGS
# =============================================================================


@router.get("/audit/logs", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_audit_logs(
    request: Request,
    pagination: PaginationParams = Depends(),
    category: str | None = None,
    severity: str | None = None,
    actor_id: str | None = None,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get compliance audit logs."""
    from src.database.ai_models import ComplianceAuditLog

    query = db.query(ComplianceAuditLog)

    if category:
        query = query.filter(ComplianceAuditLog.category == category)
    if severity:
        query = query.filter(ComplianceAuditLog.severity == severity)
    if actor_id:
        query = query.filter(ComplianceAuditLog.actor_id == actor_id)

    total = query.count()
    logs = (
        query.order_by(ComplianceAuditLog.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
        .all()
    )

    return pagination.response(
        [
            {
                "id": log.id,
                "event_type": log.event_type.value if log.event_type else None,
                "category": log.category.value if log.category else None,
                "severity": log.severity,
                "actor_type": log.actor_type,
                "actor_id": log.actor_id,
                "resource_type": log.resource_type,
                "resource_id": log.resource_id,
                "details": log.details,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs
        ],
        total,
        key="logs",
    )


# =============================================================================
# SYSTEM ALERTS
# =============================================================================


@router.post("/alerts", response_model=dict[str, Any])
@limiter.limit("10/minute")
def create_system_alert(
    request: Request,
    alert: SystemAlert,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create a system-wide alert."""
    from src.database.admin_models import SystemAlertModel

    db_alert = SystemAlertModel(
        title=alert.title,
        message=alert.message,
        severity=alert.severity,
        created_by=current_user.username,
        target_users=alert.target_users,
    )
    db.add(db_alert)
    db.commit()

    logger.info(f"System alert created by {current_user.username}: {alert.title}")

    return {
        "message": "Alert created",
        "alert": {
            "id": db_alert.id,
            "title": db_alert.title,
            "message": db_alert.message,
            "severity": db_alert.severity,
            "created_by": db_alert.created_by,
            "created_at": db_alert.created_at.isoformat(),
        },
    }


@router.get("/alerts", response_model=dict[str, Any])
@limiter.limit("30/minute")
def list_system_alerts(
    request: Request,
    active_only: bool = Query(True),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List system alerts."""
    from src.database.admin_models import SystemAlertModel

    query = db.query(SystemAlertModel)
    if active_only:
        query = query.filter(SystemAlertModel.is_active.is_(True))

    alerts = query.order_by(SystemAlertModel.created_at.desc()).limit(50).all()

    return {
        "alerts": [
            {
                "id": a.id,
                "title": a.title,
                "message": a.message,
                "severity": a.severity,
                "is_active": a.is_active,
                "created_by": a.created_by,
                "target_users": a.target_users,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in alerts
        ]
    }


@router.patch("/alerts/{alert_id}", response_model=MessageResponse)
@limiter.limit("10/minute")
def dismiss_alert(
    request: Request,
    alert_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Dismiss (deactivate) a system alert."""
    from src.database.admin_models import SystemAlertModel

    alert = db.query(SystemAlertModel).filter(SystemAlertModel.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.is_active = False
    db.commit()
    return {"message": "Alert dismissed"}


# =============================================================================
# FEATURE FLAGS
# =============================================================================


@router.get("/feature-flags", response_model=dict[str, Any])
@limiter.limit("30/minute")
def list_feature_flags(
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List all platform feature flags."""
    from src.database.admin_models import PlatformConfig

    configs = db.query(PlatformConfig).filter(PlatformConfig.category == "feature_flag").all()
    return {
        "flags": [
            {
                "id": c.id,
                "key": c.key,
                "value": c.value,
                "description": c.description,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
            }
            for c in configs
        ]
    }


class FeatureFlagUpdate(BaseModel):
    """Update feature flag."""

    value: str = Field(..., max_length=500)


@router.patch("/feature-flags/{key}", response_model=MessageResponse)
@limiter.limit("10/minute")
def set_feature_flag(
    request: Request,
    key: str,
    update: FeatureFlagUpdate,
    current_user: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Set a feature flag value (super admin only)."""
    from src.database.admin_models import PlatformConfig

    config = (
        db.query(PlatformConfig)
        .filter(PlatformConfig.key == key, PlatformConfig.category == "feature_flag")
        .first()
    )
    if config:
        config.value = update.value
        config.updated_at = datetime.now(UTC)
    else:
        config = PlatformConfig(
            key=key,
            value=update.value,
            category="feature_flag",
        )
        db.add(config)

    db.commit()

    audit_log(
        category=AuditEventCategory.SYSTEM,
        action=AuditAction.CONFIG_CHANGED,
        user_id=str(current_user.id),
        username=current_user.username,
        ip_address=request.client.host if request.client else None,
        resource_type="feature_flag",
        resource_id=key,
        details={"key": key, "value": update.value},
    )

    logger.info(f"Feature flag '{key}' set to '{update.value}' by {current_user.username}")
    return {"message": f"Feature flag '{key}' updated"}


# =============================================================================
# ANNOUNCEMENT BANNERS
# =============================================================================


class BannerCreate(BaseModel):
    """Create an announcement banner."""

    message: str = Field(..., max_length=500)
    banner_type: str = Field("info", pattern="^(info|warning|success|maintenance)$")
    link_url: str | None = None
    link_text: str | None = None


@router.post("/banners", response_model=dict[str, Any])
@limiter.limit("10/minute")
def create_banner(
    request: Request,
    banner: BannerCreate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create an announcement banner shown to all users."""
    from src.database.admin_models import AnnouncementBanner

    db_banner = AnnouncementBanner(
        message=banner.message,
        banner_type=banner.banner_type,
        link_url=banner.link_url,
        link_text=banner.link_text,
        created_by=current_user.username,
    )
    db.add(db_banner)
    db.commit()
    return {
        "id": db_banner.id,
        "message": db_banner.message,
        "banner_type": db_banner.banner_type,
    }


@router.get("/banners", response_model=dict[str, Any])
@limiter.limit("30/minute")
def list_banners(
    request: Request,
    active_only: bool = Query(True),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List announcement banners."""
    from src.database.admin_models import AnnouncementBanner

    query = db.query(AnnouncementBanner)
    if active_only:
        query = query.filter(AnnouncementBanner.is_active.is_(True))

    banners = query.order_by(AnnouncementBanner.created_at.desc()).limit(20).all()
    return {
        "banners": [
            {
                "id": b.id,
                "message": b.message,
                "banner_type": b.banner_type,
                "link_url": b.link_url,
                "link_text": b.link_text,
                "is_active": b.is_active,
                "created_by": b.created_by,
                "created_at": b.created_at.isoformat() if b.created_at else None,
            }
            for b in banners
        ]
    }


@router.patch("/banners/{banner_id}", response_model=dict[str, Any])
@limiter.limit("10/minute")
def toggle_banner(
    request: Request,
    banner_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Toggle an announcement banner active/inactive."""
    from src.database.admin_models import AnnouncementBanner

    b = db.query(AnnouncementBanner).filter(AnnouncementBanner.id == banner_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="Banner not found")
    b.is_active = not b.is_active
    db.commit()
    return {"id": b.id, "is_active": b.is_active}


@router.get("/data-providers/status", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_data_provider_status(
    request: Request,
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Get data provider circuit breaker status (market + macro providers)."""
    from src.services.data_provider_router import get_data_router

    router = get_data_router()
    providers = router.get_status()

    # Include macro data providers (FRED + DBnomics)
    try:
        from src.services.macro_data_service import MacroDataService

        macro = MacroDataService()
        macro_status = macro.get_provider_status()
        for provider_name, prov_status in macro_status.items():
            is_healthy = isinstance(prov_status, str) and prov_status in ("healthy", "ok")
            providers[f"macro_{provider_name}"] = {
                "state": "closed" if is_healthy else "open",
                "success_count": 1 if is_healthy else 0,
                "failure_count": 0 if is_healthy else 1,
                "detail": prov_status,
                "provider_type": "macro",
            }
    except Exception:
        logger.debug("Could not fetch macro provider status for admin panel")

    return {
        "providers": providers,
    }


@router.post("/data-providers/{provider_name}/reset-circuit", response_model=MessageResponse)
@limiter.limit("10/minute")
def reset_data_provider_circuit(
    request: Request,
    provider_name: str,
    current_user: User = Depends(require_super_admin),
) -> dict[str, str]:
    """Reset a data provider circuit breaker."""
    from src.services.data_provider_router import get_data_router

    router = get_data_router()
    if provider_name not in ("fmp", "yfinance"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid provider. Must be 'fmp' or 'yfinance'",
        )
    router.reset_circuit(provider_name)
    return {"message": f"Circuit for {provider_name} reset to CLOSED"}


@router.get("/integrations/webhooks", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_webhook_status(
    request: Request, current_user: User = Depends(require_admin), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """
    Get webhook configuration and status.

    Shows Stripe and SnapTrade webhook configuration status
    and recent event statistics.
    """
    from src.api.routes.webhooks import get_recent_events
    from src.config.settings import get_settings

    settings = get_settings()

    # Check configuration
    stripe_configured = bool(settings.stripe_webhook_secret)
    snaptrade_configured = bool(os.getenv("SNAPTRADE_CLIENT_ID"))

    # Get recent events
    recent_events = get_recent_events(limit=100)
    stripe_events = [e for e in recent_events if e.source == "stripe"]
    snaptrade_events = [e for e in recent_events if e.source == "snaptrade"]

    # Calculate success rates
    stripe_processed = len([e for e in stripe_events if e.processed])
    stripe_failed = len([e for e in stripe_events if e.error])

    snaptrade_processed = len([e for e in snaptrade_events if e.processed])
    snaptrade_failed = len([e for e in snaptrade_events if e.error])

    return {
        "stripe": {
            "configured": stripe_configured,
            "webhook_secret_set": stripe_configured,
            "endpoint_url": "/webhook/stripe (port 8000) or /api/v1/webhooks/stripe",
            "events_received": len(stripe_events),
            "events_processed": stripe_processed,
            "events_failed": stripe_failed,
            "success_rate": f"{(stripe_processed / len(stripe_events) * 100):.1f}%"
            if stripe_events
            else "N/A",
            "supported_events": [
                "checkout.session.completed",
                "customer.subscription.created",
                "customer.subscription.updated",
                "customer.subscription.deleted",
                "customer.subscription.trial_will_end",
                "invoice.paid",
                "invoice.payment_failed",
                "payment_intent.succeeded",
                "charge.refunded",
                "charge.dispute.created",
            ],
            "setup_instructions": {
                "dashboard_url": "https://dashboard.stripe.com/webhooks",
                "local_testing": "stripe listen --forward-to localhost:8000/webhook/stripe",
                "events_to_enable": [
                    "checkout.session.completed",
                    "customer.subscription.*",
                    "invoice.paid",
                    "invoice.payment_failed",
                    "payment_intent.succeeded",
                    "charge.refunded",
                    "charge.dispute.created",
                ],
            },
        },
        "snaptrade": {
            "configured": snaptrade_configured,
            "events_received": len(snaptrade_events),
            "events_processed": snaptrade_processed,
            "events_failed": snaptrade_failed,
        },
        "recent_events_summary": {
            "total_in_memory": len(recent_events),
            "by_source": {
                "stripe": len(stripe_events),
                "snaptrade": len(snaptrade_events),
            },
            "last_event_at": max([e.received_at for e in recent_events], default=None).isoformat()
            if recent_events
            else None,
        },
    }


# =============================================================================
# DEAD LETTER QUEUE  (AUD-006)
# =============================================================================


@router.get("/dlq", response_model=dict[str, Any])
def list_dead_letters(
    resolved: bool | None = Query(None, description="Filter by resolved status"),
    task_name: str | None = Query(None, description="Filter by task name"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """List dead letter queue entries (super_admin only)."""
    query = db.query(DeadLetterEntry).order_by(DeadLetterEntry.failed_at.desc())

    if resolved is not None:
        if resolved:
            query = query.filter(DeadLetterEntry.resolved_by.isnot(None))
        else:
            query = query.filter(DeadLetterEntry.resolved_by.is_(None))

    if task_name:
        query = query.filter(DeadLetterEntry.task_name == task_name)

    entries = query.limit(limit).all()

    return {
        "count": len(entries),
        "entries": [
            {
                "id": e.id,
                "task_name": e.task_name,
                "task_id": e.task_id,
                "args": e.args,
                "kwargs": e.kwargs,
                "exception_type": e.exception_type,
                "exception_message": e.exception_message,
                "traceback": e.traceback[:500] if e.traceback else None,
                "failed_at": e.failed_at.isoformat() if e.failed_at else None,
                "retried": e.retried,
                "retried_at": e.retried_at.isoformat() if e.retried_at else None,
                "resolved_by": e.resolved_by,
                "resolved_at": e.resolved_at.isoformat() if e.resolved_at else None,
            }
            for e in entries
        ],
    }


@router.post("/dlq/{entry_id}/retry", response_model=MessageResponse)
def retry_dead_letter(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """Re-dispatch a dead letter task (super_admin only)."""
    entry = db.query(DeadLetterEntry).filter(DeadLetterEntry.id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Dead letter entry not found")

    if entry.retried:
        raise HTTPException(status_code=409, detail="Entry already retried")

    # Re-dispatch via Celery
    from src.core.celery_app import celery_app

    if not celery_app:
        raise HTTPException(status_code=503, detail="Celery not available")

    try:
        celery_app.send_task(
            entry.task_name,
            args=entry.args or [],
            kwargs=entry.kwargs or {},
        )
        entry.retried = True
        entry.retried_at = datetime.now(UTC)
        db.commit()
        logger.info(
            "DLQ: re-dispatched task %s [%s] by user %s",
            entry.task_name,
            entry.task_id,
            current_user.email,
        )
        return MessageResponse(message=f"Task {entry.task_name} re-dispatched successfully")
    except Exception:
        db.rollback()
        logger.exception("Failed to re-dispatch dead letter entry %d", entry_id)
        raise HTTPException(status_code=500, detail="Failed to re-dispatch")


@router.post("/dlq/{entry_id}/resolve", response_model=MessageResponse)
def resolve_dead_letter(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_super_admin),
):
    """Mark a dead letter entry as resolved (super_admin only)."""
    entry = db.query(DeadLetterEntry).filter(DeadLetterEntry.id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Dead letter entry not found")

    if entry.resolved_by:
        raise HTTPException(status_code=409, detail="Entry already resolved")

    entry.resolved_by = current_user.email
    entry.resolved_at = datetime.now(UTC)
    db.commit()

    logger.info(
        "DLQ: entry %d resolved by %s",
        entry_id,
        current_user.email,
    )
    return MessageResponse(message=f"Dead letter entry {entry_id} marked as resolved")


# =============================================================================
# COST DASHBOARD
# =============================================================================


@router.get("/cost-dashboard/summary", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_cost_summary(
    request: Request,
    days: int = Query(30, ge=1, le=365),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Total costs grouped by provider for a given date range."""
    from sqlalchemy import func

    from src.database.cost_models import ApiCostTracking

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=days)

    rows = (
        db.query(
            ApiCostTracking.provider,
            func.count(ApiCostTracking.id).label("total_calls"),
            func.sum(ApiCostTracking.calls).label("api_calls"),
            func.sum(ApiCostTracking.tokens_in).label("tokens_in"),
            func.sum(ApiCostTracking.tokens_out).label("tokens_out"),
            func.sum(ApiCostTracking.estimated_cost_usd).label("cost"),
        )
        .filter(ApiCostTracking.recorded_at >= start_date)
        .group_by(ApiCostTracking.provider)
        .all()
    )

    by_provider = {}
    total_cost = 0.0
    total_calls = 0
    for provider, record_count, api_calls, tin, tout, cost in rows:
        cost_val = float(cost or 0)
        calls_val = int(api_calls or record_count or 0)
        by_provider[provider] = {
            "calls": calls_val,
            "tokens_in": int(tin or 0),
            "tokens_out": int(tout or 0),
            "cost_usd": round(cost_val, 6),
        }
        total_cost += cost_val
        total_calls += calls_val

    # Categorise providers
    ai_providers = {"gemini", "claude", "grok", "sdlc"}
    data_providers = {"fmp", "polygon", "tiingo", "yfinance"}

    ai_cost = sum(v["cost_usd"] for k, v in by_provider.items() if k in ai_providers)
    data_cost = sum(v["cost_usd"] for k, v in by_provider.items() if k in data_providers)
    broker_cost = sum(
        v["cost_usd"]
        for k, v in by_provider.items()
        if k not in ai_providers and k not in data_providers
    )

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat(), "days": days},
        "totals": {
            "cost_usd": round(total_cost, 6),
            "calls": total_calls,
            "ai_cost_usd": round(ai_cost, 6),
            "data_cost_usd": round(data_cost, 6),
            "broker_cost_usd": round(broker_cost, 6),
        },
        "by_provider": by_provider,
    }


@router.get("/cost-dashboard/daily", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_cost_daily(
    request: Request,
    days: int = Query(30, ge=1, le=90),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Daily cost breakdown for time-series charts."""
    from sqlalchemy import cast, func
    from sqlalchemy.types import Date

    from src.database.cost_models import ApiCostTracking

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=days)

    rows = (
        db.query(
            cast(ApiCostTracking.recorded_at, Date).label("date"),
            ApiCostTracking.provider,
            func.sum(ApiCostTracking.estimated_cost_usd).label("cost"),
            func.sum(ApiCostTracking.calls).label("calls"),
        )
        .filter(ApiCostTracking.recorded_at >= start_date)
        .group_by("date", ApiCostTracking.provider)
        .order_by("date")
        .all()
    )

    daily: dict[str, dict[str, Any]] = {}
    for date_val, provider, cost, calls in rows:
        date_str = str(date_val)
        if date_str not in daily:
            daily[date_str] = {"date": date_str, "total_cost": 0.0, "providers": {}}
        cost_val = float(cost or 0)
        daily[date_str]["providers"][provider] = {
            "cost_usd": round(cost_val, 6),
            "calls": int(calls or 0),
        }
        daily[date_str]["total_cost"] = round(daily[date_str]["total_cost"] + cost_val, 6)

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat(), "days": days},
        "daily": list(daily.values()),
    }


@router.get("/cost-dashboard/by-provider", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_cost_by_provider(
    request: Request,
    days: int = Query(30, ge=1, le=365),
    provider: str | None = None,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Per-provider cost details with call_type breakdown."""
    from sqlalchemy import func

    from src.database.cost_models import ApiCostTracking

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=days)

    query = db.query(
        ApiCostTracking.provider,
        ApiCostTracking.call_type,
        func.count(ApiCostTracking.id).label("records"),
        func.sum(ApiCostTracking.calls).label("calls"),
        func.sum(ApiCostTracking.tokens_in).label("tokens_in"),
        func.sum(ApiCostTracking.tokens_out).label("tokens_out"),
        func.sum(ApiCostTracking.estimated_cost_usd).label("cost"),
    ).filter(ApiCostTracking.recorded_at >= start_date)

    if provider:
        query = query.filter(ApiCostTracking.provider == provider)

    rows = query.group_by(ApiCostTracking.provider, ApiCostTracking.call_type).all()

    providers: dict[str, dict[str, Any]] = {}
    for prov, call_type, records, calls, tin, tout, cost in rows:
        if prov not in providers:
            providers[prov] = {"total_cost_usd": 0.0, "total_calls": 0, "call_types": []}
        cost_val = float(cost or 0)
        calls_val = int(calls or records or 0)
        providers[prov]["call_types"].append(
            {
                "call_type": call_type,
                "calls": calls_val,
                "tokens_in": int(tin or 0),
                "tokens_out": int(tout or 0),
                "cost_usd": round(cost_val, 6),
            }
        )
        providers[prov]["total_cost_usd"] = round(providers[prov]["total_cost_usd"] + cost_val, 6)
        providers[prov]["total_calls"] += calls_val

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat(), "days": days},
        "providers": providers,
    }


@router.get("/cost-dashboard/vs-revenue", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_cost_vs_revenue(
    request: Request,
    days: int = Query(30, ge=1, le=365),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Cost vs revenue comparison for net margin calculation."""
    from sqlalchemy import func

    from src.database.cost_models import ApiCostTracking

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=days)

    # Total costs from api_cost_tracking
    total_cost = (
        db.query(func.sum(ApiCostTracking.estimated_cost_usd))
        .filter(ApiCostTracking.recorded_at >= start_date)
        .scalar()
    )
    total_cost = float(total_cost or 0)

    # Revenue from Stripe payments table
    revenue = 0.0
    try:
        from src.database.billing_models import Payment

        revenue_result = (
            db.query(func.sum(Payment.amount))
            .filter(
                Payment.created_at >= start_date,
                Payment.status == "succeeded",
            )
            .scalar()
        )
        revenue = float(revenue_result or 0)
    except Exception as e:
        logger.debug(f"Revenue query failed (non-critical): {e}")

    # MRR from billing_metrics if available
    mrr = 0.0
    try:
        from src.database.billing_models import BillingMetrics

        latest = db.query(BillingMetrics).order_by(BillingMetrics.calculated_at.desc()).first()
        if latest and latest.mrr:
            mrr = float(latest.mrr)
    except Exception as e:
        logger.debug(f"MRR query failed (non-critical): {e}")

    net_margin = revenue - total_cost if revenue > 0 else -total_cost
    margin_pct = round((net_margin / revenue) * 100, 1) if revenue > 0 else 0.0

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat(), "days": days},
        "costs": {"total_usd": round(total_cost, 4)},
        "revenue": {"total_usd": round(revenue, 2), "mrr_usd": round(mrr, 2)},
        "margin": {"net_usd": round(net_margin, 2), "margin_pct": margin_pct},
    }


# =============================================================================
# SDLC AGENT MANAGEMENT
# =============================================================================


class SDLCTokenBudgetUpdate(BaseModel):
    """Update token budget for an SDLC agent."""

    token_budget: int | None = Field(None, ge=10_000, le=200_000)


@router.get("/sdlc/agents", tags=["admin-sdlc"])
@limiter.limit("30/minute")
async def sdlc_agents_overview(
    request: Request,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """List all SDLC agents with their config and aggregate run stats."""
    from sqlalchemy import case, func

    from src.database.sdlc_models import SDLCAgentConfig, SDLCAgentRun
    from src.sdlc.context.context_manager import TOKEN_BUDGET

    all_agents = [
        "requirements_agent",
        "design_agent",
        "implementation_agent",
        "backend_agent",
        "frontend_agent",
        "data_agent",
        "finance_agent",
        "test_agent",
        "e2e_agent",
        "security_agent",
        "compliance_agent",
        "review_agent",
        "documentation_agent",
        "deployment_agent",
        "monitoring_agent",
    ]

    configs = db.query(SDLCAgentConfig).all()
    config_map = {c.agent_name: c for c in configs}

    stats = (
        db.query(
            SDLCAgentRun.agent_name,
            func.count(SDLCAgentRun.id).label("total_runs"),
            func.sum(case((SDLCAgentRun.success == True, 1), else_=0)).label(  # noqa: E712
                "successful_runs"
            ),
            func.sum(SDLCAgentRun.input_tokens).label("total_input_tokens"),
            func.sum(SDLCAgentRun.output_tokens).label("total_output_tokens"),
            func.sum(SDLCAgentRun.cost_usd).label("total_cost_usd"),
            func.max(SDLCAgentRun.completed_at).label("last_run_at"),
        )
        .group_by(SDLCAgentRun.agent_name)
        .all()
    )
    stats_map = {s.agent_name: s for s in stats}

    quality_scores: dict[str, list[float]] = {}
    quality_rows = (
        db.query(SDLCAgentRun.agent_name, SDLCAgentRun.self_assessment)
        .filter(SDLCAgentRun.self_assessment.isnot(None))
        .all()
    )
    for row in quality_rows:
        score = None
        if isinstance(row.self_assessment, dict):
            score = row.self_assessment.get("quality_score")
        if score is not None:
            quality_scores.setdefault(row.agent_name, []).append(float(score))
    avg_quality: dict[str, float] = {
        name: sum(scores) / len(scores) for name, scores in quality_scores.items()
    }

    agents = []
    for name in all_agents:
        cfg = config_map.get(name)
        st = stats_map.get(name)
        agents.append(
            {
                "agent_name": name,
                "token_budget": (
                    int(cfg.token_budget) if cfg and cfg.token_budget else TOKEN_BUDGET
                ),
                "has_custom_budget": bool(cfg and cfg.token_budget),
                "prompt_version": cfg.version if cfg else 0,
                "total_runs": st.total_runs if st else 0,
                "successful_runs": st.successful_runs if st else 0,
                "avg_quality_score": (round(avg_quality[name], 1) if name in avg_quality else None),
                "total_input_tokens": st.total_input_tokens if st else 0,
                "total_output_tokens": st.total_output_tokens if st else 0,
                "total_cost_usd": (
                    round(float(st.total_cost_usd), 4) if st and st.total_cost_usd else 0
                ),
                "last_run_at": (st.last_run_at.isoformat() if st and st.last_run_at else None),
            }
        )

    return {"agents": agents, "default_token_budget": TOKEN_BUDGET}


@router.put("/sdlc/agents/{agent_name}/token-budget", tags=["admin-sdlc"])
@limiter.limit("20/minute")
async def sdlc_update_token_budget(
    agent_name: str,
    body: SDLCTokenBudgetUpdate,
    request: Request,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """Update the context token budget for a specific SDLC agent."""
    from src.database.sdlc_models import SDLCAgentConfig
    from src.sdlc.context.context_manager import TOKEN_BUDGET

    config = db.query(SDLCAgentConfig).filter(SDLCAgentConfig.agent_name == agent_name).first()
    if not config:
        config = SDLCAgentConfig(
            agent_name=agent_name,
            system_prompt="",
            token_budget=body.token_budget,
            version=1,
        )
        db.add(config)
    else:
        config.token_budget = body.token_budget

    db.commit()
    db.refresh(config)

    return {
        "agent_name": agent_name,
        "token_budget": int(config.token_budget) if config.token_budget else TOKEN_BUDGET,
        "has_custom_budget": config.token_budget is not None,
    }


@router.get("/sdlc/runs", tags=["admin-sdlc"])
@limiter.limit("30/minute")
async def sdlc_task_runs(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """List SDLC task runs (pipeline executions) with pagination."""
    from sqlalchemy import func

    from src.database.sdlc_models import SDLCTaskRun

    total = db.query(func.count(SDLCTaskRun.id)).scalar() or 0
    runs = (
        db.query(SDLCTaskRun)
        .order_by(SDLCTaskRun.started_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for r in runs:
        items.append(
            {
                "id": r.id,
                "run_id": r.run_id,
                "trigger_source": r.trigger_source.value if r.trigger_source else None,
                "task_description": (r.task_description or "")[:200],
                "deploy_decision": (r.deploy_decision.value if r.deploy_decision else None),
                "git_branch": r.git_branch,
                "total_tokens_used": r.total_tokens_used,
                "total_cost_usd": (round(float(r.total_cost_usd), 4) if r.total_cost_usd else 0),
                "error_message": (r.error_message or "")[:200],
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
        )

    return {
        "runs": items,
        "total": total,
        "pages": max(1, (total + page_size - 1) // page_size),
    }


@router.get("/sdlc/runs/{run_id}", tags=["admin-sdlc"])
@limiter.limit("30/minute")
async def sdlc_task_run_detail(
    run_id: str,
    request: Request,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """Get detailed info for a specific SDLC task run including all agent runs."""
    from src.database.sdlc_models import SDLCAgentRun, SDLCTaskRun

    task_run = db.query(SDLCTaskRun).filter(SDLCTaskRun.run_id == run_id).first()
    if not task_run:
        raise HTTPException(status_code=404, detail="Run not found")

    agent_runs = (
        db.query(SDLCAgentRun)
        .filter(SDLCAgentRun.task_run_id == task_run.id)
        .order_by(SDLCAgentRun.started_at)
        .all()
    )

    agents = []
    for ar in agent_runs:
        agents.append(
            {
                "id": ar.id,
                "agent_name": ar.agent_name,
                "model_used": ar.model_used,
                "invocation_number": ar.invocation_number,
                "input_tokens": ar.input_tokens,
                "output_tokens": ar.output_tokens,
                "cost_usd": round(float(ar.cost_usd), 6) if ar.cost_usd else 0,
                "success": ar.success,
                "error_message": (ar.error_message or "")[:500],
                "self_assessment": ar.self_assessment,
                "tools_called": ar.tools_called or [],
                "memories_injected": ar.memories_injected or [],
                "started_at": ar.started_at.isoformat() if ar.started_at else None,
                "completed_at": ar.completed_at.isoformat() if ar.completed_at else None,
            }
        )

    return {
        "run_id": task_run.run_id,
        "trigger_source": (task_run.trigger_source.value if task_run.trigger_source else None),
        "task_description": task_run.task_description,
        "opus_plan": task_run.opus_plan,
        "deploy_decision": (task_run.deploy_decision.value if task_run.deploy_decision else None),
        "git_branch": task_run.git_branch,
        "git_commit_sha": task_run.git_commit_sha,
        "total_tokens_used": task_run.total_tokens_used,
        "total_cost_usd": (
            round(float(task_run.total_cost_usd), 4) if task_run.total_cost_usd else 0
        ),
        "error_message": task_run.error_message,
        "started_at": task_run.started_at.isoformat() if task_run.started_at else None,
        "completed_at": (task_run.completed_at.isoformat() if task_run.completed_at else None),
        "agent_runs": agents,
    }


@router.get("/sdlc/agent-runs/{agent_name}", tags=["admin-sdlc"])
@limiter.limit("30/minute")
async def sdlc_agent_run_history(
    agent_name: str,
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """Get run history for a specific agent across all pipeline runs."""
    from sqlalchemy import func

    from src.database.sdlc_models import SDLCAgentRun

    total = (
        db.query(func.count(SDLCAgentRun.id)).filter(SDLCAgentRun.agent_name == agent_name).scalar()
        or 0
    )
    runs = (
        db.query(SDLCAgentRun)
        .filter(SDLCAgentRun.agent_name == agent_name)
        .order_by(SDLCAgentRun.started_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for ar in runs:
        quality = (ar.self_assessment or {}).get("quality_score")
        items.append(
            {
                "id": ar.id,
                "task_run_id": ar.task_run_id,
                "invocation_number": ar.invocation_number,
                "input_tokens": ar.input_tokens,
                "output_tokens": ar.output_tokens,
                "cost_usd": round(float(ar.cost_usd), 6) if ar.cost_usd else 0,
                "success": ar.success,
                "quality_score": quality,
                "tools_called": ar.tools_called or [],
                "error_message": (ar.error_message or "")[:200],
                "started_at": ar.started_at.isoformat() if ar.started_at else None,
                "completed_at": ar.completed_at.isoformat() if ar.completed_at else None,
            }
        )

    return {
        "agent_name": agent_name,
        "runs": items,
        "total": total,
        "pages": max(1, (total + page_size - 1) // page_size),
    }


@router.get("/sdlc/processing", tags=["admin-sdlc"])
@limiter.limit("60/minute")
async def sdlc_current_processing(
    request: Request,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
) -> dict[str, Any]:
    """Get currently processing (incomplete) SDLC task runs and their agent status."""
    from src.database.sdlc_models import SDLCAgentRun, SDLCTaskRun

    active_runs = (
        db.query(SDLCTaskRun)
        .filter(SDLCTaskRun.completed_at.is_(None))
        .order_by(SDLCTaskRun.started_at.desc())
        .limit(10)
        .all()
    )

    result = []
    for run in active_runs:
        agent_runs = (
            db.query(SDLCAgentRun)
            .filter(SDLCAgentRun.task_run_id == run.id)
            .order_by(SDLCAgentRun.started_at)
            .all()
        )

        completed_agents = [ar.agent_name for ar in agent_runs if ar.completed_at]
        in_progress_agents = [ar.agent_name for ar in agent_runs if not ar.completed_at]

        elapsed_seconds = None
        if run.started_at:
            elapsed_seconds = (datetime.now(UTC) - run.started_at).total_seconds()

        result.append(
            {
                "run_id": run.run_id,
                "task_description": (run.task_description or "")[:200],
                "trigger_source": (run.trigger_source.value if run.trigger_source else None),
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "elapsed_seconds": (round(elapsed_seconds, 1) if elapsed_seconds else None),
                "completed_agents": completed_agents,
                "in_progress_agents": in_progress_agents,
                "total_agents_completed": len(completed_agents),
                "agent_details": [
                    {
                        "agent_name": ar.agent_name,
                        "status": "completed" if ar.completed_at else "running",
                        "success": ar.success if ar.completed_at else None,
                        "quality_score": (
                            (ar.self_assessment or {}).get("quality_score")
                            if ar.completed_at
                            else None
                        ),
                        "input_tokens": ar.input_tokens,
                        "cost_usd": (round(float(ar.cost_usd), 6) if ar.cost_usd else 0),
                        "started_at": (ar.started_at.isoformat() if ar.started_at else None),
                        "completed_at": (ar.completed_at.isoformat() if ar.completed_at else None),
                    }
                    for ar in agent_runs
                ],
            }
        )

    return {"active_runs": result, "count": len(result)}


# =============================================================================
# Fundamental Analysis Cache Management
# =============================================================================


@router.get("/fundamental-cache")
@limiter.limit("30/minute")
async def list_fundamental_cache(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    stale_only: bool = Query(False),
):
    """List cached fundamental analyses with pagination."""
    from src.services.fundamental_cache import FundamentalAnalysisCache

    query = db.query(FundamentalAnalysisCache).order_by(FundamentalAnalysisCache.updated_at.desc())
    if stale_only:
        query = query.filter(
            (FundamentalAnalysisCache.needs_refresh.is_(True))
            | (FundamentalAnalysisCache.is_stale.is_(True))
        )

    total = query.count()
    items = query.offset(offset).limit(limit).all()

    return {
        "items": [c.to_dict() for c in items],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.get("/fundamental-cache/refresh-queue")
@limiter.limit("30/minute")
async def fundamental_cache_refresh_queue(
    request: Request,
    current_user: User = Depends(require_admin),
    limit: int = Query(100, ge=1, le=500),
):
    """Get tickers that need fundamental analysis refresh."""
    from src.services.fundamental_cache import get_fundamental_cache_service

    svc = get_fundamental_cache_service()
    tickers = svc.get_tickers_needing_refresh(limit=limit)
    return {"tickers": tickers, "count": len(tickers)}


@router.post("/fundamental-cache/{ticker}/refresh")
@limiter.limit("10/minute")
async def mark_fundamental_cache_refresh(
    request: Request,
    ticker: str,
    current_user: User = Depends(require_admin),
):
    """Mark a ticker's fundamental cache for refresh on next analysis cycle."""
    from src.services.fundamental_cache import get_fundamental_cache_service

    svc = get_fundamental_cache_service()
    svc.mark_for_refresh(ticker.upper())
    return {"status": "ok", "ticker": ticker.upper(), "message": "Marked for refresh"}
