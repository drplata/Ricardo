"""Tests for auth/authorization.py – pure authorization logic."""

from unittest.mock import MagicMock

import pytest

from src.auth.authorization import (
    AuthorizationError,
    verify_user_access,
)

# ---------------------------------------------------------------------------
# AuthorizationError
# ---------------------------------------------------------------------------


class TestAuthorizationError:
    def test_default_message(self):
        e = AuthorizationError()
        assert str(e) == "Access denied"
        assert e.resource_type is None
        assert e.resource_id is None

    def test_custom_message(self):
        e = AuthorizationError("No access", resource_type="portfolio", resource_id=42)
        assert "No access" in str(e)
        assert e.resource_type == "portfolio"
        assert e.resource_id == 42


# ---------------------------------------------------------------------------
# verify_user_access
# ---------------------------------------------------------------------------


class TestVerifyUserAccess:
    def test_admin_can_access_any_user(self):
        db = MagicMock()
        result = verify_user_access(
            db, requesting_user_id=1, requesting_user_role="admin", target_user_id=999
        )
        assert result is True

    def test_super_admin_can_access_any_user(self):
        db = MagicMock()
        result = verify_user_access(
            db, requesting_user_id=1, requesting_user_role="super_admin", target_user_id=999
        )
        assert result is True

    def test_user_can_access_own_data(self):
        db = MagicMock()
        result = verify_user_access(
            db, requesting_user_id=42, requesting_user_role="user", target_user_id=42
        )
        assert result is True

    def test_user_cannot_access_other_user(self):
        db = MagicMock()
        with pytest.raises(AuthorizationError, match="permission"):
            verify_user_access(
                db, requesting_user_id=42, requesting_user_role="user", target_user_id=99
            )


# ---------------------------------------------------------------------------
# Auth service dataclasses / enums
# ---------------------------------------------------------------------------


class TestAuthServiceDataclasses:
    def test_auth_result_to_dict_success(self):
        from src.auth.service import AuthResult

        r = AuthResult(success=True)
        d = r.to_dict()
        assert d["success"] is True
        assert d["error"] is None

    def test_auth_result_to_dict_failure(self):
        from src.auth.service import AuthError, AuthResult

        r = AuthResult(success=False, error=AuthError.INVALID_CREDENTIALS, error_message="bad")
        d = r.to_dict()
        assert d["error"] == "invalid_credentials"

    def test_login_result_defaults(self):
        from src.auth.service import LoginResult

        r = LoginResult(success=True)
        assert r.mfa_required is False
        assert r.token_pair is None

    def test_registration_result(self):
        from src.auth.service import RegistrationResult

        r = RegistrationResult(success=True, user_id=1, username="bob")
        assert r.user_id == 1

    def test_audit_log_entry_defaults(self):
        from datetime import UTC, datetime

        from src.auth.service import AuditLogEntry

        e = AuditLogEntry("login", 1, "a", None, None, datetime.now(UTC), True)
        assert e.details == {}


# ---------------------------------------------------------------------------
# Auth service lockout logic (pure, no DB)
# ---------------------------------------------------------------------------


class TestAuthServiceLockout:
    def _make_service(self):
        from src.auth.service import AuthService

        svc = AuthService.__new__(AuthService)
        svc.db = None
        svc.hasher = MagicMock()
        svc.jwt = MagicMock()
        svc.sessions = MagicMock()
        svc.totp = MagicMock()
        svc.roles = MagicMock()
        svc._login_attempts = {}
        svc._audit_log = []
        return svc

    def test_not_locked_initially(self):
        svc = self._make_service()
        assert svc._is_locked_out("user@test.com") is False

    def test_lockout_after_max_attempts(self):
        svc = self._make_service()
        svc.MAX_LOGIN_ATTEMPTS = 5
        svc.LOCKOUT_DURATION_MINUTES = 15
        for _ in range(5):
            svc._record_failed_login("user@test.com")
        assert svc._is_locked_out("user@test.com") is True

    def test_not_locked_below_max(self):
        svc = self._make_service()
        svc.MAX_LOGIN_ATTEMPTS = 5
        svc.LOCKOUT_DURATION_MINUTES = 15
        for _ in range(4):
            svc._record_failed_login("user2@test.com")
        assert svc._is_locked_out("user2@test.com") is False

    def test_clear_clears(self):
        svc = self._make_service()
        svc.MAX_LOGIN_ATTEMPTS = 5
        svc.LOCKOUT_DURATION_MINUTES = 15
        svc._record_failed_login("a@b.com")
        svc._clear_failed_login("a@b.com")
        assert "a@b.com" not in svc._login_attempts

    def test_lockout_expires(self):
        from datetime import UTC, datetime, timedelta

        svc = self._make_service()
        svc._login_attempts["old@test.com"] = (10, datetime.now(UTC) - timedelta(minutes=30))
        assert svc._is_locked_out("old@test.com") is False


# ---------------------------------------------------------------------------
# Event categorization (pure)
# ---------------------------------------------------------------------------


class TestEventCategorization:
    def _make_service(self):
        from src.auth.service import AuthService

        svc = AuthService.__new__(AuthService)
        return svc

    def test_security(self):
        svc = self._make_service()
        assert svc._categorize_event("login_success") == "security"

    def test_user(self):
        svc = self._make_service()
        assert svc._categorize_event("registration") == "user"

    def test_admin(self):
        svc = self._make_service()
        assert svc._categorize_event("super_admin_created") == "admin"

    def test_trading(self):
        svc = self._make_service()
        assert svc._categorize_event("trade_executed") == "trading"

    def test_system_default(self):
        svc = self._make_service()
        assert svc._categorize_event("unknown_event") == "system"
