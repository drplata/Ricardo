"""
Tests for Jurisdiction Service and Compliance API

Tests cover:
- Jurisdiction configurations
- Feature flags by jurisdiction
- Tax and trading rules
- Compliance requirements
- API endpoint responses
"""

import pytest
from fastapi.testclient import TestClient

from src.database.models import Jurisdiction
from src.services.jurisdiction_service import (
    AU_CONFIG,
    CH_CONFIG,
    EU_CONFIG,
    HK_CONFIG,
    OTHER_CONFIG,
    SG_CONFIG,
    UK_CONFIG,
    US_CONFIG,
    FeatureFlag,
    JurisdictionService,
    get_jurisdiction_service,
)


class TestJurisdictionService:
    """Test JurisdictionService functionality."""

    @pytest.fixture
    def service(self):
        """Create a jurisdiction service instance."""
        return JurisdictionService()

    def test_get_all_jurisdictions(self, service):
        """Test getting all supported jurisdictions."""
        jurisdictions = service.get_all_jurisdictions()

        assert len(jurisdictions) == 9  # US, UK, EU, CA, AU, CH, SG, HK, OTHER
        codes = [j["code"] for j in jurisdictions]
        assert "us" in codes
        assert "uk" in codes
        assert "eu" in codes

    def test_get_config_us(self, service):
        """Test getting US configuration."""
        config = service.get_config(Jurisdiction.US)

        assert config.jurisdiction == Jurisdiction.US
        assert config.name == "United States"
        assert config.currency == "USD"
        assert config.currency_symbol == "$"

    def test_get_config_uk(self, service):
        """Test getting UK configuration."""
        config = service.get_config(Jurisdiction.UK)

        assert config.jurisdiction == Jurisdiction.UK
        assert config.name == "United Kingdom"
        assert config.currency == "GBP"

    def test_get_config_unknown_returns_other(self, service):
        """Test that unknown jurisdiction returns OTHER config."""
        config = service.get_config(Jurisdiction.OTHER)
        assert config.jurisdiction == Jurisdiction.OTHER

    def test_feature_enabled_us_live_trading(self, service):
        """Test that live trading is enabled for US."""
        assert service.is_feature_enabled(Jurisdiction.US, FeatureFlag.LIVE_TRADING)

    def test_feature_disabled_us_crypto(self, service):
        """Test that crypto trading is disabled for US."""
        assert not service.is_feature_enabled(Jurisdiction.US, FeatureFlag.CRYPTO_TRADING)

    def test_feature_disabled_uk_options(self, service):
        """Test that options trading is disabled for UK."""
        assert not service.is_feature_enabled(Jurisdiction.UK, FeatureFlag.OPTIONS_TRADING)

    def test_feature_disabled_other_live_trading(self, service):
        """Test that live trading is disabled for OTHER jurisdiction."""
        assert not service.is_feature_enabled(Jurisdiction.OTHER, FeatureFlag.LIVE_TRADING)

    def test_get_enabled_features_us(self, service):
        """Test getting enabled features for US."""
        features = service.get_enabled_features(Jurisdiction.US)

        assert "live_trading" in features
        assert "paper_trading" in features
        assert "fractional_shares" in features
        assert "tax_loss_harvesting" in features

    def test_get_disabled_features_uk(self, service):
        """Test getting disabled features for UK."""
        features = service.get_disabled_features(Jurisdiction.UK)

        assert "options_trading" in features
        assert "margin_trading" in features

    def test_get_tax_rules_us(self, service):
        """Test US tax rules."""
        rules = service.get_tax_rules(Jurisdiction.US)

        assert rules["wash_sale_rule"] is True
        assert rules["wash_sale_days"] == 30
        assert rules["long_term_holding_days"] == 366
        assert "Traditional IRA" in rules["tax_advantaged_accounts"]

    def test_get_tax_rules_uk(self, service):
        """Test UK tax rules."""
        rules = service.get_tax_rules(Jurisdiction.UK)

        assert rules["wash_sale_rule"] is False
        assert rules["bed_and_breakfast_rule"] is True
        assert "ISA" in rules["tax_advantaged_accounts"]

    def test_get_tax_rules_canada_superficial_loss(self, service):
        """Test Canada superficial loss rule."""
        rules = service.get_tax_rules(Jurisdiction.CA)

        assert rules["superficial_loss_rule"] is True
        assert "TFSA" in rules["tax_advantaged_accounts"]

    def test_get_trading_rules_us_pdt(self, service):
        """Test US PDT rule."""
        rules = service.get_trading_rules(Jurisdiction.US)

        assert rules["pattern_day_trader_rule"] is True
        assert rules["pdt_minimum_equity"] == 25000.0

    def test_get_trading_rules_uk_no_pdt(self, service):
        """Test UK has no PDT rule."""
        rules = service.get_trading_rules(Jurisdiction.UK)

        assert rules["pattern_day_trader_rule"] is False
        assert rules["pdt_minimum_equity"] is None

    def test_get_compliance_requirements_us(self, service):
        """Test US compliance requirements."""
        req = service.get_compliance_requirements(Jurisdiction.US)

        assert "sec" in req["regulatory_bodies"]
        assert "finra" in req["regulatory_bodies"]
        assert req["record_retention_years"] == 7
        assert req["kyc_level"] == "enhanced"

    def test_get_compliance_requirements_eu_gdpr(self, service):
        """Test EU GDPR data residency requirement."""
        req = service.get_compliance_requirements(Jurisdiction.EU)

        assert req["data_residency_required"] is True
        assert req["data_residency_region"] == "EU"

    def test_get_disclaimers_returns_list(self, service):
        """Test getting disclaimers returns a list."""
        disclaimers = service.get_disclaimers(Jurisdiction.US)

        assert isinstance(disclaimers, list)
        assert len(disclaimers) > 0
        assert any("risk" in d.lower() for d in disclaimers)

    def test_validate_user_jurisdiction_us_valid(self, service):
        """Test valid US jurisdiction."""
        assert service.validate_user_jurisdiction("US", Jurisdiction.US)

    def test_validate_user_jurisdiction_uk_valid(self, service):
        """Test valid UK jurisdiction."""
        assert service.validate_user_jurisdiction("GB", Jurisdiction.UK)
        assert service.validate_user_jurisdiction("UK", Jurisdiction.UK)

    def test_validate_user_jurisdiction_eu_germany(self, service):
        """Test Germany maps to EU."""
        assert service.validate_user_jurisdiction("DE", Jurisdiction.EU)

    def test_validate_user_jurisdiction_invalid(self, service):
        """Test invalid jurisdiction mapping."""
        # US country with UK jurisdiction should fail
        assert not service.validate_user_jurisdiction("US", Jurisdiction.UK)

    def test_validate_user_jurisdiction_unknown_country(self, service):
        """Test unknown country only valid with OTHER."""
        assert service.validate_user_jurisdiction("XX", Jurisdiction.OTHER)
        assert not service.validate_user_jurisdiction("XX", Jurisdiction.US)

    def test_get_supported_brokers_us(self, service):
        """Test US supported brokers."""
        brokers = service.get_supported_brokers(Jurisdiction.US)

        assert "SnapTrade" in brokers
        assert "Interactive Brokers" in brokers

    def test_get_supported_markets_us(self, service):
        """Test US supported markets."""
        markets = service.get_supported_markets(Jurisdiction.US)

        assert "NYSE" in markets
        assert "NASDAQ" in markets

    def test_get_terms_version(self, service):
        """Test getting terms version."""
        version = service.get_terms_version(Jurisdiction.US)

        assert version == "2026.02.01"

    def test_check_terms_accepted_none(self, service):
        """Test terms not accepted when version is None."""
        assert not service.check_terms_accepted(Jurisdiction.US, None)

    def test_check_terms_accepted_outdated(self, service):
        """Test terms not accepted when version is outdated."""
        assert not service.check_terms_accepted(Jurisdiction.US, "2025.01.01")

    def test_check_terms_accepted_current(self, service):
        """Test terms accepted when version matches."""
        assert service.check_terms_accepted(Jurisdiction.US, "2026.02.01")

    def test_check_terms_accepted_newer(self, service):
        """Test terms accepted when version is newer."""
        assert service.check_terms_accepted(Jurisdiction.US, "2026.12.01")


class TestJurisdictionConfigs:
    """Test individual jurisdiction configurations."""

    def test_us_config_complete(self):
        """Test US configuration is complete."""
        config = US_CONFIG

        assert config.jurisdiction == Jurisdiction.US
        assert config.tax_rules is not None
        assert config.trading_rules is not None
        assert config.compliance is not None
        assert config.disclaimers is not None
        assert len(config.supported_brokers) > 0
        assert len(config.supported_markets) > 0

    def test_uk_config_fca_regulated(self):
        """Test UK is FCA regulated."""
        config = UK_CONFIG

        from src.services.jurisdiction_service import RegulatoryBody

        assert RegulatoryBody.FCA in config.compliance.regulatory_bodies

    def test_eu_config_mifid_compliant(self):
        """Test EU MiFID II compliance."""
        config = EU_CONFIG

        from src.services.jurisdiction_service import RegulatoryBody

        assert RegulatoryBody.ESMA in config.compliance.regulatory_bodies
        assert config.compliance.data_residency_required is True

    def test_singapore_no_cgt(self):
        """Test Singapore has no capital gains tax."""
        config = SG_CONFIG

        assert config.tax_rules.capital_gains_short_term_rate == 0.0
        assert config.tax_rules.capital_gains_long_term_rate == 0.0

    def test_switzerland_no_cgt(self):
        """Test Switzerland has no capital gains tax."""
        config = CH_CONFIG

        assert config.tax_rules.capital_gains_short_term_rate == 0.0
        assert config.tax_rules.capital_gains_long_term_rate == 0.0

    def test_hong_kong_no_cgt(self):
        """Test Hong Kong has no capital gains tax."""
        config = HK_CONFIG

        assert config.tax_rules.capital_gains_short_term_rate == 0.0
        assert config.tax_rules.dividend_tax_rate == 0.0

    def test_australia_cgt_discount(self):
        """Test Australia CGT discount after 12 months."""
        config = AU_CONFIG

        # Short term is higher than long term (50% discount)
        assert (
            config.tax_rules.capital_gains_short_term_rate
            > config.tax_rules.capital_gains_long_term_rate
        )
        assert config.tax_rules.long_term_holding_days == 366

    def test_other_config_restricted(self):
        """Test OTHER jurisdiction has restricted features."""
        config = OTHER_CONFIG

        assert not config.is_feature_enabled(FeatureFlag.LIVE_TRADING)
        assert config.is_feature_enabled(FeatureFlag.PAPER_TRADING)


class TestGetJurisdictionServiceSingleton:
    """Test the singleton pattern."""

    def test_singleton_returns_same_instance(self):
        """Test that get_jurisdiction_service returns same instance."""
        service1 = get_jurisdiction_service()
        service2 = get_jurisdiction_service()

        assert service1 is service2


class TestComplianceAPIEndpoints:
    """Test Compliance API endpoints."""

    @pytest.fixture
    def client(self):
        """Create a test client."""
        from src.api.main import app

        return TestClient(app)

    def test_list_jurisdictions_no_auth(self, client):
        """Test listing jurisdictions without auth."""
        response = client.get("/api/v1/compliance/jurisdictions")

        assert response.status_code == 200
        data = response.json()
        assert len(data) == 9
        assert any(j["code"] == "us" for j in data)

    def test_get_jurisdiction_details_us(self, client):
        """Test getting US jurisdiction details."""
        response = client.get("/api/v1/compliance/jurisdictions/us")

        assert response.status_code == 200
        data = response.json()
        assert data["jurisdiction"] == "us"
        assert data["name"] == "United States"
        assert "features" in data
        assert "tax_rules" in data
        assert "trading_rules" in data

    def test_get_jurisdiction_details_invalid(self, client):
        """Test invalid jurisdiction returns 404."""
        response = client.get("/api/v1/compliance/jurisdictions/invalid")

        assert response.status_code == 404

    def test_get_disclaimers_with_jurisdiction_param(self, client):
        """Test getting disclaimers with jurisdiction parameter."""
        response = client.get("/api/v1/compliance/disclaimers?jurisdiction_code=us")

        assert response.status_code == 200
        data = response.json()
        assert data["jurisdiction"] == "us"
        assert "disclaimers" in data
        assert len(data["disclaimers"]) > 0

    def test_get_disclaimers_no_param_no_auth(self, client):
        """Test getting disclaimers without auth or param fails."""
        response = client.get("/api/v1/compliance/disclaimers")

        assert response.status_code == 400

    def test_get_features_requires_auth(self, client):
        """Test features endpoint requires authentication."""
        response = client.get("/api/v1/compliance/features")

        assert response.status_code == 401

    def test_check_feature_requires_auth(self, client):
        """Test feature check endpoint requires authentication."""
        response = client.get("/api/v1/compliance/features/live_trading")

        assert response.status_code == 401

    def test_get_tax_rules_requires_auth(self, client):
        """Test tax rules endpoint requires authentication."""
        response = client.get("/api/v1/compliance/tax-rules")

        assert response.status_code == 401

    def test_get_trading_rules_requires_auth(self, client):
        """Test trading rules endpoint requires authentication."""
        response = client.get("/api/v1/compliance/trading-rules")

        assert response.status_code == 401

    def test_get_terms_status_requires_auth(self, client):
        """Test terms status endpoint requires authentication."""
        response = client.get("/api/v1/compliance/terms/status")

        assert response.status_code == 401

    def test_get_kyc_status_requires_auth(self, client):
        """Test KYC status endpoint requires authentication."""
        response = client.get("/api/v1/compliance/kyc/status")

        assert response.status_code == 401
