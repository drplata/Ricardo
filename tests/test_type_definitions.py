"""Tests for src/type_definitions — analysis, portfolio, agents."""

from src.type_definitions.analysis import (
    AnalysisSummary,
    DetailedAnalysis,
    FinancialAnalysisResult,
    FinancialRatios,
    ValuationModelResults,
)
from src.type_definitions.portfolio import Portfolio

# ──────────────── Analysis types ────────────────


class TestFinancialAnalysisResult:
    def test_init(self):
        r = FinancialAnalysisResult("AAPL", 200.0, 150.0, True, {"pe": 28}, {"dcf": 195})
        assert r.ticker == "AAPL"
        assert r.intrinsic_value == 200.0
        assert r.undervalued is True

    def test_attributes(self):
        r = FinancialAnalysisResult("MSFT", 300, 350, False, {}, {})
        assert r.current_price == 350
        assert r.undervalued is False


class TestAnalysisSummary:
    def _make_result(self, ticker, iv, cp, uv):
        return FinancialAnalysisResult(ticker, iv, cp, uv, {}, {})

    def test_overview(self):
        results = [
            self._make_result("A", 100, 80, True),
            self._make_result("B", 50, 60, False),
        ]
        s = AnalysisSummary(results)
        ov = s.get_overview()
        assert ov["total_stocks_analyzed"] == 2
        assert ov["undervalued_stocks"] == ["A"]
        assert ov["average_intrinsic_value"] == 75.0

    def test_empty_summary(self):
        s = AnalysisSummary([])
        ov = s.get_overview()
        assert ov["total_stocks_analyzed"] == 0
        assert ov["average_intrinsic_value"] == 0


class TestValuationModelResults:
    def test_init(self):
        v = ValuationModelResults("DCF", 180.5)
        assert v.model_name == "DCF"
        assert v.value == 180.5


class TestFinancialRatios:
    def test_init(self):
        r = FinancialRatios(28.5, 1.2, 0.35)
        assert r.pe_ratio == 28.5
        assert r.debt_to_equity == 1.2
        assert r.return_on_equity == 0.35


class TestDetailedAnalysis:
    def test_get_detailed_report(self):
        result = FinancialAnalysisResult("AAPL", 200, 150, True, {}, {})
        ratios = FinancialRatios(28.5, 1.2, 0.35)
        models = [ValuationModelResults("DCF", 195), ValuationModelResults("DDM", 180)]
        da = DetailedAnalysis(result, ratios, models)
        report = da.get_detailed_report()
        assert report["ticker"] == "AAPL"
        assert report["undervalued"] is True
        assert report["financial_ratios"]["P/E Ratio"] == 28.5
        assert report["valuation_models"]["DCF"] == 195
        assert report["valuation_models"]["DDM"] == 180


# ──────────────── Portfolio type ────────────────


class TestPortfolio:
    def test_init(self):
        p = Portfolio(100_000, 7)
        assert p.initial_capital == 100_000
        assert p.risk_tolerance == 7
        assert p.assets == []

    def test_add_asset(self):
        p = Portfolio(10_000, 5)
        p.add_asset("AAPL", 10, 150.0)
        assert len(p.assets) == 1
        assert p.assets[0]["ticker"] == "AAPL"
        assert p.assets[0]["quantity"] == 10
        assert p.assets[0]["current_price"] is None

    def test_update_current_price(self):
        p = Portfolio(10_000, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.update_current_price("AAPL", 175.0)
        assert p.assets[0]["current_price"] == 175.0
        assert p.assets[0]["value"] == 1750.0

    def test_update_nonexistent_ticker(self):
        p = Portfolio(10_000, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.update_current_price("MSFT", 300.0)
        assert p.assets[0]["current_price"] is None

    def test_total_value(self):
        p = Portfolio(10_000, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.add_asset("MSFT", 5, 300.0)
        p.update_current_price("AAPL", 175.0)
        p.update_current_price("MSFT", 350.0)
        assert p.total_value() == 10 * 175 + 5 * 350

    def test_total_value_partial(self):
        p = Portfolio(10_000, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.add_asset("MSFT", 5, 300.0)
        p.update_current_price("AAPL", 175.0)
        # MSFT not updated — should be excluded from total
        assert p.total_value() == 1750.0
