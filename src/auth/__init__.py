"""
Authentication Module

Provides enterprise-grade authentication with:
- Argon2id password hashing (PHC winner)
- JWT access/refresh tokens
- TOTP-based 2FA
- Role-based access control (RBAC)
- Session management
- Audit logging
"""

from .jwt_handler import (
    JWTHandler,
    TokenPayload,
    TokenType,
    create_access_token,
    create_refresh_token,
    verify_token,
)
from .password import (
    PasswordHasher,
    check_password_strength,
    generate_temp_password,
    hash_password,
    verify_password,
)
from .rbac import Permission, Role, RoleManager, require_permission, require_role
from .service import AuthResult, AuthService, LoginResult, RegistrationResult
from .session import (
    Session,
    SessionManager,
    create_session,
    get_current_session,
    invalidate_session,
)
from .totp import TOTPManager, generate_totp_secret, get_totp_qr_code, verify_totp

__all__ = [
    # Password
    "PasswordHasher",
    "hash_password",
    "verify_password",
    "check_password_strength",
    "generate_temp_password",
    # JWT
    "JWTHandler",
    "TokenType",
    "TokenPayload",
    "create_access_token",
    "create_refresh_token",
    "verify_token",
    # Session
    "SessionManager",
    "Session",
    "create_session",
    "get_current_session",
    "invalidate_session",
    # TOTP
    "TOTPManager",
    "generate_totp_secret",
    "verify_totp",
    "get_totp_qr_code",
    # RBAC
    "Role",
    "Permission",
    "RoleManager",
    "require_permission",
    "require_role",
    # Service
    "AuthService",
    "AuthResult",
    "LoginResult",
    "RegistrationResult",
]
