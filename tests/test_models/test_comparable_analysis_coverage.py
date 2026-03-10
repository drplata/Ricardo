"""
Coverage tests for src/models/comparable_analysis.py — deep coverage.

Covers ComparableCompanyAnalysis methods that touch yfinance (mocked),
the analyze() pipeline, and the legacy wrapper function.
"""

from unittest.mock import MagicMock, patch

import pytest

from src.models.comparable_analysis import (
    ComparableCompanyAnalysis,
    ComparableResult,
    PeerMetrics,
    comparable_analysis,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_yf_ticker():
    """Create a mock yfinance Ticker with standard info."""
    mock = MagicMock()
    mock.info = {
        "shortName": "Apple Inc.",
        "sector": "Technology",
        "industry": "Consumer Electronics",
        "marketCap": 3e12,
        "trailingPE": 28.0,
        "forwardPE": 25.0,
        "priceToBook": 45.0,
        "priceToSalesTrailing12Months": 8.5,
        "enterpriseToEbitda": 22.0,
        "enterpriseToRevenue": 7.5,
        "pegRatio": 1.5,
        "profitMargins": 0.26,
        "operatingMargins": 0.30,
        "returnOnEquity": 1.50,
        "returnOnAssets": 0.28,
        "revenueGrowth": 0.08,
        "earningsGrowth": 0.11,
        "currentPrice": 175.0,
        "trailingEps": 6.5,
        "bookValue": 4.0,
        "totalRevenue": 383e9,
        "ebitda": 130e9,
        "totalDebt": 110e9,
        "totalCash": 62e9,
        "sharesOutstanding": 15.5e9,
    }
    hist = MagicMock()
    hist.empty = False
    hist.__getitem__ = MagicMock(
        return_value=MagicMock(iloc=MagicMock(__getitem__=lambda s, i: 175.0))
    )
    mock.history.return_value = hist
    return mock


@pytest.fixture
def peer_info_factory():
    """Factory for creating peer ticker info dicts."""

    def _make(ticker, pe=25.0, mcap=2e12):
        return {
            "shortName": ticker,
            "marketCap": mcap,
            "trailingPE": pe,
            "forwardPE": pe - 2,
            "priceToBook": 10.0,
            "priceToSalesTrailing12Months": 7.0,
            "enterpriseToEbitda": 20.0,
            "enterpriseToRevenue": 6.0,
            "pegRatio": 1.3,
            "profitMargins": 0.22,
            "operatingMargins": 0.28,
            "returnOnEquity": 0.40,
            "returnOnAssets": 0.15,
            "revenueGrowth": 0.06,
            "earningsGrowth": 0.09,
        }

    return _make


# ---------------------------------------------------------------------------
# fetch_company_metrics
# ---------------------------------------------------------------------------


class TestFetchCompanyMetrics:
    @patch.object(ComparableCompanyAnalysis, "_get_stock")
    def test_fetches_all_metrics(self, mock_get_stock, mock_yf_ticker):
        mock_get_stock.return_value = mock_yf_ticker
        cca = ComparableCompanyAnalysis("AAPL")
        metrics = cca.fetch_company_metrics("MSFT")

        assert metrics.ticker == "MSFT"
        assert metrics.market_cap > 0
        assert metrics.pe_ratio == 28.0
        assert metrics.profit_margin == 0.26
        assert metrics.revenue_growth == 0.08

    @patch.object(ComparableCompanyAnalysis, "_get_stock")
    def test_handles_missing_values(self, mock_get_stock):
        mock_stock = MagicMock()
        mock_stock.info = {"shortName": "Test", "marketCap": 1e12}
        mock_get_stock.return_value = mock_stock

        cca = ComparableCompanyAnalysis("AAPL")
        metrics = cca.fetch_company_metrics("TEST")

        assert metrics.pe_ratio is None
        assert metrics.market_cap == 1e12


# ---------------------------------------------------------------------------
# calculate_implied_values — deeper coverage
# ---------------------------------------------------------------------------


class TestImpliedValuesDeep:
    def test_ps_value(self):
        cca = ComparableCompanyAnalysis("AAPL")
        target_info = {
            "totalRevenue": 383e9,
            "sharesOutstanding": 15.5e9,
        }
        peer_medians = {"ps_ratio": 8.0}
        implied = cca.calculate_implied_values(target_info, peer_medians)
        expected = (383e9 / 15.5e9) * 8.0
        assert "ps_value" in implied
        assert implied["ps_value"] == pytest.approx(expected, rel=0.01)

    def test_ev_revenue_value(self):
        cca = ComparableCompanyAnalysis("AAPL")
        target_info = {
            "totalRevenue": 383e9,
            "totalDebt": 110e9,
            "totalCash": 62e9,
            "sharesOutstanding": 15.5e9,
        }
        peer_medians = {"ev_revenue": 7.0}
        implied = cca.calculate_implied_values(target_info, peer_medians)
        implied_ev = 383e9 * 7.0
        implied_equity = implied_ev - 110e9 + 62e9
        expected = implied_equity / 15.5e9
        assert "ev_revenue_value" in implied
        assert implied["ev_revenue_value"] == pytest.approx(expected, rel=0.01)

    def test_no_eps_returns_empty_pe(self):
        cca = ComparableCompanyAnalysis("AAPL")
        target_info = {"trailingEps": 0, "sharesOutstanding": 15e9}
        peer_medians = {"pe_ratio": 25.0}
        implied = cca.calculate_implied_values(target_info, peer_medians)
        assert "pe_value" not in implied

    def test_no_revenue_no_ps(self):
        cca = ComparableCompanyAnalysis("AAPL")
        target_info = {"sharesOutstanding": 15e9}
        peer_medians = {"ps_ratio": 8.0}
        implied = cca.calculate_implied_values(target_info, peer_medians)
        assert "ps_value" not in implied


# ---------------------------------------------------------------------------
# auto_select_peers
# ---------------------------------------------------------------------------


class TestAutoSelectPeers:
    @patch.object(ComparableCompanyAnalysis, "_get_stock")
    @patch.object(ComparableCompanyAnalysis, "_get_target_info")
    def test_auto_select_tech_peers(self, mock_target_info, mock_get_stock):
        mock_target_info.return_value = {
            "sector": "Technology",
            "industry": "Consumer Electronics",
            "marketCap": 3e12,
        }

        # Mock peer stocks with market caps within 3x range
        def make_peer(mcap):
            m = MagicMock()
            m.info = {"marketCap": mcap}
            return m

        mock_get_stock.side_effect = lambda t: make_peer(2e12)

        cca = ComparableCompanyAnalysis("AAPL")
        peers = cca.auto_select_peers(max_peers=3)
        assert len(peers) <= 3
        assert "AAPL" not in peers

    @patch.object(ComparableCompanyAnalysis, "_get_stock")
    @patch.object(ComparableCompanyAnalysis, "_get_target_info")
    def test_auto_select_unknown_sector(self, mock_target_info, mock_get_stock):
        mock_target_info.return_value = {
            "sector": "UnknownSector",
            "industry": "Unknown",
            "marketCap": 1e12,
        }
        cca = ComparableCompanyAnalysis("XYZ")
        peers = cca.auto_select_peers()
        assert isinstance(peers, list)


# ---------------------------------------------------------------------------
# analyze() — full pipeline
# ---------------------------------------------------------------------------


class TestAnalyze:
    @patch.object(ComparableCompanyAnalysis, "_get_stock")
    @patch.object(ComparableCompanyAnalysis, "_get_target_info")
    def test_analyze_full_pipeline(self, mock_target_info, mock_get_stock, mock_yf_ticker):
        target_info = mock_yf_ticker.info.copy()
        mock_target_info.return_value = target_info

        cca = ComparableCompanyAnalysis("AAPL", ["MSFT", "GOOGL", "META"])
        cca._target_stock = mock_yf_ticker

        def make_peer_stock(ticker):
            m = MagicMock()
            m.info = {
                "shortName": ticker,
                "marketCap": 2e12,
                "trailingPE": 25.0,
                "forwardPE": 23.0,
                "priceToBook": 10.0,
                "enterpriseToEbitda": 20.0,
                "profitMargins": 0.22,
                "returnOnEquity": 0.35,
            }
            return m

        mock_get_stock.side_effect = make_peer_stock

        result = cca.analyze()

        assert isinstance(result, ComparableResult)
        assert result.ticker == "AAPL"
        assert result.peer_count >= 2
        assert result.confidence >= 0

    @patch.object(ComparableCompanyAnalysis, "_get_target_info")
    def test_analyze_no_peers_found(self, mock_target_info):
        mock_target_info.return_value = {
            "sector": "Unknown",
            "marketCap": 1e12,
        }

        cca = ComparableCompanyAnalysis("XYZ")
        cca._target_stock = MagicMock()
        hist_mock = MagicMock()
        hist_mock.empty = True
        cca._target_stock.history.return_value = hist_mock

        result = cca.analyze()

        assert result.confidence == 0
        assert len(result.errors) > 0

    @patch.object(ComparableCompanyAnalysis, "_get_target_info")
    def test_analyze_exception(self, mock_target_info):
        mock_target_info.side_effect = Exception("API error")

        cca = ComparableCompanyAnalysis("FAIL")
        result = cca.analyze()

        assert result.confidence == 0


# ---------------------------------------------------------------------------
# _calculate_confidence — edge cases
# ---------------------------------------------------------------------------


class TestConfidenceEdgeCases:
    def test_high_variance_reduces_confidence(self):
        cca = ComparableCompanyAnalysis("AAPL")
        peers = [PeerMetrics(ticker=f"T{i}", name=f"T{i}", market_cap=1e12) for i in range(5)]
        # Implied values with high variance
        implied = {"pe_value": 100.0, "pb_value": 300.0, "ev_ebitda_value": 500.0}
        conf = cca._calculate_confidence(peers, implied, [], [])
        assert conf < 90

    def test_errors_reduce_confidence(self):
        cca = ComparableCompanyAnalysis("AAPL")
        peers = [PeerMetrics(ticker=f"T{i}", name=f"T{i}", market_cap=1e12) for i in range(5)]
        implied = {"pe_value": 180.0, "pb_value": 175.0, "ev_ebitda_value": 185.0}
        conf = cca._calculate_confidence(peers, implied, ["error1", "error2"], [])
        assert conf < 70

    def test_confidence_floor_at_zero(self):
        cca = ComparableCompanyAnalysis("AAPL")
        peers = []
        implied = {}
        conf = cca._calculate_confidence(
            peers, implied, ["e1", "e2", "e3", "e4", "e5"], ["w1", "w2"]
        )
        assert conf == 0


# ---------------------------------------------------------------------------
# Legacy comparable_analysis wrapper
# ---------------------------------------------------------------------------


class TestLegacyComparableAnalysis:
    @patch.object(ComparableCompanyAnalysis, "analyze")
    def test_legacy_wrapper(self, mock_analyze):
        mock_result = ComparableResult(
            ticker="AAPL",
            current_price=175.0,
            target_metrics={"pe_ratio": 28.0},
            peer_mean={"pe_ratio": 25.0},
            peer_median={"pe_ratio": 24.5},
            implied_values={"pe_value": 160.0},
            fair_value_mid=165.0,
            undervalued=False,
        )
        mock_analyze.return_value = mock_result

        result = comparable_analysis("AAPL", ["MSFT", "GOOGL"])

        assert "Fair Value" in result
        assert result["Fair Value"] == 165.0
        assert result["Current Price"] == 175.0
        assert result["Undervalued"] is False


# ---------------------------------------------------------------------------
# premium_discount with more coverage
# ---------------------------------------------------------------------------


class TestPremiumDiscountDeep:
    def test_no_peer_val_skips(self):
        cca = ComparableCompanyAnalysis("AAPL")
        target = {"pe_ratio": 28.0}
        peer_medians = {"pe_ratio": 0}  # zero peer val
        pd_dict = cca.calculate_premium_discount(target, peer_medians)
        assert "pe_ratio" not in pd_dict

    def test_no_target_val_skips(self):
        cca = ComparableCompanyAnalysis("AAPL")
        target = {"pe_ratio": None}
        peer_medians = {"pe_ratio": 25.0}
        pd_dict = cca.calculate_premium_discount(target, peer_medians)
        assert "pe_ratio" not in pd_dict
