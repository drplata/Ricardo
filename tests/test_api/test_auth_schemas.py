"""Tests for src/api/routes/auth – Schema validation classes."""

import pytest

from src.api.routes.auth import (
    ChangePasswordRequest,
    EmailVerifyRequest,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    ResendVerificationRequest,
    TOTPSetupResponse,
    TOTPVerifyRequest,
)

# ── RegisterRequest ──────────────────────────────────────────


class TestRegisterRequest:
    def test_valid_registration(self):
        r = RegisterRequest(
            username="testuser",
            email="test@example.com",
            password="SecurePass123!",
            country_code="US",
            jurisdiction="us",
            accepted_terms=True,
        )
        assert r.username == "testuser"
        assert r.country_code == "US"

    def test_country_code_uppercased(self):
        r = RegisterRequest(
            username="testuser",
            email="test@example.com",
            password="SecurePass123!",
            country_code="gb",
            jurisdiction="uk",
            accepted_terms=True,
        )
        assert r.country_code == "GB"

    def test_jurisdiction_lowercased(self):
        r = RegisterRequest(
            username="testuser",
            email="test@example.com",
            password="SecurePass123!",
            country_code="US",
            jurisdiction="US",
            accepted_terms=True,
        )
        assert r.jurisdiction == "us"

    def test_short_username_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            RegisterRequest(
                username="ab",
                email="test@example.com",
                password="SecurePass123!",
                country_code="US",
                jurisdiction="us",
                accepted_terms=True,
            )

    def test_short_password_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            RegisterRequest(
                username="testuser",
                email="test@example.com",
                password="short",
                country_code="US",
                jurisdiction="us",
                accepted_terms=True,
            )

    def test_invalid_email_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            RegisterRequest(
                username="testuser",
                email="not-an-email",
                password="SecurePass123!",
                country_code="US",
                jurisdiction="us",
                accepted_terms=True,
            )


# ── LoginRequest ─────────────────────────────────────────────


class TestLoginRequest:
    def test_login_with_email(self):
        r = LoginRequest(email="test@example.com", password="pass123")
        assert r.get_email() == "test@example.com"

    def test_login_with_username(self):
        r = LoginRequest(username="test@example.com", password="pass123")
        assert r.get_email() == "test@example.com"

    def test_login_prefers_email(self):
        r = LoginRequest(email="a@b.com", username="c@d.com", password="pass123")
        assert r.get_email() == "a@b.com"

    def test_totp_code_optional(self):
        r = LoginRequest(email="t@t.com", password="pass")
        assert r.totp_code is None


# ── Other schemas ────────────────────────────────────────────


class TestRefreshRequest:
    def test_creation(self):
        r = RefreshRequest(refresh_token="abc123")
        assert r.refresh_token == "abc123"


class TestPasswordResetRequest:
    def test_creation(self):
        r = PasswordResetRequest(email="test@example.com")
        assert r.email == "test@example.com"


class TestPasswordResetConfirm:
    def test_creation(self):
        r = PasswordResetConfirm(token="abc", new_password="LongSecurePass!")
        assert r.token == "abc"

    def test_short_password_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PasswordResetConfirm(token="abc", new_password="short")


class TestChangePasswordRequest:
    def test_creation(self):
        r = ChangePasswordRequest(
            current_password="old_password",
            new_password="NewLongPassword123!",
        )
        assert r.current_password == "old_password"


class TestTOTPSchemas:
    def test_setup_response(self):
        r = TOTPSetupResponse(
            secret="JBSWY3DPEHPK3PXP",
            provisioning_uri="otpauth://...",
            qr_code_base64=None,
            backup_codes=["code1", "code2"],
        )
        assert len(r.backup_codes) == 2

    def test_verify_request(self):
        r = TOTPVerifyRequest(code="123456")
        assert r.code == "123456"

    def test_verify_too_short(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            TOTPVerifyRequest(code="123")


class TestEmailSchemas:
    def test_verify_request(self):
        r = EmailVerifyRequest(token="a" * 32)
        assert len(r.token) == 32

    def test_verify_too_short(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            EmailVerifyRequest(token="short")

    def test_resend_request(self):
        r = ResendVerificationRequest(email="test@example.com")
        assert r.email == "test@example.com"
