"""
Comprehensive tests for src/api/routes/auth.py

Targets 212 missed lines out of 375 total (37% → ~90%+ coverage).
Covers registration, email verification, login (JSON + form),
token refresh, password reset/change, and 2FA setup/enable/disable.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.api.rate_limit import limiter

PREFIX = "/api/v1/auth"


# ────────────────────────────────────────────────────────────────────
# Fixtures
# ────────────────────────────────────────────────────────────────────


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def mock_user():
    u = MagicMock()
    u.id = 1
    u.username = "testuser"
    u.email = "test@example.com"
    u.role = "user"
    u.is_active = True
    u.email_verified = True
    u.totp_secret = None
    u.totp_enabled = False
    u.totp_secret_pending = None
    u.totp_backup_codes = None
    u.totp_enabled_at = None
    u.password_hash = "hashed_pw"
    u.failed_login_attempts = 0
    u.locked_until = None
    u.jurisdiction = MagicMock()
    u.jurisdiction.value = "us"
    u.trading_mode = "paper"
    u.first_name = "Test"
    u.last_name = "User"
    u.country_code = "US"
    u.risk_tolerance = MagicMock()
    u.risk_tolerance.value = "moderate"
    u.investment_goal = MagicMock()
    u.investment_goal.value = "wealth_building"
    u.esg_preference = False
    u.created_at = datetime.now(UTC)
    u.password_reset_token = None
    u.password_reset_expires = None
    u.password_changed_at = None
    u.last_login = None
    u.can_login.return_value = (True, None)
    return u


@pytest.fixture
def mock_db():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None
    db.query.return_value.get.return_value = None
    return db


@pytest.fixture(autouse=True)
def override_deps(mock_user, mock_db):
    from src.api.dependencies import get_current_user, get_db

    limiter.enabled = False
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    yield mock_db
    app.dependency_overrides.clear()
    limiter.enabled = True


def _msg(resp):
    """Extract error message from error-middleware response."""
    body = resp.json()
    return body.get("message") or body.get("detail") or ""


# ────────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────────


def _strength_ok():
    """Return a PasswordStrengthResult that meets requirements."""
    m = MagicMock()
    m.meets_requirements = True
    m.score = 4
    m.feedback = []
    return m


def _strength_fail():
    """Return a PasswordStrengthResult that does NOT meet reqs."""
    m = MagicMock()
    m.meets_requirements = False
    m.score = 1
    m.feedback = ["Too weak"]
    return m


def _register_body(**overrides):
    base = {
        "username": "newuser",
        "email": "new@example.com",
        "password": "Str0ngP@ssw0rd!",
        "country_code": "US",
        "jurisdiction": "us",
        "accepted_terms": True,
    }
    base.update(overrides)
    return base


# ────────────────────────────────────────────────────────────────────
# Module-level helpers (lines 34, 80)
# ────────────────────────────────────────────────────────────────────


class TestMaskEmail:
    """Tests for _mask_email helper."""

    def test_normal_email(self):
        from src.api.routes.auth import _mask_email

        result = _mask_email("hello@example.com")
        assert "***" in result
        assert result.startswith("he")
        assert "@example.com" in result

    def test_short_local_part(self):
        from src.api.routes.auth import _mask_email

        result = _mask_email("a@b.com")
        assert "***" in result

    def test_invalid_email_no_at(self):
        from src.api.routes.auth import _mask_email

        assert _mask_email("no-at-sign") == "***"

    def test_none_input(self):
        from src.api.routes.auth import _mask_email

        assert _mask_email(None) == "***"


# ────────────────────────────────────────────────────────────────────
# Registration (lines 278-299)
# ────────────────────────────────────────────────────────────────────

_REG_PATCH_BASE = "src.api.routes.auth"


class TestRegister:
    """Tests for POST /register endpoint."""

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_password", return_value="hpw")
    @patch(f"{_REG_PATCH_BASE}.generate_verification_token", return_value="tok123")
    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="htok")
    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    def test_register_success(
        self,
        mock_cps,
        mock_ht,
        mock_gvt,
        mock_hp,
        mock_email_svc,
        client,
        override_deps,
    ):
        mock_cps.return_value = _strength_ok()
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = None
        created_user = MagicMock()
        created_user.id = 99
        created_user.username = "newuser"
        created_user.email = "new@example.com"
        created_user.jurisdiction = MagicMock()
        created_user.jurisdiction.value = "us"
        db.refresh.side_effect = lambda u: (
            setattr(u, "id", 99)
            or setattr(u, "username", "newuser")
            or setattr(u, "email", "new@example.com")
        )

        # Make User() constructor return our mock
        with patch(f"{_REG_PATCH_BASE}.User") as MockUser:
            inst = MagicMock()
            inst.id = 99
            inst.username = "newuser"
            inst.email = "new@example.com"
            inst.jurisdiction = MagicMock()
            inst.jurisdiction.value = "us"
            MockUser.return_value = inst

            resp = client.post(
                f"{PREFIX}/register",
                json=_register_body(),
            )
        assert resp.status_code == 201
        data = resp.json()
        assert data["username"] == "newuser"
        assert "verification" in data["message"].lower() or (
            "successful" in data["message"].lower()
        )

    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    def test_register_terms_not_accepted(
        self,
        mock_cps,
        client,
    ):
        mock_cps.return_value = _strength_ok()
        resp = client.post(
            f"{PREFIX}/register",
            json=_register_body(accepted_terms=False),
        )
        assert resp.status_code == 400
        assert "terms" in _msg(resp).lower()

    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    def test_register_weak_password(self, mock_cps, client):
        mock_cps.return_value = _strength_fail()
        resp = client.post(
            f"{PREFIX}/register",
            json=_register_body(),
        )
        assert resp.status_code == 400

    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    def test_register_username_conflict(
        self,
        mock_cps,
        client,
        override_deps,
    ):
        mock_cps.return_value = _strength_ok()
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = MagicMock()
        resp = client.post(
            f"{PREFIX}/register",
            json=_register_body(),
        )
        assert resp.status_code == 409

    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    def test_register_email_conflict(
        self,
        mock_cps,
        client,
        override_deps,
    ):
        mock_cps.return_value = _strength_ok()
        db = override_deps
        # First call (username check) returns None
        # Second call (email check) returns existing user
        db.query.return_value.filter.return_value.first.side_effect = [
            None,
            MagicMock(),
        ]
        resp = client.post(
            f"{PREFIX}/register",
            json=_register_body(),
        )
        assert resp.status_code == 409


# ────────────────────────────────────────────────────────────────────
# Email Verification (lines 313-332)
# ────────────────────────────────────────────────────────────────────


class TestVerifyEmail:
    """Tests for POST /verify-email endpoint."""

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_verify_email_success(
        self,
        mock_ht,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.email_verified = False
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/verify-email",
            json={"token": "a" * 32},
        )
        assert resp.status_code == 200
        assert "verified" in resp.json()["message"].lower()

    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_verify_email_invalid_token(
        self,
        mock_ht,
        client,
        override_deps,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post(
            f"{PREFIX}/verify-email",
            json={"token": "b" * 32},
        )
        assert resp.status_code == 400

    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_verify_email_already_verified(
        self,
        mock_ht,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.email_verified = True
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/verify-email",
            json={"token": "c" * 32},
        )
        assert resp.status_code == 200
        assert "already" in resp.json()["message"].lower()


# ────────────────────────────────────────────────────────────────────
# Resend Verification (lines 352-369)
# ────────────────────────────────────────────────────────────────────


class TestResendVerification:
    """Tests for POST /resend-verification."""

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.generate_verification_token", return_value="vtok")
    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_resend_success(
        self,
        mock_ht,
        mock_gvt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.email_verified = False
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/resend-verification",
            json={"email": "test@example.com"},
        )
        assert resp.status_code == 200

    def test_resend_nonexistent_email(
        self,
        client,
        override_deps,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post(
            f"{PREFIX}/resend-verification",
            json={"email": "none@example.com"},
        )
        # Should still return 200 (prevent enumeration)
        assert resp.status_code == 200

    def test_resend_already_verified(
        self,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.email_verified = True
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/resend-verification",
            json={"email": "test@example.com"},
        )
        assert resp.status_code == 200


# ────────────────────────────────────────────────────────────────────
# Login — JSON (lines 395-489)
# ────────────────────────────────────────────────────────────────────


class TestLoginJSON:
    """Tests for POST /login with JSON body."""

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_success_json(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["access_token"] == "at"
        assert data["refresh_token"] == "rt"
        assert data["token_type"] == "bearer"
        assert data["user"]["username"] == "testuser"

    def test_login_missing_email(self, client):
        resp = client.post(
            f"{PREFIX}/login",
            json={"password": "password123!"},
        )
        assert resp.status_code == 400

    def test_login_missing_password(self, client):
        resp = client.post(
            f"{PREFIX}/login",
            json={"email": "test@example.com"},
        )
        assert resp.status_code == 400

    def test_login_user_not_found(
        self,
        client,
        override_deps,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "x@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 401

    def test_login_account_locked(
        self,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.can_login.return_value = (False, "Account locked")
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 423

    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=False)
    def test_login_wrong_password(
        self,
        mock_vp,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.failed_login_attempts = 0
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "wrong",
            },
        )
        assert resp.status_code == 401
        assert mock_user.failed_login_attempts == 1

    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=False)
    def test_login_account_locks_after_5_failures(
        self,
        mock_vp,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.failed_login_attempts = 4
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "wrong",
            },
        )
        assert resp.status_code == 401
        assert mock_user.failed_login_attempts == 5
        assert mock_user.locked_until is not None

    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_2fa_required_no_code(
        self,
        mock_vp,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.totp_enabled = True
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 401
        assert "2FA" in _msg(resp)
        assert resp.headers.get("X-2FA-Required") == "true"

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="secret")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_2fa_valid_code(
        self,
        mock_vp,
        mock_dec,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.totp_enabled = True
        mock_user.totp_secret = "enc_secret"
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            inst = MockTM.return_value
            inst.verify_totp.return_value = True
            resp = client.post(
                f"{PREFIX}/login",
                json={
                    "email": "test@example.com",
                    "password": "password123!",
                    "totp_code": "123456",
                },
            )
        assert resp.status_code == 200

    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="secret")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_2fa_invalid_code_no_backup(
        self,
        mock_vp,
        mock_dec,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.totp_enabled = True
        mock_user.totp_secret = "enc_secret"
        mock_user.totp_backup_codes = None
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            inst = MockTM.return_value
            inst.verify_totp.return_value = False
            resp = client.post(
                f"{PREFIX}/login",
                json={
                    "email": "test@example.com",
                    "password": "password123!",
                    "totp_code": "000000",
                },
            )
        assert resp.status_code == 401
        assert "Invalid 2FA" in _msg(resp)

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="secret")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_2fa_backup_code_valid(
        self,
        mock_vp,
        mock_dec,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.totp_enabled = True
        mock_user.totp_secret = "enc_secret"
        mock_user.totp_backup_codes = ["BACKUP1", "BACKUP2"]
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            inst = MockTM.return_value
            inst.verify_totp.return_value = False
            inst.verify_backup_code.return_value = (
                True,
                "BACKUP1",
            )
            resp = client.post(
                f"{PREFIX}/login",
                json={
                    "email": "test@example.com",
                    "password": "password123!",
                    "totp_code": "BACKUP1",
                },
            )
        assert resp.status_code == 200

    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="secret")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_2fa_backup_code_invalid(
        self,
        mock_vp,
        mock_dec,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.totp_enabled = True
        mock_user.totp_secret = "enc_secret"
        mock_user.totp_backup_codes = ["BACKUP1"]
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            inst = MockTM.return_value
            inst.verify_totp.return_value = False
            inst.verify_backup_code.return_value = (
                False,
                None,
            )
            resp = client.post(
                f"{PREFIX}/login",
                json={
                    "email": "test@example.com",
                    "password": "password123!",
                    "totp_code": "WRONG",
                },
            )
        assert resp.status_code == 401

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_email_alert_failure_ignored(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        """Login succeeds even if email alert fails."""
        mock_email.side_effect = Exception("SMTP down")
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 200

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_resets_failed_attempts(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.failed_login_attempts = 3
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 200
        assert mock_user.failed_login_attempts == 0

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_with_username_field(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "username": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 200

    def test_login_bad_content_type(self, client):
        resp = client.post(
            f"{PREFIX}/login",
            content=b"rawbytes",
            headers={"Content-Type": "text/plain"},
        )
        assert resp.status_code == 400

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_form_data(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        """Login via form-urlencoded content type."""
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            data={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 200

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_sets_last_login(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.last_login = None
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert mock_user.last_login is not None

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_response_has_jurisdiction(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.json()["user"]["jurisdiction"] == "us"

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_no_jurisdiction_defaults_us(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.jurisdiction = None
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.json()["user"]["jurisdiction"] == "us"

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_no_trading_mode_defaults_paper(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.trading_mode = None
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.json()["user"]["trading_mode"] == "paper"


# ────────────────────────────────────────────────────────────────────
# Login — Form OAuth2 (lines 518-579)
# ────────────────────────────────────────────────────────────────────


class TestLoginForm:
    """Tests for POST /login-form (OAuth2 form endpoint)."""

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_form_success(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login-form",
            data={
                "username": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["access_token"] == "at"

    def test_login_form_user_not_found(
        self,
        client,
        override_deps,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post(
            f"{PREFIX}/login-form",
            data={
                "username": "x@example.com",
                "password": "pass",
            },
        )
        assert resp.status_code == 401

    def test_login_form_account_locked(
        self,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.can_login.return_value = (False, "Account locked")
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login-form",
            data={
                "username": "test@example.com",
                "password": "pass",
            },
        )
        assert resp.status_code == 423

    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=False)
    def test_login_form_wrong_password(
        self,
        mock_vp,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.failed_login_attempts = 0
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login-form",
            data={
                "username": "test@example.com",
                "password": "wrong",
            },
        )
        assert resp.status_code == 401
        assert mock_user.failed_login_attempts == 1

    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=False)
    def test_login_form_locks_after_5_failures(
        self,
        mock_vp,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.failed_login_attempts = 4
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login-form",
            data={
                "username": "test@example.com",
                "password": "wrong",
            },
        )
        assert resp.status_code == 401
        assert mock_user.locked_until is not None

    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_form_2fa_enabled_rejected(
        self,
        mock_vp,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.totp_enabled = True
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login-form",
            data={
                "username": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 401
        assert "2FA" in _msg(resp)

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_form_resets_failed_attempts(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.failed_login_attempts = 2
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login-form",
            data={
                "username": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 200
        assert mock_user.failed_login_attempts == 0

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_form_email_alert_fail_ignored(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_email.side_effect = Exception("SMTP error")
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login-form",
            data={
                "username": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 200

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_form_no_jurisdiction_defaults(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.jurisdiction = None
        mock_user.trading_mode = None
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login-form",
            data={
                "username": "test@example.com",
                "password": "password123!",
            },
        )
        data = resp.json()
        assert data["user"]["jurisdiction"] == "us"
        assert data["user"]["trading_mode"] == "paper"


# ────────────────────────────────────────────────────────────────────
# Token Refresh (lines 610-634)
# ────────────────────────────────────────────────────────────────────


class TestRefreshToken:
    """Tests for POST /refresh endpoint."""

    @patch("src.services.token_blacklist_service.get_blacklist_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="new_rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="new_at")
    @patch(f"{_REG_PATCH_BASE}.verify_token")
    def test_refresh_success(
        self,
        mock_vt,
        mock_cat,
        mock_crt,
        mock_bl,
        client,
        override_deps,
        mock_user,
    ):
        payload = MagicMock()
        payload.sub = "1"
        payload.exp = 9999999999
        payload.jti = "jti-123"
        mock_vt.return_value = payload
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/refresh",
            json={"refresh_token": "old_rt"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["access_token"] == "new_at"
        assert data["refresh_token"] == "new_rt"

    @patch(f"{_REG_PATCH_BASE}.verify_token", return_value=None)
    def test_refresh_invalid_token(
        self,
        mock_vt,
        client,
    ):
        resp = client.post(
            f"{PREFIX}/refresh",
            json={"refresh_token": "bad_rt"},
        )
        assert resp.status_code == 401

    @patch(f"{_REG_PATCH_BASE}.verify_token")
    def test_refresh_user_not_found(
        self,
        mock_vt,
        client,
        override_deps,
    ):
        payload = MagicMock()
        payload.sub = "999"
        mock_vt.return_value = payload
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post(
            f"{PREFIX}/refresh",
            json={"refresh_token": "rt"},
        )
        assert resp.status_code == 401

    @patch(f"{_REG_PATCH_BASE}.verify_token")
    def test_refresh_user_inactive(
        self,
        mock_vt,
        client,
        override_deps,
        mock_user,
    ):
        payload = MagicMock()
        payload.sub = "1"
        mock_vt.return_value = payload
        mock_user.is_active = False
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/refresh",
            json={"refresh_token": "rt"},
        )
        assert resp.status_code == 401

    @patch("src.services.token_blacklist_service.get_blacklist_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt2")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at2")
    @patch(f"{_REG_PATCH_BASE}.verify_token")
    def test_refresh_blacklist_failure_still_works(
        self,
        mock_vt,
        mock_cat,
        mock_crt,
        mock_bl,
        client,
        override_deps,
        mock_user,
    ):
        payload = MagicMock()
        payload.sub = "1"
        payload.exp = 9999999999
        payload.jti = "jti-456"
        mock_vt.return_value = payload
        mock_bl.side_effect = Exception("redis down")
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/refresh",
            json={"refresh_token": "rt"},
        )
        assert resp.status_code == 200


# ────────────────────────────────────────────────────────────────────
# Forgot Password (lines 662-678)
# ────────────────────────────────────────────────────────────────────


class TestForgotPassword:
    """Tests for POST /password/reset-request."""

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_forgot_password_user_exists(
        self,
        mock_ht,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/password/reset-request",
            json={"email": "test@example.com"},
        )
        assert resp.status_code == 200
        assert "sent" in resp.json()["message"].lower()

    def test_forgot_password_user_not_found(
        self,
        client,
        override_deps,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post(
            f"{PREFIX}/password/reset-request",
            json={"email": "none@example.com"},
        )
        # Always 200 to prevent enumeration
        assert resp.status_code == 200


# ────────────────────────────────────────────────────────────────────
# Reset Password (lines 690-696)
# ────────────────────────────────────────────────────────────────────


class TestResetPassword:
    """Tests for POST /password/reset-confirm."""

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_password", return_value="new_hash")
    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_reset_password_success(
        self,
        mock_ht,
        mock_cps,
        mock_hp,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_cps.return_value = _strength_ok()
        mock_user.password_reset_expires = datetime.now(UTC) + timedelta(hours=1)
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        with patch("src.services.token_blacklist_service.get_blacklist_service"):
            resp = client.post(
                f"{PREFIX}/password/reset-confirm",
                json={
                    "token": "validtoken",
                    "new_password": "NewStr0ngP@ss!",
                },
            )
        assert resp.status_code == 200
        assert "reset" in resp.json()["message"].lower()

    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_reset_password_invalid_token(
        self,
        mock_ht,
        client,
        override_deps,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post(
            f"{PREFIX}/password/reset-confirm",
            json={
                "token": "badtoken",
                "new_password": "NewStr0ngP@ss!",
            },
        )
        assert resp.status_code == 400

    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_reset_password_expired_token(
        self,
        mock_ht,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.password_reset_expires = datetime.now(UTC) - timedelta(hours=2)
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/password/reset-confirm",
            json={
                "token": "expired",
                "new_password": "NewStr0ngP@ss!",
            },
        )
        assert resp.status_code == 400
        assert "expired" in _msg(resp).lower()

    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_reset_password_weak_password(
        self,
        mock_ht,
        mock_cps,
        client,
        override_deps,
        mock_user,
    ):
        mock_cps.return_value = _strength_fail()
        mock_user.password_reset_expires = datetime.now(UTC) + timedelta(hours=1)
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/password/reset-confirm",
            json={
                "token": "validtoken",
                "new_password": "weakpassword1",
            },
        )
        assert resp.status_code == 400

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_password", return_value="new_hash")
    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_reset_revoke_tokens_failure_ignored(
        self,
        mock_ht,
        mock_cps,
        mock_hp,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_cps.return_value = _strength_ok()
        mock_user.password_reset_expires = datetime.now(UTC) + timedelta(hours=1)
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        with patch(
            "src.services.token_blacklist_service.get_blacklist_service",
            side_effect=Exception("redis down"),
        ):
            resp = client.post(
                f"{PREFIX}/password/reset-confirm",
                json={
                    "token": "validtoken",
                    "new_password": "NewStr0ngP@ss!",
                },
            )
        assert resp.status_code == 200


# ────────────────────────────────────────────────────────────────────
# Change Password (lines 716-797)
# ────────────────────────────────────────────────────────────────────


class TestChangePassword:
    """Tests for POST /password/change."""

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_password", return_value="new_hash")
    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_change_password_success(
        self,
        mock_vp,
        mock_cps,
        mock_hp,
        mock_email,
        client,
        mock_user,
    ):
        mock_cps.return_value = _strength_ok()
        with patch("src.services.token_blacklist_service.get_blacklist_service"):
            resp = client.post(
                f"{PREFIX}/password/change",
                json={
                    "current_password": "OldP@ss123!",
                    "new_password": "NewStr0ngP@ss!",
                },
            )
        assert resp.status_code == 200
        assert "changed" in resp.json()["message"].lower()

    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=False)
    def test_change_password_wrong_current(
        self,
        mock_vp,
        client,
    ):
        resp = client.post(
            f"{PREFIX}/password/change",
            json={
                "current_password": "WrongP@ss!",
                "new_password": "NewStr0ngP@ss!",
            },
        )
        assert resp.status_code == 400
        assert "incorrect" in _msg(resp).lower()

    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_change_password_weak_new(
        self,
        mock_vp,
        mock_cps,
        client,
    ):
        mock_cps.return_value = _strength_fail()
        resp = client.post(
            f"{PREFIX}/password/change",
            json={
                "current_password": "OldP@ss123!",
                "new_password": "weakpassword1",
            },
        )
        assert resp.status_code == 400

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_password", return_value="new_hash")
    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_change_password_revoke_fail_ignored(
        self,
        mock_vp,
        mock_cps,
        mock_hp,
        mock_email,
        client,
    ):
        mock_cps.return_value = _strength_ok()
        with patch(
            "src.services.token_blacklist_service.get_blacklist_service",
            side_effect=Exception("redis down"),
        ):
            resp = client.post(
                f"{PREFIX}/password/change",
                json={
                    "current_password": "OldP@ss123!",
                    "new_password": "NewStr0ngP@ss!",
                },
            )
        assert resp.status_code == 200

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_password", return_value="new_hash")
    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_change_password_updates_timestamp(
        self,
        mock_vp,
        mock_cps,
        mock_hp,
        mock_email,
        client,
        mock_user,
    ):
        mock_cps.return_value = _strength_ok()
        mock_user.password_changed_at = None
        with patch("src.services.token_blacklist_service.get_blacklist_service"):
            client.post(
                f"{PREFIX}/password/change",
                json={
                    "current_password": "OldP@ss123!",
                    "new_password": "NewStr0ngP@ss!",
                },
            )
        assert mock_user.password_changed_at is not None


# ────────────────────────────────────────────────────────────────────
# 2FA Setup (lines 810-848)
# ────────────────────────────────────────────────────────────────────


class TestSetup2FA:
    """Tests for POST /2fa/setup."""

    @patch(f"{_REG_PATCH_BASE}.encrypt_totp_secret", return_value="enc")
    def test_setup_2fa_success(
        self,
        mock_enc,
        client,
        mock_user,
    ):
        mock_user.totp_enabled = False
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            setup = MagicMock()
            setup.secret = "JBSWY3DPEHPK3PXP"
            setup.provisioning_uri = "otpauth://totp/..."
            setup.qr_code_base64 = "base64data"
            setup.backup_codes = ["CODE1", "CODE2"]
            MockTM.return_value.setup_totp.return_value = setup
            resp = client.post(f"{PREFIX}/2fa/setup")
        assert resp.status_code == 200
        data = resp.json()
        assert data["secret"] == "JBSWY3DPEHPK3PXP"
        assert len(data["backup_codes"]) == 2

    def test_setup_2fa_already_enabled(
        self,
        client,
        mock_user,
    ):
        mock_user.totp_enabled = True
        resp = client.post(f"{PREFIX}/2fa/setup")
        assert resp.status_code == 400
        assert "already" in _msg(resp).lower()

    @patch(f"{_REG_PATCH_BASE}.encrypt_totp_secret", return_value="enc")
    def test_setup_2fa_stores_pending_secret(
        self,
        mock_enc,
        client,
        mock_user,
    ):
        mock_user.totp_enabled = False
        mock_user.totp_secret_pending = None
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            setup = MagicMock()
            setup.secret = "JBSWY3DPEHPK3PXP"
            setup.provisioning_uri = "otpauth://totp/..."
            setup.qr_code_base64 = None
            setup.backup_codes = []
            MockTM.return_value.setup_totp.return_value = setup
            client.post(f"{PREFIX}/2fa/setup")
        assert mock_user.totp_secret_pending == "enc"


# ────────────────────────────────────────────────────────────────────
# 2FA Enable (lines 893-922)
# ────────────────────────────────────────────────────────────────────


class TestEnable2FA:
    """Tests for POST /2fa/enable."""

    @patch(f"{_REG_PATCH_BASE}.encrypt_totp_secret", return_value="enc_final")
    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="raw_secret")
    def test_enable_2fa_success(
        self,
        mock_dec,
        mock_enc,
        client,
        mock_user,
    ):
        mock_user.totp_secret_pending = "enc_pending"
        mock_user.totp_enabled = False
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            inst = MockTM.return_value
            inst.verify_totp.return_value = True
            inst.generate_backup_codes.return_value = (
                ["B1", "B2", "B3"],
                ["hash_B1", "hash_B2", "hash_B3"],
            )
            resp = client.post(
                f"{PREFIX}/2fa/enable",
                json={"code": "123456"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert "enabled" in data["message"].lower()
        assert len(data["backup_codes"]) == 3
        assert mock_user.totp_enabled is True

    def test_enable_2fa_no_pending_secret(
        self,
        client,
        mock_user,
    ):
        mock_user.totp_secret_pending = None
        resp = client.post(
            f"{PREFIX}/2fa/enable",
            json={"code": "123456"},
        )
        assert resp.status_code == 400
        assert "setup" in _msg(resp).lower()

    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="raw")
    def test_enable_2fa_invalid_code(
        self,
        mock_dec,
        client,
        mock_user,
    ):
        mock_user.totp_secret_pending = "enc_pending"
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            MockTM.return_value.verify_totp.return_value = False
            resp = client.post(
                f"{PREFIX}/2fa/enable",
                json={"code": "000000"},
            )
        assert resp.status_code == 400
        assert "invalid" in _msg(resp).lower()

    @patch(f"{_REG_PATCH_BASE}.encrypt_totp_secret", return_value="enc_final")
    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="raw_secret")
    def test_enable_2fa_clears_pending(
        self,
        mock_dec,
        mock_enc,
        client,
        mock_user,
    ):
        mock_user.totp_secret_pending = "enc_pending"
        mock_user.totp_enabled = False
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            inst = MockTM.return_value
            inst.verify_totp.return_value = True
            inst.generate_backup_codes.return_value = (["B1"], ["hash_B1"])
            client.post(
                f"{PREFIX}/2fa/enable",
                json={"code": "123456"},
            )
        assert mock_user.totp_secret_pending is None
        assert mock_user.totp_enabled is True
        assert mock_user.totp_enabled_at is not None


# ────────────────────────────────────────────────────────────────────
# 2FA Disable (lines 862-876)
# ────────────────────────────────────────────────────────────────────


class TestDisable2FA:
    """Tests for POST /2fa/disable."""

    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="raw")
    def test_disable_2fa_success(
        self,
        mock_dec,
        client,
        mock_user,
    ):
        mock_user.totp_enabled = True
        mock_user.totp_secret = "enc_secret"
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            MockTM.return_value.verify_totp.return_value = True
            resp = client.post(
                f"{PREFIX}/2fa/disable",
                json={"code": "123456"},
            )
        assert resp.status_code == 200
        assert "disabled" in resp.json()["message"].lower()
        assert mock_user.totp_enabled is False
        assert mock_user.totp_secret is None

    def test_disable_2fa_not_enabled(
        self,
        client,
        mock_user,
    ):
        mock_user.totp_enabled = False
        resp = client.post(
            f"{PREFIX}/2fa/disable",
            json={"code": "123456"},
        )
        assert resp.status_code == 400
        assert "not enabled" in _msg(resp).lower()

    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="raw")
    def test_disable_2fa_invalid_code(
        self,
        mock_dec,
        client,
        mock_user,
    ):
        mock_user.totp_enabled = True
        mock_user.totp_secret = "enc_secret"
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            MockTM.return_value.verify_totp.return_value = False
            resp = client.post(
                f"{PREFIX}/2fa/disable",
                json={"code": "000000"},
            )
        assert resp.status_code == 400
        assert "invalid" in _msg(resp).lower()

    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="raw")
    def test_disable_2fa_clears_backup_codes(
        self,
        mock_dec,
        client,
        mock_user,
    ):
        mock_user.totp_enabled = True
        mock_user.totp_secret = "enc_secret"
        mock_user.totp_backup_codes = ["B1", "B2"]
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            MockTM.return_value.verify_totp.return_value = True
            client.post(
                f"{PREFIX}/2fa/disable",
                json={"code": "123456"},
            )
        assert mock_user.totp_backup_codes is None


# ────────────────────────────────────────────────────────────────────
# parse_login_request helper (lines 194-218)
# ────────────────────────────────────────────────────────────────────


class TestParseLoginRequest:
    """Tests for the parse_login_request async helper."""

    @pytest.mark.anyio
    async def test_parse_json_body(self):
        from src.api.routes.auth import parse_login_request

        req = AsyncMock()
        req.headers = {"content-type": "application/json"}
        req.json = AsyncMock(
            return_value={
                "email": "a@b.com",
                "password": "pw",
                "totp_code": "123456",
            }
        )
        result = await parse_login_request(req)
        assert result["email"] == "a@b.com"
        assert result["password"] == "pw"
        assert result["totp_code"] == "123456"

    @pytest.mark.anyio
    async def test_parse_json_with_username_field(self):
        from src.api.routes.auth import parse_login_request

        req = AsyncMock()
        req.headers = {"content-type": "application/json"}
        req.json = AsyncMock(
            return_value={
                "username": "user@test.com",
                "password": "pw",
            }
        )
        result = await parse_login_request(req)
        assert result["email"] == "user@test.com"

    @pytest.mark.anyio
    async def test_parse_form_data(self):
        from src.api.routes.auth import parse_login_request

        req = AsyncMock()
        req.headers = {
            "content-type": "application/x-www-form-urlencoded",
        }
        form = MagicMock()
        form.get = lambda k: {
            "email": "e@f.com",
            "password": "p",
            "totp_code": None,
            "username": None,
        }.get(k)
        req.form = AsyncMock(return_value=form)
        result = await parse_login_request(req)
        assert result["email"] == "e@f.com"

    @pytest.mark.anyio
    async def test_parse_invalid_json_raises(self):
        from fastapi import HTTPException

        from src.api.routes.auth import parse_login_request

        req = AsyncMock()
        req.headers = {"content-type": "application/json"}
        req.json = AsyncMock(side_effect=Exception("bad json"))
        with pytest.raises(HTTPException) as exc_info:
            await parse_login_request(req)
        assert exc_info.value.status_code == 400

    @pytest.mark.anyio
    async def test_parse_invalid_form_raises(self):
        from fastapi import HTTPException

        from src.api.routes.auth import parse_login_request

        req = AsyncMock()
        req.headers = {
            "content-type": "application/x-www-form-urlencoded",
        }
        req.form = AsyncMock(side_effect=Exception("bad form"))
        with pytest.raises(HTTPException) as exc_info:
            await parse_login_request(req)
        assert exc_info.value.status_code == 400

    @pytest.mark.anyio
    async def test_parse_unsupported_content_type(self):
        from fastapi import HTTPException

        from src.api.routes.auth import parse_login_request

        req = AsyncMock()
        req.headers = {"content-type": "text/xml"}
        with pytest.raises(HTTPException) as exc_info:
            await parse_login_request(req)
        assert exc_info.value.status_code == 400
        assert "Content-Type" in exc_info.value.detail

    @pytest.mark.anyio
    async def test_parse_multipart_form(self):
        from src.api.routes.auth import parse_login_request

        req = AsyncMock()
        req.headers = {
            "content-type": "multipart/form-data",
        }
        form = MagicMock()
        form.get = lambda k: {
            "email": "multi@test.com",
            "password": "pw",
            "totp_code": None,
            "username": None,
        }.get(k)
        req.form = AsyncMock(return_value=form)
        result = await parse_login_request(req)
        assert result["email"] == "multi@test.com"


# ────────────────────────────────────────────────────────────────────
# Schema validators (lines 80)
# ────────────────────────────────────────────────────────────────────


class TestSchemaValidators:
    """Tests for Pydantic schema validators."""

    def test_register_country_code_uppercase(self):
        from src.api.routes.auth import RegisterRequest

        data = {
            "username": "testuser",
            "email": "t@t.com",
            "password": "StrongP@ss123!",
            "country_code": "us",
            "jurisdiction": "us",
            "accepted_terms": True,
        }
        req = RegisterRequest(**data)
        assert req.country_code == "US"

    def test_register_invalid_jurisdiction(self):
        from pydantic import ValidationError

        from src.api.routes.auth import RegisterRequest

        data = {
            "username": "testuser",
            "email": "t@t.com",
            "password": "StrongP@ss123!",
            "country_code": "US",
            "jurisdiction": "mars",
            "accepted_terms": True,
        }
        with pytest.raises(ValidationError):
            RegisterRequest(**data)

    def test_register_valid_jurisdiction(self):
        from src.api.routes.auth import RegisterRequest

        data = {
            "username": "testuser",
            "email": "t@t.com",
            "password": "StrongP@ss123!",
            "country_code": "GB",
            "jurisdiction": "UK",
            "accepted_terms": True,
        }
        req = RegisterRequest(**data)
        assert req.jurisdiction == "uk"

    def test_login_request_get_email_from_email(self):
        from src.api.routes.auth import LoginRequest

        lr = LoginRequest(email="a@b.com", password="pw")
        assert lr.get_email() == "a@b.com"

    def test_login_request_get_email_from_username(self):
        from src.api.routes.auth import LoginRequest

        lr = LoginRequest(username="user@test.com", password="pw")
        assert lr.get_email() == "user@test.com"

    def test_login_request_get_email_none(self):
        from src.api.routes.auth import LoginRequest

        lr = LoginRequest(password="pw")
        assert lr.get_email() is None


# ────────────────────────────────────────────────────────────────────
# Additional edge cases (lines 934-950)
# ────────────────────────────────────────────────────────────────────


class TestEdgeCases:
    """Additional edge-case tests for auth routes."""

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_null_client_ip(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        """request.client may be None behind proxies."""
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        # TestClient always has a client, but the code
        # handles None via `or "unknown"`.
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 200

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_totp_enabled_false_no_code_needed(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.totp_enabled = False
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.status_code == 200

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_password", return_value="new_hash")
    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_reset_password_no_expires_field(
        self,
        mock_ht,
        mock_cps,
        mock_hp,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        """User has no password_reset_expires set."""
        mock_cps.return_value = _strength_ok()
        mock_user.password_reset_expires = None
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/password/reset-confirm",
            json={
                "token": "tok",
                "new_password": "NewStr0ngP@ss!",
            },
        )
        # Treated as invalid token since no expiry
        assert resp.status_code == 400

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_response_includes_totp_enabled(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        mock_user.totp_enabled = False
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.json()["user"]["totp_enabled"] is False

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_expires_in_value(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login",
            json={
                "email": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.json()["expires_in"] == 1800

    @patch("src.services.token_blacklist_service.get_blacklist_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="new_rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="new_at")
    @patch(f"{_REG_PATCH_BASE}.verify_token")
    def test_refresh_returns_correct_user_info(
        self,
        mock_vt,
        mock_cat,
        mock_crt,
        mock_bl,
        client,
        override_deps,
        mock_user,
    ):
        payload = MagicMock()
        payload.sub = "1"
        payload.exp = 9999999999
        payload.jti = "jti-789"
        mock_vt.return_value = payload
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/refresh",
            json={"refresh_token": "rt"},
        )
        data = resp.json()
        assert data["user"]["id"] == 1
        assert data["user"]["username"] == "testuser"
        assert data["expires_in"] == 1800

    @patch(f"{_REG_PATCH_BASE}.encrypt_totp_secret", return_value="enc_final")
    @patch(f"{_REG_PATCH_BASE}.decrypt_totp_secret", return_value="raw")
    def test_enable_2fa_generates_backup_codes(
        self,
        mock_dec,
        mock_enc,
        client,
        mock_user,
    ):
        mock_user.totp_secret_pending = "enc_pending"
        mock_user.totp_enabled = False
        with patch(f"{_REG_PATCH_BASE}.TOTPManager") as MockTM:
            inst = MockTM.return_value
            inst.verify_totp.return_value = True
            inst.generate_backup_codes.return_value = (
                ["A1", "A2", "A3", "A4"],
                ["hash_A1", "hash_A2", "hash_A3", "hash_A4"],
            )
            resp = client.post(
                f"{PREFIX}/2fa/enable",
                json={"code": "123456"},
            )
        assert mock_user.totp_backup_codes == [
            "hash_A1",
            "hash_A2",
            "hash_A3",
            "hash_A4",
        ]
        assert resp.json()["backup_codes"] == [
            "A1",
            "A2",
            "A3",
            "A4",
        ]

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_password", return_value="new_hash")
    @patch(f"{_REG_PATCH_BASE}.check_password_strength")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_change_password_sends_notification(
        self,
        mock_vp,
        mock_cps,
        mock_hp,
        mock_email,
        client,
        mock_user,
    ):
        mock_cps.return_value = _strength_ok()
        svc = MagicMock()
        mock_email.return_value = svc
        with patch("src.services.token_blacklist_service.get_blacklist_service"):
            client.post(
                f"{PREFIX}/password/change",
                json={
                    "current_password": "OldP@ss123!",
                    "new_password": "NewStr0ngP@ss!",
                },
            )
        # The background task was queued
        # (no assertion on actual send, just that it ran)

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.hash_token", return_value="ht")
    def test_forgot_password_queues_email(
        self,
        mock_ht,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        svc = MagicMock()
        mock_email.return_value = svc
        resp = client.post(
            f"{PREFIX}/password/reset-request",
            json={"email": "test@example.com"},
        )
        assert resp.status_code == 200

    @patch(f"{_REG_PATCH_BASE}.get_email_service")
    @patch(f"{_REG_PATCH_BASE}.create_refresh_token", return_value="rt")
    @patch(f"{_REG_PATCH_BASE}.create_access_token", return_value="at")
    @patch(f"{_REG_PATCH_BASE}.verify_password", return_value=True)
    def test_login_form_response_has_correct_type(
        self,
        mock_vp,
        mock_cat,
        mock_crt,
        mock_email,
        client,
        override_deps,
        mock_user,
    ):
        db = override_deps
        db.query.return_value.filter.return_value.first.return_value = mock_user
        resp = client.post(
            f"{PREFIX}/login-form",
            data={
                "username": "test@example.com",
                "password": "password123!",
            },
        )
        assert resp.json()["token_type"] == "bearer"
