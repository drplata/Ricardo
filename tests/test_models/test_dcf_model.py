"""Tests for src/models/dcf_model.py"""

from src.models.dcf_model import DCFModel, DCFResult


class TestDCFResult:
    def test_to_dict(self):
        r = DCFResult(
            ticker="AAPL",
            intrinsic_value=180.0,
            enterprise_value=3e12,
            current_price=170.0,
            upside_potential=0.06,
            undervalued=True,
            wacc=0.10,
            terminal_growth=0.025,
            projection_years=5,
        )
        d = r.to_dict()
        assert d["ticker"] == "AAPL"
        assert d["undervalued"] is True


class TestDCFModel:
    def test_init_defaults(self):
        m = DCFModel("AAPL")
        assert m.wacc == 0.10
        assert m.terminal_growth == 0.025
        assert m.projection_years == 5

    # ── calculate_cagr ──

    def test_cagr_basic(self):
        m = DCFModel("AAPL")
        cagr = m.calculate_cagr([100, 110, 121, 133.1])
        expected = (133.1 / 100) ** (1 / 3) - 1
        assert abs(cagr - expected) < 0.01

    def test_cagr_single_value(self):
        m = DCFModel("AAPL")
        assert m.calculate_cagr([100]) == 0.0

    def test_cagr_negative_start(self):
        m = DCFModel("AAPL")
        # Negative FCF – falls back to average growth rates
        cagr = m.calculate_cagr([-50, 100, 200])
        assert isinstance(cagr, float)

    def test_cagr_bounded(self):
        m = DCFModel("AAPL")
        cagr = m.calculate_cagr([10, 20, 40, 80, 160])  # 100% CAGR
        assert cagr <= 0.25
        assert cagr >= -0.10

    # ── project_cash_flows ──

    def test_project_basic(self):
        m = DCFModel("AAPL", projection_years=5)
        projected = m.project_cash_flows([100, 110, 121], cagr=0.10)
        assert len(projected) == 5
        assert all(p > 0 for p in projected)

    def test_project_high_growth_decays(self):
        m = DCFModel("AAPL", terminal_growth=0.025, projection_years=10)
        projected = m.project_cash_flows([100], cagr=0.20)
        # Growth rate should decay towards terminal
        growth_last = (projected[-1] / projected[-2]) - 1 if len(projected) >= 2 else 0
        # Not exact check but should be less than initial 20%
        assert growth_last < 0.20

    # ── calculate_present_value ──

    def test_pv_basic(self):
        m = DCFModel("AAPL", wacc=0.10)
        cf = [100, 100, 100]
        pv = m.calculate_present_value(cf)
        expected = 100 / 1.1 + 100 / 1.1**2 + 100 / 1.1**3
        assert abs(pv - expected) < 0.01

    def test_pv_empty(self):
        m = DCFModel("AAPL")
        assert m.calculate_present_value([]) == 0.0

    # ── calculate_terminal_value ──

    def test_terminal_value_basic(self):
        m = DCFModel("AAPL", wacc=0.10, terminal_growth=0.025)
        tv, warnings = m.calculate_terminal_value(100.0)
        expected = 100 * 1.025 / (0.10 - 0.025)
        assert abs(tv - expected) < 1.0
        assert isinstance(warnings, list)

    def test_terminal_value_negative_fcf(self):
        m = DCFModel("AAPL")
        tv, warnings = m.calculate_terminal_value(-50.0)
        assert tv > 0  # Uses exit multiple
        assert len(warnings) > 0

    def test_terminal_value_wacc_near_growth(self):
        m = DCFModel("AAPL", wacc=0.03, terminal_growth=0.025)
        tv, warnings = m.calculate_terminal_value(100.0)
        assert tv > 0
        assert len(warnings) > 0

    def test_terminal_value_capped(self):
        """Terminal value should be capped at 50x FCF."""
        m = DCFModel("AAPL", wacc=0.035, terminal_growth=0.03)  # Very tight spread
        tv, warnings = m.calculate_terminal_value(100.0)
        assert tv <= 100.0 * 50 + 1  # Allow small tolerance

    # ── sensitivity_analysis ──

    def test_sensitivity_analysis(self):
        m = DCFModel("AAPL", wacc=0.10, terminal_growth=0.025, projection_years=5)
        projected = [100, 110, 121, 133, 146]
        sens = m._sensitivity_analysis(projected)
        assert "wacc_+1%" in sens
        assert "wacc_-1%" in sens
        assert len(sens) >= 4

    def test_sensitivity_empty(self):
        m = DCFModel("AAPL")
        assert m._sensitivity_analysis([]) == {}

    # ── _calculate_confidence ──

    def test_confidence_good_data(self):
        m = DCFModel("AAPL")
        conf = m._calculate_confidence([100, 110, 120, 130], cagr=0.10, errors=[])
        assert conf > 70

    def test_confidence_negative_fcf(self):
        m = DCFModel("AAPL")
        conf = m._calculate_confidence([-50, 100, -30, 200], cagr=0.10, errors=[])
        assert conf < 80  # Penalized for negative years

    def test_confidence_extreme_growth(self):
        m = DCFModel("AAPL")
        conf = m._calculate_confidence([100, 110, 120, 130], cagr=0.22, errors=[])
        assert conf < 90  # Penalized for extreme growth

    # ── analyze shortcut ──

    def test_analyze_returns_dict(self):
        """analyze() creates a DCF and calls to_dict on the result."""
        from unittest.mock import MagicMock, patch

        m = DCFModel("AAPL")
        with patch.object(m, "calculate_intrinsic_value") as mock_calc:
            mock_result = MagicMock()
            mock_result.to_dict.return_value = {"ticker": "AAPL"}
            mock_calc.return_value = mock_result
            d = m.analyze()
            assert d["ticker"] == "AAPL"
