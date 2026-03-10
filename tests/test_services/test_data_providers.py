"""Tests for data_providers – StockDataProvider logic."""

from unittest.mock import MagicMock, patch

from src.services.data_providers import StockDataProvider, get_data_provider


class TestStockDataProviderInit:
    def test_no_fmp_key(self):
        with patch("src.services.data_providers.FMP_API_KEY", ""):
            provider = StockDataProvider()
        assert provider.prefer_fmp is False
        assert provider.fmp_only is False

    def test_with_fmp_key(self):
        with patch("src.services.data_providers.FMP_API_KEY", "test_key"):
            provider = StockDataProvider()
        assert provider.fmp_only is True


class TestFetchYfinance:
    def test_fetch_yfinance_returns_dict(self):
        provider = StockDataProvider(use_fmp_fallback=False, prefer_fmp=False, fmp_only=False)
        with patch("yfinance.Ticker") as mock_ticker:
            mock_info = {
                "longName": "Test Corp",
                "sector": "Tech",
                "currentPrice": 150.0,
                "trailingPE": 25.0,
                "returnOnEquity": 0.15,
                "grossMargins": 0.4,
                "debtToEquity": 0.5,
                "dividendYield": 0.02,
                "beta": 1.1,
                "marketCap": 1e12,
            }
            mock_ticker.return_value.info = mock_info
            # Patch _try_normalizer to return None (no DB)
            with patch("src.services.data_providers._try_normalizer", return_value=None):
                data = provider._fetch_yfinance("TEST")

        assert data["company_name"] == "Test Corp"
        assert data["pe_ratio"] == 25.0
        assert data["roe"] == 0.15
        assert data["beta"] == 1.1
        assert data["source"] == "yfinance"

    def test_fetch_yfinance_empty_info(self):
        provider = StockDataProvider(use_fmp_fallback=False, prefer_fmp=False, fmp_only=False)
        with patch("yfinance.Ticker") as mock_ticker:
            mock_ticker.return_value.info = {}
            with patch("src.services.data_providers._try_normalizer", return_value=None):
                data = provider._fetch_yfinance("NONE")
        assert data["ticker"] == "NONE"
        assert data["pe_ratio"] is None


class TestFetchFMP:
    def test_fetch_fmp_no_key(self):
        provider = StockDataProvider()
        with patch("src.services.data_providers.FMP_API_KEY", ""):
            data = provider._fetch_fmp("AAPL")
        assert data.get("source") == "fmp"
        assert data.get("pe_ratio") is None  # no data without key

    @patch("requests.get")
    def test_fetch_fmp_with_data(self, mock_get):
        """Mock all FMP endpoints."""
        provider = StockDataProvider()

        def side_effect(url, **kwargs):
            resp = MagicMock()
            resp.status_code = 200
            if "profile" in url:
                resp.json.return_value = [
                    {
                        "companyName": "Apple",
                        "sector": "Tech",
                        "price": 185,
                        "marketCap": 3e12,
                        "beta": 1.2,
                    }
                ]
            elif "key-metrics" in url:
                resp.json.return_value = [{"currentRatio": 1.5, "returnOnEquity": 0.25}]
            elif "ratios" in url:
                resp.json.return_value = [
                    {
                        "priceToEarningsRatio": 28,
                        "grossProfitMargin": 0.45,
                        "debtToEquityRatio": 1.8,
                    }
                ]
            elif "financial-growth" in url:
                resp.json.return_value = [{"revenueGrowth": 0.08}]
            else:
                resp.json.return_value = []
            return resp

        mock_get.side_effect = side_effect

        with patch("src.services.data_providers.FMP_API_KEY", "fake_key"):
            with patch("src.services.data_providers._try_normalizer", return_value=None):
                data = provider._fetch_fmp("AAPL")

        assert data["company_name"] == "Apple"
        assert data["pe_ratio"] == 28
        assert data["revenue_growth"] == 0.08


class TestGetBulkFundamentals:
    def test_bulk_returns_dict(self):
        provider = StockDataProvider()
        with patch.object(provider, "get_stock_fundamentals", return_value={"pe_ratio": 20}):
            result = provider.get_bulk_fundamentals(["AAPL", "MSFT"])
        assert "AAPL" in result
        assert "MSFT" in result

    def test_bulk_handles_error(self):
        provider = StockDataProvider()
        with patch.object(provider, "get_stock_fundamentals", side_effect=Exception("fail")):
            result = provider.get_bulk_fundamentals(["FAIL"])
        assert "error" in result["FAIL"]


class TestGetDataProvider:
    def test_singleton(self):
        p = get_data_provider()
        assert p.__class__.__name__ == "StockDataProvider"
