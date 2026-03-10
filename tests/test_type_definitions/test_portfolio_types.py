"""Tests for src/type_definitions/portfolio.py — Portfolio class."""

import pytest

from src.type_definitions.portfolio import Portfolio


class TestPortfolioInit:
    def test_basic_construction(self):
        p = Portfolio(initial_capital=10000.0, risk_tolerance=5)
        assert p.initial_capital == 10000.0
        assert p.risk_tolerance == 5
        assert p.assets == []

    @pytest.mark.parametrize(
        "capital,risk",
        [
            (100.0, 1),
            (50000.0, 5),
            (1000000.0, 10),
            (0.01, 1),
            (99999999.0, 10),
        ],
    )
    def test_various_params(self, capital, risk):
        p = Portfolio(initial_capital=capital, risk_tolerance=risk)
        assert p.initial_capital == capital
        assert p.risk_tolerance == risk


class TestAddAsset:
    def test_add_single_asset(self):
        p = Portfolio(10000.0, 5)
        p.add_asset("AAPL", 10, 150.0)
        assert len(p.assets) == 1
        assert p.assets[0]["ticker"] == "AAPL"
        assert p.assets[0]["quantity"] == 10
        assert p.assets[0]["purchase_price"] == 150.0
        assert p.assets[0]["current_price"] is None
        assert p.assets[0]["value"] is None

    def test_add_multiple_assets(self):
        p = Portfolio(50000.0, 7)
        p.add_asset("AAPL", 10, 150.0)
        p.add_asset("MSFT", 20, 300.0)
        p.add_asset("GOOGL", 5, 2500.0)
        assert len(p.assets) == 3

    @pytest.mark.parametrize(
        "ticker,qty,price",
        [
            ("AAPL", 1, 150.0),
            ("BRK.B", 100, 350.50),
            ("NVDA", 50, 500.0),
            ("TSLA", 10, 200.0),
        ],
    )
    def test_add_various_assets(self, ticker, qty, price):
        p = Portfolio(100000.0, 5)
        p.add_asset(ticker, qty, price)
        assert p.assets[0]["ticker"] == ticker
        assert p.assets[0]["quantity"] == qty
        assert p.assets[0]["purchase_price"] == price


class TestUpdateCurrentPrice:
    def test_update_existing_asset(self):
        p = Portfolio(10000.0, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.update_current_price("AAPL", 175.0)
        assert p.assets[0]["current_price"] == 175.0
        assert p.assets[0]["value"] == 1750.0

    def test_update_nonexistent_asset(self):
        p = Portfolio(10000.0, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.update_current_price("MSFT", 300.0)
        assert p.assets[0]["current_price"] is None

    def test_update_first_matching_only(self):
        p = Portfolio(10000.0, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.add_asset("MSFT", 5, 300.0)
        p.update_current_price("AAPL", 200.0)
        assert p.assets[0]["value"] == 2000.0
        assert p.assets[1]["current_price"] is None

    @pytest.mark.parametrize(
        "qty,price,expected",
        [
            (10, 100.0, 1000.0),
            (1, 500.0, 500.0),
            (100, 50.0, 5000.0),
            (0, 200.0, 0.0),
        ],
    )
    def test_value_calculation(self, qty, price, expected):
        p = Portfolio(50000.0, 5)
        p.add_asset("AAPL", qty, 150.0)
        p.update_current_price("AAPL", price)
        assert p.assets[0]["value"] == expected


class TestTotalValue:
    def test_empty_portfolio(self):
        p = Portfolio(10000.0, 5)
        assert p.total_value() == 0.0

    def test_no_prices_updated(self):
        p = Portfolio(10000.0, 5)
        p.add_asset("AAPL", 10, 150.0)
        assert p.total_value() == 0.0

    def test_single_asset(self):
        p = Portfolio(10000.0, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.update_current_price("AAPL", 175.0)
        assert p.total_value() == 1750.0

    def test_multiple_assets(self):
        p = Portfolio(50000.0, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.add_asset("MSFT", 5, 300.0)
        p.update_current_price("AAPL", 200.0)
        p.update_current_price("MSFT", 350.0)
        assert p.total_value() == 2000.0 + 1750.0

    def test_partial_prices_updated(self):
        p = Portfolio(50000.0, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.add_asset("MSFT", 5, 300.0)
        p.update_current_price("AAPL", 200.0)
        # MSFT not updated — value is None
        assert p.total_value() == 2000.0


class TestPortfolioSummary:
    def test_empty_portfolio(self):
        p = Portfolio(10000.0, 5)
        summary = p.portfolio_summary()
        assert summary["initial_capital"] == 10000.0
        assert summary["current_value"] == 0.0
        assert summary["assets"] == []

    def test_with_assets(self):
        p = Portfolio(10000.0, 5)
        p.add_asset("AAPL", 10, 150.0)
        p.update_current_price("AAPL", 175.0)
        summary = p.portfolio_summary()
        assert summary["initial_capital"] == 10000.0
        assert summary["current_value"] == 1750.0
        assert len(summary["assets"]) == 1

    def test_summary_keys(self):
        p = Portfolio(10000.0, 5)
        summary = p.portfolio_summary()
        assert set(summary.keys()) == {"initial_capital", "current_value", "assets"}
