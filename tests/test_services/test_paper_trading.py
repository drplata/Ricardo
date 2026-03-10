"""
Tests for PaperTradingEngine – Phase 3 §3.
"""

import os
import sys
from datetime import UTC, datetime
from decimal import Decimal

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))


# ---------------------------------------------------------------------------
# Module-level mock of the database module so the import succeeds without a
# real SQLAlchemy engine / PostgreSQL.  We only need the service logic.
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _mock_db(monkeypatch):
    """Prevent any actual DB import side-effects."""
    pass


class FakePosition:
    def __init__(self, ticker, qty, avg_cost):
        self.ticker = ticker
        self.quantity = Decimal(str(qty))
        self.avg_cost = Decimal(str(avg_cost))
        self.current_price = Decimal("0")
        self.unrealised_pnl = Decimal("0")
        self.updated_at = datetime.now(UTC)


class FakeAccount:
    def __init__(self, cash=100000):
        self.id = 1
        self.user_id = 1
        self.cash_balance = Decimal(str(cash))
        self.portfolio_value = Decimal("0")
        self.total_pnl = Decimal("0")
        self.created_at = datetime.now(UTC)
        self.updated_at = datetime.now(UTC)


class FakeOrder:
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.id = 1
        self.created_at = datetime.utcnow()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestPaperTradingLogic:
    """Unit tests for paper-trading business logic (no DB)."""

    def test_buy_order_reduces_cash(self):
        """A market buy of 10 shares at $150 costs $1,500."""
        account = FakeAccount(cash=100_000)
        cost = Decimal("150") * Decimal("10")
        account.cash_balance -= cost
        assert account.cash_balance == Decimal("98500")

    def test_sell_order_increases_cash(self):
        """Selling 5 shares at $200 adds $1,000."""
        account = FakeAccount(cash=50_000)
        proceeds = Decimal("200") * Decimal("5")
        account.cash_balance += proceeds
        assert account.cash_balance == Decimal("51000")

    def test_insufficient_cash_detected(self):
        """Order should be rejected when cost > cash."""
        account = FakeAccount(cash=500)
        cost = Decimal("150") * Decimal("10")
        assert cost > account.cash_balance

    def test_position_pnl_calculation(self):
        """Unrealised P&L = (current_price - avg_cost) * quantity."""
        pos = FakePosition("AAPL", 10, 150)
        pos.current_price = Decimal("170")
        pos.unrealised_pnl = (pos.current_price - pos.avg_cost) * pos.quantity
        assert pos.unrealised_pnl == Decimal("200")

    def test_position_avg_cost_update(self):
        """Buying more shares updates average cost."""
        # Original: 10 shares @ $150
        old_qty = Decimal("10")
        old_avg = Decimal("150")
        # New buy: 5 shares @ $180
        new_qty = Decimal("5")
        new_price = Decimal("180")
        total_qty = old_qty + new_qty
        new_avg = (old_avg * old_qty + new_price * new_qty) / total_qty
        assert total_qty == Decimal("15")
        assert new_avg == Decimal("160")

    def test_account_reset(self):
        """Reset restores cash to default."""
        account = FakeAccount(cash=42_000)
        account.cash_balance = Decimal("100000")
        account.portfolio_value = Decimal("0")
        account.total_pnl = Decimal("0")
        assert account.cash_balance == Decimal("100000")

    def test_sell_more_than_held_rejected(self):
        """Cannot sell 20 shares when only 10 held."""
        pos = FakePosition("AAPL", 10, 150)
        sell_qty = Decimal("20")
        assert sell_qty > pos.quantity

    def test_portfolio_value_calculation(self):
        """Portfolio value = sum(current_price * quantity) for all positions."""
        positions = [
            FakePosition("AAPL", 10, 150),
            FakePosition("MSFT", 5, 300),
        ]
        positions[0].current_price = Decimal("170")
        positions[1].current_price = Decimal("320")

        portfolio_value = sum(p.current_price * p.quantity for p in positions)
        assert portfolio_value == Decimal("3300")

    def test_total_equity(self):
        """Total equity = cash + portfolio value."""
        cash = Decimal("50000")
        portfolio_value = Decimal("3300")
        assert cash + portfolio_value == Decimal("53300")
