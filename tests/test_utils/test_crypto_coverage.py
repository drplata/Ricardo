"""
Coverage tests for src/utils/crypto.py — encryption, decryption, rotation, hashing.

Covers TOTP encryption/decryption, broker secret encryption/decryption,
key rotation, and one-time token hashing.
"""

import hashlib
import os
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet

# ---------------------------------------------------------------------------
# Reset module-level state before each test
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def reset_crypto_state():
    """Reset the module-level Fernet instances between tests."""
    import src.utils.crypto as crypto_mod

    crypto_mod._fernet = None
    crypto_mod._broker_fernet = None
    crypto_mod._broker_fernet_old = None
    crypto_mod._broker_fernet_loaded = False
    yield
    crypto_mod._fernet = None
    crypto_mod._broker_fernet = None
    crypto_mod._broker_fernet_old = None
    crypto_mod._broker_fernet_loaded = False


# ---------------------------------------------------------------------------
# TOTP encryption/decryption
# ---------------------------------------------------------------------------


class TestTOTPEncryption:
    def test_encrypt_decrypt_roundtrip(self):
        from src.utils.crypto import decrypt_totp_secret, encrypt_totp_secret

        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"TOTP_ENCRYPTION_KEY": key}):
            encrypted = encrypt_totp_secret("my_secret_123")
            assert encrypted != "my_secret_123"
            decrypted = decrypt_totp_secret(encrypted)
            assert decrypted == "my_secret_123"

    def test_encrypt_no_key_returns_plaintext(self):
        from src.utils.crypto import encrypt_totp_secret

        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("TOTP_ENCRYPTION_KEY", None)
            result = encrypt_totp_secret("plaintext_secret")
            assert result == "plaintext_secret"

    def test_decrypt_no_key_returns_stored(self):
        from src.utils.crypto import decrypt_totp_secret

        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("TOTP_ENCRYPTION_KEY", None)
            result = decrypt_totp_secret("stored_value")
            assert result == "stored_value"

    def test_decrypt_legacy_plaintext(self):
        from src.utils.crypto import decrypt_totp_secret

        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"TOTP_ENCRYPTION_KEY": key}):
            # Legacy plaintext value — should return as-is
            result = decrypt_totp_secret("legacy_plaintext")
            assert result == "legacy_plaintext"

    def test_invalid_key(self):
        from src.utils.crypto import encrypt_totp_secret

        with patch.dict(os.environ, {"TOTP_ENCRYPTION_KEY": "invalid-key-not-base64"}):
            result = encrypt_totp_secret("secret")
            assert result == "secret"  # Falls back to plaintext


# ---------------------------------------------------------------------------
# Broker secret encryption/decryption
# ---------------------------------------------------------------------------


class TestBrokerEncryption:
    def test_encrypt_decrypt_roundtrip(self):
        from src.utils.crypto import decrypt_broker_secret, encrypt_broker_secret

        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": key}):
            encrypted = encrypt_broker_secret("broker_secret_xyz")
            assert encrypted != "broker_secret_xyz"
            decrypted = decrypt_broker_secret(encrypted)
            assert decrypted == "broker_secret_xyz"

    def test_encrypt_no_key_returns_plaintext(self):
        from src.utils.crypto import encrypt_broker_secret

        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("BROKER_ENCRYPTION_KEY", None)
            result = encrypt_broker_secret("plaintext")
            assert result == "plaintext"

    def test_encrypt_empty_string(self):
        from src.utils.crypto import encrypt_broker_secret

        result = encrypt_broker_secret("")
        assert result == ""

    def test_decrypt_empty_string(self):
        from src.utils.crypto import decrypt_broker_secret

        result = decrypt_broker_secret("")
        assert result == ""

    def test_decrypt_no_key_returns_stored(self):
        from src.utils.crypto import decrypt_broker_secret

        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("BROKER_ENCRYPTION_KEY", None)
            result = decrypt_broker_secret("stored")
            assert result == "stored"

    def test_decrypt_legacy_plaintext(self):
        from src.utils.crypto import decrypt_broker_secret

        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": key}):
            result = decrypt_broker_secret("legacy_plaintext")
            assert result == "legacy_plaintext"

    def test_invalid_key(self):
        from src.utils.crypto import encrypt_broker_secret

        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": "bad-key"}):
            result = encrypt_broker_secret("secret")
            assert result == "secret"


# ---------------------------------------------------------------------------
# Key rotation
# ---------------------------------------------------------------------------


class TestKeyRotation:
    def test_decrypt_with_old_key(self):
        from src.utils.crypto import decrypt_broker_secret, encrypt_broker_secret

        old_key = Fernet.generate_key().decode()
        new_key = Fernet.generate_key().decode()

        # Encrypt with old key
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": old_key}):
            encrypted = encrypt_broker_secret("secret_data")

        # Reset state and try with new key + old key for rotation
        import src.utils.crypto as crypto_mod

        crypto_mod._broker_fernet = None
        crypto_mod._broker_fernet_old = None
        crypto_mod._broker_fernet_loaded = False

        with patch.dict(
            os.environ,
            {"BROKER_ENCRYPTION_KEY": new_key, "BROKER_ENCRYPTION_KEY_OLD": old_key},
        ):
            decrypted = decrypt_broker_secret(encrypted)
            assert decrypted == "secret_data"

    def test_rotate_already_current(self):
        from src.utils.crypto import encrypt_broker_secret, rotate_broker_secret

        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": key}):
            encrypted = encrypt_broker_secret("data")
            new_ct, changed = rotate_broker_secret(encrypted)
            assert changed is False
            assert new_ct == encrypted

    def test_rotate_from_old_key(self):
        from src.utils.crypto import encrypt_broker_secret, rotate_broker_secret

        old_key = Fernet.generate_key().decode()
        new_key = Fernet.generate_key().decode()

        # Encrypt with old key
        with patch.dict(os.environ, {"BROKER_ENCRYPTION_KEY": old_key}):
            encrypted_old = encrypt_broker_secret("rotate_me")

        import src.utils.crypto as crypto_mod

        crypto_mod._broker_fernet = None
        crypto_mod._broker_fernet_old = None
        crypto_mod._broker_fernet_loaded = False

        with patch.dict(
            os.environ,
            {"BROKER_ENCRYPTION_KEY": new_key, "BROKER_ENCRYPTION_KEY_OLD": old_key},
        ):
            new_ct, changed = rotate_broker_secret(encrypted_old)
            assert changed is True
            assert new_ct != encrypted_old

    def test_rotate_empty_string(self):
        from src.utils.crypto import rotate_broker_secret

        ct, changed = rotate_broker_secret("")
        assert ct == ""
        assert changed is False

    def test_rotate_no_key(self):
        from src.utils.crypto import rotate_broker_secret

        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("BROKER_ENCRYPTION_KEY", None)
            ct, changed = rotate_broker_secret("some_data")
            assert changed is False


# ---------------------------------------------------------------------------
# hash_token
# ---------------------------------------------------------------------------


class TestHashToken:
    def test_hash_token(self):
        from src.utils.crypto import hash_token

        token = "my_reset_token_12345"
        result = hash_token(token)
        assert result == hashlib.sha256(token.encode()).hexdigest()

    def test_hash_token_length(self):
        from src.utils.crypto import hash_token

        result = hash_token("test")
        assert len(result) == 64

    def test_hash_deterministic(self):
        from src.utils.crypto import hash_token

        assert hash_token("abc") == hash_token("abc")

    def test_hash_different_tokens(self):
        from src.utils.crypto import hash_token

        assert hash_token("token_a") != hash_token("token_b")


# ---------------------------------------------------------------------------
# _get_fernet / _get_broker_fernet internals
# ---------------------------------------------------------------------------


class TestInternalHelpers:
    def test_get_fernet_cached(self):
        from src.utils.crypto import _get_fernet

        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"TOTP_ENCRYPTION_KEY": key}):
            f1 = _get_fernet()
            f2 = _get_fernet()
            assert f1 is f2  # Same instance (cached)

    def test_get_broker_fernet_old_not_loaded(self):
        from src.utils.crypto import _get_broker_fernet_old

        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("BROKER_ENCRYPTION_KEY", None)
            os.environ.pop("BROKER_ENCRYPTION_KEY_OLD", None)
            result = _get_broker_fernet_old()
            assert result is None

    def test_get_broker_fernet_with_old_key(self):
        from src.utils.crypto import _get_broker_fernet, _get_broker_fernet_old

        key = Fernet.generate_key().decode()
        old_key = Fernet.generate_key().decode()
        with patch.dict(
            os.environ,
            {"BROKER_ENCRYPTION_KEY": key, "BROKER_ENCRYPTION_KEY_OLD": old_key},
        ):
            _get_broker_fernet()
            old = _get_broker_fernet_old()
            assert old is not None
