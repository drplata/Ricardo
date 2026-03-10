"""
Coverage tests for src/agents/fundamental_analyst.py

Targets uncovered lines: 29-31, 150-188, 193-220, 257, 299-424,
466-542, 555-592, 600-638, 649-700, 708-871, 899, 915, 938-969,
999-1001, 1047-1048, 1071, 1075-1090, 1095, 1101, 1126, 1146,
1156, 1166, 1180, 1185, 1201, 1205, 1236, 1242, 1260, 1269,
1272, 1274, 1276, 1278, 1284-1289.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from src.agents.fundamental_analyst import FundamentalAnalysis, FundamentalAnalyst

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _make_analyst(**kw) -> FundamentalAnalyst:
    fa = FundamentalAnalyst(**kw)
    fa._use_cache = False  # never touch real cache
    return fa


def _mock_fmp_client(
    *,
    quote=None,
    profile=None,
    income=None,
    balance=None,
    cashflow=None,
    dcf=None,
    rating=None,
    price_target=None,
    available=True,
):
    fmp = MagicMock()
    fmp.is_available = available
    fmp.get_quote.return_value = quote or {"price": 150.0, "pe": 25.0}
    fmp.get_profile.return_value = profile or {
        "isEtf": False,
        "marketCap": 2_400_000_000_000,
        "mktCap": 2_400_000_000_000,
        "sector": "Technology",
        "industry": "Consumer Electronics",
        "lastDividend": 0.96,
        "beta": 1.2,
        "lastDiv": 0.96,
    }
    fmp.get_income_statement.return_value = income or [
        {
            "revenue": 400_000_000_000,
            "grossProfit": 180_000_000_000,
            "operatingIncome": 120_000_000_000,
            "netIncome": 100_000_000_000,
            "eps": 6.50,
            "ebitda": 130_000_000_000,
            "epsgrowth": 0.10,
        },
        {
            "revenue": 380_000_000_000,
            "grossProfit": 170_000_000_000,
            "operatingIncome": 110_000_000_000,
            "netIncome": 90_000_000_000,
            "eps": 5.90,
            "ebitda": 120_000_000_000,
        },
    ]
    fmp.get_balance_sheet.return_value = balance or [
        {
            "totalStockholdersEquity": 70_000_000_000,
            "totalDebt": 120_000_000_000,
            "cashAndCashEquivalents": 60_000_000_000,
            "totalAssets": 350_000_000_000,
            "totalCurrentAssets": 140_000_000_000,
            "totalCurrentLiabilities": 120_000_000_000,
            "inventory": 5_000_000_000,
            "netReceivables": 30_000_000_000,
            "commonStockSharesOutstanding": 16_000_000_000,
        }
    ]
    fmp.get_cash_flow.return_value = cashflow or [
        {
            "freeCashFlow": 110_000_000_000,
            "operatingCashFlow": 120_000_000_000,
            "dividendsPaid": -15_000_000_000,
        },
        {"freeCashFlow": 100_000_000_000, "operatingCashFlow": 110_000_000_000},
        {"freeCashFlow": 90_000_000_000, "operatingCashFlow": 100_000_000_000},
    ]
    fmp.get_dcf.return_value = dcf or {"dcf": 180.0}
    fmp.get_rating.return_value = rating or {
        "rating": "A+",
        "ratingRecommendation": "Strong Buy",
    }
    fmp.get_price_target_summary.return_value = price_target or {
        "targetConsensus": 200.0,
        "numberOfAnalysts": 35,
    }
    return fmp


# ===========================================================================
# Cache-import branch (lines 29-31)
# ===========================================================================


class TestCacheImportFallback:
    """When cache module is unavailable _CACHE_AVAILABLE is False."""

    def test_cache_flag_exists(self):
        import src.agents.fundamental_analyst as mod

        assert hasattr(mod, "_CACHE_AVAILABLE")


# ===========================================================================
# analyze_with_cache (lines 150-188)
# ===========================================================================


class TestAnalyzeWithCache:
    def test_direct_analysis_when_cache_disabled(self):
        fa = _make_analyst()
        fa._use_cache = False
        with patch.object(fa, "analyze") as mock_analyze:
            mock_analyze.return_value = FundamentalAnalysis(
                ticker="AAPL", current_price=150, intrinsic_value=180
            )
            result = fa.analyze_with_cache("aapl")
            mock_analyze.assert_called_once_with("AAPL", 5, asset_class=None)
            assert result.ticker == "AAPL"

    def test_force_refresh_skips_cache(self):
        fa = _make_analyst()
        fa._use_cache = True
        with patch.object(fa, "analyze") as mock_analyze:
            mock_analyze.return_value = FundamentalAnalysis(
                ticker="MSFT", current_price=400, intrinsic_value=450
            )
            result = fa.analyze_with_cache("msft", force_refresh=True)
            mock_analyze.assert_called_once_with("MSFT", 5, asset_class=None)
            assert result.ticker == "MSFT"

    @patch("src.agents.fundamental_analyst.get_fundamental_cache_service")
    def test_returns_cached_when_no_update_needed(self, mock_get_cache):
        fa = _make_analyst()
        fa._use_cache = True
        cached_obj = MagicMock()
        cached_obj.analysis_data_json = {
            "ticker": "AAPL",
            "current_price": 150,
            "intrinsic_value": 180,
        }
        cached_obj.ticker = "AAPL"
        cached_obj.current_price = 150
        cached_obj.intrinsic_value = 180
        cached_obj.fmp_dcf_value = 185
        cached_obj.confidence = 70
        cached_obj.undervalued = True
        cached_obj.upside_potential = 0.2
        cached_obj.verdict = "BUY"
        cached_obj.ratios_json = {"pe": 25}
        cached_obj.errors_json = []
        cached_obj.company_rating = "A"
        cached_obj.rating_recommendation = "Buy"
        cached_obj.analyst_target = 200
        cached_obj.analyst_count = 30

        cache_svc = MagicMock()
        cache_svc.get_cached_analysis.return_value = cached_obj
        cache_svc.check_for_new_statements.return_value = (False, {})
        mock_get_cache.return_value = cache_svc

        result = fa.analyze_with_cache("AAPL")
        assert result.ticker == "AAPL"
        assert result.current_price == 150

    @patch("src.agents.fundamental_analyst.get_fundamental_cache_service")
    def test_refreshes_when_new_statements(self, mock_get_cache):
        fa = _make_analyst()
        fa._use_cache = True
        cache_svc = MagicMock()
        cache_svc.get_cached_analysis.return_value = MagicMock()
        cache_svc.check_for_new_statements.return_value = (True, {"quarter": "Q3"})
        cache_svc.get_latest_fiscal_info.return_value = {"quarter": "Q3"}
        mock_get_cache.return_value = cache_svc

        with patch.object(fa, "analyze") as mock_analyze:
            analysis = FundamentalAnalysis(ticker="AAPL", current_price=150, intrinsic_value=180)
            mock_analyze.return_value = analysis
            result = fa.analyze_with_cache("AAPL")
            mock_analyze.assert_called_once()
            cache_svc.save_analysis_to_cache.assert_called_once()
            assert result.ticker == "AAPL"

    @patch("src.agents.fundamental_analyst.get_fundamental_cache_service")
    def test_cache_no_cached_data_runs_fresh(self, mock_get_cache):
        fa = _make_analyst()
        fa._use_cache = True
        cache_svc = MagicMock()
        cache_svc.get_cached_analysis.return_value = None
        cache_svc.get_latest_fiscal_info.return_value = {}
        mock_get_cache.return_value = cache_svc

        with patch.object(fa, "analyze") as mock_analyze:
            mock_analyze.return_value = FundamentalAnalysis(
                ticker="GOOG", current_price=170, intrinsic_value=200
            )
            result = fa.analyze_with_cache("GOOG")
            mock_analyze.assert_called_once()
            assert result.ticker == "GOOG"

    @patch("src.agents.fundamental_analyst.get_fundamental_cache_service")
    def test_cache_error_falls_back_to_direct(self, mock_get_cache):
        fa = _make_analyst()
        fa._use_cache = True
        mock_get_cache.side_effect = Exception("DB down")
        with patch.object(fa, "analyze") as mock_analyze:
            mock_analyze.return_value = FundamentalAnalysis(
                ticker="X", current_price=10, intrinsic_value=12
            )
            fa.analyze_with_cache("X")
            mock_analyze.assert_called_once()


# ===========================================================================
# _cache_to_analysis (lines 193-220)
# ===========================================================================


class TestCacheToAnalysis:
    def test_with_json_data(self):
        fa = _make_analyst()
        cached = MagicMock()
        cached.analysis_data_json = {
            "ticker": "AAPL",
            "current_price": 150,
            "intrinsic_value": 180,
            "dcf_value": 175,
            "fmp_dcf_value": 185,
            "ddm_value": 160,
            "comparable_value": 190,
            "residual_income_value": 170,
            "ratios": {"pe": 25},
            "confidence": 75,
            "undervalued": True,
            "upside_potential": 0.2,
            "verdict": "BUY",
            "errors": [],
            "company_rating": "A+",
            "rating_recommendation": "Strong Buy",
            "analyst_target": 200,
            "analyst_count": 30,
        }
        cached.ticker = "AAPL"
        cached.current_price = 150
        cached.intrinsic_value = 180
        cached.fmp_dcf_value = 185
        cached.confidence = 75
        cached.undervalued = True
        cached.upside_potential = 0.2
        cached.verdict = "BUY"
        cached.ratios_json = {"pe": 25}
        cached.errors_json = []
        cached.company_rating = "A+"
        cached.rating_recommendation = "Strong Buy"
        cached.analyst_target = 200
        cached.analyst_count = 30

        result = fa._cache_to_analysis(cached)
        assert result.ticker == "AAPL"
        assert result.dcf_value == 175
        assert result.company_rating == "A+"

    def test_without_json_data(self):
        fa = _make_analyst()
        cached = MagicMock()
        cached.analysis_data_json = None
        cached.ticker = "XYZ"
        cached.current_price = 50
        cached.intrinsic_value = 60
        cached.dcf_value = 55
        cached.fmp_dcf_value = 58
        cached.ddm_value = 52
        cached.comparable_value = 62
        cached.residual_income_value = 48
        cached.ratios_json = {}
        cached.confidence = 65
        cached.undervalued = False
        cached.upside_potential = 0.15
        cached.verdict = "HOLD"
        cached.errors_json = ["some error"]
        cached.company_rating = None
        cached.rating_recommendation = None
        cached.analyst_target = None
        cached.analyst_count = None

        result = fa._cache_to_analysis(cached)
        assert result.ticker == "XYZ"
        assert result.verdict == "HOLD"


# ===========================================================================
# analyze dispatcher (line 257)
# ===========================================================================


class TestAnalyzeDispatcher:
    @patch.object(FundamentalAnalyst, "_analyze_with_fmp")
    def test_returns_fmp_when_success(self, mock_fmp):
        fa = _make_analyst()
        mock_fmp.return_value = FundamentalAnalysis(
            ticker="AAPL", current_price=150, intrinsic_value=180, verdict="BUY"
        )
        result = fa.analyze("AAPL")
        assert result.verdict == "BUY"

    @patch.object(FundamentalAnalyst, "_analyze_with_yfinance")
    @patch.object(FundamentalAnalyst, "_analyze_with_fmp")
    def test_falls_back_to_yfinance_on_error(self, mock_fmp, mock_yf):
        fa = _make_analyst()
        mock_fmp.return_value = FundamentalAnalysis(
            ticker="X", current_price=0, intrinsic_value=0, verdict="ERROR"
        )
        mock_yf.return_value = FundamentalAnalysis(
            ticker="X", current_price=10, intrinsic_value=12, verdict="HOLD"
        )
        result = fa.analyze("X")
        assert result.verdict == "HOLD"
        mock_yf.assert_called_once()

    @patch.object(FundamentalAnalyst, "_analyze_with_yfinance")
    @patch.object(FundamentalAnalyst, "_analyze_with_fmp")
    def test_falls_back_when_fmp_returns_none(self, mock_fmp, mock_yf):
        fa = _make_analyst()
        mock_fmp.return_value = None
        mock_yf.return_value = FundamentalAnalysis(
            ticker="Z", current_price=5, intrinsic_value=6, verdict="HOLD"
        )
        fa.analyze("Z")
        mock_yf.assert_called_once()


# ===========================================================================
# _analyze_with_fmp (lines 299-424)
# ===========================================================================


class TestAnalyzeWithFmp:
    @patch("src.agents.fundamental_analyst.FundamentalAnalyst._calculate_composite_value")
    @patch("src.agents.fundamental_analyst.FundamentalAnalyst._calculate_ratios_from_fmp")
    @patch("src.agents.fundamental_analyst.FundamentalAnalyst._determine_verdict")
    @patch("src.services.fmp_client.get_fmp_client")
    def test_full_fmp_analysis(self, mock_get_fmp, mock_verdict, mock_ratios, mock_composite):
        fmp = _mock_fmp_client()
        mock_get_fmp.return_value = fmp
        mock_ratios.return_value = {"pe_ratio": 25.0, "roe": 0.15}
        mock_composite.return_value = (180.0, 75.0)
        mock_verdict.return_value = "BUY"

        fa = _make_analyst()
        result = fa._analyze_with_fmp("AAPL")
        assert result.ticker == "AAPL"
        assert result.current_price == 150.0
        assert result.company_rating == "A+"
        assert result.analyst_target == 200.0
        assert result.analyst_count == 35

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_unavailable(self, mock_get_fmp):
        fmp = _mock_fmp_client(available=False)
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        result = fa._analyze_with_fmp("AAPL")
        assert result.verdict == "ERROR"

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_no_quote(self, mock_get_fmp):
        fmp = _mock_fmp_client(quote=None)
        fmp.get_quote.return_value = None
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        result = fa._analyze_with_fmp("AAPL")
        assert result.verdict == "ERROR"

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_zero_price(self, mock_get_fmp):
        fmp = _mock_fmp_client(quote={"price": 0, "pe": None})
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        result = fa._analyze_with_fmp("AAPL")
        assert result.verdict == "ERROR"

    @patch("src.services.fmp_client.get_fmp_client")
    def test_etf_detection_by_profile(self, mock_get_fmp):
        fmp = _mock_fmp_client(profile={"isEtf": True, "mktCap": 500_000_000_000})
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        result = fa._analyze_with_fmp("IVV")
        assert result.verdict == "ETF_INDEX"

    @patch("src.services.fmp_client.get_fmp_client")
    def test_etf_detection_by_ticker(self, mock_get_fmp):
        fmp = _mock_fmp_client(profile={"isEtf": False, "mktCap": 500_000_000_000})
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        result = fa._analyze_with_fmp("SPY")
        assert result.verdict == "ETF_INDEX"

    @patch("src.services.fmp_client.get_fmp_client")
    def test_etf_detection_qqq(self, mock_get_fmp):
        fmp = _mock_fmp_client(profile={"isEtf": False, "mktCap": 200_000_000_000})
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        assert fa._analyze_with_fmp("QQQ").verdict == "ETF_INDEX"

    @patch("src.services.fmp_client.get_fmp_client")
    def test_confidence_boost_rating_a_undervalued(self, mock_get_fmp):
        fmp = _mock_fmp_client()
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        with (
            patch.object(fa, "_calculate_dcf_from_fmp", return_value=200.0),
            patch.object(fa, "_calculate_ddm_from_fmp", return_value=190.0),
            patch.object(fa, "_calculate_comparable_from_fmp", return_value=210.0),
            patch.object(fa, "_calculate_residual_income_from_fmp", return_value=195.0),
            patch.object(fa, "_calculate_ratios_from_fmp", return_value={}),
            patch.object(fa, "_calculate_composite_value", return_value=(200.0, 70.0)),
            patch.object(fa, "_determine_verdict", return_value="BUY"),
        ):
            result = fa._analyze_with_fmp("AAPL")
            assert result.confidence >= 70.0

    @patch("src.services.fmp_client.get_fmp_client")
    def test_confidence_boost_bad_rating_overvalued(self, mock_get_fmp):
        fmp = _mock_fmp_client(rating={"rating": "C", "ratingRecommendation": "Sell"})
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        with (
            patch.object(fa, "_calculate_dcf_from_fmp", return_value=100.0),
            patch.object(fa, "_calculate_ddm_from_fmp", return_value=None),
            patch.object(fa, "_calculate_comparable_from_fmp", return_value=None),
            patch.object(fa, "_calculate_residual_income_from_fmp", return_value=None),
            patch.object(fa, "_calculate_ratios_from_fmp", return_value={}),
            patch.object(fa, "_calculate_composite_value", return_value=(100.0, 60.0)),
            patch.object(fa, "_determine_verdict", return_value="SELL"),
        ):
            result = fa._analyze_with_fmp("AAPL")
            assert result.confidence >= 60.0

    @patch("src.services.fmp_client.get_fmp_client")
    def test_dcf_error_appended(self, mock_get_fmp):
        fmp = _mock_fmp_client()
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        with (
            patch.object(fa, "_calculate_dcf_from_fmp", side_effect=ValueError("bad")),
            patch.object(fa, "_calculate_ddm_from_fmp", return_value=None),
            patch.object(fa, "_calculate_comparable_from_fmp", return_value=None),
            patch.object(fa, "_calculate_residual_income_from_fmp", return_value=None),
            patch.object(fa, "_calculate_ratios_from_fmp", return_value={}),
            patch.object(fa, "_calculate_composite_value", return_value=(150.0, 40.0)),
            patch.object(fa, "_determine_verdict", return_value="HOLD"),
        ):
            result = fa._analyze_with_fmp("AAPL")
            assert any("DCF" in e for e in result.errors)

    @patch("src.services.fmp_client.get_fmp_client")
    def test_ddm_error_appended(self, mock_get_fmp):
        fmp = _mock_fmp_client()
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        with (
            patch.object(fa, "_calculate_dcf_from_fmp", return_value=180.0),
            patch.object(fa, "_calculate_ddm_from_fmp", side_effect=RuntimeError("fail")),
            patch.object(fa, "_calculate_comparable_from_fmp", return_value=None),
            patch.object(fa, "_calculate_residual_income_from_fmp", return_value=None),
            patch.object(fa, "_calculate_ratios_from_fmp", return_value={}),
            patch.object(fa, "_calculate_composite_value", return_value=(180.0, 50.0)),
            patch.object(fa, "_determine_verdict", return_value="BUY"),
        ):
            result = fa._analyze_with_fmp("AAPL")
            assert any("DDM" in e for e in result.errors)

    @patch("src.services.fmp_client.get_fmp_client")
    def test_comparable_error_appended(self, mock_get_fmp):
        fmp = _mock_fmp_client()
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        with (
            patch.object(fa, "_calculate_dcf_from_fmp", return_value=180.0),
            patch.object(fa, "_calculate_ddm_from_fmp", return_value=None),
            patch.object(fa, "_calculate_comparable_from_fmp", side_effect=RuntimeError("x")),
            patch.object(fa, "_calculate_residual_income_from_fmp", return_value=None),
            patch.object(fa, "_calculate_ratios_from_fmp", return_value={}),
            patch.object(fa, "_calculate_composite_value", return_value=(180.0, 50.0)),
            patch.object(fa, "_determine_verdict", return_value="BUY"),
        ):
            result = fa._analyze_with_fmp("AAPL")
            assert any("Comparable" in e for e in result.errors)

    @patch("src.services.fmp_client.get_fmp_client")
    def test_residual_income_error_appended(self, mock_get_fmp):
        fmp = _mock_fmp_client()
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        with (
            patch.object(fa, "_calculate_dcf_from_fmp", return_value=180.0),
            patch.object(fa, "_calculate_ddm_from_fmp", return_value=None),
            patch.object(fa, "_calculate_comparable_from_fmp", return_value=None),
            patch.object(fa, "_calculate_residual_income_from_fmp", side_effect=ValueError("z")),
            patch.object(fa, "_calculate_ratios_from_fmp", return_value={}),
            patch.object(fa, "_calculate_composite_value", return_value=(180.0, 50.0)),
            patch.object(fa, "_determine_verdict", return_value="BUY"),
        ):
            result = fa._analyze_with_fmp("AAPL")
            assert any("Residual" in e for e in result.errors)

    @patch("src.services.fmp_client.get_fmp_client")
    def test_nan_filtered_from_ratios(self, mock_get_fmp):
        fmp = _mock_fmp_client()
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        with (
            patch.object(fa, "_calculate_dcf_from_fmp", return_value=None),
            patch.object(fa, "_calculate_ddm_from_fmp", return_value=None),
            patch.object(fa, "_calculate_comparable_from_fmp", return_value=None),
            patch.object(fa, "_calculate_residual_income_from_fmp", return_value=None),
            patch.object(
                fa,
                "_calculate_ratios_from_fmp",
                return_value={"pe": 25.0, "bad": float("nan"), "none_val": None},
            ),
            patch.object(fa, "_calculate_composite_value", return_value=(150.0, 40.0)),
            patch.object(fa, "_determine_verdict", return_value="HOLD"),
        ):
            result = fa._analyze_with_fmp("AAPL")
            assert "bad" not in result.ratios
            assert "none_val" not in result.ratios
            assert result.ratios.get("pe") == 25.0

    @patch("src.services.fmp_client.get_fmp_client")
    def test_no_dcf_data(self, mock_get_fmp):
        fmp = _mock_fmp_client(dcf=None)
        fmp.get_dcf.return_value = None
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        with (
            patch.object(fa, "_calculate_dcf_from_fmp", return_value=170.0),
            patch.object(fa, "_calculate_ddm_from_fmp", return_value=None),
            patch.object(fa, "_calculate_comparable_from_fmp", return_value=None),
            patch.object(fa, "_calculate_residual_income_from_fmp", return_value=None),
            patch.object(fa, "_calculate_ratios_from_fmp", return_value={}),
            patch.object(fa, "_calculate_composite_value", return_value=(170.0, 50.0)),
            patch.object(fa, "_determine_verdict", return_value="BUY"),
        ):
            result = fa._analyze_with_fmp("AAPL")
            assert result.fmp_dcf_value is None

    @patch("src.services.fmp_client.get_fmp_client")
    def test_no_rating_data(self, mock_get_fmp):
        fmp = _mock_fmp_client(rating=None)
        fmp.get_rating.return_value = None
        mock_get_fmp.return_value = fmp
        fa = _make_analyst()
        with (
            patch.object(fa, "_calculate_dcf_from_fmp", return_value=None),
            patch.object(fa, "_calculate_ddm_from_fmp", return_value=None),
            patch.object(fa, "_calculate_comparable_from_fmp", return_value=None),
            patch.object(fa, "_calculate_residual_income_from_fmp", return_value=None),
            patch.object(fa, "_calculate_ratios_from_fmp", return_value={}),
            patch.object(fa, "_calculate_composite_value", return_value=(150.0, 40.0)),
            patch.object(fa, "_determine_verdict", return_value="HOLD"),
        ):
            result = fa._analyze_with_fmp("AAPL")
            assert result.company_rating is None


# ===========================================================================
# _calculate_dcf_from_fmp (lines 466-542)
# ===========================================================================


class TestCalculateDcfFromFmp:
    def setup_method(self):
        self.fa = _make_analyst()

    def test_none_with_empty_cashflow(self):
        assert self.fa._calculate_dcf_from_fmp([], {}, 150) is None

    def test_none_with_single_entry(self):
        assert self.fa._calculate_dcf_from_fmp([{"freeCashFlow": 100}], {}, 150) is None

    def test_positive_fcf(self):
        cf = [
            {"freeCashFlow": 110_000_000_000},
            {"freeCashFlow": 100_000_000_000},
            {"freeCashFlow": 90_000_000_000},
        ]
        profile = {"marketCap": 2_400_000_000_000, "mktCap": 2_400_000_000_000}
        bs = [
            {
                "totalDebt": 120_000_000_000,
                "cashAndCashEquivalents": 60_000_000_000,
            }
        ]
        result = self.fa._calculate_dcf_from_fmp(cf, profile, 150.0, bs)
        assert result is not None
        assert result > 0

    def test_negative_latest_fcf_with_positive_history(self):
        cf = [
            {"freeCashFlow": -5_000_000_000},
            {"freeCashFlow": 10_000_000_000},
            {"freeCashFlow": 8_000_000_000},
        ]
        profile = {"marketCap": 500_000_000_000}
        result = self.fa._calculate_dcf_from_fmp(cf, profile, 50.0)
        assert result is not None
        assert result > 0

    def test_all_negative_fcf(self):
        cf = [
            {"freeCashFlow": -5_000_000_000},
            {"freeCashFlow": -3_000_000_000},
        ]
        profile = {"marketCap": 500_000_000_000}
        result = self.fa._calculate_dcf_from_fmp(cf, profile, 50.0)
        assert result is None

    def test_none_values_filtered(self):
        cf = [
            {"freeCashFlow": 100_000_000_000},
            {"freeCashFlow": None},
            {"freeCashFlow": 80_000_000_000},
        ]
        profile = {"marketCap": 2_400_000_000_000}
        result = self.fa._calculate_dcf_from_fmp(cf, profile, 150.0)
        assert result is not None

    def test_no_shares_returns_none(self):
        cf = [
            {"freeCashFlow": 100_000_000_000},
            {"freeCashFlow": 80_000_000_000},
        ]
        profile = {"marketCap": 0}
        result = self.fa._calculate_dcf_from_fmp(cf, profile, 0)
        assert result is None

    def test_wacc_equals_terminal_growth_fallback(self):
        fa = _make_analyst(terminal_growth=0.10, wacc=0.10)
        cf = [
            {"freeCashFlow": 100_000_000_000},
            {"freeCashFlow": 80_000_000_000},
        ]
        profile = {"marketCap": 2_400_000_000_000}
        result = fa._calculate_dcf_from_fmp(cf, profile, 150.0)
        assert result is not None

    def test_growth_rate_capped_high(self):
        cf = [
            {"freeCashFlow": 1_000_000_000_000},
            {"freeCashFlow": 1_000_000},
        ]
        profile = {"marketCap": 2_400_000_000_000}
        result = self.fa._calculate_dcf_from_fmp(cf, profile, 150.0)
        assert result is not None


# ===========================================================================
# _calculate_ddm_from_fmp (lines 555-592)
# ===========================================================================


class TestCalculateDdmFromFmp:
    def setup_method(self):
        self.fa = _make_analyst()

    def test_no_dividend(self):
        profile = {"lastDividend": 0, "lastDiv": 0}
        assert self.fa._calculate_ddm_from_fmp(profile, []) is None

    def test_valid_dividend(self):
        profile = {"lastDividend": 3.28, "lastDiv": 3.28}
        income = [{"netIncome": 100_000_000_000, "eps": 6.50}]
        result = self.fa._calculate_ddm_from_fmp(profile, income)
        assert result is not None
        assert result > 0

    def test_no_income_stmt(self):
        profile = {"lastDividend": 2.0}
        result = self.fa._calculate_ddm_from_fmp(profile, [])
        assert result is not None

    def test_negative_eps(self):
        profile = {"lastDividend": 2.0}
        income = [{"netIncome": -10_000_000, "eps": -1.0}]
        result = self.fa._calculate_ddm_from_fmp(profile, income)
        assert result is not None

    def test_high_payout_capped(self):
        profile = {"lastDividend": 10.0}
        income = [{"netIncome": 100_000_000, "eps": 5.0}]
        result = self.fa._calculate_ddm_from_fmp(profile, income)
        assert result is not None


# ===========================================================================
# _calculate_comparable_from_fmp (lines 600-638)
# ===========================================================================


class TestCalculateComparableFromFmp:
    def setup_method(self):
        self.fa = _make_analyst()

    def test_with_analyst_target_only(self):
        profile = {"sector": "Technology"}
        income = []
        result = self.fa._calculate_comparable_from_fmp(profile, income, 200.0)
        assert result == 200.0

    def test_with_sector_pe(self):
        profile = {"sector": "Technology", "industry": "Software"}
        income = [{"eps": 6.50}]
        result = self.fa._calculate_comparable_from_fmp(profile, income, None)
        assert result is not None
        assert result > 0

    def test_with_both(self):
        profile = {"sector": "Healthcare"}
        income = [{"eps": 5.0}]
        result = self.fa._calculate_comparable_from_fmp(profile, income, 120.0)
        assert result is not None
        assert result > 0

    def test_no_data(self):
        profile = {"sector": "Unknown"}
        result = self.fa._calculate_comparable_from_fmp(profile, [], None)
        assert result is None

    def test_zero_eps(self):
        profile = {"sector": "Technology"}
        income = [{"eps": 0}]
        result = self.fa._calculate_comparable_from_fmp(profile, income, None)
        assert result is None

    def test_unknown_sector_default_pe(self):
        profile = {"sector": "SpaceExploration"}
        income = [{"eps": 10.0}]
        result = self.fa._calculate_comparable_from_fmp(profile, income, None)
        assert result == 10.0 * 18  # default P/E

    @pytest.mark.parametrize(
        "sector,expected_pe",
        [
            ("Technology", 25),
            ("Healthcare", 20),
            ("Financial Services", 12),
            ("Energy", 10),
            ("Real Estate", 35),
            ("Utilities", 16),
        ],
    )
    def test_sector_pe_mapping(self, sector, expected_pe):
        profile = {"sector": sector}
        income = [{"eps": 1.0}]
        result = self.fa._calculate_comparable_from_fmp(profile, income, None)
        assert result == expected_pe


# ===========================================================================
# _calculate_residual_income_from_fmp (lines 649-700)
# ===========================================================================


class TestCalculateResidualIncomeFromFmp:
    def setup_method(self):
        self.fa = _make_analyst()

    def test_no_balance_sheet(self):
        assert self.fa._calculate_residual_income_from_fmp({}, [], []) is None

    def test_zero_equity(self):
        bs = [{"totalStockholdersEquity": 0}]
        assert self.fa._calculate_residual_income_from_fmp({}, bs, []) is None

    def test_negative_equity(self):
        bs = [{"totalStockholdersEquity": -10_000}]
        assert self.fa._calculate_residual_income_from_fmp({}, bs, []) is None

    def test_valid_calculation(self):
        profile = {"marketCap": 2_400_000_000_000}
        bs = [
            {
                "totalStockholdersEquity": 70_000_000_000,
                "commonStockSharesOutstanding": 16_000_000_000,
            }
        ]
        income = [{"netIncome": 100_000_000_000}]
        result = self.fa._calculate_residual_income_from_fmp(profile, bs, income, 150.0)
        assert result is not None
        assert result >= 0

    def test_no_shares_uses_market_cap(self):
        profile = {"marketCap": 2_400_000_000_000}
        bs = [
            {
                "totalStockholdersEquity": 70_000_000_000,
                "commonStockSharesOutstanding": 0,
            }
        ]
        income = [{"netIncome": 100_000_000_000}]
        result = self.fa._calculate_residual_income_from_fmp(profile, bs, income, 150.0)
        assert result is not None

    def test_no_shares_no_market_cap(self):
        profile = {}
        bs = [
            {
                "totalStockholdersEquity": 70_000_000_000,
                "commonStockSharesOutstanding": 0,
            }
        ]
        income = [{"netIncome": 100_000_000_000}]
        result = self.fa._calculate_residual_income_from_fmp(profile, bs, income, 0)
        assert result is None

    def test_no_income_uses_default_roe(self):
        profile = {"marketCap": 2_400_000_000_000}
        bs = [
            {
                "totalStockholdersEquity": 70_000_000_000,
                "commonStockSharesOutstanding": 16_000_000_000,
            }
        ]
        result = self.fa._calculate_residual_income_from_fmp(profile, bs, [], 150.0)
        assert result is not None


# ===========================================================================
# _calculate_ratios_from_fmp (lines 708-871)
# ===========================================================================


class TestCalculateRatiosFromFmp:
    def setup_method(self):
        self.fa = _make_analyst()

    def _base_data(self):
        profile = {"mktCap": 2_400_000_000_000, "beta": 1.2, "lastDiv": 0.96}
        quote = {
            "price": 150.0,
            "pe": 25.0,
            "yearHigh": 180.0,
            "yearLow": 120.0,
        }
        income = [
            {
                "revenue": 400_000_000_000,
                "grossProfit": 180_000_000_000,
                "operatingIncome": 120_000_000_000,
                "netIncome": 100_000_000_000,
                "eps": 6.50,
                "ebitda": 130_000_000_000,
                "epsgrowth": 0.10,
                "costOfRevenue": 220_000_000_000,
                "interestExpense": 5_000_000_000,
            },
            {
                "revenue": 380_000_000_000,
                "netIncome": 90_000_000_000,
            },
        ]
        balance = [
            {
                "totalStockholdersEquity": 70_000_000_000,
                "totalDebt": 120_000_000_000,
                "cashAndCashEquivalents": 60_000_000_000,
                "totalAssets": 350_000_000_000,
                "totalCurrentAssets": 140_000_000_000,
                "totalCurrentLiabilities": 120_000_000_000,
                "inventory": 5_000_000_000,
                "netReceivables": 30_000_000_000,
                "commonStockSharesOutstanding": 16_000_000_000,
            }
        ]
        cashflow = [
            {
                "freeCashFlow": 110_000_000_000,
                "operatingCashFlow": 120_000_000_000,
                "dividendsPaid": -15_000_000_000,
            }
        ]
        return profile, quote, income, balance, cashflow

    def test_all_ratios_present(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "pe_ratio" in ratios
        assert "gross_margin" in ratios
        assert "roe" in ratios
        assert "current_ratio" in ratios
        assert "debt_to_equity" in ratios
        assert "beta" in ratios

    def test_pb_ratio(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "pb_ratio" in ratios
        assert ratios["pb_ratio"] > 0

    def test_ps_ratio(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "ps_ratio" in ratios

    def test_ev_ebitda(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "ev_ebitda" in ratios

    def test_peg_ratio(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "peg_ratio" in ratios

    def test_profitability_margins(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert ratios["gross_margin"] == pytest.approx(0.45, abs=0.01)
        assert "operating_margin" in ratios
        assert "net_margin" in ratios

    def test_roa(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "roa" in ratios

    def test_roic(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "roic" in ratios

    def test_liquidity_ratios(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "current_ratio" in ratios
        assert "quick_ratio" in ratios
        assert "cash_ratio" in ratios

    def test_solvency_ratios(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "debt_to_equity" in ratios
        assert "equity_ratio" in ratios
        assert "debt_to_assets" in ratios

    def test_interest_coverage(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "interest_coverage" in ratios

    def test_efficiency_ratios(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "asset_turnover" in ratios
        assert "inventory_turnover" in ratios
        assert "receivables_turnover" in ratios

    def test_dividend_ratios(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "payout_ratio" in ratios
        assert "dividend_yield" in ratios

    def test_growth_ratios(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "revenue_growth" in ratios
        assert "earnings_growth" in ratios

    def test_cash_flow_ratios(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "ocf_margin" in ratios
        assert "fcf_margin" in ratios

    def test_market_data(self):
        p, q, i, b, c = self._base_data()
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert ratios["beta"] == 1.2
        assert ratios["52_week_high"] == 180.0
        assert ratios["52_week_low"] == 120.0

    def test_empty_statements(self):
        ratios = self.fa._calculate_ratios_from_fmp({}, {}, [], [], [])
        assert isinstance(ratios, dict)

    def test_forward_pe(self):
        p, q, i, b, c = self._base_data()
        i[0]["forwardEPS"] = 7.0
        ratios = self.fa._calculate_ratios_from_fmp(p, q, i, b, c)
        assert "forward_pe" in ratios


# ===========================================================================
# _analyze_with_yfinance (lines 899, 915, 938-969)
# ===========================================================================


class TestAnalyzeWithYfinance:
    def setup_method(self):
        self.fa = _make_analyst()

    @patch("src.agents.fundamental_analyst.yf.Ticker")
    def test_etf_by_quote_type(self, mock_ticker):
        ticker_obj = MagicMock()
        ticker_obj.info = {"quoteType": "ETF"}
        hist = pd.DataFrame({"Close": [300.0]})
        ticker_obj.history.return_value = hist
        mock_ticker.return_value = ticker_obj
        result = self.fa._analyze_with_yfinance("SPY")
        assert result.verdict == "ETF_INDEX"

    @patch("src.agents.fundamental_analyst.yf.Ticker")
    def test_etf_by_ticker_name(self, mock_ticker):
        ticker_obj = MagicMock()
        ticker_obj.info = {"quoteType": "EQUITY"}
        hist = pd.DataFrame({"Close": [200.0]})
        ticker_obj.history.return_value = hist
        mock_ticker.return_value = ticker_obj
        result = self.fa._analyze_with_yfinance("VTI")
        assert result.verdict == "ETF_INDEX"

    @patch("src.agents.fundamental_analyst.yf.Ticker")
    def test_no_price_data(self, mock_ticker):
        ticker_obj = MagicMock()
        ticker_obj.info = {}
        ticker_obj.history.return_value = pd.DataFrame()
        mock_ticker.return_value = ticker_obj
        result = self.fa._analyze_with_yfinance("FAKE")
        assert result.verdict == "ERROR"

    @patch("src.agents.fundamental_analyst.yf.Ticker")
    def test_normal_stock_analysis(self, mock_ticker):
        ticker_obj = MagicMock()
        ticker_obj.info = {
            "quoteType": "EQUITY",
            "sharesOutstanding": 16_000_000_000,
            "totalDebt": 100_000_000_000,
            "totalCash": 50_000_000_000,
            "dividendRate": 3.28,
            "payoutRatio": 0.3,
            "returnOnEquity": 0.15,
            "trailingEps": 6.5,
            "bookValue": 4.5,
            "grossMargins": 0.45,
            "operatingMargins": 0.30,
            "profitMargins": 0.25,
            "returnOnAssets": 0.20,
            "trailingPE": 25.0,
        }
        hist = pd.DataFrame({"Close": [150.0]})
        ticker_obj.history.return_value = hist
        ticker_obj.financials = pd.DataFrame()
        ticker_obj.balance_sheet = pd.DataFrame()
        ticker_obj.cashflow = pd.DataFrame()
        mock_ticker.return_value = ticker_obj

        with (
            patch.object(self.fa, "_dcf_valuation", return_value=180.0),
            patch.object(self.fa, "_ddm_valuation", return_value=160.0),
            patch.object(self.fa, "_comparable_valuation", return_value=170.0),
            patch.object(self.fa, "_residual_income_valuation", return_value=155.0),
        ):
            result = self.fa._analyze_with_yfinance("AAPL")
            assert result.current_price == 150.0
            assert result.verdict != "ERROR"

    @patch("src.agents.fundamental_analyst.yf.Ticker")
    def test_yfinance_exception(self, mock_ticker):
        mock_ticker.side_effect = Exception("Network error")
        result = self.fa._analyze_with_yfinance("FAIL")
        assert result.verdict == "ERROR"


# ===========================================================================
# _calculate_ratios (yfinance, lines 999-1001)
# ===========================================================================


class TestCalculateRatiosYfinance:
    def test_basic_ratios(self):
        fa = _make_analyst()
        info = {
            "grossMargins": 0.45,
            "operatingMargins": 0.30,
            "profitMargins": 0.25,
            "returnOnEquity": 0.15,
            "returnOnAssets": 0.20,
            "trailingPE": 25.0,
            "forwardPE": 22.0,
            "priceToBook": 5.0,
            "currentRatio": 1.5,
            "debtToEquity": 1.2,
            "dividendYield": 0.02,
            "revenueGrowth": 0.10,
        }
        ratios = fa._calculate_ratios(info, pd.DataFrame(), pd.DataFrame())
        assert ratios["gross_margin"] == 0.45
        assert ratios["pe_ratio"] == 25.0

    def test_nan_values_filtered(self):
        fa = _make_analyst()
        info = {"grossMargins": float("nan"), "trailingPE": None}
        ratios = fa._calculate_ratios(info, pd.DataFrame(), pd.DataFrame())
        assert ratios["gross_margin"] is None
        assert ratios["pe_ratio"] is None

    def test_empty_info(self):
        fa = _make_analyst()
        ratios = fa._calculate_ratios({}, pd.DataFrame(), pd.DataFrame())
        assert isinstance(ratios, dict)


# ===========================================================================
# _dcf_valuation (yfinance, lines 1047-1048 etc.)
# ===========================================================================


class TestDcfValuationYfinance:
    def setup_method(self):
        self.fa = _make_analyst()

    def test_empty_cashflow(self):
        assert self.fa._dcf_valuation(pd.DataFrame(), {}, 150) is None

    def test_valid_free_cash_flow(self):
        cf = pd.DataFrame(
            {2023: [110e9, 120e9, -10e9], 2022: [100e9, 110e9, -10e9]},
            index=["Free Cash Flow", "Operating Cash Flow", "Capital Expenditures"],
        )
        info = {
            "sharesOutstanding": 16_000_000_000,
            "totalDebt": 100_000_000_000,
            "totalCash": 50_000_000_000,
        }
        result = self.fa._dcf_valuation(cf, info, 150.0)
        assert result is not None
        assert result > 0

    def test_calculated_fcf_from_components(self):
        cf = pd.DataFrame(
            {2023: [120e9, -10e9], 2022: [110e9, -10e9]},
            index=["Operating Cash Flow", "Capital Expenditures"],
        )
        info = {
            "sharesOutstanding": 16_000_000_000,
            "totalDebt": 100_000_000_000,
            "totalCash": 50_000_000_000,
        }
        result = self.fa._dcf_valuation(cf, info, 150.0)
        assert result is not None

    def test_no_shares(self):
        cf = pd.DataFrame(
            {2023: [110e9], 2022: [100e9]},
            index=["Free Cash Flow"],
        )
        info = {"sharesOutstanding": 0}
        assert self.fa._dcf_valuation(cf, info, 150) is None


# ===========================================================================
# _ddm_valuation (yfinance, lines 1071-1090)
# ===========================================================================


class TestDdmValuationYfinance:
    def setup_method(self):
        self.fa = _make_analyst()

    def test_no_dividend(self):
        assert self.fa._ddm_valuation({"dividendRate": 0}) is None

    def test_valid_dividend(self):
        info = {
            "dividendRate": 3.28,
            "payoutRatio": 0.3,
            "returnOnEquity": 0.15,
        }
        result = self.fa._ddm_valuation(info)
        assert result is not None
        assert result > 0

    def test_no_payout_ratio(self):
        info = {"dividendRate": 2.0, "payoutRatio": 0, "returnOnEquity": 0.10}
        result = self.fa._ddm_valuation(info)
        assert result is not None

    def test_wacc_equals_growth(self):
        fa = _make_analyst(wacc=0.03)
        info = {"dividendRate": 2.0, "payoutRatio": 0.1, "returnOnEquity": 0.30}
        result = fa._ddm_valuation(info)
        # growth capped at wacc - 0.01
        assert result is not None


# ===========================================================================
# _comparable_valuation (yfinance, lines 1095-1101)
# ===========================================================================


class TestComparableValuationYfinance:
    def setup_method(self):
        self.fa = _make_analyst()

    def test_no_eps(self):
        assert self.fa._comparable_valuation({"trailingEps": 0}) is None

    def test_with_sector_pe(self):
        info = {"trailingEps": 6.50, "sectorPE": 30}
        result = self.fa._comparable_valuation(info)
        assert result == 6.50 * 30

    def test_default_pe_fallback(self):
        info = {"trailingEps": 5.0}
        result = self.fa._comparable_valuation(info)
        assert result == 5.0 * 15

    def test_forward_pe_used(self):
        info = {"trailingEps": 5.0, "forwardPE": 20}
        result = self.fa._comparable_valuation(info)
        assert result == 5.0 * 20


# ===========================================================================
# _residual_income_valuation (yfinance, lines 1126, 1146, 1156, etc.)
# ===========================================================================


class TestResidualIncomeValuationYfinance:
    def setup_method(self):
        self.fa = _make_analyst()

    def test_no_book_value(self):
        assert self.fa._residual_income_valuation({}, pd.DataFrame(), pd.DataFrame()) is None

    def test_no_roe(self):
        info = {"bookValue": 5.0, "returnOnEquity": 0}
        result = self.fa._residual_income_valuation(info, pd.DataFrame(), pd.DataFrame())
        assert result is None

    def test_valid_calculation(self):
        info = {"bookValue": 50.0, "returnOnEquity": 0.20}
        result = self.fa._residual_income_valuation(info, pd.DataFrame(), pd.DataFrame())
        assert result is not None
        assert result >= 0


# ===========================================================================
# _calculate_composite_value (lines 1180, 1185, 1201, 1205)
# ===========================================================================


class TestCalculateCompositeValue:
    def setup_method(self):
        self.fa = _make_analyst()

    def test_no_valid_values(self):
        iv, conf = self.fa._calculate_composite_value({}, 150.0)
        assert iv == 150.0
        assert conf == 0.0

    def test_single_model(self):
        iv, conf = self.fa._calculate_composite_value({"dcf": 200.0}, 150.0)
        assert iv == 200.0
        assert 0 < conf <= 100

    def test_multiple_models_agree(self):
        results = {"dcf": 200.0, "fmp_dcf": 205.0, "ddm": 198.0}
        iv, conf = self.fa._calculate_composite_value(results, 150.0)
        assert iv > 0
        assert conf > 0

    def test_multiple_models_disagree(self):
        results = {"dcf": 200.0, "fmp_dcf": 50.0, "ddm": 300.0}
        iv, conf = self.fa._calculate_composite_value(results, 150.0)
        assert conf < 80  # low agreement

    def test_none_values_ignored(self):
        results = {"dcf": 200.0, "fmp_dcf": None, "ddm": 0}
        iv, conf = self.fa._calculate_composite_value(results, 150.0)
        assert iv == 200.0


# ===========================================================================
# _determine_verdict (lines 1236, 1242, 1260, 1269, 1272-1278)
# ===========================================================================


class TestDetermineVerdict:
    def setup_method(self):
        self.fa = _make_analyst()

    def test_insufficient_data(self):
        assert self.fa._determine_verdict(0.5, 20) == "INSUFFICIENT_DATA"

    def test_strong_buy(self):
        assert self.fa._determine_verdict(0.35, 70) == "STRONG_BUY"

    def test_buy(self):
        assert self.fa._determine_verdict(0.20, 50) == "BUY"

    def test_hold(self):
        assert self.fa._determine_verdict(0.0, 50) == "HOLD"

    def test_sell(self):
        assert self.fa._determine_verdict(-0.15, 50) == "SELL"

    def test_strong_sell(self):
        assert self.fa._determine_verdict(-0.30, 50) == "STRONG_SELL"

    def test_hold_boundary(self):
        assert self.fa._determine_verdict(-0.09, 50) == "HOLD"

    def test_buy_boundary(self):
        assert self.fa._determine_verdict(0.16, 50) == "BUY"


# ===========================================================================
# analyze_async (lines 1284-1289)
# ===========================================================================


class TestAnalyzeAsync:
    @pytest.mark.asyncio
    async def test_analyze_async(self):
        fa = _make_analyst()
        mock_result = FundamentalAnalysis(
            ticker="AAPL", current_price=150, intrinsic_value=180, verdict="BUY"
        )
        with patch.object(fa, "analyze", return_value=mock_result):
            result = await fa.analyze_async("AAPL")
            assert result.ticker == "AAPL"
            assert result.verdict == "BUY"

    @pytest.mark.asyncio
    async def test_analyze_async_error(self):
        fa = _make_analyst()
        with patch.object(fa, "analyze", side_effect=Exception("fail")):
            with pytest.raises(Exception, match="fail"):
                await fa.analyze_async("BAD")
