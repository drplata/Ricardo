"""Tests for src/api/routes/market – Schemas + constants."""

from __future__ import annotations

import pytest

from src.api.routes.market import (
    CACHE_TTL_OVERVIEW,
    CACHE_TTL_QUOTES,
    WatchlistAddSymbol,
    WatchlistCreate,
)

# ── Constants ────────────────────────────────────────────────


class TestMarketConstants:
    def test_cache_ttl_quotes(self):
        assert CACHE_TTL_QUOTES == 300

    def test_cache_ttl_overview(self):
        assert CACHE_TTL_OVERVIEW == 60


# ── WatchlistCreate ──────────────────────────────────────────


class TestWatchlistCreate:
    def test_valid(self):
        w = WatchlistCreate(name="My Watchlist")
        assert w.name == "My Watchlist"
        assert w.description is None

    def test_with_description(self):
        w = WatchlistCreate(name="Tech", description="Tech stocks I follow")
        assert w.description == "Tech stocks I follow"

    def test_empty_name_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchlistCreate(name="")

    def test_long_name_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchlistCreate(name="X" * 101)


# ── WatchlistAddSymbol ───────────────────────────────────────


class TestWatchlistAddSymbol:
    def test_valid(self):
        w = WatchlistAddSymbol(symbol="AAPL")
        assert w.symbol == "AAPL"
        assert w.notes is None
        assert w.alert_price_above is None
        assert w.alert_price_below is None

    def test_with_alerts(self):
        w = WatchlistAddSymbol(
            symbol="MSFT",
            alert_price_above=500.0,
            alert_price_below=300.0,
            notes="Watch for earnings",
        )
        assert w.alert_price_above == 500.0
        assert w.alert_price_below == 300.0

    def test_empty_symbol_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchlistAddSymbol(symbol="")

    def test_long_symbol_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchlistAddSymbol(symbol="A" * 11)

    def test_zero_price_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchlistAddSymbol(symbol="AAPL", alert_price_above=0)

    def test_negative_price_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WatchlistAddSymbol(symbol="AAPL", alert_price_below=-10)
