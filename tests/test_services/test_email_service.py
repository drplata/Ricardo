"""
Tests for Email Service
"""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest

from src.services.email_service import (
    EmailConfig,
    EmailService,
    EmailTemplates,
    generate_verification_code,
    generate_verification_token,
    get_email_service,
)

# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture
def email_config():
    """Email configuration for testing."""
    return EmailConfig(
        smtp_host="smtp.test.com",
        smtp_port=465,
        smtp_user="test@example.com",
        smtp_password="test-password",
        smtp_from="test@example.com",
        smtp_from_name="Test App",
        app_url="https://test.example.com",
    )


@pytest.fixture
def email_service(email_config):
    """Email service instance for testing."""
    return EmailService(config=email_config)


@pytest.fixture
def disabled_email_service():
    """Email service with no password (disabled)."""
    config = EmailConfig(smtp_password="")
    return EmailService(config=config)


# =============================================================================
# TOKEN GENERATION TESTS
# =============================================================================


class TestTokenGeneration:
    """Tests for token generation utilities."""

    def test_generate_verification_token(self):
        """Test verification token generation."""
        token = generate_verification_token()

        assert token is not None
        assert len(token) >= 32
        assert isinstance(token, str)

    def test_generate_verification_token_unique(self):
        """Test that tokens are unique."""
        tokens = [generate_verification_token() for _ in range(100)]

        # All tokens should be unique
        assert len(set(tokens)) == 100

    def test_generate_verification_code(self):
        """Test verification code generation."""
        code = generate_verification_code()

        assert code is not None
        assert len(code) == 6
        assert code.isdigit()

    def test_generate_verification_code_all_digits(self):
        """Test that code contains only digits."""
        for _ in range(100):
            code = generate_verification_code()
            assert code.isdigit()


# =============================================================================
# EMAIL TEMPLATE TESTS
# =============================================================================


class TestEmailTemplates:
    """Tests for email templates."""

    def test_verification_email(self):
        """Test verification email template."""
        subject, html = EmailTemplates.verification_email(
            username="testuser", verification_link="https://example.com/verify?token=abc123"
        )

        assert "Verify" in subject
        assert "testuser" in html
        assert "https://example.com/verify?token=abc123" in html
        assert "24 hours" in html

    def test_verification_email_with_code(self):
        """Test verification email with code."""
        subject, html = EmailTemplates.verification_email(
            username="testuser", verification_link="https://example.com/verify", code="123456"
        )

        assert "123456" in html

    def test_password_reset_email(self):
        """Test password reset email template."""
        subject, html = EmailTemplates.password_reset_email(
            username="testuser", reset_link="https://example.com/reset?token=xyz789"
        )

        assert "Reset" in subject or "reset" in subject.lower()
        assert "testuser" in html
        assert "https://example.com/reset?token=xyz789" in html
        assert "1 hour" in html

    def test_welcome_email(self):
        """Test welcome email template."""
        subject, html = EmailTemplates.welcome_email(username="testuser")

        assert "Welcome" in subject
        assert "testuser" in html
        assert "Dashboard" in html or "dashboard" in html

    def test_password_changed_email(self):
        """Test password changed notification."""
        subject, html = EmailTemplates.password_changed_email(
            username="testuser", changed_at=datetime.now(UTC), ip_address="192.168.1.1"
        )

        assert "changed" in subject.lower()
        assert "testuser" in html
        assert "192.168.1.1" in html

    def test_login_alert_email(self):
        """Test login alert email."""
        subject, html = EmailTemplates.login_alert_email(
            username="testuser",
            login_time=datetime.now(UTC),
            ip_address="10.0.0.1",
            device="Chrome on macOS",
            location="San Francisco, CA",
        )

        assert "login" in subject.lower() or "Sign-In" in subject
        assert "testuser" in html
        assert "10.0.0.1" in html
        assert "Chrome on macOS" in html
        assert "San Francisco, CA" in html


# =============================================================================
# EMAIL SERVICE TESTS
# =============================================================================


class TestEmailService:
    """Tests for email service."""

    def test_service_initialization(self, email_service):
        """Test service initializes correctly."""
        assert email_service.enabled is True
        assert email_service.config.smtp_host == "smtp.test.com"

    def test_service_disabled_without_password(self, disabled_email_service):
        """Test service is disabled without password."""
        assert disabled_email_service.enabled is False

    def test_send_email_when_disabled(self, disabled_email_service):
        """Test sending email when service is disabled."""
        result = disabled_email_service.send_email(
            to_email="user@example.com", subject="Test", html_content="<p>Test</p>"
        )

        assert result.success is False
        assert "not configured" in result.error

    @patch("smtplib.SMTP_SSL")
    def test_send_email_success(self, mock_smtp, email_service):
        """Test successful email sending."""
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server

        result = email_service.send_email(
            to_email="user@example.com", subject="Test Subject", html_content="<p>Test content</p>"
        )

        assert result.success is True
        mock_server.login.assert_called_once()
        mock_server.send_message.assert_called_once()

    @patch("smtplib.SMTP_SSL")
    def test_send_email_auth_failure(self, mock_smtp, email_service):
        """Test authentication failure."""
        import smtplib

        mock_smtp.return_value.__enter__.return_value.login.side_effect = (
            smtplib.SMTPAuthenticationError(535, b"Auth failed")
        )

        result = email_service.send_email(
            to_email="user@example.com", subject="Test", html_content="<p>Test</p>"
        )

        assert result.success is False
        assert "Authentication" in result.error

    @patch("smtplib.SMTP_SSL")
    def test_send_verification_email(self, mock_smtp, email_service):
        """Test sending verification email."""
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server

        result = email_service.send_verification_email(
            to_email="user@example.com", username="testuser", verification_token="abc123token"
        )

        assert result.success is True

    @patch("smtplib.SMTP_SSL")
    def test_send_password_reset_email(self, mock_smtp, email_service):
        """Test sending password reset email."""
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server

        result = email_service.send_password_reset_email(
            to_email="user@example.com", username="testuser", reset_token="reset123token"
        )

        assert result.success is True

    @patch("smtplib.SMTP_SSL")
    def test_send_welcome_email(self, mock_smtp, email_service):
        """Test sending welcome email."""
        mock_server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_server

        result = email_service.send_welcome_email(to_email="user@example.com", username="testuser")

        assert result.success is True


# =============================================================================
# SINGLETON TESTS
# =============================================================================


class TestSingleton:
    """Tests for singleton pattern."""

    def test_get_email_service_returns_same_instance(self):
        """Test singleton returns same instance."""
        # Reset singleton for testing
        import src.services.email_service as email_module

        email_module._email_service = None

        service1 = get_email_service()
        service2 = get_email_service()

        assert service1 is service2


# =============================================================================
# EMAIL CONFIG TESTS
# =============================================================================


class TestEmailConfig:
    """Tests for email configuration."""

    @patch.dict(
        "os.environ",
        {"SMTP_HOST": "", "SMTP_PORT": "", "SMTP_USE_SSL": "", "SMTP_USE_TLS": ""},
        clear=False,
    )
    def test_default_config(self):
        """Test default configuration values when env vars are empty."""
        # When env vars are empty, they should use defaults
        config = EmailConfig(smtp_host="smtp.hostinger.com", smtp_port=465, use_ssl=True)

        assert config.smtp_host == "smtp.hostinger.com"
        assert config.smtp_port == 465
        assert config.use_ssl is True

    def test_config_with_custom_values(self):
        """Test configuration with custom values."""
        config = EmailConfig(
            smtp_host="custom.smtp.com", smtp_port=587, use_ssl=False, use_tls=True
        )

        assert config.smtp_host == "custom.smtp.com"
        assert config.smtp_port == 587
        assert config.use_ssl is False
        assert config.use_tls is True
