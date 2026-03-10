"""Tests for src/services/webhook_handler – deep handler coverage (11% → ~55%)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.services.webhook_handler import WebhookHandler


@pytest.fixture
def wh():
    return WebhookHandler()


@pytest.fixture
def mock_user():
    user = MagicMock()
    user.id = 1
    user.email = "test@example.com"
    user.first_name = "Test"
    user.username = "testuser"
    user.stripe_customer_id = "cus_123"
    return user


# ── Checkout Completed ──────────────────────────────────────────────────────


class TestCheckoutCompleted:
    @patch("src.services.webhook_handler.get_db_session")
    def test_subscription_checkout(self, mock_get_db, wh, mock_user):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)
        mock_db.query.return_value.filter.return_value.first.return_value = mock_user

        result = wh._handle_checkout_completed(
            {
                "id": "cs_1",
                "mode": "subscription",
                "customer": "cus_123",
                "payment_status": "paid",
                "subscription": "sub_1",
                "metadata": {},
            },
            "evt_1",
        )
        assert result["status"] == "subscription_checkout_completed"

    @patch("src.services.webhook_handler.get_db_session")
    def test_payment_checkout(self, mock_get_db, wh, mock_user):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)
        mock_db.query.return_value.filter.return_value.first.return_value = mock_user

        result = wh._handle_checkout_completed(
            {
                "id": "cs_2",
                "mode": "payment",
                "customer": "cus_123",
                "payment_intent": "pi_1",
                "metadata": {"type": "credit_purchase"},
            },
            "evt_2",
        )
        assert result["status"] == "credit_purchase_checkout_completed"

    @patch("src.services.webhook_handler.get_db_session")
    def test_setup_checkout(self, mock_get_db, wh, mock_user):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)
        mock_db.query.return_value.filter.return_value.first.return_value = mock_user

        result = wh._handle_checkout_completed(
            {
                "id": "cs_3",
                "mode": "setup",
                "customer": "cus_123",
                "setup_intent": "seti_1",
                "metadata": {},
            },
            "evt_3",
        )
        assert result["status"] == "setup_completed"

    @patch("src.services.webhook_handler.get_db_session")
    def test_user_not_found(self, mock_get_db, wh):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)
        mock_db.query.return_value.filter.return_value.first.return_value = None

        result = wh._handle_checkout_completed(
            {"id": "cs_x", "mode": "subscription", "customer": "cus_unknown", "metadata": {}},
            "evt_x",
        )
        assert result["status"] == "error"
        assert result["reason"] == "user_not_found"


# ── Subscription Created ────────────────────────────────────────────────────


class TestSubscriptionCreated:
    @patch("src.services.webhook_handler.get_db_session")
    def test_creates_subscription(self, mock_get_db, wh, mock_user):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        # First query: find user
        # Second query: check existing subscription
        # Third query: check credits
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            mock_user,  # User found
            None,  # No existing subscription
            None,  # No existing credits
        ]

        result = wh._handle_subscription_created(
            {
                "id": "sub_new",
                "customer": "cus_123",
                "status": "active",
                "current_period_start": 1700000000,
                "current_period_end": 1702000000,
                "items": {"data": [{"price": {"metadata": {"tier_id": "2"}}}]},
            },
            "evt_sub",
        )
        assert result["status"] == "created"
        mock_db.add.assert_called()  # Subscription + Credits added
        mock_db.commit.assert_called()


# ── Subscription Updated ────────────────────────────────────────────────────


class TestSubscriptionUpdated:
    @patch("src.services.webhook_handler.get_db_session")
    def test_updates_subscription(self, mock_get_db, wh):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        mock_sub = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_sub

        result = wh._handle_subscription_updated(
            {
                "id": "sub_1",
                "status": "active",
                "cancel_at_period_end": False,
                "current_period_start": 1700000000,
                "current_period_end": 1702000000,
                "items": {"data": [{"price": {"metadata": {"tier_id": "3"}}}]},
            },
            "evt_upd",
        )
        assert result["status"] == "updated"
        assert mock_sub.tier_id == 3

    @patch("src.services.webhook_handler.get_db_session")
    def test_not_found(self, mock_get_db, wh):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)
        mock_db.query.return_value.filter.return_value.first.return_value = None

        result = wh._handle_subscription_updated({"id": "sub_x", "status": "active"}, "evt_x")
        assert result["reason"] == "subscription_not_found"


# ── Subscription Deleted ────────────────────────────────────────────────────


class TestSubscriptionDeleted:
    @patch("src.services.webhook_handler.get_db_session")
    def test_cancels_subscription(self, mock_get_db, wh):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        mock_sub = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_sub

        result = wh._handle_subscription_deleted({"id": "sub_del"}, "evt_del")
        assert result["status"] == "cancelled"
        assert mock_sub.status == "cancelled"


# ── Invoice Paid ────────────────────────────────────────────────────────────


class TestInvoicePaid:
    @patch("src.services.webhook_handler.get_db_session")
    def test_records_payment(self, mock_get_db, wh, mock_user):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)
        mock_db.query.return_value.filter.return_value.first.return_value = mock_user

        result = wh._handle_invoice_paid(
            {
                "id": "inv_1",
                "customer": "cus_123",
                "amount_paid": 2999,  # $29.99 in cents
                "subscription": "sub_1",
                "payment_intent": "pi_1",
                "currency": "usd",
            },
            "evt_inv",
        )
        assert result["status"] == "recorded"
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()


# ── Payment Succeeded (Credit Purchase) ─────────────────────────────────────


class TestPaymentSucceeded:
    def test_ignores_non_credit_purchase(self, wh):
        result = wh._handle_payment_succeeded(
            {"id": "pi_1", "metadata": {"type": "donation"}, "amount": 1000, "customer": "cus_1"},
            "evt_1",
        )
        assert result["status"] == "ignored"

    @patch("src.services.webhook_handler.Payment")
    @patch("src.services.webhook_handler.CreditTransaction")
    @patch("src.services.webhook_handler.get_db_session")
    def test_adds_credits(self, mock_get_db, mock_credit_txn_cls, mock_payment_cls, wh, mock_user):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        mock_credits = MagicMock(balance=10.0, lifetime_purchased=50.0)
        mock_purchase = MagicMock(purchase_id=1)

        # 1st: user, 2nd: purchase, 3rd: credits
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            mock_user,
            mock_purchase,
            mock_credits,
        ]

        result = wh._handle_payment_succeeded(
            {
                "id": "pi_credit",
                "customer": "cus_123",
                "amount": 5000,  # $50
                "metadata": {"type": "credit_purchase"},
            },
            "evt_credit",
        )
        assert result["status"] == "credited"
        assert result["credits_added"] == 50.0


# ── Charge Refunded ─────────────────────────────────────────────────────────


class TestChargeRefunded:
    @patch("src.services.webhook_handler.get_db_session")
    def test_records_refund(self, mock_get_db, wh):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        mock_payment = MagicMock(payment_type="subscription", user_id=1)
        mock_db.query.return_value.filter.return_value.first.return_value = mock_payment

        result = wh._handle_charge_refunded(
            {"id": "ch_1", "amount_refunded": 2999, "payment_intent": "pi_1"},
            "evt_ref",
        )
        assert result["status"] == "refunded"
        assert result["amount"] == 29.99
        assert mock_payment.status == "refunded"

    @patch("src.services.webhook_handler.get_db_session")
    def test_credit_refund_deducts(self, mock_get_db, wh):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        mock_payment = MagicMock(payment_type="credit_purchase", user_id=1)
        mock_credits = MagicMock(balance=100.0)

        mock_db.query.return_value.filter.return_value.first.side_effect = [
            mock_payment,
            mock_credits,
        ]

        result = wh._handle_charge_refunded(
            {"id": "ch_2", "amount_refunded": 5000, "payment_intent": "pi_2"},
            "evt_ref2",
        )
        assert result["status"] == "refunded"
        assert mock_credits.balance == 50.0  # 100 - 50


# ── Dispute Created ─────────────────────────────────────────────────────────


class TestDisputeCreated:
    @patch("src.services.webhook_handler.get_db_session")
    def test_records_dispute(self, mock_get_db, wh):
        mock_db = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        mock_payment = MagicMock(user_id=1)
        mock_db.query.return_value.filter.return_value.first.return_value = mock_payment
        mock_db.query.return_value.get.return_value = MagicMock(
            email="user@test.com", id=1, username="user1"
        )
        # For admin query
        mock_db.query.return_value.filter.return_value.all.return_value = []

        result = wh._handle_dispute_created(
            {
                "id": "dp_1",
                "charge": "ch_1",
                "amount": 9999,
                "reason": "fraudulent",
                "status": "needs_response",
                "payment_intent": "pi_1",
            },
            "evt_dp",
        )
        assert result["status"] == "dispute_recorded"
        assert result["amount"] == 99.99
        assert result["reason"] == "fraudulent"


# ── Singleton ───────────────────────────────────────────────────────────────


class TestWebhookHandlerSingleton:
    def test_get_webhook_handler(self):
        import src.services.webhook_handler as mod
        from src.services.webhook_handler import get_webhook_handler

        mod._webhook_handler = None
        handler = get_webhook_handler()
        assert isinstance(handler, WebhookHandler)
        assert get_webhook_handler() is handler
        mod._webhook_handler = None
