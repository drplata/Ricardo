"""
Email Service

Provides email sending capabilities for:
- Email verification
- Password reset
- Account notifications
- Trading alerts

Uses Hostinger SMTP with SSL.
"""

import logging
import os
import secrets
import smtplib
import ssl
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from enum import StrEnum

logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURATION
# =============================================================================


@dataclass
class EmailConfig:
    """Email configuration."""

    smtp_host: str = os.getenv("SMTP_HOST", "smtp.hostinger.com")
    smtp_port: int = int(os.getenv("SMTP_PORT", "465"))
    smtp_user: str = os.getenv("SMTP_USER", "noreply@strategy-investor.com")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_from: str = os.getenv("SMTP_FROM", "noreply@strategy-investor.com")
    smtp_from_name: str = os.getenv("SMTP_FROM_NAME", "Strategy Investor")
    use_ssl: bool = os.getenv("SMTP_USE_SSL", "true").lower() == "true"
    use_tls: bool = os.getenv("SMTP_USE_TLS", "false").lower() == "true"

    # App URLs for links in emails
    app_url: str = os.getenv("APP_URL", "https://strategy-investor.com")
    api_url: str = os.getenv("API_URL", "https://api.strategy-investor.com")


class EmailTemplate(StrEnum):
    """Email template types."""

    VERIFICATION = "verification"
    PASSWORD_RESET = "password_reset"
    WELCOME = "welcome"
    PASSWORD_CHANGED = "password_changed"
    LOGIN_ALERT = "login_alert"
    TRADE_EXECUTED = "trade_executed"
    PORTFOLIO_ALERT = "portfolio_alert"


@dataclass
class EmailResult:
    """Result of email operation."""

    success: bool
    message_id: str | None = None
    error: str | None = None


# =============================================================================
# EMAIL TEMPLATES
# =============================================================================


class EmailTemplates:
    """HTML email templates."""

    @staticmethod
    def _base_template(content: str, title: str = "Strategy Investor") -> str:
        """Base HTML template with styling."""
        return f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 600px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            background-color: #ffffff;
            border-radius: 8px;
            padding: 40px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        .header {{
            text-align: center;
            margin-bottom: 30px;
        }}
        .logo {{
            font-size: 28px;
            font-weight: bold;
            color: #8B5CF6;
        }}
        .content {{
            margin-bottom: 30px;
        }}
        .button {{
            display: inline-block;
            background: linear-gradient(135deg, #8B5CF6 0%, #7C3AED 100%);
            color: #ffffff !important;
            padding: 14px 30px;
            text-decoration: none;
            border-radius: 6px;
            font-weight: 600;
            margin: 20px 0;
        }}
        .button:hover {{
            background: linear-gradient(135deg, #7C3AED 0%, #6D28D9 100%);
        }}
        .footer {{
            text-align: center;
            margin-top: 30px;
            padding-top: 20px;
            border-top: 1px solid #eee;
            color: #888;
            font-size: 12px;
        }}
        .warning {{
            background-color: #FEF3C7;
            border-left: 4px solid #F59E0B;
            padding: 15px;
            margin: 20px 0;
            border-radius: 4px;
        }}
        .info {{
            background-color: #EFF6FF;
            border-left: 4px solid #3B82F6;
            padding: 15px;
            margin: 20px 0;
            border-radius: 4px;
        }}
        .code {{
            background-color: #f3f4f6;
            padding: 15px 20px;
            border-radius: 6px;
            font-family: monospace;
            font-size: 24px;
            letter-spacing: 3px;
            text-align: center;
            margin: 20px 0;
        }}
        a {{
            color: #8B5CF6;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div class="logo">📈 Strategy Investor</div>
        </div>
        <div class="content">
            {content}
        </div>
        <div class="footer">
            <p>© {datetime.now(UTC).year} Strategy Investor. All rights reserved.</p>
            <p>This is an automated message. Please do not reply to this email.</p>
            <p>
                <a href="https://strategy-investor.com/privacy">Privacy Policy</a> |
                <a href="https://strategy-investor.com/terms">Terms of Service</a>
            </p>
        </div>
    </div>
</body>
</html>
"""

    @staticmethod
    def verification_email(
        username: str, verification_link: str, code: str = None
    ) -> tuple[str, str]:
        """Email verification template."""
        subject = "Verify your Strategy Investor account"

        code_html = ""
        if code:
            code_html = f"""
            <p>Or enter this verification code:</p>
            <div class="code">{code}</div>
            """

        content = f"""
        <h2>Welcome to Strategy Investor, {username}! 👋</h2>

        <p>Thank you for creating an account. To get started, please verify your email address by clicking the button below:</p>

        <p style="text-align: center;">
            <a href="{verification_link}" class="button">Verify Email Address</a>
        </p>

        {code_html}

        <div class="info">
            <strong>This link expires in 24 hours.</strong><br>
            If you didn't create an account, you can safely ignore this email.
        </div>

        <p>Once verified, you'll have access to:</p>
        <ul>
            <li>AI-powered investment analysis</li>
            <li>Portfolio tracking and optimization</li>
            <li>Paper trading to practice strategies</li>
            <li>Real-time market data and alerts</li>
        </ul>

        <p>Need help? Visit our <a href="https://strategy-investor.com/help">Help Center</a>.</p>
        """

        html = EmailTemplates._base_template(content, "Verify Your Email")
        return subject, html

    @staticmethod
    def password_reset_email(
        username: str, reset_link: str, expires_in: str = "1 hour"
    ) -> tuple[str, str]:
        """Password reset template."""
        subject = "Reset your Strategy Investor password"

        content = f"""
        <h2>Password Reset Request</h2>

        <p>Hi {username},</p>

        <p>We received a request to reset your password. Click the button below to create a new password:</p>

        <p style="text-align: center;">
            <a href="{reset_link}" class="button">Reset Password</a>
        </p>

        <div class="warning">
            <strong>⏰ This link expires in {expires_in}.</strong><br>
            For security reasons, this link can only be used once.
        </div>

        <p>If you didn't request a password reset, please ignore this email or
        <a href="https://strategy-investor.com/security">contact our security team</a>
        if you have concerns about your account.</p>

        <div class="info">
            <strong>Security tip:</strong> Never share your password with anyone.
            Strategy Investor will never ask for your password via email.
        </div>
        """

        html = EmailTemplates._base_template(content, "Reset Your Password")
        return subject, html

    @staticmethod
    def welcome_email(username: str) -> tuple[str, str]:
        """Welcome email after verification."""
        subject = "Welcome to Strategy Investor! 🎉"

        content = f"""
        <h2>Your account is ready, {username}!</h2>

        <p>Your email has been verified and your account is now fully activated.
        You're ready to start your investment journey with AI-powered insights.</p>

        <p style="text-align: center;">
            <a href="https://strategy-investor.com/dashboard" class="button">Go to Dashboard</a>
        </p>

        <h3>Quick Start Guide:</h3>
        <ol>
            <li><strong>Explore Strategies</strong> - Browse our curated investment strategies</li>
            <li><strong>Set Your Risk Profile</strong> - Customize based on your goals</li>
            <li><strong>Start Paper Trading</strong> - Practice with virtual money</li>
            <li><strong>Get AI Analysis</strong> - Research stocks with our AI tools</li>
        </ol>

        <div class="info">
            <strong>🔒 Security Recommendation:</strong><br>
            Enable Two-Factor Authentication (2FA) in your
            <a href="https://strategy-investor.com/settings/security">Security Settings</a>
            for enhanced account protection.
        </div>

        <p>If you have any questions, our support team is here to help!</p>
        """

        html = EmailTemplates._base_template(content, "Welcome!")
        return subject, html

    @staticmethod
    def password_changed_email(
        username: str, changed_at: datetime, ip_address: str = None
    ) -> tuple[str, str]:
        """Password change notification."""
        subject = "Your Strategy Investor password was changed"

        location_info = ""
        if ip_address:
            location_info = f"<li><strong>IP Address:</strong> {ip_address}</li>"

        content = f"""
        <h2>Password Changed</h2>

        <p>Hi {username},</p>

        <p>Your password was successfully changed.</p>

        <ul>
            <li><strong>Date:</strong> {changed_at.strftime("%B %d, %Y at %H:%M UTC")}</li>
            {location_info}
        </ul>

        <div class="warning">
            <strong>Didn't make this change?</strong><br>
            If you didn't change your password, your account may be compromised.
            Please <a href="https://strategy-investor.com/password/reset">reset your password immediately</a>
            and <a href="https://strategy-investor.com/support">contact support</a>.
        </div>
        """

        html = EmailTemplates._base_template(content, "Password Changed")
        return subject, html

    @staticmethod
    def login_alert_email(
        username: str,
        login_time: datetime,
        ip_address: str,
        device: str = None,
        location: str = None,
    ) -> tuple[str, str]:
        """New login alert."""
        subject = "New login to your Strategy Investor account"

        device_info = f"<li><strong>Device:</strong> {device}</li>" if device else ""
        location_info = f"<li><strong>Location:</strong> {location}</li>" if location else ""

        content = f"""
        <h2>New Sign-In Detected</h2>

        <p>Hi {username},</p>

        <p>We noticed a new sign-in to your account:</p>

        <ul>
            <li><strong>Time:</strong> {login_time.strftime("%B %d, %Y at %H:%M UTC")}</li>
            <li><strong>IP Address:</strong> {ip_address}</li>
            {device_info}
            {location_info}
        </ul>

        <div class="warning">
            <strong>Wasn't you?</strong><br>
            If you don't recognize this activity, please
            <a href="https://strategy-investor.com/password/reset">change your password</a> immediately.
        </div>
        """

        html = EmailTemplates._base_template(content, "New Login Alert")
        return subject, html


# =============================================================================
# EMAIL SERVICE
# =============================================================================


class EmailService:
    """
    Email service for sending transactional emails.

    Uses Hostinger SMTP with SSL/TLS.
    """

    def __init__(self, config: EmailConfig = None):
        """Initialize email service."""
        self.config = config or EmailConfig()
        self._validate_config()

    def _validate_config(self):
        """Validate email configuration."""
        if not self.config.smtp_password:
            logger.warning("SMTP_PASSWORD not configured - emails will not be sent")
            self.enabled = False
        else:
            self.enabled = True
            logger.info(f"Email service initialized: {self.config.smtp_user}")

    def _create_message(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str = None,
        reply_to: str = None,
    ) -> MIMEMultipart:
        """Create email message."""
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{self.config.smtp_from_name} <{self.config.smtp_from}>"
        msg["To"] = to_email

        if reply_to:
            msg["Reply-To"] = reply_to

        # Plain text fallback
        if not text_content:
            # Simple HTML to text conversion
            import re

            text_content = re.sub(r"<[^>]+>", "", html_content)
            text_content = re.sub(r"\s+", " ", text_content).strip()

        msg.attach(MIMEText(text_content, "plain"))
        msg.attach(MIMEText(html_content, "html"))

        return msg

    def send_email(
        self, to_email: str, subject: str, html_content: str, text_content: str = None
    ) -> EmailResult:
        """
        Send an email.

        Args:
            to_email: Recipient email address
            subject: Email subject
            html_content: HTML email body
            text_content: Optional plain text fallback

        Returns:
            EmailResult with success status
        """
        if not self.enabled:
            logger.warning(f"Email not sent (disabled): {subject} to {to_email}")
            return EmailResult(success=False, error="Email service not configured")

        max_retries = 2
        last_error: str | None = None

        for attempt in range(1, max_retries + 1):
            try:
                msg = self._create_message(to_email, subject, html_content, text_content)

                # Create SSL context
                context = ssl.create_default_context()

                if self.config.use_ssl:
                    # SSL connection (port 465)
                    with smtplib.SMTP_SSL(
                        self.config.smtp_host, self.config.smtp_port, context=context, timeout=30
                    ) as server:
                        server.login(self.config.smtp_user, self.config.smtp_password)
                        server.send_message(msg)

                elif self.config.use_tls:
                    # STARTTLS connection (port 587)
                    with smtplib.SMTP(
                        self.config.smtp_host, self.config.smtp_port, timeout=30
                    ) as server:
                        server.starttls(context=context)
                        server.login(self.config.smtp_user, self.config.smtp_password)
                        server.send_message(msg)
                else:
                    # Plain connection (not recommended)
                    with smtplib.SMTP(
                        self.config.smtp_host, self.config.smtp_port, timeout=30
                    ) as server:
                        server.login(self.config.smtp_user, self.config.smtp_password)
                        server.send_message(msg)

                logger.info(f"Email sent: {subject} to {to_email}")
                return EmailResult(success=True, message_id=msg["Message-ID"])

            except smtplib.SMTPAuthenticationError as e:
                logger.error(f"SMTP authentication failed: {e}")
                return EmailResult(success=False, error="Authentication failed")
            except (smtplib.SMTPException, TimeoutError, OSError) as e:
                last_error = str(e)
                if attempt < max_retries:
                    logger.warning(
                        f"SMTP attempt {attempt}/{max_retries} failed ({last_error}), retrying..."
                    )
                    # Sync sleep: smtplib is blocking I/O; cannot use asyncio.sleep here
                    time.sleep(2)
                else:
                    logger.error(f"SMTP error after {max_retries} attempts: {last_error}")
            except Exception as e:
                logger.error(f"Email error: {e}")
                return EmailResult(success=False, error=str(e))

        return EmailResult(
            success=False, error=f"SMTP failed after {max_retries} attempts: {last_error}"
        )

    # =========================================================================
    # CONVENIENCE METHODS
    # =========================================================================

    def send_verification_email(
        self, to_email: str, username: str, verification_token: str, verification_code: str = None
    ) -> EmailResult:
        """Send email verification."""
        verification_link = f"{self.config.app_url}/verify-email?token={verification_token}"
        subject, html = EmailTemplates.verification_email(
            username, verification_link, verification_code
        )
        return self.send_email(to_email, subject, html)

    def send_password_reset_email(
        self, to_email: str, username: str, reset_token: str
    ) -> EmailResult:
        """Send password reset email."""
        reset_link = f"{self.config.app_url}/reset-password?token={reset_token}"
        subject, html = EmailTemplates.password_reset_email(username, reset_link)
        return self.send_email(to_email, subject, html)

    def send_welcome_email(self, to_email: str, username: str) -> EmailResult:
        """Send welcome email after verification."""
        subject, html = EmailTemplates.welcome_email(username)
        return self.send_email(to_email, subject, html)

    def send_password_changed_email(
        self, to_email: str, username: str, ip_address: str = None
    ) -> EmailResult:
        """Send password change notification."""
        subject, html = EmailTemplates.password_changed_email(
            username, datetime.now(UTC), ip_address
        )
        return self.send_email(to_email, subject, html)

    def send_login_alert(
        self,
        to_email: str,
        username: str,
        ip_address: str,
        device: str = None,
        location: str = None,
    ) -> EmailResult:
        """Send new login alert."""
        subject, html = EmailTemplates.login_alert_email(
            username, datetime.now(UTC), ip_address, device, location
        )
        return self.send_email(to_email, subject, html)


# =============================================================================
# SINGLETON
# =============================================================================

_email_service: EmailService | None = None
_service_lock = __import__("threading").Lock()


def get_email_service() -> EmailService:
    """Get singleton email service instance."""
    global _email_service

    if _email_service is None:
        with _service_lock:
            if _email_service is None:
                _email_service = EmailService()

    return _email_service


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================


def generate_verification_token() -> str:
    """Generate a secure verification token."""
    return secrets.token_urlsafe(32)


def generate_verification_code() -> str:
    """Generate a 6-digit verification code."""
    return "".join([str(secrets.randbelow(10)) for _ in range(6)])
