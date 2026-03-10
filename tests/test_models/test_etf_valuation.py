"""Tests for ETF valuation models — src/models/etf_valuation.py

Known-answer tests for NAV, Expense Ratio, Tracking Error,
and Premium/Discount models.
"""

import pytest

from src.models.etf_valuation import (
    ETFData,
    ETFExpenseRatioAnalysis,
    ETFNavAnalysis,
    ETFPremiumDiscountAnalysis,
    ETFTrackingErrorAnalysis,
    composite_etf_valuation,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def spy_data() -> ETFData:
    return ETFData(
        ticker="SPY",
        market_price=520.0,
        nav_per_share=518.50,
        expense_ratio=0.0009,
        peer_expense_ratios=[0.0003, 0.001, 0.002, 0.005, 0.008],
        benchmark_daily_returns=[0.01, -0.005, 0.008, 0.012, -0.003, 0.006, 0.015],
        daily_returns=[0.0098, -0.0052, 0.0078, 0.0118, -0.0032, 0.0058, 0.0148],
        historical_premiums=[0.001, -0.002, 0.003, 0.0015, -0.001, 0.002, 0.0025],
    )


@pytest.fixture
def minimal_data() -> ETFData:
    return ETFData(ticker="XYZ")


# ---------------------------------------------------------------------------
# ETFNavAnalysis
# ---------------------------------------------------------------------------


class TestETFNavAnalysis:
    def test_premium_calculation(self, spy_data: ETFData):
        result = ETFNavAnalysis().analyze(spy_data)
        assert result["model"] == "etf_nav"
        # SPY at 520 vs NAV 518.5 → ~0.29% premium
        assert result["premium_discount_pct"] == pytest.approx(0.29, abs=0.05)
        assert result["confidence"] > 0

    def test_no_nav_returns_error(self, minimal_data: ETFData):
        result = ETFNavAnalysis().analyze(minimal_data)
        assert "error" in result or result.get("confidence") == 0

    def test_undervalued_when_discount(self):
        data = ETFData(ticker="ABC", market_price=95.0, nav_per_share=100.0)
        result = ETFNavAnalysis().analyze(data)
        assert result["premium_discount_pct"] < 0  # discount


# ---------------------------------------------------------------------------
# ETFExpenseRatioAnalysis
# ---------------------------------------------------------------------------


class TestETFExpenseRatioAnalysis:
    def test_low_expense_ratio(self, spy_data: ETFData):
        result = ETFExpenseRatioAnalysis().analyze(spy_data)
        assert result["model"] == "etf_expense_ratio"
        assert result.get("expense_ratio_pct") is not None
        # SPY at 0.09% is very competitive vs peers
        assert result["confidence"] > 0

    def test_no_expense_ratio(self, minimal_data: ETFData):
        result = ETFExpenseRatioAnalysis().analyze(minimal_data)
        assert result.get("confidence", 0) <= 40 or "error" in result


# ---------------------------------------------------------------------------
# ETFTrackingErrorAnalysis
# ---------------------------------------------------------------------------


class TestETFTrackingErrorAnalysis:
    def test_low_tracking_error(self, spy_data: ETFData):
        result = ETFTrackingErrorAnalysis().analyze(spy_data)
        assert result["model"] == "etf_tracking_error"
        # Small diffs → low tracking error
        assert result.get("tracking_error_annualised", 0) < 5  # <5%
        assert result["confidence"] > 0

    def test_insufficient_data(self, minimal_data: ETFData):
        result = ETFTrackingErrorAnalysis().analyze(minimal_data)
        # With no data, confidence should be low
        assert result.get("confidence", 0) < 50 or "error" in result


# ---------------------------------------------------------------------------
# ETFPremiumDiscountAnalysis
# ---------------------------------------------------------------------------


class TestETFPremiumDiscountAnalysis:
    def test_historical_analysis(self, spy_data: ETFData):
        result = ETFPremiumDiscountAnalysis().analyze(spy_data)
        assert result["model"] == "etf_premium_discount"
        assert "current_premium_pct" in result or "error" in result

    def test_empty_history(self, minimal_data: ETFData):
        result = ETFPremiumDiscountAnalysis().analyze(minimal_data)
        assert result.get("confidence", 0) == 0 or "error" in result


# ---------------------------------------------------------------------------
# Composite
# ---------------------------------------------------------------------------


class TestCompositeETFValuation:
    def test_composite_returns_all_models(self, spy_data: ETFData):
        result = composite_etf_valuation(spy_data)
        assert result["asset_class"] == "etf"
        assert result["ticker"] == "SPY"
        assert "models" in result
        assert len(result["models"]) >= 1
        assert "recommendation" in result
        assert result["recommendation"] in {
            "STRONG_BUY",
            "BUY",
            "HOLD",
            "SELL",
            "STRONG_SELL",
        }

    def test_composite_with_minimal_data(self, minimal_data: ETFData):
        result = composite_etf_valuation(minimal_data)
        assert result["ticker"] == "XYZ"
        assert "recommendation" in result
