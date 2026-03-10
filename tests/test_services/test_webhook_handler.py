"""Tests for src/services/webhook_handler – WebhookHandler event routing."""

from unittest.mock import patch

from src.services.stripe_service import StripeEventType
from src.services.webhook_handler import WebhookHandler


class TestWebhookHandlerInit:
    def test_has_handlers_dict(self):
        wh = WebhookHandler()
        assert isinstance(wh.handlers, dict)

    def test_handles_checkout_completed(self):
        wh = WebhookHandler()
        assert StripeEventType.CHECKOUT_SESSION_COMPLETED.value in wh.handlers

    def test_handles_subscription_events(self):
        wh = WebhookHandler()
        for evt in [
            StripeEventType.SUBSCRIPTION_CREATED,
            StripeEventType.SUBSCRIPTION_UPDATED,
            StripeEventType.SUBSCRIPTION_DELETED,
            StripeEventType.SUBSCRIPTION_TRIAL_WILL_END,
        ]:
            assert evt.value in wh.handlers, f"Missing handler for {evt.value}"

    def test_handles_invoice_events(self):
        wh = WebhookHandler()
        assert StripeEventType.INVOICE_PAID.value in wh.handlers
        assert StripeEventType.INVOICE_PAYMENT_FAILED.value in wh.handlers

    def test_handles_payment_events(self):
        wh = WebhookHandler()
        assert StripeEventType.PAYMENT_INTENT_SUCCEEDED.value in wh.handlers

    def test_handles_charge_events(self):
        wh = WebhookHandler()
        assert StripeEventType.CHARGE_REFUNDED.value in wh.handlers
        assert StripeEventType.CHARGE_DISPUTE_CREATED.value in wh.handlers


class TestWebhookHandlerRouting:
    def test_unhandled_event(self):
        wh = WebhookHandler()
        result = wh.handle_event("unknown.event.type", {}, "evt_123")
        assert result["status"] == "ignored"
        assert result["reason"] == "unhandled_event_type"

    @patch.object(WebhookHandler, "_handle_checkout_completed")
    def test_routes_checkout_completed(self, mock_handler):
        mock_handler.return_value = {"status": "processed"}
        wh = WebhookHandler()
        result = wh.handle_event(
            StripeEventType.CHECKOUT_SESSION_COMPLETED.value,
            {"id": "cs_123"},
            "evt_456",
        )
        mock_handler.assert_called_once_with({"id": "cs_123"}, "evt_456")
        assert result["status"] == "processed"

    @patch.object(WebhookHandler, "_handle_subscription_created")
    def test_routes_subscription_created(self, mock_handler):
        mock_handler.return_value = {"status": "processed"}
        wh = WebhookHandler()
        wh.handle_event(
            StripeEventType.SUBSCRIPTION_CREATED.value,
            {"id": "sub_123"},
            "evt_789",
        )
        mock_handler.assert_called_once()

    @patch.object(WebhookHandler, "_handle_invoice_paid")
    def test_routes_invoice_paid(self, mock_handler):
        mock_handler.return_value = {"status": "ok"}
        wh = WebhookHandler()
        wh.handle_event(StripeEventType.INVOICE_PAID.value, {}, "evt_1")
        mock_handler.assert_called_once()

    @patch.object(WebhookHandler, "_handle_charge_refunded")
    def test_routes_charge_refunded(self, mock_handler):
        mock_handler.return_value = {"status": "ok"}
        wh = WebhookHandler()
        wh.handle_event(StripeEventType.CHARGE_REFUNDED.value, {}, "evt_2")
        mock_handler.assert_called_once()
