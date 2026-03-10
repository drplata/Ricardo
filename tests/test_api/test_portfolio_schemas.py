"""Tests for src/api/routes/portfolios – Pydantic schema validation."""

from __future__ import annotations

import pytest

from src.api.routes.portfolios import (
    PortfolioCreate,
    PortfolioUpdate,
    PositionAdd,
    PositionRemove,
    RebalanceRequest,
)

# ── PortfolioCreate ──────────────────────────────────────────


class TestPortfolioCreate:
    def test_valid(self):
        p = PortfolioCreate(name="Growth", capital=10000.0)
        assert p.name == "Growth"
        assert p.capital == 10000.0
        assert p.description is None
        assert p.risk_tolerance is None

    def test_with_all_fields(self):
        p = PortfolioCreate(
            name="Income",
            description="Dividend-focused portfolio",
            capital=50000.0,
            risk_tolerance="conservative",
        )
        assert p.description == "Dividend-focused portfolio"
        assert p.risk_tolerance == "conservative"

    def test_empty_name_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PortfolioCreate(name="", capital=1000.0)

    def test_name_too_long(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PortfolioCreate(name="X" * 101, capital=1000.0)

    def test_capital_too_low(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PortfolioCreate(name="Test", capital=50.0)

    def test_capital_too_high(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PortfolioCreate(name="Test", capital=200_000_000)

    def test_min_capital(self):
        p = PortfolioCreate(name="Min", capital=100.0)
        assert p.capital == 100.0


# ── PortfolioUpdate ──────────────────────────────────────────


class TestPortfolioUpdate:
    def test_all_none(self):
        p = PortfolioUpdate()
        assert p.name is None
        assert p.description is None
        assert p.risk_tolerance is None
        assert p.is_active is None

    def test_partial_update(self):
        p = PortfolioUpdate(name="Renamed", is_active=False)
        assert p.name == "Renamed"
        assert p.is_active is False

    def test_empty_name_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PortfolioUpdate(name="")


# ── PositionAdd ──────────────────────────────────────────────


class TestPositionAdd:
    def test_valid(self):
        p = PositionAdd(symbol="AAPL", quantity=10.0)
        assert p.symbol == "AAPL"
        assert p.quantity == 10.0
        assert p.entry_price is None
        assert p.notes is None

    def test_with_entry_price(self):
        p = PositionAdd(symbol="MSFT", quantity=5.0, entry_price=400.0)
        assert p.entry_price == 400.0

    def test_zero_quantity_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PositionAdd(symbol="AAPL", quantity=0)

    def test_negative_quantity_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PositionAdd(symbol="AAPL", quantity=-5.0)

    def test_zero_entry_price_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PositionAdd(symbol="AAPL", quantity=10, entry_price=0)

    def test_fractional_quantity(self):
        p = PositionAdd(symbol="AMZN", quantity=0.5)
        assert p.quantity == 0.5


# ── PositionRemove ───────────────────────────────────────────


class TestPositionRemove:
    def test_full_remove(self):
        p = PositionRemove(symbol="AAPL")
        assert p.symbol == "AAPL"
        assert p.quantity is None  # full position

    def test_partial_remove(self):
        p = PositionRemove(symbol="AAPL", quantity=5.0)
        assert p.quantity == 5.0


# ── RebalanceRequest ─────────────────────────────────────────


class TestRebalanceRequest:
    def test_defaults(self):
        r = RebalanceRequest()
        assert r.target_allocation is None
        assert r.use_strategy is None

    def test_with_allocation(self):
        r = RebalanceRequest(target_allocation={"AAPL": 0.5, "MSFT": 0.5})
        assert r.target_allocation["AAPL"] == 0.5

    def test_with_strategy(self):
        r = RebalanceRequest(use_strategy="growth")
        assert r.use_strategy == "growth"
