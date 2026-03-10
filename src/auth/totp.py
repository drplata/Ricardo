"""
TOTP (Time-based One-Time Password) Module

Implements RFC 6238 TOTP for two-factor authentication.
Compatible with Google Authenticator, Authy, Microsoft Authenticator, etc.

Security features:
- HMAC-SHA1 based (industry standard)
- 30-second time windows
- Rate limiting on verification attempts
- Backup codes for recovery
"""

import base64
import hashlib
import hmac
import logging
import secrets
import struct
import time
from dataclasses import dataclass
from io import BytesIO

from src.auth.password import hash_password, verify_password

try:
    import pyotp

    PYOTP_AVAILABLE = True
except ImportError:
    PYOTP_AVAILABLE = False

try:
    import qrcode

    QRCODE_AVAILABLE = True
except ImportError:
    QRCODE_AVAILABLE = False

logger = logging.getLogger(__name__)


@dataclass
class TOTPSetup:
    """TOTP setup data for a user."""

    secret: str  # Base32 encoded secret
    provisioning_uri: str  # otpauth:// URI
    qr_code_base64: str | None  # QR code as base64 image
    backup_codes: list[str]  # Plaintext codes — show once, never store
    backup_codes_hashed: list[str] | None = None  # SHA-256 hashes — store these


class TOTPManager:
    """
    Manages TOTP-based two-factor authentication.

    Uses HMAC-SHA1 with 30-second windows (standard).
    Compatible with all major authenticator apps.
    """

    # TOTP parameters
    DIGITS = 6  # Number of digits in OTP
    INTERVAL = 30  # Time window in seconds
    ALGORITHM = "SHA1"  # HMAC algorithm

    # Verification settings
    VALID_WINDOW = 1  # Accept codes from ±1 time window
    MAX_ATTEMPTS = 5  # Max failed attempts before lockout
    LOCKOUT_SECONDS = 300  # Lockout duration (5 minutes)

    # Backup codes
    NUM_BACKUP_CODES = 10
    BACKUP_CODE_LENGTH = 8

    def __init__(
        self, issuer: str = "Robo-Advisor", digits: int = DIGITS, interval: int = INTERVAL
    ):
        """
        Initialize TOTP manager.

        Args:
            issuer: Application name shown in authenticator apps
            digits: Number of digits in OTP (default 6)
            interval: Time window in seconds (default 30)
        """
        self.issuer = issuer
        self.digits = digits
        self.interval = interval

        # Redis-backed failed attempt tracking (survives restarts)
        self._redis = None
        try:
            from src.core.redis_pool import get_redis

            self._redis = get_redis()
        except Exception:
            logger.debug("Redis unavailable for TOTP rate limiting, using in-memory fallback")

        # In-memory fallback (user_id -> (attempts, lockout_until))
        self._failed_attempts: dict[int, tuple[int, float]] = {}

    def generate_secret(self, length: int = 32) -> str:
        """
        Generate a cryptographically secure TOTP secret.

        Args:
            length: Number of bytes (will be base32 encoded)

        Returns:
            Base32 encoded secret
        """
        secret_bytes = secrets.token_bytes(length)
        return base64.b32encode(secret_bytes).decode("utf-8").rstrip("=")

    @staticmethod
    def _hash_backup_code(code: str) -> str:
        """Hash a backup code using Argon2id (same KDF as passwords)."""
        normalised = code.upper().replace(" ", "").replace("-", "")
        return hash_password(normalised)

    def generate_backup_codes(
        self, count: int = NUM_BACKUP_CODES, length: int = BACKUP_CODE_LENGTH
    ) -> tuple[list[str], list[str]]:
        """
        Generate one-time backup codes.

        These are used when the user loses access to their authenticator.
        Each code can only be used once.

        Args:
            count: Number of backup codes to generate
            length: Length of each code

        Returns:
            Tuple of (plaintext_codes, hashed_codes).
            Show plaintext to the user once; store only hashed.
        """
        plaintext_codes: list[str] = []
        hashed_codes: list[str] = []
        for _ in range(count):
            code = "".join(str(secrets.randbelow(10)) for _ in range(length))
            formatted = f"{code[:4]}-{code[4:]}"
            plaintext_codes.append(formatted)
            hashed_codes.append(self._hash_backup_code(formatted))
        return plaintext_codes, hashed_codes

    def setup_totp(self, user_id: int, username: str, email: str = None) -> TOTPSetup:
        """
        Set up TOTP for a user.

        Args:
            user_id: User's database ID
            username: User's username
            email: User's email (optional, used in URI)

        Returns:
            TOTPSetup with secret, URI, QR code, and backup codes
        """
        # Generate secret
        secret = self.generate_secret()

        # Create provisioning URI
        account_name = email or username

        if PYOTP_AVAILABLE:
            totp = pyotp.TOTP(secret, digits=self.digits, interval=self.interval)
            uri = totp.provisioning_uri(name=account_name, issuer_name=self.issuer)
        else:
            # Manual URI construction
            uri = (
                f"otpauth://totp/{self.issuer}:{account_name}"
                f"?secret={secret}&issuer={self.issuer}"
                f"&digits={self.digits}&period={self.interval}"
            )

        # Generate QR code
        qr_base64 = None
        if QRCODE_AVAILABLE:
            try:
                qr = qrcode.QRCode(
                    version=1,
                    error_correction=qrcode.constants.ERROR_CORRECT_L,
                    box_size=10,
                    border=4,
                )
                qr.add_data(uri)
                qr.make(fit=True)

                img = qr.make_image(fill_color="black", back_color="white")
                buffer = BytesIO()
                img.save(buffer, format="PNG")
                qr_base64 = base64.b64encode(buffer.getvalue()).decode()
            except Exception as e:
                logger.warning(f"Failed to generate QR code: {e}")

        # Generate backup codes — plaintext shown once, hashed stored
        plaintext_codes, hashed_codes = self.generate_backup_codes()

        logger.info(f"TOTP setup initiated for user {username} (ID: {user_id})")

        return TOTPSetup(
            secret=secret,
            provisioning_uri=uri,
            qr_code_base64=qr_base64,
            backup_codes=plaintext_codes,
            backup_codes_hashed=hashed_codes,
        )

    def verify_totp(self, secret: str, code: str, user_id: int = None) -> bool:
        """
        Verify a TOTP code.

        Args:
            secret: User's TOTP secret (base32 encoded)
            code: Code entered by user
            user_id: User ID for rate limiting (optional)

        Returns:
            True if code is valid
        """
        # Check rate limiting
        if user_id:
            if self._is_locked_out(user_id):
                logger.warning(f"User {user_id} is locked out from TOTP verification")
                return False

        # Clean up code (remove spaces and dashes)
        code = code.replace(" ", "").replace("-", "")

        if len(code) != self.digits:
            if user_id:
                self._record_failed_attempt(user_id)
            return False

        try:
            if PYOTP_AVAILABLE:
                totp = pyotp.TOTP(secret, digits=self.digits, interval=self.interval)
                is_valid = totp.verify(code, valid_window=self.VALID_WINDOW)
            else:
                is_valid = self._verify_totp_manual(secret, code)

            if is_valid:
                if user_id:
                    self._clear_failed_attempts(user_id)
                return True
            else:
                if user_id:
                    self._record_failed_attempt(user_id)
                return False

        except Exception as e:
            logger.error(f"TOTP verification error: {e}")
            if user_id:
                self._record_failed_attempt(user_id)
            return False

    def verify_backup_code(self, code: str, stored_codes: list[str]) -> tuple[bool, str | None]:
        """
        Verify a backup code against stored Argon2id hashes.

        Args:
            code: Code entered by user (plaintext)
            stored_codes: List of Argon2id-hashed backup codes

        Returns:
            Tuple of (is_valid, hash_to_remove)
        """
        normalised = code.upper().replace(" ", "").replace("-", "")

        for stored in stored_codes:
            try:
                if verify_password(normalised, stored):
                    return True, stored
            except Exception:
                continue

        return False, None

    def get_current_totp(self, secret: str) -> str:
        """
        Get the current TOTP code (for testing/display).

        Args:
            secret: TOTP secret

        Returns:
            Current TOTP code
        """
        if PYOTP_AVAILABLE:
            totp = pyotp.TOTP(secret, digits=self.digits, interval=self.interval)
            return totp.now()
        else:
            return self._generate_totp_manual(secret)

    def _verify_totp_manual(self, secret: str, code: str) -> bool:
        """Manual TOTP verification (fallback without pyotp)."""
        current_time = int(time.time())

        for offset in range(-self.VALID_WINDOW, self.VALID_WINDOW + 1):
            time_counter = (current_time // self.interval) + offset
            expected = self._generate_totp_at(secret, time_counter)
            if secrets.compare_digest(code, expected):
                return True

        return False

    def _generate_totp_manual(self, secret: str) -> str:
        """Manual TOTP generation (fallback without pyotp)."""
        time_counter = int(time.time()) // self.interval
        return self._generate_totp_at(secret, time_counter)

    def _generate_totp_at(self, secret: str, time_counter: int) -> str:
        """Generate TOTP at a specific time counter."""
        # Decode secret
        secret_bytes = base64.b32decode(secret + "=" * (-len(secret) % 8))

        # Pack time counter
        time_bytes = struct.pack(">Q", time_counter)

        # Generate HMAC
        hmac_hash = hmac.new(secret_bytes, time_bytes, hashlib.sha1).digest()

        # Dynamic truncation
        offset = hmac_hash[-1] & 0x0F
        truncated = struct.unpack(">I", hmac_hash[offset : offset + 4])[0]
        truncated &= 0x7FFFFFFF

        # Generate OTP
        otp = truncated % (10**self.digits)
        return str(otp).zfill(self.digits)

    def _redis_key(self, user_id: int) -> str:
        return f"totp:attempts:{user_id}"

    def _is_locked_out(self, user_id: int) -> bool:
        """Check if user is locked out (Redis-backed with in-memory fallback)."""
        if self._redis:
            try:
                key = self._redis_key(user_id)
                lockout = self._redis.get(f"{key}:lockout")
                if lockout and time.time() < float(lockout):
                    return True
                if lockout and time.time() >= float(lockout):
                    self._redis.delete(f"{key}:count", f"{key}:lockout")
                return False
            except Exception:
                pass  # Fall through to in-memory

        if user_id not in self._failed_attempts:
            return False

        attempts, lockout_until = self._failed_attempts[user_id]

        if lockout_until and time.time() < lockout_until:
            return True

        if lockout_until and time.time() >= lockout_until:
            del self._failed_attempts[user_id]

        return False

    def _record_failed_attempt(self, user_id: int):
        """Record a failed verification attempt (Redis-backed with in-memory fallback)."""
        if self._redis:
            try:
                key = self._redis_key(user_id)
                attempts = self._redis.incr(f"{key}:count")
                self._redis.expire(f"{key}:count", self.LOCKOUT_SECONDS + 60)

                if attempts >= self.MAX_ATTEMPTS:
                    lockout_until = time.time() + self.LOCKOUT_SECONDS
                    self._redis.set(
                        f"{key}:lockout",
                        str(lockout_until),
                        ex=self.LOCKOUT_SECONDS + 60,
                    )
                    logger.warning(
                        f"User {user_id} locked out from TOTP for {self.LOCKOUT_SECONDS} seconds"
                    )
                return
            except Exception:
                pass  # Fall through to in-memory

        attempts, _ = self._failed_attempts.get(user_id, (0, None))
        attempts += 1

        lockout_until = None
        if attempts >= self.MAX_ATTEMPTS:
            lockout_until = time.time() + self.LOCKOUT_SECONDS
            logger.warning(
                f"User {user_id} locked out from TOTP for {self.LOCKOUT_SECONDS} seconds"
            )

        self._failed_attempts[user_id] = (attempts, lockout_until)

    def _clear_failed_attempts(self, user_id: int):
        """Clear failed attempts after successful verification."""
        if self._redis:
            try:
                key = self._redis_key(user_id)
                self._redis.delete(f"{key}:count", f"{key}:lockout")
                return
            except Exception:
                pass  # Fall through to in-memory

        self._failed_attempts.pop(user_id, None)


# Global TOTP manager
_totp_manager: TOTPManager | None = None


def get_totp_manager() -> TOTPManager:
    """Get the global TOTP manager."""
    global _totp_manager
    if _totp_manager is None:
        _totp_manager = TOTPManager()
    return _totp_manager


def generate_totp_secret() -> str:
    """Generate a TOTP secret."""
    return get_totp_manager().generate_secret()


def verify_totp(secret: str, code: str, user_id: int = None) -> bool:
    """Verify a TOTP code."""
    return get_totp_manager().verify_totp(secret, code, user_id)


def get_totp_qr_code(user_id: int, username: str, email: str = None) -> TOTPSetup:
    """Set up TOTP and get QR code."""
    return get_totp_manager().setup_totp(user_id, username, email)
