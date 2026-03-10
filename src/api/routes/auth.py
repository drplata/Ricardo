"""
Authentication API Routes

Provides endpoints for:
- User registration with jurisdiction selection
- Login with 2FA support
- Token refresh
- Password reset
- Email verification
- Session management
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.api.schemas import MessageResponse, MessageWithBackupCodesResponse, UserMeResponse
from src.auth.jwt_handler import TokenType, create_access_token, create_refresh_token, verify_token
from src.auth.password import check_password_strength, hash_password, verify_password
from src.auth.totp import TOTPManager
from src.database.models import Jurisdiction, User
from src.database.query_helpers import get_user_by_id
from src.services.audit_service import (
    AuditAction,
    AuditEventCategory,
    AuditEventSeverity,
    audit_log,
)
from src.services.email_service import generate_verification_token, get_email_service
from src.utils.logger import mask_email as _mask_email


def _record_login_attempt(
    db: Session,
    username: str,
    *,
    success: bool,
    ip_address: str | None = None,
    user_agent: str | None = None,
    failure_reason: str | None = None,
) -> None:
    """Persist a row in the login_attempts table for analytics & compliance."""
    try:
        from src.database.models import LoginAttempt

        attempt = LoginAttempt(
            username=username,
            ip_address=ip_address,
            user_agent=user_agent,
            success=success,
            failure_reason=failure_reason,
        )
        db.add(attempt)
        db.flush()
    except Exception:
        # Best-effort — never block login because of tracking
        logging.getLogger(__name__).debug("Failed to record login attempt", exc_info=True)


# Standardized error codes — see src.api.error_codes for the full catalogue.
# Other route modules should adopt AppError incrementally to provide the
# frontend with machine-readable error_code values.
from src.api.error_codes import AppError, ErrorCode
from src.utils.crypto import decrypt_totp_secret, encrypt_totp_secret, hash_token

logger = logging.getLogger(__name__)
router = APIRouter()


# =============================================================================
# SCHEMAS
# =============================================================================


class RegisterRequest(BaseModel):
    """User registration request."""

    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr
    password: str = Field(..., min_length=12)

    # Jurisdiction (required for v5.0)
    country_code: str = Field(
        ..., min_length=2, max_length=2, description="ISO 3166-1 alpha-2 country code"
    )
    jurisdiction: str = Field(default="us", description="Regulatory jurisdiction")

    # Optional profile
    first_name: str | None = Field(None, max_length=50)
    last_name: str | None = Field(None, max_length=50)

    # Terms acceptance
    accepted_terms: bool = Field(..., description="Must accept terms of service")

    @field_validator("country_code")
    @classmethod
    def validate_country_code(cls, v) -> str:
        return v.upper()

    @field_validator("jurisdiction")
    @classmethod
    def validate_jurisdiction(cls, v) -> str:
        valid = [j.value for j in Jurisdiction]
        if v.lower() not in valid:
            raise ValueError(f"Invalid jurisdiction. Must be one of: {valid}")
        return v.lower()


class RegisterResponse(BaseModel):
    """Registration response."""

    user_id: int
    username: str
    email: str
    jurisdiction: str
    message: str


class LoginRequest(BaseModel):
    """Login request. Accepts email or username field for compatibility."""

    email: EmailStr | None = Field(None, description="Email address")
    username: str | None = Field(None, description="Username or email (alternative to email field)")
    password: str
    totp_code: str | None = Field(None, min_length=6, max_length=6)

    def get_email(self) -> str | None:
        """Get email from either email or username field."""
        return self.email or self.username


class LoginResponse(BaseModel):
    """Login response with tokens."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    user: dict


class RefreshRequest(BaseModel):
    """Token refresh request."""

    refresh_token: str


class PasswordResetRequest(BaseModel):
    """Password reset request."""

    email: EmailStr


class PasswordResetConfirm(BaseModel):
    """Confirm password reset."""

    token: str
    new_password: str = Field(..., min_length=12)


class ChangePasswordRequest(BaseModel):
    """Change password request."""

    current_password: str
    new_password: str = Field(..., min_length=12)


class TOTPSetupResponse(BaseModel):
    """TOTP setup response."""

    secret: str
    provisioning_uri: str
    qr_code_base64: str | None
    backup_codes: list[str]


class TOTPVerifyRequest(BaseModel):
    """TOTP verification request."""

    code: str = Field(..., min_length=6, max_length=6)


class EmailVerifyRequest(BaseModel):
    """Email verification request."""

    token: str = Field(..., min_length=32)


class ResendVerificationRequest(BaseModel):
    """Resend verification email request."""

    email: EmailStr


# =============================================================================
# REGISTRATION
# =============================================================================


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("3/minute")
def register(
    request: Request,
    body: RegisterRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Register a new user account.

    Requires:
    - Unique username and email
    - Strong password (12+ chars, complexity requirements)
    - Country/jurisdiction selection for compliance
    - Terms acceptance
    """
    # Check terms acceptance
    if not body.accepted_terms:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="You must accept the terms of service"
        )

    # Check password strength
    strength = check_password_strength(body.password)
    if not strength.meets_requirements:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Password does not meet requirements",
                "feedback": strength.feedback,
                "score": strength.score,
            },
        )

    # Check if username exists
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Username already registered"
        )

    # Check if email exists
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    # Generate email verification token
    verification_token = generate_verification_token()

    # Create user
    user = User(
        username=body.username,
        email=body.email,
        password_hash=hash_password(body.password),
        first_name=body.first_name,
        last_name=body.last_name,
        country_code=body.country_code,
        jurisdiction=Jurisdiction(body.jurisdiction),
        accepted_terms_version="2026.02.01",
        is_active=True,
        email_verified=False,
        email_verification_token=hash_token(verification_token),
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    # Send verification email in background (avoid blocking SMTP I/O)
    email_service = get_email_service()
    background_tasks.add_task(
        email_service.send_verification_email,
        to_email=user.email,
        username=user.username,
        verification_token=verification_token,
    )

    logger.info(f"New user registered: {user.username} ({user.jurisdiction.value})")

    audit_log(
        category=AuditEventCategory.USER_MANAGEMENT,
        action=AuditAction.USER_CREATED,
        user_id=str(user.id),
        username=user.username,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={"jurisdiction": user.jurisdiction.value, "country_code": user.country_code},
    )

    return RegisterResponse(
        user_id=user.id,
        username=user.username,
        email=user.email,
        jurisdiction=user.jurisdiction.value,
        message="Registration successful. Please check your email to verify your account.",
    )


# =============================================================================
# EMAIL VERIFICATION
# =============================================================================


@router.post("/verify-email", response_model=MessageResponse)
@limiter.limit("5/minute")
def verify_email(
    request: Request,
    background_tasks: BackgroundTasks,
    body: EmailVerifyRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """
    Verify user's email address using the token from the verification email.
    """
    user = db.query(User).filter(User.email_verification_token == hash_token(body.token)).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification token"
        )

    if user.email_verified:
        return {"message": "Email already verified"}

    # Mark email as verified
    user.email_verified = True
    user.email_verification_token = None
    db.commit()

    # Send welcome email in background
    email_service = get_email_service()
    background_tasks.add_task(email_service.send_welcome_email, user.email, user.username)

    logger.info(f"Email verified for user: {user.username}")

    return {"message": "Email successfully verified. Welcome to Strategy Investor!"}


@router.post("/resend-verification", response_model=MessageResponse)
@limiter.limit("3/minute")
def resend_verification_email(
    request: Request,
    body: ResendVerificationRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """
    Resend email verification link.
    """
    user = db.query(User).filter(User.email == body.email).first()

    # Always return success to prevent email enumeration
    if user and not user.email_verified:
        # Generate new token
        verification_token = generate_verification_token()
        user.email_verification_token = hash_token(verification_token)
        db.commit()

        # Send verification email in background (avoid blocking SMTP I/O)
        email_service = get_email_service()
        background_tasks.add_task(
            email_service.send_verification_email,
            to_email=user.email,
            username=user.username,
            verification_token=verification_token,
        )
        logger.info(f"Verification email resend queued for: {_mask_email(user.email)}")

    return {"message": "If the email exists and is not verified, a verification link has been sent"}


# =============================================================================
# LOGIN
# =============================================================================


async def parse_login_request(request: Request) -> dict:
    """Parse login request from either JSON or form data."""
    content_type = request.headers.get("content-type", "")

    if "application/json" in content_type:
        try:
            body = await request.json()
            return {
                "email": body.get("email") or body.get("username"),
                "password": body.get("password"),
                "totp_code": body.get("totp_code"),
            }
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid JSON body")

    elif (
        "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type
    ):
        try:
            form = await request.form()
            return {
                "email": form.get("email") or form.get("username"),
                "password": form.get("password"),
                "totp_code": form.get("totp_code"),
            }
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid form data")

    else:
        raise HTTPException(
            status_code=400,
            detail="Content-Type must be application/json or application/x-www-form-urlencoded",
        )


@router.post("/login", response_model=LoginResponse)
@limiter.limit("5/minute")
async def login(
    request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
) -> dict[str, Any]:
    """
    Authenticate user and return tokens.
    Accepts both JSON body and form-urlencoded data.

    If 2FA is enabled, totp_code is required.
    """
    # Parse request based on content type
    login_data = await parse_login_request(request)
    email = login_data.get("email")
    password = login_data.get("password")
    totp_code = login_data.get("totp_code")

    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Email or username is required"
        )

    if not password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password is required")

    # Find user by email or username
    user = db.query(User).filter((User.email == email) | (User.username == email)).first()
    if not user:
        raise AppError(
            ErrorCode.AUTH_INVALID_CREDENTIALS,
            "Invalid email or password",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Check if account can login
    can_login, reason = user.can_login()
    if not can_login:
        raise AppError(
            ErrorCode.AUTH_ACCOUNT_LOCKED,
            reason,
            status_code=status.HTTP_423_LOCKED,
        )

    # Verify password
    if not verify_password(password, user.password_hash):
        # Increment failed attempts
        user.failed_login_attempts += 1
        client_ip = request.client.host if request.client else "unknown"
        logger.warning(
            "Login failed for user %s (attempt %d) from %s",
            user.username,
            user.failed_login_attempts,
            client_ip,
        )
        if user.failed_login_attempts >= 5:
            user.locked_until = datetime.now(UTC) + timedelta(minutes=15)
            logger.warning(
                "Account locked: %s after %d failed attempts from %s",
                user.username,
                user.failed_login_attempts,
                client_ip,
            )
        _record_login_attempt(
            db,
            user.username,
            success=False,
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent"),
            failure_reason="wrong_password",
        )
        db.commit()

        audit_log(
            category=AuditEventCategory.AUTHENTICATION,
            action=AuditAction.LOGIN_FAILURE,
            severity=AuditEventSeverity.WARNING,
            user_id=str(user.id),
            username=user.username,
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent"),
            details={
                "attempt": user.failed_login_attempts,
                "locked": bool(user.locked_until),
            },
            success=False,
            error_message="Invalid password",
        )

        raise AppError(
            ErrorCode.AUTH_INVALID_CREDENTIALS,
            "Invalid email or password",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Check 2FA if enabled
    if user.totp_enabled:
        if not totp_code:
            raise AppError(
                ErrorCode.AUTH_2FA_REQUIRED,
                "2FA code required",
                status_code=status.HTTP_401_UNAUTHORIZED,
                headers={"X-2FA-Required": "true"},
            )

        totp_manager = TOTPManager()
        if not totp_manager.verify_totp(decrypt_totp_secret(user.totp_secret), totp_code):
            # SEC-005: Fall back to backup code verification
            backup_valid = False
            if user.totp_backup_codes:
                backup_valid, used_code = totp_manager.verify_backup_code(
                    totp_code, user.totp_backup_codes
                )
                if backup_valid and used_code:
                    # Remove used backup code (one-time use)
                    user.totp_backup_codes = [c for c in user.totp_backup_codes if c != used_code]
                    db.flush()
            if not backup_valid:
                raise AppError(
                    ErrorCode.AUTH_2FA_INVALID_CODE,
                    "Invalid 2FA code",
                    status_code=status.HTTP_401_UNAUTHORIZED,
                )

    # Reset failed attempts and update last login
    user.failed_login_attempts = 0
    user.last_login = datetime.now(UTC)
    _record_login_attempt(
        db,
        user.username,
        success=True,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()

    audit_log(
        category=AuditEventCategory.AUTHENTICATION,
        action=AuditAction.LOGIN_SUCCESS,
        user_id=str(user.id),
        username=user.username,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={"2fa_used": user.totp_enabled},
    )

    # Generate tokens
    access_token = create_access_token(
        user_id=str(user.id), role=user.role, expires_delta=timedelta(minutes=30)
    )
    refresh_token = create_refresh_token(user_id=str(user.id), expires_delta=timedelta(days=7))

    # Send login alert email in background (non-blocking)
    try:
        client_ip = request.client.host if request.client else "unknown"
        user_agent = request.headers.get("user-agent", "")
        email_service = get_email_service()
        background_tasks.add_task(
            email_service.send_login_alert,
            to_email=user.email,
            username=user.username,
            ip_address=client_ip,
            device=user_agent[:100] if user_agent else None,
        )
    except Exception as e:
        logger.warning(f"Failed to queue login alert: {e}")

    logger.info(f"User logged in: {user.username}")

    return LoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=1800,  # 30 minutes
        user={
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_admin": user.is_admin,
            "is_super_admin": user.is_super_admin,
            "jurisdiction": user.jurisdiction.value if user.jurisdiction else "us",
            "trading_mode": user.trading_mode or "paper",
            "totp_enabled": user.totp_enabled,
        },
    )


@router.post("/login-form", response_model=LoginResponse)
@limiter.limit("5/minute")
async def login_form(
    request: Request,
    background_tasks: BackgroundTasks,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Authenticate user and return tokens (form-urlencoded).
    This endpoint is for OAuth2 compatible clients.
    Delegates to the main login handler to avoid logic duplication.
    """
    # Delegate to the unified login handler — it already parses form data
    return await login(request=request, background_tasks=background_tasks, db=db)


# =============================================================================
# TOKEN REFRESH
# =============================================================================


@router.post("/refresh", response_model=LoginResponse)
@limiter.limit("10/minute")
def refresh_token(
    request: Request, body: RefreshRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Refresh access token using refresh token."""
    payload = verify_token(body.refresh_token, TokenType.REFRESH)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token"
        )

    user = get_user_by_id(db, int(payload.sub))
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive"
        )

    # SEC-003: Blacklist old refresh token to prevent reuse
    try:
        from src.services.token_blacklist_service import get_blacklist_service

        blacklist = get_blacklist_service()
        # payload.exp is already a datetime (converted in TokenPayload.from_dict)
        expires_at = (
            payload.exp
            if isinstance(payload.exp, datetime)
            else datetime.fromtimestamp(payload.exp, tz=UTC)
        )
        blacklist.blacklist_token(payload.jti, expires_at, reason="token_rotation")
        logger.debug(f"Blacklisted rotated refresh token jti={payload.jti}")
    except Exception as e:
        # Log but don't block — rotation should still succeed
        logger.warning(f"Failed to blacklist rotated refresh token: {e}")

    # Generate new tokens
    access_token = create_access_token(
        user_id=str(user.id), role=user.role, expires_delta=timedelta(minutes=30)
    )
    new_refresh_token = create_refresh_token(user_id=str(user.id), expires_delta=timedelta(days=7))

    return LoginResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_in=1800,
        user={
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_admin": user.is_admin,
            "is_super_admin": user.is_super_admin,
            "jurisdiction": user.jurisdiction.value if user.jurisdiction else "us",
            "trading_mode": user.trading_mode or "paper",
            "totp_enabled": user.totp_enabled,
        },
    )


# =============================================================================
# LOGOUT
# =============================================================================


@router.post("/logout", response_model=MessageResponse)
@limiter.limit("100/minute")
def logout(request: Request, current_user: User = Depends(get_current_user)) -> dict[str, str]:
    """
    Logout user and invalidate current access token.

    The token is added to a blacklist to prevent reuse.
    """
    from src.services.token_blacklist_service import get_blacklist_service

    # Extract token from header
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]

        # Decode to get JTI and expiry
        payload = verify_token(token, TokenType.ACCESS)
        if payload and payload.jti:
            # Blacklist the token
            blacklist = get_blacklist_service()
            expires_at = (
                payload.exp
                if isinstance(payload.exp, datetime)
                else datetime.fromtimestamp(payload.exp, tz=UTC)
            )
            blacklist.blacklist_token(payload.jti, expires_at, reason="logout")

    logger.info(f"User logged out: {current_user.username}")

    audit_log(
        category=AuditEventCategory.AUTHENTICATION,
        action=AuditAction.LOGOUT,
        user_id=str(current_user.id),
        username=current_user.username,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    return {"message": "Successfully logged out"}


@router.post("/logout-all", response_model=MessageResponse)
@limiter.limit("100/minute")
def logout_all_devices(
    request: Request, current_user: User = Depends(get_current_user)
) -> dict[str, str]:
    """
    Logout user from all devices by revoking all tokens.

    Useful when:
    - User suspects account compromise
    - User wants to sign out everywhere
    """
    from src.services.token_blacklist_service import get_blacklist_service

    blacklist = get_blacklist_service()
    blacklist.revoke_user_tokens(current_user.id, reason="logout_all_devices")

    logger.info(f"User logged out from all devices: {current_user.username}")
    return {"message": "Successfully logged out from all devices"}


# =============================================================================
# PASSWORD MANAGEMENT
# =============================================================================


@router.post("/password/reset-request", response_model=MessageResponse)
@limiter.limit("3/minute")
def request_password_reset(
    request: Request,
    body: PasswordResetRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Request password reset email."""
    user = db.query(User).filter(User.email == body.email).first()

    # Always return success to prevent email enumeration
    if user:
        import secrets

        # Generate reset token
        reset_token = secrets.token_urlsafe(32)
        user.password_reset_token = hash_token(reset_token)
        user.password_reset_expires = datetime.now(UTC) + timedelta(hours=1)
        db.commit()

        # Send password reset email in background (avoid blocking SMTP I/O)
        email_service = get_email_service()
        background_tasks.add_task(
            email_service.send_password_reset_email,
            to_email=user.email,
            username=user.username,
            reset_token=reset_token,
        )
        logger.info(f"Password reset email queued for: {_mask_email(user.email)}")

    return {"message": "If the email exists, a reset link has been sent"}


@router.post("/password/reset-confirm", response_model=MessageResponse)
@limiter.limit("5/minute")
def confirm_password_reset(
    body: PasswordResetConfirm,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Confirm password reset with token."""
    user = db.query(User).filter(User.password_reset_token == hash_token(body.token)).first()

    if not user or not user.password_reset_expires:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token"
        )

    if datetime.now(UTC) > user.password_reset_expires:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired"
        )

    # Check password strength
    strength = check_password_strength(body.new_password)
    if not strength.meets_requirements:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Password does not meet requirements",
                "feedback": strength.feedback,
            },
        )

    # Update password
    user.password_hash = hash_password(body.new_password)
    user.password_reset_token = None
    user.password_reset_expires = None
    user.password_changed_at = datetime.now(UTC)
    db.commit()

    # SEC-006: Revoke all existing tokens after password reset
    try:
        from src.services.token_blacklist_service import get_blacklist_service

        get_blacklist_service().revoke_user_tokens(user.id, reason="password_reset")
    except Exception as e:
        logger.warning(f"Failed to revoke tokens after password reset: {e}")

    # Send password changed notification in background
    email_service = get_email_service()
    client_ip = request.client.host if request.client else None
    background_tasks.add_task(
        email_service.send_password_changed_email,
        to_email=user.email,
        username=user.username,
        ip_address=client_ip,
    )

    logger.info(f"Password reset completed for: {_mask_email(user.email)}")

    audit_log(
        category=AuditEventCategory.AUTHENTICATION,
        action=AuditAction.PASSWORD_RESET_REQUEST,
        user_id=str(user.id),
        username=user.username,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={"method": "token_reset"},
    )

    return {"message": "Password successfully reset"}


@router.post("/password/change", response_model=MessageResponse)
@limiter.limit("5/minute")
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Change password for authenticated user."""
    if not verify_password(body.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect"
        )

    # Check password strength
    strength = check_password_strength(body.new_password)
    if not strength.meets_requirements:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Password does not meet requirements",
                "feedback": strength.feedback,
            },
        )

    current_user.password_hash = hash_password(body.new_password)
    current_user.password_changed_at = datetime.now(UTC)
    db.commit()

    # SEC-006: Revoke all existing tokens after password change
    try:
        from src.services.token_blacklist_service import get_blacklist_service

        get_blacklist_service().revoke_user_tokens(current_user.id, reason="password_change")
    except Exception as e:
        logger.warning(f"Failed to revoke tokens after password change: {e}")

    audit_log(
        category=AuditEventCategory.AUTHENTICATION,
        action=AuditAction.PASSWORD_CHANGE,
        user_id=str(current_user.id),
        username=current_user.username,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    # Send password changed notification in background
    email_service = get_email_service()
    client_ip = request.client.host if request.client else None
    background_tasks.add_task(
        email_service.send_password_changed_email,
        to_email=current_user.email,
        username=current_user.username,
        ip_address=client_ip,
    )

    return {"message": "Password successfully changed"}


# =============================================================================
# 2FA MANAGEMENT
# =============================================================================


@router.post("/2fa/setup", response_model=TOTPSetupResponse)
@limiter.limit("5/minute")
def setup_2fa(
    request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Initialize 2FA setup. Returns secret and QR code."""
    if current_user.totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="2FA is already enabled"
        )

    totp_manager = TOTPManager()
    setup = totp_manager.setup_totp(
        user_id=current_user.id, username=current_user.username, email=current_user.email
    )

    # Store pending secret (not enabled until verified)
    current_user.totp_secret_pending = encrypt_totp_secret(setup.secret)
    db.commit()

    return TOTPSetupResponse(
        secret=setup.secret,
        provisioning_uri=setup.provisioning_uri,
        qr_code_base64=setup.qr_code_base64,
        backup_codes=setup.backup_codes,
    )


@router.post("/2fa/enable", response_model=MessageWithBackupCodesResponse)
@limiter.limit("5/minute")
def enable_2fa(
    body: TOTPVerifyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Verify TOTP code and enable 2FA."""
    if not current_user.totp_secret_pending:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="2FA setup not initiated. Call /2fa/setup first.",
        )

    totp_manager = TOTPManager()
    if not totp_manager.verify_totp(
        decrypt_totp_secret(current_user.totp_secret_pending), body.code
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification code"
        )

    current_user.totp_secret = encrypt_totp_secret(
        decrypt_totp_secret(current_user.totp_secret_pending)
    )
    current_user.totp_secret_pending = None
    current_user.totp_enabled = True
    current_user.totp_enabled_at = datetime.now(UTC)

    # Generate backup codes — store hashes, return plaintext once
    plaintext_codes, hashed_codes = totp_manager.generate_backup_codes()
    current_user.totp_backup_codes = hashed_codes

    db.commit()

    logger.info(f"2FA enabled for user: {current_user.username}")

    audit_log(
        category=AuditEventCategory.AUTHENTICATION,
        action=AuditAction.MFA_ENABLED,
        user_id=str(current_user.id),
        username=current_user.username,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={"backup_codes_generated": len(plaintext_codes)},
    )

    return {"message": "2FA successfully enabled", "backup_codes": plaintext_codes}


@router.post("/2fa/disable", response_model=MessageResponse)
@limiter.limit("5/minute")
def disable_2fa(
    body: TOTPVerifyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Disable 2FA (requires valid TOTP code)."""
    if not current_user.totp_enabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="2FA is not enabled")

    totp_manager = TOTPManager()
    if not totp_manager.verify_totp(decrypt_totp_secret(current_user.totp_secret), body.code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification code"
        )

    current_user.totp_secret = None
    current_user.totp_enabled = False
    current_user.totp_backup_codes = None
    db.commit()

    logger.info(f"2FA disabled for user: {current_user.username}")

    audit_log(
        category=AuditEventCategory.AUTHENTICATION,
        action=AuditAction.MFA_DISABLED,
        severity=AuditEventSeverity.WARNING,
        user_id=str(current_user.id),
        username=current_user.username,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    return {"message": "2FA successfully disabled"}


# =============================================================================
# SESSION INFO
# =============================================================================


@router.get("/me", response_model=UserMeResponse)
@limiter.limit("100/minute")
def get_current_user_info(
    request: Request, current_user: User = Depends(get_current_user)
) -> dict[str, Any]:
    """Get current authenticated user info."""
    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "role": current_user.role,
        "is_admin": current_user.is_admin,
        "is_super_admin": current_user.is_super_admin,
        "first_name": current_user.first_name,
        "last_name": current_user.last_name,
        "jurisdiction": current_user.jurisdiction.value if current_user.jurisdiction else "us",
        "country_code": current_user.country_code,
        "trading_mode": current_user.trading_mode or "paper",
        "totp_enabled": current_user.totp_enabled,
        "risk_tolerance": current_user.risk_tolerance.value
        if current_user.risk_tolerance
        else "moderate",
        "investment_goal": current_user.investment_goal.value
        if current_user.investment_goal
        else "wealth_building",
        "esg_preference": current_user.esg_preference,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
    }
