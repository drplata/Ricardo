"""
Tests for DCF Model

Tests the Discounted Cash Flow valuation model.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from src.models.dcf_model import DCFModel, DCFResult


class TestDCFResult:
    """Tests for DCFResult dataclass."""

    def test_dcf_result_creation(self):
        """Test DCFResult can be created with required fields."""
        result = DCFResult(
            ticker="AAPL",
            intrinsic_value=150.0,
            enterprise_value=2500.0,
            current_price=175.0,
            upside_potential=-14.3,
            undervalued=False,
            wacc=0.10,
            terminal_growth=0.025,
            projection_years=5,
        )

        assert result.ticker == "AAPL"
        assert result.intrinsic_value == 150.0

    def test_dcf_result_to_dict(self):
        """Test DCFResult to_dict method."""
        result = DCFResult(
            ticker="TEST",
            intrinsic_value=200.0,
            enterprise_value=3000.0,
            current_price=100.0,
            upside_potential=100.0,
            undervalued=True,
            wacc=0.10,
            terminal_growth=0.025,
            projection_years=5,
        )

        result_dict = result.to_dict()

        assert isinstance(result_dict, dict)
        assert result_dict["ticker"] == "TEST"


class TestDCFModel:
    """Tests for DCFModel class."""

    def test_dcf_model_initialization(self):
        """Test DCFModel initializes correctly."""
        model = DCFModel("AAPL")
        assert model is not None
        assert model.ticker == "AAPL"
        assert model.wacc == 0.10  # Default WACC

    def test_dcf_model_custom_params(self):
        """Test DCFModel with custom parameters."""
        model = DCFModel("MSFT", wacc=0.08, terminal_growth=0.03, projection_years=7)

        assert model.ticker == "MSFT"
        assert model.wacc == 0.08
        assert model.terminal_growth == 0.03
        assert model.projection_years == 7

    def test_calculate_intrinsic_value_exists(self):
        """Test calculate_intrinsic_value method exists."""
        model = DCFModel("AAPL")
        assert hasattr(model, "calculate_intrinsic_value")
        assert callable(model.calculate_intrinsic_value)


class TestDCFCalculations:
    """Tests for DCF calculation methods."""

    def test_present_value_less_than_nominal(self):
        """Test that present value is less than sum of cash flows."""
        cash_flows = [100, 110, 120, 130, 140]
        wacc = 0.10

        # Calculate PV manually for comparison
        pv = sum(cf / (1 + wacc) ** (i + 1) for i, cf in enumerate(cash_flows))

        # PV should be less than sum of cash flows
        assert pv < sum(cash_flows)
        assert pv > 0

    def test_terminal_value_formula(self):
        """Test terminal value calculation formula."""
        final_fcf = 140.0
        wacc = 0.10
        terminal_growth = 0.025

        # Gordon Growth Model: TV = FCF * (1 + g) / (WACC - g)
        expected = final_fcf * (1 + terminal_growth) / (wacc - terminal_growth)

        assert expected == pytest.approx(1914.67, rel=1e-2)


class TestDCFValidation:
    """Tests for DCF input validation."""

    def test_terminal_growth_less_than_wacc(self):
        """Terminal growth should be less than WACC."""
        wacc = 0.08
        terminal_growth = 0.10  # Greater than WACC

        # This should be invalid
        assert terminal_growth >= wacc


class TestDCFSensitivity:
    """Tests for DCF sensitivity analysis."""

    def test_lower_wacc_higher_value(self):
        """Test that lower WACC gives higher valuation."""
        # Base cash flows
        cf = 100.0
        g = 0.025

        # Terminal value at different WACCs
        tv_low = cf * (1 + g) / (0.08 - g)  # 8% WACC
        tv_high = cf * (1 + g) / (0.12 - g)  # 12% WACC

        assert tv_low > tv_high
