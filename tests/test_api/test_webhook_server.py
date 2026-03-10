"""Tests for src/api/webhook_server – Stripe webhook server (0% → ~70%)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.webhook_server import app


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


# ── Health endpoints ─────────────────────────────────────────────────────────


class TestHealthEndpoints:
    def test_root(self, client):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["service"] == "webhook-server"
        assert "timestamp" in data

    def test_health(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"


# ── Security headers ────────────────────────────────────────────────────────


class TestSecurityHeaders:
    def test_has_security_headers(self, client):
        response = client.get("/health")
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["X-XSS-Protection"] == "1; mode=block"
        assert "Content-Security-Policy" in response.headers


# ── Webhook endpoint ────────────────────────────────────────────────────────


class TestStripeWebhook:
    def test_missing_signature_header(self, client):
        response = client.post(
            "/webhook/stripe",
            content=b'{"type": "test"}',
        )
        assert response.status_code == 400

    @patch("src.services.stripe_service.get_stripe_service")
    def test_invalid_signature(self, mock_get_svc, client):
        mock_svc = MagicMock()
        mock_svc.verify_webhook.return_value = (False, None)
        mock_get_svc.return_value = mock_svc

        response = client.post(
            "/webhook/stripe",
            content=b'{"type": "test"}',
            headers={"Stripe-Signature": "invalid_sig"},
        )
        assert response.status_code == 400

    @patch("src.services.webhook_handler.WebhookHandler")
    @patch("src.services.stripe_service.get_stripe_service")
    def test_valid_event_processed(self, mock_get_svc, mock_handler_cls, client):
        mock_svc = MagicMock()
        mock_svc.verify_webhook.return_value = (
            True,
            {
                "id": "evt_123",
                "type": "invoice.paid",
                "data": {"object": {"id": "inv_456"}},
            },
        )
        mock_get_svc.return_value = mock_svc

        mock_handler = MagicMock()
        mock_handler.handle_event.return_value = {"status": "processed"}
        mock_handler_cls.return_value = mock_handler

        response = client.post(
            "/webhook/stripe",
            content=b'{"type": "invoice.paid"}',
            headers={"Stripe-Signature": "valid_sig"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["received"] is True
        assert data["event_id"] == "evt_123"

    @patch("src.services.webhook_handler.WebhookHandler")
    @patch("src.services.stripe_service.get_stripe_service")
    def test_handler_exception_returns_200(self, mock_get_svc, mock_handler_cls, client):
        """Return 200 even on handler errors to prevent Stripe retries."""
        mock_svc = MagicMock()
        mock_svc.verify_webhook.return_value = (
            True,
            {
                "id": "evt_err",
                "type": "charge.refunded",
                "data": {"object": {}},
            },
        )
        mock_get_svc.return_value = mock_svc

        mock_handler = MagicMock()
        mock_handler.handle_event.side_effect = RuntimeError("DB error")
        mock_handler_cls.return_value = mock_handler

        response = client.post(
            "/webhook/stripe",
            content=b'{"type": "charge.refunded"}',
            headers={"Stripe-Signature": "valid"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["received"] is True
        assert "error" in data
