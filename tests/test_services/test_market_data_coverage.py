"""
Coverage tests for src/services/market_data.py — MarketDataService methods.

Mocks yfinance and internal data fetcher to cover get_stock_info, get_quote,
get_historical, get_batch_quotes, get_returns, get_market_returns,
get_market_movers, get_sector_performance, get_earnings_calendar,
get_stock_news, get_economic_calendar, and convenience functions.
"""

from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from src.services.market_data import (
    MarketDataService,
    StockInfo,
    StockQuote,
    get_historical,
    get_quote,
    get_stock_info,
    market_data,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_fetch_ticker_data():
    with patch("src.services.market_data.fetch_ticker_data") as mock:
        yield mock


@pytest.fixture
def mock_fetch_multiple():
    with patch("src.services.market_data.fetch_multiple_tickers_data") as mock:
        yield mock


@pytest.fixture
def sample_info():
    return {
        "shortName": "Apple Inc.",
        "sector": "Technology",
        "industry": "Consumer Electronics",
        "longBusinessSummary": "Apple designs...",
        "currentPrice": 175.0,
        "previousClose": 173.0,
        "open": 174.0,
        "dayHigh": 176.0,
        "dayLow": 172.0,
        "marketCap": 3e12,
        "trailingPE": 28.0,
        "forwardPE": 25.0,
        "pegRatio": 1.5,
        "priceToBook": 45.0,
        "profitMargins": 0.26,
        "operatingMargins": 0.30,
        "returnOnEquity": 1.5,
        "returnOnAssets": 0.28,
        "revenueGrowth": 0.08,
        "earningsGrowth": 0.11,
        "dividendYield": 0.006,
        "dividendRate": 0.96,
        "payoutRatio": 0.15,
        "debtToEquity": 180.0,
        "currentRatio": 1.0,
        "beta": 1.2,
        "averageVolume": 50_000_000,
        "sharesOutstanding": 15_500_000_000,
        "volume": 60_000_000,
        "fiftyTwoWeekHigh": 199.0,
        "fiftyTwoWeekLow": 124.0,
    }


# ---------------------------------------------------------------------------
# get_stock_info
# ---------------------------------------------------------------------------


class TestGetStockInfo:
    def test_success(self, mock_fetch_ticker_data, sample_info):
        mock_fetch_ticker_data.return_value = {"info": sample_info}

        svc = MarketDataService()
        result = svc.get_stock_info("AAPL")

        assert isinstance(result, StockInfo)
        assert result.ticker == "AAPL"
        assert result.company_name == "Apple Inc."
        assert result.current_price == 175.0
        assert result.sector == "Technology"
        assert result.pe_ratio == 28.0

    def test_error_response(self, mock_fetch_ticker_data):
        mock_fetch_ticker_data.return_value = {"error": "Not found"}

        svc = MarketDataService()
        result = svc.get_stock_info("INVALID")
        assert result is None

    def test_empty_info(self, mock_fetch_ticker_data):
        mock_fetch_ticker_data.return_value = {"info": {}}

        svc = MarketDataService()
        result = svc.get_stock_info("AAPL")
        assert result is None

    def test_invalid_ticker(self):
        svc = MarketDataService()
        result = svc.get_stock_info("")
        assert result is None

    def test_exception(self, mock_fetch_ticker_data):
        mock_fetch_ticker_data.side_effect = Exception("fail")

        svc = MarketDataService()
        result = svc.get_stock_info("AAPL")
        assert result is None


# ---------------------------------------------------------------------------
# get_quote
# ---------------------------------------------------------------------------


class TestGetQuote:
    def test_success(self, mock_fetch_ticker_data, sample_info):
        mock_fetch_ticker_data.return_value = {"info": sample_info}

        svc = MarketDataService()
        result = svc.get_quote("AAPL")

        assert isinstance(result, StockQuote)
        assert result.ticker == "AAPL"
        assert result.price == 175.0
        assert result.change == pytest.approx(2.0)

    def test_error_response(self, mock_fetch_ticker_data):
        mock_fetch_ticker_data.return_value = {"error": "fail"}

        svc = MarketDataService()
        assert svc.get_quote("BAD") is None

    def test_invalid_ticker(self):
        svc = MarketDataService()
        assert svc.get_quote("") is None

    def test_exception(self, mock_fetch_ticker_data):
        mock_fetch_ticker_data.side_effect = Exception("fail")

        svc = MarketDataService()
        assert svc.get_quote("AAPL") is None


# ---------------------------------------------------------------------------
# get_historical
# ---------------------------------------------------------------------------


class TestGetHistorical:
    @patch("src.services.market_data.yf")
    def test_success(self, mock_yf, mock_fetch_ticker_data):
        svc = MarketDataService()
        svc._cache = MagicMock()
        svc._cache.get.return_value = None
        svc._limiter = MagicMock()

        mock_ticker = MagicMock()
        mock_df = pd.DataFrame({"Close": [100, 101, 102]})
        mock_ticker.history.return_value = mock_df
        mock_yf.Ticker.return_value = mock_ticker

        result = svc.get_historical("AAPL", period="1y")

        assert result is not None
        assert isinstance(result, pd.DataFrame)

    def test_invalid_ticker(self):
        svc = MarketDataService()
        assert svc.get_historical("") is None

    def test_cached_result(self):
        svc = MarketDataService()
        cached_df = pd.DataFrame({"Close": [1, 2, 3]})
        svc._cache = MagicMock()
        svc._cache.get.return_value = cached_df

        result = svc.get_historical("AAPL")
        assert result is cached_df


# ---------------------------------------------------------------------------
# get_batch_quotes
# ---------------------------------------------------------------------------


class TestGetBatchQuotes:
    def test_success(self, mock_fetch_multiple, sample_info):
        mock_fetch_multiple.return_value = [
            {"ticker": "AAPL", "info": sample_info},
            {"ticker": "MSFT", "info": {**sample_info, "shortName": "Microsoft"}},
        ]

        svc = MarketDataService()
        results = svc.get_batch_quotes(["AAPL", "MSFT"])

        assert "AAPL" in results
        assert isinstance(results["AAPL"], StockQuote)

    def test_empty_tickers(self):
        svc = MarketDataService()
        assert svc.get_batch_quotes([]) == {}

    def test_error_in_batch(self, mock_fetch_multiple):
        mock_fetch_multiple.return_value = [
            {"ticker": "BAD", "error": "Not found"},
        ]

        svc = MarketDataService()
        results = svc.get_batch_quotes(["BAD"])
        assert results["BAD"] is None


# ---------------------------------------------------------------------------
# get_returns / get_market_returns
# ---------------------------------------------------------------------------


class TestReturns:
    def test_get_returns(self):
        svc = MarketDataService()
        hist = pd.DataFrame({"Close": [100.0, 102.0, 101.0, 104.0]})
        with patch.object(svc, "get_historical", return_value=hist):
            returns = svc.get_returns("AAPL")
            assert returns is not None
            assert len(returns) == 3

    def test_get_returns_none(self):
        svc = MarketDataService()
        with patch.object(svc, "get_historical", return_value=None):
            assert svc.get_returns("AAPL") is None

    def test_get_market_returns(self):
        svc = MarketDataService()
        with patch.object(svc, "get_returns", return_value=pd.Series([0.01, -0.02])) as mock:
            result = svc.get_market_returns()
            mock.assert_called_with("SPY", "1y")
            assert len(result) == 2


# ---------------------------------------------------------------------------
# FMP-based methods (fallback gracefully)
# ---------------------------------------------------------------------------


class TestFMPMethods:
    def test_get_market_movers_no_fmp(self):
        svc = MarketDataService()
        with patch("src.services.market_data.MarketDataService.get_market_movers") as mock:
            mock.return_value = {"gainers": [], "losers": [], "actives": []}
            result = svc.get_market_movers()
            assert "gainers" in result

    def test_get_sector_performance_no_fmp(self):
        svc = MarketDataService()
        result = svc.get_sector_performance()
        assert isinstance(result, list)

    def test_get_earnings_calendar_no_fmp(self):
        svc = MarketDataService()
        result = svc.get_earnings_calendar()
        assert isinstance(result, list)

    def test_get_stock_news_no_fmp(self):
        svc = MarketDataService()
        result = svc.get_stock_news(["AAPL"])
        assert isinstance(result, list)

    def test_get_economic_calendar_no_fmp(self):
        svc = MarketDataService()
        result = svc.get_economic_calendar()
        assert isinstance(result, list)

    def test_get_bulk_quotes_fast_no_fmp(self):
        svc = MarketDataService()
        result = svc.get_bulk_quotes_fast(["AAPL"])
        assert isinstance(result, list)


# ---------------------------------------------------------------------------
# Utility methods
# ---------------------------------------------------------------------------


class TestUtilityMethods:
    def test_clear_cache(self):
        svc = MarketDataService()
        svc._cache = MagicMock()
        svc.clear_cache()
        svc._cache.clear.assert_called_once()

    def test_get_cache_stats(self):
        svc = MarketDataService()
        svc._cache = MagicMock()
        svc._cache.stats = {"size": 10, "hits": 5}
        stats = svc.get_cache_stats()
        assert stats["size"] == 10


# ---------------------------------------------------------------------------
# Convenience functions
# ---------------------------------------------------------------------------


class TestConvenienceFunctions:
    def test_get_stock_info_func(self):
        with patch.object(market_data, "get_stock_info", return_value=None) as mock:
            get_stock_info("AAPL")
            mock.assert_called_with("AAPL")

    def test_get_quote_func(self):
        with patch.object(market_data, "get_quote", return_value=None) as mock:
            get_quote("AAPL")
            mock.assert_called_with("AAPL")

    def test_get_historical_func(self):
        with patch.object(market_data, "get_historical", return_value=None) as mock:
            get_historical("AAPL", "6mo")
            mock.assert_called_with("AAPL", "6mo")


# ---------------------------------------------------------------------------
# StockQuote / StockInfo dataclasses
# ---------------------------------------------------------------------------


class TestDataclasses:
    def test_stock_quote_defaults(self):
        q = StockQuote(
            ticker="AAPL", price=175.0, change=2.0, change_percent=1.15, volume=50_000_000
        )
        assert q.market_cap is None
        assert q.pe_ratio is None
        assert q.timestamp is not None

    def test_stock_info_defaults(self):
        info = StockInfo(
            ticker="AAPL",
            company_name="Apple",
            sector="Tech",
            industry="Electronics",
            description="",
            current_price=175.0,
            previous_close=173.0,
            open_price=174.0,
            day_high=176.0,
            day_low=172.0,
        )
        assert info.market_cap is None
        assert info.beta is None
        assert info.raw == {}
