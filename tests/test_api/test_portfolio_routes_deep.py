"""Tests for src/api/routes/portfolios – schemas."""

from __future__ import annotations

import pytest

try:
    from src.api.routes.portfolios import (
        PortfolioCreate,
        PortfolioUpdate,
        PositionAdd,
        PositionRemove,
        RebalanceRequest,
    )

    HAS_SCHEMAS = True
except ImportError:
    HAS_SCHEMAS = False


@pytest.mark.skipif(not HAS_SCHEMAS, reason="Portfolio schemas not importable")
class TestPortfolioCreate:
    def test_valid(self):
        p = PortfolioCreate(
            name="My Portfolio",
            capital=10000.0,
        )
        assert p.name == "My Portfolio"
        assert p.capital == 10000.0

    def test_with_description(self):
        p = PortfolioCreate(
            name="Growth",
            capital=50000.0,
            description="Growth focused portfolio",
        )
        assert p.description == "Growth focused portfolio"

    def test_with_risk(self):
        p = PortfolioCreate(
            name="Conservative",
            capital=25000.0,
            risk_tolerance="low",
        )
        assert p.risk_tolerance == "low"

    def test_min_capital(self):
        p = PortfolioCreate(name="Small", capital=100.0)
        assert p.capital >= 100


@pytest.mark.skipif(not HAS_SCHEMAS, reason="Portfolio schemas not importable")
class TestPortfolioUpdate:
    def test_name_only(self):
        p = PortfolioUpdate(name="Renamed")
        assert p.name == "Renamed"

    def test_description_only(self):
        p = PortfolioUpdate(description="Updated desc")
        assert p.description == "Updated desc"


@pytest.mark.skipif(not HAS_SCHEMAS, reason="Portfolio schemas not importable")
class TestPositionAdd:
    def test_valid(self):
        p = PositionAdd(
            symbol="AAPL",
            quantity=10,
            entry_price=150.0,
        )
        assert p.symbol == "AAPL"
        assert p.quantity == 10

    def test_with_notes(self):
        p = PositionAdd(
            symbol="MSFT",
            quantity=5,
            entry_price=400.0,
            notes="Long term hold",
        )
        assert p.notes == "Long term hold"


@pytest.mark.skipif(not HAS_SCHEMAS, reason="Portfolio schemas not importable")
class TestPositionRemove:
    def test_full_remove(self):
        p = PositionRemove(symbol="AAPL")
        assert p.symbol == "AAPL"

    def test_partial_remove(self):
        p = PositionRemove(symbol="AAPL", quantity=5)
        assert p.quantity == 5


@pytest.mark.skipif(not HAS_SCHEMAS, reason="Portfolio schemas not importable")
class TestRebalanceRequest:
    def test_valid(self):
        r = RebalanceRequest(
            target_allocation={"AAPL": 50, "MSFT": 50},
        )
        assert r.target_allocation["AAPL"] == 50

    def test_with_strategy(self):
        r = RebalanceRequest(
            target_allocation={"AAPL": 60, "GOOGL": 40},
            use_strategy="value_investing",
        )
        assert r.use_strategy == "value_investing"
