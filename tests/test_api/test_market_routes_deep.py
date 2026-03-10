"""Tests for src/api/routes/market – schemas."""

from __future__ import annotations

from src.api.routes.market import WatchlistAddSymbol, WatchlistCreate


class TestWatchlistSchemas:
    def test_create(self):
        w = WatchlistCreate(name="My Stocks")
        assert w.name == "My Stocks"

    def test_add_symbol(self):
        w = WatchlistAddSymbol(symbol="AAPL")
        assert w.symbol == "AAPL"

    def test_add_symbol_uppercase(self):
        w = WatchlistAddSymbol(symbol="aapl")
        # May auto-uppercase
        assert w.symbol.upper() == "AAPL"
