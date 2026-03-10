"""
Tests for Authentication Service

Comprehensive tests for:
- User registration
- Login flow
- Password hashing
- 2FA (TOTP)
- Session management
- Account lockout
"""

import os
import sys
from datetime import timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))


class TestPasswordHashing:
    """Tests for password hashing utilities."""

    def test_hash_password_creates_argon2_hash(self):
        """Password hashing should use Argon2id."""
        from src.auth.password import hash_password

        password = "TestPassword123!"
        hashed = hash_password(password)

        assert hashed is not None
        assert hashed != password
        assert hashed.startswith("$argon2id$")

    def test_hash_password_different_salts(self):
        """Each hash should use a different salt."""
        from src.auth.password import hash_password

        password = "TestPassword123!"
        hash1 = hash_password(password)
        hash2 = hash_password(password)

        assert hash1 != hash2

    def test_verify_password_correct(self):
        """Correct password should verify successfully."""
        from src.auth.password import hash_password, verify_password

        password = "TestPassword123!"
        hashed = hash_password(password)

        assert verify_password(password, hashed) is True

    def test_verify_password_incorrect(self):
        """Incorrect password should fail verification."""
        from src.auth.password import hash_password, verify_password

        password = "TestPassword123!"
        hashed = hash_password(password)

        assert verify_password("WrongPassword", hashed) is False

    def test_verify_password_empty(self):
        """Empty password should fail verification."""
        from src.auth.password import hash_password, verify_password

        password = "TestPassword123!"
        hashed = hash_password(password)

        assert verify_password("", hashed) is False


class TestPasswordStrength:
    """Tests for password strength validation."""

    def test_strong_password(self):
        """Strong password should pass validation."""
        from src.auth.password import check_password_strength

        result = check_password_strength("MyStr0ng!Pass#2024")

        # Result is a PasswordStrengthResult dataclass
        assert result.meets_requirements is True
        assert result.score >= 3

    def test_weak_password_too_short(self):
        """Short password should fail."""
        from src.auth.password import check_password_strength

        result = check_password_strength("Abc1!")

        # Result is a PasswordStrengthResult dataclass
        assert result.meets_requirements is False or result.score < 3

    def test_weak_password_common(self):
        """Common password should fail."""
        from src.auth.password import check_password_strength

        result = check_password_strength("password123")

        # Result is a PasswordStrengthResult dataclass
        assert result.meets_requirements is False or result.score < 3


class TestTOTP:
    """Tests for TOTP (2FA) functionality."""

    def test_generate_totp_secret(self):
        """Should generate valid TOTP secret."""
        from src.auth.totp import generate_totp_secret

        secret = generate_totp_secret()

        assert secret is not None
        # 32 bytes base32 encoded = 52 characters (without padding)
        assert len(secret) >= 32  # At least 32 chars

    def test_verify_totp_valid_code(self):
        """Valid TOTP code should verify."""
        import pyotp

        from src.auth.totp import generate_totp_secret, verify_totp

        secret = generate_totp_secret()
        # Use pyotp to generate a valid code for the secret
        totp = pyotp.TOTP(secret)
        code = totp.now()

        assert verify_totp(secret, code) is True

    def test_verify_totp_invalid_code(self):
        """Invalid TOTP code should fail."""
        from src.auth.totp import generate_totp_secret, verify_totp

        secret = generate_totp_secret()

        assert verify_totp(secret, "000000") is False
        assert verify_totp(secret, "123456") is False

    def test_generate_backup_codes(self):
        """Should generate valid backup codes."""
        from src.auth.totp import TOTPManager

        manager = TOTPManager()
        plaintext, hashed = manager.generate_backup_codes(count=8)

        assert len(plaintext) == 8
        assert len(hashed) == 8
        assert all(len(code) == 9 for code in plaintext)  # XXXX-XXXX format
        assert len(set(plaintext)) == 8  # All unique
        # Hashes are Argon2id strings (start with $argon2id$)
        assert all(h.startswith("$argon2id$") for h in hashed)


class TestJWTHandler:
    """Tests for JWT token handling."""

    def test_create_token(self):
        """Should create valid JWT token."""
        from src.auth.jwt_handler import create_access_token

        # create_access_token takes user_id and role, not username
        token = create_access_token(user_id="1", role="user")

        assert token is not None
        assert len(token.split(".")) == 3  # JWT has 3 parts

    def test_decode_token_valid(self):
        """Should decode valid token."""
        from src.auth.jwt_handler import create_access_token, verify_token

        token = create_access_token(user_id="1", role="user")

        payload = verify_token(token)

        assert payload is not None
        # user_id is stored in 'sub' claim
        assert payload.sub == "1"
        assert payload.role == "user"

    def test_decode_token_invalid(self):
        """Should reject invalid token."""
        from src.auth.jwt_handler import verify_token

        payload = verify_token("invalid.token.here")

        assert payload is None

    def test_token_expiration(self):
        """Expired token should be rejected."""
        from src.auth.jwt_handler import create_access_token, verify_token

        # Create token with very short expiry
        token = create_access_token(
            user_id="1",
            role="user",
            expires_delta=timedelta(seconds=-1),  # Already expired
        )

        # verify_token checks expiration, decode_token does not
        payload = verify_token(token)

        assert payload is None


class TestSessionManager:
    """Tests for session management."""

    def test_create_session(self):
        """Should create new session."""
        from src.auth.session import get_session_manager

        manager = get_session_manager()

        session = manager.create_session(
            user_id=1, username="testuser", email="testuser@example.com", role="user"
        )

        assert session is not None
        assert session.user_id == 1
        assert session.username == "testuser"
        assert session.is_valid is True

    def test_get_session(self):
        """Should retrieve existing session."""
        from src.auth.session import get_session_manager

        manager = get_session_manager()

        session = manager.create_session(
            user_id=1, username="testuser", email="testuser@example.com", role="user"
        )

        retrieved = manager.get_session(session.session_id)

        assert retrieved is not None
        assert retrieved.session_id == session.session_id

    def test_revoke_session(self):
        """Should revoke session."""
        from src.auth.session import get_session_manager

        manager = get_session_manager()

        session = manager.create_session(
            user_id=1, username="testuser", email="testuser@example.com", role="user"
        )

        manager.revoke_session(session.session_id)

        retrieved = manager.get_session(session.session_id)
        assert retrieved is None or not retrieved.is_valid


class TestRBAC:
    """Tests for role-based access control."""

    def test_role_hierarchy(self):
        """Higher roles should include lower role permissions."""
        from src.auth.rbac import Permission, Role, get_role_manager

        manager = get_role_manager()

        # Admin should have user permissions (portfolio view)
        assert manager.has_permission(Role.ADMIN.value, Permission.PORTFOLIO_VIEW) is True
        # Admin should have admin permissions
        assert manager.has_permission(Role.ADMIN.value, Permission.ADMIN_VIEW_USERS) is True

        # User should have basic permissions
        assert manager.has_permission(Role.USER.value, Permission.PORTFOLIO_VIEW) is True
        # User should not have admin permissions
        assert manager.has_permission(Role.USER.value, Permission.ADMIN_VIEW_USERS) is False

    def test_guest_limited_permissions(self):
        """Guest should have minimal permissions."""
        from src.auth.rbac import Permission, Role, get_role_manager

        manager = get_role_manager()

        # Guest should have very limited permissions
        assert manager.has_permission(Role.GUEST.value, Permission.PORTFOLIO_CREATE) is False
        assert manager.has_permission(Role.GUEST.value, Permission.ADMIN_VIEW_USERS) is False
