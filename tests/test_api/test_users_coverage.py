"""Coverage tests for src/api/routes/users.py — schemas + route handlers."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from starlette.requests import Request

from src.api.routes.users import (
    ComplianceInfo,
    JurisdictionUpdate,
    PreferencesInfo,
    SecurityInfo,
    TradingInfo,
    TradingModeSwitch,
    UserPreferencesUpdate,
    UserProfileInfo,
    UserProfileResponse,
    UserProfileUpdate,
)

# ── Schemas ──────────────────────────────────────────────────────


class TestUserProfileUpdate:
    def test_all_none(self):
        u = UserProfileUpdate()
        assert u.first_name is None
        assert u.timezone is None

    def test_values(self):
        u = UserProfileUpdate(first_name="John", last_name="Doe", phone="123", timezone="UTC")
        assert u.first_name == "John"

    def test_name_too_long(self):
        with pytest.raises(ValidationError):
            UserProfileUpdate(first_name="X" * 51)


class TestUserPreferencesUpdate:
    def test_defaults(self):
        p = UserPreferencesUpdate()
        assert p.risk_tolerance is None
        assert p.esg_preference is None

    def test_capital_bounds(self):
        p = UserPreferencesUpdate(default_capital=1000)
        assert p.default_capital == 1000

    def test_capital_too_low(self):
        with pytest.raises(ValidationError):
            UserPreferencesUpdate(default_capital=10)

    def test_capital_too_high(self):
        with pytest.raises(ValidationError):
            UserPreferencesUpdate(default_capital=200_000_000)


class TestTradingModeSwitch:
    def test_paper(self):
        t = TradingModeSwitch(mode="paper")
        assert t.mode == "paper"

    def test_live(self):
        t = TradingModeSwitch(mode="live", confirm_live=True)
        assert t.confirm_live is True

    def test_invalid_mode(self):
        with pytest.raises(ValidationError):
            TradingModeSwitch(mode="simulation")


class TestJurisdictionUpdate:
    def test_valid(self):
        j = JurisdictionUpdate(country_code="US", jurisdiction="us")
        assert j.country_code == "US"

    def test_code_too_long(self):
        with pytest.raises(ValidationError):
            JurisdictionUpdate(country_code="USA", jurisdiction="us")


class TestResponseSchemas:
    def test_user_profile_info(self):
        p = UserProfileInfo(first_name="A", last_name="B")
        assert p.first_name == "A"

    def test_compliance_info_defaults(self):
        c = ComplianceInfo()
        assert c.jurisdiction == "us"

    def test_preferences_info_defaults(self):
        p = PreferencesInfo()
        assert p.risk_tolerance == "moderate"
        assert p.dividend_preference == "reinvest"

    def test_trading_info_defaults(self):
        t = TradingInfo()
        assert t.mode == "paper"

    def test_security_info_defaults(self):
        s = SecurityInfo()
        assert s.totp_enabled is False

    def test_user_profile_response(self):
        r = UserProfileResponse(
            id=1,
            username="u",
            email="e@x.com",
            profile=UserProfileInfo(),
            compliance=ComplianceInfo(),
            preferences=PreferencesInfo(),
            trading=TradingInfo(),
            security=SecurityInfo(),
        )
        assert r.id == 1


# ── Route handler tests ─────────────────────────────────────────


def _mock_request() -> Request:
    """Create a minimal Starlette Request for testing rate-limited endpoints."""
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/test",
        "query_string": b"",
        "headers": [],
    }
    return Request(scope)


class TestGetProfile:
    def test_full_profile(self):
        from src.api.routes.users import get_profile

        user = MagicMock()
        user.id = 1
        user.username = "testuser"
        user.email = "test@x.com"
        user.role = "user"
        user.first_name = "John"
        user.last_name = "Doe"
        user.phone = "123"
        user.timezone = "UTC"
        user.country_code = "US"
        user.jurisdiction = MagicMock(value="us")
        user.tax_residency = "US"
        user.kyc_status = "approved"
        user.accepted_terms_version = "1.0"
        user.risk_tolerance = MagicMock(value="aggressive")
        user.investment_goal = MagicMock(value="growth")
        user.target_retirement_date = date(2050, 1, 1)
        user.esg_preference = True
        user.esg_excluded_sectors = ["tobacco"]
        user.dividend_preference = MagicMock(value="reinvest")
        user.default_capital = 10000.0
        user.trading_mode = "paper"
        user.trading_mode_confirmed_at = datetime(2025, 1, 1, tzinfo=UTC)
        user.totp_enabled = True
        user.email_verified = True
        user.last_login = datetime(2025, 6, 1, tzinfo=UTC)
        user.created_at = datetime(2024, 1, 1, tzinfo=UTC)

        result = get_profile(request=_mock_request(), current_user=user)
        assert result["id"] == 1
        assert result["profile"]["first_name"] == "John"
        assert result["compliance"]["jurisdiction"] == "us"
        assert result["preferences"]["risk_tolerance"] == "aggressive"
        assert result["trading"]["mode"] == "paper"
        assert result["security"]["totp_enabled"] is True

    def test_minimal_profile(self):
        from src.api.routes.users import get_profile

        user = MagicMock()
        user.id = 2
        user.username = "min"
        user.email = "m@x.com"
        user.role = None
        user.first_name = None
        user.last_name = None
        user.phone = None
        user.timezone = None
        user.country_code = None
        user.jurisdiction = None
        user.tax_residency = None
        user.kyc_status = None
        user.accepted_terms_version = None
        user.risk_tolerance = None
        user.investment_goal = None
        user.target_retirement_date = None
        user.esg_preference = None
        user.esg_excluded_sectors = None
        user.dividend_preference = None
        user.default_capital = None
        user.trading_mode = None
        user.trading_mode_confirmed_at = None
        user.totp_enabled = False
        user.email_verified = False
        user.last_login = None
        user.created_at = None

        result = get_profile(request=_mock_request(), current_user=user)
        assert result["compliance"]["jurisdiction"] == "us"
        assert result["preferences"]["risk_tolerance"] == "moderate"
        assert result["trading"]["mode"] == "paper"
        assert result["created_at"] is None


class TestUpdateProfile:
    def test_success(self):
        from src.api.routes.users import update_profile

        db = MagicMock()
        user = MagicMock()
        update = UserProfileUpdate(first_name="New")
        update_profile(request=_mock_request(), update=update, current_user=user, db=db)
        assert user.first_name == "New"
        db.commit.assert_called_once()
