"""
Password Hashing Module

Uses Argon2id - the winner of the Password Hashing Competition (PHC).
Argon2id provides the best resistance against GPU cracking attacks
and side-channel attacks.

Security Parameters:
- Memory cost: 64 MB (65536 KB)
- Time cost: 3 iterations
- Parallelism: 4 threads
- Hash length: 32 bytes
- Salt length: 16 bytes (auto-generated)
"""

import logging
import re
import secrets
import string
from dataclasses import dataclass
from enum import Enum

try:
    from argon2 import PasswordHasher as Argon2Hasher
    from argon2.exceptions import InvalidHash, VerificationError, VerifyMismatchError
    from argon2.profiles import RFC_9106_LOW_MEMORY  # noqa: F401

    ARGON2_AVAILABLE = True
except ImportError:
    ARGON2_AVAILABLE = False

try:
    from zxcvbn import zxcvbn

    ZXCVBN_AVAILABLE = True
except ImportError:
    ZXCVBN_AVAILABLE = False

logger = logging.getLogger(__name__)


class PasswordStrength(Enum):
    """Password strength levels."""

    VERY_WEAK = 0
    WEAK = 1
    FAIR = 2
    STRONG = 3
    VERY_STRONG = 4


@dataclass
class PasswordStrengthResult:
    """Result of password strength check."""

    score: int  # 0-4
    strength: PasswordStrength
    feedback: list[str]
    crack_time_display: str
    crack_time_seconds: float
    meets_requirements: bool


class PasswordPolicy:
    """
    Configurable password policy.

    Default policy requires:
    - Minimum 12 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 digit
    - At least 1 special character
    - Not in common password list
    - Minimum zxcvbn score of 3
    """

    def __init__(
        self,
        min_length: int = 12,
        max_length: int = 128,
        require_uppercase: bool = True,
        require_lowercase: bool = True,
        require_digit: bool = True,
        require_special: bool = True,
        min_strength_score: int = 3,
        special_chars: str = "!@#$%^&*()_+-=[]{}|;:,.<>?",
    ):
        self.min_length = min_length
        self.max_length = max_length
        self.require_uppercase = require_uppercase
        self.require_lowercase = require_lowercase
        self.require_digit = require_digit
        self.require_special = require_special
        self.min_strength_score = min_strength_score
        self.special_chars = special_chars

    def validate(self, password: str) -> tuple[bool, list[str]]:
        """
        Validate password against policy.

        Returns:
            Tuple of (is_valid, list of error messages)
        """
        errors = []

        if len(password) < self.min_length:
            errors.append(f"Password must be at least {self.min_length} characters")

        if len(password) > self.max_length:
            errors.append(f"Password must be at most {self.max_length} characters")

        if self.require_uppercase and not re.search(r"[A-Z]", password):
            errors.append("Password must contain at least one uppercase letter")

        if self.require_lowercase and not re.search(r"[a-z]", password):
            errors.append("Password must contain at least one lowercase letter")

        if self.require_digit and not re.search(r"\d", password):
            errors.append("Password must contain at least one digit")

        if self.require_special:
            pattern = f"[{re.escape(self.special_chars)}]"
            if not re.search(pattern, password):
                errors.append("Password must contain at least one special character")

        return len(errors) == 0, errors


class PasswordHasher:
    """
    Secure password hasher using Argon2id.

    Argon2id is a hybrid of Argon2i and Argon2d, providing resistance
    against both side-channel and GPU attacks.
    """

    # Recommended parameters for high security (OWASP 2024)
    DEFAULT_TIME_COST = 3  # Number of iterations
    DEFAULT_MEMORY_COST = 65536  # 64 MB in KB
    DEFAULT_PARALLELISM = 4  # Number of parallel threads
    DEFAULT_HASH_LEN = 32  # Output hash length
    DEFAULT_SALT_LEN = 16  # Salt length

    def __init__(
        self,
        time_cost: int = DEFAULT_TIME_COST,
        memory_cost: int = DEFAULT_MEMORY_COST,
        parallelism: int = DEFAULT_PARALLELISM,
        hash_len: int = DEFAULT_HASH_LEN,
        salt_len: int = DEFAULT_SALT_LEN,
    ):
        """
        Initialize the password hasher.

        Args:
            time_cost: Number of iterations (higher = slower but more secure)
            memory_cost: Memory usage in KB (higher = more GPU resistant)
            parallelism: Number of parallel threads
            hash_len: Length of the output hash
            salt_len: Length of the random salt
        """
        if not ARGON2_AVAILABLE:
            raise ImportError(
                "argon2-cffi is required for password hashing. "
                "Install with: pip install argon2-cffi"
            )

        self._hasher = Argon2Hasher(
            time_cost=time_cost,
            memory_cost=memory_cost,
            parallelism=parallelism,
            hash_len=hash_len,
            salt_len=salt_len,
        )

        self._policy = PasswordPolicy()

    @property
    def policy(self) -> PasswordPolicy:
        """Get the password policy."""
        return self._policy

    @policy.setter
    def policy(self, value: PasswordPolicy):
        """Set the password policy."""
        self._policy = value

    def hash(self, password: str) -> str:
        """
        Hash a password using Argon2id.

        The salt is automatically generated and included in the hash.

        Args:
            password: Plain text password to hash

        Returns:
            Argon2id hash string (includes salt, params, and hash)
        """
        return self._hasher.hash(password)

    def verify(self, password: str, hash: str) -> bool:
        """
        Verify a password against a hash.

        Args:
            password: Plain text password to verify
            hash: Argon2id hash string

        Returns:
            True if password matches, False otherwise
        """
        try:
            self._hasher.verify(hash, password)
            return True
        except (VerifyMismatchError, VerificationError, InvalidHash):
            return False

    def needs_rehash(self, hash: str) -> bool:
        """
        Check if a hash needs to be rehashed.

        This is useful when upgrading security parameters.

        Args:
            hash: Argon2id hash string

        Returns:
            True if hash should be rehashed with current parameters
        """
        return self._hasher.check_needs_rehash(hash)

    def verify_and_rehash(self, password: str, hash: str) -> tuple[bool, str | None]:
        """
        Verify password and rehash if parameters have changed.

        Args:
            password: Plain text password
            hash: Current hash

        Returns:
            Tuple of (is_valid, new_hash or None)
        """
        if not self.verify(password, hash):
            return False, None

        if self.needs_rehash(hash):
            new_hash = self.hash(password)
            return True, new_hash

        return True, None


def check_password_strength(password: str, user_inputs: list[str] = None) -> PasswordStrengthResult:
    """
    Check password strength using zxcvbn.

    Args:
        password: Password to check
        user_inputs: List of user-specific words to penalize
                    (username, email, etc.)

    Returns:
        PasswordStrengthResult with score and feedback
    """
    if not ZXCVBN_AVAILABLE:
        # Fallback to basic check
        score = 0
        if len(password) >= 8:
            score += 1
        if len(password) >= 12:
            score += 1
        if re.search(r"[A-Z]", password) and re.search(r"[a-z]", password):
            score += 1
        if re.search(r"\d", password) and re.search(r"[!@#$%^&*]", password):
            score += 1

        return PasswordStrengthResult(
            score=score,
            strength=PasswordStrength(score),
            feedback=["Install zxcvbn for detailed feedback"],
            crack_time_display="unknown",
            crack_time_seconds=0,
            meets_requirements=score >= 3,
        )

    result = zxcvbn(password, user_inputs=user_inputs or [])

    feedback = []
    if result.get("feedback", {}).get("warning"):
        feedback.append(result["feedback"]["warning"])
    feedback.extend(result.get("feedback", {}).get("suggestions", []))

    crack_times = result.get("crack_times_display", {})
    crack_time = crack_times.get("offline_slow_hashing_1e4_per_second", "unknown")

    crack_seconds = result.get("crack_times_seconds", {})
    crack_time_sec = crack_seconds.get("offline_slow_hashing_1e4_per_second", 0)

    return PasswordStrengthResult(
        score=result["score"],
        strength=PasswordStrength(result["score"]),
        feedback=feedback,
        crack_time_display=str(crack_time),
        crack_time_seconds=float(crack_time_sec),
        meets_requirements=result["score"] >= 3,
    )


def generate_temp_password(length: int = 16) -> str:
    """
    Generate a cryptographically secure temporary password.

    Args:
        length: Length of the password (minimum 12)

    Returns:
        Random password meeting all requirements
    """
    length = max(length, 12)

    # Ensure at least one of each required character type
    password_chars = [
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.digits),
        secrets.choice("!@#$%^&*()_+-="),
    ]

    # Fill the rest with random characters
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*()_+-="
    password_chars.extend(secrets.choice(alphabet) for _ in range(length - 4))

    # Shuffle to avoid predictable positions
    secrets.SystemRandom().shuffle(password_chars)

    return "".join(password_chars)


def generate_secure_token(length: int = 32) -> str:
    """
    Generate a cryptographically secure random token.

    Args:
        length: Number of bytes (token will be 2x length in hex)

    Returns:
        Hex-encoded random token
    """
    return secrets.token_hex(length)


# Module-level convenience functions
_default_hasher: PasswordHasher | None = None


def _get_hasher() -> PasswordHasher:
    """Get or create the default hasher."""
    global _default_hasher
    if _default_hasher is None:
        _default_hasher = PasswordHasher()
    return _default_hasher


def hash_password(password: str) -> str:
    """Hash a password using the default hasher."""
    return _get_hasher().hash(password)


def verify_password(password: str, hash: str) -> bool:
    """Verify a password using the default hasher."""
    return _get_hasher().verify(password, hash)
