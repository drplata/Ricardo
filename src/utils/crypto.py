"""
Cryptographic utilities for data protection.

Provides:
- Fernet-based symmetric encryption for TOTP secrets (DP-004)
- Fernet-based symmetric encryption for broker secrets (v7.0 §10.3)
- Key rotation support (E1-5): dual-key decrypt with BROKER_ENCRYPTION_KEY_OLD
- SHA-256 hashing for one-time tokens (DP-005)

Environment variables:
- TOTP_ENCRYPTION_KEY: Fernet key for TOTP secret encryption.
- BROKER_ENCRYPTION_KEY: Fernet key for broker credential encryption.
- BROKER_ENCRYPTION_KEY_OLD: Previous Fernet key for rotation (optional).
  Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""

import hashlib
import logging
import os

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# TOTP secret encryption (DP-004)
# ---------------------------------------------------------------------------

_fernet: Fernet | None = None


def _get_fernet() -> Fernet | None:
    """Lazy-load Fernet cipher from TOTP_ENCRYPTION_KEY env var."""
    global _fernet
    if _fernet is not None:
        return _fernet

    key = os.getenv("TOTP_ENCRYPTION_KEY")
    if not key:
        logger.warning(
            "TOTP_ENCRYPTION_KEY not set — TOTP secrets stored in plaintext. "
            'Generate a key with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
        )
        return None

    try:
        _fernet = Fernet(key.encode())
        return _fernet
    except Exception:
        logger.error("Invalid TOTP_ENCRYPTION_KEY — cannot initialise Fernet cipher")
        return None


def encrypt_totp_secret(plaintext: str) -> str:
    """
    Encrypt a TOTP secret for at-rest storage.

    Returns the Fernet ciphertext (base64).  If no encryption key is
    configured, returns the plaintext unchanged (with a logged warning).
    """
    f = _get_fernet()
    if f is None:
        return plaintext
    return f.encrypt(plaintext.encode()).decode()


def decrypt_totp_secret(stored: str) -> str:
    """
    Decrypt a TOTP secret read from the database.

    Handles both encrypted and legacy plaintext values gracefully:
    if decryption fails, the value is assumed to be legacy plaintext.
    """
    f = _get_fernet()
    if f is None:
        return stored
    try:
        return f.decrypt(stored.encode()).decode()
    except InvalidToken:
        # Legacy plaintext value — return as-is (migration not yet run)
        logger.debug("TOTP secret appears to be legacy plaintext — returning as-is")
        return stored


# ---------------------------------------------------------------------------
# Broker secret encryption (v7.0 §10.3) + key rotation (E1-5)
# ---------------------------------------------------------------------------

_broker_fernet: Fernet | None = None
_broker_fernet_old: Fernet | None = None
_broker_fernet_loaded = False


def _get_broker_fernet() -> Fernet | None:
    """Lazy-load Fernet cipher from BROKER_ENCRYPTION_KEY env var."""
    global _broker_fernet, _broker_fernet_old, _broker_fernet_loaded
    if _broker_fernet_loaded:
        return _broker_fernet

    _broker_fernet_loaded = True
    key = os.getenv("BROKER_ENCRYPTION_KEY")
    if not key:
        logger.warning(
            "BROKER_ENCRYPTION_KEY not set — broker secrets stored in plaintext. "
            'Generate a key with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
        )
        return None

    try:
        _broker_fernet = Fernet(key.encode())
    except Exception:
        logger.error("Invalid BROKER_ENCRYPTION_KEY — cannot initialise Fernet cipher")
        return None

    # E1-5: Load old key for rotation (decrypt-only)
    old_key = os.getenv("BROKER_ENCRYPTION_KEY_OLD")
    if old_key:
        try:
            _broker_fernet_old = Fernet(old_key.encode())
            logger.info("BROKER_ENCRYPTION_KEY_OLD loaded — dual-key rotation active")
        except Exception:
            logger.warning("Invalid BROKER_ENCRYPTION_KEY_OLD — rotation key ignored")

    return _broker_fernet


def _get_broker_fernet_old() -> Fernet | None:
    """Return the old Fernet cipher for key rotation (decrypt-only)."""
    if not _broker_fernet_loaded:
        _get_broker_fernet()  # trigger lazy-load
    return _broker_fernet_old


def encrypt_broker_secret(plaintext: str) -> str:
    """Encrypt a broker user secret (SnapTrade userSecret) for at-rest storage."""
    if not plaintext:
        return plaintext
    f = _get_broker_fernet()
    if f is None:
        return plaintext
    return f.encrypt(plaintext.encode()).decode()


def decrypt_broker_secret(stored: str) -> str:
    """
    Decrypt a broker user secret from the database.

    Tries current key first, then old rotation key (E1-5), then
    falls back to treating the value as legacy plaintext.
    """
    if not stored:
        return stored
    f = _get_broker_fernet()
    if f is None:
        return stored
    try:
        return f.decrypt(stored.encode()).decode()
    except InvalidToken as e:
        logger.debug(
            "Broker secret decryption failed with current key (expected during rotation): %s", e
        )

    # E1-5: Try old rotation key
    f_old = _get_broker_fernet_old()
    if f_old is not None:
        try:
            plaintext = f_old.decrypt(stored.encode()).decode()
            logger.info("Decrypted broker secret with OLD key — re-encryption recommended")
            return plaintext
        except InvalidToken as e:
            logger.debug("Broker secret decryption failed with old rotation key: %s", e)

    logger.debug("Broker secret appears to be legacy plaintext — returning as-is")
    return stored


def rotate_broker_secret(stored: str) -> tuple[str, bool]:
    """
    Re-encrypt a broker secret under the current key.

    Returns (new_ciphertext, changed). If the secret was already encrypted
    with the current key, returns (stored, False). Use this in the key
    rotation script to re-encrypt all secrets after changing
    BROKER_ENCRYPTION_KEY.
    """
    if not stored:
        return stored, False

    f = _get_broker_fernet()
    if f is None:
        return stored, False

    # Check if already encrypted with current key
    try:
        f.decrypt(stored.encode())
        return stored, False  # already current
    except InvalidToken as e:
        logger.debug("Secret not encrypted with current key, will re-encrypt: %s", e)

    # Decrypt with old key or treat as plaintext
    plaintext = decrypt_broker_secret(stored)

    # Re-encrypt with current key
    new_ciphertext = f.encrypt(plaintext.encode()).decode()
    return new_ciphertext, True


# ---------------------------------------------------------------------------
# One-time token hashing (DP-005)
# ---------------------------------------------------------------------------


def hash_token(token: str) -> str:
    """
    Hash a one-time token (password reset, email verification) with SHA-256.

    The hash is stored in the DB instead of the raw token so that a DB
    read-only compromise cannot be used for account takeover.
    """
    return hashlib.sha256(token.encode()).hexdigest()
