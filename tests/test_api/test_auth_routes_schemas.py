"""Tests for src/api/routes/auth – schemas and endpoint schemas."""

from __future__ import annotations

from src.api.routes.auth import (
    ChangePasswordRequest,
    EmailVerifyRequest,
    LoginRequest,
    LoginResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    ResendVerificationRequest,
    TOTPVerifyRequest,
)


class TestRegisterRequest:
    def test_valid(self):
        r = RegisterRequest(
            username="testuser",
            email="test@example.com",
            password="Str0ng!P@ss123",
            accepted_terms=True,
            country_code="US",
        )
        assert r.username == "testuser"
        assert r.email == "test@example.com"

    def test_with_optional_fields(self):
        r = RegisterRequest(
            username="testuser2",
            email="test2@example.com",
            password="Str0ng!P@ss123",
            accepted_terms=True,
            first_name="John",
            last_name="Doe",
            country_code="US",
        )
        assert r.first_name == "John"


class TestLoginRequest:
    def test_valid_email(self):
        r = LoginRequest(
            email="test@example.com",
            password="password123",
        )
        assert r.email == "test@example.com"

    def test_with_username(self):
        r = LoginRequest(
            username="testuser",
            password="password123",
        )
        assert r.username == "testuser"

    def test_get_email_helper(self):
        r = LoginRequest(
            email="test@example.com",
            password="password123",
        )
        assert r.get_email() == "test@example.com"

    def test_get_email_from_username(self):
        r = LoginRequest(
            username="testuser",
            password="password123",
        )
        assert r.get_email() == "testuser"


class TestLoginResponse:
    def test_creation(self):
        r = LoginResponse(
            access_token="abc123",
            refresh_token="def456",
            token_type="bearer",
            expires_in=3600,
            user={"id": 1, "username": "test"},
        )
        assert r.access_token == "abc123"
        assert r.token_type == "bearer"


class TestRefreshRequest:
    def test_valid(self):
        r = RefreshRequest(refresh_token="tok123")
        assert r.refresh_token == "tok123"


class TestPasswordSchemas:
    def test_password_reset_request(self):
        r = PasswordResetRequest(email="test@example.com")
        assert r.email == "test@example.com"

    def test_password_reset_confirm(self):
        r = PasswordResetConfirm(
            token="reset_tok_123",
            new_password="NewStr0ng!Pass123",
        )
        assert r.token == "reset_tok_123"

    def test_change_password(self):
        r = ChangePasswordRequest(
            current_password="old_pass",
            new_password="NewStr0ng!Pass123",
        )
        assert r.current_password == "old_pass"


class TestTOTPSchemas:
    def test_verify_request(self):
        r = TOTPVerifyRequest(code="123456")
        assert r.code == "123456"

    def test_verify_email_request(self):
        r = EmailVerifyRequest(token="a" * 32)
        assert r.token == "a" * 32

    def test_resend_verification(self):
        r = ResendVerificationRequest(email="test@example.com")
        assert r.email == "test@example.com"
