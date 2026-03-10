"""Tests for market_service – pure-logic paths (no API calls)."""

import asyncio
from datetime import UTC, datetime
from unittest.mock import patch

from src.services.market_service import MarketService, get_market_service


class TestMarketServiceInit:
    def test_indices_defined(self):
        svc = MarketService()
        assert "SPY" in svc.INDICES
        assert "QQQ" in svc.INDICES

    def test_sectors_defined(self):
        svc = MarketService()
        assert "XLK" in svc.SECTORS
        assert svc.SECTORS["XLK"] == "Technology"

    def test_cache_ttl(self):
        svc = MarketService()
        assert svc._cache_ttl == 60


class TestIsMarketOpen:
    def test_weekend_closed(self):
        svc = MarketService()
        # Saturday 12:00 UTC → Eastern 7:00 AM Saturday
        with patch("src.services.market_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2025, 1, 25, 17, 0, 0, tzinfo=UTC)  # Saturday
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
            result = svc.is_market_open()
        assert result is False


class TestFallbackQuote:
    def test_known_symbol(self):
        svc = MarketService()
        q = svc._get_fallback_quote("AAPL")
        assert q["symbol"] == "AAPL"
        assert q["price"] == 185.00
        assert q["fallback"] is True

    def test_unknown_symbol(self):
        svc = MarketService()
        q = svc._get_fallback_quote("ZZZZ")
        assert q["price"] == 100.00
        assert q["fallback"] is True

    def test_index_etf(self):
        svc = MarketService()
        q = svc._get_fallback_quote("SPY")
        assert q["price"] == 520.00


class TestFallbackHistory:
    def test_1d_points(self):
        svc = MarketService()
        hist = svc._get_fallback_history("AAPL", "1D")
        assert len(hist) == 78
        assert "date" in hist[0]
        assert hist[0]["fallback"] is True

    def test_1y_points(self):
        svc = MarketService()
        hist = svc._get_fallback_history("SPY", "1Y")
        assert len(hist) == 252

    def test_base_price_spy(self):
        svc = MarketService()
        hist = svc._get_fallback_history("SPY", "3M")
        # Prices should be around 520
        assert hist[0]["close"] > 400


class TestMarketHours:
    def test_market_hours(self):
        svc = MarketService()
        hours = svc.get_market_hours()
        assert hours["regular_session"]["open"] == "09:30"
        assert hours["regular_session"]["close"] == "16:00"
        assert hours["pre_market"]["open"] == "04:00"


class TestGetMarketService:
    def test_returns_instance(self):
        svc = get_market_service()
        assert isinstance(svc, MarketService)


class TestQuoteCache:
    def test_cached_quote_returned(self):
        svc = MarketService()
        cached_data = {"symbol": "TEST", "price": 99.0}
        svc._cache["quote_TEST"] = (datetime.now(UTC), cached_data)

        loop = asyncio.new_event_loop()
        result = loop.run_until_complete(svc.get_quote("TEST"))
        loop.close()
        assert result["price"] == 99.0
