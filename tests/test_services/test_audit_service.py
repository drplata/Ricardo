"""
Tests for Audit Logging Service

Comprehensive tests for:
- Event logging
- Query functionality
- Retention policies
- PII protection
"""

import json
import os
import shutil
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from src.services.audit_service import (
    AuditAction,
    AuditEvent,
    AuditEventCategory,
    AuditLogger,
    FileAuditLogStore,
    audit_log,
    get_audit_logger,
)


class TestAuditEvent:
    """Tests for AuditEvent dataclass."""

    def test_event_to_dict(self):
        """Should convert event to dictionary."""
        event = AuditEvent(
            event_id="test-123",
            timestamp="2024-01-15T10:00:00+00:00",
            category="authentication",
            action="login_success",
            severity="info",
            user_id="1",
            username="testuser",
            ip_address="1.2.3.4",
            user_agent="Mozilla/5.0",
            resource_type=None,
            resource_id=None,
            details={"method": "password"},
            success=True,
            error_message=None,
            request_id="req-123",
            session_id="sess-456",
        )

        d = event.to_dict()

        assert d["event_id"] == "test-123"
        assert d["category"] == "authentication"
        assert d["action"] == "login_success"
        assert d["user_id"] == "1"

    def test_event_to_json(self):
        """Should convert event to JSON."""
        event = AuditEvent(
            event_id="test-123",
            timestamp="2024-01-15T10:00:00+00:00",
            category="authentication",
            action="login_success",
            severity="info",
            user_id="1",
            username="testuser",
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

        j = event.to_json()

        assert isinstance(j, str)
        parsed = json.loads(j)
        assert parsed["event_id"] == "test-123"


class TestFileAuditLogStore:
    """Tests for file-based audit storage."""

    @pytest.fixture
    def temp_log_dir(self):
        """Create temporary log directory."""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    def test_write_event(self, temp_log_dir):
        """Should write event to log file."""
        store = FileAuditLogStore(temp_log_dir)

        event = AuditEvent(
            event_id="test-123",
            timestamp=datetime.now(UTC).isoformat(),
            category="authentication",
            action="login_success",
            severity="info",
            user_id="1",
            username="testuser",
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

        store.write(event)

        # Check file was created
        log_files = list(Path(temp_log_dir).glob("audit_*.jsonl"))
        assert len(log_files) == 1

        # Check content
        with open(log_files[0]) as f:
            lines = f.readlines()
            assert len(lines) == 1
            data = json.loads(lines[0])
            assert data["event_id"] == "test-123"

    def test_write_batch(self, temp_log_dir):
        """Should write batch of events."""
        store = FileAuditLogStore(temp_log_dir)

        events = []
        for i in range(5):
            events.append(
                AuditEvent(
                    event_id=f"test-{i}",
                    timestamp=datetime.now(UTC).isoformat(),
                    category="test",
                    action="test_action",
                    severity="info",
                    user_id="1",
                    username="testuser",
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
            )

        store.write_batch(events)

        # Check all events written
        log_files = list(Path(temp_log_dir).glob("audit_*.jsonl"))
        with open(log_files[0]) as f:
            lines = f.readlines()
            assert len(lines) == 5

    def test_query_by_user(self, temp_log_dir):
        """Should filter events by user_id."""
        store = FileAuditLogStore(temp_log_dir)

        # Write events for different users
        for user_id in ["1", "1", "2"]:
            store.write(
                AuditEvent(
                    event_id=f"test-{user_id}-{datetime.now().timestamp()}",
                    timestamp=datetime.now(UTC).isoformat(),
                    category="test",
                    action="test_action",
                    severity="info",
                    user_id=user_id,
                    username="testuser",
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
            )

        # Query for user 1
        results = store.query(user_id="1")

        assert len(results) == 2
        assert all(e.user_id == "1" for e in results)

    def test_retention_policy(self, temp_log_dir):
        """Should delete old log files."""
        store = FileAuditLogStore(temp_log_dir)

        # Create old log file
        old_date = datetime.now(UTC) - timedelta(days=100)
        old_file = Path(temp_log_dir) / f"audit_{old_date.strftime('%Y-%m-%d')}.jsonl"
        old_file.write_text('{"test": "old"}\n')

        # Create recent log file
        recent_date = datetime.now(UTC) - timedelta(days=5)
        recent_file = Path(temp_log_dir) / f"audit_{recent_date.strftime('%Y-%m-%d')}.jsonl"
        recent_file.write_text('{"test": "recent"}\n')

        # Apply 30-day retention
        store.apply_retention_policy(30)

        # Old file should be deleted
        assert not old_file.exists()
        # Recent file should remain
        assert recent_file.exists()


class TestAuditLogger:
    """Tests for main AuditLogger class."""

    def test_log_event(self):
        """Should log audit event."""
        # Reset singleton
        AuditLogger._instance = None
        logger = AuditLogger()

        # Log event (will be queued)
        logger.log(
            category=AuditEventCategory.AUTHENTICATION,
            action=AuditAction.LOGIN_SUCCESS,
            user_id="1",
            username="testuser",
            details={"method": "password"},
        )

        # Event should be in queue
        assert not logger._queue.empty()

    def test_sanitize_details_redacts_sensitive(self):
        """Should redact sensitive data in details."""
        # Reset singleton
        AuditLogger._instance = None
        logger = AuditLogger()

        details = {
            "username": "testuser",
            "password": "secret123",
            "api_key": "sk_live_xxx",
            "data": {"nested_secret": "value"},
        }

        sanitized = logger._sanitize_details(details)

        assert sanitized["username"] == "testuser"
        assert sanitized["password"] == "[REDACTED]"
        assert sanitized["api_key"] == "[REDACTED]"

    def test_context_manager(self):
        """Should track request context."""
        # Reset singleton
        AuditLogger._instance = None
        logger = AuditLogger()

        with logger.track_request(user_id="1", username="testuser", ip_address="1.2.3.4"):
            # Log within context
            logger.log(category=AuditEventCategory.DATA_ACCESS, action=AuditAction.DATA_VIEWED)

            # Context should be set
            ctx = logger._context.current
            assert ctx["user_id"] == "1"
            assert ctx["ip_address"] == "1.2.3.4"

        # Context should be cleared
        ctx = getattr(logger._context, "current", {})
        assert ctx == {}


class TestAuditEventCategories:
    """Tests for event category inference."""

    def test_log_action_infers_category(self):
        """Should infer category from action."""
        # Reset singleton
        AuditLogger._instance = None
        logger = AuditLogger()

        # Test different actions
        test_cases = [
            (AuditAction.LOGIN_SUCCESS, AuditEventCategory.AUTHENTICATION),
            (AuditAction.ACCESS_DENIED, AuditEventCategory.AUTHORIZATION),
            (AuditAction.USER_CREATED, AuditEventCategory.USER_MANAGEMENT),
            (AuditAction.ORDER_PLACED, AuditEventCategory.TRADING),
            (AuditAction.PAYMENT_SUCCESS, AuditEventCategory.BILLING),
        ]

        for action, expected_category in test_cases:
            # Clear queue
            while not logger._queue.empty():
                logger._queue.get()

            logger.log_action(action)

            # Check event was queued with correct category
            event = logger._queue.get()
            assert event.category == expected_category.value


class TestConvenienceFunctions:
    """Tests for module-level convenience functions."""

    def test_get_audit_logger_singleton(self):
        """get_audit_logger should return singleton."""
        # Reset
        import src.services.audit_service as audit_module

        audit_module._audit_logger = None
        AuditLogger._instance = None

        logger1 = get_audit_logger()
        logger2 = get_audit_logger()

        assert logger1 is logger2

    def test_audit_log_function(self):
        """audit_log convenience function should work."""
        # Reset
        import src.services.audit_service as audit_module

        audit_module._audit_logger = None
        AuditLogger._instance = None

        # Should not raise
        audit_log(
            category=AuditEventCategory.SYSTEM,
            action=AuditAction.SERVICE_STARTED,
            details={"service": "test"},
        )
