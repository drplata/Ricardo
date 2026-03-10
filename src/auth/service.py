"""
Authentication Service

Central authentication service that orchestrates:
- User registration
- Login/logout
- Password management
- 2FA enrollment
- Session management
- Audit logging

This is the main entry point for all authentication operations.
"""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession

from ..utils.crypto import decrypt_totp_secret, encrypt_totp_secret, hash_token
from .jwt_handler import JWTHandler, TokenPair
from .password import PasswordHasher, check_password_strength, generate_secure_token
from .rbac import get_role_manager
from .session import Session, SessionManager, get_session_manager
from .totp import TOTPManager, TOTPSetup, get_totp_manager

# Import AuditLog model for persistent audit logging
try:
    from ..database.models import AuditLog, LoginAttempt

    HAS_DB_MODELS = True
except ImportError:
    HAS_DB_MODELS = False

logger = logging.getLogger(__name__)


class AuthError(Enum):
    """Authentication error codes."""

    INVALID_CREDENTIALS = "invalid_credentials"
    ACCOUNT_LOCKED = "account_locked"
    ACCOUNT_DISABLED = "account_disabled"
    EMAIL_NOT_VERIFIED = "email_not_verified"
    MFA_REQUIRED = "mfa_required"
    MFA_INVALID = "mfa_invalid"
    PASSWORD_TOO_WEAK = "password_too_weak"
    EMAIL_EXISTS = "email_exists"
    USERNAME_EXISTS = "username_exists"
    INVALID_TOKEN = "invalid_token"
    TOKEN_EXPIRED = "token_expired"
    SESSION_EXPIRED = "session_expired"
    PERMISSION_DENIED = "permission_denied"
    RATE_LIMITED = "rate_limited"


@dataclass
class AuthResult:
    """Base authentication result."""

    success: bool
    error: AuthError | None = None
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "error": self.error.value if self.error else None,
            "error_message": self.error_message,
        }


@dataclass
class LoginResult(AuthResult):
    """Login operation result."""

    user_id: int | None = None
    username: str | None = None
    session: Session | None = None
    token_pair: TokenPair | None = None
    mfa_required: bool = False
    mfa_setup_required: bool = False


@dataclass
class RegistrationResult(AuthResult):
    """Registration operation result."""

    user_id: int | None = None
    username: str | None = None
    email_verification_token: str | None = None


@dataclass
class AuditLogEntry:
    """Audit log entry for security events."""

    event_type: str
    user_id: int | None
    username: str | None
    ip_address: str | None
    user_agent: str | None
    timestamp: datetime
    success: bool
    details: dict[str, Any] = field(default_factory=dict)


class AuthService:
    """
    Central authentication service.

    Provides a unified interface for all authentication operations
    with proper security controls and audit logging.

    GDPR/FINRA Compliance:
    - All security events are logged to database
    - Audit logs include IP, user agent, timestamps
    - Logs are immutable once written
    """

    # Account lockout settings
    MAX_LOGIN_ATTEMPTS = 5
    LOCKOUT_DURATION_MINUTES = 15

    # Password reset
    PASSWORD_RESET_EXPIRY_HOURS = 1

    # Email verification
    EMAIL_VERIFY_EXPIRY_HOURS = 24

    def __init__(
        self,
        db_session: DBSession = None,
        password_hasher: PasswordHasher = None,
        jwt_handler: JWTHandler = None,
        session_manager: SessionManager = None,
        totp_manager: TOTPManager = None,
    ):
        """
        Initialize authentication service.

        Args:
            db_session: SQLAlchemy database session
            password_hasher: Password hashing service
            jwt_handler: JWT token handler
            session_manager: Session management service
            totp_manager: TOTP 2FA manager
        """
        self.db = db_session
        self.hasher = password_hasher or PasswordHasher()
        self.jwt = jwt_handler or JWTHandler()
        self.sessions = session_manager or get_session_manager()
        self.totp = totp_manager or get_totp_manager()
        self.roles = get_role_manager()

        # Redis-backed login lockout tracking
        self._redis = None
        try:
            from src.core.redis_pool import get_redis

            self._redis = get_redis()
        except Exception:
            logger.warning("Redis unavailable for login lockout tracking")

        # In-memory fallback only when Redis is down
        self._login_attempts: dict[str, tuple[int, datetime | None]] = {}

        # In-memory audit log for fallback only
        self._audit_log: list[AuditLogEntry] = []

    def _log_audit(
        self,
        event_type: str,
        user_id: int | None,
        username: str | None,
        ip_address: str | None,
        user_agent: str | None,
        success: bool,
        details: dict[str, Any] = None,
        target_user_id: int | None = None,
        target_username: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
    ):
        """
        Log a security event to the database for compliance.

        All security events are persisted to the audit_logs table.
        Falls back to in-memory logging if database is unavailable.
        """
        timestamp = datetime.now(UTC)

        # Create in-memory entry (fallback)
        entry = AuditLogEntry(
            event_type=event_type,
            user_id=user_id,
            username=username,
            ip_address=ip_address,
            user_agent=user_agent,
            timestamp=timestamp,
            success=success,
            details=details or {},
        )

        # Try to persist to database
        if self.db and HAS_DB_MODELS:
            try:
                # Determine category based on event type
                category = "security"
                if event_type in ("portfolio_created", "portfolio_deleted", "trade_executed"):
                    category = "trading"
                elif event_type in ("profile_updated", "settings_changed"):
                    category = "user"
                elif event_type in ("super_admin_created", "api_key_created", "api_key_revoked"):
                    category = "system"

                audit_log = AuditLog(
                    event_type=event_type,
                    event_category=category,
                    user_id=user_id,
                    username=username,
                    target_user_id=target_user_id,
                    target_username=target_username,
                    ip_address=ip_address,
                    user_agent=user_agent[:500]
                    if user_agent
                    else None,  # Truncate long user agents
                    success=success,
                    error_message=details.get("error") if details else None,
                    details=details,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    timestamp=timestamp,
                )

                self.db.add(audit_log)
                self.db.commit()
                logger.debug(f"Audit log persisted: {event_type} for user {username}")

            except Exception as e:
                logger.error(f"Failed to persist audit log to database: {e}")
                # Fallback to in-memory
                self._audit_log.append(entry)
                # Don't raise - audit logging should not break auth flow
        else:
            # No database session - use in-memory fallback
            self._audit_log.append(entry)
            logger.warning(f"Audit log in-memory (no DB): {event_type} for user {username}")

    def get_audit_logs(
        self,
        user_id: int | None = None,
        event_type: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """
        Retrieve audit logs from database.

        Args:
            user_id: Filter by user ID
            event_type: Filter by event type
            start_date: Filter events after this date
            end_date: Filter events before this date
            limit: Maximum records to return

        Returns:
            List of audit log entries as dictionaries
        """
        if self.db and HAS_DB_MODELS:
            try:
                query = self.db.query(AuditLog)

                if user_id is not None:
                    query = query.filter(AuditLog.user_id == user_id)
                if event_type:
                    query = query.filter(AuditLog.event_type == event_type)
                if start_date:
                    query = query.filter(AuditLog.timestamp >= start_date)
                if end_date:
                    query = query.filter(AuditLog.timestamp <= end_date)

                query = query.order_by(AuditLog.timestamp.desc()).limit(limit)

                return [log.to_dict() for log in query.all()]

            except Exception as e:
                logger.error(f"Failed to retrieve audit logs: {e}")

        # Fallback to in-memory logs
        return [
            {
                "event_type": e.event_type,
                "user_id": e.user_id,
                "username": e.username,
                "ip_address": e.ip_address,
                "timestamp": e.timestamp.isoformat(),
                "success": e.success,
                "details": e.details,
            }
            for e in self._audit_log[-limit:]
        ]

    def register_user(
        self,
        username: str,
        email: str,
        password: str,
        role: str = "user",
        require_email_verification: bool = True,
        ip_address: str = None,
        user_agent: str = None,
    ) -> RegistrationResult:
        """
        Register a new user.

        Args:
            username: Desired username
            email: User's email
            password: User's password
            role: Initial role (default: user)
            require_email_verification: Whether to require email verification
            ip_address: Client IP address
            user_agent: Client user agent

        Returns:
            RegistrationResult with user details or error
        """
        # Validate password strength
        strength = check_password_strength(password, user_inputs=[username, email.split("@")[0]])

        if not strength.meets_requirements:
            self._log_audit(
                "registration_failed",
                None,
                username,
                ip_address,
                user_agent,
                False,
                {"reason": "weak_password"},
            )
            return RegistrationResult(
                success=False,
                error=AuthError.PASSWORD_TOO_WEAK,
                error_message="; ".join(strength.feedback) or "Password is too weak",
            )

        # Hash password
        password_hash = self.hasher.hash(password)

        # Create user in database
        try:
            from ..database.models import User

            user = User(
                username=username,
                email=email.lower(),
                password_hash=password_hash,
                role=role,
                is_active=True,
                email_verified=not require_email_verification,
                failed_login_attempts=0,
            )

            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)

            # Generate email verification token if needed
            verify_token = None
            if require_email_verification:
                verify_token = generate_secure_token(32)
                user.email_verification_token = hash_token(verify_token)
                user.email_verification_sent_at = datetime.now(UTC)
                self.db.commit()

            self._log_audit(
                "registration_success",
                user.id,
                username,
                ip_address,
                user_agent,
                True,
                {"email": email, "role": role},
            )

            logger.info(f"User registered: {username} (ID: {user.id})")

            return RegistrationResult(
                success=True,
                user_id=user.id,
                username=username,
                email_verification_token=verify_token,
            )

        except IntegrityError as e:
            self.db.rollback()
            error_str = str(e).lower()

            if "username" in error_str:
                return RegistrationResult(
                    success=False,
                    error=AuthError.USERNAME_EXISTS,
                    error_message="Username already exists",
                )
            elif "email" in error_str:
                return RegistrationResult(
                    success=False,
                    error=AuthError.EMAIL_EXISTS,
                    error_message="Email already registered",
                )
            else:
                logger.error(f"Registration error: {e}")
                return RegistrationResult(success=False, error_message="Registration failed")

    def login(
        self,
        username_or_email: str,
        password: str,
        ip_address: str = None,
        user_agent: str = None,
        totp_code: str = None,
    ) -> LoginResult:
        """
        Authenticate a user.

        Args:
            username_or_email: Username or email
            password: User's password
            ip_address: Client IP address
            user_agent: Client user agent
            totp_code: TOTP code if 2FA is enabled

        Returns:
            LoginResult with session or error
        """
        # Check rate limiting
        key = username_or_email.lower()
        if self._is_locked_out(key):
            return LoginResult(
                success=False,
                error=AuthError.ACCOUNT_LOCKED,
                error_message=f"Account locked. Try again in {self.LOCKOUT_DURATION_MINUTES} minutes.",
            )

        # Find user
        from ..database.models import User

        user = (
            self.db.query(User)
            .filter(
                (User.username == username_or_email) | (User.email == username_or_email.lower())
            )
            .first()
        )

        if not user:
            self._record_failed_login(key)
            self._log_audit(
                "login_failed",
                None,
                username_or_email,
                ip_address,
                user_agent,
                False,
                {"reason": "user_not_found"},
            )
            return LoginResult(
                success=False,
                error=AuthError.INVALID_CREDENTIALS,
                error_message="Invalid username or password",
            )

        # Check if account is active
        if not user.is_active:
            self._log_audit(
                "login_failed",
                user.id,
                user.username,
                ip_address,
                user_agent,
                False,
                {"reason": "account_disabled"},
            )
            return LoginResult(
                success=False, error=AuthError.ACCOUNT_DISABLED, error_message="Account is disabled"
            )

        # Check email verification
        if hasattr(user, "email_verified") and not user.email_verified:
            return LoginResult(
                success=False,
                error=AuthError.EMAIL_NOT_VERIFIED,
                error_message="Please verify your email address",
            )

        # Verify password
        if not self.hasher.verify(password, user.password_hash):
            self._record_failed_login(key)
            user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
            self.db.commit()

            self._log_audit(
                "login_failed",
                user.id,
                user.username,
                ip_address,
                user_agent,
                False,
                {"reason": "invalid_password"},
            )

            return LoginResult(
                success=False,
                error=AuthError.INVALID_CREDENTIALS,
                error_message="Invalid username or password",
            )

        # Check if password needs rehash (security parameter upgrade)
        if self.hasher.needs_rehash(user.password_hash):
            user.password_hash = self.hasher.hash(password)
            self.db.commit()
            logger.info(f"Password rehashed for user {user.id}")

        # Check 2FA
        mfa_required = hasattr(user, "totp_enabled") and user.totp_enabled
        mfa_verified = False

        if mfa_required:
            if not totp_code:
                # Return early - need TOTP code
                return LoginResult(
                    success=False,
                    error=AuthError.MFA_REQUIRED,
                    error_message="Two-factor authentication required",
                    user_id=user.id,
                    username=user.username,
                    mfa_required=True,
                )

            # Verify TOTP
            if not self.totp.verify_totp(decrypt_totp_secret(user.totp_secret), totp_code, user.id):
                self._log_audit(
                    "login_failed",
                    user.id,
                    user.username,
                    ip_address,
                    user_agent,
                    False,
                    {"reason": "invalid_totp"},
                )
                return LoginResult(
                    success=False,
                    error=AuthError.MFA_INVALID,
                    error_message="Invalid verification code",
                    mfa_required=True,
                )

            mfa_verified = True

        # Get user permissions
        role_name = user.role if hasattr(user, "role") else "user"
        permissions = [p.name for p in self.roles.get_effective_permissions(role_name)]

        # Create session
        session = self.sessions.create_session(
            user_id=user.id,
            username=user.username,
            email=user.email,
            role=role_name,
            permissions=permissions,
            ip_address=ip_address,
            user_agent=user_agent,
            mfa_required=mfa_required,
            metadata={"login_method": "password"},
        )

        # Mark MFA as verified if completed
        if mfa_verified:
            self.sessions.mark_mfa_verified(session.session_id)

        # Create JWT tokens
        token_pair = self.jwt.create_token_pair(
            user_id=str(user.id),
            role=role_name,
            permissions=permissions,
            session_id=session.session_id,
        )

        # Clear failed attempts
        self._clear_failed_login(key)
        user.failed_login_attempts = 0
        user.last_login = datetime.now(UTC)
        self.db.commit()

        self._log_audit(
            "login_success",
            user.id,
            user.username,
            ip_address,
            user_agent,
            True,
            {"role": role_name, "mfa_used": mfa_required},
        )

        logger.info(f"User logged in: {user.username} (ID: {user.id})")

        return LoginResult(
            success=True,
            user_id=user.id,
            username=user.username,
            session=session,
            token_pair=token_pair,
            mfa_required=mfa_required,
        )

    def logout(
        self, session_id: str, user_id: int = None, logout_all_sessions: bool = False
    ) -> AuthResult:
        """
        Log out a user.

        Args:
            session_id: Session to invalidate
            user_id: User ID (for logging all out)
            logout_all_sessions: Whether to invalidate all user sessions

        Returns:
            AuthResult
        """
        if logout_all_sessions and user_id:
            self.sessions.revoke_all_user_sessions(user_id)
            logger.info(f"All sessions revoked for user {user_id}")
        else:
            self.sessions.revoke_session(session_id)

        return AuthResult(success=True)

    def change_password(
        self, user_id: int, current_password: str, new_password: str, ip_address: str = None
    ) -> AuthResult:
        """
        Change a user's password.

        Args:
            user_id: User's ID
            current_password: Current password for verification
            new_password: New password
            ip_address: Client IP for audit

        Returns:
            AuthResult
        """
        from ..database.models import User

        user = self.db.query(User).filter(User.id == user_id).first()

        if not user:
            return AuthResult(success=False, error_message="User not found")

        # Verify current password
        if not self.hasher.verify(current_password, user.password_hash):
            self._log_audit(
                "password_change_failed",
                user_id,
                user.username,
                ip_address,
                None,
                False,
                {"reason": "invalid_current_password"},
            )
            return AuthResult(
                success=False,
                error=AuthError.INVALID_CREDENTIALS,
                error_message="Current password is incorrect",
            )

        # Validate new password strength
        strength = check_password_strength(
            new_password, user_inputs=[user.username, user.email.split("@")[0]]
        )

        if not strength.meets_requirements:
            return AuthResult(
                success=False,
                error=AuthError.PASSWORD_TOO_WEAK,
                error_message="; ".join(strength.feedback) or "Password is too weak",
            )

        # Update password
        user.password_hash = self.hasher.hash(new_password)
        user.password_changed_at = datetime.now(UTC)
        self.db.commit()

        # Revoke all other sessions for security
        self.sessions.revoke_all_user_sessions(user_id)

        self._log_audit("password_changed", user_id, user.username, ip_address, None, True, {})

        logger.info(f"Password changed for user {user_id}")

        return AuthResult(success=True)

    def setup_2fa(
        self, user_id: int, ip_address: str = None
    ) -> tuple[AuthResult, TOTPSetup | None]:
        """
        Initialize 2FA setup for a user.

        Args:
            user_id: User's ID
            ip_address: Client IP for audit

        Returns:
            Tuple of (AuthResult, TOTPSetup data)
        """
        from ..database.models import User

        user = self.db.query(User).filter(User.id == user_id).first()

        if not user:
            return AuthResult(success=False, error_message="User not found"), None

        # Generate TOTP setup
        setup = self.totp.setup_totp(user_id=user_id, username=user.username, email=user.email)

        # Store secret (not activated until verified)
        user.totp_secret_pending = encrypt_totp_secret(setup.secret)
        user.totp_backup_codes = setup.backup_codes_hashed
        self.db.commit()

        self._log_audit("2fa_setup_initiated", user_id, user.username, ip_address, None, True, {})

        return AuthResult(success=True), setup

    def verify_2fa_setup(self, user_id: int, totp_code: str, ip_address: str = None) -> AuthResult:
        """
        Verify and activate 2FA for a user.

        Args:
            user_id: User's ID
            totp_code: TOTP code to verify
            ip_address: Client IP for audit

        Returns:
            AuthResult
        """
        from ..database.models import User

        user = self.db.query(User).filter(User.id == user_id).first()

        if not user:
            return AuthResult(success=False, error_message="User not found")

        pending_secret = getattr(user, "totp_secret_pending", None)
        if not pending_secret:
            return AuthResult(success=False, error_message="No 2FA setup in progress")

        # Verify code
        decrypted_pending = decrypt_totp_secret(pending_secret)
        if not self.totp.verify_totp(decrypted_pending, totp_code):
            return AuthResult(
                success=False,
                error=AuthError.MFA_INVALID,
                error_message="Invalid verification code",
            )

        # Activate 2FA
        user.totp_secret = encrypt_totp_secret(decrypted_pending)
        user.totp_enabled = True
        user.totp_secret_pending = None
        user.totp_enabled_at = datetime.now(UTC)
        self.db.commit()

        self._log_audit("2fa_enabled", user_id, user.username, ip_address, None, True, {})

        logger.info(f"2FA enabled for user {user_id}")

        return AuthResult(success=True)

    def disable_2fa(self, user_id: int, password: str, ip_address: str = None) -> AuthResult:
        """
        Disable 2FA for a user.

        Args:
            user_id: User's ID
            password: Password for verification
            ip_address: Client IP for audit

        Returns:
            AuthResult
        """
        from ..database.models import User

        user = self.db.query(User).filter(User.id == user_id).first()

        if not user:
            return AuthResult(success=False, error_message="User not found")

        # Verify password
        if not self.hasher.verify(password, user.password_hash):
            return AuthResult(
                success=False, error=AuthError.INVALID_CREDENTIALS, error_message="Invalid password"
            )

        # Disable 2FA
        user.totp_secret = None
        user.totp_enabled = False
        user.totp_backup_codes = None
        self.db.commit()

        self._log_audit("2fa_disabled", user_id, user.username, ip_address, None, True, {})

        logger.info(f"2FA disabled for user {user_id}")

        return AuthResult(success=True)

    def create_super_admin(
        self, username: str, email: str, password: str, ip_address: str = None
    ) -> RegistrationResult:
        """
        Create a super admin user.

        This should only be called during initial setup or by existing super admins.

        Args:
            username: Admin username
            email: Admin email
            password: Admin password
            ip_address: Client IP for audit

        Returns:
            RegistrationResult
        """
        result = self.register_user(
            username=username,
            email=email,
            password=password,
            role="super_admin",
            require_email_verification=False,  # Super admin doesn't need email verify
            ip_address=ip_address,
        )

        if result.success:
            self._log_audit(
                "super_admin_created",
                result.user_id,
                username,
                ip_address,
                None,
                True,
                {"email": email},
            )
            logger.warning(f"Super admin created: {username}")

        return result

    def get_audit_log(
        self, user_id: int = None, event_type: str = None, limit: int = 100
    ) -> list[AuditLogEntry]:
        """Get audit log entries."""
        entries = self._audit_log.copy()

        if user_id:
            entries = [e for e in entries if e.user_id == user_id]
        if event_type:
            entries = [e for e in entries if e.event_type == event_type]

        # Sort by timestamp descending
        entries.sort(key=lambda e: e.timestamp, reverse=True)

        return entries[:limit]

    def _is_locked_out(self, key: str) -> bool:
        """Check if login attempts are locked out (Redis-backed)."""
        redis_key = f"login_lockout:{key}"
        try:
            if self._redis:
                lockout_until = self._redis.get(redis_key)
                if lockout_until:
                    return True
                return False
        except Exception:
            logger.warning("Redis error in lockout check, using in-memory fallback")

        # In-memory fallback
        if key not in self._login_attempts:
            return False
        attempts, lockout_until = self._login_attempts[key]
        if lockout_until and datetime.now(UTC) < lockout_until:
            return True
        if lockout_until:
            del self._login_attempts[key]
        return False

    def _record_failed_login(self, key: str):
        """Record a failed login attempt (Redis-backed)."""
        attempts_key = f"login_attempts:{key}"
        lockout_key = f"login_lockout:{key}"
        try:
            if self._redis:
                attempts = self._redis.incr(attempts_key)
                # Expire attempts counter after lockout window
                self._redis.expire(attempts_key, self.LOCKOUT_DURATION_MINUTES * 60)
                if attempts >= self.MAX_LOGIN_ATTEMPTS:
                    self._redis.setex(
                        lockout_key,
                        self.LOCKOUT_DURATION_MINUTES * 60,
                        "locked",
                    )
                    logger.warning(f"Account locked (Redis): {key}")
                return
        except Exception:
            logger.warning("Redis error recording failed login, using in-memory fallback")

        # In-memory fallback
        attempts, _ = self._login_attempts.get(key, (0, None))
        attempts += 1
        lockout_until = None
        if attempts >= self.MAX_LOGIN_ATTEMPTS:
            from datetime import timedelta

            lockout_until = datetime.now(UTC) + timedelta(minutes=self.LOCKOUT_DURATION_MINUTES)
            logger.warning(f"Account locked: {key}")
        self._login_attempts[key] = (attempts, lockout_until)

    def _clear_failed_login(self, key: str):
        """Clear failed login attempts (Redis-backed)."""
        try:
            if self._redis:
                self._redis.delete(f"login_attempts:{key}", f"login_lockout:{key}")
                return
        except Exception:
            logger.warning("Redis error clearing failed login, using in-memory fallback")
        self._login_attempts.pop(key, None)

    def _categorize_event(self, event_type: str) -> str:
        """Categorize audit event type."""
        security_events = {
            "login_success",
            "login_failed",
            "logout",
            "account_locked",
            "account_unlocked",
            "totp_enabled",
            "totp_disabled",
            "totp_verified",
            "totp_failed",
            "password_change",
            "password_reset_request",
            "password_reset_complete",
            "session_expired",
            "session_revoked",
        }
        user_events = {
            "registration",
            "registration_failed",
            "email_verified",
            "profile_updated",
            "account_disabled",
            "account_enabled",
        }
        admin_events = {
            "role_changed",
            "super_admin_created",
            "settings_changed",
            "api_key_created",
            "api_key_revoked",
        }
        trading_events = {"trade_executed", "portfolio_created", "portfolio_deleted"}

        if event_type in security_events:
            return "security"
        elif event_type in user_events:
            return "user"
        elif event_type in admin_events:
            return "admin"
        elif event_type in trading_events:
            return "trading"
        return "system"

    def _log_login_attempt(
        self,
        username: str,
        ip_address: str | None,
        user_agent: str | None,
        success: bool,
        failure_reason: str | None = None,
    ):
        """Log a login attempt to the database."""
        if HAS_DB_MODELS and self.db:
            try:
                attempt = LoginAttempt(
                    username=username,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    success=success,
                    failure_reason=failure_reason,
                )
                self.db.add(attempt)
                self.db.commit()
            except Exception as e:
                logger.error(f"Failed to log login attempt: {e}")

    def get_audit_log_from_db(
        self,
        user_id: int | None = None,
        event_type: str | None = None,
        event_category: str | None = None,
        success: bool | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """
        Get audit log entries from database with filtering.

        Args:
            user_id: Filter by user ID
            event_type: Filter by event type
            event_category: Filter by category (security, user, admin, trading, system)
            success: Filter by success status
            start_date: Filter from this date
            end_date: Filter until this date
            limit: Maximum entries to return
            offset: Pagination offset

        Returns:
            List of audit log entries as dictionaries
        """
        if not HAS_DB_MODELS or not self.db:
            # Fall back to in-memory
            return [
                {
                    "event_type": e.event_type,
                    "user_id": e.user_id,
                    "username": e.username,
                    "ip_address": e.ip_address,
                    "success": e.success,
                    "details": e.details,
                    "timestamp": e.timestamp.isoformat() if e.timestamp else None,
                }
                for e in self._audit_log[-limit:]
            ]

        try:
            query = self.db.query(AuditLog)

            if user_id is not None:
                query = query.filter(AuditLog.user_id == user_id)
            if event_type:
                query = query.filter(AuditLog.event_type == event_type)
            if event_category:
                query = query.filter(AuditLog.event_category == event_category)
            if success is not None:
                query = query.filter(AuditLog.success == success)
            if start_date:
                query = query.filter(AuditLog.timestamp >= start_date)
            if end_date:
                query = query.filter(AuditLog.timestamp <= end_date)

            entries = query.order_by(AuditLog.timestamp.desc()).offset(offset).limit(limit).all()

            return [entry.to_dict() for entry in entries]
        except Exception as e:
            logger.error(f"Failed to query audit log: {e}")
            return []

    def get_login_attempts(
        self,
        username: str | None = None,
        ip_address: str | None = None,
        success: bool | None = None,
        hours: int = 24,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Get recent login attempts with filtering."""
        if not HAS_DB_MODELS or not self.db:
            return []

        try:
            from datetime import timedelta

            cutoff = datetime.now(UTC) - timedelta(hours=hours)

            query = self.db.query(LoginAttempt).filter(LoginAttempt.attempted_at >= cutoff)

            if username:
                query = query.filter(LoginAttempt.username == username)
            if ip_address:
                query = query.filter(LoginAttempt.ip_address == ip_address)
            if success is not None:
                query = query.filter(LoginAttempt.success == success)

            attempts = query.order_by(LoginAttempt.attempted_at.desc()).limit(limit).all()

            return [
                {
                    "id": a.id,
                    "username": a.username,
                    "ip_address": a.ip_address,
                    "success": a.success,
                    "failure_reason": a.failure_reason,
                    "attempted_at": a.attempted_at.isoformat() if a.attempted_at else None,
                }
                for a in attempts
            ]
        except Exception as e:
            logger.error(f"Failed to query login attempts: {e}")
            return []


# Global auth service instance
_auth_service: AuthService | None = None


def get_auth_service(db_session: DBSession = None) -> AuthService:
    """Get the global auth service."""
    global _auth_service
    if _auth_service is None or db_session:
        _auth_service = AuthService(db_session=db_session)
    return _auth_service
