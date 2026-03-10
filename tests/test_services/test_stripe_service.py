"""Tests for src/services/stripe_service – StripeEventType, StripeResult, SubscriptionResult, PaymentResult, StripeService."""

from unittest.mock import MagicMock, patch

import pytest

from src.services.stripe_service import (
    PaymentResult,
    StripeEventType,
    StripeResult,
    StripeService,
    SubscriptionResult,
)

# ── StripeEventType enum ────────────────────────────────────


class TestStripeEventType:
    def test_checkout_events(self):
        assert StripeEventType.CHECKOUT_SESSION_COMPLETED == "checkout.session.completed"
        assert StripeEventType.CHECKOUT_SESSION_EXPIRED == "checkout.session.expired"

    def test_subscription_events(self):
        assert StripeEventType.SUBSCRIPTION_CREATED == "customer.subscription.created"
        assert StripeEventType.SUBSCRIPTION_UPDATED == "customer.subscription.updated"
        assert StripeEventType.SUBSCRIPTION_DELETED == "customer.subscription.deleted"
        assert StripeEventType.SUBSCRIPTION_TRIAL_WILL_END == "customer.subscription.trial_will_end"

    def test_invoice_events(self):
        assert StripeEventType.INVOICE_PAID == "invoice.paid"
        assert StripeEventType.INVOICE_PAYMENT_FAILED == "invoice.payment_failed"
        assert StripeEventType.INVOICE_UPCOMING == "invoice.upcoming"

    def test_payment_events(self):
        assert StripeEventType.PAYMENT_INTENT_SUCCEEDED == "payment_intent.succeeded"

    def test_customer_events(self):
        assert StripeEventType.CUSTOMER_CREATED == "customer.created"
        assert StripeEventType.CUSTOMER_UPDATED == "customer.updated"
        assert StripeEventType.CUSTOMER_DELETED == "customer.deleted"

    def test_charge_events(self):
        assert StripeEventType.CHARGE_REFUNDED == "charge.refunded"
        assert StripeEventType.CHARGE_DISPUTE_CREATED == "charge.dispute.created"

    def test_count(self):
        assert len(StripeEventType) >= 16


# ── Dataclasses ──────────────────────────────────────────────


class TestStripeResult:
    def test_success(self):
        r = StripeResult(success=True, data={"customer_id": "cus_123"})
        assert r.success is True
        assert r.data["customer_id"] == "cus_123"
        assert r.error is None

    def test_failure(self):
        r = StripeResult(success=False, error="Card declined", error_code="card_declined")
        assert r.success is False
        assert r.error_code == "card_declined"


class TestSubscriptionResult:
    def test_creation(self):
        r = SubscriptionResult(
            success=True,
            subscription_id="sub_123",
            status="active",
        )
        assert r.subscription_id == "sub_123"
        assert r.status == "active"

    def test_defaults(self):
        r = SubscriptionResult(success=False)
        assert r.subscription_id is None
        assert r.client_secret is None


class TestPaymentResult:
    def test_creation(self):
        r = PaymentResult(
            success=True,
            payment_intent_id="pi_123",
            client_secret="cs_secret",
            status="succeeded",
        )
        assert r.payment_intent_id == "pi_123"

    def test_defaults(self):
        r = PaymentResult(success=False, error="failed")
        assert r.payment_intent_id is None
        assert r.status is None


# ── StripeService ────────────────────────────────────────────


class TestStripeServiceInit:
    @patch("src.services.stripe_service.get_settings")
    def test_disabled_without_key(self, mock_settings):
        mock_settings.return_value = MagicMock(
            stripe_api_key="",
            stripe_webhook_secret="",
        )
        svc = StripeService()
        assert svc.enabled is False
        assert svc._client is None

    @patch("src.services.stripe_service.get_settings")
    def test_enabled_with_key(self, mock_settings):
        mock_settings.return_value = MagicMock(
            stripe_api_key="sk_test_123",
            stripe_webhook_secret="whsec_123",
        )
        with patch("src.services.stripe_service.stripe"):
            with patch("stripe.StripeClient"):
                svc = StripeService()
                assert svc.enabled is True

    @patch("src.services.stripe_service.get_settings")
    def test_client_property_raises_when_disabled(self, mock_settings):
        mock_settings.return_value = MagicMock(
            stripe_api_key="",
            stripe_webhook_secret="",
        )
        svc = StripeService()
        with pytest.raises(RuntimeError, match="not configured"):
            _ = svc.client


class TestStripeServiceCustomer:
    @patch("src.services.stripe_service.get_settings")
    def test_create_customer_disabled(self, mock_settings):
        mock_settings.return_value = MagicMock(
            stripe_api_key="",
            stripe_webhook_secret="",
        )
        svc = StripeService()
        result = svc.create_customer(email="test@example.com")
        assert result.success is False
        assert "not configured" in result.error

    @patch("src.services.stripe_service.get_settings")
    def test_get_customer_disabled(self, mock_settings):
        mock_settings.return_value = MagicMock(
            stripe_api_key="",
            stripe_webhook_secret="",
        )
        svc = StripeService()
        result = svc.get_customer("cus_123")
        assert result.success is False

    @patch("src.services.stripe_service.get_settings")
    def test_update_customer_disabled(self, mock_settings):
        mock_settings.return_value = MagicMock(
            stripe_api_key="",
            stripe_webhook_secret="",
        )
        svc = StripeService()
        result = svc.update_customer("cus_123", email="new@example.com")
        assert result.success is False

    @patch("src.services.stripe_service.stripe")
    @patch("src.services.stripe_service.get_settings")
    def test_create_customer_success(self, mock_settings, mock_stripe):
        mock_settings.return_value = MagicMock(
            stripe_api_key="sk_test_123",
            stripe_webhook_secret="whsec_123",
        )
        mock_stripe.Customer.create.return_value = MagicMock(id="cus_new")

        with patch("stripe.StripeClient"):
            svc = StripeService()
            result = svc.create_customer(email="test@example.com", name="Test", user_id=1)
            assert result.success is True
            assert result.data["customer_id"] == "cus_new"

    @patch("src.services.stripe_service.stripe")
    @patch("src.services.stripe_service.get_settings")
    def test_create_customer_stripe_error(self, mock_settings, mock_stripe):
        import stripe as stripe_mod

        mock_settings.return_value = MagicMock(
            stripe_api_key="sk_test_123",
            stripe_webhook_secret="whsec_123",
        )
        mock_stripe.Customer.create.side_effect = stripe_mod.error.StripeError("Card error")
        mock_stripe.error = stripe_mod.error

        with patch("stripe.StripeClient"):
            svc = StripeService()
            result = svc.create_customer(email="test@example.com")
            assert result.success is False
