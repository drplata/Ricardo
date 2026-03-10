"""
Stripe Webhook Event Handler

Processes incoming Stripe webhook events and updates the database accordingly.
Handles subscription lifecycle, payments, and billing events.
"""

import logging
import os
from datetime import UTC, datetime
from typing import Any

from src.database.billing_models import (
    ComputeCredit,
    CreditPurchase,
    CreditTransaction,
    Payment,
    Subscription,
)
from src.database.connection import get_db_session
from src.database.models import User
from src.services.stripe_service import StripeEventType

logger = logging.getLogger(__name__)


class WebhookHandler:
    """
    Handles Stripe webhook events and updates the database.

    Event types handled:
    - Subscription events (created, updated, deleted, trial ending)
    - Invoice events (paid, failed)
    - Payment events (succeeded, failed)
    - Charge events (refunded)
    """

    def __init__(self):
        """Initialize the webhook handler."""
        self.handlers = {
            # Checkout events
            StripeEventType.CHECKOUT_SESSION_COMPLETED.value: self._handle_checkout_completed,
            # Subscription events
            StripeEventType.SUBSCRIPTION_CREATED.value: self._handle_subscription_created,
            StripeEventType.SUBSCRIPTION_UPDATED.value: self._handle_subscription_updated,
            StripeEventType.SUBSCRIPTION_DELETED.value: self._handle_subscription_deleted,
            StripeEventType.SUBSCRIPTION_TRIAL_WILL_END.value: self._handle_trial_ending,
            # Invoice events
            StripeEventType.INVOICE_PAID.value: self._handle_invoice_paid,
            StripeEventType.INVOICE_PAYMENT_FAILED.value: self._handle_payment_failed,
            # Payment events
            StripeEventType.PAYMENT_INTENT_SUCCEEDED.value: self._handle_payment_succeeded,
            # Charge events
            StripeEventType.CHARGE_REFUNDED.value: self._handle_charge_refunded,
            StripeEventType.CHARGE_DISPUTE_CREATED.value: self._handle_dispute_created,
        }

    def handle_event(
        self, event_type: str, event_data: dict[str, Any], event_id: str
    ) -> dict[str, Any]:
        """
        Route and handle a webhook event.

        Args:
            event_type: Stripe event type string
            event_data: Event data object
            event_id: Unique event ID

        Returns:
            Result dictionary
        """
        handler = self.handlers.get(event_type)

        if handler:
            logger.info(f"Processing event: {event_type}")
            return handler(event_data, event_id)
        else:
            logger.info(f"Unhandled event type: {event_type}")
            return {"status": "ignored", "reason": "unhandled_event_type"}

    # ================================================================
    # CHECKOUT HANDLERS
    # ================================================================

    def _handle_checkout_completed(self, data: dict[str, Any], event_id: str) -> dict[str, Any]:
        """
        Handle checkout.session.completed event.

        This is triggered when a customer completes checkout.
        Can be for subscriptions or one-time payments.
        """
        session_id = data.get("id")
        mode = data.get("mode")  # "subscription", "payment", or "setup"
        stripe_customer_id = data.get("customer")
        payment_status = data.get("payment_status")
        subscription_id = data.get("subscription")
        payment_intent = data.get("payment_intent")
        metadata = data.get("metadata", {})

        logger.info(
            f"Checkout completed: session={session_id}, mode={mode}, "
            f"customer={stripe_customer_id}, payment_status={payment_status}"
        )

        with get_db_session() as db:
            # Find user by Stripe customer ID
            user = db.query(User).filter(User.stripe_customer_id == stripe_customer_id).first()

            if not user:
                logger.warning(f"No user found for Stripe customer: {stripe_customer_id}")
                return {"status": "error", "reason": "user_not_found"}

            if mode == "subscription":
                # Subscription checkout - the subscription.created event will handle details
                # Just log for now, subscription handlers will process
                logger.info(
                    f"Subscription checkout completed for user {user.id}, subscription: {subscription_id}"
                )

                # Send welcome email for new subscribers
                try:
                    from src.services.ai_ops_notification_service import (
                        NotificationPriority,
                        NotificationType,
                        get_notification_service,
                    )

                    notif_service = get_notification_service()

                    # Create in-app notification
                    notif_service.create_popup_notification(
                        db=db,
                        title="Welcome to Premium!",
                        message="Thank you for subscribing! You now have access to all premium features.",
                        notification_type=NotificationType.SYSTEM_ALERT,
                        priority=NotificationPriority.MEDIUM,
                        user_id=user.id,
                        link="/dashboard",
                    )

                    # Send welcome email
                    if user.email:
                        tier_name = metadata.get("tier_name", "Premium")
                        html = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; border-radius: 8px 8px 0 0; text-align: center; }}
        .content {{ background: #f8f9fa; padding: 30px; border-radius: 0 0 8px 8px; }}
        .button {{ display: inline-block; padding: 14px 28px; background: #28a745; color: white; text-decoration: none; border-radius: 6px; margin-top: 20px; font-weight: 600; }}
        .features {{ background: white; padding: 20px; border-radius: 8px; margin: 20px 0; }}
        .feature {{ padding: 8px 0; border-bottom: 1px solid #eee; }}
        .feature:last-child {{ border-bottom: none; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1 style="margin: 0;">🎉 Welcome to {tier_name}!</h1>
            <p style="margin: 10px 0 0 0; opacity: 0.9;">Your subscription is now active</p>
        </div>
        <div class="content">
            <p>Hi {user.first_name or user.username},</p>
            <p>Thank you for subscribing to Robo-Advisor {tier_name}! Your account has been upgraded and all premium features are now unlocked.</p>

            <div class="features">
                <h3 style="margin-top: 0;">🚀 Your Premium Features:</h3>
                <div class="feature">✅ Unlimited AI-powered analysis</div>
                <div class="feature">✅ Advanced portfolio optimization</div>
                <div class="feature">✅ Real-time market insights</div>
                <div class="feature">✅ Priority customer support</div>
                <div class="feature">✅ Paper & live trading access</div>
            </div>

            <p>Ready to start?</p>
            <a href="https://roboadvisor.app/dashboard" class="button">Go to Dashboard</a>

            <hr style="border: none; border-top: 1px solid #dee2e6; margin: 30px 0;">
            <p style="font-size: 12px; color: #6c757d;">
                Questions? Reply to this email or visit our help center.<br>
                Manage your subscription anytime at <a href="https://roboadvisor.app/billing">roboadvisor.app/billing</a>
            </p>
        </div>
    </div>
</body>
</html>
"""
                        notif_service.send_email(
                            to_emails=[user.email],
                            subject=f"Welcome to Robo-Advisor {tier_name}! 🎉",
                            body_html=html,
                        )

                except Exception as e:
                    logger.error(f"Failed to send welcome notification: {e}")

                return {
                    "status": "subscription_checkout_completed",
                    "user_id": user.id,
                    "subscription_id": subscription_id,
                }

            elif mode == "payment":
                # One-time payment (e.g., credit purchase)
                logger.info(
                    f"One-time payment completed for user {user.id}, payment_intent: {payment_intent}"
                )

                # Check metadata for payment type
                payment_type = metadata.get("type", "unknown")

                if payment_type == "credit_purchase":
                    # Credit purchase will be handled by payment_intent.succeeded
                    return {
                        "status": "credit_purchase_checkout_completed",
                        "user_id": user.id,
                        "payment_intent": payment_intent,
                    }

                return {
                    "status": "payment_checkout_completed",
                    "user_id": user.id,
                    "payment_intent": payment_intent,
                }

            elif mode == "setup":
                # Setup mode - payment method saved for future use
                setup_intent = data.get("setup_intent")
                logger.info(f"Setup completed for user {user.id}, setup_intent: {setup_intent}")

                return {
                    "status": "setup_completed",
                    "user_id": user.id,
                    "setup_intent": setup_intent,
                }

            return {"status": "completed", "mode": mode}

    # ================================================================
    # SUBSCRIPTION HANDLERS
    # ================================================================

    def _handle_subscription_created(self, data: dict[str, Any], event_id: str) -> dict[str, Any]:
        """Handle new subscription creation."""
        stripe_subscription_id = data.get("id")
        stripe_customer_id = data.get("customer")
        status = data.get("status")

        logger.info(
            f"Subscription created: {stripe_subscription_id} for customer {stripe_customer_id}"
        )

        with get_db_session() as db:
            # Find user by Stripe customer ID
            user = db.query(User).filter(User.stripe_customer_id == stripe_customer_id).first()

            if not user:
                logger.warning(f"No user found for Stripe customer: {stripe_customer_id}")
                return {"status": "error", "reason": "user_not_found"}

            # Check if subscription already exists
            existing = (
                db.query(Subscription)
                .filter(Subscription.stripe_subscription_id == stripe_subscription_id)
                .first()
            )

            if existing:
                logger.info(f"Subscription already exists: {stripe_subscription_id}")
                return {"status": "exists"}

            # Get tier from price metadata
            items = data.get("items", {}).get("data", [])
            tier_id = None
            if items:
                price = items[0].get("price", {})
                tier_id = price.get("metadata", {}).get("tier_id")

            # Create subscription record
            subscription = Subscription(
                user_id=user.id,
                tier_id=int(tier_id) if tier_id else None,
                stripe_subscription_id=stripe_subscription_id,
                status=status,
                current_period_start=datetime.fromtimestamp(data.get("current_period_start", 0)),
                current_period_end=datetime.fromtimestamp(data.get("current_period_end", 0)),
                trial_end=datetime.fromtimestamp(data["trial_end"])
                if data.get("trial_end")
                else None,
            )

            db.add(subscription)
            db.commit()

            logger.info(f"Created subscription record for user {user.id}")

            # Initialize compute credits if not exists
            credits = db.query(ComputeCredit).filter(ComputeCredit.user_id == user.id).first()

            if not credits:
                credits = ComputeCredit(
                    user_id=user.id, balance=0.0, lifetime_purchased=0.0, lifetime_consumed=0.0
                )
                db.add(credits)
                db.commit()

            return {"status": "created", "subscription_id": subscription.subscription_id}

    def _handle_subscription_updated(self, data: dict[str, Any], event_id: str) -> dict[str, Any]:
        """Handle subscription updates (tier changes, status changes)."""
        stripe_subscription_id = data.get("id")
        status = data.get("status")
        cancel_at_period_end = data.get("cancel_at_period_end", False)

        logger.info(f"Subscription updated: {stripe_subscription_id} -> {status}")

        with get_db_session() as db:
            subscription = (
                db.query(Subscription)
                .filter(Subscription.stripe_subscription_id == stripe_subscription_id)
                .first()
            )

            if not subscription:
                logger.warning(f"Subscription not found: {stripe_subscription_id}")
                return {"status": "error", "reason": "subscription_not_found"}

            # Update subscription
            subscription.status = status
            subscription.cancel_at_period_end = cancel_at_period_end
            subscription.current_period_start = datetime.fromtimestamp(
                data.get("current_period_start", 0)
            )
            subscription.current_period_end = datetime.fromtimestamp(
                data.get("current_period_end", 0)
            )

            if data.get("canceled_at"):
                subscription.cancelled_at = datetime.fromtimestamp(data["canceled_at"])

            # Check for tier change
            items = data.get("items", {}).get("data", [])
            if items:
                price = items[0].get("price", {})
                tier_id = price.get("metadata", {}).get("tier_id")
                if tier_id:
                    subscription.tier_id = int(tier_id)

            db.commit()

            return {"status": "updated"}

    def _handle_subscription_deleted(self, data: dict[str, Any], event_id: str) -> dict[str, Any]:
        """Handle subscription cancellation/deletion."""
        stripe_subscription_id = data.get("id")

        logger.info(f"Subscription deleted: {stripe_subscription_id}")

        with get_db_session() as db:
            subscription = (
                db.query(Subscription)
                .filter(Subscription.stripe_subscription_id == stripe_subscription_id)
                .first()
            )

            if not subscription:
                return {"status": "error", "reason": "subscription_not_found"}

            subscription.status = "cancelled"
            subscription.cancelled_at = datetime.now(UTC)

            db.commit()

            return {"status": "cancelled"}

    def _handle_trial_ending(self, data: dict[str, Any], event_id: str) -> dict[str, Any]:
        """Handle trial ending notification (3 days before)."""
        stripe_subscription_id = data.get("id")
        stripe_customer_id = data.get("customer")
        trial_end = data.get("trial_end")

        logger.info(f"Trial ending soon for subscription: {stripe_subscription_id}")

        with get_db_session() as db:
            user = db.query(User).filter(User.stripe_customer_id == stripe_customer_id).first()

            if user:
                try:
                    from src.services.ai_ops_notification_service import (
                        NotificationPriority,
                        NotificationType,
                        get_notification_service,
                    )

                    notif_service = get_notification_service()

                    # Calculate days remaining
                    days_remaining = 3  # Default
                    if trial_end:
                        from datetime import datetime

                        end_date = datetime.fromtimestamp(trial_end)
                        days_remaining = (end_date - datetime.now(UTC)).days

                    # Create in-app notification
                    notif_service.create_popup_notification(
                        db=db,
                        title="Trial Ending Soon",
                        message=f"Your free trial ends in {days_remaining} days. Upgrade now to keep access to all features!",
                        notification_type=NotificationType.SYSTEM_ALERT,
                        priority=NotificationPriority.HIGH,
                        user_id=user.id,
                        link="/billing",
                    )

                    # Send email
                    if user.email:
                        html = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background: #ffc107; color: #212529; padding: 20px; border-radius: 8px 8px 0 0; }}
        .content {{ background: #f8f9fa; padding: 20px; border-radius: 0 0 8px 8px; }}
        .button {{ display: inline-block; padding: 12px 24px; background: #28a745; color: white; text-decoration: none; border-radius: 4px; margin-top: 16px; }}
        .features {{ background: white; padding: 16px; border-radius: 8px; margin: 16px 0; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h2 style="margin: 0;">⏰ Your Trial Ends in {days_remaining} Days</h2>
        </div>
        <div class="content">
            <p>Hi {user.first_name or user.username},</p>
            <p>We hope you've been enjoying your Robo-Advisor trial! Your free trial will end soon.</p>

            <div class="features">
                <h3 style="margin-top: 0;">Keep access to:</h3>
                <ul>
                    <li>AI-powered investment analysis</li>
                    <li>Portfolio optimization</li>
                    <li>Paper trading</li>
                    <li>Strategy recommendations</li>
                </ul>
            </div>

            <p>Upgrade now to continue using all features without interruption:</p>
            <a href="https://roboadvisor.app/billing" class="button">Choose a Plan</a>

            <hr style="border: none; border-top: 1px solid #dee2e6; margin: 20px 0;">
            <p style="font-size: 12px; color: #6c757d;">
                Questions? Reply to this email or visit our help center.
            </p>
        </div>
    </div>
</body>
</html>
"""
                        notif_service.send_email(
                            to_emails=[user.email],
                            subject=f"Your Robo-Advisor trial ends in {days_remaining} days",
                            body_html=html,
                        )

                    logger.info(f"Trial ending notification sent to user {user.id}")

                except Exception as e:
                    logger.error(f"Failed to send trial ending notification: {e}")

        return {"status": "notified"}

    # ================================================================
    # INVOICE/PAYMENT HANDLERS
    # ================================================================

    def _handle_invoice_paid(self, data: dict[str, Any], event_id: str) -> dict[str, Any]:
        """Handle successful invoice payment."""
        invoice_id = data.get("id")
        stripe_customer_id = data.get("customer")
        amount_paid = data.get("amount_paid", 0) / 100  # Convert from cents
        subscription_id = data.get("subscription")

        logger.info(f"Invoice paid: {invoice_id} for ${amount_paid}")

        with get_db_session() as db:
            user = db.query(User).filter(User.stripe_customer_id == stripe_customer_id).first()

            if not user:
                return {"status": "error", "reason": "user_not_found"}

            # Find subscription
            subscription = None
            if subscription_id:
                subscription = (
                    db.query(Subscription)
                    .filter(Subscription.stripe_subscription_id == subscription_id)
                    .first()
                )

            # Record payment
            payment = Payment(
                user_id=user.id,
                subscription_id=subscription.subscription_id if subscription else None,
                stripe_payment_intent_id=data.get("payment_intent"),
                stripe_invoice_id=invoice_id,
                amount=amount_paid,
                currency=data.get("currency", "usd"),
                status="succeeded",
                payment_type="subscription",
                paid_at=datetime.now(UTC),
            )

            db.add(payment)
            db.commit()

            return {"status": "recorded", "payment_id": payment.payment_id}

    def _handle_payment_failed(self, data: dict[str, Any], event_id: str) -> dict[str, Any]:
        """Handle failed payment with notification and dunning."""
        invoice_id = data.get("id")
        stripe_customer_id = data.get("customer")
        attempt_count = data.get("attempt_count", 1)
        next_attempt = data.get("next_payment_attempt")

        logger.warning(f"Payment failed for invoice {invoice_id} (attempt {attempt_count})")

        with get_db_session() as db:
            user = db.query(User).filter(User.stripe_customer_id == stripe_customer_id).first()

            if user:
                # Send notification about failed payment
                try:
                    from src.services.ai_ops_notification_service import (
                        NotificationPriority,
                        NotificationType,
                        get_notification_service,
                    )

                    notif_service = get_notification_service()

                    # Determine priority based on attempt count
                    if attempt_count >= 3:
                        priority = NotificationPriority.CRITICAL
                        subject = "[URGENT] Payment Failed - Action Required"
                    elif attempt_count >= 2:
                        priority = NotificationPriority.HIGH
                        subject = "Payment Failed - Please Update Payment Method"
                    else:
                        priority = NotificationPriority.MEDIUM
                        subject = "Payment Failed - We'll Retry Soon"

                    # Create in-app notification
                    notif_service.create_popup_notification(
                        db=db,
                        title="Payment Failed",
                        message=f"Your payment could not be processed (attempt {attempt_count}). Please update your payment method to avoid service interruption.",
                        notification_type=NotificationType.SYSTEM_ALERT,
                        priority=priority,
                        user_id=user.id,
                        link="/billing",
                    )

                    # Send email notification
                    if user.email:
                        next_retry = ""
                        if next_attempt:
                            from datetime import datetime

                            retry_date = datetime.fromtimestamp(next_attempt)
                            next_retry = f"<p>We'll automatically retry on <strong>{retry_date.strftime('%B %d, %Y')}</strong>.</p>"

                        html = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background: #dc3545; color: white; padding: 20px; border-radius: 8px 8px 0 0; }}
        .content {{ background: #f8f9fa; padding: 20px; border-radius: 0 0 8px 8px; }}
        .button {{ display: inline-block; padding: 12px 24px; background: #007bff; color: white; text-decoration: none; border-radius: 4px; margin-top: 16px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h2 style="margin: 0;">⚠️ Payment Failed</h2>
        </div>
        <div class="content">
            <p>Hi {user.first_name or user.username},</p>
            <p>We couldn't process your payment for your Robo-Advisor subscription.</p>
            <p><strong>Attempt:</strong> {attempt_count}</p>
            {next_retry}
            <p>To avoid any interruption to your service, please update your payment method:</p>
            <a href="https://roboadvisor.app/billing" class="button">Update Payment Method</a>
            <hr style="border: none; border-top: 1px solid #dee2e6; margin: 20px 0;">
            <p style="font-size: 12px; color: #6c757d;">
                If you have any questions, please contact our support team.
            </p>
        </div>
    </div>
</body>
</html>
"""
                        notif_service.send_email(
                            to_emails=[user.email], subject=subject, body_html=html
                        )

                    # Trigger dunning flow if multiple failures
                    if attempt_count >= 3:
                        # Mark subscription for potential suspension
                        subscription = (
                            db.query(Subscription).filter(Subscription.user_id == user.id).first()
                        )
                        if subscription:
                            subscription.status = "past_due"
                            db.commit()
                            logger.warning(
                                f"Subscription {subscription.subscription_id} marked as past_due after {attempt_count} failed payments"
                            )

                    logger.info(f"Payment failure notification sent to user {user.id}")

                except Exception as e:
                    logger.error(f"Failed to send payment failure notification: {e}")

        return {"status": "recorded", "attempt_count": attempt_count, "notifications_sent": True}

    def _handle_payment_succeeded(self, data: dict[str, Any], event_id: str) -> dict[str, Any]:
        """Handle successful one-time payment (credit purchases)."""
        payment_intent_id = data.get("id")
        stripe_customer_id = data.get("customer")
        amount = data.get("amount", 0) / 100  # Convert from cents
        metadata = data.get("metadata", {})

        # Check if this is a credit purchase
        if metadata.get("type") != "credit_purchase":
            return {"status": "ignored", "reason": "not_credit_purchase"}

        # SECURITY: Derive credit amount from the verified payment amount,
        # NOT from client-controlled metadata (which could be forged).
        # 1 credit = $1 (adjust multiplier if pricing changes)
        CREDIT_PER_DOLLAR = 1.0
        credit_amount = round(amount * CREDIT_PER_DOLLAR, 2)

        logger.info(f"Credit purchase succeeded: ${amount} -> {credit_amount} credits")

        with get_db_session() as db:
            user = db.query(User).filter(User.stripe_customer_id == stripe_customer_id).first()

            if not user:
                return {"status": "error", "reason": "user_not_found"}

            # Find pending credit purchase
            purchase = (
                db.query(CreditPurchase)
                .filter(CreditPurchase.stripe_payment_intent_id == payment_intent_id)
                .first()
            )

            if purchase:
                purchase.status = "completed"
                purchase.completed_at = datetime.now(UTC)

            # Add credits to user's balance
            credits = db.query(ComputeCredit).filter(ComputeCredit.user_id == user.id).first()

            if not credits:
                credits = ComputeCredit(
                    user_id=user.id, balance=0.0, lifetime_purchased=0.0, lifetime_consumed=0.0
                )
                db.add(credits)

            credits.balance += credit_amount
            credits.lifetime_purchased += credit_amount

            # Record transaction
            transaction = CreditTransaction(
                user_id=user.id,
                amount=credit_amount,
                transaction_type="purchase",
                description=f"Credit purchase (${amount})",
                stripe_payment_intent_id=payment_intent_id,
                balance_after=credits.balance,
            )

            db.add(transaction)

            # Record payment
            payment = Payment(
                user_id=user.id,
                credit_purchase_id=purchase.purchase_id if purchase else None,
                stripe_payment_intent_id=payment_intent_id,
                amount=amount,
                currency="usd",
                status="succeeded",
                payment_type="credit_purchase",
                paid_at=datetime.now(UTC),
            )

            db.add(payment)
            db.commit()

            logger.info(f"Added {credit_amount} credits to user {user.id}")

            return {
                "status": "credited",
                "user_id": user.id,
                "credits_added": credit_amount,
                "new_balance": credits.balance,
            }

    def _handle_charge_refunded(self, data: dict[str, Any], event_id: str) -> dict[str, Any]:
        """Handle refund events."""
        charge_id = data.get("id")
        amount_refunded = data.get("amount_refunded", 0) / 100
        payment_intent = data.get("payment_intent")

        logger.info(f"Charge refunded: {charge_id} for ${amount_refunded}")

        with get_db_session() as db:
            # Find the payment
            payment = (
                db.query(Payment).filter(Payment.stripe_payment_intent_id == payment_intent).first()
            )

            if payment:
                payment.status = "refunded"
                payment.refunded_at = datetime.now(UTC)
                payment.refund_amount = amount_refunded

                # If credit purchase, deduct credits
                if payment.payment_type == "credit_purchase" and payment.user_id:
                    credits = (
                        db.query(ComputeCredit)
                        .filter(ComputeCredit.user_id == payment.user_id)
                        .first()
                    )

                    if credits:
                        # Deduct refunded credits
                        credits.balance = max(0, credits.balance - amount_refunded)

                        # Record transaction
                        transaction = CreditTransaction(
                            user_id=payment.user_id,
                            amount=-amount_refunded,
                            transaction_type="refund",
                            description=f"Refund for payment {payment_intent}",
                            balance_after=credits.balance,
                        )
                        db.add(transaction)

                db.commit()

            return {"status": "refunded", "amount": amount_refunded}

    def _handle_dispute_created(self, data: dict[str, Any], event_id: str) -> dict[str, Any]:
        """
        Handle charge.dispute.created event.

        Disputes require immediate attention - notify admins and
        optionally suspend the user's account.
        """
        dispute_id = data.get("id")
        charge_id = data.get("charge")
        amount = data.get("amount", 0) / 100  # Convert from cents
        reason = data.get("reason", "unknown")
        status = data.get("status")
        payment_intent = data.get("payment_intent")

        logger.warning(
            f"Dispute created: {dispute_id}, charge={charge_id}, amount=${amount}, reason={reason}"
        )

        with get_db_session() as db:
            # Find the payment and user
            payment = None
            user = None

            if payment_intent:
                payment = (
                    db.query(Payment)
                    .filter(Payment.stripe_payment_intent_id == payment_intent)
                    .first()
                )

                if payment:
                    user = db.query(User).get(payment.user_id)

            # Record the dispute
            if payment:
                payment.dispute_id = dispute_id
                payment.dispute_status = status
                payment.dispute_reason = reason
                db.commit()

            # Send admin notification
            try:
                from src.services.ai_ops_notification_service import (
                    NotificationPriority,
                    NotificationType,
                    get_notification_service,
                )

                notif_service = get_notification_service()

                # Get admin users to notify
                from src.auth.rbac import Role

                admins = db.query(User).filter(User.role == Role.ADMIN).all()

                for admin in admins:
                    notif_service.create_popup_notification(
                        db=db,
                        title="⚠️ Payment Dispute Created",
                        message=f"Dispute {dispute_id[:8]}... for ${amount:.2f} - Reason: {reason}. Immediate action required.",
                        notification_type=NotificationType.SYSTEM_ALERT,
                        priority=NotificationPriority.CRITICAL,
                        user_id=admin.id,
                        link="/admin/billing",
                    )

                # Send email to support/admin email
                admin_email = os.getenv("ADMIN_EMAIL", "support@roboadvisor.app")

                user_info = ""
                if user:
                    user_info = f"""
                    <p><strong>User:</strong> {user.email} (ID: {user.id})</p>
                    <p><strong>Username:</strong> {user.username}</p>
                    """

                html = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background: #dc3545; color: white; padding: 20px; border-radius: 8px 8px 0 0; }}
        .content {{ background: #f8f9fa; padding: 20px; border-radius: 0 0 8px 8px; }}
        .details {{ background: white; padding: 16px; border-radius: 8px; margin: 16px 0; }}
        .button {{ display: inline-block; padding: 12px 24px; background: #007bff; color: white; text-decoration: none; border-radius: 4px; margin-top: 16px; }}
        .urgent {{ color: #dc3545; font-weight: bold; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h2 style="margin: 0;">⚠️ Payment Dispute Alert</h2>
        </div>
        <div class="content">
            <p class="urgent">A customer has disputed a charge. Immediate action required.</p>

            <div class="details">
                <h3 style="margin-top: 0;">Dispute Details:</h3>
                <p><strong>Dispute ID:</strong> {dispute_id}</p>
                <p><strong>Amount:</strong> ${amount:.2f}</p>
                <p><strong>Reason:</strong> {reason}</p>
                <p><strong>Status:</strong> {status}</p>
                <p><strong>Charge ID:</strong> {charge_id}</p>
                {user_info}
            </div>

            <p><strong>Required Actions:</strong></p>
            <ol>
                <li>Review the dispute in Stripe Dashboard</li>
                <li>Gather evidence (invoices, terms of service, etc.)</li>
                <li>Submit response before deadline</li>
                <li>Consider contacting the customer directly</li>
            </ol>

            <a href="https://dashboard.stripe.com/disputes/{dispute_id}" class="button">View in Stripe</a>

            <hr style="border: none; border-top: 1px solid #dee2e6; margin: 20px 0;">
            <p style="font-size: 12px; color: #6c757d;">
                Disputes typically have 7-21 days to respond. Acting quickly is important.
            </p>
        </div>
    </div>
</body>
</html>
"""

                notif_service.send_email(
                    to_emails=[admin_email],
                    subject=f"[URGENT] Payment Dispute: ${amount:.2f} - {reason}",
                    body_html=html,
                )

                logger.info("Dispute notification sent to admins")

            except Exception as e:
                logger.error(f"Failed to send dispute notification: {e}")

            return {
                "status": "dispute_recorded",
                "dispute_id": dispute_id,
                "amount": amount,
                "reason": reason,
            }


# Singleton instance
_webhook_handler: WebhookHandler | None = None


def get_webhook_handler() -> WebhookHandler:
    """Get the global webhook handler instance."""
    global _webhook_handler
    if _webhook_handler is None:
        _webhook_handler = WebhookHandler()
    return _webhook_handler
