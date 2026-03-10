"""
Tests for Financial Ratios

Tests the financial ratio calculations in the tools module.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from src.tools.financial_ratios import (
    calculate_asset_turnover,
    calculate_current_ratio,
    calculate_debt_to_equity_ratio,
    calculate_net_profit_margin,
    calculate_operating_margin,
    calculate_pe_ratio,
    calculate_quick_ratio,
    calculate_return_on_equity,
    calculate_roe,
)


class TestPERatio:
    """Tests for P/E ratio calculation."""

    def test_pe_ratio_normal_case(self):
        """Test P/E ratio with normal values."""
        pe = calculate_pe_ratio(price=100, earnings_per_share=10)

        assert pe == pytest.approx(10.0, rel=1e-2)

    def test_pe_ratio_zero_earnings(self):
        """Test P/E ratio with zero earnings."""
        pe = calculate_pe_ratio(price=100, earnings_per_share=0)

        # Should return None for invalid
        assert pe is None

    def test_pe_ratio_negative_earnings(self):
        """Test P/E ratio with negative earnings."""
        pe = calculate_pe_ratio(price=100, earnings_per_share=-5)

        # Should return None for negative earnings
        assert pe is None


class TestDebtToEquity:
    """Tests for Debt to Equity ratio."""

    def test_debt_to_equity_normal(self):
        """Test D/E ratio with normal values."""
        de = calculate_debt_to_equity_ratio(total_debt=50, total_equity=100)

        assert de == pytest.approx(0.5, rel=1e-2)

    def test_debt_to_equity_zero_equity(self):
        """Test D/E ratio with zero equity."""
        de = calculate_debt_to_equity_ratio(total_debt=50, total_equity=0)

        assert de is None


class TestReturnOnEquity:
    """Tests for Return on Equity calculation."""

    def test_roe_normal_case(self):
        """Test ROE with normal values."""
        roe = calculate_return_on_equity(net_income=20, total_equity=100)

        assert roe == pytest.approx(0.2, rel=1e-2)

    def test_roe_zero_equity(self):
        """Test ROE with zero equity."""
        roe = calculate_return_on_equity(net_income=20, total_equity=0)

        assert roe is None

    def test_roe_negative_income(self):
        """Test ROE with negative income."""
        roe = calculate_return_on_equity(net_income=-10, total_equity=100)

        assert roe == pytest.approx(-0.1, rel=1e-2)

    def test_roe_alternate_function(self):
        """Test the calculate_roe function."""
        roe = calculate_roe(net_income=30, shareholder_equity=150)

        assert roe == pytest.approx(0.2, rel=1e-2)


class TestCurrentRatio:
    """Tests for Current Ratio calculation."""

    def test_current_ratio_normal(self):
        """Test current ratio with normal values."""
        cr = calculate_current_ratio(current_assets=200, current_liabilities=100)

        assert cr == pytest.approx(2.0, rel=1e-2)

    def test_current_ratio_zero_liabilities(self):
        """Test current ratio with zero liabilities."""
        cr = calculate_current_ratio(current_assets=200, current_liabilities=0)

        assert cr is None


class TestQuickRatio:
    """Tests for Quick Ratio calculation."""

    def test_quick_ratio_normal(self):
        """Test quick ratio with normal values."""
        qr = calculate_quick_ratio(current_assets=200, inventory=50, current_liabilities=100)

        # (200 - 50) / 100 = 1.5
        assert qr == pytest.approx(1.5, rel=1e-2)

    def test_quick_ratio_zero_liabilities(self):
        """Test quick ratio with zero liabilities."""
        qr = calculate_quick_ratio(current_assets=200, inventory=50, current_liabilities=0)

        assert qr is None


class TestOperatingMargin:
    """Tests for Operating Margin calculation."""

    def test_operating_margin_normal(self):
        """Test operating margin with normal values."""
        margin = calculate_operating_margin(operating_income=50, revenue=500)

        assert margin == pytest.approx(0.10, rel=1e-2)

    def test_operating_margin_zero_revenue(self):
        """Test operating margin with zero revenue."""
        margin = calculate_operating_margin(operating_income=50, revenue=0)

        assert margin is None


class TestNetProfitMargin:
    """Tests for Net Profit Margin calculation."""

    def test_net_profit_margin_normal(self):
        """Test net profit margin with normal values."""
        margin = calculate_net_profit_margin(net_income=25, revenue=500)

        assert margin == pytest.approx(0.05, rel=1e-2)

    def test_net_profit_margin_zero_revenue(self):
        """Test net profit margin with zero revenue."""
        margin = calculate_net_profit_margin(net_income=25, revenue=0)

        assert margin is None


class TestAssetTurnover:
    """Tests for Asset Turnover calculation."""

    def test_asset_turnover_normal(self):
        """Test asset turnover with normal values."""
        turnover = calculate_asset_turnover(revenue=1000, total_assets=500)

        assert turnover == pytest.approx(2.0, rel=1e-2)

    def test_asset_turnover_zero_assets(self):
        """Test asset turnover with zero assets."""
        turnover = calculate_asset_turnover(revenue=1000, total_assets=0)

        assert turnover is None


class TestFinancialRatiosIntegration:
    """Integration tests for financial ratios."""

    def test_calculate_multiple_ratios(self):
        """Test calculating multiple ratios for a company."""
        # Sample financial data
        price = 175.0
        eps = 6.05
        total_debt = 111088000000
        total_equity = 62146000000
        net_income = 96995000000
        revenue = 383285000000
        current_assets = 143566000000
        current_liabilities = 145308000000
        inventory = 6331000000
        total_assets = 352583000000
        operating_income = 114301000000

        # Calculate ratios
        pe = calculate_pe_ratio(price, eps)
        de = calculate_debt_to_equity_ratio(total_debt, total_equity)
        roe = calculate_return_on_equity(net_income, total_equity)
        cr = calculate_current_ratio(current_assets, current_liabilities)
        qr = calculate_quick_ratio(current_assets, inventory, current_liabilities)
        op_margin = calculate_operating_margin(operating_income, revenue)
        asset_turn = calculate_asset_turnover(revenue, total_assets)

        # All should return valid numbers
        assert pe is not None and pe > 0
        assert de is not None and de > 0
        assert roe is not None and roe > 0
        assert cr is not None and cr > 0
        assert qr is not None and qr > 0
        assert op_margin is not None and op_margin > 0
        assert asset_turn is not None and asset_turn > 0
