"""Tests for src/auth/totp – TOTPManager."""

from __future__ import annotations

from src.auth.totp import TOTPManager, TOTPSetup


class TestTOTPManager:
    def test_creation(self):
        mgr = TOTPManager()
        assert mgr is not None
        assert mgr.digits == 6
        assert mgr.interval == 30

    def test_constants(self):
        mgr = TOTPManager()
        assert mgr.MAX_ATTEMPTS == 5
        assert mgr.LOCKOUT_SECONDS == 300
        assert mgr.NUM_BACKUP_CODES == 10

    def test_generate_secret(self):
        mgr = TOTPManager()
        s = mgr.generate_secret()
        assert isinstance(s, str)
        assert len(s) > 10

    def test_generate_secret_unique(self):
        mgr = TOTPManager()
        s1 = mgr.generate_secret()
        s2 = mgr.generate_secret()
        assert s1 != s2

    def test_generate_backup_codes(self):
        mgr = TOTPManager()
        plaintext, hashed = mgr.generate_backup_codes()
        assert isinstance(plaintext, list)
        assert isinstance(hashed, list)
        assert len(plaintext) == 10
        assert len(hashed) == 10

    def test_backup_codes_unique(self):
        mgr = TOTPManager()
        plaintext, hashed = mgr.generate_backup_codes()
        assert len(plaintext) == len(set(plaintext))
        assert len(hashed) == len(set(hashed))

    def test_backup_code_length(self):
        mgr = TOTPManager()
        plaintext, hashed = mgr.generate_backup_codes(count=5, length=12)
        assert len(plaintext) == 5
        for c in plaintext:
            assert len(c.replace("-", "")) >= 8

    def test_setup_totp(self):
        mgr = TOTPManager()
        setup = mgr.setup_totp(user_id=1, username="testuser", email="test@example.com")
        assert isinstance(setup, TOTPSetup)
        assert setup.secret
        assert setup.provisioning_uri
        assert len(setup.backup_codes) > 0

    def test_setup_totp_no_email(self):
        mgr = TOTPManager()
        setup = mgr.setup_totp(user_id=1, username="testuser")
        assert isinstance(setup, TOTPSetup)

    def test_get_current_totp(self):
        mgr = TOTPManager()
        secret = mgr.generate_secret()
        code = mgr.get_current_totp(secret)
        assert isinstance(code, str)
        assert len(code) == 6

    def test_verify_totp_correct(self):
        mgr = TOTPManager()
        secret = mgr.generate_secret()
        code = mgr.get_current_totp(secret)
        assert mgr.verify_totp(secret, code) is True

    def test_verify_totp_wrong(self):
        mgr = TOTPManager()
        secret = mgr.generate_secret()
        assert mgr.verify_totp(secret, "000000") is False

    def test_verify_backup_code(self):
        mgr = TOTPManager()
        plaintext_codes, hashed_codes = mgr.generate_backup_codes()
        valid, hash_to_remove = mgr.verify_backup_code(plaintext_codes[0], hashed_codes)
        assert valid is True
        assert hash_to_remove is not None


class TestTOTPSetup:
    def test_creation(self):
        setup = TOTPSetup(
            secret="JBSWY3DPEHPK3PXP",
            provisioning_uri="otpauth://totp/Test:user?secret=JBSWY3DPEHPK3PXP",
            qr_code_base64=None,
            backup_codes=["1234-5678", "abcd-efgh"],
        )
        assert setup.secret == "JBSWY3DPEHPK3PXP"
        assert len(setup.backup_codes) == 2
