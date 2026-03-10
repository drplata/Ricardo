"""
Comprehensive tests for src/api/middleware/compliance_gates.py

Targets 16 missed lines out of 36 total (43% → 100% coverage).
Covers all 4 gates, paper exemptions, combined failures.
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from src.api.middleware.compliance_gates import (
    _has_disclosure_ack,
    _has_risk_profile,
    _kyc_verified,
    _terms_current,
    require_compliance_cleared,
)

# ────────────────────────────────────────────────────────────────────
# Helper-function tests
# ────────────────────────────────────────────────────────────────────


class TestTermsCurrent:
    """Test the _terms_current helper."""

    def test_terms_accepted(self):
        user = MagicMock()
        user.jurisdiction = "US"
        user.accepted_terms_version = "v2.0"

        with patch("src.services.jurisdiction_service.get_jurisdiction_service") as mock_svc_fn:
            svc = MagicMock()
            svc.check_terms_accepted.return_value = True
            mock_svc_fn.return_value = svc
            assert _terms_current(user) is True
            svc.check_terms_accepted.assert_called_once_with("US", "v2.0")

    def test_terms_not_accepted(self):
        user = MagicMock()
        user.jurisdiction = "EU"
        user.accepted_terms_version = None

        with patch("src.services.jurisdiction_service.get_jurisdiction_service") as mock_svc_fn:
            svc = MagicMock()
            svc.check_terms_accepted.return_value = False
            mock_svc_fn.return_value = svc
            assert _terms_current(user) is False


class TestKYCVerified:
    def test_kyc_verified(self):
        user = MagicMock()
        user.kyc_status = "verified"
        assert _kyc_verified(user) is True

    def test_kyc_not_verified(self):
        user = MagicMock()
        user.kyc_status = "pending"
        assert _kyc_verified(user) is False

    def test_kyc_missing_attribute(self):
        user = MagicMock(spec=[])
        assert _kyc_verified(user) is False


class TestHasRiskProfile:
    def test_has_profile(self):
        user = MagicMock()
        user.risk_tolerance = "moderate"
        assert _has_risk_profile(user) is True

    def test_no_profile(self):
        user = MagicMock()
        user.risk_tolerance = None
        assert _has_risk_profile(user) is False


class TestHasDisclosureAck:
    def test_has_ack(self):
        user = MagicMock()
        user.id = 1
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = MagicMock(id=99)
        assert _has_disclosure_ack(user, db) is True

    def test_no_ack(self):
        user = MagicMock()
        user.id = 1
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        assert _has_disclosure_ack(user, db) is False


# ────────────────────────────────────────────────────────────────────
# require_compliance_cleared (full gate dependency)
# ────────────────────────────────────────────────────────────────────


class TestRequireComplianceCleared:
    """Integration tests for the compliance gate dependency."""

    @pytest.mark.asyncio
    @patch("src.api.middleware.compliance_gates._has_disclosure_ack")
    @patch("src.api.middleware.compliance_gates._has_risk_profile")
    @patch("src.api.middleware.compliance_gates._kyc_verified")
    @patch("src.api.middleware.compliance_gates._terms_current")
    async def test_all_gates_pass_live(self, mock_terms, mock_kyc, mock_risk, mock_disc):
        """All gates pass for live user → user returned."""
        mock_terms.return_value = True
        mock_kyc.return_value = True
        mock_risk.return_value = True
        mock_disc.return_value = True

        user = MagicMock()
        user.id = 1
        db = MagicMock()
        # Has a live connection
        db.query.return_value.filter.return_value.first.return_value = MagicMock()

        result = await require_compliance_cleared(current_user=user, db=db)
        assert result is user

    @pytest.mark.asyncio
    @patch("src.api.middleware.compliance_gates._has_disclosure_ack")
    @patch("src.api.middleware.compliance_gates._has_risk_profile")
    @patch("src.api.middleware.compliance_gates._kyc_verified")
    @patch("src.api.middleware.compliance_gates._terms_current")
    async def test_terms_gate_fails(self, mock_terms, mock_kyc, mock_risk, mock_disc):
        """Gate 1: Terms not accepted → 403."""
        mock_terms.return_value = False
        mock_kyc.return_value = True
        mock_risk.return_value = True
        mock_disc.return_value = True

        user = MagicMock()
        user.id = 1
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = MagicMock()

        with pytest.raises(HTTPException) as exc_info:
            await require_compliance_cleared(current_user=user, db=db)
        assert exc_info.value.status_code == 403
        failures = exc_info.value.detail["failures"]
        assert any(f["gate"] == "terms_acceptance" for f in failures)

    @pytest.mark.asyncio
    @patch("src.api.middleware.compliance_gates._has_disclosure_ack")
    @patch("src.api.middleware.compliance_gates._has_risk_profile")
    @patch("src.api.middleware.compliance_gates._kyc_verified")
    @patch("src.api.middleware.compliance_gates._terms_current")
    async def test_kyc_gate_fails_live(self, mock_terms, mock_kyc, mock_risk, mock_disc):
        """Gate 2: KYC not verified for live user → 403."""
        mock_terms.return_value = True
        mock_kyc.return_value = False
        mock_risk.return_value = True
        mock_disc.return_value = True

        user = MagicMock()
        user.id = 2
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = MagicMock()

        with pytest.raises(HTTPException) as exc_info:
            await require_compliance_cleared(current_user=user, db=db)
        assert exc_info.value.status_code == 403
        failures = exc_info.value.detail["failures"]
        assert any(f["gate"] == "kyc_verification" for f in failures)

    @pytest.mark.asyncio
    @patch("src.api.middleware.compliance_gates._has_disclosure_ack")
    @patch("src.api.middleware.compliance_gates._has_risk_profile")
    @patch("src.api.middleware.compliance_gates._kyc_verified")
    @patch("src.api.middleware.compliance_gates._terms_current")
    async def test_kyc_gate_skipped_paper(self, mock_terms, mock_kyc, mock_risk, mock_disc):
        """Gate 2: KYC skipped for paper-only user → passes."""
        mock_terms.return_value = True
        mock_kyc.return_value = False  # Would fail for live
        mock_risk.return_value = True
        mock_disc.return_value = True  # Not checked since paper

        user = MagicMock()
        user.id = 3
        db = MagicMock()
        # No live connection → paper only
        db.query.return_value.filter.return_value.first.return_value = None

        result = await require_compliance_cleared(current_user=user, db=db)
        assert result is user

    @pytest.mark.asyncio
    @patch("src.api.middleware.compliance_gates.config")
    @patch("src.api.middleware.compliance_gates._has_disclosure_ack")
    @patch("src.api.middleware.compliance_gates._has_risk_profile")
    @patch("src.api.middleware.compliance_gates._kyc_verified")
    @patch("src.api.middleware.compliance_gates._terms_current")
    async def test_suitability_gate_fails(
        self, mock_terms, mock_kyc, mock_risk, mock_disc, mock_config
    ):
        """Gate 3: No risk profile + suitability required → 403."""
        mock_terms.return_value = True
        mock_kyc.return_value = True
        mock_risk.return_value = False
        mock_disc.return_value = True
        mock_config.REQUIRE_SUITABILITY_CHECK = True

        user = MagicMock()
        user.id = 4
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = MagicMock()

        with pytest.raises(HTTPException) as exc_info:
            await require_compliance_cleared(current_user=user, db=db)
        failures = exc_info.value.detail["failures"]
        assert any(f["gate"] == "suitability_assessment" for f in failures)

    @pytest.mark.asyncio
    @patch("src.api.middleware.compliance_gates.config")
    @patch("src.api.middleware.compliance_gates._has_disclosure_ack")
    @patch("src.api.middleware.compliance_gates._has_risk_profile")
    @patch("src.api.middleware.compliance_gates._kyc_verified")
    @patch("src.api.middleware.compliance_gates._terms_current")
    async def test_suitability_gate_disabled(
        self, mock_terms, mock_kyc, mock_risk, mock_disc, mock_config
    ):
        """Gate 3: Suitability check disabled → passes even w/o profile."""
        mock_terms.return_value = True
        mock_kyc.return_value = True
        mock_risk.return_value = False
        mock_disc.return_value = True
        mock_config.REQUIRE_SUITABILITY_CHECK = False

        user = MagicMock()
        user.id = 5
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = MagicMock()

        result = await require_compliance_cleared(current_user=user, db=db)
        assert result is user

    @pytest.mark.asyncio
    @patch("src.api.middleware.compliance_gates._has_disclosure_ack")
    @patch("src.api.middleware.compliance_gates._has_risk_profile")
    @patch("src.api.middleware.compliance_gates._kyc_verified")
    @patch("src.api.middleware.compliance_gates._terms_current")
    async def test_disclosure_gate_fails_live(self, mock_terms, mock_kyc, mock_risk, mock_disc):
        """Gate 4: Disclosure not acked for live user → 403."""
        mock_terms.return_value = True
        mock_kyc.return_value = True
        mock_risk.return_value = True
        mock_disc.return_value = False

        user = MagicMock()
        user.id = 6
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = MagicMock()

        with pytest.raises(HTTPException) as exc_info:
            await require_compliance_cleared(current_user=user, db=db)
        failures = exc_info.value.detail["failures"]
        assert any(f["gate"] == "risk_disclosure" for f in failures)

    @pytest.mark.asyncio
    @patch("src.api.middleware.compliance_gates._has_disclosure_ack")
    @patch("src.api.middleware.compliance_gates._has_risk_profile")
    @patch("src.api.middleware.compliance_gates._kyc_verified")
    @patch("src.api.middleware.compliance_gates._terms_current")
    async def test_disclosure_gate_skipped_paper(self, mock_terms, mock_kyc, mock_risk, mock_disc):
        """Gate 4: Disclosure skipped for paper-only user."""
        mock_terms.return_value = True
        mock_kyc.return_value = False
        mock_risk.return_value = True
        mock_disc.return_value = False

        user = MagicMock()
        user.id = 7
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None  # paper

        result = await require_compliance_cleared(current_user=user, db=db)
        assert result is user

    @pytest.mark.asyncio
    @patch("src.api.middleware.compliance_gates.config")
    @patch("src.api.middleware.compliance_gates._has_disclosure_ack")
    @patch("src.api.middleware.compliance_gates._has_risk_profile")
    @patch("src.api.middleware.compliance_gates._kyc_verified")
    @patch("src.api.middleware.compliance_gates._terms_current")
    async def test_multiple_gates_fail(
        self, mock_terms, mock_kyc, mock_risk, mock_disc, mock_config
    ):
        """All gates fail for live user → 403 with all 4 failures."""
        mock_terms.return_value = False
        mock_kyc.return_value = False
        mock_risk.return_value = False
        mock_disc.return_value = False
        mock_config.REQUIRE_SUITABILITY_CHECK = True

        user = MagicMock()
        user.id = 8
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = MagicMock()

        with pytest.raises(HTTPException) as exc_info:
            await require_compliance_cleared(current_user=user, db=db)
        failures = exc_info.value.detail["failures"]
        assert len(failures) == 4
        gates = {f["gate"] for f in failures}
        assert gates == {
            "terms_acceptance",
            "kyc_verification",
            "suitability_assessment",
            "risk_disclosure",
        }
