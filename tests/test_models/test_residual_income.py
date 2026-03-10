"""Tests for src/models/residual_income.py"""

from src.models.residual_income import (
    ResidualIncomeModel,
    ResidualIncomeResult,
    calculate_residual_income,
)


class TestResidualIncomeResult:
    def test_to_dict(self):
        r = ResidualIncomeResult(
            ticker="JNJ",
            intrinsic_value=180.0,
            current_price=160.0,
            upside_potential=0.125,
            undervalued=True,
            book_value_per_share=55.0,
            cost_of_equity=0.10,
            terminal_growth=0.03,
            projection_years=5,
        )
        d = r.to_dict()
        assert d["ticker"] == "JNJ"
        assert d["undervalued"] is True


class TestResidualIncomeModel:
    def test_init(self):
        m = ResidualIncomeModel("JNJ")
        assert m.cost_of_equity == 0.10
        assert m.projection_years == 5

    # ── project_financials ──

    def test_project_financials_basic(self):
        m = ResidualIncomeModel("JNJ", cost_of_equity=0.10, projection_years=5)
        eps_list, roe_list, bvps_list = m.project_financials(
            bvps=50.0, eps=5.0, roe=0.15, payout_ratio=0.4
        )
        assert len(eps_list) == 5
        assert len(roe_list) == 5
        assert len(bvps_list) == 5
        # ROE should decay toward cost_of_equity
        assert roe_list[-1] < 0.15

    def test_project_financials_low_roe(self):
        m = ResidualIncomeModel("JNJ", cost_of_equity=0.10, projection_years=3)
        eps_list, roe_list, bvps_list = m.project_financials(
            bvps=50.0, eps=3.0, roe=0.06, payout_ratio=0.3
        )
        # ROE should converge toward cost_of_equity from below
        assert roe_list[-1] > 0.06

    def test_project_bvps_increases(self):
        m = ResidualIncomeModel("JNJ", projection_years=5)
        _, _, bvps_list = m.project_financials(bvps=50.0, eps=5.0, roe=0.12, payout_ratio=0.3)
        # With retention, BVPS should increase
        assert bvps_list[-1] > 50.0

    # ── calculate_residual_income ──

    def test_residual_income_positive(self):
        m = ResidualIncomeModel("JNJ", cost_of_equity=0.10)
        ri = m.calculate_residual_income(
            projected_eps=[7.0, 7.5, 8.0],
            projected_bvps=[55.0, 59.0, 63.0],
            initial_bvps=50.0,
        )
        assert len(ri) == 3
        # RI_1 = 7.0 - 0.10 * 50.0 = 2.0
        assert abs(ri[0] - 2.0) < 0.01

    def test_residual_income_negative(self):
        m = ResidualIncomeModel("JNJ", cost_of_equity=0.15)
        ri = m.calculate_residual_income(
            projected_eps=[3.0, 3.1, 3.2],
            projected_bvps=[51.0, 52.0, 53.0],
            initial_bvps=50.0,
        )
        # RI_1 = 3.0 - 0.15 * 50 = 3.0 - 7.5 = -4.5
        assert ri[0] < 0

    # ── calculate_present_value ──

    def test_pv(self):
        m = ResidualIncomeModel("JNJ", cost_of_equity=0.10)
        pv = m.calculate_present_value([2.0, 2.0, 2.0])
        expected = 2 / 1.1 + 2 / 1.1**2 + 2 / 1.1**3
        assert abs(pv - expected) < 0.01

    # ── calculate_terminal_value ──

    def test_terminal_value_positive(self):
        m = ResidualIncomeModel("JNJ", cost_of_equity=0.10, terminal_growth=0.03)
        tv = m.calculate_terminal_value(2.0)
        expected = 2.0 * 1.03 / (0.10 - 0.03)
        assert abs(tv - expected) < 0.1

    def test_terminal_value_negative_ri(self):
        m = ResidualIncomeModel("JNJ", cost_of_equity=0.10, terminal_growth=0.03)
        tv = m.calculate_terminal_value(-1.0)
        assert tv == 0  # Floored at 0

    def test_terminal_value_growth_exceeds_cost(self):
        m = ResidualIncomeModel("JNJ", cost_of_equity=0.10, terminal_growth=0.12)
        tv = m.calculate_terminal_value(2.0)
        assert tv > 0  # g_l gets clamped

    # ── _calculate_confidence ──

    def test_confidence_good(self):
        m = ResidualIncomeModel("JNJ")
        conf = m._calculate_confidence(50.0, 0.12, [2.0, 2.5, 3.0], [], [])
        assert conf > 80

    def test_confidence_extreme_roe(self):
        m = ResidualIncomeModel("JNJ")
        conf = m._calculate_confidence(50.0, 0.35, [2.0], [], [])
        assert conf < 90

    def test_confidence_negative_ri(self):
        m = ResidualIncomeModel("JNJ")
        conf = m._calculate_confidence(50.0, 0.12, [-1.0, -0.5, 0.5], [], [])
        assert conf < 100

    # ── error result ──

    def test_create_error_result(self):
        m = ResidualIncomeModel("JNJ")
        r = m._create_error_result(["test"], 160.0, 50.0)
        assert r.intrinsic_value == 0.0
        assert r.errors == ["test"]


class TestLegacyFunction:
    def test_calculate_residual_income(self):
        result = calculate_residual_income("JNJ", 500, 3000, 0.10)
        assert result["ticker"] == "JNJ"
        assert result["residual_income"] == 500 - 3000 * 0.10
        assert result["undervalued"] == (result["residual_income"] > 0)

    def test_negative_residual(self):
        result = calculate_residual_income("JNJ", 100, 3000, 0.10)
        assert result["residual_income"] < 0
        assert result["undervalued"] is False
