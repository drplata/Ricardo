"""Tests for src/utils/crypto.py — encryption/decryption + hashing.

Covers TOTP encryption, broker encryption with key rotation,
and SHA-256 token hashing. Uses real Fernet keys for integration testing.
"""

import os
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet

import src.utils.crypto as crypto_module
from src.utils.crypto import (
    decrypt_broker_secret,
    decrypt_totp_secret,
    encrypt_broker_secret,
    encrypt_totp_secret,
    hash_token,
    rotate_broker_secret,
)


@pytest.fixture(autouse=True)
def reset_crypto_state():
    """Reset module-level cipher state between tests."""
    crypto_module._fernet = None
    crypto_module._broker_fernet = None
    crypto_module._broker_fernet_old = None
    crypto_module._broker_fernet_loaded = False
    yield
    crypto_module._fernet = None
    crypto_module._broker_fernet = None
    crypto_module._broker_fernet_old = None
    crypto_module._broker_fernet_loaded = False


# ============================================================================
# hash_token()
# ============================================================================


class TestHashToken:
    def test_returns_hex_string(self):
        result = hash_token("abc123")
        assert isinstance(result, str)
        assert len(result) == 64  # SHA-256 hex digest

    def test_deterministic(self):
        assert hash_token("test") == hash_token("test")

    def test_different_inputs_different_hashes(self):
        assert hash_token("a") != hash_token("b")

    @pytest.mark.parametrize(
        "token",
        [
            "simple",
            "complex!@#$%",
            "with spaces",
            "",
            "a" * 1000,
            "unicode-è-ñ-ü",
            "12345678",
            "password-reset-token-xyz",
        ],
    )
    def test_various_tokens(self, token):
        result = hash_token(token)
        assert len(result) == 64
        assert all(c in "0123456789abcdef" for c in result)

    def test_empty_string(self):
        result = hash_token("")
        assert len(result) == 64


# ============================================================================
# TOTP encryption — no key configured
# ============================================================================


class TestTotpNoKey:
    @patch.dict(os.environ, {}, clear=True)
    def test_encrypt_returns_plaintext(self):
        # Ensure TOTP_ENCRYPTION_KEY is not set
        with patch.dict(os.environ, {}, clear=True):
            crypto_module._fernet = None
            result = encrypt_totp_secret("JBSWY3DPEHPK3PXP")
            assert result == "JBSWY3DPEHPK3PXP"

    @patch.dict(os.environ, {}, clear=True)
    def test_decrypt_returns_stored(self):
        with patch.dict(os.environ, {}, clear=True):
            crypto_module._fernet = None
            result = decrypt_totp_secret("JBSWY3DPEHPK3PXP")
            assert result == "JBSWY3DPEHPK3PXP"


# ============================================================================
# TOTP encryption — with key configured
# ============================================================================


class TestTotpWithKey:
    @pytest.fixture(autouse=True)
    def setup_key(self):
        self.key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"TOTP_ENCRYPTION_KEY": self.key}):
            crypto_module._fernet = None
            yield

    def test_encrypt_produces_different_output(self):
        with patch.dict(os.environ, {"TOTP_ENCRYPTION_KEY": self.key}):
            crypto_module._fernet = None
            encrypted = encrypt_totp_secret("MYSECRET")
            assert encrypted != "MYSECRET"

    def test_roundtrip(self):
        with patch.dict(os.environ, {"TOTP_ENCRYPTION_KEY": self.key}):
            crypto_module._fernet = None
            original = "JBSWY3DPEHPK3PXP"
            encrypted = encrypt_totp_secret(original)
            decrypted = decrypt_totp_secret(encrypted)
            assert decrypted == original

    def test_decrypt_legacy_plaintext(self):
        """Decrypt should gracefully handle unencrypted legacy values."""
        with patch.dict(os.environ, {"TOTP_ENCRYPTION_KEY": self.key}):
            crypto_module._fernet = None
            # Not a valid Fernet token — should return as-is
            result = decrypt_totp_secret("LEGACY_PLAINTEXT_SECRET")
            assert result == "LEGACY_PLAINTEXT_SECRET"

    @pytest.mark.parametrize(
        "secret",
        [
            "JBSWY3DPEHPK3PXP",
            "ABCDEFGHIJKLMNOP",
            "short",
            "a" * 100,
        ],
    )
    def test_roundtrip_various_secrets(self, secret):
        with patch.dict(os.environ, {"TOTP_ENCRYPTION_KEY": self.key}):
            crypto_module._fernet = None
            encrypted = encrypt_totp_secret(secret)
            assert decrypt_totp_secret(encrypted) == secret


# ============================================================================
# Broker encryption — no key configured
# ============================================================================


class TestBrokerNoKey:
    def test_encrypt_returns_plaintext(self):
        with patch.dict(os.environ, {}, clear=True):
            crypto_module._broker_fernet = None
            crypto_module._broker_fernet_loaded = False
            result = encrypt_broker_secret("my-secret")
            assert result == "my-secret"

    def test_decrypt_returns_stored(self):
        with patch.dict(os.environ, {}, clear=True):
            crypto_module._broker_fernet = None
            crypto_module._broker_fernet_loaded = False
            result = decrypt_broker_secret("my-secret")
            assert result == "my-secret"

    def test_encrypt_empty_returns_empty(self):
        result = encrypt_broker_secret("")
        assert result == ""

    def test_decrypt_empty_returns_empty(self):
        result = decrypt_broker_secret("")
        assert result == ""


# ============================================================================
# Broker encryption — with key
# ============================================================================


class TestBrokerWithKey:
    @pytest.fixture(autouse=True)
    def setup_key(self):
        self.key = Fernet.generate_key().decode()

    def test_roundtrip(self):
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": self.key}):
            crypto_module._broker_fernet = None
            crypto_module._broker_fernet_loaded = False
            original = "broker-user-secret-abc123"
            encrypted = encrypt_broker_secret(original)
            assert encrypted != original
            decrypted = decrypt_broker_secret(encrypted)
            assert decrypted == original

    def test_decrypt_legacy_plaintext(self):
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": self.key}):
            crypto_module._broker_fernet = None
            crypto_module._broker_fernet_loaded = False
            result = decrypt_broker_secret("legacy-plaintext")
            assert result == "legacy-plaintext"

    @pytest.mark.parametrize(
        "secret",
        [
            "short",
            "medium-length-secret",
            "a" * 200,
            "special!@#$%^&*()",
            "unicode-ñ-ü-é",
        ],
    )
    def test_roundtrip_various(self, secret):
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": self.key}):
            crypto_module._broker_fernet = None
            crypto_module._broker_fernet_loaded = False
            encrypted = encrypt_broker_secret(secret)
            assert decrypt_broker_secret(encrypted) == secret


# ============================================================================
# Broker key rotation
# ============================================================================


class TestBrokerKeyRotation:
    def test_rotate_already_current(self):
        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": key}):
            crypto_module._broker_fernet = None
            crypto_module._broker_fernet_loaded = False
            encrypted = encrypt_broker_secret("secret")
            new_ct, changed = rotate_broker_secret(encrypted)
            assert changed is False
            assert new_ct == encrypted

    def test_rotate_empty(self):
        new_ct, changed = rotate_broker_secret("")
        assert new_ct == ""
        assert changed is False

    def test_rotate_from_old_key(self):
        old_key = Fernet.generate_key().decode()
        new_key = Fernet.generate_key().decode()

        # Encrypt with old key
        f_old = Fernet(old_key.encode())
        old_encrypted = f_old.encrypt(b"my-secret").decode()

        # Configure new key + old key for rotation
        with patch.dict(
            os.environ,
            {
                "BROKER_ENCRYPTION_KEY": new_key,
                "BROKER_ENCRYPTION_KEY_OLD": old_key,
            },
        ):
            crypto_module._broker_fernet = None
            crypto_module._broker_fernet_old = None
            crypto_module._broker_fernet_loaded = False

            new_ct, changed = rotate_broker_secret(old_encrypted)
            assert changed is True
            assert new_ct != old_encrypted

            # Verify new ciphertext decrypts with new key
            f_new = Fernet(new_key.encode())
            assert f_new.decrypt(new_ct.encode()).decode() == "my-secret"

    def test_rotate_no_key_configured(self):
        with patch.dict(os.environ, {}, clear=True):
            crypto_module._broker_fernet = None
            crypto_module._broker_fernet_loaded = False
            ct, changed = rotate_broker_secret("plaintext")
            assert ct == "plaintext"
            assert changed is False


# ============================================================================
# Invalid key handling
# ============================================================================


class TestInvalidKeys:
    def test_invalid_totp_key(self):
        with patch.dict(os.environ, {"TOTP_ENCRYPTION_KEY": "not-a-valid-fernet-key"}):
            crypto_module._fernet = None
            # Should fall back to plaintext
            result = encrypt_totp_secret("secret")
            assert result == "secret"

    def test_invalid_broker_key(self):
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": "invalid"}):
            crypto_module._broker_fernet = None
            crypto_module._broker_fernet_loaded = False
            result = encrypt_broker_secret("secret")
            assert result == "secret"

    def test_invalid_old_key_ignored(self):
        key = Fernet.generate_key().decode()
        with patch.dict(
            os.environ,
            {
                "BROKER_ENCRYPTION_KEY": key,
                "BROKER_ENCRYPTION_KEY_OLD": "invalid-old-key",
            },
        ):
            crypto_module._broker_fernet = None
            crypto_module._broker_fernet_old = None
            crypto_module._broker_fernet_loaded = False
            # Should still work with current key
            encrypted = encrypt_broker_secret("secret")
            assert decrypt_broker_secret(encrypted) == "secret"
