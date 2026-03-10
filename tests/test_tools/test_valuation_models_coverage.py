"""
Coverage tests for src/tools/valuation_models.py — wrapper functions.

The existing test_valuation_models.py covers the legacy pure-math functions.
This file covers the run_* wrapper functions that delegate to ValuationEngine
and the yfinance fallback paths, maximizing line coverage.
"""

import warnings
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# run_dcf_valuation
# ---------------------------------------------------------------------------


class TestRunDCFValuation:
    """Tests for the run_dcf_valuation wrapper."""

    @patch("src.tools.valuation_models.ValuationEngine")
    def test_dcf_via_engine_success(self, mock_engine_cls):
        from src.tools.valuation_models import run_dcf_valuation

        mock_result = MagicMock()
        mock_result.intrinsic_value = 200.0
        mock_result.current_price = 150.0
        mock_result.upside_potential = 33.3
        mock_result.undervalued = True
        mock_result.confidence = 0.8

        mock_engine = MagicMock()
        mock_engine.value_stock.return_value = mock_result
        mock_engine_cls.return_value = mock_engine

        result = run_dcf_valuation("AAPL", wacc=0.10, terminal_growth=0.025, projection_years=5)

        assert result["success"] is True
        assert result["method"] == "DCF"
        assert result["intrinsic_value"] == 200.0
        assert result["ticker"] == "AAPL"

    @patch("src.tools.valuation_models.ValuationEngine")
    @patch("src.tools.valuation_models.yf")
    def test_dcf_engine_returns_none_fallback(self, mock_yf, mock_engine_cls):
        from src.tools.valuation_models import run_dcf_valuation

        mock_engine = MagicMock()
        mock_engine.value_stock.return_value = None
        mock_engine_cls.return_value = mock_engine

        mock_stock = MagicMock()
        mock_stock.info = {"currentPrice": 150.0}
        mock_yf.Ticker.return_value = mock_stock

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            result = run_dcf_valuation("AAPL")

        assert result["success"] is True
        assert result["current_price"] == 150.0

    @patch("src.tools.valuation_models.ValuationEngine")
    def test_dcf_exception_returns_error(self, mock_engine_cls):
        from src.tools.valuation_models import run_dcf_valuation

        mock_engine_cls.side_effect = Exception("API error")

        result = run_dcf_valuation("AAPL")

        assert result["success"] is False
        assert "error" in result


# ---------------------------------------------------------------------------
# run_ddm_valuation
# ---------------------------------------------------------------------------


class TestRunDDMValuation:
    """Tests for the run_ddm_valuation wrapper."""

    @patch("src.tools.valuation_models.ValuationEngine")
    def test_ddm_via_engine_success(self, mock_engine_cls):
        from src.tools.valuation_models import run_ddm_valuation

        mock_result = MagicMock()
        mock_result.intrinsic_value = 180.0
        mock_result.current_price = 150.0
        mock_result.upside_potential = 20.0
        mock_result.undervalued = True

        mock_engine = MagicMock()
        mock_engine.value_stock.return_value = mock_result
        mock_engine_cls.return_value = mock_engine

        result = run_ddm_valuation("AAPL")

        assert result["success"] is True
        assert result["method"] == "DDM"

    @patch("src.tools.valuation_models.ValuationEngine")
    @patch("src.tools.valuation_models.yf")
    def test_ddm_fallback_no_dividend(self, mock_yf, mock_engine_cls):
        from src.tools.valuation_models import run_ddm_valuation

        mock_engine = MagicMock()
        mock_engine.value_stock.return_value = None
        mock_engine_cls.return_value = mock_engine

        mock_stock = MagicMock()
        mock_stock.info = {"dividendRate": 0, "currentPrice": 150.0}
        mock_yf.Ticker.return_value = mock_stock

        result = run_ddm_valuation("AAPL")

        assert result["success"] is False
        assert "dividends" in result["error"].lower()

    @patch("src.tools.valuation_models.ValuationEngine")
    @patch("src.tools.valuation_models.yf")
    def test_ddm_fallback_with_dividend(self, mock_yf, mock_engine_cls):
        from src.tools.valuation_models import run_ddm_valuation

        mock_engine = MagicMock()
        mock_engine.value_stock.return_value = None
        mock_engine_cls.return_value = mock_engine

        mock_stock = MagicMock()
        mock_stock.info = {"dividendRate": 2.0, "currentPrice": 150.0}
        mock_yf.Ticker.return_value = mock_stock

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            result = run_ddm_valuation("AAPL")

        assert result["success"] is True

    @patch("src.tools.valuation_models.ValuationEngine")
    def test_ddm_exception(self, mock_engine_cls):
        from src.tools.valuation_models import run_ddm_valuation

        mock_engine_cls.side_effect = Exception("fail")

        result = run_ddm_valuation("AAPL")
        assert result["success"] is False


# ---------------------------------------------------------------------------
# run_comparable_analysis
# ---------------------------------------------------------------------------


class TestRunComparableAnalysis:
    """Tests for the run_comparable_analysis wrapper."""

    @patch("src.tools.valuation_models.ValuationEngine")
    def test_comparable_via_engine(self, mock_engine_cls):
        from src.tools.valuation_models import run_comparable_analysis

        mock_result = MagicMock()
        mock_result.intrinsic_value = 190.0
        mock_result.current_price = 170.0
        mock_result.upside_potential = 11.8
        mock_result.undervalued = True

        mock_engine = MagicMock()
        mock_engine.value_stock.return_value = mock_result
        mock_engine_cls.return_value = mock_engine

        result = run_comparable_analysis("AAPL")

        assert result["success"] is True
        assert result["method"] == "Comparable Analysis"

    @patch("src.tools.valuation_models.ValuationEngine")
    @patch("src.tools.valuation_models.yf")
    def test_comparable_fallback(self, mock_yf, mock_engine_cls):
        from src.tools.valuation_models import run_comparable_analysis

        mock_engine = MagicMock()
        mock_engine.value_stock.return_value = None
        mock_engine_cls.return_value = mock_engine

        mock_stock = MagicMock()
        mock_stock.info = {
            "trailingPE": 28.0,
            "forwardPE": 25.0,
            "trailingEps": 6.5,
            "currentPrice": 170.0,
        }
        mock_yf.Ticker.return_value = mock_stock

        result = run_comparable_analysis("AAPL")

        assert result["success"] is True
        assert result["intrinsic_value"] == 6.5 * 18  # eps * sector_pe

    @patch("src.tools.valuation_models.ValuationEngine")
    def test_comparable_exception(self, mock_engine_cls):
        from src.tools.valuation_models import run_comparable_analysis

        mock_engine_cls.side_effect = Exception("fail")

        result = run_comparable_analysis("AAPL")
        assert result["success"] is False


# ---------------------------------------------------------------------------
# run_residual_income_valuation
# ---------------------------------------------------------------------------


class TestRunResidualIncomeValuation:
    """Tests for the run_residual_income_valuation wrapper."""

    @patch("src.tools.valuation_models.ValuationEngine")
    def test_ri_via_engine(self, mock_engine_cls):
        from src.tools.valuation_models import run_residual_income_valuation

        mock_result = MagicMock()
        mock_result.intrinsic_value = 195.0
        mock_result.current_price = 170.0
        mock_result.upside_potential = 14.7
        mock_result.undervalued = True

        mock_engine = MagicMock()
        mock_engine.value_stock.return_value = mock_result
        mock_engine_cls.return_value = mock_engine

        result = run_residual_income_valuation("AAPL")

        assert result["success"] is True
        assert result["method"] == "Residual Income"

    @patch("src.tools.valuation_models.ValuationEngine")
    @patch("src.tools.valuation_models.yf")
    def test_ri_fallback_no_equity(self, mock_yf, mock_engine_cls):
        from src.tools.valuation_models import run_residual_income_valuation

        mock_engine = MagicMock()
        mock_engine.value_stock.return_value = None
        mock_engine_cls.return_value = mock_engine

        mock_stock = MagicMock()
        mock_stock.info = {"bookValue": 0, "sharesOutstanding": 15e9}
        mock_yf.Ticker.return_value = mock_stock

        result = run_residual_income_valuation("AAPL")

        assert result["success"] is False

    @patch("src.tools.valuation_models.ValuationEngine")
    @patch("src.tools.valuation_models.yf")
    def test_ri_fallback_with_equity(self, mock_yf, mock_engine_cls):
        from src.tools.valuation_models import run_residual_income_valuation

        mock_engine = MagicMock()
        mock_engine.value_stock.return_value = None
        mock_engine_cls.return_value = mock_engine

        mock_stock = MagicMock()
        mock_stock.info = {
            "bookValue": 4.0,
            "sharesOutstanding": 15e9,
            "netIncomeToCommon": 95e9,
            "currentPrice": 170.0,
        }
        mock_yf.Ticker.return_value = mock_stock

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            result = run_residual_income_valuation("AAPL")

        assert result["success"] is True
        assert result["intrinsic_value"] > 0

    @patch("src.tools.valuation_models.ValuationEngine")
    def test_ri_exception(self, mock_engine_cls):
        from src.tools.valuation_models import run_residual_income_valuation

        mock_engine_cls.side_effect = Exception("fail")

        result = run_residual_income_valuation("AAPL")
        assert result["success"] is False


# ---------------------------------------------------------------------------
# comparable_company_analysis (legacy)
# ---------------------------------------------------------------------------


class TestComparableCompanyAnalysisLegacy:
    """Tests for the legacy comparable_company_analysis function."""

    @patch("src.tools.valuation_models.yf")
    def test_legacy_comparable(self, mock_yf):
        from src.tools.valuation_models import comparable_company_analysis

        mock_stock = MagicMock()
        mock_stock.info = {"trailingEps": 6.0}
        mock_yf.Ticker.return_value = mock_stock

        peer_data = {
            "MSFT": {"pe_ratio": 30.0},
            "GOOGL": {"pe_ratio": 25.0},
        }

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            result = comparable_company_analysis("AAPL", peer_data)

        assert "intrinsic_value" in result
        assert "average_pe" in result
        assert result["average_pe"] == 27.5
        assert result["intrinsic_value"] == 27.5 * 6.0
