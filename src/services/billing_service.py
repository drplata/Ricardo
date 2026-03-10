"""
Billing Service

High-level business logic for subscription and credit management.
Orchestrates database operations and Stripe integration.

Features:
- Subscription lifecycle management
- Compute credits (performance-based billing)
- Promotional discounts
- Usage enforcement
- Billing metrics calculation
- IDOR protection via ownership validation

Security Note:
All user-specific operations validate that the requesting user
owns the resource or has admin privileges.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from src.auth.authorization import verify_user_access
from src.database.billing_models import (
    BillingMetrics,
    ComputeCredit,
    CreditPurchase,
    CreditTransaction,
    DiscountApplication,
    Payment,
    PromotionalDiscount,
    Subscription,
    SubscriptionTier,
)
from src.database.models import User
from src.services.stripe_service import StripeService, get_stripe_service

logger = logging.getLogger(__name__)


# Credit consumption configuration
CREDIT_RATE_PER_DOLLAR_PROFIT = 0.10  # $1 credit per $10 profit (10%)
MIN_CREDIT_WARNING_THRESHOLD = 5.0  # Warn when below $5
DEFAULT_TRIAL_DAYS = 7


@dataclass
class BillingInfo:
    """Complete billing information for a user."""

    user_id: int
    subscription: Subscription | None
    tier: SubscriptionTier | None
    credits: ComputeCredit | None

    # Computed properties
    is_active: bool
    is_trialing: bool
    days_until_renewal: int
    can_trade: bool
    can_analyze: bool
    analyses_remaining: int
    credit_warnings: list[str]


@dataclass
class CreditDeductionResult:
    """Result of credit deduction attempt."""

    success: bool
    credits_deducted: float
    balance_before: float
    balance_after: float
    error: str | None = None


@dataclass
class ActionCreditResult:
    """Result of usage-based credit deduction (v5.0)."""

    success: bool
    credits_deducted: float
    balance_before: float
    balance_after: float
    error: str | None = None
    action_name: str | None = None


class BillingService:
    """
    Main billing service for subscription and credit management.
    """

    def __init__(self, db_session: Session, stripe_service: StripeService = None):
        """
        Initialize billing service.

        Args:
            db_session: SQLAlchemy database session
            stripe_service: Stripe service instance (optional, will use global)
        """
        self.db = db_session
        self.stripe = stripe_service or get_stripe_service()

    def _safe_commit(self, operation: str = "billing") -> None:
        """Commit with rollback on failure to prevent session corruption."""
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            logger.exception("DB commit failed during %s", operation)
            raise

    # ============================================================
    # SUBSCRIPTION TIERS
    # ============================================================

    def get_all_tiers(self, include_inactive: bool = False) -> list[SubscriptionTier]:
        """Get all subscription tiers."""
        query = self.db.query(SubscriptionTier)

        if not include_inactive:
            query = query.filter(SubscriptionTier.is_active.is_(True))

        return query.order_by(SubscriptionTier.display_order).all()

    def get_tier(self, tier_id: int) -> SubscriptionTier | None:
        """Get a specific tier by ID."""
        return self.db.get(SubscriptionTier, tier_id)

    def get_tier_by_name(self, name: str) -> SubscriptionTier | None:
        """Get a tier by name."""
        return self.db.query(SubscriptionTier).filter(SubscriptionTier.name == name).first()

    def create_tier(
        self,
        name: str,
        price_monthly: float,
        description: str = None,
        price_yearly: float = None,
        max_analyses_per_week: int = 1,
        max_portfolios: int = 1,
        paper_trading_enabled: bool = False,
        live_trading_enabled: bool = False,
        api_access_enabled: bool = False,
        stripe_price_id_monthly: str = None,
        stripe_price_id_yearly: str = None,
        features: dict = None,
    ) -> SubscriptionTier:
        """Create a new subscription tier (admin)."""
        tier = SubscriptionTier(
            name=name,
            description=description,
            price_monthly=price_monthly,
            price_yearly=price_yearly or (price_monthly * 10),  # 2 months free
            max_analyses_per_week=max_analyses_per_week,
            max_portfolios=max_portfolios,
            paper_trading_enabled=paper_trading_enabled,
            live_trading_enabled=live_trading_enabled,
            api_access_enabled=api_access_enabled,
            stripe_price_id_monthly=stripe_price_id_monthly,
            stripe_price_id_yearly=stripe_price_id_yearly,
            features=features or {},
        )

        self.db.add(tier)
        self._safe_commit()

        logger.info(f"Created subscription tier: {name} (${price_monthly}/mo)")
        return tier

    def update_tier(self, tier_id: int, **kwargs) -> SubscriptionTier | None:
        """Update a subscription tier."""
        tier = self.get_tier(tier_id)
        if not tier:
            return None

        for key, value in kwargs.items():
            if hasattr(tier, key):
                setattr(tier, key, value)

        self._safe_commit()
        logger.info(f"Updated tier {tier_id}: {kwargs.keys()}")
        return tier

    # ============================================================
    # USER SUBSCRIPTIONS
    # ============================================================

    def get_subscription(
        self, user_id: int, requesting_user_id: int = None, requesting_user_role: str = "user"
    ) -> Subscription | None:
        """
        Get user's subscription with IDOR protection.

        Args:
            user_id: The user whose subscription to retrieve
            requesting_user_id: The user making the request (for IDOR check)
            requesting_user_role: Role of the requesting user

        Returns:
            Subscription if found and authorized, None otherwise

        Raises:
            AuthorizationError: If requesting user doesn't have access
        """
        # If requesting_user_id provided, validate access
        if requesting_user_id is not None:
            verify_user_access(
                db=self.db,
                requesting_user_id=requesting_user_id,
                requesting_user_role=requesting_user_role,
                target_user_id=user_id,
            )

        return (
            self.db.query(Subscription)
            .options(joinedload(Subscription.tier))
            .filter(Subscription.user_id == user_id)
            .first()
        )

    def get_or_create_subscription(self, user_id: int) -> Subscription:
        """Get or create a free tier subscription for user."""
        subscription = (
            self.db.query(Subscription)
            .options(joinedload(Subscription.tier))
            .filter(Subscription.user_id == user_id)
            .first()
        )

        if subscription:
            return subscription

        # Create free tier subscription
        free_tier = self.get_tier_by_name("Free")
        if not free_tier:
            # Create free tier if it doesn't exist
            free_tier = self.create_tier(
                name="Free",
                price_monthly=0.0,
                description="Free tier with limited features",
                max_analyses_per_week=1,
                max_portfolios=3,
                paper_trading_enabled=False,
                live_trading_enabled=False,
            )

        subscription = Subscription(
            user_id=user_id,
            tier_id=free_tier.tier_id,
            status="active",
            billing_cycle="monthly",
            current_period_start=datetime.now(UTC),
            current_period_end=datetime.now(UTC) + timedelta(days=30),
        )

        self.db.add(subscription)
        self._safe_commit()

        logger.info(f"Created free subscription for user {user_id}")
        return subscription

    def create_subscription(
        self,
        user_id: int,
        tier_id: int,
        billing_cycle: str = "monthly",
        promo_code: str = None,
        trial_days: int = DEFAULT_TRIAL_DAYS,
    ) -> tuple[Subscription, str | None]:
        """
        Create a paid subscription for user.

        Returns:
            Tuple of (subscription, client_secret for payment)
        """
        user = self.db.get(User, user_id)
        if not user:
            raise ValueError(f"User {user_id} not found")

        tier = self.get_tier(tier_id)
        if not tier:
            raise ValueError(f"Tier {tier_id} not found")

        # Check for existing subscription
        existing = self.get_subscription(user_id)
        if existing and existing.status == "active":
            raise ValueError("User already has an active subscription")

        # Ensure user has Stripe customer
        if not user.stripe_customer_id:
            result = self.stripe.create_customer(
                email=user.email, name=user.username, user_id=user_id
            )
            if not result.success:
                raise ValueError(f"Failed to create Stripe customer: {result.error}")
            user.stripe_customer_id = result.data["customer_id"]
            self._safe_commit()

        # Validate promo code if provided
        coupon_id = None
        discount = None
        if promo_code:
            discount = self.validate_promo_code(promo_code, tier_id)
            if discount:
                coupon_id = discount.stripe_coupon_id

        # Create Stripe subscription
        price_id = (
            tier.stripe_price_id_monthly
            if billing_cycle == "monthly"
            else tier.stripe_price_id_yearly
        )

        if price_id and tier.price_monthly > 0:
            result = self.stripe.create_subscription(
                customer_id=user.stripe_customer_id,
                price_id=price_id,
                trial_days=trial_days if tier.price_monthly > 0 else None,
                coupon_id=coupon_id,
            )

            if not result.success:
                raise ValueError(f"Failed to create Stripe subscription: {result.error}")

            stripe_subscription_id = result.subscription_id
            client_secret = result.client_secret
        else:
            # Free tier or no Stripe price
            stripe_subscription_id = None
            client_secret = None

        # Create/update database subscription
        now = datetime.now(UTC)

        if existing:
            # Update existing
            subscription = existing
            subscription.tier_id = tier_id
            subscription.status = "trialing" if trial_days and tier.price_monthly > 0 else "active"
            subscription.billing_cycle = billing_cycle
            subscription.stripe_subscription_id = stripe_subscription_id
            subscription.current_period_start = now
            subscription.current_period_end = now + timedelta(
                days=30 if billing_cycle == "monthly" else 365
            )
            subscription.trial_start = now if trial_days else None
            subscription.trial_end = now + timedelta(days=trial_days) if trial_days else None
            subscription.is_trial = bool(trial_days and tier.price_monthly > 0)
            subscription.cancel_at_period_end = False
            subscription.cancelled_at = None
        else:
            # Create new
            subscription = Subscription(
                user_id=user_id,
                tier_id=tier_id,
                status="trialing" if trial_days and tier.price_monthly > 0 else "active",
                billing_cycle=billing_cycle,
                stripe_subscription_id=stripe_subscription_id,
                stripe_customer_id=user.stripe_customer_id,
                current_period_start=now,
                current_period_end=now + timedelta(days=30 if billing_cycle == "monthly" else 365),
                trial_start=now if trial_days else None,
                trial_end=now + timedelta(days=trial_days) if trial_days else None,
                is_trial=bool(trial_days and tier.price_monthly > 0),
            )
            self.db.add(subscription)

        # Record discount application
        if discount:
            original_price = tier.price_monthly if billing_cycle == "monthly" else tier.price_yearly
            discount_amount = discount.calculate_discount(original_price)

            application = DiscountApplication(
                discount_id=discount.discount_id,
                user_id=user_id,
                subscription_id=subscription.subscription_id,
                discount_amount=discount_amount,
                original_amount=original_price,
            )
            self.db.add(application)
            discount.times_redeemed += 1

        self._safe_commit()

        logger.info(f"Created {tier.name} subscription for user {user_id}")
        return subscription, client_secret

    def change_subscription_tier(
        self, user_id: int, new_tier_id: int, promo_code: str = None
    ) -> tuple[bool, str | None]:
        """
        Change user's subscription to a different tier.

        Returns:
            Tuple of (success, error_message)
        """
        subscription = self.get_subscription(user_id)
        if not subscription:
            return False, "No subscription found"

        new_tier = self.get_tier(new_tier_id)
        if not new_tier:
            return False, "Tier not found"

        # Update Stripe subscription if exists
        if subscription.stripe_subscription_id and new_tier.stripe_price_id_monthly:
            price_id = (
                new_tier.stripe_price_id_monthly
                if subscription.billing_cycle == "monthly"
                else new_tier.stripe_price_id_yearly
            )

            result = self.stripe.update_subscription(
                subscription.stripe_subscription_id, price_id=price_id
            )

            if not result.success:
                return False, f"Stripe error: {result.error}"

        # Update database
        old_tier_id = subscription.tier_id
        subscription.tier_id = new_tier_id
        subscription.updated_at = datetime.now(UTC)

        self._safe_commit()

        logger.info(f"Changed user {user_id} subscription from tier {old_tier_id} to {new_tier_id}")
        return True, None

    def cancel_subscription(
        self, user_id: int, immediately: bool = False, reason: str = None
    ) -> tuple[bool, str | None]:
        """
        Cancel user's subscription.

        Args:
            user_id: User ID
            immediately: If True, cancel now; else, cancel at period end
            reason: Cancellation reason

        Returns:
            Tuple of (success, error_message)
        """
        subscription = self.get_subscription(user_id)
        if not subscription:
            return False, "No subscription found"

        # Cancel in Stripe
        if subscription.stripe_subscription_id:
            result = self.stripe.cancel_subscription(
                subscription.stripe_subscription_id,
                immediately=immediately,
                cancellation_reason=reason,
            )

            if not result.success:
                return False, f"Stripe error: {result.error}"

        # Update database
        now = datetime.now(UTC)

        if immediately:
            subscription.status = "cancelled"
            subscription.current_period_end = now
        else:
            subscription.cancel_at_period_end = True

        subscription.cancelled_at = now
        subscription.cancellation_reason = reason

        self._safe_commit()

        logger.info(f"Cancelled subscription for user {user_id} (immediately={immediately})")
        return True, None

    def reactivate_subscription(self, user_id: int) -> tuple[bool, str | None]:
        """Reactivate a subscription scheduled for cancellation."""
        subscription = self.get_subscription(user_id)
        if not subscription:
            return False, "No subscription found"

        if not subscription.cancel_at_period_end:
            return False, "Subscription is not scheduled for cancellation"

        if subscription.stripe_subscription_id:
            result = self.stripe.reactivate_subscription(subscription.stripe_subscription_id)
            if not result.success:
                return False, f"Stripe error: {result.error}"

        subscription.cancel_at_period_end = False
        subscription.cancelled_at = None
        subscription.cancellation_reason = None

        self._safe_commit()

        logger.info(f"Reactivated subscription for user {user_id}")
        return True, None

    # ============================================================
    # COMPUTE CREDITS
    # ============================================================

    def get_credits(self, user_id: int) -> ComputeCredit | None:
        """Get user's credit account."""
        return self.db.query(ComputeCredit).filter(ComputeCredit.user_id == user_id).first()

    def get_or_create_credits(self, user_id: int) -> ComputeCredit:
        """Get or create credit account for user."""
        credits = self.get_credits(user_id)

        if not credits:
            credits = ComputeCredit(user_id=user_id, balance=0.0)
            self.db.add(credits)
            self._safe_commit()
            logger.info(f"Created credit account for user {user_id}")

        return credits

    def add_credits(
        self,
        user_id: int,
        amount: float,
        transaction_type: str = "purchase",
        description: str = None,
        purchase_id: int = None,
    ) -> tuple[bool, str | None]:
        """
        Add credits to user's account.

        Args:
            user_id: User ID
            amount: Credits to add
            transaction_type: 'purchase', 'bonus', 'refund', 'adjustment'
            description: Description for the transaction
            purchase_id: Associated credit purchase ID

        Returns:
            Tuple of (success, error_message)
        """
        credits = self.get_or_create_credits(user_id)

        # DB-002: Lock the credit row to prevent concurrent balance corruption
        credits = (
            self.db.query(ComputeCredit)
            .filter(ComputeCredit.user_id == user_id)
            .with_for_update()
            .first()
        )

        balance_before = credits.balance
        credits.balance += amount

        if transaction_type == "purchase":
            credits.lifetime_purchased += amount
            credits.last_purchase_at = datetime.now(UTC)
        elif transaction_type == "bonus":
            credits.lifetime_bonus += amount

        # Record transaction
        transaction = CreditTransaction(
            credit_id=credits.credit_id,
            user_id=user_id,
            transaction_type=transaction_type,
            amount=amount,
            balance_before=balance_before,
            balance_after=credits.balance,
            description=description,
            purchase_id=purchase_id,
        )

        self.db.add(transaction)
        self._safe_commit()

        logger.info(f"Added ${amount:.2f} credits to user {user_id} ({transaction_type})")
        return True, None

    def deduct_credits_for_action(
        self, user_id: int, action_id: str, description: str = None, metadata: dict = None
    ) -> "ActionCreditResult":
        """
        Deduct credits for a usage-based action (v5.0).

        Uses the credit cost matrix to determine the cost.
        Professional and superadmin users have unlimited access (no deduction).

        Args:
            user_id: User ID
            action_id: Action identifier from credit_costs.py
            description: Optional description override
            metadata: Optional metadata (e.g., ticker analyzed)

        Returns:
            ActionCreditResult with success status and details
        """
        from src.database.models import User
        from src.services.credit_costs import (
            UNLIMITED_TIERS,
            can_perform_action,
            get_action_cost,
            get_action_info,
        )

        # Check if user is superadmin (by role) - unlimited access
        user = self.db.query(User).filter(User.id == user_id).first()
        if user and user.is_super_admin:
            action_info = get_action_info(action_id)
            logger.info(
                f"Superadmin user {user_id} performed {action_id} - unlimited access, no deduction"
            )
            credits = self.get_or_create_credits(user_id)
            bal = float(credits.balance) if credits.balance is not None else 0.0
            return ActionCreditResult(
                success=True,
                credits_deducted=0.0,
                balance_before=bal,
                balance_after=bal,
                action_name=action_info.name if action_info else action_id,
            )

        # Get user's subscription tier
        subscription = self.get_subscription(user_id)
        user_tier = "free"
        if subscription and subscription.tier:
            user_tier = subscription.tier.name.lower()

        # Get credits
        credits = self.get_or_create_credits(user_id)

        # DB-002: Re-fetch with row lock for safe balance mutation
        credits = (
            self.db.query(ComputeCredit)
            .filter(ComputeCredit.user_id == user_id)
            .with_for_update()
            .first()
        )

        # Unlimited tiers (professional) skip credit deduction
        if user_tier in UNLIMITED_TIERS:
            action_info = get_action_info(action_id)
            logger.info(
                f"User {user_id} ({user_tier}) performed {action_id} - unlimited access, no deduction"
            )
            bal = float(credits.balance) if credits.balance is not None else 0.0
            return ActionCreditResult(
                success=True,
                credits_deducted=0.0,
                balance_before=bal,
                balance_after=bal,
                action_name=action_info.name if action_info else action_id,
            )

        # Check if action is allowed
        bal = float(credits.balance) if credits.balance is not None else 0.0
        can_do, reason = can_perform_action(action_id, user_tier, bal)
        if not can_do:
            logger.warning(f"User {user_id} cannot perform {action_id}: {reason}")
            return ActionCreditResult(
                success=False,
                credits_deducted=0.0,
                balance_before=bal,
                balance_after=bal,
                error=reason,
            )

        # Get cost
        action_info = get_action_info(action_id)
        cost = get_action_cost(action_id, user_tier)

        # Free actions don't need deduction
        if cost <= 0:
            return ActionCreditResult(
                success=True,
                credits_deducted=0.0,
                balance_before=bal,
                balance_after=bal,
                action_name=action_info.name if action_info else action_id,
            )

        # Deduct credits
        balance_before = bal
        credits.balance -= cost
        credits.lifetime_consumed += cost
        credits.last_consumed_at = datetime.now(UTC)

        # Build description
        if not description and action_info:
            description = f"{action_info.name}"
            if metadata and metadata.get("ticker"):
                description += f" - {metadata['ticker']}"

        # Record transaction
        transaction = CreditTransaction(
            credit_id=credits.credit_id,
            user_id=user_id,
            transaction_type="usage",
            amount=-cost,
            balance_before=balance_before,
            balance_after=credits.balance,
            description=description,
            metadata={
                "action_id": action_id,
                "user_tier": user_tier,
                "base_cost": action_info.base_cost if action_info else cost,
                **(metadata or {}),
            },
        )

        self.db.add(transaction)
        self._safe_commit()

        logger.info(
            f"Deducted {cost:.1f} credits from user {user_id} "
            f"for action '{action_id}' (tier: {user_tier})"
        )

        return ActionCreditResult(
            success=True,
            credits_deducted=float(cost),
            balance_before=balance_before,
            balance_after=float(credits.balance) if credits.balance is not None else 0.0,
            action_name=action_info.name if action_info else action_id,
        )

    def refund_credits(
        self,
        user_id: int,
        action_id: str,
        reason: str,
        idempotency_key: str | None = None,
    ) -> "ActionCreditResult":
        """Refund credits previously deducted for a failed action.

        Creates a CreditTransaction row of type 'refund' and restores the
        user's balance.  When *idempotency_key* is provided the method first
        checks for an existing refund with that key to avoid double-refunds.

        Args:
            user_id: User whose credits should be restored.
            action_id: The action_id whose cost is being refunded.
            reason: Human-readable reason (stored in the transaction description).
            idempotency_key: Optional unique key to prevent duplicate refunds.

        Returns:
            ActionCreditResult indicating success/failure.
        """
        from src.services.credit_costs import get_action_cost, get_action_info

        # Idempotency check — avoid duplicate refunds
        if idempotency_key:
            existing = (
                self.db.query(CreditTransaction)
                .filter(
                    CreditTransaction.user_id == user_id,
                    CreditTransaction.transaction_type == "refund",
                    CreditTransaction.description == idempotency_key,
                )
                .first()
            )
            if existing:
                bal = float(existing.balance_after) if existing.balance_after is not None else 0.0
                logger.info(
                    f"Refund already processed for user {user_id}, key={idempotency_key} — skipping"
                )
                return ActionCreditResult(
                    success=True,
                    credits_deducted=0.0,
                    balance_before=bal,
                    balance_after=bal,
                    action_name=action_id,
                )

        # Resolve cost to refund
        subscription = self.get_subscription(user_id)
        user_tier = "free"
        if subscription and subscription.tier:
            user_tier = subscription.tier.name.lower()

        refund_amount = get_action_cost(action_id, user_tier)
        action_info = get_action_info(action_id)

        # Nothing to refund for free actions
        if refund_amount <= 0:
            credits_obj = self.get_or_create_credits(user_id)
            bal = float(credits_obj.balance) if credits_obj.balance is not None else 0.0
            return ActionCreditResult(
                success=True,
                credits_deducted=0.0,
                balance_before=bal,
                balance_after=bal,
                action_name=action_info.name if action_info else action_id,
            )

        credits_obj = self.get_or_create_credits(user_id)
        credits_obj = (
            self.db.query(ComputeCredit)
            .filter(ComputeCredit.user_id == user_id)
            .with_for_update()
            .first()
        )

        balance_before = float(credits_obj.balance) if credits_obj.balance is not None else 0.0
        credits_obj.balance += refund_amount
        balance_after = float(credits_obj.balance)

        description = idempotency_key or f"Refund: {reason} [{action_id}]"
        transaction = CreditTransaction(
            credit_id=credits_obj.credit_id,
            user_id=user_id,
            transaction_type="refund",
            amount=refund_amount,
            balance_before=balance_before,
            balance_after=balance_after,
            description=description,
            metadata={"action_id": action_id, "reason": reason, "user_tier": user_tier},
        )

        self.db.add(transaction)
        self._safe_commit()

        logger.info(
            f"Refunded {refund_amount:.1f} credits to user {user_id} "
            f"for action '{action_id}' reason='{reason}'"
        )

        return ActionCreditResult(
            success=True,
            credits_deducted=refund_amount,
            balance_before=balance_before,
            balance_after=balance_after,
            action_name=action_info.name if action_info else action_id,
        )

    def check_credits_for_action(self, user_id: int, action_id: str) -> dict:
        """
        Preview the credit cost for an action without deducting.

        Superadmins and professional users have unlimited access.

        Returns:
            Dict with can_perform, cost, balance, and action info
        """
        from src.database.models import User
        from src.services.credit_costs import UNLIMITED_TIERS, can_perform_action, get_cost_preview

        # Check if user is superadmin (by role)
        user = self.db.query(User).filter(User.id == user_id).first()
        if user and user.is_super_admin:
            return {
                "can_perform": True,
                "reason": None,
                "current_balance": float("inf"),
                "cost": 0,
                "balance_after": float("inf"),
                "user_tier": "superadmin",
                "is_unlimited": True,
                "action_id": action_id,
                "action_name": action_id,
                "is_free": True,
                "discount_percent": 100,
            }

        # Get user's subscription tier
        subscription = self.get_subscription(user_id)
        user_tier = "free"
        if subscription and subscription.tier:
            user_tier = subscription.tier.name.lower()

        # Professional users have unlimited access
        if user_tier in UNLIMITED_TIERS:
            return {
                "can_perform": True,
                "reason": None,
                "current_balance": float("inf"),
                "cost": 0,
                "balance_after": float("inf"),
                "user_tier": user_tier,
                "is_unlimited": True,
                "action_id": action_id,
                "action_name": action_id,
                "is_free": True,
                "discount_percent": 100,
            }

        # Get credits
        credits = self.get_or_create_credits(user_id)
        balance = float(credits.balance) if credits.balance is not None else 0.0

        # Check if action is allowed
        can_do, reason = can_perform_action(action_id, user_tier, balance)

        # Get cost preview
        preview = get_cost_preview(action_id, user_tier)
        final_cost = float(preview.get("final_cost", 0))

        return {
            "can_perform": can_do,
            "reason": reason if not can_do else None,
            "current_balance": balance,
            "cost": final_cost,
            "balance_after": balance - final_cost,
            "user_tier": user_tier,
            **preview,
        }

    def deduct_credits_for_trade(
        self,
        user_id: int,
        trade_id: int,
        profit: float,
        credit_rate: float = CREDIT_RATE_PER_DOLLAR_PROFIT,
    ) -> CreditDeductionResult:
        """
        Deduct credits based on trade profit.

        THE "SUCCESS TOKEN" TWIST:
        - If trade is profitable: Deduct credits ($1 per $10 profit)
        - If trade is unprofitable: NO credits deducted

        Args:
            user_id: User ID
            trade_id: Trade ID for reference
            profit: Trade profit (positive = profitable)
            credit_rate: Rate of credit consumption (default: 10%)

        Returns:
            CreditDeductionResult
        """
        # No deduction for unprofitable trades!
        if profit <= 0:
            logger.info(
                f"No credit deduction for unprofitable trade {trade_id} (P&L: ${profit:.2f})"
            )
            credits = self.get_or_create_credits(user_id)
            return CreditDeductionResult(
                success=True,
                credits_deducted=0.0,
                balance_before=credits.balance,
                balance_after=credits.balance,
            )

        credits = self.get_or_create_credits(user_id)

        # SVC-003: Re-fetch with row lock to prevent concurrent balance corruption
        credits = (
            self.db.query(ComputeCredit)
            .filter(ComputeCredit.user_id == user_id)
            .with_for_update()
            .first()
        )

        # Calculate deduction
        deduction = profit * credit_rate

        # Check sufficient balance
        if credits.balance < deduction:
            logger.warning(
                f"Insufficient credits for user {user_id}: "
                f"needs ${deduction:.2f}, has ${credits.balance:.2f}"
            )
            return CreditDeductionResult(
                success=False,
                credits_deducted=0.0,
                balance_before=credits.balance,
                balance_after=credits.balance,
                error=f"Insufficient credits. Need ${deduction:.2f}, have ${credits.balance:.2f}",
            )

        # Deduct credits
        balance_before = credits.balance
        credits.balance -= deduction
        credits.lifetime_consumed += deduction
        credits.last_consumed_at = datetime.now(UTC)

        # Record transaction
        transaction = CreditTransaction(
            credit_id=credits.credit_id,
            user_id=user_id,
            transaction_type="deduction",
            amount=deduction,
            balance_before=balance_before,
            balance_after=credits.balance,
            trade_id=trade_id,
            trade_profit=profit,
            credit_rate=credit_rate,
            description=f"Profitable trade: ${profit:.2f} profit, {credit_rate * 100:.0f}% fee",
        )

        self.db.add(transaction)
        self._safe_commit()

        logger.info(
            f"Deducted ${deduction:.2f} credits from user {user_id} "
            f"for trade {trade_id} (profit: ${profit:.2f})"
        )

        return CreditDeductionResult(
            success=True,
            credits_deducted=deduction,
            balance_before=balance_before,
            balance_after=credits.balance,
        )

    def purchase_credits(self, user_id: int, amount: float) -> tuple[str | None, str | None]:
        """
        Initiate credit purchase.

        Returns:
            Tuple of (client_secret, error_message)
        """
        user = self.db.get(User, user_id)
        if not user:
            return None, "User not found"

        # Ensure Stripe customer exists
        if not user.stripe_customer_id:
            result = self.stripe.create_customer(
                email=user.email, name=user.username, user_id=user_id
            )
            if not result.success:
                return None, f"Failed to create customer: {result.error}"
            user.stripe_customer_id = result.data["customer_id"]
            self._safe_commit()

        credits = self.get_or_create_credits(user_id)

        # DB-007: Use savepoint so Stripe failure rolls back the purchase record
        savepoint = self.db.begin_nested()
        try:
            # Create purchase record
            purchase = CreditPurchase(
                user_id=user_id,
                credit_id=credits.credit_id,
                credits_amount=amount,
                amount_paid=amount,  # 1:1 ratio
                status="pending",
            )
            self.db.add(purchase)
            self.db.flush()  # Get purchase_id without full commit

            # Create Stripe payment intent
            result = self.stripe.create_payment_intent(
                customer_id=user.stripe_customer_id,
                amount=amount,
                description=f"Compute Credits: ${amount:.2f}",
                metadata={
                    "user_id": str(user_id),
                    "purchase_id": str(purchase.purchase_id),
                    "credits_amount": str(amount),
                },
            )

            if not result.success:
                savepoint.rollback()
                return None, f"Payment failed: {result.error}"

            purchase.stripe_payment_intent_id = result.payment_intent_id
            self._safe_commit()  # Commits both purchase record + stripe ID atomically
        except Exception:
            savepoint.rollback()
            raise

        return result.client_secret, None

    def complete_credit_purchase(self, payment_intent_id: str) -> tuple[bool, str | None]:
        """
        Complete credit purchase after successful payment.

        Called by webhook handler.
        """
        purchase = (
            self.db.query(CreditPurchase)
            .filter(CreditPurchase.stripe_payment_intent_id == payment_intent_id)
            .first()
        )

        if not purchase:
            return False, "Purchase not found"

        if purchase.status == "completed":
            return True, None  # Already processed

        # Add credits
        success, error = self.add_credits(
            user_id=purchase.user_id,
            amount=purchase.credits_amount,
            transaction_type="purchase",
            description=f"Credit purchase: ${purchase.amount_paid:.2f}",
            purchase_id=purchase.purchase_id,
        )

        if not success:
            return False, error

        # Update purchase status
        purchase.status = "completed"
        purchase.completed_at = datetime.now(UTC)

        self._safe_commit()

        logger.info(f"Completed credit purchase {purchase.purchase_id} for user {purchase.user_id}")
        return True, None

    def get_credit_transactions(
        self, user_id: int, limit: int = 50, transaction_type: str = None
    ) -> list[CreditTransaction]:
        """Get credit transaction history."""
        query = self.db.query(CreditTransaction).filter(CreditTransaction.user_id == user_id)

        if transaction_type:
            query = query.filter(CreditTransaction.transaction_type == transaction_type)

        return query.order_by(CreditTransaction.created_at.desc()).limit(limit).all()

    # ============================================================
    # PROMOTIONAL DISCOUNTS
    # ============================================================

    def validate_promo_code(self, code: str, tier_id: int = None) -> PromotionalDiscount | None:
        """
        Validate a promotional code.

        Returns:
            The discount if valid, None otherwise
        """
        discount = (
            self.db.query(PromotionalDiscount)
            .filter(PromotionalDiscount.code == code.upper())
            .first()
        )

        if not discount:
            return None

        if not discount.is_valid():
            return None

        # Check tier restriction
        if discount.tier_id and tier_id and discount.tier_id != tier_id:
            return None

        return discount

    def create_promotion(
        self,
        code: str,
        discount_type: str,
        discount_value: float,
        valid_until: datetime,
        description: str = None,
        applies_to: str = "subscription",
        tier_id: int = None,
        max_redemptions: int = None,
        duration: str = "once",
        duration_months: int = None,
        created_by: int = None,
    ) -> PromotionalDiscount:
        """Create a new promotional discount (admin)."""
        # Create in Stripe if possible
        stripe_coupon_id = None
        if self.stripe.enabled:
            result = self.stripe.create_coupon(
                coupon_id=code.upper(),
                discount_type=discount_type,
                discount_value=discount_value,
                duration=duration,
                duration_months=duration_months,
                max_redemptions=max_redemptions,
            )
            if result.success:
                stripe_coupon_id = result.data.get("coupon_id")

        discount = PromotionalDiscount(
            code=code.upper(),
            description=description,
            discount_type=discount_type,
            discount_value=discount_value,
            applies_to=applies_to,
            tier_id=tier_id,
            stripe_coupon_id=stripe_coupon_id,
            duration=duration,
            duration_months=duration_months,
            max_redemptions=max_redemptions,
            valid_until=valid_until,
            created_by=created_by,
        )

        self.db.add(discount)
        self._safe_commit()

        logger.info(
            f"Created promotion: {code} ({discount_value}{'%' if discount_type == 'percentage' else '$'})"
        )
        return discount

    def get_active_promotions(self) -> list[PromotionalDiscount]:
        """Get all active promotions."""
        now = datetime.now(UTC)
        return (
            self.db.query(PromotionalDiscount)
            .filter(
                PromotionalDiscount.is_active.is_(True),
                PromotionalDiscount.valid_from <= now,
                PromotionalDiscount.valid_until >= now,
            )
            .all()
        )

    def deactivate_promotion(self, discount_id: int) -> bool:
        """Deactivate a promotion."""
        discount = self.db.get(PromotionalDiscount, discount_id)
        if not discount:
            return False

        discount.is_active = False

        # Delete from Stripe if exists
        if discount.stripe_coupon_id:
            self.stripe.delete_coupon(discount.stripe_coupon_id)

        self._safe_commit()
        return True

    # ============================================================
    # BILLING INFO & ENFORCEMENT
    # ============================================================

    def get_billing_info(self, user_id: int) -> BillingInfo:
        """Get complete billing information for user."""
        subscription = self.get_or_create_subscription(user_id)
        tier = subscription.tier if subscription else None
        credits = self.get_or_create_credits(user_id)

        now = datetime.now(UTC)

        # Calculate status
        is_active = subscription and subscription.status in ("active", "trialing")
        is_trialing = (
            subscription
            and subscription.is_trial
            and subscription.trial_end
            and subscription.trial_end > now
        )

        # Days until renewal
        if subscription and subscription.current_period_end:
            days_until_renewal = (subscription.current_period_end - now).days
            days_until_renewal = max(0, days_until_renewal)
        else:
            days_until_renewal = 0

        # Can trade?
        can_trade = is_active and tier and (tier.paper_trading_enabled or tier.live_trading_enabled)

        # Can analyze?
        can_analyze = is_active and subscription.can_analyze() if subscription else False

        # Analyses remaining
        if tier and tier.max_analyses_per_week == -1:
            analyses_remaining = -1  # Unlimited
        elif tier and subscription:
            analyses_remaining = max(
                0, tier.max_analyses_per_week - subscription.analyses_used_this_week
            )
        else:
            analyses_remaining = 0

        # Warnings
        credit_warnings = []
        if credits.is_low_balance():
            credit_warnings.append(f"Low credit balance: ${credits.balance:.2f}")
        if subscription and subscription.cancel_at_period_end:
            credit_warnings.append(f"Subscription cancels in {days_until_renewal} days")
        if is_trialing and subscription.trial_end:
            trial_days_left = (subscription.trial_end - now).days
            if trial_days_left <= 3:
                credit_warnings.append(f"Trial ends in {trial_days_left} days")

        return BillingInfo(
            user_id=user_id,
            subscription=subscription,
            tier=tier,
            credits=credits,
            is_active=is_active,
            is_trialing=is_trialing,
            days_until_renewal=days_until_renewal,
            can_trade=can_trade,
            can_analyze=can_analyze,
            analyses_remaining=analyses_remaining,
            credit_warnings=credit_warnings,
        )

    def check_can_analyze(self, user_id: int) -> tuple[bool, str | None]:
        """Check if user can perform analysis."""
        info = self.get_billing_info(user_id)

        if not info.is_active:
            return False, "Subscription is not active"

        if info.analyses_remaining == 0:
            return False, "Weekly analysis limit reached"

        return True, None

    def check_can_trade(self, user_id: int, live: bool = False) -> tuple[bool, str | None]:
        """Check if user can execute trades."""
        info = self.get_billing_info(user_id)

        if not info.is_active:
            return False, "Subscription is not active"

        if live and not info.tier.live_trading_enabled:
            return False, "Live trading requires Professional tier or higher"

        if not live and not info.tier.paper_trading_enabled:
            return False, "Paper trading not available on Free tier"

        return True, None

    def record_analysis_usage(self, user_id: int) -> bool:
        """Record that user performed an analysis."""
        subscription = self.get_subscription(user_id)
        if not subscription:
            return False

        # Reset counter if new week
        now = datetime.now(UTC)
        if subscription.week_reset_at:
            days_since_reset = (now - subscription.week_reset_at).days
            if days_since_reset >= 7:
                subscription.analyses_used_this_week = 0
                subscription.week_reset_at = now

        subscription.analyses_used_this_week += 1
        self._safe_commit()

        return True

    # ============================================================
    # PAYMENT HISTORY
    # ============================================================

    def get_payment_history(self, user_id: int, limit: int = 20) -> list[Payment]:
        """Get user's payment history."""
        return (
            self.db.query(Payment)
            .filter(Payment.user_id == user_id)
            .order_by(Payment.paid_at.desc())
            .limit(limit)
            .all()
        )

    def record_payment(
        self,
        subscription_id: int,
        user_id: int,
        amount: float,
        stripe_payment_intent_id: str = None,
        stripe_invoice_id: str = None,
        status: str = "succeeded",
    ) -> Payment:
        """Record a subscription payment."""
        subscription = self.db.get(Subscription, subscription_id)

        payment = Payment(
            subscription_id=subscription_id,
            user_id=user_id,
            stripe_payment_intent_id=stripe_payment_intent_id,
            stripe_invoice_id=stripe_invoice_id,
            amount=amount,
            subtotal=amount,
            billing_period_start=subscription.current_period_start
            if subscription
            else datetime.now(UTC),
            billing_period_end=subscription.current_period_end
            if subscription
            else datetime.now(UTC) + timedelta(days=30),
            status=status,
            paid_at=datetime.now(UTC) if status == "succeeded" else None,
        )

        self.db.add(payment)
        self._safe_commit()

        return payment

    # ============================================================
    # BILLING METRICS (ADMIN)
    # ============================================================

    def calculate_metrics(self, period_type: str = "monthly") -> BillingMetrics:
        """Calculate billing metrics for admin dashboard."""
        now = datetime.now(UTC)

        if period_type == "monthly":
            period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            if now.month == 12:
                period_end = now.replace(year=now.year + 1, month=1, day=1)
            else:
                period_end = now.replace(month=now.month + 1, day=1)
        else:  # daily
            period_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            period_end = period_start + timedelta(days=1)

        # Subscription counts
        total_subs = self.db.query(Subscription).count()
        active_subs = (
            self.db.query(Subscription)
            .filter(Subscription.status.in_(["active", "trialing"]))
            .count()
        )
        trialing_subs = self.db.query(Subscription).filter(Subscription.is_trial.is_(True)).count()

        new_subs = (
            self.db.query(Subscription)
            .filter(Subscription.created_at >= period_start, Subscription.created_at < period_end)
            .count()
        )

        cancelled_subs = (
            self.db.query(Subscription)
            .filter(
                Subscription.cancelled_at >= period_start, Subscription.cancelled_at < period_end
            )
            .count()
        )

        # Revenue
        subscription_revenue = (
            self.db.query(func.sum(Payment.amount))
            .filter(
                Payment.paid_at >= period_start,
                Payment.paid_at < period_end,
                Payment.status == "succeeded",
            )
            .scalar()
            or 0.0
        )

        credit_revenue = (
            self.db.query(func.sum(CreditPurchase.amount_paid))
            .filter(
                CreditPurchase.completed_at >= period_start,
                CreditPurchase.completed_at < period_end,
                CreditPurchase.status == "completed",
            )
            .scalar()
            or 0.0
        )

        # Credits
        credits_sold = (
            self.db.query(func.sum(CreditPurchase.credits_amount))
            .filter(
                CreditPurchase.completed_at >= period_start,
                CreditPurchase.completed_at < period_end,
                CreditPurchase.status == "completed",
            )
            .scalar()
            or 0.0
        )

        credits_consumed = (
            self.db.query(func.sum(CreditTransaction.amount))
            .filter(
                CreditTransaction.created_at >= period_start,
                CreditTransaction.created_at < period_end,
                CreditTransaction.transaction_type == "deduction",
            )
            .scalar()
            or 0.0
        )

        # Tier breakdown
        tier_breakdown = {}
        for tier in self.get_all_tiers():
            count = (
                self.db.query(Subscription)
                .filter(
                    Subscription.tier_id == tier.tier_id,
                    Subscription.status.in_(["active", "trialing"]),
                )
                .count()
            )
            tier_breakdown[tier.name] = count

        # MRR calculation — eager-load tier to avoid N+1 queries
        mrr = 0.0
        for sub in (
            self.db.query(Subscription)
            .options(joinedload(Subscription.tier))
            .filter(Subscription.status.in_(["active", "trialing"]))
        ):
            if sub.tier:
                if sub.billing_cycle == "monthly":
                    mrr += sub.tier.price_monthly
                else:
                    mrr += sub.tier.price_yearly / 12

        # Churn rate
        churn_rate = (cancelled_subs / max(active_subs, 1)) * 100 if active_subs > 0 else 0

        # ARPU
        paying_customers = (
            self.db.query(Subscription)
            .filter(
                Subscription.status.in_(["active", "trialing"]),
                Subscription.tier_id != self.get_tier_by_name("Free").tier_id
                if self.get_tier_by_name("Free")
                else True,
            )
            .count()
        )

        arpu = mrr / max(paying_customers, 1) if paying_customers > 0 else 0

        metrics = BillingMetrics(
            period_type=period_type,
            period_start=period_start,
            period_end=period_end,
            mrr=mrr,
            arr=mrr * 12,
            total_revenue=subscription_revenue + credit_revenue,
            subscription_revenue=subscription_revenue,
            credit_revenue=credit_revenue,
            total_subscriptions=total_subs,
            active_subscriptions=active_subs,
            trialing_subscriptions=trialing_subs,
            new_subscriptions=new_subs,
            cancelled_subscriptions=cancelled_subs,
            churn_rate=churn_rate,
            credits_sold=credits_sold,
            credits_consumed=credits_consumed,
            tier_breakdown=tier_breakdown,
            paying_customers=paying_customers,
            avg_revenue_per_user=arpu,
        )

        # Save metrics
        self.db.add(metrics)
        self._safe_commit()

        return metrics

    def get_metrics_history(
        self, period_type: str = "monthly", limit: int = 12
    ) -> list[BillingMetrics]:
        """Get historical billing metrics."""
        return (
            self.db.query(BillingMetrics)
            .filter(BillingMetrics.period_type == period_type)
            .order_by(BillingMetrics.period_start.desc())
            .limit(limit)
            .all()
        )


# Factory function
def get_billing_service(db_session: Session) -> BillingService:
    """Get a billing service instance."""
    return BillingService(db_session)
