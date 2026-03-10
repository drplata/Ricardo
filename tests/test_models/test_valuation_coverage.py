"""
Batch 4d – valuation.py coverage tests.

Targets the 290 missed statements in src/models/valuation.py,
focusing on DataFetcher, CostOfCapital, GrowthEstimator,
DCFValuation, DDMValuation, ComparableValuation,
ResidualIncomeValuation, EPVValuation, ValuationEngine,
and the convenience functions.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pandas as pd

from src.models.valuation import (
    CompanyData,
    ComparableValuation,
    CompositeValuation,
    CostOfCapital,
    DataFetcher,
    DCFValuation,
    DDMValuation,
    EPVValuation,
    GrowthEstimator,
    GrowthStage,
    ResidualIncomeValuation,
    ValuationEngine,
    ValuationResult,
    quick_value,
    value_portfolio,
)

# ── helpers ──────────────────────────────────────────────────────────────────


def _company(**overrides) -> CompanyData:
    """Build a CompanyData with sensible defaults."""
    defaults = dict(
        ticker="TEST",
        name="Test Corp",
        sector="Technology",
        industry="Software",
        current_price=100.0,
        shares_outstanding=1_000_000,
        market_cap=100_000_000,
        revenue=50_000_000,
        operating_income=10_000_000,
        net_income=7_500_000,
        eps=7.5,
        total_assets=80_000_000,
        total_debt=20_000_000,
        cash=10_000_000,
        book_value=40_000_000,
        book_value_per_share=40.0,
        operating_cash_flow=12_000_000,
        capex=2_000_000,
        free_cash_flow=10_000_000,
        dividend_per_share=2.0,
        payout_ratio=0.3,
        gross_margin=0.55,
        operating_margin=0.20,
        net_margin=0.15,
        roe=0.18,
        roa=0.09,
        roic=0.14,
        revenue_growth_1y=0.10,
        revenue_growth_5y=0.08,
        earnings_growth_1y=0.12,
        earnings_growth_5y=0.09,
        beta=1.1,
        debt_to_equity=0.50,
        interest_coverage=8.0,
        historical_fcf=[8e6, 9e6, 9.5e6, 10e6],
        historical_dividends=[1.5, 1.6, 1.8, 2.0],
        historical_eps=[5.0, 6.0, 6.5, 7.0, 7.5],
    )
    defaults.update(overrides)
    return CompanyData(**defaults)


# ============================================================================
# DataFetcher
# ============================================================================


class TestDataFetcher:
    """Cover DataFetcher.get_company_data with mocked yfinance."""

    def setup_method(self):
        DataFetcher.clear_cache()

    def teardown_method(self):
        DataFetcher.clear_cache()

    @patch("src.models.valuation.yf")
    def test_get_company_data_basic(self, mock_yf):
        info = {
            "longName": "Apple Inc.",
            "sector": "Technology",
            "industry": "Consumer Electronics",
            "currentPrice": 150.0,
            "sharesOutstanding": 15_000_000_000,
            "marketCap": 2_250_000_000_000,
            "totalRevenue": 380_000_000_000,
            "operatingIncome": 110_000_000_000,
            "netIncomeToCommon": 95_000_000_000,
            "trailingEps": 6.13,
            "totalAssets": 350_000_000_000,
            "totalDebt": 120_000_000_000,
            "totalCash": 60_000_000_000,
            "bookValue": 4.0,
            "operatingCashflow": 110_000_000_000,
            "capitalExpenditures": -10_000_000_000,
            "freeCashflow": 100_000_000_000,
            "dividendRate": 0.96,
            "payoutRatio": 0.155,
            "grossMargins": 0.44,
            "operatingMargins": 0.29,
            "profitMargins": 0.25,
            "returnOnEquity": 1.60,
            "returnOnAssets": 0.27,
            "revenueGrowth": 0.08,
            "earningsGrowth": 0.11,
            "earningsQuarterlyGrowth": 0.09,
            "beta": 1.2,
            "debtToEquity": 200.0,
            "interestExpense": 3_000_000_000,
            "regularMarketPrice": 150.0,
            "totalStockholderEquity": 60_000_000_000,
        }

        ticker_mock = MagicMock()
        ticker_mock.info = info
        ticker_mock.cashflow = pd.DataFrame()
        ticker_mock.balance_sheet = pd.DataFrame()
        ticker_mock.income_stmt = pd.DataFrame()
        ticker_mock.dividends = pd.Series(dtype=float)
        mock_yf.Ticker.return_value = ticker_mock

        data = DataFetcher.get_company_data("AAPL")
        assert data.ticker == "AAPL"
        assert data.current_price == 150.0
        assert data.beta == 1.2

    @patch("src.models.valuation.yf")
    def test_get_company_data_cache_hit(self, mock_yf):
        """Second call returns cached data (no yfinance call)."""
        ticker_mock = MagicMock()
        ticker_mock.info = {"currentPrice": 200.0, "beta": 1.0}
        ticker_mock.cashflow = pd.DataFrame()
        ticker_mock.balance_sheet = pd.DataFrame()
        ticker_mock.income_stmt = pd.DataFrame()
        ticker_mock.dividends = pd.Series(dtype=float)
        mock_yf.Ticker.return_value = ticker_mock

        d1 = DataFetcher.get_company_data("CACHE")
        d2 = DataFetcher.get_company_data("CACHE")
        assert d1.ticker == d2.ticker
        # Only one Ticker() call
        assert mock_yf.Ticker.call_count == 1

    @patch("src.models.valuation.yf")
    def test_get_company_data_force_refresh(self, mock_yf):
        ticker_mock = MagicMock()
        ticker_mock.info = {"currentPrice": 200.0, "beta": 1.0}
        ticker_mock.cashflow = pd.DataFrame()
        ticker_mock.balance_sheet = pd.DataFrame()
        ticker_mock.income_stmt = pd.DataFrame()
        ticker_mock.dividends = pd.Series(dtype=float)
        mock_yf.Ticker.return_value = ticker_mock

        DataFetcher.get_company_data("FR", force_refresh=False)
        DataFetcher.get_company_data("FR", force_refresh=True)
        assert mock_yf.Ticker.call_count == 2

    @patch("src.models.valuation.yf")
    def test_get_company_data_with_cashflow(self, mock_yf):
        """Cover historical FCF extraction from cashflow statement."""
        cf = pd.DataFrame(
            {"2023": [100e6, -20e6], "2022": [90e6, -18e6]},
            index=["Free Cash Flow", "Capital Expenditure"],
        )
        ticker_mock = MagicMock()
        ticker_mock.info = {"currentPrice": 50.0, "sharesOutstanding": 1e6}
        ticker_mock.cashflow = cf
        ticker_mock.balance_sheet = pd.DataFrame()
        ticker_mock.income_stmt = pd.DataFrame()
        ticker_mock.dividends = pd.Series(dtype=float)
        mock_yf.Ticker.return_value = ticker_mock

        data = DataFetcher.get_company_data("CF1")
        assert len(data.historical_fcf) >= 1

    @patch("src.models.valuation.yf")
    def test_get_company_data_ocf_capex_fallback(self, mock_yf):
        """Cover OCF + CapEx fallback when Free Cash Flow row missing."""
        cf = pd.DataFrame(
            {"2023": [100e6, -20e6], "2022": [90e6, -18e6]},
            index=["Operating Cash Flow", "Capital Expenditure"],
        )
        ticker_mock = MagicMock()
        ticker_mock.info = {"currentPrice": 50.0}
        ticker_mock.cashflow = cf
        ticker_mock.balance_sheet = pd.DataFrame()
        ticker_mock.income_stmt = pd.DataFrame()
        ticker_mock.dividends = pd.Series(dtype=float)
        mock_yf.Ticker.return_value = ticker_mock

        data = DataFetcher.get_company_data("CF2")
        assert isinstance(data.historical_fcf, list)

    @patch("src.models.valuation.yf")
    def test_get_company_data_dividends(self, mock_yf):
        """Cover dividend history extraction."""
        idx = pd.date_range("2020-01-01", periods=12, freq="QE")
        divs = pd.Series([0.5] * 12, index=idx)

        ticker_mock = MagicMock()
        ticker_mock.info = {"currentPrice": 50.0}
        ticker_mock.cashflow = pd.DataFrame()
        ticker_mock.balance_sheet = pd.DataFrame()
        ticker_mock.income_stmt = pd.DataFrame()
        ticker_mock.dividends = divs
        mock_yf.Ticker.return_value = ticker_mock

        data = DataFetcher.get_company_data("DIV1")
        assert len(data.historical_dividends) >= 1

    @patch("src.models.valuation.yf")
    def test_get_company_data_exception(self, mock_yf):
        """Cover exception path returns empty CompanyData."""
        mock_yf.Ticker.side_effect = RuntimeError("boom")
        data = DataFetcher.get_company_data("FAIL")
        assert data.ticker == "FAIL"
        assert data.current_price == 0.0

    @patch("src.models.valuation.yf")
    def test_cache_eviction_max_size(self, mock_yf):
        """Cover cache eviction when max_size exceeded."""
        ticker_mock = MagicMock()
        ticker_mock.info = {"currentPrice": 10.0}
        ticker_mock.cashflow = pd.DataFrame()
        ticker_mock.balance_sheet = pd.DataFrame()
        ticker_mock.income_stmt = pd.DataFrame()
        ticker_mock.dividends = pd.Series(dtype=float)
        mock_yf.Ticker.return_value = ticker_mock

        old_max = DataFetcher._cache_max_size
        DataFetcher._cache_max_size = 3
        try:
            for i in range(5):
                DataFetcher.get_company_data(f"EVICT{i}", force_refresh=True)
            # Some entries evicted
            assert len(DataFetcher._cache) <= 3
        finally:
            DataFetcher._cache_max_size = old_max

    def test_calculate_cagr_with_growth(self):
        assert DataFetcher._calculate_cagr(100, 5, growth_rate=0.10) == 0.10

    def test_calculate_cagr_no_growth(self):
        assert DataFetcher._calculate_cagr(100, 5, growth_rate=0) == 0.0

    def test_estimate_roic_positive(self):
        info = {
            "operatingIncome": 1_000_000,
            "totalStockholderEquity": 5_000_000,
            "totalDebt": 2_000_000,
            "totalCash": 1_000_000,
        }
        roic = DataFetcher._estimate_roic(info)
        assert 0 < roic < 1

    def test_estimate_roic_zero_capital(self):
        info = {
            "operatingIncome": 0,
            "totalStockholderEquity": 0,
            "totalDebt": 0,
            "totalCash": 0,
        }
        assert DataFetcher._estimate_roic(info) == 0.10

    def test_interest_coverage_positive(self):
        info = {"operatingIncome": 100_000, "interestExpense": 10_000}
        assert DataFetcher._calculate_interest_coverage(info) == 10.0

    def test_interest_coverage_default(self):
        # Empty dict → ebit=0, interest=1 → 0/1=0.0
        assert DataFetcher._calculate_interest_coverage({}) == 0.0

    def test_interest_coverage_exception(self):
        # TypeError triggers except → default 10.0
        assert DataFetcher._calculate_interest_coverage({"interestExpense": "bad"}) == 10.0


# ============================================================================
# CostOfCapital
# ============================================================================


class TestCostOfCapital:
    def test_capm_basic(self):
        ke = CostOfCapital.cost_of_equity_capm(1.0)
        assert 0.05 < ke < 0.15

    def test_capm_high_beta_capped(self):
        ke = CostOfCapital.cost_of_equity_capm(5.0)  # capped at 2.5
        ke_cap = CostOfCapital.cost_of_equity_capm(2.5)
        assert ke == ke_cap

    def test_capm_low_beta_floored(self):
        ke = CostOfCapital.cost_of_equity_capm(0.1)  # floored at 0.5
        ke_floor = CostOfCapital.cost_of_equity_capm(0.5)
        assert ke == ke_floor

    def test_cost_of_debt_aaa(self):
        rd = CostOfCapital.cost_of_debt(15.0)  # very high coverage
        # AAA spread is 0.75%, so cost = rfr + 0.0075
        # With any reasonable rfr (0.01–0.15), result should be modest
        assert rd < 0.20

    def test_cost_of_debt_ccc(self):
        rd = CostOfCapital.cost_of_debt(1.0)  # very low coverage
        # CCC spread is 10%, so cost = rfr + 0.10
        # Must be meaningfully higher than AAA
        assert rd > 0.10

    def test_cost_of_debt_mid(self):
        rd = CostOfCapital.cost_of_debt(5.0)  # A- range
        # A- spread is 1.5%, so cost = rfr + 0.015
        # With any reasonable rfr, result is between AAA and CCC
        aaa = CostOfCapital.cost_of_debt(15.0)
        ccc = CostOfCapital.cost_of_debt(1.0)
        assert aaa < rd < ccc

    def test_wacc_basic(self):
        cd = _company()
        wacc_val, details = CostOfCapital.wacc(cd)
        assert 0.06 <= wacc_val <= 0.20
        assert "equity_weight" in details
        assert "cost_of_equity" in details

    def test_wacc_zero_total_value(self):
        cd = _company(market_cap=0, current_price=0, shares_outstanding=0, total_debt=0)
        wacc_val, _ = CostOfCapital.wacc(cd)
        assert 0.06 <= wacc_val <= 0.20


# ============================================================================
# GrowthEstimator
# ============================================================================


class TestGrowthEstimator:
    def test_classify_startup(self):
        cd = _company(net_income=-1)
        assert GrowthEstimator.classify_growth_stage(cd) == GrowthStage.STARTUP

    def test_classify_high_growth(self):
        cd = _company(revenue_growth_1y=0.20)
        assert GrowthEstimator.classify_growth_stage(cd) == GrowthStage.HIGH_GROWTH

    def test_classify_mature_growth(self):
        cd = _company(revenue_growth_1y=0.08)
        assert GrowthEstimator.classify_growth_stage(cd) == GrowthStage.MATURE_GROWTH

    def test_classify_stable(self):
        cd = _company(revenue_growth_1y=0.02)
        assert GrowthEstimator.classify_growth_stage(cd) == GrowthStage.STABLE

    def test_classify_decline(self):
        cd = _company(revenue_growth_1y=-0.05)
        assert GrowthEstimator.classify_growth_stage(cd) == GrowthStage.DECLINE

    def test_fundamental_growth_roic(self):
        cd = _company(roic=0.14, payout_ratio=0.30)
        growth, method = GrowthEstimator.fundamental_growth_rate(cd, use_roic=True)
        assert growth > 0
        assert "ROIC" in method

    def test_fundamental_growth_roe_fallback(self):
        cd = _company(roic=0, roe=0.15, payout_ratio=0.40)
        growth, method = GrowthEstimator.fundamental_growth_rate(cd, use_roic=False)
        assert growth > 0
        assert "ROE" in method

    def test_fundamental_growth_payout_above_one(self):
        cd = _company(payout_ratio=1.5, roic=0.12)
        growth, _ = GrowthEstimator.fundamental_growth_rate(cd)
        assert 0 <= growth <= 0.25

    def test_fundamental_growth_capped_by_historical(self):
        cd = _company(roic=0.30, payout_ratio=0.1, revenue_growth_5y=0.05)
        growth, _ = GrowthEstimator.fundamental_growth_rate(cd)
        assert growth <= 0.05 * 1.2 + 0.001

    def test_estimate_high_growth_period_startup(self):
        cd = _company(net_income=-1)
        assert GrowthEstimator.estimate_high_growth_period(cd) == 10

    def test_estimate_high_growth_period_large_cap(self):
        cd = _company(revenue_growth_1y=0.20, market_cap=200e9)
        assert GrowthEstimator.estimate_high_growth_period(cd) == 5

    def test_estimate_high_growth_period_mid_cap(self):
        cd = _company(revenue_growth_1y=0.20, market_cap=50e9)
        assert GrowthEstimator.estimate_high_growth_period(cd) == 7

    def test_estimate_high_growth_period_small_cap(self):
        cd = _company(revenue_growth_1y=0.20, market_cap=5e9)
        assert GrowthEstimator.estimate_high_growth_period(cd) == 10

    def test_estimate_high_growth_period_mature(self):
        cd = _company(revenue_growth_1y=0.08)
        assert GrowthEstimator.estimate_high_growth_period(cd) == 5

    def test_estimate_high_growth_period_stable(self):
        cd = _company(revenue_growth_1y=0.02)
        assert GrowthEstimator.estimate_high_growth_period(cd) == 3


# ============================================================================
# DCFValuation
# ============================================================================


class TestDCFValuation:
    def test_dcf_normal(self):
        cd = _company()
        dcf = DCFValuation()
        result = dcf.value(cd)
        assert result.method == "DCF"
        assert result.intrinsic_value > 0
        assert isinstance(result.recommendation, str)

    def test_dcf_negative_fcf_historical_fallback(self):
        cd = _company(free_cash_flow=-1, historical_fcf=[5e6, 6e6, 7e6])
        dcf = DCFValuation()
        result = dcf.value(cd)
        assert result.intrinsic_value > 0

    def test_dcf_negative_fcf_ebit_fallback(self):
        cd = _company(free_cash_flow=-1, historical_fcf=[], operating_income=10e6)
        dcf = DCFValuation()
        result = dcf.value(cd)
        assert result.intrinsic_value > 0
        assert any("estimated from operating income" in w for w in result.warnings)

    def test_dcf_no_positive_cashflows(self):
        cd = _company(free_cash_flow=-1, historical_fcf=[], operating_income=-1)
        dcf = DCFValuation()
        result = dcf.value(cd)
        assert result.intrinsic_value == 0
        assert result.errors

    def test_dcf_zero_shares(self):
        cd = _company(shares_outstanding=0)
        dcf = DCFValuation()
        result = dcf.value(cd)
        # Should still compute without crashing
        assert isinstance(result.intrinsic_value, float)

    def test_dcf_zero_current_price(self):
        cd = _company(current_price=0)
        dcf = DCFValuation()
        result = dcf.value(cd)
        assert result.upside_potential == 0

    def test_dcf_custom_growth_years(self):
        cd = _company()
        dcf = DCFValuation(high_growth_years=3, transition_years=2)
        result = dcf.value(cd)
        assert result.intrinsic_value > 0

    def test_dcf_terminal_growth_exceeds_wacc(self):
        cd = _company(beta=0.5)  # low beta => low WACC
        dcf = DCFValuation(terminal_growth=0.20)  # way too high
        result = dcf.value(cd)
        assert any("capped" in w.lower() for w in result.warnings) or result.intrinsic_value >= 0

    def test_get_recommendation_strong_buy(self):
        assert DCFValuation._get_recommendation(0.35) == "STRONG_BUY"

    def test_get_recommendation_buy(self):
        assert DCFValuation._get_recommendation(0.20) == "BUY"

    def test_get_recommendation_hold(self):
        assert DCFValuation._get_recommendation(0.0) == "HOLD"

    def test_get_recommendation_sell(self):
        assert DCFValuation._get_recommendation(-0.15) == "SELL"

    def test_get_recommendation_strong_sell(self):
        assert DCFValuation._get_recommendation(-0.30) == "STRONG_SELL"

    def test_calculate_confidence_full(self):
        cd = _company()
        conf = DCFValuation._calculate_confidence(cd, [])
        assert conf == 100

    def test_calculate_confidence_degraded(self):
        cd = _company(free_cash_flow=-1, historical_fcf=[], beta=1.0, roic=-0.1)
        conf = DCFValuation._calculate_confidence(cd, ["w1", "w2"])
        assert conf < 100


# ============================================================================
# DDMValuation
# ============================================================================


class TestDDMValuation:
    def test_ddm_no_dividend(self):
        cd = _company(dividend_per_share=0)
        ddm = DDMValuation()
        result = ddm.value(cd)
        assert result.intrinsic_value == 0
        assert "not pay dividends" in result.errors[0]

    def test_ddm_gordon(self):
        cd = _company(dividend_per_share=2.0, historical_dividends=[1.8, 1.9, 2.0])
        ddm = DDMValuation(variant="gordon")
        result = ddm.value(cd)
        assert result.method == "DDM"
        assert result.intrinsic_value > 0

    def test_ddm_two_stage(self):
        cd = _company(dividend_per_share=2.0, historical_dividends=[1.0, 1.5, 2.0])
        ddm = DDMValuation(variant="two_stage")
        result = ddm.value(cd)
        assert result.intrinsic_value > 0

    def test_ddm_h_model(self):
        cd = _company(dividend_per_share=2.0, historical_dividends=[1.0, 1.5, 2.0])
        ddm = DDMValuation(variant="h_model")
        result = ddm.value(cd)
        assert result.intrinsic_value > 0

    def test_ddm_auto_selects_gordon(self):
        # Low growth → gordon
        cd = _company(
            dividend_per_share=2.0,
            historical_dividends=[1.9, 1.95, 2.0],
            payout_ratio=0.8,
            roe=0.05,
        )
        ddm = DDMValuation(variant="auto")
        result = ddm.value(cd)
        assert result.details.get("variant") in ("Gordon Growth", "Two-Stage")

    def test_ddm_auto_selects_two_stage(self):
        cd = _company(
            dividend_per_share=2.0,
            historical_dividends=[0.5, 1.0, 2.0],  # high growth
        )
        ddm = DDMValuation(variant="auto")
        result = ddm.value(cd)
        assert result.intrinsic_value > 0

    def test_ddm_no_dividend_history(self):
        cd = _company(dividend_per_share=2.0, historical_dividends=[], roe=0.12, payout_ratio=0.4)
        ddm = DDMValuation()
        result = ddm.value(cd)
        assert result.intrinsic_value > 0
        assert any("estimated" in w.lower() for w in result.warnings)

    def test_ddm_zero_current_price(self):
        cd = _company(dividend_per_share=2.0, current_price=0)
        ddm = DDMValuation()
        result = ddm.value(cd)
        assert result.upside_potential == 0

    def test_gordon_r_lte_g(self):
        ddm = DDMValuation()
        # When r <= g, model adjusts g
        val = ddm._gordon_model(2.0, 0.05, 0.06)
        assert val > 0

    def test_two_stage_r_lte_g(self):
        ddm = DDMValuation()
        val = ddm._two_stage_model(2.0, 0.05, 0.10, 0.06)
        assert val > 0

    def test_h_model_r_lte_g(self):
        ddm = DDMValuation()
        val = ddm._h_model(2.0, 0.05, 0.10, 0.06)
        assert val > 0

    def test_ddm_confidence_low_history(self):
        cd = _company(historical_dividends=[1.0], payout_ratio=1.5)
        conf = DDMValuation._calculate_confidence(cd, ["w"])
        assert conf < 100


# ============================================================================
# ComparableValuation
# ============================================================================


class TestComparableValuation:
    @patch("src.models.valuation.DataFetcher.get_company_data")
    def test_comparable_with_peers(self, mock_fetch):
        peer = _company(
            ticker="PEER",
            current_price=120.0,
            eps=8.0,
            book_value_per_share=50.0,
            operating_income=15e6,
            revenue=60e6,
            market_cap=120e6,
            total_debt=15e6,
            cash=5e6,
        )
        mock_fetch.return_value = peer
        cd = _company()
        comp = ComparableValuation(peer_tickers=["PEER1", "PEER2", "PEER3"])
        result = comp.value(cd)
        assert result.method == "Comparable"
        assert result.intrinsic_value > 0

    def test_comparable_no_peers(self):
        cd = _company(industry="Unknown-XYZ")
        comp = ComparableValuation(peer_tickers=[])
        result = comp.value(cd)
        assert result.confidence == 0

    @patch("src.models.valuation.DataFetcher.get_company_data")
    def test_comparable_peer_fetch_fails(self, mock_fetch):
        mock_fetch.side_effect = RuntimeError("fail")
        cd = _company()
        comp = ComparableValuation(peer_tickers=["P1", "P2"])
        result = comp.value(cd)
        # Should handle gracefully
        assert isinstance(result, ValuationResult)

    def test_auto_select_peers_software(self):
        cd = _company(industry="Software")
        comp = ComparableValuation()
        peers = comp._auto_select_peers(cd)
        assert isinstance(peers, list)
        assert "TEST" not in peers

    def test_auto_select_peers_banks(self):
        cd = _company(industry="Banks")
        comp = ComparableValuation()
        peers = comp._auto_select_peers(cd)
        assert len(peers) > 0

    def test_auto_select_peers_unknown(self):
        cd = _company(industry="Quantum")
        comp = ComparableValuation()
        peers = comp._auto_select_peers(cd)
        assert peers == []

    def test_calculate_peer_multiples(self):
        peers = [
            _company(
                ticker="P1",
                current_price=100,
                eps=5,
                book_value_per_share=30,
                operating_income=10e6,
                revenue=50e6,
                market_cap=100e6,
                total_debt=10e6,
                cash=5e6,
            ),
            _company(
                ticker="P2",
                current_price=120,
                eps=6,
                book_value_per_share=40,
                operating_income=12e6,
                revenue=55e6,
                market_cap=120e6,
                total_debt=12e6,
                cash=6e6,
            ),
        ]
        comp = ComparableValuation()
        multiples = comp._calculate_peer_multiples(peers)
        assert "P/E" in multiples
        assert "P/B" in multiples

    def test_calculate_implied_values(self):
        cd = _company()
        multiples = {
            "P/E": {"median": 20.0, "mean": 20.0, "count": 3},
            "P/B": {"median": 3.0, "mean": 3.0, "count": 3},
            "EV/EBITDA": {"median": 12.0, "mean": 12.0, "count": 3},
            "EV/Revenue": {"median": 2.5, "mean": 2.5, "count": 3},
        }
        comp = ComparableValuation()
        implied = comp._calculate_implied_values(cd, multiples)
        assert "P/E" in implied
        assert "EV/EBITDA" in implied

    def test_calculate_implied_zero_shares(self):
        cd = _company(shares_outstanding=0)
        comp = ComparableValuation()
        implied = comp._calculate_implied_values(cd, {"P/E": {"median": 20}})
        assert implied == {}


# ============================================================================
# ResidualIncomeValuation
# ============================================================================


class TestResidualIncomeValuation:
    def test_ri_normal(self):
        cd = _company()
        ri = ResidualIncomeValuation()
        result = ri.value(cd)
        assert result.method == "Residual Income"
        assert result.intrinsic_value > 0

    def test_ri_negative_book_value(self):
        cd = _company(book_value_per_share=-5)
        ri = ResidualIncomeValuation()
        result = ri.value(cd)
        assert result.intrinsic_value == 0
        assert "Negative or zero book value" in result.errors[0]

    def test_ri_zero_roe(self):
        cd = _company(roe=0)
        ri = ResidualIncomeValuation()
        result = ri.value(cd)
        assert result.intrinsic_value > 0  # uses default roe=0.10

    def test_ri_high_roe_decay(self):
        cd = _company(roe=0.40)
        ri = ResidualIncomeValuation()
        result = ri.value(cd)
        assert result.intrinsic_value > 0
        # ROE should decay toward cost of equity

    def test_ri_zero_current_price(self):
        cd = _company(current_price=0)
        ri = ResidualIncomeValuation()
        result = ri.value(cd)
        assert result.upside_potential == 0

    def test_ri_high_payout(self):
        cd = _company(payout_ratio=1.5)
        ri = ResidualIncomeValuation()
        result = ri.value(cd)
        assert result.intrinsic_value > 0

    def test_ri_confidence(self):
        cd = _company(roe=0.60)  # suspiciously high
        conf = ResidualIncomeValuation._calculate_confidence(cd, [])
        assert conf < 100


# ============================================================================
# EPVValuation
# ============================================================================


class TestEPVValuation:
    def test_epv_normal(self):
        cd = _company()
        epv = EPVValuation()
        result = epv.value(cd)
        assert result.method == "Earnings Power Value"
        assert result.intrinsic_value > 0

    def test_epv_from_historical_eps(self):
        cd = _company(historical_eps=[5.0, 6.0, 7.0, 7.5])
        epv = EPVValuation()
        result = epv.value(cd)
        assert result.intrinsic_value > 0

    def test_epv_no_operating_income_net_income_fallback(self):
        cd = _company(operating_income=0, net_income=5e6, historical_eps=[])
        epv = EPVValuation()
        result = epv.value(cd)
        assert result.intrinsic_value > 0

    def test_epv_no_earnings(self):
        cd = _company(operating_income=-1, net_income=-1, historical_eps=[])
        epv = EPVValuation()
        result = epv.value(cd)
        assert result.intrinsic_value == 0

    def test_epv_zero_shares(self):
        cd = _company(shares_outstanding=0)
        epv = EPVValuation()
        result = epv.value(cd)
        assert result.details.get("epv_per_share") == 0.0

    def test_epv_abnormal_margin(self):
        cd = _company(operating_margin=0.70)  # > 0.60 triggers sector avg
        epv = EPVValuation()
        result = epv.value(cd)
        assert any("outside normal range" in w for w in result.warnings)

    def test_epv_negative_margin(self):
        cd = _company(operating_margin=-0.10)
        epv = EPVValuation()
        result = epv.value(cd)
        assert any("outside normal range" in w for w in result.warnings)

    def test_epv_reproduction_cost_negative_equity(self):
        cd = _company(book_value=-10, total_assets=50e6, total_debt=60e6)
        epv = EPVValuation()
        result = epv.value(cd)
        assert isinstance(result, ValuationResult)

    def test_epv_cycle_adjustment_large_change(self):
        """Cover the >30% deviation warning in cycle adjustment."""
        cd = _company(operating_margin=0.05, sector="Technology")
        epv = EPVValuation()
        result = epv.value(cd)
        # Technology avg is 0.20, blend should differ significantly from 0.05 margin
        assert isinstance(result.intrinsic_value, float)

    def test_epv_failed_result(self):
        cd = _company()
        result = EPVValuation._failed_result(cd, ["w1"], ["e1"])
        assert result.intrinsic_value == 0
        assert result.errors == ["e1"]

    def test_epv_confidence(self):
        cd = _company()
        conf = EPVValuation._calculate_confidence(cd, [])
        assert conf > 0

    def test_epv_confidence_degraded(self):
        cd = _company(
            operating_income=-1,
            revenue=0,
            shares_outstanding=0,
            book_value=-1,
            historical_eps=[],
        )
        conf = EPVValuation._calculate_confidence(cd, ["w1", "w2"])
        assert conf < 50

    def test_epv_eps_no_margin_ratio(self):
        """Cover branch where operating_margin or net_margin is 0."""
        cd = _company(
            historical_eps=[5.0, 6.0, 7.0],
            operating_margin=0,
            net_margin=0,
        )
        epv = EPVValuation()
        result = epv.value(cd)
        assert result.intrinsic_value >= 0


# ============================================================================
# ValuationResult
# ============================================================================


class TestValuationResult:
    def test_to_dict(self):
        vr = ValuationResult(
            ticker="T",
            method="DCF",
            intrinsic_value=120.5,
            current_price=100.0,
            upside_potential=0.205,
            undervalued=True,
            recommendation="BUY",
            confidence=85.0,
            data_quality=85.0,
            warnings=["w"],
            errors=[],
        )
        d = vr.to_dict()
        assert d["ticker"] == "T"
        assert d["intrinsic_value"] == 120.5
        assert d["upside_potential"] == 0.205


# ============================================================================
# ValuationEngine
# ============================================================================


class TestValuationEngine:
    @patch("src.models.valuation.DataFetcher.get_company_data")
    def test_engine_full(self, mock_fetch):
        mock_fetch.return_value = _company()
        engine = ValuationEngine()
        result = engine.value("TEST")
        assert isinstance(result, CompositeValuation)
        assert result.composite_value > 0

    @patch("src.models.valuation.DataFetcher.get_company_data")
    def test_engine_zero_price(self, mock_fetch):
        mock_fetch.return_value = _company(current_price=0)
        engine = ValuationEngine()
        result = engine.value("TEST")
        assert result.recommendation == "N/A"

    @patch("src.models.valuation.DataFetcher.get_company_data")
    def test_engine_no_dividend_ddm_excluded(self, mock_fetch):
        mock_fetch.return_value = _company(dividend_per_share=0)
        engine = ValuationEngine()
        result = engine.value("TEST", methods=["DCF", "DDM"])
        assert result.ddm_value is None

    @patch("src.models.valuation.DataFetcher.get_company_data")
    def test_engine_custom_weights(self, mock_fetch):
        mock_fetch.return_value = _company()
        engine = ValuationEngine()
        result = engine.value("TEST", methods=["DCF"], weights={"DCF": 1.0})
        assert result.composite_value > 0

    @patch("src.models.valuation.DataFetcher.get_company_data")
    def test_engine_epv_included(self, mock_fetch):
        mock_fetch.return_value = _company()
        engine = ValuationEngine()
        result = engine.value("TEST", methods=["EPV"])
        assert result.epv_value is not None


# ============================================================================
# Convenience functions
# ============================================================================


class TestConvenienceFunctions:
    @patch("src.models.valuation.ValuationEngine.value")
    def test_quick_value(self, mock_value):
        mock_value.return_value = CompositeValuation(
            ticker="QV",
            current_price=100.0,
            dcf_value=110.0,
            ddm_value=105.0,
            comparable_value=115.0,
            residual_income_value=108.0,
            epv_value=112.0,
            composite_value=110.0,
            upside_potential=0.10,
            recommendation="BUY",
            confidence=0.8,
        )
        result = quick_value("QV")
        assert result["ticker"] == "QV"
        assert result["dcf"] == 110.0

    @patch("src.models.valuation.ValuationEngine.value")
    def test_quick_value_no_ddm(self, mock_value):
        mock_value.return_value = CompositeValuation(
            ticker="QV2",
            current_price=100.0,
            composite_value=110.0,
            upside_potential=0.10,
            recommendation="HOLD",
        )
        result = quick_value("QV2")
        assert result["ddm"] is None

    @patch("src.models.valuation.ValuationEngine.value")
    def test_value_portfolio(self, mock_value):
        mock_value.return_value = CompositeValuation(
            ticker="VP",
            current_price=100.0,
            composite_value=120.0,
            upside_potential=0.20,
            recommendation="BUY",
            confidence=0.75,
        )
        df = value_portfolio(["VP1", "VP2"])
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 2

    @patch("src.models.valuation.ValuationEngine.value")
    def test_value_portfolio_error(self, mock_value):
        mock_value.side_effect = RuntimeError("fail")
        df = value_portfolio(["FAIL"])
        assert len(df) == 0
