"""
Stripe Payment Integration Service

Handles all Stripe API interactions for:
- Customer management
- Subscription lifecycle
- One-time credit purchases
- Webhook event processing
- Invoice management
- Coupon/promotion management
"""

import logging
from dataclasses import dataclass
from enum import StrEnum

import stripe

from src.config.settings import get_settings

logger = logging.getLogger(__name__)


class StripeEventType(StrEnum):
    """Relevant Stripe webhook event types."""

    # Checkout events
    CHECKOUT_SESSION_COMPLETED = "checkout.session.completed"
    CHECKOUT_SESSION_EXPIRED = "checkout.session.expired"

    # Subscription events
    SUBSCRIPTION_CREATED = "customer.subscription.created"
    SUBSCRIPTION_UPDATED = "customer.subscription.updated"
    SUBSCRIPTION_DELETED = "customer.subscription.deleted"
    SUBSCRIPTION_TRIAL_WILL_END = "customer.subscription.trial_will_end"

    # Invoice events
    INVOICE_PAID = "invoice.paid"
    INVOICE_PAYMENT_FAILED = "invoice.payment_failed"
    INVOICE_UPCOMING = "invoice.upcoming"
    INVOICE_FINALIZED = "invoice.finalized"

    # Payment events
    PAYMENT_INTENT_SUCCEEDED = "payment_intent.succeeded"
    PAYMENT_INTENT_FAILED = "payment_intent.payment_failed"

    # Charge events
    CHARGE_REFUNDED = "charge.refunded"
    CHARGE_DISPUTE_CREATED = "charge.dispute.created"

    # Customer events
    CUSTOMER_CREATED = "customer.created"
    CUSTOMER_UPDATED = "customer.updated"
    CUSTOMER_DELETED = "customer.deleted"


@dataclass
class StripeResult:
    """Generic result from Stripe operations."""

    success: bool
    data: dict | None = None
    error: str | None = None
    error_code: str | None = None


@dataclass
class SubscriptionResult(StripeResult):
    """Result from subscription operations."""

    subscription_id: str | None = None
    client_secret: str | None = None
    status: str | None = None


@dataclass
class PaymentResult(StripeResult):
    """Result from payment operations."""

    payment_intent_id: str | None = None
    client_secret: str | None = None
    status: str | None = None


class StripeService:
    """
    Stripe integration service.

    Uses the modern StripeClient pattern (v14+) for improved type safety
    and better async support.

    Initialize with API key from settings or environment.
    """

    def __init__(self, api_key: str = None, webhook_secret: str = None):
        """Initialize Stripe with API key using StripeClient."""
        settings = get_settings()

        self.api_key = api_key or settings.stripe_api_key
        self.webhook_secret = webhook_secret or settings.stripe_webhook_secret

        if not self.api_key:
            logger.warning("Stripe API key not configured - payments will be disabled")
            self.enabled = False
            self._client = None
        else:
            # Use modern StripeClient pattern (v14+)
            from stripe import StripeClient

            self._client = StripeClient(self.api_key)
            # Also set global for webhook signature verification (still uses old pattern)
            stripe.api_key = self.api_key
            self.enabled = True
            logger.info("Stripe service initialized with StripeClient (v14+)")

    @property
    def client(self):
        """Get the StripeClient instance for direct API access."""
        if not self._client:
            raise RuntimeError("Stripe is not configured. Set STRIPE_API_KEY in environment.")
        return self._client

    # ============================================================
    # CUSTOMER MANAGEMENT
    # ============================================================

    def create_customer(
        self, email: str, name: str = None, user_id: int = None, metadata: dict = None
    ) -> StripeResult:
        """
        Create a new Stripe customer.

        Args:
            email: Customer email
            name: Customer name
            user_id: Internal user ID for reference
            metadata: Additional metadata

        Returns:
            StripeResult with customer ID
        """
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            params = {
                "email": email,
                "metadata": {"user_id": str(user_id) if user_id else "", **(metadata or {})},
            }

            if name:
                params["name"] = name

            customer = stripe.Customer.create(**params)

            logger.info(f"Created Stripe customer {customer.id} for user {user_id}")

            return StripeResult(success=True, data={"customer_id": customer.id})

        except stripe.error.StripeError as e:
            logger.error(f"Failed to create Stripe customer: {e}")
            return StripeResult(
                success=False,
                error=str(e.user_message if hasattr(e, "user_message") else e),
                error_code=e.code if hasattr(e, "code") else None,
            )

    def get_customer(self, customer_id: str) -> StripeResult:
        """Retrieve customer details."""
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            customer = stripe.Customer.retrieve(customer_id)
            return StripeResult(success=True, data=customer)
        except stripe.error.StripeError as e:
            logger.error(f"Failed to retrieve customer: {e}")
            return StripeResult(success=False, error=str(e))

    def update_customer(
        self, customer_id: str, email: str = None, name: str = None, metadata: dict = None
    ) -> StripeResult:
        """Update customer details."""
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            params = {}
            if email:
                params["email"] = email
            if name:
                params["name"] = name
            if metadata:
                params["metadata"] = metadata

            customer = stripe.Customer.modify(customer_id, **params)
            return StripeResult(success=True, data=customer)
        except stripe.error.StripeError as e:
            logger.error(f"Failed to update customer: {e}")
            return StripeResult(success=False, error=str(e))

    # ============================================================
    # SUBSCRIPTION MANAGEMENT
    # ============================================================

    def create_subscription(
        self,
        customer_id: str,
        price_id: str,
        trial_days: int = None,
        coupon_id: str = None,
        metadata: dict = None,
    ) -> SubscriptionResult:
        """
        Create a new subscription.

        Args:
            customer_id: Stripe customer ID
            price_id: Stripe price ID for the tier
            trial_days: Number of trial days (None for no trial)
            coupon_id: Promotional coupon to apply
            metadata: Additional metadata

        Returns:
            SubscriptionResult with subscription details
        """
        if not self.enabled:
            return SubscriptionResult(success=False, error="Stripe not configured")

        try:
            params = {
                "customer": customer_id,
                "items": [{"price": price_id}],
                "payment_behavior": "default_incomplete",
                "payment_settings": {
                    "payment_method_types": ["card"],
                    "save_default_payment_method": "on_subscription",
                },
                "expand": ["latest_invoice.payment_intent"],
            }

            if trial_days and trial_days > 0:
                params["trial_period_days"] = trial_days

            if coupon_id:
                params["coupon"] = coupon_id

            if metadata:
                params["metadata"] = metadata

            subscription = stripe.Subscription.create(**params)

            # Get client secret for payment
            client_secret = None
            if subscription.latest_invoice and subscription.latest_invoice.payment_intent:
                client_secret = subscription.latest_invoice.payment_intent.client_secret

            logger.info(f"Created subscription {subscription.id} for customer {customer_id}")

            return SubscriptionResult(
                success=True,
                subscription_id=subscription.id,
                client_secret=client_secret,
                status=subscription.status,
                data=subscription,
            )

        except stripe.error.StripeError as e:
            logger.error(f"Failed to create subscription: {e}")
            return SubscriptionResult(
                success=False,
                error=str(e.user_message if hasattr(e, "user_message") else e),
                error_code=e.code if hasattr(e, "code") else None,
            )

    def get_subscription(self, subscription_id: str) -> StripeResult:
        """Retrieve subscription details."""
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            subscription = stripe.Subscription.retrieve(
                subscription_id, expand=["latest_invoice", "customer"]
            )
            return StripeResult(success=True, data=subscription)
        except stripe.error.StripeError as e:
            logger.error(f"Failed to retrieve subscription: {e}")
            return StripeResult(success=False, error=str(e))

    def update_subscription(
        self,
        subscription_id: str,
        price_id: str = None,
        coupon_id: str = None,
        cancel_at_period_end: bool = None,
        metadata: dict = None,
        proration_behavior: str = "create_prorations",
    ) -> SubscriptionResult:
        """
        Update an existing subscription.

        Args:
            subscription_id: Stripe subscription ID
            price_id: New price ID (for tier change)
            coupon_id: Apply new coupon
            cancel_at_period_end: Schedule cancellation
            metadata: Update metadata
            proration_behavior: How to handle prorations

        Returns:
            SubscriptionResult
        """
        if not self.enabled:
            return SubscriptionResult(success=False, error="Stripe not configured")

        try:
            params = {}

            if price_id:
                # Get current subscription to find item ID
                current = stripe.Subscription.retrieve(subscription_id)
                if current.items.data:
                    params["items"] = [
                        {
                            "id": current.items.data[0].id,
                            "price": price_id,
                        }
                    ]
                params["proration_behavior"] = proration_behavior

            if coupon_id:
                params["coupon"] = coupon_id

            if cancel_at_period_end is not None:
                params["cancel_at_period_end"] = cancel_at_period_end

            if metadata:
                params["metadata"] = metadata

            subscription = stripe.Subscription.modify(subscription_id, **params)

            logger.info(f"Updated subscription {subscription_id}")

            return SubscriptionResult(
                success=True,
                subscription_id=subscription.id,
                status=subscription.status,
                data=subscription,
            )

        except stripe.error.StripeError as e:
            logger.error(f"Failed to update subscription: {e}")
            return SubscriptionResult(
                success=False, error=str(e.user_message if hasattr(e, "user_message") else e)
            )

    def cancel_subscription(
        self, subscription_id: str, immediately: bool = False, cancellation_reason: str = None
    ) -> SubscriptionResult:
        """
        Cancel a subscription.

        Args:
            subscription_id: Stripe subscription ID
            immediately: If True, cancel now; if False, cancel at period end
            cancellation_reason: Reason for cancellation (for records)

        Returns:
            SubscriptionResult
        """
        if not self.enabled:
            return SubscriptionResult(success=False, error="Stripe not configured")

        try:
            if immediately:
                subscription = stripe.Subscription.delete(subscription_id)
                logger.info(f"Cancelled subscription {subscription_id} immediately")
            else:
                subscription = stripe.Subscription.modify(
                    subscription_id,
                    cancel_at_period_end=True,
                    metadata={"cancellation_reason": cancellation_reason}
                    if cancellation_reason
                    else None,
                )
                logger.info(f"Scheduled subscription {subscription_id} for cancellation")

            return SubscriptionResult(
                success=True,
                subscription_id=subscription.id,
                status=subscription.status,
                data=subscription,
            )

        except stripe.error.StripeError as e:
            logger.error(f"Failed to cancel subscription: {e}")
            return SubscriptionResult(
                success=False, error=str(e.user_message if hasattr(e, "user_message") else e)
            )

    def reactivate_subscription(self, subscription_id: str) -> SubscriptionResult:
        """Reactivate a subscription scheduled for cancellation."""
        if not self.enabled:
            return SubscriptionResult(success=False, error="Stripe not configured")

        try:
            subscription = stripe.Subscription.modify(subscription_id, cancel_at_period_end=False)

            logger.info(f"Reactivated subscription {subscription_id}")

            return SubscriptionResult(
                success=True, subscription_id=subscription.id, status=subscription.status
            )

        except stripe.error.StripeError as e:
            logger.error(f"Failed to reactivate subscription: {e}")
            return SubscriptionResult(success=False, error=str(e))

    # ============================================================
    # ONE-TIME PAYMENTS (CREDITS)
    # ============================================================

    def create_payment_intent(
        self,
        customer_id: str,
        amount: float,
        currency: str = "usd",
        description: str = None,
        metadata: dict = None,
    ) -> PaymentResult:
        """
        Create a payment intent for one-time purchase (e.g., credits).

        Args:
            customer_id: Stripe customer ID
            amount: Amount in dollars (will be converted to cents)
            currency: Currency code
            description: Payment description
            metadata: Additional metadata

        Returns:
            PaymentResult with client secret
        """
        if not self.enabled:
            return PaymentResult(success=False, error="Stripe not configured")

        try:
            amount_cents = int(amount * 100)

            params = {
                "amount": amount_cents,
                "currency": currency,
                "customer": customer_id,
                "automatic_payment_methods": {"enabled": True},
            }

            if description:
                params["description"] = description

            if metadata:
                params["metadata"] = metadata

            payment_intent = stripe.PaymentIntent.create(**params)

            logger.info(f"Created payment intent {payment_intent.id} for ${amount}")

            return PaymentResult(
                success=True,
                payment_intent_id=payment_intent.id,
                client_secret=payment_intent.client_secret,
                status=payment_intent.status,
            )

        except stripe.error.StripeError as e:
            logger.error(f"Failed to create payment intent: {e}")
            return PaymentResult(
                success=False, error=str(e.user_message if hasattr(e, "user_message") else e)
            )

    def confirm_payment_intent(self, payment_intent_id: str) -> PaymentResult:
        """Confirm a payment intent (if needed)."""
        if not self.enabled:
            return PaymentResult(success=False, error="Stripe not configured")

        try:
            payment_intent = stripe.PaymentIntent.confirm(payment_intent_id)
            return PaymentResult(
                success=True, payment_intent_id=payment_intent.id, status=payment_intent.status
            )
        except stripe.error.StripeError as e:
            logger.error(f"Failed to confirm payment: {e}")
            return PaymentResult(success=False, error=str(e))

    def get_payment_intent(self, payment_intent_id: str) -> StripeResult:
        """Retrieve payment intent details."""
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            payment_intent = stripe.PaymentIntent.retrieve(payment_intent_id)
            return StripeResult(success=True, data=payment_intent)
        except stripe.error.StripeError as e:
            return StripeResult(success=False, error=str(e))

    # ============================================================
    # COUPONS / PROMOTIONS
    # ============================================================

    def create_coupon(
        self,
        coupon_id: str,
        discount_type: str,
        discount_value: float,
        duration: str = "once",
        duration_months: int = None,
        max_redemptions: int = None,
        metadata: dict = None,
    ) -> StripeResult:
        """
        Create a Stripe coupon for promotions.

        Args:
            coupon_id: Unique coupon identifier
            discount_type: 'percentage' or 'fixed'
            discount_value: Discount amount (percentage or dollars)
            duration: 'once', 'repeating', or 'forever'
            duration_months: Number of months (for 'repeating')
            max_redemptions: Maximum uses
            metadata: Additional data

        Returns:
            StripeResult with coupon ID
        """
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            params = {
                "id": coupon_id,
                "duration": duration,
            }

            if discount_type == "percentage":
                params["percent_off"] = discount_value
            else:  # fixed
                params["amount_off"] = int(discount_value * 100)
                params["currency"] = "usd"

            if duration == "repeating" and duration_months:
                params["duration_in_months"] = duration_months

            if max_redemptions:
                params["max_redemptions"] = max_redemptions

            if metadata:
                params["metadata"] = metadata

            coupon = stripe.Coupon.create(**params)

            logger.info(f"Created coupon {coupon_id}")

            return StripeResult(success=True, data={"coupon_id": coupon.id})

        except stripe.error.StripeError as e:
            logger.error(f"Failed to create coupon: {e}")
            return StripeResult(success=False, error=str(e))

    def delete_coupon(self, coupon_id: str) -> StripeResult:
        """Delete a coupon."""
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            stripe.Coupon.delete(coupon_id)
            logger.info(f"Deleted coupon {coupon_id}")
            return StripeResult(success=True)
        except stripe.error.StripeError as e:
            logger.error(f"Failed to delete coupon: {e}")
            return StripeResult(success=False, error=str(e))

    # ============================================================
    # INVOICES
    # ============================================================

    def get_invoice(self, invoice_id: str) -> StripeResult:
        """Retrieve invoice details."""
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            invoice = stripe.Invoice.retrieve(invoice_id)
            return StripeResult(success=True, data=invoice)
        except stripe.error.StripeError as e:
            return StripeResult(success=False, error=str(e))

    def list_customer_invoices(
        self, customer_id: str, limit: int = 10, status: str = None
    ) -> StripeResult:
        """List invoices for a customer."""
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            params = {
                "customer": customer_id,
                "limit": limit,
            }

            if status:
                params["status"] = status

            invoices = stripe.Invoice.list(**params)
            return StripeResult(success=True, data=invoices.data)
        except stripe.error.StripeError as e:
            return StripeResult(success=False, error=str(e))

    # ============================================================
    # REFUNDS
    # ============================================================

    def create_refund(
        self,
        payment_intent_id: str = None,
        charge_id: str = None,
        amount: float = None,
        reason: str = None,
    ) -> StripeResult:
        """
        Create a refund.

        Args:
            payment_intent_id: Payment intent to refund
            charge_id: Charge to refund (alternative to payment_intent_id)
            amount: Partial refund amount (None for full refund)
            reason: Reason for refund

        Returns:
            StripeResult with refund details
        """
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            params = {}

            if payment_intent_id:
                params["payment_intent"] = payment_intent_id
            elif charge_id:
                params["charge"] = charge_id
            else:
                return StripeResult(
                    success=False, error="Must provide payment_intent_id or charge_id"
                )

            if amount:
                params["amount"] = int(amount * 100)

            if reason:
                params["reason"] = reason  # 'duplicate', 'fraudulent', 'requested_by_customer'

            refund = stripe.Refund.create(**params)

            logger.info(f"Created refund {refund.id}")

            return StripeResult(success=True, data=refund)

        except stripe.error.StripeError as e:
            logger.error(f"Failed to create refund: {e}")
            return StripeResult(success=False, error=str(e))

    # ============================================================
    # WEBHOOKS
    # ============================================================

    def verify_webhook(self, payload: bytes, signature: str) -> tuple[bool, dict | None]:
        """
        Verify and parse a Stripe webhook event.

        Args:
            payload: Raw request body
            signature: Stripe-Signature header

        Returns:
            Tuple of (is_valid, event_data)
        """
        if not self.webhook_secret:
            logger.error("Webhook secret not configured")
            return False, None

        try:
            event = stripe.Webhook.construct_event(payload, signature, self.webhook_secret)
            return True, event
        except ValueError as e:
            logger.error(f"Invalid webhook payload: {e}")
            return False, None
        except stripe.error.SignatureVerificationError as e:
            logger.error(f"Invalid webhook signature: {e}")
            return False, None

    # ============================================================
    # PRODUCTS / PRICES (for admin setup)
    # ============================================================

    def create_product(
        self, name: str, description: str = None, metadata: dict = None
    ) -> StripeResult:
        """Create a Stripe product."""
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            params = {"name": name}
            if description:
                params["description"] = description
            if metadata:
                params["metadata"] = metadata

            product = stripe.Product.create(**params)
            return StripeResult(success=True, data={"product_id": product.id})
        except stripe.error.StripeError as e:
            return StripeResult(success=False, error=str(e))

    def create_price(
        self,
        product_id: str,
        amount: float,
        currency: str = "usd",
        recurring_interval: str = None,
        metadata: dict = None,
    ) -> StripeResult:
        """
        Create a Stripe price.

        Args:
            product_id: Stripe product ID
            amount: Price in dollars
            currency: Currency code
            recurring_interval: 'month' or 'year' for subscriptions (None for one-time)
            metadata: Additional data

        Returns:
            StripeResult with price ID
        """
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            params = {
                "product": product_id,
                "unit_amount": int(amount * 100),
                "currency": currency,
            }

            if recurring_interval:
                params["recurring"] = {"interval": recurring_interval}

            if metadata:
                params["metadata"] = metadata

            price = stripe.Price.create(**params)
            return StripeResult(success=True, data={"price_id": price.id})
        except stripe.error.StripeError as e:
            return StripeResult(success=False, error=str(e))

    # ============================================================
    # BILLING PORTAL
    # ============================================================

    def create_billing_portal_session(self, customer_id: str, return_url: str) -> StripeResult:
        """
        Create a Stripe billing portal session.

        Allows customers to manage their subscription and payment methods.
        """
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            session = stripe.billing_portal.Session.create(
                customer=customer_id, return_url=return_url
            )
            return StripeResult(success=True, data={"url": session.url})
        except stripe.error.StripeError as e:
            return StripeResult(success=False, error=str(e))

    def create_checkout_session(
        self,
        customer_id: str,
        price_id: str,
        success_url: str,
        cancel_url: str,
        mode: str = "subscription",
        trial_days: int = None,
    ) -> StripeResult:
        """
        Create a Stripe Checkout session.

        Redirects customer to Stripe-hosted checkout page.
        """
        if not self.enabled:
            return StripeResult(success=False, error="Stripe not configured")

        try:
            params = {
                "customer": customer_id,
                "line_items": [{"price": price_id, "quantity": 1}],
                "mode": mode,  # 'subscription' or 'payment'
                "success_url": success_url,
                "cancel_url": cancel_url,
            }

            if trial_days and mode == "subscription":
                params["subscription_data"] = {"trial_period_days": trial_days}

            session = stripe.checkout.Session.create(**params)
            return StripeResult(success=True, data={"url": session.url, "session_id": session.id})
        except stripe.error.StripeError as e:
            return StripeResult(success=False, error=str(e))


# Singleton instance
_stripe_service: StripeService | None = None


def get_stripe_service() -> StripeService:
    """Get the global Stripe service instance."""
    global _stripe_service
    if _stripe_service is None:
        _stripe_service = StripeService()
    return _stripe_service
