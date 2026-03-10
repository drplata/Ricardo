"""Tests for src/api/routes/trading – schemas."""

from __future__ import annotations

from src.api.routes.trading import OrderCreate


class TestCreateOrderRequest:
    def test_market_buy(self):
        r = OrderCreate(
            symbol="AAPL",
            side="buy",
            quantity=10,
            order_type="market",
            portfolio_id="1",
        )
        assert r.symbol == "AAPL"
        assert r.side == "buy"
        assert r.quantity == 10

    def test_limit_sell(self):
        r = OrderCreate(
            symbol="MSFT",
            side="sell",
            quantity=5,
            order_type="limit",
            limit_price=450.0,
            portfolio_id="1",
        )
        assert r.limit_price == 450.0

    def test_stop_order(self):
        r = OrderCreate(
            symbol="GOOGL",
            side="sell",
            quantity=3,
            order_type="stop",
            stop_price=170.0,
            portfolio_id="1",
        )
        assert r.stop_price == 170.0

    def test_time_in_force(self):
        r = OrderCreate(
            symbol="AAPL",
            side="buy",
            quantity=1,
            order_type="market",
            time_in_force="day",
            portfolio_id="1",
        )
        assert r.time_in_force == "day"

    def test_extended_hours(self):
        r = OrderCreate(
            symbol="AAPL",
            side="buy",
            quantity=1,
            order_type="market",
            portfolio_id="1",
            extended_hours=True,
        )
        assert r.extended_hours is True
