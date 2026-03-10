"""Tests for src/auth/service – AuthService, AuthError."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from sqlalchemy.exc import IntegrityError

from src.auth.service import AuthError, AuthService


class TestAuthError:
    def test_members(self):
        assert AuthError.INVALID_CREDENTIALS is not None
        assert AuthError.ACCOUNT_LOCKED is not None
        assert AuthError.ACCOUNT_DISABLED is not None
        assert AuthError.EMAIL_NOT_VERIFIED is not None
        assert AuthError.MFA_REQUIRED is not None
        assert AuthError.MFA_INVALID is not None
        assert AuthError.PASSWORD_TOO_WEAK is not None
        assert AuthError.EMAIL_EXISTS is not None

    def test_all_count(self):
        assert len(list(AuthError)) >= 10

    def test_token_errors(self):
        assert AuthError.INVALID_TOKEN is not None
        assert AuthError.TOKEN_EXPIRED is not None
        assert AuthError.SESSION_EXPIRED is not None

    def test_permission_rate(self):
        assert AuthError.PERMISSION_DENIED is not None
        assert AuthError.RATE_LIMITED is not None


class TestAuthServiceInit:
    def test_init_no_args(self):
        svc = AuthService()
        assert svc is not None

    def test_init_with_db(self):
        db = MagicMock()
        svc = AuthService(db_session=db)
        assert svc.db is db

    def test_init_with_deps(self):
        svc = AuthService(
            db_session=MagicMock(),
            password_hasher=MagicMock(),
            jwt_handler=MagicMock(),
        )
        assert svc is not None

    def test_login_attempts_empty(self):
        svc = AuthService()
        assert svc._login_attempts == {}

    def test_audit_log_empty(self):
        svc = AuthService()
        assert svc._audit_log == []


# ─── AuthResult / LoginResult / RegistrationResult dataclasses ──────────────


class TestAuthDataclasses:
    def test_auth_result_success(self):
        from src.auth.service import AuthResult

        r = AuthResult(success=True)
        assert r.success is True
        assert r.error is None
        assert r.error_message is None

    def test_auth_result_failure(self):
        from src.auth.service import AuthResult

        r = AuthResult(success=False, error=AuthError.INVALID_CREDENTIALS, error_message="bad")
        d = r.to_dict()
        assert d["success"] is False
        assert d["error"] == "invalid_credentials"
        assert d["error_message"] == "bad"

    def test_login_result_defaults(self):
        from src.auth.service import LoginResult

        r = LoginResult(success=False)
        assert r.user_id is None
        assert r.mfa_required is False
        assert r.token_pair is None

    def test_registration_result(self):
        from src.auth.service import RegistrationResult

        r = RegistrationResult(success=True, user_id=42, username="alice")
        assert r.user_id == 42
        assert r.username == "alice"

    def test_audit_log_entry(self):
        from datetime import datetime

        from src.auth.service import AuditLogEntry

        entry = AuditLogEntry(
            event_type="login",
            user_id=1,
            username="bob",
            ip_address="1.2.3.4",
            user_agent="curl",
            timestamp=datetime.now(UTC),
            success=True,
        )
        assert entry.event_type == "login"
        assert entry.details == {}


# ─── Rate limiting helpers ──────────────────────────────────────────────────


class TestRateLimiting:
    def _make_svc(self):
        svc = AuthService(db_session=MagicMock())
        # Force in-memory fallback so tests don't depend on Redis availability
        svc._redis = None
        return svc

    def test_not_locked_initially(self):
        svc = self._make_svc()
        assert svc._is_locked_out("user@test.com") is False

    def test_record_and_not_locked_below_threshold(self):
        svc = self._make_svc()
        for _ in range(svc.MAX_LOGIN_ATTEMPTS - 1):
            svc._record_failed_login("user@test.com")
        assert svc._is_locked_out("user@test.com") is False

    def test_locked_at_threshold(self):
        svc = self._make_svc()
        for _ in range(svc.MAX_LOGIN_ATTEMPTS):
            svc._record_failed_login("user@test.com")
        assert svc._is_locked_out("user@test.com") is True

    def test_clear_failed_login(self):
        svc = self._make_svc()
        for _ in range(svc.MAX_LOGIN_ATTEMPTS):
            svc._record_failed_login("user@test.com")
        assert svc._is_locked_out("user@test.com") is True
        svc._clear_failed_login("user@test.com")
        assert svc._is_locked_out("user@test.com") is False

    def test_lockout_expired(self):
        from datetime import timedelta

        svc = self._make_svc()
        # Manually set lockout in the past
        svc._login_attempts["expired@test.com"] = (
            svc.MAX_LOGIN_ATTEMPTS,
            datetime.now(UTC) - timedelta(minutes=1),
        )
        assert svc._is_locked_out("expired@test.com") is False

    def test_record_increments(self):
        svc = self._make_svc()
        svc._record_failed_login("x")
        assert svc._login_attempts["x"][0] == 1
        svc._record_failed_login("x")
        assert svc._login_attempts["x"][0] == 2


# ─── get_audit_log (in-memory) ──────────────────────────────────────────────


class TestGetAuditLog:
    def test_empty_log(self):
        svc = AuthService(db_session=MagicMock())
        entries = svc.get_audit_log()
        assert entries == []

    def test_filter_by_user_id(self):
        from src.auth.service import AuditLogEntry

        svc = AuthService(db_session=MagicMock())
        svc._audit_log.append(AuditLogEntry("login", 1, "a", None, None, datetime.now(UTC), True))
        svc._audit_log.append(AuditLogEntry("login", 2, "b", None, None, datetime.now(UTC), True))
        entries = svc.get_audit_log(user_id=1)
        assert len(entries) == 1
        assert entries[0].username == "a"

    def test_filter_by_event_type(self):
        from src.auth.service import AuditLogEntry

        svc = AuthService(db_session=MagicMock())
        svc._audit_log.append(AuditLogEntry("login", 1, "a", None, None, datetime.now(UTC), True))
        svc._audit_log.append(AuditLogEntry("logout", 1, "a", None, None, datetime.now(UTC), True))
        entries = svc.get_audit_log(event_type="logout")
        assert len(entries) == 1
        assert entries[0].event_type == "logout"

    def test_limit(self):
        from src.auth.service import AuditLogEntry

        svc = AuthService(db_session=MagicMock())
        for i in range(10):
            svc._audit_log.append(
                AuditLogEntry("login", 1, "a", None, None, datetime.now(UTC), True)
            )
        entries = svc.get_audit_log(limit=3)
        assert len(entries) == 3


# ─── logout ─────────────────────────────────────────────────────────────────


class TestLogout:
    def test_single_session_logout(self):
        sessions = MagicMock()
        svc = AuthService(db_session=MagicMock(), session_manager=sessions)
        result = svc.logout(session_id="sess-123")
        assert result.success is True
        sessions.revoke_session.assert_called_once_with("sess-123")

    def test_logout_all_sessions(self):
        sessions = MagicMock()
        svc = AuthService(db_session=MagicMock(), session_manager=sessions)
        result = svc.logout(session_id="s", user_id=1, logout_all_sessions=True)
        assert result.success is True
        sessions.revoke_all_user_sessions.assert_called_once_with(1)


# ─── register_user ──────────────────────────────────────────────────────────


class TestRegisterUser:
    def _make_svc(self):
        db = MagicMock()
        hasher = MagicMock()
        hasher.hash.return_value = "hashed_pw"
        svc = AuthService(db_session=db, password_hasher=hasher)
        return svc, db

    @patch("src.auth.service.check_password_strength")
    def test_weak_password(self, mock_check):
        mock_check.return_value = MagicMock(meets_requirements=False, feedback=["too short"])
        svc, db = self._make_svc()
        result = svc.register_user("alice", "alice@example.com", "123")
        assert result.success is False
        assert result.error == AuthError.PASSWORD_TOO_WEAK

    @patch("src.auth.service.check_password_strength")
    @patch("src.auth.service.generate_secure_token", return_value="tok123")
    @patch("src.auth.service.hash_token", return_value="hashed_tok")
    def test_success(self, mock_hash_tok, mock_gen_tok, mock_check):
        mock_check.return_value = MagicMock(meets_requirements=True)
        svc, db = self._make_svc()
        mock_user = MagicMock()
        mock_user.id = 42

        # Make db.refresh set the id
        def fake_refresh(u):
            u.id = 42

        db.refresh.side_effect = fake_refresh

        with patch("src.database.models.User", return_value=mock_user):
            result = svc.register_user("alice", "alice@example.com", "Str0ng!Pass#99")
        assert result.success is True
        assert result.username == "alice"

    @patch("src.auth.service.check_password_strength")
    def test_username_duplicate(self, mock_check):
        mock_check.return_value = MagicMock(meets_requirements=True)
        svc, db = self._make_svc()
        db.commit.side_effect = IntegrityError("", {}, Exception("username"))
        result = svc.register_user("dup", "dup@x.com", "Str0ng!Pass#99")
        assert result.success is False
        assert result.error == AuthError.USERNAME_EXISTS

    @patch("src.auth.service.check_password_strength")
    def test_email_duplicate(self, mock_check):
        mock_check.return_value = MagicMock(meets_requirements=True)
        svc, db = self._make_svc()
        db.commit.side_effect = IntegrityError("", {}, Exception("email"))
        result = svc.register_user("new", "dup@x.com", "Str0ng!Pass#99")
        assert result.success is False
        assert result.error == AuthError.EMAIL_EXISTS


# ─── login ───────────────────────────────────────────────────────────────────


class TestLogin:
    def _make_svc(self, user=None):
        db = MagicMock()
        hasher = MagicMock()
        hasher.verify.return_value = True
        hasher.needs_rehash.return_value = False
        jwt = MagicMock()
        jwt.create_token_pair.return_value = MagicMock()
        sessions = MagicMock()
        sessions.create_session.return_value = MagicMock(session_id="s1")
        roles = MagicMock()
        roles.get_effective_permissions.return_value = []
        svc = AuthService(
            db_session=db,
            password_hasher=hasher,
            jwt_handler=jwt,
            session_manager=sessions,
        )
        # Disable Redis so lockout state doesn't leak between tests
        svc._redis = None
        svc.roles = roles
        if user is not None:
            db.query.return_value.filter.return_value.first.return_value = user
        return svc, db, hasher

    def _make_user(self, **overrides):
        u = MagicMock()
        u.id = overrides.get("id", 1)
        u.username = overrides.get("username", "alice")
        u.email = overrides.get("email", "alice@x.com")
        u.password_hash = "hash"
        u.is_active = overrides.get("is_active", True)
        u.email_verified = overrides.get("email_verified", True)
        u.totp_enabled = overrides.get("totp_enabled", False)
        u.role = overrides.get("role", "user")
        u.failed_login_attempts = 0
        return u

    def test_user_not_found(self):
        svc, db, _ = self._make_svc()
        db.query.return_value.filter.return_value.first.return_value = None
        result = svc.login("nobody", "pass")
        assert result.success is False
        assert result.error == AuthError.INVALID_CREDENTIALS

    def test_account_disabled(self):
        user = self._make_user(is_active=False)
        svc, db, _ = self._make_svc(user=user)
        result = svc.login("alice", "pass")
        assert result.success is False
        assert result.error == AuthError.ACCOUNT_DISABLED

    def test_email_not_verified(self):
        user = self._make_user(email_verified=False)
        svc, db, _ = self._make_svc(user=user)
        result = svc.login("alice", "pass")
        assert result.success is False
        assert result.error == AuthError.EMAIL_NOT_VERIFIED

    def test_wrong_password(self):
        user = self._make_user()
        svc, db, hasher = self._make_svc(user=user)
        hasher.verify.return_value = False
        result = svc.login("alice", "wrongpass")
        assert result.success is False
        assert result.error == AuthError.INVALID_CREDENTIALS

    def test_successful_login(self):
        user = self._make_user()
        svc, db, _ = self._make_svc(user=user)
        result = svc.login("alice", "correctpass")
        assert result.success is True
        assert result.user_id == 1
        assert result.username == "alice"
        assert result.token_pair is not None

    def test_mfa_required_no_code(self):
        user = self._make_user(totp_enabled=True)
        svc, db, _ = self._make_svc(user=user)
        result = svc.login("alice", "pass")
        assert result.success is False
        assert result.error == AuthError.MFA_REQUIRED
        assert result.mfa_required is True

    def test_locked_out(self):
        user = self._make_user()
        svc, db, _ = self._make_svc(user=user)
        # Lock the account
        for _ in range(svc.MAX_LOGIN_ATTEMPTS):
            svc._record_failed_login("alice")
        result = svc.login("alice", "pass")
        assert result.success is False
        assert result.error == AuthError.ACCOUNT_LOCKED


# ─── change_password ────────────────────────────────────────────────────────


class TestChangePassword:
    def _setup(self, verify_ok=True, strength_ok=True):
        db = MagicMock()
        hasher = MagicMock()
        hasher.verify.return_value = verify_ok
        hasher.hash.return_value = "newhash"
        sessions = MagicMock()
        svc = AuthService(db_session=db, password_hasher=hasher, session_manager=sessions)

        user = MagicMock()
        user.id = 1
        user.username = "alice"
        user.email = "alice@x.com"
        user.password_hash = "oldhash"
        db.query.return_value.filter.return_value.first.return_value = user
        return svc, db, user

    @patch("src.auth.service.check_password_strength")
    def test_wrong_current_password(self, mock_check):
        svc, db, user = self._setup(verify_ok=False)
        result = svc.change_password(1, "wrong", "NewStr0ng!Pass#99")
        assert result.success is False
        assert result.error == AuthError.INVALID_CREDENTIALS

    @patch("src.auth.service.check_password_strength")
    def test_weak_new_password(self, mock_check):
        mock_check.return_value = MagicMock(meets_requirements=False, feedback=["weak"])
        svc, db, user = self._setup(verify_ok=True)
        result = svc.change_password(1, "current", "123")
        assert result.success is False
        assert result.error == AuthError.PASSWORD_TOO_WEAK

    @patch("src.auth.service.check_password_strength")
    def test_success(self, mock_check):
        mock_check.return_value = MagicMock(meets_requirements=True)
        svc, db, user = self._setup(verify_ok=True)
        result = svc.change_password(1, "current", "NewStr0ng!Pass#99")
        assert result.success is True
        db.commit.assert_called()

    def test_user_not_found(self):
        svc = AuthService(db_session=MagicMock())
        svc.db.query.return_value.filter.return_value.first.return_value = None
        result = svc.change_password(999, "a", "b")
        assert result.success is False


# ─── 2FA methods ────────────────────────────────────────────────────────────


class TestTwoFactor:
    def _setup(self):
        db = MagicMock()
        hasher = MagicMock()
        hasher.verify.return_value = True
        totp = MagicMock()
        svc = AuthService(db_session=db, password_hasher=hasher, totp_manager=totp)
        user = MagicMock()
        user.id = 1
        user.username = "alice"
        user.email = "alice@x.com"
        user.password_hash = "hash"
        user.totp_secret_pending = None
        user.totp_enabled = False
        db.query.return_value.filter.return_value.first.return_value = user
        return svc, db, user, totp

    def test_setup_2fa_success(self):
        svc, db, user, totp = self._setup()
        mock_setup = MagicMock()
        mock_setup.secret = "secret123"
        mock_setup.backup_codes = ["a", "b"]
        totp.setup_totp.return_value = mock_setup

        with patch("src.auth.service.encrypt_totp_secret", return_value="enc_secret"):
            result, setup = svc.setup_2fa(user_id=1)
        assert result.success is True
        assert setup is mock_setup

    def test_setup_2fa_user_not_found(self):
        svc, db, user, totp = self._setup()
        db.query.return_value.filter.return_value.first.return_value = None
        result, setup = svc.setup_2fa(user_id=999)
        assert result.success is False
        assert setup is None

    @patch("src.auth.service.decrypt_totp_secret", return_value="dec_secret")
    @patch("src.auth.service.encrypt_totp_secret", return_value="enc_secret")
    def test_verify_2fa_setup_success(self, mock_enc, mock_dec):
        svc, db, user, totp = self._setup()
        user.totp_secret_pending = "enc_pending"
        totp.verify_totp.return_value = True
        result = svc.verify_2fa_setup(user_id=1, totp_code="123456")
        assert result.success is True
        assert user.totp_enabled is True

    @patch("src.auth.service.decrypt_totp_secret", return_value="dec_secret")
    def test_verify_2fa_setup_invalid_code(self, mock_dec):
        svc, db, user, totp = self._setup()
        user.totp_secret_pending = "enc_pending"
        totp.verify_totp.return_value = False
        result = svc.verify_2fa_setup(user_id=1, totp_code="000000")
        assert result.success is False
        assert result.error == AuthError.MFA_INVALID

    def test_verify_2fa_no_pending(self):
        svc, db, user, totp = self._setup()
        user.totp_secret_pending = None
        result = svc.verify_2fa_setup(user_id=1, totp_code="123456")
        assert result.success is False

    def test_disable_2fa_success(self):
        svc, db, user, totp = self._setup()
        user.totp_enabled = True
        result = svc.disable_2fa(user_id=1, password="correct")
        assert result.success is True
        assert user.totp_enabled is False
        assert user.totp_secret is None

    def test_disable_2fa_wrong_password(self):
        svc, db, user, totp = self._setup()
        svc.hasher.verify.return_value = False
        result = svc.disable_2fa(user_id=1, password="wrong")
        assert result.success is False
        assert result.error == AuthError.INVALID_CREDENTIALS


# ─── create_super_admin ─────────────────────────────────────────────────────


class TestCreateSuperAdmin:
    @patch("src.auth.service.check_password_strength")
    @patch("src.auth.service.generate_secure_token", return_value="tok")
    @patch("src.auth.service.hash_token", return_value="htok")
    def test_delegates_to_register(self, *mocks):
        mocks[-1].return_value = MagicMock(meets_requirements=True)  # check_password_strength
        db = MagicMock()
        hasher = MagicMock()
        hasher.hash.return_value = "hash"
        svc = AuthService(db_session=db, password_hasher=hasher)

        mock_user = MagicMock()
        mock_user.id = 1

        def fake_refresh(u):
            u.id = 1

        db.refresh.side_effect = fake_refresh

        result = svc.create_super_admin("admin", "admin@x.com", "SuperStr0ng!Pass#99")
        # super_admin calls register_user with role="super_admin"
        assert result.username == "admin"


# ─── _categorize_event ──────────────────────────────────────────────────────


class TestCategorizeEvent:
    def test_login_category(self):
        svc = AuthService()
        assert svc._categorize_event("login_success") == "security"
        assert svc._categorize_event("login_failed") == "security"
        assert svc._categorize_event("logout") == "security"

    def test_registration_category(self):
        svc = AuthService()
        assert svc._categorize_event("registration") == "user"
        assert svc._categorize_event("email_verified") == "user"

    def test_password_category(self):
        svc = AuthService()
        assert svc._categorize_event("password_change") == "security"
        assert svc._categorize_event("password_reset_request") == "security"

    def test_totp_category(self):
        svc = AuthService()
        assert svc._categorize_event("totp_enabled") == "security"
        assert svc._categorize_event("totp_disabled") == "security"

    def test_admin_category(self):
        svc = AuthService()
        assert svc._categorize_event("role_changed") == "admin"
        assert svc._categorize_event("super_admin_created") == "admin"

    def test_trading_category(self):
        svc = AuthService()
        assert svc._categorize_event("trade_executed") == "trading"

    def test_unknown_category(self):
        svc = AuthService()
        assert svc._categorize_event("unknown_event_xyz") == "system"
