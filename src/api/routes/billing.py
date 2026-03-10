"""
Billing API Routes

Provides endpoints for:
- Subscription management
- Credit purchases and balance
- Usage history
- Invoice access
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.api.schemas import (
    BillingSubscriptionActionResponse,
    BillingTiersResponse,
    BillingUsageResponse,
    CreditsCostsResponse,
    CreditsPurchaseResponse,
    InvoiceDetailResponse,
    InvoiceListResponse,
)
from src.database.models import User
from src.services.audit_service import AuditAction, AuditEventCategory, audit_log
from src.services.billing_service import BillingService
from src.services.credit_costs import CREDIT_COSTS

logger = logging.getLogger(__name__)
router = APIRouter()


# =============================================================================
# SCHEMAS
# =============================================================================


class SubscriptionCreate(BaseModel):
    """Subscribe to a tier."""

    tier_id: str = Field(..., description="Tier ID to subscribe to")


class CreditPurchase(BaseModel):
    """Purchase additional credits."""

    amount: int = Field(
        ..., ge=100, le=10000, description="Number of credits to purchase (min 100, max 10000)"
    )


class CreditTransfer(BaseModel):
    """Transfer credits to another user."""

    recipient_email: str = Field(..., description="Email of the recipient")
    amount: int = Field(..., ge=10, le=1000, description="Number of credits to transfer")


# =============================================================================
# RESPONSE MODELS
# =============================================================================


class TierInfo(BaseModel):
    """Subscription tier information."""

    id: str
    name: str
    monthly_price: float = 0
    max_analyses_per_week: int = 0
    live_trading_enabled: bool = False
    features: list[str] = Field(default_factory=list)


class SubscriptionResponse(BaseModel):
    """Response for subscription status."""

    has_subscription: bool
    subscription_id: str | None = None
    tier: TierInfo | None = None
    status: str | None = None
    current_period_start: str | None = None
    current_period_end: str | None = None
    cancel_at_period_end: bool | None = None
    message: str | None = None


class CreditBalanceResponse(BaseModel):
    """Response for credit balance."""

    balance: float
    max_analyses_per_week: int = 1
    used_this_month: float = 0
    lifetime_purchased: float = 0
    lifetime_consumed: float = 0
    is_low_balance: bool = False
    subscription_tier: str = "Free"


# =============================================================================
# SUBSCRIPTION MANAGEMENT
# =============================================================================


@router.get("/subscription", response_model=SubscriptionResponse)
def get_subscription(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get current subscription details."""
    billing = BillingService(db)
    subscription = billing.get_subscription(current_user.id)

    if not subscription:
        return {
            "has_subscription": False,
            "tier": None,
            "message": "No active subscription. You're on the free tier.",
        }

    return {
        "has_subscription": True,
        "subscription_id": str(subscription.subscription_id),
        "tier": {
            "id": str(subscription.tier_id),
            "name": subscription.tier.name if subscription.tier else "Unknown",
            "monthly_price": float(subscription.tier.price_monthly) if subscription.tier else 0,
            "max_analyses_per_week": subscription.tier.max_analyses_per_week
            if subscription.tier
            else 0,
            "live_trading_enabled": subscription.tier.live_trading_enabled
            if subscription.tier
            else False,
            "features": subscription.tier.features if subscription.tier else [],
        }
        if subscription.tier
        else None,
        "status": subscription.status,
        "current_period_start": subscription.current_period_start.isoformat()
        if subscription.current_period_start
        else None,
        "current_period_end": subscription.current_period_end.isoformat()
        if subscription.current_period_end
        else None,
        "cancel_at_period_end": subscription.cancel_at_period_end,
    }


@router.get("/tiers", response_model=BillingTiersResponse)
def list_tiers(db: Session = Depends(get_db)):
    """List all available subscription tiers."""
    from src.database.billing_models import SubscriptionTier

    tiers = (
        db.query(SubscriptionTier)
        .filter(SubscriptionTier.is_active.is_(True))
        .order_by(SubscriptionTier.price_monthly)
        .all()
    )

    def _credits_per_month(tier: SubscriptionTier) -> int:
        """Derive monthly credits from the tier's weekly analysis limit."""
        if tier.max_analyses_per_week is None or tier.max_analyses_per_week <= 0:
            # Unlimited tier → 10,000 monthly credits
            return 10000
        # Each analysis ≈ 5 credits × 4 weeks/month
        return tier.max_analyses_per_week * 5 * 4

    def _features_to_list(raw: dict | list | None) -> list[str]:
        """Convert features JSON (dict or list) into a display-ready string list.

        The DB column ``features`` is ``Column(JSON, default=dict)`` so it may
        be stored as either a dict ({"portfolios": 3}) or a list
        (["3 portfolios"]).  The frontend expects ``string[]``.
        """
        if raw is None:
            return []
        if isinstance(raw, list):
            return [str(item) for item in raw]
        if isinstance(raw, dict):
            labels: list[str] = []
            for key, value in raw.items():
                label = key.replace("_", " ").title()
                if isinstance(value, bool):
                    if value:
                        labels.append(label)
                elif isinstance(value, int | float):
                    if value == -1:
                        labels.append(f"Unlimited {label}")
                    else:
                        labels.append(f"{int(value)} {label}")
                else:
                    labels.append(f"{label}: {value}")
            return labels
        return []

    return {
        "tiers": [
            {
                "id": str(tier.tier_id),
                "name": tier.name,
                "description": tier.description,
                "monthly_price": float(tier.price_monthly),
                "yearly_price": float(tier.price_yearly)
                if tier.price_yearly
                else float(tier.price_monthly) * 12 * 0.8,
                "credits_per_month": _credits_per_month(tier),
                "max_analyses_per_week": tier.max_analyses_per_week,
                "live_trading_enabled": tier.live_trading_enabled,
                "features": _features_to_list(tier.features),
                "popular": bool(getattr(tier, "is_highlighted", False)),
            }
            for tier in tiers
        ]
    }


@router.post("/subscription", response_model=BillingSubscriptionActionResponse, status_code=201)
@limiter.limit("5/minute")
def create_subscription(
    subscription: SubscriptionCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Create or update subscription.

    Returns a Stripe checkout URL for payment.
    """
    billing = BillingService(db)

    # Check for existing subscription
    existing = billing.get_subscription(current_user.id)
    if existing and existing.status == "active":
        return {
            "message": "Already have an active subscription. Use /subscription/change to switch tiers.",
            "current_tier": existing.tier.name if existing.tier else "Unknown",
        }

    # Validate tier exists
    from src.database.billing_models import SubscriptionTier

    tier = (
        db.query(SubscriptionTier)
        .filter(SubscriptionTier.tier_id == int(subscription.tier_id))
        .first()
    )
    if not tier:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Subscription tier not found"
        )

    # Create subscription via billing service
    try:
        sub, client_secret = billing.create_subscription(
            user_id=current_user.id,
            tier_id=int(subscription.tier_id),
        )

        audit_log(
            category=AuditEventCategory.BILLING,
            action=AuditAction.SUBSCRIPTION_CREATED,
            user_id=str(current_user.id),
            username=current_user.username,
            ip_address=request.client.host if request.client else None,
            resource_type="subscription",
            resource_id=str(sub.subscription_id),
            details={
                "tier_id": int(subscription.tier_id),
                "tier_name": tier.name,
                "price_monthly": float(tier.price_monthly),
            },
        )

        return {
            "subscription_id": str(sub.subscription_id),
            "tier": tier.name,
            "price": float(tier.price_monthly),
            "client_secret": client_secret,
        }
    except Exception as e:
        logger.error(f"Failed to create checkout session: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to initiate checkout"
        )


@router.post("/subscription/cancel", response_model=BillingSubscriptionActionResponse)
@limiter.limit("5/minute")
def cancel_subscription(
    request: Request,
    immediate: bool = Query(False, description="Cancel immediately vs at period end"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cancel current subscription."""
    billing = BillingService(db)
    subscription = billing.get_subscription(current_user.id)

    if not subscription:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No active subscription to cancel"
        )

    try:
        _result = billing.cancel_subscription(current_user.id, immediately=immediate)

        audit_log(
            category=AuditEventCategory.BILLING,
            action=AuditAction.SUBSCRIPTION_CANCELLED,
            user_id=str(current_user.id),
            username=current_user.username,
            ip_address=request.client.host if request.client else None,
            resource_type="subscription",
            resource_id=str(subscription.subscription_id),
            details={
                "immediate": immediate,
                "tier": subscription.tier.name if subscription.tier else None,
            },
        )

        if immediate:
            return {"message": "Subscription cancelled immediately", "status": "cancelled"}
        else:
            return {
                "message": "Subscription will cancel at end of billing period",
                "cancel_at": subscription.current_period_end.isoformat()
                if subscription.current_period_end
                else None,
            }
    except Exception as e:
        logger.error(f"Failed to cancel subscription: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel subscription",
        )


# =============================================================================
# CREDIT MANAGEMENT
# =============================================================================


@router.get("/credits", response_model=CreditBalanceResponse)
def get_credit_balance(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Get current credit balance and usage summary."""
    billing = BillingService(db)

    # Get credit account
    credits = billing.get_or_create_credits(current_user.id)
    subscription = billing.get_subscription(current_user.id)

    # Get this month's transactions to calculate usage

    month_start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    transactions = billing.get_credit_transactions(
        current_user.id, limit=500, transaction_type="usage"
    )
    used_this_month = 0.0
    if transactions:
        for t in transactions:
            if t.created_at:
                ts = t.created_at
                # Ensure timezone-aware for comparison
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=UTC)
                if ts >= month_start:
                    used_this_month += float(t.amount)

    # Calculate weekly allowance from tier
    max_analyses_per_week = 1  # Free tier default
    if subscription and subscription.tier:
        max_analyses_per_week = subscription.tier.max_analyses_per_week

    return {
        "balance": float(credits.balance),
        "max_analyses_per_week": max_analyses_per_week,
        "used_this_month": used_this_month,
        "lifetime_purchased": float(credits.lifetime_purchased),
        "lifetime_consumed": float(credits.lifetime_consumed),
        "is_low_balance": credits.is_low_balance(),
        "subscription_tier": subscription.tier.name
        if subscription and subscription.tier
        else "Free",
    }


@router.post("/credits/purchase", response_model=CreditsPurchaseResponse)
@limiter.limit("5/minute")
def purchase_credits(
    purchase: CreditPurchase,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Purchase additional credits (à la carte).

    Pricing:
    - 100 credits: $5
    - 500 credits: $20 (20% discount)
    - 1000 credits: $35 (30% discount)
    - 5000 credits: $150 (40% discount)
    """
    # Calculate price based on quantity
    if purchase.amount <= 100:
        price = 5
        unit_price = 0.05
    elif purchase.amount <= 500:
        price = purchase.amount * 0.04  # $0.04 per credit
        unit_price = 0.04
    elif purchase.amount <= 1000:
        price = purchase.amount * 0.035  # $0.035 per credit
        unit_price = 0.035
    else:
        price = purchase.amount * 0.03  # $0.03 per credit
        unit_price = 0.03

    billing = BillingService(db)

    try:
        client_secret, error = billing.purchase_credits(
            user_id=current_user.id,
            amount=purchase.amount,
        )

        if error:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error,
            )

        audit_log(
            category=AuditEventCategory.BILLING,
            action=AuditAction.CREDITS_ADDED,
            user_id=str(current_user.id),
            username=current_user.username,
            ip_address=request.client.host if request.client else None,
            resource_type="credits",
            details={
                "amount": purchase.amount,
                "price_usd": price,
                "unit_price": unit_price,
                "method": "purchase",
            },
        )

        return {
            "client_secret": client_secret,
            "credits": purchase.amount,
            "price": price,
            "unit_price": unit_price,
            "savings_percent": max(0, (1 - unit_price / 0.05) * 100),
        }
    except Exception as e:
        logger.error(f"Failed to create credit purchase: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initiate credit purchase",
        )


@router.get("/credits/costs", response_model=CreditsCostsResponse)
def get_credit_costs():
    """Get the cost of all actions in credits."""
    # Group by category
    costs_by_category = {}
    for action_id, cost_def in CREDIT_COSTS.items():
        category = cost_def.category.value
        if category not in costs_by_category:
            costs_by_category[category] = []
        costs_by_category[category].append(
            {
                "action": action_id,
                "name": cost_def.name,
                "cost": cost_def.base_cost,
                "description": cost_def.description,
            }
        )

    # Sort each category by cost
    for category in costs_by_category:
        costs_by_category[category].sort(key=lambda x: x["cost"])

    return {
        "categories": costs_by_category,
        "category_info": {
            "free": {"description": "Free actions included with any account", "max_cost": 0},
            "basic": {"description": "Basic actions with minimal cost", "max_cost": 2},
            "analysis": {"description": "Analysis and research actions", "max_cost": 5},
            "trading": {"description": "Trading-related actions", "max_cost": 5},
            "compute_heavy": {"description": "Computationally intensive actions", "max_cost": 15},
            "premium": {"description": "Premium features with highest cost", "max_cost": 25},
        },
    }


# =============================================================================
# USAGE HISTORY
# =============================================================================


@router.get("/usage", response_model=BillingUsageResponse)
def get_usage_history(
    days: int = Query(30, ge=1, le=365, description="Number of days of history"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get credit usage history."""
    from datetime import timedelta

    billing = BillingService(db)
    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=days)
    # Use naive start_date for comparison — DB timestamps may be naive
    start_date_naive = start_date.replace(tzinfo=None)

    transactions = billing.get_credit_transactions(user_id=current_user.id, limit=200)

    # Filter to date range and convert to dicts
    usage = [
        {
            "id": str(t.transaction_id),
            "action": t.transaction_type,
            "credits": float(t.amount),
            "type": t.transaction_type,
            "description": t.description,
            "timestamp": t.created_at.isoformat() if t.created_at else None,
        }
        for t in (transactions or [])
        if t.created_at and t.created_at.replace(tzinfo=None) >= start_date_naive
    ]

    return {
        "period": {"start": start_date.isoformat(), "end": end_date.isoformat(), "days": days},
        "usage": usage,
        "total_credits_used": sum(u["credits"] for u in usage),
    }


# =============================================================================
# INVOICES
# =============================================================================


@router.get("/invoices", response_model=InvoiceListResponse)
def list_invoices(
    limit: int = Query(10, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List recent invoices."""
    # Invoices are managed through Stripe — return credit transactions as a proxy
    billing = BillingService(db)
    transactions = billing.get_credit_transactions(
        user_id=current_user.id, limit=limit, transaction_type="purchase"
    )

    invoice_list = [
        {
            "id": str(t.transaction_id),
            "date": t.created_at.isoformat() if t.created_at else None,
            "amount": float(t.amount),
            "status": "paid",
            "pdf_url": None,
            "description": t.description or "Credit purchase",
        }
        for t in (transactions or [])
    ]
    return {"invoices": invoice_list, "count": len(invoice_list)}


@router.get("/invoices/{invoice_id}", response_model=InvoiceDetailResponse)
def get_invoice(
    invoice_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Get specific invoice details."""
    from src.database.billing_models import CreditTransaction

    transaction = (
        db.query(CreditTransaction)
        .filter(
            CreditTransaction.transaction_id == int(invoice_id),
            CreditTransaction.user_id == current_user.id,
        )
        .first()
    )

    if not transaction:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    return {
        "id": str(transaction.transaction_id),
        "number": f"INV-{transaction.transaction_id:06d}",
        "date": transaction.created_at.isoformat() if transaction.created_at else None,
        "amount": float(transaction.amount),
        "status": "paid",
        "pdf_url": None,
        "line_items": [
            {
                "description": transaction.description or transaction.transaction_type or "Credits",
                "amount": float(transaction.amount),
                "quantity": 1,
            }
        ],
    }
