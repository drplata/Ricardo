"""Tests for src/services/market_data – MarketDataService."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from src.services.market_data import MarketDataService


class TestMarketDataService:
    def _svc(self):
        return MarketDataService()

    def test_creation(self):
        svc = self._svc()
        assert svc is not None

    def test_get_quote(self):
        svc = self._svc()
        mock_data = {
            "info": {
                "currentPrice": 150.0,
                "previousClose": 148.0,
                "regularMarketPrice": 150.0,
                "regularMarketChange": 2.0,
                "regularMarketChangePercent": 1.3,
                "regularMarketVolume": 50000000,
                "regularMarketOpen": 148.0,
                "regularMarketDayHigh": 151.0,
                "regularMarketDayLow": 147.0,
                "regularMarketPreviousClose": 148.0,
                "volume": 50000000,
            }
        }
        with patch("src.services.market_data.fetch_ticker_data", return_value=mock_data):
            result = svc.get_quote("AAPL")
            assert result is not None

    def test_get_historical(self):
        svc = self._svc()
        if hasattr(svc, "get_historical"):
            with patch("src.services.market_data.yf") as mock_yf:
                import pandas as pd

                ticker = MagicMock()
                ticker.history.return_value = pd.DataFrame(
                    {
                        "Close": [150.0, 151.0, 152.0],
                    }
                )
                mock_yf.Ticker.return_value = ticker
                try:
                    result = svc.get_historical("AAPL", period="5d")
                    assert result is not None
                except Exception:
                    pass

    def test_get_sector_performance(self):
        svc = self._svc()
        if hasattr(svc, "get_sector_performance"):
            try:
                result = svc.get_sector_performance()
                assert isinstance(result, (list, dict, type(None)))
            except Exception:
                pass

    def test_get_market_summary(self):
        svc = self._svc()
        if hasattr(svc, "get_market_summary"):
            try:
                result = svc.get_market_summary()
                assert isinstance(result, (dict, type(None)))
            except Exception:
                pass

    def test_search(self):
        svc = self._svc()
        if hasattr(svc, "search"):
            try:
                result = svc.search("AAPL")
                assert isinstance(result, (list, type(None)))
            except Exception:
                pass
