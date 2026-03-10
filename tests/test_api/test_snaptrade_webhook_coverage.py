"""
Comprehensive tests for src/api/routes/snaptrade_webhook.py

Targets 130 missed lines out of 157 total (13% → ~95%+ coverage).
Covers signature verification, all event handlers, error paths.
"""

import hashlib
import hmac
import json
from base64 import b64encode
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.main import app

# ────────────────────────────────────────────────────────────────────
# Fixtures
# ────────────────────────────────────────────────────────────────────


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def consumer_key():
    return "test-consumer-key-secret"


def _sign(payload: dict, key: str) -> str:
    """Generate HMAC-SHA256 signature matching SnapTrade format."""
    sig_content = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    digest = hmac.new(key.encode(), sig_content.encode(), hashlib.sha256).digest()
    return b64encode(digest).decode()


# ────────────────────────────────────────────────────────────────────
# _verify_signature tests
# ────────────────────────────────────────────────────────────────────


class TestVerifySignature:
    """Tests for HMAC-SHA256 webhook signature verification."""

    def test_valid_signature(self, consumer_key):
        from src.api.routes.snaptrade_webhook import _verify_signature

        payload = {"eventType": "CONNECTION_ADDED", "userId": "user1"}
        sig = _sign(payload, consumer_key)
        with patch("src.config.settings.config") as cfg:
            cfg.SNAPTRADE_CONSUMER_KEY = consumer_key
            assert _verify_signature(payload, sig) is True

    def test_invalid_signature(self, consumer_key):
        from src.api.routes.snaptrade_webhook import _verify_signature

        payload = {"eventType": "CONNECTION_ADDED", "userId": "user1"}
        with patch("src.config.settings.config") as cfg:
            cfg.SNAPTRADE_CONSUMER_KEY = consumer_key
            assert _verify_signature(payload, "bad-signature") is False

    def test_no_consumer_key_configured(self):
        from src.api.routes.snaptrade_webhook import _verify_signature

        with patch("src.config.settings.config") as cfg:
            cfg.SNAPTRADE_CONSUMER_KEY = ""
            assert _verify_signature({}, "some-sig") is False

    def test_no_consumer_key_none(self):
        from src.api.routes.snaptrade_webhook import _verify_signature

        with patch("src.config.settings.config") as cfg:
            cfg.SNAPTRADE_CONSUMER_KEY = None
            assert _verify_signature({}, "some-sig") is False

    def test_empty_signature_header(self, consumer_key):
        from src.api.routes.snaptrade_webhook import _verify_signature

        with patch("src.config.settings.config") as cfg:
            cfg.SNAPTRADE_CONSUMER_KEY = consumer_key
            assert _verify_signature({"data": 1}, "") is False

    def test_timestamp_freshness_old(self, consumer_key):
        from src.api.routes.snaptrade_webhook import _verify_signature

        payload = {
            "eventType": "TEST",
            "eventTimestamp": "2020-01-01T00:00:00+00:00",
        }
        sig = _sign(payload, consumer_key)
        with patch("src.config.settings.config") as cfg:
            cfg.SNAPTRADE_CONSUMER_KEY = consumer_key
            # Should still return True (advisory only) but log warning
            assert _verify_signature(payload, sig) is True

    def test_timestamp_freshness_recent(self, consumer_key):
        from src.api.routes.snaptrade_webhook import _verify_signature

        payload = {
            "eventType": "TEST",
            "eventTimestamp": datetime.now(UTC).isoformat(),
        }
        sig = _sign(payload, consumer_key)
        with patch("src.config.settings.config") as cfg:
            cfg.SNAPTRADE_CONSUMER_KEY = consumer_key
            assert _verify_signature(payload, sig) is True

    def test_timestamp_invalid_format(self, consumer_key):
        from src.api.routes.snaptrade_webhook import _verify_signature

        payload = {
            "eventType": "TEST",
            "eventTimestamp": "not-a-date",
        }
        sig = _sign(payload, consumer_key)
        with patch("src.config.settings.config") as cfg:
            cfg.SNAPTRADE_CONSUMER_KEY = consumer_key
            # Should handle gracefully
            assert _verify_signature(payload, sig) is True


# ────────────────────────────────────────────────────────────────────
# Webhook endpoint tests
# ────────────────────────────────────────────────────────────────────


class TestSnaptradeWebhookEndpoint:
    """Tests for the POST /broker/webhook endpoint."""

    def _post_webhook(self, client, payload, consumer_key):
        """Post a properly signed webhook event."""
        sig = _sign(payload, consumer_key)
        return client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": sig, "Content-Type": "application/json"},
        )

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_user_registered_event(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_session.return_value = mock_db
        payload = {"eventType": "USER_REGISTERED", "userId": "si_123"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        assert resp.json()["event"] == "USER_REGISTERED"

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_attempted_event(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_session.return_value = mock_db
        payload = {
            "eventType": "CONNECTION_ATTEMPTED",
            "userId": "si_123",
            "connectionAttemptedResult": "success",
            "brokerageId": "ROBINHOOD",
        }
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        assert resp.json()["event"] == "CONNECTION_ATTEMPTED"

    @patch("src.api.routes.snaptrade_webhook._trigger_portfolio_sync")
    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_added_with_existing_conn(
        self, mock_verify, mock_session, mock_sync, client
    ):
        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_conn.webhook_error_count = 0
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        mock_session.return_value = mock_db

        payload = {
            "eventType": "CONNECTION_ADDED",
            "userId": "si_123",
            "brokerageAuthorizationId": "auth-456",
            "brokerageId": "INTERACTIVE_BROKERS",
        }
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        from src.database.broker_models import ConnectionStatus

        assert mock_conn.connection_status == ConnectionStatus.CONNECTED
        assert mock_conn.is_active is True
        assert mock_conn.brokerage_authorization_id == "auth-456"
        assert mock_conn.brokerage_name == "INTERACTIVE_BROKERS"
        assert mock_conn.error_message is None
        mock_sync.assert_called_once_with(mock_conn)

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_added_no_existing_conn(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_session.return_value = mock_db

        payload = {"eventType": "CONNECTION_ADDED", "userId": "si_unknown"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_deleted_event(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        mock_session.return_value = mock_db

        payload = {"eventType": "CONNECTION_DELETED", "userId": "si_123"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        from src.database.broker_models import ConnectionStatus

        assert mock_conn.connection_status == ConnectionStatus.DISCONNECTED
        assert mock_conn.is_active is False

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_deleted_no_conn(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_session.return_value = mock_db

        payload = {"eventType": "CONNECTION_DELETED", "userId": "si_gone"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_broken_event(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_conn.webhook_error_count = 2
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        mock_session.return_value = mock_db

        payload = {
            "eventType": "CONNECTION_BROKEN",
            "userId": "si_123",
            "error": "Token expired",
        }
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        from src.database.broker_models import ConnectionStatus

        assert mock_conn.connection_status == ConnectionStatus.ERROR
        assert "Token expired" in mock_conn.error_message
        assert mock_conn.webhook_error_count == 3

    @patch("src.api.routes.snaptrade_webhook._trigger_portfolio_sync")
    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_fixed_event(self, mock_verify, mock_session, mock_sync, client):
        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_conn.webhook_error_count = 3
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        mock_session.return_value = mock_db

        payload = {"eventType": "CONNECTION_FIXED", "userId": "si_123"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        from src.database.broker_models import ConnectionStatus

        assert mock_conn.connection_status == ConnectionStatus.CONNECTED
        assert mock_conn.is_active is True
        assert mock_conn.error_message is None
        assert mock_conn.webhook_error_count == 0
        mock_sync.assert_called_once_with(mock_conn)

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_new_account_available_event(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        mock_session.return_value = mock_db

        payload = {
            "eventType": "NEW_ACCOUNT_AVAILABLE",
            "userId": "si_123",
            "accountId": "acct-789",
        }
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        assert mock_conn.account_id == "acct-789"

    @patch("src.api.routes.snaptrade_webhook._trigger_portfolio_sync")
    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_holdings_updated_event(self, mock_verify, mock_session, mock_sync, client):
        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        mock_session.return_value = mock_db

        payload = {"eventType": "ACCOUNT_HOLDINGS_UPDATED", "userId": "si_123"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        mock_sync.assert_called_once_with(mock_conn)

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_transactions_updated_event(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        mock_session.return_value = mock_db

        payload = {"eventType": "ACCOUNT_TRANSACTIONS_UPDATED", "userId": "si_123"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_unknown_event_type(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_session.return_value = mock_db

        payload = {"eventType": "SOME_FUTURE_EVENT", "userId": "si_123"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        assert resp.json()["event"] == "SOME_FUTURE_EVENT"

    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=False)
    def test_invalid_signature_rejected(self, mock_verify, client):
        payload = {"eventType": "CONNECTION_ADDED", "userId": "si_123"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "bad", "Content-Type": "application/json"},
        )
        assert resp.status_code == 401

    def test_invalid_json_body(self, client):
        resp = client.post(
            "/api/v1/broker/webhook",
            content=b"not-json-at-all",
            headers={"Signature": "something", "Content-Type": "application/json"},
        )
        assert resp.status_code == 400

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_handler_exception_returns_200(self, mock_verify, mock_session, client):
        """Processing errors should return 200 to prevent SnapTrade retries."""
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.side_effect = Exception("DB error")
        mock_session.return_value = mock_db

        payload = {"eventType": "CONNECTION_ADDED", "userId": "si_123"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        # Should still return 200 to prevent retries
        assert resp.status_code == 200
        mock_db.rollback.assert_called()

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_broken_no_conn(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_session.return_value = mock_db

        payload = {"eventType": "CONNECTION_BROKEN", "userId": "si_gone"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_fixed_no_conn(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_session.return_value = mock_db

        payload = {"eventType": "CONNECTION_FIXED", "userId": "si_gone"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_new_account_no_conn(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_session.return_value = mock_db

        payload = {"eventType": "NEW_ACCOUNT_AVAILABLE", "userId": "si_gone"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_holdings_updated_no_conn(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_session.return_value = mock_db

        payload = {"eventType": "ACCOUNT_HOLDINGS_UPDATED", "userId": "si_gone"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_transactions_updated_no_conn(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_session.return_value = mock_db

        payload = {"eventType": "ACCOUNT_TRANSACTIONS_UPDATED", "userId": "si_gone"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_event_type_from_type_field(self, mock_verify, mock_session, client):
        """Some payloads use 'type' instead of 'eventType'."""
        mock_db = MagicMock()
        mock_session.return_value = mock_db

        payload = {"type": "USER_REGISTERED", "userId": "si_123"}
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        assert resp.json()["event"] == "USER_REGISTERED"

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_added_alternative_field_names(self, mock_verify, mock_session, client):
        """Test with alternative payload field names."""
        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_conn.webhook_error_count = 0
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        mock_session.return_value = mock_db

        payload = {
            "eventType": "CONNECTION_ADDED",
            "userId": "si_123",
            "authorizationId": "auth-alt",
            "brokerage": "FIDELITY",
        }
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_connection_broken_with_message_field(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_conn.webhook_error_count = 0
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        mock_session.return_value = mock_db

        payload = {
            "eventType": "CONNECTION_BROKEN",
            "userId": "si_123",
            "message": "Authorization revoked",
        }
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.snaptrade_webhook.SessionLocal")
    @patch("src.api.routes.snaptrade_webhook._verify_signature", return_value=True)
    def test_new_account_with_alt_account_id(self, mock_verify, mock_session, client):
        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        mock_session.return_value = mock_db

        payload = {
            "eventType": "NEW_ACCOUNT_AVAILABLE",
            "userId": "si_123",
            "account_id": "alt-acct-789",
        }
        resp = client.post(
            "/api/v1/broker/webhook",
            content=json.dumps(payload),
            headers={"Signature": "valid", "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        assert mock_conn.account_id == "alt-acct-789"


# ────────────────────────────────────────────────────────────────────
# _trigger_portfolio_sync tests
# ────────────────────────────────────────────────────────────────────


class TestTriggerPortfolioSync:
    """Tests for the _trigger_portfolio_sync helper."""

    @patch("src.api.routes.snaptrade_webhook.sync_broker_positions", create=True)
    def test_trigger_sync_success(self, mock_task):
        from src.api.routes.snaptrade_webhook import _trigger_portfolio_sync

        conn = MagicMock()
        conn.user_id = 42

        with patch("src.tasks.portfolio_tasks.sync_broker_positions", create=True) as mock_celery:
            _trigger_portfolio_sync(conn)
            mock_celery.delay.assert_called_once_with(user_id="42", portfolio_id="all")

    def test_trigger_sync_celery_unavailable(self):
        from src.api.routes.snaptrade_webhook import _trigger_portfolio_sync

        conn = MagicMock()
        conn.user_id = 42

        with patch(
            "src.tasks.portfolio_tasks.sync_broker_positions",
            create=True,
            side_effect=Exception("Celery down"),
        ):
            # Should not raise, just log warning
            _trigger_portfolio_sync(conn)


# ────────────────────────────────────────────────────────────────────
# _find_connection tests
# ────────────────────────────────────────────────────────────────────


class TestFindConnection:
    """Tests for the _find_connection helper."""

    def test_find_connection_found(self):
        from src.api.routes.snaptrade_webhook import _find_connection

        mock_db = MagicMock()
        mock_conn = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_conn
        result = _find_connection(mock_db, "si_user1")
        assert result is mock_conn

    def test_find_connection_not_found(self):
        from src.api.routes.snaptrade_webhook import _find_connection

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        result = _find_connection(mock_db, "si_nonexistent")
        assert result is None
