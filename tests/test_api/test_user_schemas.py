"""Tests for src/api/routes/users – schemas and helpers."""

from __future__ import annotations

from src.api.routes.users import (
    JurisdictionUpdate,
    UserPreferencesUpdate,
    UserProfileUpdate,
)


class TestUserProfileUpdate:
    def test_name(self):
        r = UserProfileUpdate(first_name="John", last_name="Doe")
        assert r.first_name == "John"

    def test_phone(self):
        r = UserProfileUpdate(phone="+1234567890")
        assert r.phone == "+1234567890"

    def test_timezone(self):
        r = UserProfileUpdate(timezone="US/Eastern")
        assert r.timezone == "US/Eastern"

    def test_all_optional(self):
        r = UserProfileUpdate()
        assert r.first_name is None
        assert r.last_name is None


class TestUserPreferencesUpdate:
    def test_risk(self):
        r = UserPreferencesUpdate(risk_tolerance="moderate")
        assert r.risk_tolerance == "moderate"

    def test_goal(self):
        r = UserPreferencesUpdate(investment_goal="growth")
        assert r.investment_goal == "growth"

    def test_esg(self):
        r = UserPreferencesUpdate(esg_preference=True)
        assert r.esg_preference is True

    def test_all_optional(self):
        r = UserPreferencesUpdate()
        assert r.risk_tolerance is None


class TestJurisdictionUpdate:
    def test_valid(self):
        r = JurisdictionUpdate(
            country_code="US",
            jurisdiction="us",
        )
        assert r.country_code == "US"
        assert r.jurisdiction == "us"

    def test_with_tax_residency(self):
        r = JurisdictionUpdate(
            country_code="GB",
            jurisdiction="uk",
            tax_residency="GB",
        )
        assert r.tax_residency == "GB"
