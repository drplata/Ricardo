"""Tests for src/agents/fundamental_analyst – dataclass, FundamentalAnalyst init & weights."""

from __future__ import annotations

from src.agents.fundamental_analyst import FundamentalAnalysis, FundamentalAnalyst
from src.config.constants import DEFAULT_WACC

# ── FundamentalAnalysis dataclass ────────────────────────────


class TestFundamentalAnalysis:
    def test_defaults(self):
        fa = FundamentalAnalysis(
            ticker="AAPL",
            current_price=180.0,
            intrinsic_value=200.0,
        )
        assert fa.ticker == "AAPL"
        assert fa.dcf_value is None
        assert fa.fmp_dcf_value is None
        assert fa.ddm_value is None
        assert fa.comparable_value is None
        assert fa.residual_income_value is None
        assert fa.ratios == {}
        assert fa.confidence == 0.0
        assert fa.undervalued is False
        assert fa.upside_potential == 0.0
        assert fa.verdict == "HOLD"
        assert fa.errors == []
        assert fa.company_rating is None
        assert fa.analyst_target is None

    def test_with_all_fields(self):
        fa = FundamentalAnalysis(
            ticker="MSFT",
            current_price=400.0,
            intrinsic_value=450.0,
            dcf_value=440.0,
            fmp_dcf_value=460.0,
            ddm_value=430.0,
            comparable_value=455.0,
            residual_income_value=420.0,
            ratios={"pe": 35.0, "pb": 12.0},
            confidence=85.0,
            undervalued=True,
            upside_potential=0.125,
            verdict="BUY",
            errors=["minor warning"],
            company_rating="A+",
            rating_recommendation="Strong Buy",
            analyst_target=470.0,
            analyst_count=30,
        )
        assert fa.fmp_dcf_value == 460.0
        assert fa.company_rating == "A+"
        assert fa.analyst_count == 30

    def test_to_dict_keys(self):
        fa = FundamentalAnalysis(
            ticker="X",
            current_price=10,
            intrinsic_value=12,
        )
        d = fa.to_dict()
        expected_keys = {
            "ticker",
            "current_price",
            "intrinsic_value",
            "asset_class",
            "dcf_value",
            "fmp_dcf_value",
            "ddm_value",
            "comparable_value",
            "residual_income_value",
            "ratios",
            "confidence",
            "undervalued",
            "upside_potential",
            "verdict",
            "errors",
            "company_rating",
            "rating_recommendation",
            "analyst_target",
            "analyst_count",
        }
        assert set(d.keys()) == expected_keys

    def test_to_dict_values(self):
        fa = FundamentalAnalysis(
            ticker="GOOG",
            current_price=150,
            intrinsic_value=170,
            confidence=72.5,
            undervalued=True,
            verdict="BUY",
        )
        d = fa.to_dict()
        assert d["ticker"] == "GOOG"
        assert d["current_price"] == 150
        assert d["confidence"] == 72.5
        assert d["undervalued"] is True

    def test_list_fields_independent(self):
        fa1 = FundamentalAnalysis(ticker="A", current_price=1, intrinsic_value=1)
        fa2 = FundamentalAnalysis(ticker="B", current_price=1, intrinsic_value=1)
        fa1.errors.append("err")
        assert fa2.errors == []


# ── FundamentalAnalyst class ─────────────────────────────────


class TestFundamentalAnalyst:
    def test_default_init(self):
        fa = FundamentalAnalyst()
        assert "dcf" in fa.models
        assert "ddm" in fa.models
        assert "comparable" in fa.models
        assert fa.wacc == DEFAULT_WACC
        assert fa.terminal_growth == FundamentalAnalyst.DEFAULT_TERMINAL_GROWTH
        assert fa.max_retries == 3

    def test_custom_init(self):
        fa = FundamentalAnalyst(models=["dcf"], wacc=0.08, terminal_growth=0.02)
        assert fa.models == ["dcf"]
        assert fa.wacc == 0.08
        assert fa.terminal_growth == 0.02

    def test_model_weights(self):
        weights = FundamentalAnalyst.MODEL_WEIGHTS
        assert "dcf" in weights
        assert "fmp_dcf" in weights
        assert "ddm" in weights
        assert "comparable" in weights
        assert "residual_income" in weights
        total = sum(weights.values())
        assert abs(total - 1.0) < 0.01, f"Weights should sum to 1.0, got {total}"

    def test_fmp_dcf_has_highest_weight(self):
        w = FundamentalAnalyst.MODEL_WEIGHTS
        assert w["fmp_dcf"] == max(w.values())

    def test_default_constants(self):
        assert DEFAULT_WACC == 0.10
        assert FundamentalAnalyst.DEFAULT_TERMINAL_GROWTH == 0.025
        assert FundamentalAnalyst.DEFAULT_PROJECTION_YEARS == 5
