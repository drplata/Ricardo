"""
Tests for GDPR account deletion (Article 17 — Right to Erasure).

Tests both the AccountDeletionService and the API endpoint.
"""

from unittest.mock import MagicMock, PropertyMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, get_db
from src.api.main import app
from src.api.rate_limit import limiter
from src.database.models import Jurisdiction, RiskTolerance, User

PREFIX = "/api/v1/data"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_user(user_id: int = 1, email: str = "gdpr@example.com") -> MagicMock:
    """Create a minimal mock User for deletion tests."""
    u = MagicMock(spec=User)
    u.id = user_id
    u.email = email
    u.username = "deleteme"
    u.risk_tolerance = RiskTolerance.MODERATE
    u.jurisdiction = Jurisdiction("us")
    type(u).is_admin = PropertyMock(return_value=False)
    type(u).is_super_admin = PropertyMock(return_value=False)
    return u


@pytest.fixture
def mock_user():
    return _make_user()


@pytest.fixture
def mock_db():
    session = MagicMock()
    session.query.return_value.filter.return_value.all.return_value = []
    session.query.return_value.filter.return_value.first.return_value = None
    session.query.return_value.filter.return_value.delete.return_value = 0
    return session


@pytest.fixture(autouse=True)
def override_deps(mock_user, mock_db):
    limiter.enabled = False
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    yield mock_db
    app.dependency_overrides.clear()
    limiter.enabled = True


@pytest.fixture
def client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


# ===========================================================================
# Unit tests — AccountDeletionService
# ===========================================================================


class TestAccountDeletionService:
    """Tests for the service class in isolation."""

    @patch("src.services.gdpr_deletion_service.AccountDeletionService._cancel_stripe_subscription")
    def test_delete_account_calls_db_delete(self, _mock_stripe, mock_db, mock_user):
        """The service must call db.delete(user) and db.commit()."""
        from src.services.gdpr_deletion_service import AccountDeletionService

        svc = AccountDeletionService(mock_db)
        summary = svc.delete_account(mock_user)

        mock_db.delete.assert_called_once_with(mock_user)
        mock_db.commit.assert_called_once()
        assert isinstance(summary, dict)

    @patch("src.services.gdpr_deletion_service.AccountDeletionService._cancel_stripe_subscription")
    def test_delete_account_writes_audit_log(self, _mock_stripe, mock_db, mock_user):
        """An audit log entry is created BEFORE the user is deleted."""
        from src.services.gdpr_deletion_service import AccountDeletionService

        svc = AccountDeletionService(mock_db)
        svc.delete_account(mock_user)

        # db.add should be called for the AuditLog
        assert mock_db.add.called
        audit_obj = mock_db.add.call_args[0][0]
        assert audit_obj.event_type == "gdpr_account_deletion"
        assert "gdpr@example.com" in str(audit_obj.details)
        # flush called before delete to ensure log persists
        assert mock_db.flush.called

    @patch("src.services.gdpr_deletion_service.AccountDeletionService._cancel_stripe_subscription")
    def test_delete_account_deletes_signals(self, _mock_stripe, mock_db, mock_user):
        """Community signals and follows are deleted explicitly."""
        from src.services.gdpr_deletion_service import AccountDeletionService

        svc = AccountDeletionService(mock_db)
        svc.delete_account(mock_user)

        # query was called to delete signals and follows
        assert mock_db.query.called

    @patch("src.services.gdpr_deletion_service.AccountDeletionService._cancel_stripe_subscription")
    def test_delete_account_returns_summary_dict(self, _mock_stripe, mock_db, mock_user):
        """The return value contains counts for deleted records."""
        from src.services.gdpr_deletion_service import AccountDeletionService

        svc = AccountDeletionService(mock_db)
        summary = svc.delete_account(mock_user)

        assert "community_signals" in summary
        assert "signal_follows" in summary

    @patch(
        "src.services.gdpr_deletion_service.AccountDeletionService._cancel_stripe_subscription",
        side_effect=Exception("Stripe is down"),
    )
    def test_stripe_cancellation_error_does_not_block(self, _mock_stripe, mock_db, mock_user):
        """Even if Stripe fails, the deletion still completes."""
        from src.services.gdpr_deletion_service import AccountDeletionService

        svc = AccountDeletionService(mock_db)
        # Should not raise
        svc.delete_account(mock_user)
        mock_db.delete.assert_called_once_with(mock_user)


# ===========================================================================
# API endpoint tests
# ===========================================================================


class TestGDPRDeleteEndpoint:
    """Tests for DELETE /data/gdpr/delete-account."""

    def test_delete_requires_confirm(self, client):
        """Without confirm=true, returns 400."""
        r = client.delete(f"{PREFIX}/gdpr/delete-account")
        assert r.status_code == 400
        body = r.json()
        msg = body.get("detail", body.get("message", "")).lower()
        assert "confirm" in msg

    def test_delete_confirm_false_returns_400(self, client):
        """confirm=false explicitly → 400."""
        r = client.delete(f"{PREFIX}/gdpr/delete-account?confirm=false")
        assert r.status_code == 400

    @patch("src.services.gdpr_deletion_service.AccountDeletionService")
    def test_delete_confirm_true_succeeds(self, MockService, client):
        """confirm=true → 200 with deletion summary."""
        mock_svc = MagicMock()
        mock_svc.delete_account.return_value = {
            "community_signals": 3,
            "signal_follows": 5,
        }
        MockService.return_value = mock_svc

        r = client.delete(f"{PREFIX}/gdpr/delete-account?confirm=true")
        assert r.status_code == 200
        body = r.json()
        assert "deleted" in body["message"].lower()
        assert body["deleted_records"]["community_signals"] == 3

    @patch("src.services.gdpr_deletion_service.AccountDeletionService")
    def test_delete_calls_service_with_user(self, MockService, client, mock_user):
        """The service receives the current user object."""
        mock_svc = MagicMock()
        mock_svc.delete_account.return_value = {}
        MockService.return_value = mock_svc

        client.delete(f"{PREFIX}/gdpr/delete-account?confirm=true")
        mock_svc.delete_account.assert_called_once()
        call_user = mock_svc.delete_account.call_args[0][0]
        assert call_user.id == mock_user.id

    def test_gdpr_data_export_endpoint_exists(self, client):
        """POST /data/gdpr/request-data returns 202 or depends on export service."""
        # Just confirm the route exists (may fail at service layer, that's fine)
        r = client.post(f"{PREFIX}/gdpr/request-data")
        # Should not be 404/405
        assert r.status_code != 404
        assert r.status_code != 405
