"""Tests for src/services/audit_service – enums, AuditEvent, FileAuditLogStore."""

from __future__ import annotations

import json
import os
import tempfile

import pytest

from src.services.audit_service import (
    AuditAction,
    AuditEvent,
    AuditEventCategory,
    AuditEventSeverity,
    AuditLogStore,
    FileAuditLogStore,
)

# ── Enums ────────────────────────────────────────────────────


class TestAuditEventCategoryDeep:
    def test_all_categories(self):
        assert AuditEventCategory.AUTHENTICATION == "authentication"
        assert AuditEventCategory.AUTHORIZATION == "authorization"
        assert AuditEventCategory.TRADING == "trading"
        assert AuditEventCategory.BILLING == "billing"
        assert AuditEventCategory.AI_INTERACTION == "ai_interaction"
        assert AuditEventCategory.SYSTEM == "system"
        assert AuditEventCategory.SECURITY == "security"
        assert AuditEventCategory.ADMIN == "admin"
        assert AuditEventCategory.USER_MANAGEMENT == "user_management"
        assert AuditEventCategory.DATA_ACCESS == "data_access"
        assert AuditEventCategory.DATA_MODIFICATION == "data_modification"


class TestAuditEventSeverityDeep:
    def test_all_levels(self):
        assert AuditEventSeverity.DEBUG == "debug"
        assert AuditEventSeverity.INFO == "info"
        assert AuditEventSeverity.WARNING == "warning"
        assert AuditEventSeverity.ERROR == "error"
        assert AuditEventSeverity.CRITICAL == "critical"
        assert len(AuditEventSeverity) == 5


class TestAuditActionDeep:
    def test_auth_actions(self):
        assert AuditAction.LOGIN_SUCCESS == "login_success"
        assert AuditAction.LOGIN_FAILURE == "login_failure"
        assert AuditAction.LOGOUT == "logout"
        assert AuditAction.PASSWORD_CHANGE == "password_change"
        assert AuditAction.MFA_ENABLED == "mfa_enabled"
        assert AuditAction.MFA_DISABLED == "mfa_disabled"
        assert AuditAction.SESSION_CREATED == "session_created"
        assert AuditAction.SESSION_EXPIRED == "session_expired"

    def test_authorization_actions(self):
        assert AuditAction.ACCESS_GRANTED == "access_granted"
        assert AuditAction.ACCESS_DENIED == "access_denied"
        assert AuditAction.PERMISSION_CHANGE == "permission_change"
        assert AuditAction.ROLE_CHANGE == "role_change"

    def test_user_management(self):
        assert AuditAction.USER_CREATED == "user_created"
        assert AuditAction.USER_UPDATED == "user_updated"
        assert AuditAction.USER_DELETED == "user_deleted"

    def test_trading(self):
        assert AuditAction.ORDER_PLACED == "order_placed"
        assert AuditAction.ORDER_EXECUTED == "order_executed"
        assert AuditAction.ORDER_CANCELLED == "order_cancelled"
        assert AuditAction.ORDER_FAILED == "order_failed"
        assert AuditAction.PORTFOLIO_UPDATED == "portfolio_updated"

    def test_billing(self):
        assert AuditAction.SUBSCRIPTION_CREATED == "subscription_created"
        assert AuditAction.SUBSCRIPTION_CANCELLED == "subscription_cancelled"
        assert AuditAction.PAYMENT_SUCCESS == "payment_success"
        assert AuditAction.PAYMENT_FAILED == "payment_failed"
        assert AuditAction.CREDITS_ADDED == "credits_added"
        assert AuditAction.CREDITS_USED == "credits_used"

    def test_security(self):
        assert AuditAction.SUSPICIOUS_ACTIVITY == "suspicious_activity"
        assert AuditAction.RATE_LIMIT_EXCEEDED == "rate_limit_exceeded"
        assert AuditAction.BRUTE_FORCE_DETECTED == "brute_force_detected"

    def test_system(self):
        assert AuditAction.SERVICE_STARTED == "service_started"
        assert AuditAction.ERROR_OCCURRED == "error_occurred"

    def test_count(self):
        assert len(AuditAction) >= 30


# ── AuditEvent dataclass ─────────────────────────────────────


class TestAuditEventDeep:
    @pytest.fixture
    def event(self):
        return AuditEvent(
            event_id="evt_123",
            timestamp="2024-01-15T10:30:00Z",
            category="authentication",
            action="login_success",
            severity="info",
            user_id="42",
            username="alice",
            ip_address="10.0.0.1",
            user_agent="TestAgent/1.0",
            resource_type="session",
            resource_id="sess_abc",
            details={"method": "password"},
            success=True,
            error_message=None,
            request_id="req_xyz",
            session_id="sess_abc",
        )

    def test_creation(self, event):
        assert event.event_id == "evt_123"
        assert event.success is True

    def test_to_dict(self, event):
        d = event.to_dict()
        assert d["event_id"] == "evt_123"
        assert d["category"] == "authentication"
        assert isinstance(d, dict)

    def test_to_json(self, event):
        j = event.to_json()
        parsed = json.loads(j)
        assert parsed["event_id"] == "evt_123"
        assert parsed["success"] is True

    def test_to_dict_roundtrip(self, event):
        d = event.to_dict()
        j = json.dumps(d)
        back = json.loads(j)
        assert back["event_id"] == event.event_id

    def test_none_fields(self):
        e = AuditEvent(
            event_id="1",
            timestamp="now",
            category="system",
            action="test",
            severity="info",
            user_id=None,
            username=None,
            ip_address=None,
            user_agent=None,
            resource_type=None,
            resource_id=None,
            details={},
            success=False,
            error_message="oops",
            request_id=None,
            session_id=None,
        )
        assert e.error_message == "oops"
        assert e.user_id is None


# ── AuditLogStore base ───────────────────────────────────────


class TestAuditLogStoreBase:
    def test_write_abstract(self):
        with pytest.raises(NotImplementedError):
            AuditLogStore().write(None)

    def test_write_batch_abstract(self):
        with pytest.raises(NotImplementedError):
            AuditLogStore().write_batch([])

    def test_query_abstract(self):
        with pytest.raises(NotImplementedError):
            AuditLogStore().query()

    def test_retention_abstract(self):
        with pytest.raises(NotImplementedError):
            AuditLogStore().apply_retention_policy(90)


# ── FileAuditLogStore ────────────────────────────────────────


class TestFileAuditLogStoreDeep:
    def _make_event(self, eid="1"):
        return AuditEvent(
            event_id=eid,
            timestamp="now",
            category="test",
            action="act",
            severity="info",
            user_id=None,
            username=None,
            ip_address=None,
            user_agent=None,
            resource_type=None,
            resource_id=None,
            details={},
            success=True,
            error_message=None,
            request_id=None,
            session_id=None,
        )

    def test_creates_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_dir = os.path.join(tmpdir, "sub", "audit")
            FileAuditLogStore(log_dir=log_dir)
            assert os.path.isdir(log_dir)

    def test_write_creates_jsonl(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAuditLogStore(log_dir=tmpdir)
            store.write(self._make_event())
            files = [f for f in os.listdir(tmpdir) if f.endswith(".jsonl")]
            assert len(files) == 1

    def test_write_appends_lines(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAuditLogStore(log_dir=tmpdir)
            for i in range(5):
                store.write(self._make_event(str(i)))
            files = [f for f in os.listdir(tmpdir) if f.endswith(".jsonl")]
            with open(os.path.join(tmpdir, files[0])) as f:
                lines = f.readlines()
            assert len(lines) == 5

    def test_written_content_is_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            store = FileAuditLogStore(log_dir=tmpdir)
            store.write(self._make_event("42"))
            files = [f for f in os.listdir(tmpdir) if f.endswith(".jsonl")]
            with open(os.path.join(tmpdir, files[0])) as f:
                line = f.readline()
            parsed = json.loads(line)
            assert parsed["event_id"] == "42"
