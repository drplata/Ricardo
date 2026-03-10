from typing import Any


class FinancialAnalysisResult:
    def __init__(
        self,
        ticker: str,
        intrinsic_value: float,
        current_price: float,
        undervalued: bool,
        ratios: dict[str, float],
        valuation_models: dict[str, Any],
    ):
        self.ticker = ticker
        self.intrinsic_value = intrinsic_value
        self.current_price = current_price
        self.undervalued = undervalued
        self.ratios = ratios
        self.valuation_models = valuation_models


class AnalysisSummary:
    def __init__(self, results: list[FinancialAnalysisResult]):
        self.results = results

    def get_overview(self) -> dict[str, Any]:
        overview = {
            "total_stocks_analyzed": len(self.results),
            "undervalued_stocks": [result.ticker for result in self.results if result.undervalued],
            "average_intrinsic_value": sum(result.intrinsic_value for result in self.results)
            / len(self.results)
            if self.results
            else 0,
            "average_current_price": sum(result.current_price for result in self.results)
            / len(self.results)
            if self.results
            else 0,
        }
        return overview


class ValuationModelResults:
    def __init__(self, model_name: str, value: float):
        self.model_name = model_name
        self.value = value


class FinancialRatios:
    def __init__(self, pe_ratio: float, debt_to_equity: float, return_on_equity: float):
        self.pe_ratio = pe_ratio
        self.debt_to_equity = debt_to_equity
        self.return_on_equity = return_on_equity


class DetailedAnalysis:
    def __init__(
        self,
        analysis_result: FinancialAnalysisResult,
        financial_ratios: FinancialRatios,
        valuation_models: list[ValuationModelResults],
    ):
        self.analysis_result = analysis_result
        self.financial_ratios = financial_ratios
        self.valuation_models = valuation_models

    def get_detailed_report(self) -> dict[str, Any]:
        return {
            "ticker": self.analysis_result.ticker,
            "intrinsic_value": self.analysis_result.intrinsic_value,
            "current_price": self.analysis_result.current_price,
            "undervalued": self.analysis_result.undervalued,
            "financial_ratios": {
                "P/E Ratio": self.financial_ratios.pe_ratio,
                "Debt to Equity": self.financial_ratios.debt_to_equity,
                "Return on Equity": self.financial_ratios.return_on_equity,
            },
            "valuation_models": {model.model_name: model.value for model in self.valuation_models},
        }
