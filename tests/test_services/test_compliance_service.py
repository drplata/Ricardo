"""Tests for compliance_service – pure-logic functions (no DB)."""

import hashlib
import json

import pytest

from src.services.compliance_service import (
    ComplianceService,
    SuitabilityLevel,
    get_compliance_service,
)

_TEST_HMAC_KEY = "test-audit-integrity-key-for-ci"


@pytest.fixture(autouse=True)
def _set_audit_key(monkeypatch):
    """Provide AUDIT_INTEGRITY_KEY and reset the cached class attribute."""
    monkeypatch.setenv("AUDIT_INTEGRITY_KEY", _TEST_HMAC_KEY)
    ComplianceService._HMAC_KEY = b""
    yield
    ComplianceService._HMAC_KEY = b""


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class TestSuitabilityLevel:
    def test_values(self):
        assert SuitabilityLevel.CONSERVATIVE == "conservative"
        assert SuitabilityLevel.MODERATE == "moderate"
        assert SuitabilityLevel.AGGRESSIVE == "aggressive"
        assert SuitabilityLevel.SPECULATIVE == "speculative"


# ---------------------------------------------------------------------------
# _compute_integrity_hash (pure function)
# ---------------------------------------------------------------------------


class TestIntegrityHash:
    def test_deterministic(self):
        svc = ComplianceService(db_session=None)
        data = {"event_type": "trade", "actor": "user1", "details": {"symbol": "AAPL"}}
        h1 = svc._compute_integrity_hash(data)
        h2 = svc._compute_integrity_hash(data)
        assert h1 == h2

    def test_sha256_format(self):
        svc = ComplianceService(db_session=None)
        h = svc._compute_integrity_hash({"key": "value"})
        assert len(h) == 64  # SHA-256 hex digest
        assert all(c in "0123456789abcdef" for c in h)

    def test_different_data_different_hash(self):
        svc = ComplianceService(db_session=None)
        h1 = svc._compute_integrity_hash({"a": 1})
        h2 = svc._compute_integrity_hash({"a": 2})
        assert h1 != h2

    def test_key_order_independent(self):
        svc = ComplianceService(db_session=None)
        h1 = svc._compute_integrity_hash({"b": 2, "a": 1})
        h2 = svc._compute_integrity_hash({"a": 1, "b": 2})
        assert h1 == h2  # sort_keys=True

    def test_matches_manual_hmac_sha256(self):
        """13-04: Integrity hash now uses HMAC-SHA256 with a secret key."""
        import hmac as _hmac

        svc = ComplianceService(db_session=None)
        data = {"x": 10}
        key = _TEST_HMAC_KEY.encode()
        expected = _hmac.new(
            key,
            json.dumps(data, sort_keys=True, default=str).encode(),
            hashlib.sha256,
        ).hexdigest()
        assert svc._compute_integrity_hash(data) == expected


# ---------------------------------------------------------------------------
# check_suitability (pure logic, no DB)
# ---------------------------------------------------------------------------


class TestCheckSuitability:
    def test_same_level_suitable(self):
        svc = ComplianceService(db_session=None)
        result = svc.check_suitability("moderate", "moderate")
        assert result["suitable"] is True
        assert result["requires_acknowledgment"] is False

    def test_one_level_above_suitable(self):
        svc = ComplianceService(db_session=None)
        result = svc.check_suitability("conservative", "moderate")
        assert result["suitable"] is True
        assert result["requires_acknowledgment"] is True

    def test_two_levels_above_not_suitable(self):
        svc = ComplianceService(db_session=None)
        result = svc.check_suitability("conservative", "aggressive")
        assert result["suitable"] is False
        assert "exceeds" in result["reason"].lower()

    def test_speculative_for_aggressive_suitable(self):
        svc = ComplianceService(db_session=None)
        result = svc.check_suitability("aggressive", "speculative")
        assert result["suitable"] is True

    def test_speculative_for_conservative_not_suitable(self):
        svc = ComplianceService(db_session=None)
        result = svc.check_suitability("conservative", "speculative")
        assert result["suitable"] is False

    def test_lower_risk_always_suitable(self):
        svc = ComplianceService(db_session=None)
        result = svc.check_suitability("aggressive", "conservative")
        assert result["suitable"] is True
        assert result["requires_acknowledgment"] is False

    def test_risk_levels_returned(self):
        svc = ComplianceService(db_session=None)
        result = svc.check_suitability("moderate", "aggressive")
        assert result["user_risk_level"] == 1
        assert result["recommendation_risk_level"] == 2

    def test_unknown_profile_defaults_to_moderate(self):
        svc = ComplianceService(db_session=None)
        result = svc.check_suitability("unknown", "conservative")
        assert result["user_risk_level"] == 1  # defaults to index 1 (moderate)

    def test_case_insensitive(self):
        svc = ComplianceService(db_session=None)
        result = svc.check_suitability("MODERATE", "AGGRESSIVE")
        assert result["user_risk_level"] == 1
        assert result["recommendation_risk_level"] == 2


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestConstants:
    def test_retention_days(self):
        assert ComplianceService.RETENTION_DAYS == 2555  # ~7 years

    def test_singleton(self):
        svc = get_compliance_service()
        assert svc.__class__.__name__ == "ComplianceService"
