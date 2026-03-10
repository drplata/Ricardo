"""Tests for src/api/routes/admin – schemas."""

from __future__ import annotations

from src.api.routes.admin import SystemAlert, UserUpdate


class TestUserUpdate:
    def test_role_update(self):
        r = UserUpdate(role="admin")
        assert r.role == "admin"

    def test_active_update(self):
        r = UserUpdate(is_active=False)
        assert r.is_active is False

    def test_email_verified(self):
        r = UserUpdate(email_verified=True)
        assert r.email_verified is True

    def test_all_none_defaults(self):
        r = UserUpdate()
        assert r.role is None
        assert r.is_active is None
        assert r.email_verified is None


class TestSystemAlert:
    def test_creation(self):
        r = SystemAlert(
            title="Maintenance",
            message="System maintenance at 2AM UTC",
            severity="info",
        )
        assert r.title == "Maintenance"
        assert r.severity == "info"

    def test_high_severity(self):
        r = SystemAlert(
            title="Outage",
            message="Service degradation detected",
            severity="critical",
        )
        assert r.severity == "critical"

    def test_default_severity(self):
        r = SystemAlert(title="Notice", message="A notice")
        assert r.severity == "info"
