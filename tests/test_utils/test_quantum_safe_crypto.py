"""Tests for src/utils/quantum_safe_crypto — AES-256-GCM + HMAC-SHA256."""

import base64

import pytest

from src.utils.quantum_safe_crypto import (
    QuantumSafeCrypto,
    generate_encryption_key,
)

# ── Key Generation ──────────────────────────────────────────────


class TestGenerateEncryptionKey:
    def test_returns_base64_string(self):
        key = generate_encryption_key()
        raw = base64.urlsafe_b64decode(key)
        assert len(raw) == 32

    def test_unique_keys(self):
        assert generate_encryption_key() != generate_encryption_key()


# ── QuantumSafeCrypto Init ──────────────────────────────────────


class TestCryptoInit:
    def test_init_with_valid_key(self):
        key = generate_encryption_key()
        crypto = QuantumSafeCrypto(encryption_key=key, hmac_secret="secret")
        assert crypto._enc_key == base64.urlsafe_b64decode(key)

    def test_init_without_key_uses_ephemeral(self):
        crypto = QuantumSafeCrypto()
        assert len(crypto._enc_key) == 32

    def test_init_with_invalid_key_falls_back(self):
        crypto = QuantumSafeCrypto(encryption_key="not-valid-base64!!!", hmac_secret="s")
        # Should fallback to ephemeral — still 32 bytes
        assert len(crypto._enc_key) == 32

    def test_init_wrong_length_key_falls_back(self):
        short_key = base64.urlsafe_b64encode(b"tooshort").decode()
        crypto = QuantumSafeCrypto(encryption_key=short_key)
        assert len(crypto._enc_key) == 32


# ── Encrypt / Decrypt ───────────────────────────────────────────


class TestEncryptDecrypt:
    @pytest.fixture()
    def crypto(self):
        key = generate_encryption_key()
        return QuantumSafeCrypto(encryption_key=key, hmac_secret="test-secret")

    def test_round_trip(self, crypto):
        plaintext = "hello world"
        ct = crypto.encrypt(plaintext)
        assert crypto.decrypt(ct) == plaintext

    def test_ciphertext_is_base64(self, crypto):
        ct = crypto.encrypt("data")
        raw = base64.urlsafe_b64decode(ct)
        assert len(raw) > 12  # at least nonce (12) + something

    def test_different_nonces(self, crypto):
        ct1 = crypto.encrypt("same")
        ct2 = crypto.encrypt("same")
        # Different nonces → different ciphertext (probabilistic encryption)
        assert ct1 != ct2

    def test_wrong_key_fails(self, crypto):
        ct = crypto.encrypt("secret")
        other = QuantumSafeCrypto(encryption_key=generate_encryption_key(), hmac_secret="other")
        with pytest.raises(Exception):
            other.decrypt(ct)

    def test_empty_string(self, crypto):
        ct = crypto.encrypt("")
        assert crypto.decrypt(ct) == ""

    def test_unicode(self, crypto):
        text = "¡Hola señor! 日本語テスト 🚀"
        assert crypto.decrypt(crypto.encrypt(text)) == text


# ── JSON Helpers ────────────────────────────────────────────────


class TestJsonHelpers:
    @pytest.fixture()
    def crypto(self):
        return QuantumSafeCrypto(encryption_key=generate_encryption_key(), hmac_secret="json-test")

    def test_encrypt_json_dict(self, crypto):
        data = {"scopes": ["read:portfolio", "write:portfolio"]}
        ct = crypto.encrypt_json(data)
        assert crypto.decrypt_json(ct) == data

    def test_encrypt_json_list(self, crypto):
        data = ["read:portfolio", "execute:analysis"]
        ct = crypto.encrypt_json(data)
        assert crypto.decrypt_json(ct) == data

    def test_encrypt_json_nested(self, crypto):
        data = {"config": {"max_tokens": 1000}, "tags": [1, 2, 3]}
        ct = crypto.encrypt_json(data)
        assert crypto.decrypt_json(ct) == data


# ── HMAC-SHA256 ─────────────────────────────────────────────────


class TestHmacHash:
    def test_deterministic(self):
        crypto = QuantumSafeCrypto(
            encryption_key=generate_encryption_key(), hmac_secret="stable-secret"
        )
        h1 = crypto.hmac_hash("api-key-123")
        h2 = crypto.hmac_hash("api-key-123")
        assert h1 == h2

    def test_different_inputs_different_hashes(self):
        crypto = QuantumSafeCrypto(
            encryption_key=generate_encryption_key(), hmac_secret="stable-secret"
        )
        assert crypto.hmac_hash("key-a") != crypto.hmac_hash("key-b")

    def test_different_secrets_different_hashes(self):
        c1 = QuantumSafeCrypto(encryption_key=generate_encryption_key(), hmac_secret="secret-1")
        c2 = QuantumSafeCrypto(encryption_key=generate_encryption_key(), hmac_secret="secret-2")
        assert c1.hmac_hash("same-key") != c2.hmac_hash("same-key")

    def test_hex_output(self):
        crypto = QuantumSafeCrypto(encryption_key=generate_encryption_key(), hmac_secret="test")
        h = crypto.hmac_hash("data")
        assert len(h) == 64  # SHA-256 hex digest = 64 chars
        assert all(c in "0123456789abcdef" for c in h)


# ── HKDF Key Derivation ────────────────────────────────────────


class TestHKDF:
    def test_different_contexts_different_keys(self):
        crypto = QuantumSafeCrypto(encryption_key=generate_encryption_key(), hmac_secret="test")
        k1 = crypto._derive_key("context-a")
        k2 = crypto._derive_key("context-b")
        assert k1 != k2
        assert len(k1) == 32
        assert len(k2) == 32
