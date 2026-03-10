"""
Billing and Subscription Database Models

Provides:
- Subscription tiers (admin-configurable)
- User subscriptions with Stripe integration
- Compute credits system (performance-based)
- Promotional discounts
- Payment history and invoicing
- Billing metrics for admin dashboard

Note: All datetime defaults use timezone-aware UTC (Python 3.12+ compatible).
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from src.database.connection import JSONB as JSON
from src.database.connection import Base


def utc_now():
    """Return current UTC time (timezone-aware). Use instead of utc_now()."""
    return datetime.now(UTC)


class SubscriptionTier(Base):
    """
    Subscription tier configuration (admin-managed).

    Tiers define pricing and feature access levels.
    """

    __tablename__ = "subscription_tiers"

    tier_id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False)  # "Free", "Starter", "Professional"
    description = Column(Text, nullable=True)

    # Pricing
    price_monthly = Column(Numeric(12, 2), nullable=False, default=0.0)  # DB-001: USD per month
    price_yearly = Column(Numeric(12, 2), nullable=True)  # DB-001: USD per year (discounted)
    stripe_price_id_monthly = Column(String(255), nullable=True)  # Stripe price ID
    stripe_price_id_yearly = Column(String(255), nullable=True)

    # Feature limits
    max_analyses_per_week = Column(Integer, default=1)  # -1 = unlimited
    max_portfolios = Column(Integer, default=1)
    max_watchlist_items = Column(Integer, default=10)

    # Feature flags
    paper_trading_enabled = Column(Boolean, default=False)
    live_trading_enabled = Column(Boolean, default=False)
    api_access_enabled = Column(Boolean, default=False)
    advanced_analytics_enabled = Column(Boolean, default=False)
    priority_support = Column(Boolean, default=False)

    # Full features JSON for extensibility
    features = Column(JSON, default=dict)

    # Display
    display_order = Column(Integer, default=0)  # For UI ordering
    badge_text = Column(String(50), nullable=True)  # e.g., "Most Popular"
    is_highlighted = Column(Boolean, default=False)

    # Status
    is_active = Column(Boolean, default=True)
    is_public = Column(Boolean, default=True)  # Show in pricing page

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    subscriptions = relationship("Subscription", back_populates="tier")

    __table_args__ = (
        Index("ix_subscription_tiers_name", "name"),
        Index("ix_subscription_tiers_active", "is_active"),
        CheckConstraint("price_monthly >= 0", name="ck_price_monthly_positive"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<SubscriptionTier(name='{self.name}', price=${self.price_monthly})>"

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for API responses."""
        return {
            "tier_id": self.tier_id,
            "name": self.name,
            "description": self.description,
            "price_monthly": self.price_monthly,
            "price_yearly": self.price_yearly,
            "max_analyses_per_week": self.max_analyses_per_week,
            "max_portfolios": self.max_portfolios,
            "paper_trading_enabled": self.paper_trading_enabled,
            "live_trading_enabled": self.live_trading_enabled,
            "api_access_enabled": self.api_access_enabled,
            "features": self.features,
            "badge_text": self.badge_text,
            "is_highlighted": self.is_highlighted,
        }


class Subscription(Base):
    """
    User subscription record.

    Links user to their subscription tier with billing cycle tracking.
    """

    __tablename__ = "subscriptions"

    subscription_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    tier_id = Column(
        Integer,
        ForeignKey("subscription_tiers.tier_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Stripe integration
    stripe_subscription_id = Column(String(255), unique=True, nullable=True)
    stripe_customer_id = Column(String(255), nullable=True)

    # Status
    status = Column(String(50), default="active")  # active, trialing, past_due, cancelled, paused

    # Billing cycle
    billing_cycle = Column(String(20), default="monthly")  # monthly, yearly
    current_period_start = Column(DateTime(timezone=True), nullable=True)
    current_period_end = Column(DateTime(timezone=True), nullable=True)

    # Trial
    trial_start = Column(DateTime(timezone=True), nullable=True)
    trial_end = Column(DateTime(timezone=True), nullable=True)
    is_trial = Column(Boolean, default=False)

    # Cancellation
    cancel_at_period_end = Column(Boolean, default=False)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    cancellation_reason = Column(Text, nullable=True)

    # Usage tracking (for current period)
    analyses_used_this_week = Column(Integer, default=0)
    week_reset_at = Column(DateTime(timezone=True), default=utc_now)

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    user = relationship("User", back_populates="subscription")
    tier = relationship("SubscriptionTier", back_populates="subscriptions", lazy="joined")
    payments = relationship("Payment", back_populates="subscription", cascade="all, delete-orphan")
    discount_applications = relationship("DiscountApplication", back_populates="subscription")

    __table_args__ = (
        Index("ix_subscriptions_user_id", "user_id"),
        Index("ix_subscriptions_status", "status"),
        Index("ix_subscriptions_stripe_subscription_id", "stripe_subscription_id"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<Subscription(user_id={self.user_id}, tier_id={self.tier_id}, status='{self.status}')>"

    def is_active(self) -> bool:
        """Check if subscription is active."""
        return self.status in ("active", "trialing")

    def can_analyze(self) -> bool:
        """Check if user can perform analysis."""
        if not self.is_active():
            return False
        if self.tier.max_analyses_per_week == -1:
            return True  # Unlimited
        return self.analyses_used_this_week < self.tier.max_analyses_per_week

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "subscription_id": self.subscription_id,
            "user_id": self.user_id,
            "tier_id": self.tier_id,
            "tier_name": self.tier.name if self.tier else None,
            "status": self.status,
            "billing_cycle": self.billing_cycle,
            "current_period_end": self.current_period_end.isoformat()
            if self.current_period_end
            else None,
            "is_trial": self.is_trial,
            "trial_end": self.trial_end.isoformat() if self.trial_end else None,
            "cancel_at_period_end": self.cancel_at_period_end,
            "analyses_used_this_week": self.analyses_used_this_week,
        }


class ComputeCredit(Base):
    """
    User's compute credit balance.

    Credits are consumed when trades are profitable:
    - Profitable trade: Deduct $1 credit per $10 profit
    - Unprofitable trade: No deduction
    """

    __tablename__ = "compute_credits"

    credit_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )

    # Balance
    balance = Column(Numeric(14, 2), default=0.0)  # DB-001: Current credit balance (USD)

    # Lifetime stats
    lifetime_purchased = Column(Numeric(14, 2), default=0.0)  # DB-001: Total ever purchased
    lifetime_consumed = Column(Numeric(14, 2), default=0.0)  # DB-001: Total ever consumed
    lifetime_bonus = Column(Numeric(14, 2), default=0.0)  # DB-001: Total bonus credits received

    # Timestamps
    last_purchase_at = Column(DateTime(timezone=True), nullable=True)
    last_consumed_at = Column(DateTime(timezone=True), nullable=True)

    # Low balance warning threshold
    low_balance_threshold = Column(Numeric(12, 2), default=5.0)  # DB-001
    low_balance_notified_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    user = relationship("User", back_populates="compute_credits")
    transactions = relationship(
        "CreditTransaction", back_populates="credit_account", cascade="all, delete-orphan"
    )
    purchases = relationship("CreditPurchase", back_populates="credit_account")

    __table_args__ = (
        Index("ix_compute_credits_user_id", "user_id"),
        CheckConstraint("balance >= 0", name="ck_credit_balance_non_negative"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<ComputeCredit(user_id={self.user_id}, balance=${self.balance:.2f})>"

    def is_low_balance(self) -> bool:
        """Check if balance is below threshold."""
        return self.balance < self.low_balance_threshold

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "credit_id": self.credit_id,
            "user_id": self.user_id,
            "balance": self.balance,
            "lifetime_purchased": self.lifetime_purchased,
            "lifetime_consumed": self.lifetime_consumed,
            "lifetime_bonus": self.lifetime_bonus,
            "is_low_balance": self.is_low_balance(),
        }


class CreditTransaction(Base):
    """
    Individual credit transaction (deduction, purchase, bonus, refund).

    Tracks every credit balance change for audit trail.
    """

    __tablename__ = "credit_transactions"

    transaction_id = Column(Integer, primary_key=True, autoincrement=True)
    credit_id = Column(
        Integer,
        ForeignKey("compute_credits.credit_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    # Transaction type
    transaction_type = Column(
        String(50), nullable=False
    )  # 'deduction', 'purchase', 'bonus', 'refund', 'adjustment'

    # Amount (positive for additions, stored as positive for deductions too - use type to determine)
    amount = Column(Numeric(14, 2), nullable=False)  # DB-001
    balance_before = Column(Numeric(14, 2), nullable=False)  # DB-001
    balance_after = Column(Numeric(14, 2), nullable=False)  # DB-001

    # Trade linkage (for deductions)
    trade_id = Column(Integer, nullable=True)  # Reference to trade table
    trade_profit = Column(
        Numeric(14, 2), nullable=True
    )  # DB-001: The profit that triggered deduction
    credit_rate = Column(
        Numeric(8, 4), nullable=True
    )  # DB-001: Rate used (e.g., 0.10 = $1 per $10 profit)

    # Purchase linkage
    purchase_id = Column(
        Integer,
        ForeignKey("credit_purchases.purchase_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Extra data
    description = Column(String(255), nullable=True)
    extra_data = Column(JSON, default=dict)  # Renamed from 'metadata' (reserved in SQLAlchemy)

    created_at = Column(DateTime(timezone=True), default=utc_now)

    # Relationships
    credit_account = relationship("ComputeCredit", back_populates="transactions")
    user = relationship("User", back_populates="credit_transactions")
    purchase = relationship("CreditPurchase", back_populates="transaction")

    __table_args__ = (
        Index("ix_credit_transactions_user_id", "user_id"),
        Index("ix_credit_transactions_type", "transaction_type"),
        Index("ix_credit_transactions_created_at", "created_at"),
        Index("ix_credit_transactions_trade_id", "trade_id"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<CreditTransaction(type='{self.transaction_type}', amount=${self.amount:.2f})>"

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "transaction_id": self.transaction_id,
            "transaction_type": self.transaction_type,
            "amount": self.amount,
            "balance_before": self.balance_before,
            "balance_after": self.balance_after,
            "trade_id": self.trade_id,
            "trade_profit": self.trade_profit,
            "description": self.description,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class CreditPurchase(Base):
    """
    Credit purchase transaction.

    Records one-time credit purchases via Stripe.
    """

    __tablename__ = "credit_purchases"

    purchase_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    credit_id = Column(
        Integer,
        ForeignKey("compute_credits.credit_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Stripe
    stripe_payment_intent_id = Column(String(255), unique=True, nullable=True)
    stripe_charge_id = Column(String(255), nullable=True)

    # Amounts
    credits_amount = Column(Numeric(12, 2), nullable=False)  # DB-001: Credits purchased
    amount_paid = Column(Numeric(12, 2), nullable=False)  # DB-001: USD paid
    discount_amount = Column(Numeric(12, 2), default=0.0)  # DB-001: Any discount applied

    # Status
    status = Column(String(50), default="pending")  # pending, completed, failed, refunded

    # Metadata
    payment_method = Column(String(100), nullable=True)  # card, bank_transfer
    receipt_url = Column(String(500), nullable=True)

    completed_at = Column(DateTime(timezone=True), nullable=True)
    refunded_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    user = relationship("User", back_populates="credit_purchases")
    credit_account = relationship("ComputeCredit", back_populates="purchases")
    transaction = relationship("CreditTransaction", back_populates="purchase", uselist=False)

    __table_args__ = (
        Index("ix_credit_purchases_user_id", "user_id"),
        Index("ix_credit_purchases_status", "status"),
        Index("ix_credit_purchases_stripe_payment_intent_id", "stripe_payment_intent_id"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<CreditPurchase(user_id={self.user_id}, credits=${self.credits_amount:.2f}, status='{self.status}')>"


class Payment(Base):
    """
    Subscription payment transaction.

    Records recurring subscription payments and one-time purchases.
    """

    __tablename__ = "payments"

    payment_id = Column(Integer, primary_key=True, autoincrement=True)
    subscription_id = Column(
        Integer, ForeignKey("subscriptions.subscription_id", ondelete="SET NULL"), nullable=True
    )
    credit_purchase_id = Column(
        Integer, ForeignKey("credit_purchases.purchase_id", ondelete="SET NULL"), nullable=True
    )
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    # Payment type
    payment_type = Column(
        String(50), default="subscription"
    )  # subscription, credit_purchase, one_time

    # Stripe
    stripe_payment_intent_id = Column(String(255), unique=True, nullable=True)
    stripe_invoice_id = Column(String(255), unique=True, nullable=True)
    stripe_charge_id = Column(String(255), nullable=True)

    # Invoice
    invoice_number = Column(String(50), unique=True, nullable=True)
    invoice_pdf_url = Column(String(500), nullable=True)
    hosted_invoice_url = Column(String(500), nullable=True)

    # Amounts
    amount = Column(Numeric(12, 2), nullable=False)  # DB-001: Final amount charged
    subtotal = Column(Numeric(12, 2), nullable=False)  # DB-001: Before discounts
    discount_amount = Column(Numeric(12, 2), default=0.0)  # DB-001
    tax_amount = Column(Numeric(12, 2), default=0.0)  # DB-001

    currency = Column(String(3), default="usd")

    # Billing period
    billing_period_start = Column(DateTime(timezone=True), nullable=False)
    billing_period_end = Column(DateTime(timezone=True), nullable=False)

    # Status
    status = Column(
        String(50), default="pending"
    )  # pending, succeeded, failed, refunded, partially_refunded
    failure_reason = Column(String(255), nullable=True)

    # Payment method
    payment_method_type = Column(String(50), nullable=True)  # card, bank_transfer
    payment_method_last4 = Column(String(4), nullable=True)  # Last 4 digits of card
    payment_method_brand = Column(String(50), nullable=True)  # visa, mastercard

    # Timestamps
    paid_at = Column(DateTime(timezone=True), nullable=True)
    refunded_at = Column(DateTime(timezone=True), nullable=True)
    refund_amount = Column(Numeric(12, 2), default=0.0)  # DB-001
    refund_reason = Column(String(255), nullable=True)

    # Dispute tracking
    dispute_id = Column(String(255), nullable=True)  # Stripe dispute ID
    dispute_status = Column(
        String(50), nullable=True
    )  # warning_needs_response, needs_response, won, lost
    dispute_reason = Column(
        String(100), nullable=True
    )  # duplicate, fraudulent, product_not_received, etc.
    dispute_created_at = Column(DateTime(timezone=True), nullable=True)
    dispute_evidence_due_by = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    subscription = relationship("Subscription", back_populates="payments")
    user = relationship("User", back_populates="payments")
    discount_application = relationship(
        "DiscountApplication", back_populates="payment", uselist=False
    )

    __table_args__ = (
        Index("ix_payments_user_id", "user_id"),
        Index("ix_payments_subscription_id", "subscription_id"),
        Index("ix_payments_credit_purchase_id", "credit_purchase_id"),
        Index("ix_payments_status", "status"),
        Index("ix_payments_payment_type", "payment_type"),
        Index("ix_payments_paid_at", "paid_at"),
        Index("ix_payments_stripe_invoice_id", "stripe_invoice_id"),
        Index("ix_payments_dispute_id", "dispute_id"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<Payment(id={self.payment_id}, amount=${self.amount:.2f}, status='{self.status}')>"

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "payment_id": self.payment_id,
            "invoice_number": self.invoice_number,
            "amount": self.amount,
            "discount_amount": self.discount_amount,
            "status": self.status,
            "billing_period_start": self.billing_period_start.isoformat()
            if self.billing_period_start
            else None,
            "billing_period_end": self.billing_period_end.isoformat()
            if self.billing_period_end
            else None,
            "paid_at": self.paid_at.isoformat() if self.paid_at else None,
            "payment_method_brand": self.payment_method_brand,
            "payment_method_last4": self.payment_method_last4,
            "invoice_pdf_url": self.invoice_pdf_url,
        }


class PromotionalDiscount(Base):
    """
    Promotional discount codes (admin-managed).

    Can be percentage or fixed amount, with usage limits.
    """

    __tablename__ = "promotional_discounts"

    discount_id = Column(Integer, primary_key=True, autoincrement=True)

    # Code
    code = Column(String(50), unique=True, nullable=False)  # e.g., "LAUNCH20", "SUMMER2024"
    description = Column(String(255), nullable=True)

    # Discount details
    discount_type = Column(String(20), nullable=False)  # 'percentage', 'fixed'
    discount_value = Column(
        Numeric(12, 2), nullable=False
    )  # DB-001: 20 (for 20%) or 10.00 (for $10 off)

    # Applicability
    applies_to = Column(String(50), default="subscription")  # 'subscription', 'credits', 'all'
    tier_id = Column(
        Integer, ForeignKey("subscription_tiers.tier_id", ondelete="SET NULL"), nullable=True
    )  # NULL = all tiers
    min_purchase = Column(Numeric(12, 2), nullable=True)  # DB-001: Minimum purchase amount

    # Stripe coupon
    stripe_coupon_id = Column(String(255), nullable=True)

    # Duration
    duration = Column(String(20), default="once")  # 'once', 'repeating', 'forever'
    duration_months = Column(Integer, nullable=True)  # For 'repeating'

    # Limits
    max_redemptions = Column(Integer, nullable=True)  # NULL = unlimited
    times_redeemed = Column(Integer, default=0)
    max_per_user = Column(Integer, default=1)  # How many times one user can use

    # Validity
    valid_from = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    valid_until = Column(DateTime(timezone=True), nullable=False)
    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    created_by = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )  # Admin who created

    # Relationships
    applications = relationship("DiscountApplication", back_populates="discount")
    applicable_tier = relationship("SubscriptionTier")

    __table_args__ = (
        Index("ix_promotional_discounts_code", "code"),
        Index("ix_promotional_discounts_active", "is_active"),
        Index("ix_promotional_discounts_valid_until", "valid_until"),
        CheckConstraint("discount_value > 0", name="ck_discount_value_positive"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<PromotionalDiscount(code='{self.code}', value={self.discount_value})>"

    def is_valid(self) -> bool:
        """Check if discount is currently valid."""
        now = utc_now()
        return (
            self.is_active
            and self.valid_from <= now <= self.valid_until
            and (self.max_redemptions is None or self.times_redeemed < self.max_redemptions)
        )

    def calculate_discount(self, amount: float) -> float:
        """Calculate discount amount for given purchase."""
        if self.discount_type == "percentage":
            return amount * (self.discount_value / 100)
        else:  # fixed
            return min(self.discount_value, amount)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "discount_id": self.discount_id,
            "code": self.code,
            "description": self.description,
            "discount_type": self.discount_type,
            "discount_value": self.discount_value,
            "applies_to": self.applies_to,
            "duration": self.duration,
            "duration_months": self.duration_months,
            "max_redemptions": self.max_redemptions,
            "times_redeemed": self.times_redeemed,
            "valid_from": self.valid_from.isoformat() if self.valid_from else None,
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
            "is_active": self.is_active,
            "is_valid": self.is_valid(),
        }


class DiscountApplication(Base):
    """
    Record of discount code usage.

    Tracks which discounts were applied to which subscriptions/payments.
    """

    __tablename__ = "discount_applications"

    application_id = Column(Integer, primary_key=True, autoincrement=True)
    discount_id = Column(
        Integer, ForeignKey("promotional_discounts.discount_id", ondelete="CASCADE"), nullable=False
    )
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    subscription_id = Column(
        Integer,
        ForeignKey("subscriptions.subscription_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    payment_id = Column(
        Integer, ForeignKey("payments.payment_id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Discount applied
    discount_amount = Column(Numeric(12, 2), nullable=False)  # DB-001: Actual amount discounted
    original_amount = Column(
        Numeric(12, 2), nullable=False
    )  # DB-001: Original price before discount

    applied_at = Column(DateTime(timezone=True), default=utc_now)

    # Relationships
    discount = relationship("PromotionalDiscount", back_populates="applications")
    user = relationship("User", back_populates="discount_applications")
    subscription = relationship("Subscription", back_populates="discount_applications")
    payment = relationship("Payment", back_populates="discount_application")

    __table_args__ = (
        Index("ix_discount_applications_user_id", "user_id"),
        Index("ix_discount_applications_discount_id", "discount_id"),
        {"extend_existing": True},
    )


class BillingMetrics(Base):
    """
    Aggregated billing metrics for admin dashboard.

    Calculated periodically (daily/monthly) for reporting.
    """

    __tablename__ = "billing_metrics"

    metric_id = Column(Integer, primary_key=True, autoincrement=True)

    # Period
    period_type = Column(String(20), nullable=False)  # 'daily', 'monthly'
    period_start = Column(DateTime(timezone=True), nullable=False)
    period_end = Column(DateTime(timezone=True), nullable=False)

    # Revenue metrics
    mrr = Column(Numeric(14, 2), default=0.0)  # DB-001: Monthly Recurring Revenue
    arr = Column(Numeric(14, 2), default=0.0)  # DB-001: Annual Recurring Revenue
    total_revenue = Column(Numeric(14, 2), default=0.0)  # DB-001: All revenue including credits
    subscription_revenue = Column(Numeric(14, 2), default=0.0)  # DB-001
    credit_revenue = Column(Numeric(14, 2), default=0.0)  # DB-001

    # Subscription metrics
    total_subscriptions = Column(Integer, default=0)
    active_subscriptions = Column(Integer, default=0)
    trialing_subscriptions = Column(Integer, default=0)
    new_subscriptions = Column(Integer, default=0)
    cancelled_subscriptions = Column(Integer, default=0)
    churned_subscriptions = Column(Integer, default=0)

    # Rates
    churn_rate = Column(Float, default=0.0)  # Percentage
    conversion_rate = Column(Float, default=0.0)  # Trial to paid

    # Credit metrics
    credits_sold = Column(Numeric(14, 2), default=0.0)  # DB-001
    credits_consumed = Column(Numeric(14, 2), default=0.0)  # DB-001
    avg_credit_balance = Column(Numeric(14, 2), default=0.0)  # DB-001

    # Tier breakdown (JSON)
    tier_breakdown = Column(JSON, default=dict)  # {"Free": 100, "Starter": 50, ...}

    # Customer metrics
    total_customers = Column(Integer, default=0)
    paying_customers = Column(Integer, default=0)
    avg_revenue_per_user = Column(Numeric(12, 2), default=0.0)  # DB-001: ARPU
    customer_lifetime_value = Column(Numeric(12, 2), default=0.0)  # DB-001: LTV estimate

    calculated_at = Column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (
        Index("ix_billing_metrics_period", "period_type", "period_start"),
        UniqueConstraint("period_type", "period_start", name="uq_billing_metrics_period"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<BillingMetrics(period={self.period_type}, mrr=${self.mrr:.2f})>"

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "period_type": self.period_type,
            "period_start": self.period_start.isoformat() if self.period_start else None,
            "period_end": self.period_end.isoformat() if self.period_end else None,
            "mrr": self.mrr,
            "arr": self.arr,
            "total_revenue": self.total_revenue,
            "active_subscriptions": self.active_subscriptions,
            "new_subscriptions": self.new_subscriptions,
            "cancelled_subscriptions": self.cancelled_subscriptions,
            "churn_rate": self.churn_rate,
            "credits_sold": self.credits_sold,
            "credits_consumed": self.credits_consumed,
            "tier_breakdown": self.tier_breakdown,
            "paying_customers": self.paying_customers,
            "avg_revenue_per_user": self.avg_revenue_per_user,
        }
