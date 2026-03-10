"""Tests for src/models/valuation – dataclasses, enums, constants, and pure helpers."""

from __future__ import annotations

# ── Constants ────────────────────────────────────────────────
from src.config.constants import RISK_FREE_RATE
from src.models.valuation import (
    EQUITY_RISK_PREMIUM,
    MATURE_COMPANY_CHARACTERISTICS,
    MAX_TERMINAL_GROWTH,
    CompanyData,
    CompositeValuation,
    GrowthStage,
    ValuationApproach,
    ValuationResult,
)


class TestConstants:
    def test_risk_free_rate_range(self):
        assert 0 < RISK_FREE_RATE < 0.10

    def test_erp_range(self):
        assert 0.03 < EQUITY_RISK_PREMIUM < 0.08

    def test_max_terminal_growth(self):
        assert MAX_TERMINAL_GROWTH == 0.03

    def test_mature_company_keys(self):
        expected = {"revenue_growth", "operating_margin", "return_on_capital", "reinvestment_rate"}
        assert set(MATURE_COMPANY_CHARACTERISTICS.keys()) == expected


# ── Enums ────────────────────────────────────────────────────


class TestValuationApproach:
    def test_members(self):
        assert ValuationApproach.INTRINSIC == "intrinsic"
        assert ValuationApproach.RELATIVE == "relative"
        assert ValuationApproach.CONTINGENT == "contingent"

    def test_count(self):
        assert len(ValuationApproach) == 3


class TestGrowthStage:
    def test_members(self):
        assert GrowthStage.STARTUP == "startup"
        assert GrowthStage.HIGH_GROWTH == "high_growth"
        assert GrowthStage.STABLE == "stable"
        assert GrowthStage.DECLINE == "decline"

    def test_count(self):
        assert len(GrowthStage) == 5


# ── CompanyData ──────────────────────────────────────────────


class TestCompanyData:
    def test_defaults(self):
        c = CompanyData(ticker="AAPL")
        assert c.ticker == "AAPL"
        assert c.current_price == 0.0
        assert c.beta == 1.0
        assert c.historical_fcf == []

    def test_all_fields(self):
        c = CompanyData(
            ticker="MSFT",
            name="Microsoft",
            sector="Technology",
            current_price=400.0,
            market_cap=3e12,
            revenue=200e9,
            eps=11.0,
            beta=0.95,
            roe=0.40,
        )
        assert c.name == "Microsoft"
        assert c.eps == 11.0
        assert c.market_cap == 3e12

    def test_list_fields_independent(self):
        c1 = CompanyData(ticker="A")
        c2 = CompanyData(ticker="B")
        c1.historical_fcf.append(100)
        assert c2.historical_fcf == []  # no shared state


# ── ValuationResult ──────────────────────────────────────────


class TestValuationResult:
    def test_creation(self):
        r = ValuationResult(
            ticker="AAPL",
            method="dcf",
            intrinsic_value=200.0,
            current_price=180.0,
            upside_potential=0.111,
            undervalued=True,
            recommendation="BUY",
            confidence=75.0,
        )
        assert r.ticker == "AAPL"
        assert r.undervalued is True
        assert r.warnings == []
        assert r.errors == []

    def test_to_dict(self):
        r = ValuationResult(
            ticker="MSFT",
            method="ddm",
            intrinsic_value=400.123,
            current_price=380.456,
            upside_potential=0.05167,
            undervalued=True,
            recommendation="HOLD",
            confidence=60.789,
        )
        d = r.to_dict()
        assert d["intrinsic_value"] == 400.12
        assert d["current_price"] == 380.46
        assert d["upside_potential"] == 0.0517
        assert d["confidence"] == 60.8
        assert d["method"] == "ddm"

    def test_to_dict_includes_all_keys(self):
        r = ValuationResult(
            ticker="X",
            method="m",
            intrinsic_value=1,
            current_price=1,
            upside_potential=0,
            undervalued=False,
            recommendation="HOLD",
            confidence=0,
            details={"key": "val"},
            data_quality=50.0,
            warnings=["w1"],
            errors=["e1"],
        )
        d = r.to_dict()
        assert "details" in d
        assert "data_quality" in d
        assert d["warnings"] == ["w1"]
        assert d["errors"] == ["e1"]


# ── CompositeValuation ───────────────────────────────────────


class TestCompositeValuation:
    def test_defaults(self):
        cv = CompositeValuation(ticker="AAPL", current_price=180.0)
        assert cv.dcf_value is None
        assert cv.ddm_value is None
        assert cv.composite_value == 0.0
        assert cv.recommendation == "HOLD"
        assert cv.results == []

    def test_with_values(self):
        cv = CompositeValuation(
            ticker="GOOG",
            current_price=150.0,
            dcf_value=170.0,
            ddm_value=160.0,
            comparable_value=165.0,
            composite_value=165.0,
            upside_potential=0.10,
            recommendation="BUY",
            confidence=80.0,
        )
        assert cv.dcf_value == 170.0
        assert cv.comparable_value == 165.0
        assert cv.confidence == 80.0
