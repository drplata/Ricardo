"""Tests for src/models/ddm_model.py"""

import pytest

from src.models.ddm_model import DDMResult, DDMVariant, DividendDiscountModel


class TestDDMVariant:
    def test_values(self):
        assert DDMVariant.GORDON.value == "gordon"
        assert DDMVariant.TWO_STAGE.value == "two_stage"
        assert DDMVariant.H_MODEL.value == "h_model"


class TestDDMResult:
    def test_to_dict(self):
        r = DDMResult(
            ticker="KO",
            variant="gordon",
            intrinsic_value=60.0,
            current_price=55.0,
            upside_potential=0.09,
            undervalued=True,
            current_dividend=1.84,
            cost_of_equity=0.10,
            terminal_growth=0.03,
        )
        d = r.to_dict()
        assert d["ticker"] == "KO"
        assert d["undervalued"] is True


class TestDividendDiscountModel:
    def test_init_defaults(self):
        m = DividendDiscountModel("KO")
        assert m.cost_of_equity == 0.10
        assert m.terminal_growth == 0.03
        assert m.variant == DDMVariant.GORDON

    def test_init_legacy_params(self):
        m = DividendDiscountModel("KO", discount_rate=0.08, growth_rate=0.04)
        assert m.cost_of_equity == 0.08
        assert m.terminal_growth == 0.04

    # ── Pure math: calculate_dividend_growth ──

    def test_dividend_growth_cagr(self):
        m = DividendDiscountModel("KO")
        history = [1.0, 1.05, 1.10, 1.16, 1.22]
        g = m.calculate_dividend_growth(history)
        assert abs(g - ((1.22 / 1.0) ** (1 / 4) - 1)) < 1e-6

    def test_dividend_growth_short_history(self):
        m = DividendDiscountModel("KO")
        g = m.calculate_dividend_growth([1.0])
        assert g == m.terminal_growth  # fallback

    def test_dividend_growth_negative_start(self):
        m = DividendDiscountModel("KO")
        g = m.calculate_dividend_growth([0, 1.0, 2.0])
        assert g == m.terminal_growth

    def test_dividend_growth_bounded(self):
        m = DividendDiscountModel("KO")
        g = m.calculate_dividend_growth([0.1, 0.2, 0.5, 1.5, 5.0])
        assert g <= 0.20
        assert g >= -0.10

    # ── Pure math: gordon_growth_model ──

    def test_gordon_basic(self):
        m = DividendDiscountModel("KO", cost_of_equity=0.10, terminal_growth=0.03)
        value, warnings = m.gordon_growth_model(dividend=2.0, growth=0.03)
        expected = 2.0 * 1.03 / (0.10 - 0.03)
        assert abs(value - expected) < 0.01
        assert isinstance(warnings, list)

    def test_gordon_zero_dividend(self):
        m = DividendDiscountModel("KO")
        value, warnings = m.gordon_growth_model(dividend=0, growth=0.03)
        assert value == 0.0
        assert "not applicable" in warnings[0].lower()

    def test_gordon_growth_near_cost(self):
        m = DividendDiscountModel("KO", cost_of_equity=0.10)
        value, warnings = m.gordon_growth_model(dividend=2.0, growth=0.099)
        assert value > 0
        assert len(warnings) > 0  # Should warn about singularity

    def test_gordon_high_payout(self):
        m = DividendDiscountModel("KO")
        _, warnings = m.gordon_growth_model(dividend=2.0, growth=0.03, payout_ratio=1.5)
        assert any("unsustainable" in w.lower() for w in warnings)

    # ── Pure math: two_stage_ddm ──

    def test_two_stage_basic(self):
        m = DividendDiscountModel("KO", cost_of_equity=0.10, terminal_growth=0.03)
        value, projected, warnings = m.two_stage_ddm(
            dividend=2.0, initial_growth=0.08, high_growth_years=5
        )
        assert value > 0
        assert len(projected) == 5
        assert projected[0] == pytest.approx(2.0 * 1.08, rel=0.01)

    def test_two_stage_zero_dividend(self):
        m = DividendDiscountModel("KO")
        value, projected, warnings = m.two_stage_ddm(dividend=0, initial_growth=0.08)
        assert value == 0.0

    # ── Pure math: h_model ──

    def test_h_model_basic(self):
        m = DividendDiscountModel("KO", cost_of_equity=0.10, terminal_growth=0.03)
        value = m.h_model(dividend=2.0, initial_growth=0.12, years_to_stable=10)
        assert value > 0

    def test_h_model_growth_exceeds_cost(self):
        m = DividendDiscountModel("KO", cost_of_equity=0.10, terminal_growth=0.12)
        value = m.h_model(dividend=2.0, initial_growth=0.15)
        # g_l clamped to cost_of_equity - 0.02
        assert value > 0

    # ── Legacy methods ──

    def test_legacy_present_value(self):
        m = DividendDiscountModel("KO", dividends=[2.0, 2.1, 2.2])
        pv = m.calculate_present_value()
        assert pv > 0

    def test_legacy_terminal_value(self):
        m = DividendDiscountModel(
            "KO", dividends=[2.0, 2.1, 2.2], discount_rate=0.10, growth_rate=0.03
        )
        tv = m.calculate_terminal_value()
        assert tv > 0

    def test_legacy_no_dividends(self):
        m = DividendDiscountModel("KO")
        assert m.calculate_present_value() == 0.0
        assert m.calculate_terminal_value() == 0.0

    # ── Confidence ──

    def test_confidence_full_history(self):
        m = DividendDiscountModel("KO")
        conf = m._calculate_confidence(
            [1.0, 1.1, 1.2, 1.3, 1.4],
            {"payout_ratio": 0.5, "dividend_yield": 0.03},
            errors=[],
            warnings=[],
        )
        assert conf > 80

    def test_confidence_high_payout(self):
        m = DividendDiscountModel("KO")
        conf = m._calculate_confidence(
            [1.0, 1.1, 1.2, 1.3, 1.4],
            {"payout_ratio": 1.5, "dividend_yield": 0.03},
            errors=[],
            warnings=[],
        )
        assert conf < 90  # Penalized

    def test_confidence_with_errors(self):
        m = DividendDiscountModel("KO")
        conf = m._calculate_confidence(
            [1.0, 1.1],
            {"payout_ratio": 0.5, "dividend_yield": 0.03},
            errors=["some error"],
            warnings=["some warning"],
        )
        assert conf < 80

    # ── Error result ──

    def test_create_error_result(self):
        m = DividendDiscountModel("KO")
        r = m._create_error_result(["test error"])
        assert r.intrinsic_value == 0.0
        assert r.errors == ["test error"]
