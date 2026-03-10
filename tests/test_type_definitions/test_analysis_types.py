"""Tests for src/type_definitions/analysis.py — analysis result types.

Covers FinancialAnalysisResult, AnalysisSummary, ValuationModelResults,
FinancialRatios, and DetailedAnalysis.
"""

import pytest

from src.type_definitions.analysis import (
    AnalysisSummary,
    DetailedAnalysis,
    FinancialAnalysisResult,
    FinancialRatios,
    ValuationModelResults,
)

# ============================================================================
# FinancialAnalysisResult
# ============================================================================


class TestFinancialAnalysisResult:
    def _make(self, **overrides):
        defaults = dict(
            ticker="AAPL",
            intrinsic_value=175.0,
            current_price=150.0,
            undervalued=True,
            ratios={"pe": 28.5, "pb": 45.0},
            valuation_models={"dcf": 180.0},
        )
        defaults.update(overrides)
        return FinancialAnalysisResult(**defaults)

    def test_basic_construction(self):
        r = self._make()
        assert r.ticker == "AAPL"
        assert r.intrinsic_value == 175.0
        assert r.current_price == 150.0
        assert r.undervalued is True

    @pytest.mark.parametrize("ticker", ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA"])
    def test_various_tickers(self, ticker):
        r = self._make(ticker=ticker)
        assert r.ticker == ticker

    def test_overvalued(self):
        r = self._make(intrinsic_value=120.0, current_price=150.0, undervalued=False)
        assert r.undervalued is False

    def test_ratios_dict(self):
        r = self._make(ratios={"pe": 15.0, "de": 0.5, "roe": 0.20})
        assert r.ratios["pe"] == 15.0
        assert len(r.ratios) == 3


# ============================================================================
# AnalysisSummary
# ============================================================================


class TestAnalysisSummary:
    def _make_results(self, count=3):
        results = []
        for i in range(count):
            results.append(
                FinancialAnalysisResult(
                    ticker=f"T{i}",
                    intrinsic_value=100.0 + i * 10,
                    current_price=90.0 + i * 5,
                    undervalued=i % 2 == 0,
                    ratios={},
                    valuation_models={},
                )
            )
        return results

    def test_get_overview_count(self):
        results = self._make_results(5)
        summary = AnalysisSummary(results)
        overview = summary.get_overview()
        assert overview["total_stocks_analyzed"] == 5

    def test_undervalued_stocks(self):
        results = self._make_results(4)
        summary = AnalysisSummary(results)
        overview = summary.get_overview()
        undervalued = overview["undervalued_stocks"]
        assert "T0" in undervalued
        assert "T2" in undervalued

    def test_average_intrinsic_value(self):
        r1 = FinancialAnalysisResult("A", 100.0, 90.0, True, {}, {})
        r2 = FinancialAnalysisResult("B", 200.0, 180.0, True, {}, {})
        summary = AnalysisSummary([r1, r2])
        overview = summary.get_overview()
        assert overview["average_intrinsic_value"] == 150.0

    def test_average_current_price(self):
        r1 = FinancialAnalysisResult("A", 100.0, 50.0, True, {}, {})
        r2 = FinancialAnalysisResult("B", 200.0, 150.0, True, {}, {})
        summary = AnalysisSummary([r1, r2])
        overview = summary.get_overview()
        assert overview["average_current_price"] == 100.0

    def test_empty_results(self):
        summary = AnalysisSummary([])
        overview = summary.get_overview()
        assert overview["total_stocks_analyzed"] == 0
        assert overview["undervalued_stocks"] == []
        assert overview["average_intrinsic_value"] == 0
        assert overview["average_current_price"] == 0

    def test_overview_keys(self):
        summary = AnalysisSummary(self._make_results(1))
        keys = set(summary.get_overview().keys())
        expected = {
            "total_stocks_analyzed",
            "undervalued_stocks",
            "average_intrinsic_value",
            "average_current_price",
        }
        assert keys == expected


# ============================================================================
# ValuationModelResults
# ============================================================================


class TestValuationModelResults:
    @pytest.mark.parametrize(
        "model,value",
        [
            ("DCF", 180.0),
            ("DDM", 165.0),
            ("Comparable", 170.0),
            ("Residual Income", 175.0),
        ],
    )
    def test_construction(self, model, value):
        v = ValuationModelResults(model_name=model, value=value)
        assert v.model_name == model
        assert v.value == value


# ============================================================================
# FinancialRatios
# ============================================================================


class TestFinancialRatios:
    def test_construction(self):
        r = FinancialRatios(pe_ratio=28.5, debt_to_equity=0.5, return_on_equity=0.20)
        assert r.pe_ratio == 28.5
        assert r.debt_to_equity == 0.5
        assert r.return_on_equity == 0.20

    @pytest.mark.parametrize(
        "pe,de,roe",
        [
            (10.0, 0.2, 0.30),
            (50.0, 2.0, 0.05),
            (0.0, 0.0, 0.0),
            (100.0, 5.0, -0.10),
        ],
    )
    def test_various_ratios(self, pe, de, roe):
        r = FinancialRatios(pe_ratio=pe, debt_to_equity=de, return_on_equity=roe)
        assert r.pe_ratio == pe


# ============================================================================
# DetailedAnalysis
# ============================================================================


class TestDetailedAnalysis:
    def _make(self):
        analysis_result = FinancialAnalysisResult(
            ticker="AAPL",
            intrinsic_value=175.0,
            current_price=150.0,
            undervalued=True,
            ratios={"pe": 28.5},
            valuation_models={"dcf": 180.0},
        )
        ratios = FinancialRatios(pe_ratio=28.5, debt_to_equity=0.5, return_on_equity=0.20)
        models = [
            ValuationModelResults("DCF", 180.0),
            ValuationModelResults("DDM", 165.0),
        ]
        return DetailedAnalysis(analysis_result, ratios, models)

    def test_construction(self):
        da = self._make()
        assert da.analysis_result.ticker == "AAPL"
        assert da.financial_ratios.pe_ratio == 28.5
        assert len(da.valuation_models) == 2

    def test_get_detailed_report_keys(self):
        da = self._make()
        report = da.get_detailed_report()
        expected_keys = {
            "ticker",
            "intrinsic_value",
            "current_price",
            "undervalued",
            "financial_ratios",
            "valuation_models",
        }
        assert set(report.keys()) == expected_keys

    def test_report_ticker(self):
        da = self._make()
        assert da.get_detailed_report()["ticker"] == "AAPL"

    def test_report_financial_ratios(self):
        da = self._make()
        report = da.get_detailed_report()
        assert report["financial_ratios"]["P/E Ratio"] == 28.5
        assert report["financial_ratios"]["Debt to Equity"] == 0.5
        assert report["financial_ratios"]["Return on Equity"] == 0.20

    def test_report_valuation_models(self):
        da = self._make()
        report = da.get_detailed_report()
        assert report["valuation_models"]["DCF"] == 180.0
        assert report["valuation_models"]["DDM"] == 165.0

    def test_report_undervalued(self):
        da = self._make()
        assert da.get_detailed_report()["undervalued"] is True
