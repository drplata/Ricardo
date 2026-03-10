"""
Quantum-Safe Cryptographic Utilities

AES-256-GCM with HKDF key derivation for API key scope encryption.
HMAC-SHA256 for key hash (lookup by hash instead of storing plaintext).

Why AES-256-GCM is quantum-resistant:
    Grover's algorithm halves symmetric key strength.
    AES-256 → 128-bit effective post-quantum — still considered secure.
    Fernet (AES-128-CBC) → 64-bit post-quantum — NOT safe.

Usage:
    crypto = QuantumSafeCrypto(encryption_key="base64-encoded-32-byte-key")
    ciphertext = crypto.encrypt("sensitive data")
    plaintext  = crypto.decrypt(ciphertext)

    key_hash = crypto.hmac_hash("api-key-value")
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets

logger = logging.getLogger(__name__)


class QuantumSafeCrypto:
    """AES-256-GCM encryption with HKDF key derivation.

    Provides authenticated encryption (confidentiality + integrity) for
    sensitive data at rest — primarily API key scopes.
    """

    def __init__(
        self,
        encryption_key: str | None = None,
        hmac_secret: str | None = None,
    ):
        """Initialise with base64-encoded 32-byte keys.

        Falls back to env vars ``API_KEY_ENCRYPTION_KEY`` and
        ``API_KEY_HMAC_SECRET`` if arguments are not provided.
        """
        enc_key_b64 = encryption_key or os.getenv("API_KEY_ENCRYPTION_KEY", "")
        hmac_secret_raw = hmac_secret or os.getenv("API_KEY_HMAC_SECRET", "")

        if enc_key_b64:
            try:
                self._enc_key = base64.urlsafe_b64decode(enc_key_b64)
                if len(self._enc_key) != 32:
                    raise ValueError(f"Encryption key must be 32 bytes, got {len(self._enc_key)}")
            except Exception as exc:
                logger.warning("Invalid encryption key format: %s — generating ephemeral key", exc)
                self._enc_key = secrets.token_bytes(32)
        else:
            logger.warning(
                "API_KEY_ENCRYPTION_KEY not set — using ephemeral key (keys lost on restart)"
            )
            self._enc_key = secrets.token_bytes(32)

        self._hmac_secret = hmac_secret_raw.encode() if hmac_secret_raw else secrets.token_bytes(32)

    # ── HKDF Key Derivation ──────────────────────────────────────────

    def _derive_key(self, context: str = "aes-256-gcm") -> bytes:
        """HKDF-SHA256 key derivation with context binding.

        Derives a unique sub-key from the master key + context label,
        providing domain separation for different encryption purposes.
        """
        # HKDF-Extract: PRK = HMAC-SHA256(salt=empty, ikm=master_key)
        prk = hmac.new(b"", self._enc_key, hashlib.sha256).digest()

        # HKDF-Expand: OKM = HMAC-SHA256(PRK, context || 0x01)
        info = context.encode() + b"\x01"
        okm = hmac.new(prk, info, hashlib.sha256).digest()

        return okm  # 32 bytes for AES-256

    # ── AES-256-GCM Encryption ───────────────────────────────────────

    def encrypt(self, plaintext: str) -> str:
        """Encrypt plaintext with AES-256-GCM.

        Returns base64-encoded string: nonce (12B) || ciphertext || tag (16B).
        """
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError:
            logger.error("cryptography package not installed — cannot encrypt")
            raise RuntimeError("pip install cryptography required for API key encryption")

        key = self._derive_key()
        nonce = secrets.token_bytes(12)  # 96-bit nonce (GCM standard)
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(nonce, plaintext.encode(), None)

        # Pack: nonce || ciphertext+tag
        return base64.urlsafe_b64encode(nonce + ciphertext).decode()

    def decrypt(self, token: str) -> str:
        """Decrypt AES-256-GCM ciphertext.

        Expects base64-encoded string: nonce (12B) || ciphertext || tag (16B).
        """
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError:
            logger.error("cryptography package not installed — cannot decrypt")
            raise RuntimeError("pip install cryptography required for API key decryption")

        key = self._derive_key()
        raw = base64.urlsafe_b64decode(token)
        nonce = raw[:12]
        ciphertext = raw[12:]
        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
        return plaintext.decode()

    # ── HMAC-SHA256 Hashing ──────────────────────────────────────────

    def hmac_hash(self, data: str) -> str:
        """Compute HMAC-SHA256 hash for API key lookup.

        Returns hex-encoded hash. Unlike bare SHA-256, HMAC requires
        knowledge of the secret to compute — prevents rainbow tables.
        """
        return hmac.new(self._hmac_secret, data.encode(), hashlib.sha256).hexdigest()

    # ── JSON Helpers ─────────────────────────────────────────────────

    def encrypt_json(self, data: dict | list) -> str:
        """Encrypt a JSON-serialisable object."""
        return self.encrypt(json.dumps(data, separators=(",", ":")))

    def decrypt_json(self, token: str) -> dict | list:
        """Decrypt to a Python dict/list."""
        return json.loads(self.decrypt(token))


# ── Convenience Singleton ────────────────────────────────────────────

_instance: QuantumSafeCrypto | None = None


def get_crypto() -> QuantumSafeCrypto:
    """Get or create the global QuantumSafeCrypto instance."""
    global _instance
    if _instance is None:
        _instance = QuantumSafeCrypto()
    return _instance


def generate_encryption_key() -> str:
    """Generate a new base64-encoded 32-byte key for .env configuration."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
