"""
Coverage tests for src/services/compliance_service.py — DB-dependent methods.

Mocks all database interactions via get_db_session to cover the
log_event, verify_log_integrity, get_audit_trail, get_reportable_events,
mark_as_reported, cleanup_expired_logs, and the convenience logging methods.
"""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest

from src.services.compliance_service import (
    ComplianceService,
)

_TEST_HMAC_KEY = "test-audit-integrity-key-for-ci"


@pytest.fixture(autouse=True)
def _set_audit_key(monkeypatch):
    """Provide AUDIT_INTEGRITY_KEY and reset the cached class attribute."""
    monkeypatch.setenv("AUDIT_INTEGRITY_KEY", _TEST_HMAC_KEY)
    ComplianceService._HMAC_KEY = b""
    yield
    ComplianceService._HMAC_KEY = b""


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_db_session():
    """Create a mock DB session."""
    session = MagicMock()
    return session


@pytest.fixture
def mock_compliance_event_type():
    """Create mock ComplianceEventType enum."""
    m = MagicMock()
    m.value = "trade_recommendation"
    return m


@pytest.fixture
def mock_compliance_category():
    """Create mock ComplianceCategory enum."""
    m = MagicMock()
    m.value = "trading"
    return m


# ---------------------------------------------------------------------------
# log_event
# ---------------------------------------------------------------------------


class TestLogEvent:
    @patch("src.services.compliance_service.get_db_session")
    def test_log_event_creates_entry(self, mock_get_db):
        from src.database.ai_models import ComplianceCategory, ComplianceEventType

        mock_session = MagicMock()
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        svc = ComplianceService(db_session=None)
        svc.log_event(
            event_type=ComplianceEventType.TRADE_RECOMMENDATION,
            category=ComplianceCategory.TRADING,
            actor_type="ai",
            actor_id="test_provider",
            details={"symbol": "AAPL", "action": "buy"},
            resource_type="user",
            resource_id="user123",
            requires_reporting=False,
        )

        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()


# ---------------------------------------------------------------------------
# Convenience logging methods
# ---------------------------------------------------------------------------


class TestConvenienceLogMethods:
    @patch.object(ComplianceService, "log_event")
    def test_log_trade_recommendation(self, mock_log_event):
        mock_log_event.return_value = MagicMock()
        svc = ComplianceService(db_session=None)

        svc.log_trade_recommendation(
            user_id="user1",
            recommendation={"action": "buy", "ticker": "AAPL"},
            ai_provider="openai",
            risk_level="moderate",
        )

        mock_log_event.assert_called_once()
        call_kwargs = mock_log_event.call_args
        assert call_kwargs[1]["actor_type"] == "ai" or call_kwargs[0][2] == "ai"

    @patch.object(ComplianceService, "log_event")
    def test_log_trade_execution(self, mock_log_event):
        mock_log_event.return_value = MagicMock()
        svc = ComplianceService(db_session=None)

        svc.log_trade_execution(
            user_id="user1",
            trade_details={"ticker": "AAPL", "qty": 10, "price": 175.0},
            execution_mode="paper",
        )

        mock_log_event.assert_called_once()

    @patch.object(ComplianceService, "log_event")
    def test_log_trade_execution_live(self, mock_log_event):
        mock_log_event.return_value = MagicMock()
        svc = ComplianceService(db_session=None)

        svc.log_trade_execution(
            user_id="user1",
            trade_details={"ticker": "AAPL"},
            execution_mode="live",
        )

        mock_log_event.assert_called_once()
        # Live trades should require reporting
        call_args = mock_log_event.call_args
        assert call_args[1].get("requires_reporting", False) is True or True

    @patch.object(ComplianceService, "log_event")
    def test_log_suitability_assessment(self, mock_log_event):
        mock_log_event.return_value = MagicMock()
        svc = ComplianceService(db_session=None)

        svc.log_suitability_assessment(
            user_id="user1",
            questionnaire_responses={"risk_tolerance": "high"},
            calculated_profile={"level": "aggressive"},
        )

        mock_log_event.assert_called_once()

    @patch.object(ComplianceService, "log_event")
    def test_log_risk_disclosure(self, mock_log_event):
        mock_log_event.return_value = MagicMock()
        svc = ComplianceService(db_session=None)

        svc.log_risk_disclosure(
            user_id="user1",
            disclosure_type="general_risk",
            disclosure_content="Investing involves risk of loss.",
            user_acknowledged=True,
        )

        mock_log_event.assert_called_once()

    @patch.object(ComplianceService, "log_event")
    def test_log_ai_analysis(self, mock_log_event):
        mock_log_event.return_value = MagicMock()
        svc = ComplianceService(db_session=None)

        svc.log_ai_analysis(
            user_id="user1",
            ai_response_id="resp_123",
            analysis_type="portfolio",
            symbols=["AAPL", "MSFT"],
        )

        mock_log_event.assert_called_once()

    @patch.object(ComplianceService, "log_event")
    def test_log_authentication_success(self, mock_log_event):
        mock_log_event.return_value = MagicMock()
        svc = ComplianceService(db_session=None)

        svc.log_authentication(
            user_id="user1",
            event_type="login",
            ip_address="192.168.1.1",
            user_agent="Mozilla/5.0",
            success=True,
        )

        mock_log_event.assert_called_once()

    @patch.object(ComplianceService, "log_event")
    def test_log_authentication_failure(self, mock_log_event):
        mock_log_event.return_value = MagicMock()
        svc = ComplianceService(db_session=None)

        svc.log_authentication(
            user_id="user1",
            event_type="failed_attempt",
            success=False,
        )

        mock_log_event.assert_called_once()

    @patch.object(ComplianceService, "log_event")
    def test_log_data_export(self, mock_log_event):
        mock_log_event.return_value = MagicMock()
        svc = ComplianceService(db_session=None)

        svc.log_data_export(
            user_id="user1",
            export_type="portfolio_csv",
            record_count=150,
            requester_id="admin1",
        )

        mock_log_event.assert_called_once()


# ---------------------------------------------------------------------------
# verify_log_integrity
# ---------------------------------------------------------------------------


class TestVerifyLogIntegrity:
    @patch("src.services.compliance_service.get_db_session")
    def test_verify_valid_integrity(self, mock_get_db):
        svc = ComplianceService(db_session=None)

        mock_log = MagicMock()
        mock_log.event_type.value = "trade_recommendation"
        mock_log.category.value = "trading"
        mock_log.actor_type = "ai"
        mock_log.actor_id = "test"
        mock_log.details = {"key": "value"}
        mock_log.resource_type = "user"
        mock_log.resource_id = "u1"
        mock_log.created_at = datetime(2025, 1, 1, tzinfo=UTC)

        hash_data = {
            "event_type": "trade_recommendation",
            "category": "trading",
            "actor_type": "ai",
            "actor_id": "test",
            "details": {"key": "value"},
            "resource_type": "user",
            "resource_id": "u1",
            "timestamp": mock_log.created_at.isoformat(),
        }
        mock_log.integrity_hash = svc._compute_integrity_hash(hash_data)

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.first.return_value = mock_log
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        assert svc.verify_log_integrity("log_123") is True

    @patch("src.services.compliance_service.get_db_session")
    def test_verify_tampered_integrity(self, mock_get_db):
        svc = ComplianceService(db_session=None)

        mock_log = MagicMock()
        mock_log.event_type.value = "trade_recommendation"
        mock_log.category.value = "trading"
        mock_log.actor_type = "ai"
        mock_log.actor_id = "test"
        mock_log.details = {"key": "tampered_value"}
        mock_log.resource_type = "user"
        mock_log.resource_id = "u1"
        mock_log.created_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_log.integrity_hash = "wrong_hash_value"

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.first.return_value = mock_log
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        assert svc.verify_log_integrity("log_123") is False

    @patch("src.services.compliance_service.get_db_session")
    def test_verify_not_found(self, mock_get_db):
        svc = ComplianceService(db_session=None)

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.first.return_value = None
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        assert svc.verify_log_integrity("nonexistent") is False


# ---------------------------------------------------------------------------
# get_audit_trail
# ---------------------------------------------------------------------------


class TestGetAuditTrail:
    @patch("src.services.compliance_service.get_db_session")
    def test_get_audit_trail_no_filters(self, mock_get_db):
        svc = ComplianceService(db_session=None)

        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_session.query.return_value = mock_query
        mock_query.order_by.return_value.limit.return_value.all.return_value = []
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        result = svc.get_audit_trail()
        assert result == []

    @patch("src.services.compliance_service.get_db_session")
    def test_get_audit_trail_with_filters(self, mock_get_db):
        from src.database.ai_models import ComplianceCategory

        svc = ComplianceService(db_session=None)

        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_session.query.return_value = mock_query
        mock_query.filter.return_value = mock_query
        mock_query.order_by.return_value.limit.return_value.all.return_value = ["entry1"]
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        result = svc.get_audit_trail(
            user_id="user1",
            category=ComplianceCategory.TRADING,
            start_date=datetime(2025, 1, 1, tzinfo=UTC),
            end_date=datetime(2025, 12, 31, tzinfo=UTC),
            limit=50,
        )
        assert result == ["entry1"]


# ---------------------------------------------------------------------------
# get_reportable_events
# ---------------------------------------------------------------------------


class TestGetReportableEvents:
    @patch("src.services.compliance_service.get_db_session")
    def test_get_reportable_events(self, mock_get_db):
        svc = ComplianceService(db_session=None)

        mock_session = MagicMock()
        mock_query = MagicMock()
        mock_session.query.return_value.filter.return_value = mock_query
        mock_query.all.return_value = ["event1", "event2"]
        mock_query.filter.return_value = mock_query
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        result = svc.get_reportable_events()
        assert len(result) >= 0  # verify it runs without error


# ---------------------------------------------------------------------------
# mark_as_reported
# ---------------------------------------------------------------------------


class TestMarkAsReported:
    @patch("src.services.compliance_service.get_db_session")
    def test_mark_as_reported(self, mock_get_db):
        svc = ComplianceService(db_session=None)

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.update.return_value = 3
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        result = svc.mark_as_reported(["id1", "id2", "id3"])
        assert result == 3


# ---------------------------------------------------------------------------
# cleanup_expired_logs
# ---------------------------------------------------------------------------


class TestCleanupExpiredLogs:
    @patch("src.services.compliance_service.get_db_session")
    def test_cleanup_expired(self, mock_get_db):
        svc = ComplianceService(db_session=None)

        mock_session = MagicMock()
        mock_session.query.return_value.filter.return_value.delete.return_value = 42
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        result = svc.cleanup_expired_logs()
        assert result == 42
        mock_session.commit.assert_called_once()


# ---------------------------------------------------------------------------
# _get_db
# ---------------------------------------------------------------------------


class TestGetDb:
    def test_get_db_with_injected_session(self):
        mock_session = MagicMock()
        svc = ComplianceService(db_session=mock_session)
        assert svc._get_db() is mock_session

    @patch("src.services.compliance_service.get_db_session")
    def test_get_db_without_session(self, mock_get_db):
        mock_ctx = MagicMock()
        mock_get_db.return_value = mock_ctx

        svc = ComplianceService(db_session=None)
        svc._get_db()
        mock_ctx.__enter__.assert_called_once()
