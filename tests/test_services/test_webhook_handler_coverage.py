"""
Comprehensive tests for src/services/webhook_handler.py

Targets ~78 missed lines (68% → ~95%+ coverage).
Covers all Stripe webhook handlers: checkout, subscription CRUD,
trial ending, invoice/payment, refund, dispute, and the singleton.
"""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

# ────────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────────


def _make_db_session_mock(user=None, subscription=None, credits=None, payment=None, purchase=None):
    """
    Build a mock get_db_session context manager returning a mock db.

    The db.query().filter().first() chain is configured per model.
    """
    db = MagicMock()

    # Build a map of model → first() result
    model_results = {}

    # We need to import the models used in the handler
    from src.database.billing_models import (
        ComputeCredit,
        CreditPurchase,
        Payment,
        Subscription,
    )
    from src.database.models import User as UserModel

    if user is not None:
        model_results[UserModel] = user
    if subscription is not None:
        model_results[Subscription] = subscription
    if credits is not None:
        model_results[ComputeCredit] = credits
    if payment is not None:
        model_results[Payment] = payment
    if purchase is not None:
        model_results[CreditPurchase] = purchase

    def query_side_effect(model):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = model_results.get(model)
        # Support .get() for User model
        if model == UserModel and user is not None:
            q.get.return_value = user
        else:
            q.get.return_value = None
        # Support .all() for admin queries
        if model == UserModel:
            q.all.return_value = [user] if user else []
        return q

    db.query.side_effect = query_side_effect
    return db


def _db_ctx(db):
    """Create a get_db_session context manager mock."""
    from contextlib import contextmanager

    @contextmanager
    def ctx():
        yield db

    return ctx


# ────────────────────────────────────────────────────────────────────
# WebhookHandler instantiation & routing
# ────────────────────────────────────────────────────────────────────


class TestWebhookHandlerInit:
    def test_handler_has_all_event_types(self):
        from src.services.webhook_handler import WebhookHandler

        wh = WebhookHandler()
        assert "checkout.session.completed" in wh.handlers
        assert "customer.subscription.created" in wh.handlers
        assert "customer.subscription.updated" in wh.handlers
        assert "customer.subscription.deleted" in wh.handlers
        assert "customer.subscription.trial_will_end" in wh.handlers
        assert "invoice.paid" in wh.handlers
        assert "invoice.payment_failed" in wh.handlers
        assert "payment_intent.succeeded" in wh.handlers
        assert "charge.refunded" in wh.handlers
        assert "charge.dispute.created" in wh.handlers

    def test_unhandled_event(self):
        from src.services.webhook_handler import WebhookHandler

        wh = WebhookHandler()
        result = wh.handle_event("unknown.event.type", {}, "evt_123")
        assert result["status"] == "ignored"


# ────────────────────────────────────────────────────────────────────
# Checkout
# ────────────────────────────────────────────────────────────────────


class TestCheckoutCompleted:
    @patch("src.services.webhook_handler.get_db_session")
    def test_subscription_checkout(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        user.first_name = "Alice"
        user.username = "alice"
        user.email = "alice@example.com"

        db = _make_db_session_mock(user=user)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "cs_123",
            "mode": "subscription",
            "customer": "cus_123",
            "payment_status": "paid",
            "subscription": "sub_123",
            "metadata": {"tier_name": "Pro"},
        }
        with patch("src.services.webhook_handler.get_db_session", return_value=_db_ctx(db)()):
            result = wh.handle_event("checkout.session.completed", data, "evt_1")

        assert (
            "subscription" in result["status"].lower()
            or result["status"] == "subscription_checkout_completed"
        )

    @patch("src.services.webhook_handler.get_db_session")
    def test_payment_checkout(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        db = _make_db_session_mock(user=user)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "cs_456",
            "mode": "payment",
            "customer": "cus_456",
            "payment_status": "paid",
            "payment_intent": "pi_456",
            "metadata": {"type": "credit_purchase"},
        }

        result = wh.handle_event("checkout.session.completed", data, "evt_2")
        assert result["status"] == "credit_purchase_checkout_completed"

    @patch("src.services.webhook_handler.get_db_session")
    def test_payment_checkout_non_credit(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        db = _make_db_session_mock(user=user)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "cs_789",
            "mode": "payment",
            "customer": "cus_789",
            "payment_status": "paid",
            "payment_intent": "pi_789",
            "metadata": {},
        }

        result = wh.handle_event("checkout.session.completed", data, "evt_3")
        assert result["status"] == "payment_checkout_completed"

    @patch("src.services.webhook_handler.get_db_session")
    def test_setup_checkout(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        db = _make_db_session_mock(user=user)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "cs_setup",
            "mode": "setup",
            "customer": "cus_setup",
            "payment_status": "no_payment_required",
            "setup_intent": "seti_123",
            "metadata": {},
        }

        result = wh.handle_event("checkout.session.completed", data, "evt_4")
        assert result["status"] == "setup_completed"

    @patch("src.services.webhook_handler.get_db_session")
    def test_user_not_found(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        db = _make_db_session_mock(user=None)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "cs_no_user",
            "mode": "subscription",
            "customer": "cus_missing",
            "metadata": {},
        }

        result = wh.handle_event("checkout.session.completed", data, "evt_5")
        assert result["status"] == "error"
        assert result["reason"] == "user_not_found"

    @patch("src.services.webhook_handler.get_db_session")
    def test_unknown_mode(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        db = _make_db_session_mock(user=user)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {"id": "cs_unk", "mode": "future_mode", "customer": "cus_unk", "metadata": {}}

        result = wh.handle_event("checkout.session.completed", data, "evt_6")
        assert result["status"] == "completed"


# ────────────────────────────────────────────────────────────────────
# Subscription lifecycle
# ────────────────────────────────────────────────────────────────────


class TestSubscriptionCreated:
    @patch("src.services.webhook_handler.get_db_session")
    def test_creates_subscription(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1

        db = _make_db_session_mock(user=user, subscription=None, credits=None)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "sub_new",
            "customer": "cus_new",
            "status": "active",
            "current_period_start": 1700000000,
            "current_period_end": 1702600000,
            "trial_end": None,
            "items": {"data": [{"price": {"metadata": {"tier_id": "2"}}}]},
        }

        result = wh.handle_event("customer.subscription.created", data, "evt_7")
        assert result["status"] == "created"
        assert db.add.called

    @patch("src.services.webhook_handler.get_db_session")
    def test_subscription_already_exists(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        existing_sub = MagicMock()

        db = _make_db_session_mock(user=user, subscription=existing_sub)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "sub_exists",
            "customer": "cus_1",
            "status": "active",
            "current_period_start": 0,
            "current_period_end": 0,
            "items": {"data": []},
        }

        result = wh.handle_event("customer.subscription.created", data, "evt_8")
        assert result["status"] == "exists"

    @patch("src.services.webhook_handler.get_db_session")
    def test_subscription_user_not_found(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        db = _make_db_session_mock(user=None)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "sub_no_user",
            "customer": "cus_gone",
            "status": "active",
            "current_period_start": 0,
            "current_period_end": 0,
            "items": {"data": []},
        }

        result = wh.handle_event("customer.subscription.created", data, "evt_9")
        assert result["status"] == "error"


class TestSubscriptionUpdated:
    @patch("src.services.webhook_handler.get_db_session")
    def test_updates_subscription(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        sub = MagicMock()
        sub.subscription_id = 1
        db = _make_db_session_mock(subscription=sub)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "sub_upd",
            "status": "active",
            "cancel_at_period_end": False,
            "current_period_start": 1700000000,
            "current_period_end": 1702600000,
            "canceled_at": None,
            "items": {"data": [{"price": {"metadata": {"tier_id": "3"}}}]},
        }

        result = wh.handle_event("customer.subscription.updated", data, "evt_10")
        assert result["status"] == "updated"

    @patch("src.services.webhook_handler.get_db_session")
    def test_subscription_not_found(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        db = _make_db_session_mock(subscription=None)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "sub_missing",
            "status": "active",
            "cancel_at_period_end": False,
            "current_period_start": 0,
            "current_period_end": 0,
            "items": {"data": []},
        }

        result = wh.handle_event("customer.subscription.updated", data, "evt_11")
        assert result["status"] == "error"
        assert result["reason"] == "subscription_not_found"

    @patch("src.services.webhook_handler.get_db_session")
    def test_cancelled_at_set(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        sub = MagicMock()
        db = _make_db_session_mock(subscription=sub)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "sub_cancel",
            "status": "active",
            "cancel_at_period_end": True,
            "current_period_start": 1700000000,
            "current_period_end": 1702600000,
            "canceled_at": 1701000000,
            "items": {"data": []},
        }

        result = wh.handle_event("customer.subscription.updated", data, "evt_12")
        assert result["status"] == "updated"


class TestSubscriptionDeleted:
    @patch("src.services.webhook_handler.get_db_session")
    def test_deletes_subscription(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        sub = MagicMock()
        db = _make_db_session_mock(subscription=sub)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {"id": "sub_del"}

        result = wh.handle_event("customer.subscription.deleted", data, "evt_13")
        assert result["status"] == "cancelled"
        assert sub.status == "cancelled"

    @patch("src.services.webhook_handler.get_db_session")
    def test_subscription_not_found(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        db = _make_db_session_mock(subscription=None)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {"id": "sub_gone"}

        result = wh.handle_event("customer.subscription.deleted", data, "evt_14")
        assert result["status"] == "error"


# ────────────────────────────────────────────────────────────────────
# Trial ending
# ────────────────────────────────────────────────────────────────────


class TestTrialEnding:
    @patch("src.services.webhook_handler.get_db_session")
    def test_trial_ending_notification(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        user.first_name = "Bob"
        user.username = "bob"
        user.email = "bob@example.com"

        db = _make_db_session_mock(user=user)
        mock_gds.return_value = _db_ctx(db)()

        notif = MagicMock()
        with patch(
            "src.services.ai_ops_notification_service.get_notification_service", return_value=notif
        ):
            wh = WebhookHandler()
            data = {
                "id": "sub_trial",
                "customer": "cus_trial",
                "trial_end": int(datetime.now(UTC).timestamp()) + 86400 * 3,
            }

            result = wh.handle_event("customer.subscription.trial_will_end", data, "evt_15")

        assert result["status"] == "notified"

    @patch("src.services.webhook_handler.get_db_session")
    def test_trial_ending_no_email(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        user.email = None  # no email

        db = _make_db_session_mock(user=user)
        mock_gds.return_value = _db_ctx(db)()

        notif = MagicMock()
        with patch(
            "src.services.ai_ops_notification_service.get_notification_service", return_value=notif
        ):
            wh = WebhookHandler()
            data = {"id": "sub_t2", "customer": "cus_t2", "trial_end": None}
            result = wh.handle_event("customer.subscription.trial_will_end", data, "evt_16")

        assert result["status"] == "notified"

    @patch("src.services.webhook_handler.get_db_session")
    def test_trial_ending_no_user(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        db = _make_db_session_mock(user=None)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {"id": "sub_t3", "customer": "cus_missing"}

        result = wh.handle_event("customer.subscription.trial_will_end", data, "evt_17")
        assert result["status"] == "notified"


# ────────────────────────────────────────────────────────────────────
# Invoice & Payment
# ────────────────────────────────────────────────────────────────────


class TestInvoicePaid:
    @patch("src.services.webhook_handler.Payment", MagicMock)
    @patch("src.services.webhook_handler.get_db_session")
    def test_records_payment(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        sub = MagicMock()
        sub.subscription_id = 10

        db = _make_db_session_mock(user=user, subscription=sub)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "inv_123",
            "customer": "cus_inv",
            "amount_paid": 2999,
            "subscription": "sub_inv",
            "payment_intent": "pi_inv",
            "currency": "usd",
        }

        result = wh.handle_event("invoice.paid", data, "evt_18")
        assert result["status"] == "recorded"

    @patch("src.services.webhook_handler.get_db_session")
    def test_user_not_found(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        db = _make_db_session_mock(user=None)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {"id": "inv_nope", "customer": "cus_gone", "amount_paid": 0}

        result = wh.handle_event("invoice.paid", data, "evt_19")
        assert result["status"] == "error"


class TestPaymentFailed:
    @patch("src.services.webhook_handler.get_db_session")
    def test_first_failure(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        user.first_name = "Carol"
        user.username = "carol"
        user.email = "carol@example.com"

        db = _make_db_session_mock(user=user)
        mock_gds.return_value = _db_ctx(db)()

        notif = MagicMock()
        with patch(
            "src.services.ai_ops_notification_service.get_notification_service", return_value=notif
        ):
            wh = WebhookHandler()
            data = {
                "id": "inv_fail_1",
                "customer": "cus_fail",
                "attempt_count": 1,
                "next_payment_attempt": int(datetime.now(UTC).timestamp()) + 86400 * 3,
            }

            result = wh.handle_event("invoice.payment_failed", data, "evt_20")

        assert result["status"] == "recorded"

    @patch("src.services.webhook_handler.get_db_session")
    def test_third_failure_past_due(self, mock_gds):
        """After 3+ failures, subscription should be marked past_due."""
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        user.email = "carol@example.com"
        user.first_name = "Carol"
        user.username = "carol"

        sub = MagicMock()
        sub.subscription_id = 5

        db = _make_db_session_mock(user=user, subscription=sub)
        mock_gds.return_value = _db_ctx(db)()

        notif = MagicMock()
        with patch(
            "src.services.ai_ops_notification_service.get_notification_service", return_value=notif
        ):
            wh = WebhookHandler()
            data = {
                "id": "inv_fail_3",
                "customer": "cus_fail",
                "attempt_count": 3,
                "next_payment_attempt": None,
            }

            result = wh.handle_event("invoice.payment_failed", data, "evt_21")

        assert result["status"] == "recorded"
        assert sub.status == "past_due"

    @patch("src.services.webhook_handler.get_db_session")
    def test_no_user(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        db = _make_db_session_mock(user=None)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {"id": "inv_fail_none", "customer": "cus_gone", "attempt_count": 1}

        result = wh.handle_event("invoice.payment_failed", data, "evt_22")
        assert result["status"] == "recorded"


# ────────────────────────────────────────────────────────────────────
# Payment Succeeded (credit purchase)
# ────────────────────────────────────────────────────────────────────


class TestPaymentSucceeded:
    @patch("src.services.webhook_handler.CreditTransaction", MagicMock)
    @patch("src.services.webhook_handler.Payment", MagicMock)
    @patch("src.services.webhook_handler.get_db_session")
    def test_credit_purchase(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        user.stripe_customer_id = "cus_credit"

        credits_obj = MagicMock()
        credits_obj.balance = 10.0
        credits_obj.lifetime_purchased = 50.0

        purchase = MagicMock()
        purchase.purchase_id = "pur_1"

        db = _make_db_session_mock(user=user, credits=credits_obj, purchase=purchase)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "pi_credit",
            "customer": "cus_credit",
            "amount": 2000,  # $20
            "metadata": {"type": "credit_purchase"},
        }

        result = wh.handle_event("payment_intent.succeeded", data, "evt_23")
        assert result["status"] == "credited"
        assert result["credits_added"] == 20.0

    @patch("src.services.webhook_handler.get_db_session")
    def test_not_credit_purchase(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        wh = WebhookHandler()
        data = {
            "id": "pi_other",
            "customer": "cus_other",
            "amount": 1000,
            "metadata": {"type": "something_else"},
        }

        result = wh.handle_event("payment_intent.succeeded", data, "evt_24")
        assert result["status"] == "ignored"

    @patch("src.services.webhook_handler.CreditTransaction", MagicMock)
    @patch("src.services.webhook_handler.Payment", MagicMock)
    @patch("src.services.webhook_handler.get_db_session")
    def test_credit_purchase_no_user(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        db = _make_db_session_mock(user=None)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "pi_no_user",
            "customer": "cus_gone",
            "amount": 500,
            "metadata": {"type": "credit_purchase"},
        }

        result = wh.handle_event("payment_intent.succeeded", data, "evt_25")
        assert result["status"] == "error"

    @patch("src.services.webhook_handler.CreditTransaction", MagicMock)
    @patch("src.services.webhook_handler.Payment", MagicMock)
    @patch("src.services.webhook_handler.get_db_session")
    def test_credit_purchase_no_existing_credits(self, mock_gds):
        """When user has no existing credits row, one should be created."""
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1

        # Need credits=None so query returns None for ComputeCredit,
        # but we can't patch ComputeCredit class without losing .user_id attribute.
        # Instead, set up the db mock to return None for ComputeCredit query.
        from src.database.billing_models import ComputeCredit, CreditPurchase
        from src.database.models import User as UserModel

        db = MagicMock()

        def query_side_effect(model):
            q = MagicMock()
            q.filter.return_value = q
            if model is UserModel:
                q.first.return_value = user
            elif model is ComputeCredit:
                q.first.return_value = None
            elif model is CreditPurchase:
                q.first.return_value = None
            else:
                q.first.return_value = None
            return q

        db.query.side_effect = query_side_effect
        mock_gds.return_value = _db_ctx(db)()

        # Patch ComputeCredit constructor to return a mock with proper attributes
        mock_credits = MagicMock()
        mock_credits.balance = 0.0
        mock_credits.lifetime_purchased = 0.0
        with patch("src.services.webhook_handler.ComputeCredit", return_value=mock_credits):
            wh = WebhookHandler()
            data = {
                "id": "pi_new_credits",
                "customer": "cus_new_credits",
                "amount": 1000,
                "metadata": {"type": "credit_purchase"},
            }

            result = wh.handle_event("payment_intent.succeeded", data, "evt_26")
        assert result["status"] == "credited"


# ────────────────────────────────────────────────────────────────────
# Charge Refunded
# ────────────────────────────────────────────────────────────────────


class TestChargeRefunded:
    @patch("src.services.webhook_handler.CreditTransaction", MagicMock)
    @patch("src.services.webhook_handler.get_db_session")
    def test_refund_credit_purchase(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        payment = MagicMock()
        payment.payment_type = "credit_purchase"
        payment.user_id = 1

        credits_obj = MagicMock()
        credits_obj.balance = 50.0

        db = _make_db_session_mock(payment=payment, credits=credits_obj)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {
            "id": "ch_refund",
            "amount_refunded": 2000,
            "payment_intent": "pi_refund",
        }

        result = wh.handle_event("charge.refunded", data, "evt_27")
        assert result["status"] == "refunded"
        assert result["amount"] == 20.0

    @patch("src.services.webhook_handler.get_db_session")
    def test_refund_no_payment_found(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        db = _make_db_session_mock(payment=None)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {"id": "ch_nope", "amount_refunded": 1000, "payment_intent": "pi_nope"}

        result = wh.handle_event("charge.refunded", data, "evt_28")
        assert result["status"] == "refunded"

    @patch("src.services.webhook_handler.get_db_session")
    def test_refund_non_credit_payment(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        payment = MagicMock()
        payment.payment_type = "subscription"
        payment.user_id = 1

        db = _make_db_session_mock(payment=payment)
        mock_gds.return_value = _db_ctx(db)()

        wh = WebhookHandler()
        data = {"id": "ch_sub_refund", "amount_refunded": 500, "payment_intent": "pi_sub"}

        result = wh.handle_event("charge.refunded", data, "evt_29")
        assert result["status"] == "refunded"


# ────────────────────────────────────────────────────────────────────
# Dispute Created
# ────────────────────────────────────────────────────────────────────


class TestDisputeCreated:
    @patch("src.services.webhook_handler.get_db_session")
    def test_dispute_with_payment(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        user = MagicMock()
        user.id = 1
        user.email = "user@example.com"
        user.username = "user1"
        user.role = "admin"

        payment = MagicMock()
        payment.user_id = 1

        db = _make_db_session_mock(user=user, payment=payment)
        mock_gds.return_value = _db_ctx(db)()

        notif = MagicMock()
        with patch(
            "src.services.ai_ops_notification_service.get_notification_service", return_value=notif
        ):
            wh = WebhookHandler()
            data = {
                "id": "dp_123",
                "charge": "ch_123",
                "amount": 5000,
                "reason": "fraudulent",
                "status": "needs_response",
                "payment_intent": "pi_dispute",
            }

            result = wh.handle_event("charge.dispute.created", data, "evt_30")

        assert result["status"] == "dispute_recorded"
        assert result["amount"] == 50.0
        assert result["reason"] == "fraudulent"

    @patch("src.services.webhook_handler.get_db_session")
    def test_dispute_no_payment_intent(self, mock_gds):
        from src.services.webhook_handler import WebhookHandler

        db = _make_db_session_mock(payment=None)
        mock_gds.return_value = _db_ctx(db)()

        notif = MagicMock()
        with patch(
            "src.services.ai_ops_notification_service.get_notification_service", return_value=notif
        ):
            wh = WebhookHandler()
            data = {
                "id": "dp_no_pi",
                "charge": "ch_456",
                "amount": 3000,
                "reason": "product_not_received",
                "status": "needs_response",
            }

            result = wh.handle_event("charge.dispute.created", data, "evt_31")

        assert result["status"] == "dispute_recorded"


# ────────────────────────────────────────────────────────────────────
# Singleton
# ────────────────────────────────────────────────────────────────────


class TestGetWebhookHandler:
    def test_returns_singleton(self):
        import src.services.webhook_handler as mod

        mod._webhook_handler = None
        wh1 = mod.get_webhook_handler()
        wh2 = mod.get_webhook_handler()
        assert wh1 is wh2
        mod._webhook_handler = None  # cleanup
