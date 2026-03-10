"""Tests for models/valuation.py – constants, enums, dataclasses."""

from src.config.constants import RISK_FREE_RATE
from src.models.valuation import (
    EQUITY_RISK_PREMIUM,
    MATURE_COMPANY_CHARACTERISTICS,
    MAX_TERMINAL_GROWTH,
    CompanyData,
    GrowthStage,
    ValuationApproach,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestConstants:
    def test_risk_free_rate(self):
        assert 0.0 < RISK_FREE_RATE < 0.10

    def test_equity_risk_premium(self):
        assert 0.03 < EQUITY_RISK_PREMIUM < 0.08

    def test_max_terminal_growth(self):
        assert MAX_TERMINAL_GROWTH == 0.03

    def test_mature_characteristics_keys(self):
        assert "revenue_growth" in MATURE_COMPANY_CHARACTERISTICS
        assert "operating_margin" in MATURE_COMPANY_CHARACTERISTICS
        assert "return_on_capital" in MATURE_COMPANY_CHARACTERISTICS
        assert "reinvestment_rate" in MATURE_COMPANY_CHARACTERISTICS


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class TestValuationApproach:
    def test_values(self):
        assert ValuationApproach.INTRINSIC == "intrinsic"
        assert ValuationApproach.RELATIVE == "relative"
        assert ValuationApproach.CONTINGENT == "contingent"


class TestGrowthStage:
    def test_values(self):
        assert GrowthStage.STARTUP == "startup"
        assert GrowthStage.HIGH_GROWTH == "high_growth"
        assert GrowthStage.MATURE_GROWTH == "mature_growth"
        assert GrowthStage.STABLE == "stable"
        assert GrowthStage.DECLINE == "decline"


# ---------------------------------------------------------------------------
# CompanyData
# ---------------------------------------------------------------------------


class TestCompanyData:
    def test_defaults(self):
        cd = CompanyData(ticker="AAPL")
        assert cd.ticker == "AAPL"
        assert cd.name == ""
        assert cd.current_price == 0.0
        assert cd.free_cash_flow == 0.0
        assert cd.roe == 0.0

    def test_with_values(self):
        cd = CompanyData(
            ticker="MSFT",
            name="Microsoft",
            current_price=400.0,
            revenue=200e9,
            net_income=70e9,
            roe=0.35,
        )
        assert cd.revenue == 200e9
        assert cd.roe == 0.35
