"""
Tests for SEC/FINRA Regulatory Compliance (Phase Z — Regulatory).

Covers:
  1. Compliance gates (terms, KYC, suitability, disclosure)
  2. Compliance audit bridge (immutable audit log writes)
  3. Regulatory document delivery endpoints
  4. Risk disclosure acknowledgment
  5. Compliance export / audit trail endpoints
  6. Reportable events workflow
  7. Celery compliance tasks
  8. Suitability check endpoint
  9. Broker route compliance integration
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from unittest.mock import MagicMock, PropertyMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, get_db, require_admin
from src.api.main import app
from src.database.models import Jurisdiction, RiskTolerance, User
from src.services.compliance_service import ComplianceService

API = "/api/v1"

_TEST_HMAC_KEY = "test-audit-integrity-key-for-ci"


@pytest.fixture(autouse=True)
def _set_audit_key(monkeypatch):
    """Provide AUDIT_INTEGRITY_KEY and reset the cached class attribute."""
    monkeypatch.setenv("AUDIT_INTEGRITY_KEY", _TEST_HMAC_KEY)
    ComplianceService._HMAC_KEY = b""
    yield
    ComplianceService._HMAC_KEY = b""


# Path constants for patching (source modules)
_GATES = "src.api.middleware.compliance_gates"
_BRIDGE = "src.services.compliance_audit_bridge"
_COMPLIANCE_SVC = "src.services.compliance_service"
_CONN = "src.database.connection"


# ── Helpers ──────────────────────────────────────────────────────────────────


def _make_user(
    *,
    user_id: int = 1,
    risk_tolerance: RiskTolerance | None = RiskTolerance.MODERATE,
    kyc_status: str = "verified",
    accepted_terms_version: str | None = "2026.02.01",
    accepted_terms_at: datetime | None = None,
    is_admin: bool = False,
    is_super_admin: bool = False,
) -> MagicMock:
    mock = MagicMock(spec=User)
    mock.id = user_id
    mock.username = "compliance_user"
    mock.email = "compliance@example.com"
    mock.role = "admin" if is_admin else "user"
    mock.is_active = True
    mock.is_verified = True
    mock.email_verified = True
    mock.first_name = "Compliance"
    mock.last_name = "User"
    mock.password_hash = "hashed"
    mock.trading_mode = "paper"
    mock.country_code = "US"
    mock.tax_residency = None
    mock.kyc_status = kyc_status
    mock.kyc_verified_at = datetime.now(UTC) if kyc_status == "verified" else None
    mock.accepted_terms_version = accepted_terms_version
    mock.accepted_terms_at = accepted_terms_at or (
        datetime.now(UTC) if accepted_terms_version else None
    )
    mock.phone = None
    mock.totp_enabled = False
    mock.failed_login_attempts = 0
    mock.last_login = None
    mock.created_at = datetime.now(UTC)
    mock.updated_at = datetime.now(UTC)
    mock.preferences = {}
    mock.risk_tolerance = risk_tolerance
    mock.jurisdiction = Jurisdiction("us")

    type(mock).is_admin = PropertyMock(return_value=is_admin)
    type(mock).is_super_admin = PropertyMock(return_value=is_super_admin)
    return mock


def _mock_db_session_ctx(mock_db):
    """Return a context-manager mock that yields *mock_db*."""

    @contextmanager
    def _ctx():
        yield mock_db

    return _ctx


@pytest.fixture
def mock_db():
    session = MagicMock()
    return session


@pytest.fixture
def compliant_user() -> MagicMock:
    """Fully compliant user — all gates pass."""
    return _make_user()


@pytest.fixture
def non_compliant_user() -> MagicMock:
    """User with no terms, no KYC, no risk profile."""
    return _make_user(
        risk_tolerance=None,
        kyc_status="pending",
        accepted_terms_version=None,
    )


@pytest.fixture
def admin_user() -> MagicMock:
    return _make_user(user_id=2, is_admin=True, is_super_admin=True)


def _client_for(mock_db, user, *, admin=False) -> TestClient:
    """Build a TestClient with dependency overrides for the given user."""

    def _override_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: user
    if admin:
        app.dependency_overrides[require_admin] = lambda: user
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _cleanup_overrides():
    yield
    app.dependency_overrides.clear()


# ═════════════════════════════════════════════════════════════════════════════
# 1. COMPLIANCE GATES (unit-level)
# ═════════════════════════════════════════════════════════════════════════════


class TestComplianceGates:
    """Test the _run_compliance_gates helper in broker routes."""

    @patch(f"{_GATES}._terms_current", return_value=True)
    def test_all_gates_pass_paper_user(self, _mock_terms, mock_db, compliant_user):
        """Paper-only user with all gates met should not be blocked."""
        from src.api.routes.broker import _run_compliance_gates

        # No live connections → paper only → KYC + disclosure skipped
        mock_db.query.return_value.filter.return_value.first.return_value = None

        # Should not raise
        _run_compliance_gates(compliant_user, mock_db)

    @patch(f"{_GATES}._terms_current", return_value=False)
    def test_terms_not_accepted_blocks(self, _mock_terms, mock_db):
        """User who hasn't accepted terms should be blocked."""
        from fastapi import HTTPException

        from src.api.routes.broker import _run_compliance_gates

        user = _make_user(accepted_terms_version=None)
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            _run_compliance_gates(user, mock_db)

        assert exc_info.value.status_code == 403
        detail = exc_info.value.detail
        assert detail["error"] == "compliance_gates_failed"
        gates = [f["gate"] for f in detail["failures"]]
        assert "terms_acceptance" in gates

    @patch(f"{_GATES}._terms_current", return_value=True)
    def test_no_risk_profile_blocks(self, _mock_terms, mock_db):
        """User without risk tolerance set should be blocked (FINRA 2111)."""
        from fastapi import HTTPException

        from src.api.routes.broker import _run_compliance_gates

        user = _make_user(risk_tolerance=None)
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            _run_compliance_gates(user, mock_db)

        detail = exc_info.value.detail
        gates = [f["gate"] for f in detail["failures"]]
        assert "suitability_assessment" in gates

    @patch(f"{_GATES}._terms_current", return_value=True)
    def test_live_user_needs_kyc(self, _mock_terms, mock_db):
        """Live-trading user without KYC should be blocked."""
        from fastapi import HTTPException

        from src.api.routes.broker import _run_compliance_gates

        user = _make_user(kyc_status="pending")

        # Simulate a live broker connection found, then no disclosure ack
        live_conn = MagicMock()
        live_conn.provider = "snaptrade"
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            live_conn,  # live connection found
            None,  # disclosure ack check
        ]

        with pytest.raises(HTTPException) as exc_info:
            _run_compliance_gates(user, mock_db)

        detail = exc_info.value.detail
        gates = [f["gate"] for f in detail["failures"]]
        assert "kyc_verification" in gates

    @patch(f"{_GATES}._terms_current", return_value=False)
    def test_multiple_failures_reported(self, _mock_terms, mock_db):
        """All failing gates are reported in a single response."""
        from fastapi import HTTPException

        from src.api.routes.broker import _run_compliance_gates

        user = _make_user(
            risk_tolerance=None,
            kyc_status="pending",
            accepted_terms_version=None,
        )

        live_conn = MagicMock()
        live_conn.provider = "snaptrade"
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            live_conn,
            None,
        ]

        with pytest.raises(HTTPException) as exc_info:
            _run_compliance_gates(user, mock_db)

        failures = exc_info.value.detail["failures"]
        assert len(failures) >= 3  # terms, kyc, suitability


# ═════════════════════════════════════════════════════════════════════════════
# 2. COMPLIANCE AUDIT BRIDGE (unit-level)
# ═════════════════════════════════════════════════════════════════════════════


class TestComplianceAuditBridge:
    """Test that audit bridge functions write to ComplianceAuditLog."""

    @patch(f"{_BRIDGE}._svc")
    def test_log_order_placed(self, mock_svc):
        from src.services.compliance_audit_bridge import log_order_placed

        svc = MagicMock()
        mock_svc.return_value = svc

        log_order_placed(
            user_id=1,
            order_id="ORD-123",
            symbol="AAPL",
            side="buy",
            quantity=10.0,
            order_type="market",
            execution_mode="paper",
        )

        svc.log_event.assert_called_once()
        call_kwargs = svc.log_event.call_args
        assert call_kwargs.kwargs["resource_id"] == "ORD-123"

    @patch(f"{_BRIDGE}._svc")
    def test_log_order_filled(self, mock_svc):
        from src.services.compliance_audit_bridge import log_order_filled

        svc = MagicMock()
        mock_svc.return_value = svc

        log_order_filled(
            user_id=1,
            order_id="ORD-123",
            symbol="AAPL",
            filled_qty=10.0,
            filled_price=150.25,
            execution_mode="live",
        )

        svc.log_event.assert_called_once()
        kwargs = svc.log_event.call_args.kwargs
        assert kwargs["requires_reporting"] is True  # live trading

    @patch(f"{_BRIDGE}._svc")
    def test_log_disclosure_acknowledged(self, mock_svc):
        from src.services.compliance_audit_bridge import log_disclosure_acknowledged

        svc = MagicMock()
        mock_svc.return_value = svc

        log_disclosure_acknowledged(
            user_id=1,
            disclosure_type="investment_risk",
            disclosure_version="1.0",
        )

        svc.log_event.assert_called_once()

    @patch(f"{_BRIDGE}._svc")
    def test_log_document_delivery(self, mock_svc):
        from src.services.compliance_audit_bridge import log_document_delivery

        svc = MagicMock()
        mock_svc.return_value = svc

        log_document_delivery(
            user_id=1,
            document_type="form_crs",
            document_version="2026.02.01",
        )

        svc.log_event.assert_called_once()
        kwargs = svc.log_event.call_args.kwargs
        assert kwargs["requires_reporting"] is True

    @patch(f"{_BRIDGE}._svc")
    def test_log_settings_change(self, mock_svc):
        from src.services.compliance_audit_bridge import log_settings_change

        svc = MagicMock()
        mock_svc.return_value = svc

        log_settings_change(
            user_id=1,
            setting_name="risk_tolerance",
            old_value="moderate",
            new_value="aggressive",
        )

        svc.log_event.assert_called_once()

    @patch(f"{_BRIDGE}._svc")
    def test_bridge_never_raises(self, mock_svc):
        """Even if the service fails, bridge should swallow exceptions."""
        from src.services.compliance_audit_bridge import log_order_placed

        svc = MagicMock()
        svc.log_event.side_effect = RuntimeError("DB down")
        mock_svc.return_value = svc

        # Should not raise
        log_order_placed(
            user_id=1,
            order_id="ORD-FAIL",
            symbol="FAIL",
            side="buy",
            quantity=1.0,
            order_type="market",
            execution_mode="paper",
        )


# ═════════════════════════════════════════════════════════════════════════════
# 3. COMPLIANCE ROUTE ENDPOINTS
# ═════════════════════════════════════════════════════════════════════════════


class TestComplianceGateStatus:
    """Test GET /compliance/gates/status."""

    @patch(f"{_GATES}._terms_current", return_value=True)
    def test_fully_compliant_user(self, _mt, mock_db, compliant_user):
        with _client_for(mock_db, compliant_user) as c:
            # Mock the disclosure ack query — return a truthy object
            mock_ack = MagicMock()
            mock_ack.id = 1
            mock_db.query.return_value.filter.return_value.first.return_value = mock_ack

            resp = c.get(f"{API}/compliance/gates/status")

        assert resp.status_code == 200
        data = resp.json()
        assert data["terms_accepted"] is True
        assert data["suitability_completed"] is True

    @patch(f"{_GATES}._terms_current", return_value=False)
    def test_non_compliant_user(self, _mt, mock_db, non_compliant_user):
        with _client_for(mock_db, non_compliant_user) as c:
            mock_db.query.return_value.filter.return_value.first.return_value = None

            resp = c.get(f"{API}/compliance/gates/status")

        assert resp.status_code == 200
        data = resp.json()
        assert data["all_passed"] is False


class TestDisclosureAcknowledgment:
    """Test POST /compliance/disclosures/acknowledge."""

    @patch(f"{_BRIDGE}.log_disclosure_acknowledged")
    def test_acknowledge_investment_risk(self, mock_log, mock_db, compliant_user):
        with _client_for(mock_db, compliant_user) as c:
            resp = c.post(
                f"{API}/compliance/disclosures/acknowledge",
                json={
                    "disclosure_type": "investment_risk",
                    "version": "1.0",
                    "acknowledged": True,
                },
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["disclosure_type"] == "investment_risk"
        mock_log.assert_called_once()

    def test_must_set_acknowledged_true(self, mock_db, compliant_user):
        with _client_for(mock_db, compliant_user) as c:
            resp = c.post(
                f"{API}/compliance/disclosures/acknowledge",
                json={
                    "disclosure_type": "investment_risk",
                    "version": "1.0",
                    "acknowledged": False,
                },
            )

        assert resp.status_code == 400

    def test_invalid_disclosure_type(self, mock_db, compliant_user):
        with _client_for(mock_db, compliant_user) as c:
            resp = c.post(
                f"{API}/compliance/disclosures/acknowledge",
                json={
                    "disclosure_type": "invalid_type",
                    "version": "1.0",
                    "acknowledged": True,
                },
            )

        assert resp.status_code == 400


class TestDisclosureStatus:
    """Test GET /compliance/disclosures/status."""

    def test_returns_disclosure_status(self, mock_db, compliant_user):
        with _client_for(mock_db, compliant_user) as c:
            mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None

            resp = c.get(f"{API}/compliance/disclosures/status")

        assert resp.status_code == 200
        data = resp.json()
        assert "disclosures" in data
        assert "all_acknowledged" in data


class TestRegulatoryDocuments:
    """Test regulatory document delivery endpoints."""

    def test_list_documents(self, mock_db, compliant_user):
        with _client_for(mock_db, compliant_user) as c:
            mock_db.query.return_value.filter.return_value.all.return_value = []

            resp = c.get(f"{API}/compliance/documents")

        assert resp.status_code == 200
        data = resp.json()
        assert "documents" in data
        doc_types = {d["type"] for d in data["documents"]}
        assert "form_crs" in doc_types
        assert "adv_2a" in doc_types
        assert "best_execution" in doc_types

    @patch(f"{_BRIDGE}.log_document_delivery")
    def test_deliver_form_crs(self, mock_log, mock_db, compliant_user):
        with _client_for(mock_db, compliant_user) as c:
            resp = c.post(f"{API}/compliance/documents/form_crs/deliver")

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["document_type"] == "form_crs"
        mock_log.assert_called_once()

    def test_deliver_unknown_document_type(self, mock_db, compliant_user):
        with _client_for(mock_db, compliant_user) as c:
            resp = c.post(f"{API}/compliance/documents/unknown_doc/deliver")

        assert resp.status_code == 400


class TestSuitabilityCheck:
    """Test POST /compliance/suitability/check."""

    @patch(f"{_BRIDGE}.log_suitability_gate")
    @patch(f"{_COMPLIANCE_SVC}.get_compliance_service")
    def test_suitable_recommendation(self, mock_get_svc, mock_log, mock_db, compliant_user):
        svc = MagicMock()
        svc.check_suitability.return_value = {
            "suitable": True,
            "reason": "Recommendation aligns with user's risk profile",
            "requires_acknowledgment": False,
        }
        mock_get_svc.return_value = svc

        with _client_for(mock_db, compliant_user) as c:
            resp = c.post(
                f"{API}/compliance/suitability/check",
                json={"recommendation_risk": "moderate", "symbol": "AAPL"},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["suitable"] is True

    @patch(f"{_BRIDGE}.log_suitability_gate")
    @patch(f"{_COMPLIANCE_SVC}.get_compliance_service")
    def test_unsuitable_recommendation(self, mock_get_svc, mock_log, mock_db, compliant_user):
        svc = MagicMock()
        svc.check_suitability.return_value = {
            "suitable": False,
            "reason": "Recommendation risk exceeds tolerance",
            "requires_acknowledgment": True,
        }
        mock_get_svc.return_value = svc

        with _client_for(mock_db, compliant_user) as c:
            resp = c.post(
                f"{API}/compliance/suitability/check",
                json={"recommendation_risk": "speculative", "symbol": "GME"},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["suitable"] is False
        assert data["requires_acknowledgment"] is True


class TestAuditTrail:
    """Test GET /compliance/audit-trail (admin-only)."""

    def test_admin_can_query_audit_trail(self, mock_db, admin_user):
        mock_log = MagicMock()
        mock_log.id = 1
        mock_log.event_type = MagicMock(value="trade_execution")
        mock_log.category = MagicMock(value="trading")
        mock_log.severity = "info"
        mock_log.actor_type = "user"
        mock_log.actor_id = "1"
        mock_log.resource_type = "order"
        mock_log.resource_id = "ORD-1"
        mock_log.details = {"symbol": "AAPL"}
        mock_log.integrity_hash = "abc123"
        mock_log.requires_reporting = True
        mock_log.reported_at = None
        mock_log.created_at = datetime.now(UTC)

        query_mock = MagicMock()
        query_mock.count.return_value = 1
        query_mock.order_by.return_value.offset.return_value.limit.return_value.all.return_value = [
            mock_log
        ]
        mock_db.query.return_value = query_mock

        with _client_for(mock_db, admin_user, admin=True) as c:
            resp = c.get(f"{API}/compliance/audit-trail")

        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert len(data["records"]) == 1

    def test_filter_by_category(self, mock_db, admin_user):
        query_mock = MagicMock()
        query_mock.filter.return_value = query_mock
        query_mock.count.return_value = 0
        query_mock.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []
        mock_db.query.return_value = query_mock

        with _client_for(mock_db, admin_user, admin=True) as c:
            resp = c.get(f"{API}/compliance/audit-trail?category=trading")

        assert resp.status_code == 200

    def test_invalid_category_returns_400(self, mock_db, admin_user):
        query_mock = MagicMock()
        mock_db.query.return_value = query_mock

        with _client_for(mock_db, admin_user, admin=True) as c:
            resp = c.get(f"{API}/compliance/audit-trail?category=invalid_cat")

        assert resp.status_code == 400


class TestRegulatoryExport:
    """Test GET /compliance/export/regulatory (admin-only)."""

    def test_json_export(self, mock_db, admin_user):
        mock_db.query.return_value.filter.return_value.filter.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []

        with _client_for(mock_db, admin_user, admin=True) as c:
            resp = c.get(
                f"{API}/compliance/export/regulatory"
                "?start_date=2025-01-01T00:00:00&end_date=2025-12-31T23:59:59"
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["export_type"] == "regulatory_compliance"
        assert "records" in data

    def test_json_export_missing_dates_rejected(self, mock_db, admin_user):
        """12-02: start_date & end_date are now mandatory."""
        with _client_for(mock_db, admin_user, admin=True) as c:
            resp = c.get(f"{API}/compliance/export/regulatory")
        assert resp.status_code == 422

    def test_csv_export(self, mock_db, admin_user):
        mock_db.query.return_value.filter.return_value.filter.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []

        with _client_for(mock_db, admin_user, admin=True) as c:
            resp = c.get(
                f"{API}/compliance/export/regulatory"
                "?format=csv&start_date=2025-01-01T00:00:00&end_date=2025-12-31T23:59:59"
            )

        assert resp.status_code == 200
        assert "text/csv" in resp.headers.get("content-type", "")


class TestReportableEvents:
    """Test reportable events endpoints."""

    def test_get_reportable_events(self, mock_db, admin_user):
        mock_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []

        with _client_for(mock_db, admin_user, admin=True) as c:
            resp = c.get(f"{API}/compliance/reportable-events")

        assert resp.status_code == 200
        data = resp.json()
        assert data["pending_reports"] == 0

    def test_mark_events_reported(self, mock_db, admin_user):
        mock_db.query.return_value.filter.return_value.update.return_value = 2

        with _client_for(mock_db, admin_user, admin=True) as c:
            resp = c.post(
                f"{API}/compliance/reportable-events/mark-reported",
                json={"event_ids": [1, 2]},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["marked_count"] == 2


class TestIntegrityVerification:
    """Test GET /compliance/audit-trail/{id}/verify."""

    @patch(f"{_COMPLIANCE_SVC}.get_compliance_service")
    def test_verify_valid_log(self, mock_get_svc, mock_db, admin_user):
        svc = MagicMock()
        svc.verify_log_integrity.return_value = True
        mock_get_svc.return_value = svc

        with _client_for(mock_db, admin_user, admin=True) as c:
            resp = c.get(f"{API}/compliance/audit-trail/1/verify")

        assert resp.status_code == 200
        data = resp.json()
        assert data["integrity_valid"] is True

    @patch(f"{_COMPLIANCE_SVC}.get_compliance_service")
    def test_verify_tampered_log(self, mock_get_svc, mock_db, admin_user):
        svc = MagicMock()
        svc.verify_log_integrity.return_value = False
        mock_get_svc.return_value = svc

        with _client_for(mock_db, admin_user, admin=True) as c:
            resp = c.get(f"{API}/compliance/audit-trail/999/verify")

        assert resp.status_code == 200
        data = resp.json()
        assert data["integrity_valid"] is False


# ═════════════════════════════════════════════════════════════════════════════
# 4. COMPLIANCE SERVICE UNIT TESTS
# ═════════════════════════════════════════════════════════════════════════════


class TestComplianceServiceSuitability:
    """Test ComplianceService.check_suitability logic."""

    def test_moderate_user_moderate_rec(self):
        from src.services.compliance_service import ComplianceService

        svc = ComplianceService()
        result = svc.check_suitability("moderate", "moderate")
        assert result["suitable"] is True
        assert result["requires_acknowledgment"] is False

    def test_conservative_user_aggressive_rec(self):
        from src.services.compliance_service import ComplianceService

        svc = ComplianceService()
        result = svc.check_suitability("conservative", "aggressive")
        assert result["suitable"] is False

    def test_moderate_user_aggressive_rec_within_tolerance(self):
        from src.services.compliance_service import ComplianceService

        svc = ComplianceService()
        result = svc.check_suitability("moderate", "aggressive")
        assert result["suitable"] is True
        assert result["requires_acknowledgment"] is True

    def test_unknown_risk_level_defaults_moderate(self):
        from src.services.compliance_service import ComplianceService

        svc = ComplianceService()
        result = svc.check_suitability("unknown", "moderate")
        assert result["suitable"] is True


class TestComplianceServiceIntegrity:
    """Test SHA-256 integrity hash computation."""

    def test_hash_is_deterministic(self):
        from src.services.compliance_service import ComplianceService

        svc = ComplianceService()
        data = {"event_type": "test", "actor": "user1"}
        h1 = svc._compute_integrity_hash(data)
        h2 = svc._compute_integrity_hash(data)
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex length

    def test_different_data_different_hash(self):
        from src.services.compliance_service import ComplianceService

        svc = ComplianceService()
        h1 = svc._compute_integrity_hash({"a": 1})
        h2 = svc._compute_integrity_hash({"a": 2})
        assert h1 != h2


# ═════════════════════════════════════════════════════════════════════════════
# 5. CELERY COMPLIANCE TASKS
# ═════════════════════════════════════════════════════════════════════════════


class TestComplianceTasks:
    """Test compliance Celery tasks (called with no args; sync_wrapper injects MockTask)."""

    @patch(f"{_COMPLIANCE_SVC}.get_compliance_service")
    def test_cleanup_expired_audit_logs(self, mock_get_svc):
        from src.tasks.compliance_tasks import cleanup_expired_audit_logs

        svc = MagicMock()
        svc.cleanup_expired_logs.return_value = 42
        svc.RETENTION_DAYS = 2555
        mock_get_svc.return_value = svc

        # No args — sync_wrapper injects MockTask automatically
        result = cleanup_expired_audit_logs()

        assert result["deleted_count"] == 42
        svc.cleanup_expired_logs.assert_called_once()

    @patch(f"{_CONN}.get_db_session")
    def test_purge_stale_recommendations(self, mock_session_ctx):
        from src.tasks.compliance_tasks import purge_stale_recommendations

        mock_db = MagicMock()
        mock_session_ctx.side_effect = _mock_db_session_ctx(mock_db)
        mock_db.query.return_value.filter.return_value.all.return_value = []

        result = purge_stale_recommendations()

        assert result["flagged_count"] == 0

    @patch(f"{_COMPLIANCE_SVC}.get_compliance_service")
    @patch(f"{_CONN}.get_db_session")
    def test_generate_compliance_report(self, mock_session_ctx, mock_get_svc):
        from src.tasks.compliance_tasks import generate_compliance_report

        mock_db = MagicMock()
        mock_session_ctx.side_effect = _mock_db_session_ctx(mock_db)

        # Mock category counts query chain
        mock_db.query.return_value.filter.return_value.group_by.return_value.all.return_value = []
        mock_db.query.return_value.filter.return_value.scalar.return_value = 0
        mock_db.query.return_value.order_by.return_value.limit.return_value.all.return_value = []

        svc = MagicMock()
        svc.verify_log_integrity.return_value = True
        mock_get_svc.return_value = svc

        result = generate_compliance_report()

        assert "total_events" in result
        assert "generated_at" in result

    @patch(f"{_CONN}.get_db_session")
    def test_check_suitability_reassessment(self, mock_session_ctx):
        from src.tasks.compliance_tasks import check_suitability_reassessment

        mock_db = MagicMock()
        mock_session_ctx.side_effect = _mock_db_session_ctx(mock_db)
        mock_db.query.return_value.filter.return_value.all.return_value = []

        result = check_suitability_reassessment()

        assert result["users_flagged"] == 0
