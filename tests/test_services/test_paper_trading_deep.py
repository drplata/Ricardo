"""
Tests for src/services/paper_trading_engine – PaperTradingEngine & PaperTradingAdapter.

Covers: execute_order, _fill_at_price, position updates, limit orders,
reset_account, get_portfolio_value, adapter methods.
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.database.broker_models import (
    PaperOrderSide,
    PaperOrderStatus,
    PaperOrderType,
    PaperTradingAccount,
    PaperTradingOrder,
    PaperTradingPosition,
)
from src.services.broker_adapter import OrderRequest
from src.services.paper_trading_engine import (
    PaperTradingAdapter,
    PaperTradingEngine,
    _ensure_account,
    _get_quote_price,
)

# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_db():
    """Mock SQLAlchemy Session."""
    return MagicMock()


@pytest.fixture
def engine(mock_db):
    return PaperTradingEngine(mock_db)


@pytest.fixture
def mock_account():
    acct = MagicMock(spec=PaperTradingAccount)
    acct.id = 1
    acct.user_id = 42
    acct.balance = Decimal("100000.00")
    acct.initial_balance = Decimal("100000.00")
    acct.currency = "USD"
    return acct


@pytest.fixture
def make_order():
    """Factory for PaperTradingOrder mocks."""

    def _make(
        ticker="AAPL",
        side=PaperOrderSide.BUY,
        order_type=PaperOrderType.MARKET,
        quantity=Decimal("10"),
        limit_price=None,
        account_id=1,
    ):
        o = MagicMock(spec=PaperTradingOrder)
        o.ticker = ticker
        o.side = side
        o.order_type = order_type
        o.quantity = quantity
        o.limit_price = limit_price
        o.account_id = account_id
        o.status = PaperOrderStatus.PENDING
        o.filled_price = None
        o.filled_at = None
        o.id = 99
        return o

    return _make


# ── _get_quote_price ─────────────────────────────────────────────────────────


class TestGetQuotePrice:
    @pytest.mark.asyncio
    @patch("src.services.market_service.MarketService")
    async def test_returns_price(self, mock_market_cls):
        mock_svc = MagicMock()
        mock_svc.get_quote = AsyncMock(return_value={"price": 175.50})
        mock_market_cls.return_value = mock_svc

        price = await _get_quote_price("AAPL")
        assert price == 175.50

    @pytest.mark.asyncio
    @patch("src.services.market_service.MarketService")
    async def test_returns_zero_on_failure(self, mock_market_cls):
        mock_market_cls.side_effect = RuntimeError("No service")
        price = await _get_quote_price("AAPL")
        assert price == 0.0


# ── _ensure_account ──────────────────────────────────────────────────────────


class TestEnsureAccount:
    def test_existing_account(self, mock_db, mock_account):
        mock_db.query.return_value.filter.return_value.first.return_value = mock_account
        acct = _ensure_account(mock_db, 42)
        assert acct is mock_account
        mock_db.add.assert_not_called()

    def test_creates_new_account(self, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        _ensure_account(mock_db, 42)
        mock_db.add.assert_called_once()
        mock_db.flush.assert_called_once()


# ── PaperTradingEngine.execute_order ─────────────────────────────────────────


class TestExecuteOrder:
    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_market_buy_fills(self, mock_quote, engine, mock_db, mock_account, make_order):
        mock_quote.return_value = 150.0
        mock_db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = mock_account

        order = make_order(side=PaperOrderSide.BUY, quantity=Decimal("10"))
        result = await engine.execute_order(order)

        assert result.status == PaperOrderStatus.FILLED
        assert result.filled_price == Decimal("150.0")
        # Balance should be reduced: 100000 - (150 * 10 = 1500)
        expected_balance = Decimal("100000.00") - Decimal("150.0") * Decimal("10")
        assert mock_account.balance == expected_balance

    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_no_account_rejects(self, mock_quote, engine, mock_db, make_order):
        mock_quote.return_value = 150.0
        mock_db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = None

        order = make_order()
        result = await engine.execute_order(order)
        assert result.status == PaperOrderStatus.REJECTED

    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_zero_price_rejects(self, mock_quote, engine, mock_db, mock_account, make_order):
        mock_quote.return_value = 0
        mock_db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = mock_account

        order = make_order()
        result = await engine.execute_order(order)
        assert result.status == PaperOrderStatus.REJECTED

    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_buy_insufficient_balance_rejects(
        self, mock_quote, engine, mock_db, mock_account, make_order
    ):
        mock_quote.return_value = 150.0
        mock_account.balance = Decimal("100.00")  # Not enough for 10 shares @ $150
        mock_db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = mock_account

        order = make_order(quantity=Decimal("10"))
        result = await engine.execute_order(order)
        assert result.status == PaperOrderStatus.REJECTED

    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_market_sell_fills(self, mock_quote, engine, mock_db, mock_account, make_order):
        mock_quote.return_value = 150.0
        mock_db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = mock_account

        # Mock existing position for sell
        mock_pos = MagicMock(spec=PaperTradingPosition)
        mock_pos.shares = Decimal("50")
        mock_pos.avg_cost = Decimal("140.0")
        mock_db.query.return_value.filter.return_value.first.return_value = mock_pos

        order = make_order(side=PaperOrderSide.SELL, quantity=Decimal("10"))
        result = await engine.execute_order(order)

        assert result.status == PaperOrderStatus.FILLED
        expected_balance = Decimal("100000.00") + Decimal("150.0") * Decimal("10")
        assert mock_account.balance == expected_balance

    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_sell_no_position_rejects(
        self, mock_quote, engine, mock_db, mock_account, make_order
    ):
        mock_quote.return_value = 150.0
        mock_db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = mock_account
        mock_db.query.return_value.filter.return_value.first.return_value = None

        order = make_order(side=PaperOrderSide.SELL, quantity=Decimal("10"))
        result = await engine.execute_order(order)
        assert result.status == PaperOrderStatus.REJECTED


# ── Limit Orders ─────────────────────────────────────────────────────────────


class TestLimitOrders:
    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_buy_limit_fills_when_price_below(
        self, mock_quote, engine, mock_db, mock_account, make_order
    ):
        mock_quote.return_value = 140.0  # Below limit of 150
        mock_db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = mock_account

        order = make_order(
            side=PaperOrderSide.BUY,
            order_type=PaperOrderType.LIMIT,
            limit_price=Decimal("150"),
            quantity=Decimal("5"),
        )
        result = await engine.execute_order(order)
        assert result.status == PaperOrderStatus.FILLED

    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_buy_limit_stays_pending_when_price_above(
        self, mock_quote, engine, mock_db, mock_account, make_order
    ):
        mock_quote.return_value = 160.0  # Above limit of 150
        mock_db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = mock_account

        order = make_order(
            side=PaperOrderSide.BUY,
            order_type=PaperOrderType.LIMIT,
            limit_price=Decimal("150"),
        )
        result = await engine.execute_order(order)
        # Should NOT be filled — remains in original status
        assert result.status != PaperOrderStatus.FILLED

    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_sell_limit_fills_when_price_above(
        self, mock_quote, engine, mock_db, mock_account, make_order
    ):
        mock_quote.return_value = 160.0  # Above limit of 150
        mock_db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = mock_account

        mock_pos = MagicMock(spec=PaperTradingPosition)
        mock_pos.shares = Decimal("50")
        mock_db.query.return_value.filter.return_value.first.return_value = mock_pos

        order = make_order(
            side=PaperOrderSide.SELL,
            order_type=PaperOrderType.LIMIT,
            limit_price=Decimal("150"),
            quantity=Decimal("5"),
        )
        result = await engine.execute_order(order)
        assert result.status == PaperOrderStatus.FILLED


# ── Position Updates ─────────────────────────────────────────────────────────


class TestPositionUpdates:
    def test_buy_updates_existing_position(self, engine, mock_db):
        existing_pos = MagicMock(spec=PaperTradingPosition)
        existing_pos.shares = Decimal("10")
        existing_pos.avg_cost = Decimal("100.0")
        mock_db.query.return_value.filter.return_value.first.return_value = existing_pos

        engine._update_position_buy(1, "AAPL", Decimal("10"), Decimal("120.0"))

        # New avg cost = (100*10 + 120*10) / 20 = 110
        assert existing_pos.shares == Decimal("20")
        assert existing_pos.avg_cost == Decimal("110.0")

    def test_buy_creates_new_position(self, engine, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None

        engine._update_position_buy(1, "MSFT", Decimal("5"), Decimal("300.0"))

        mock_db.add.assert_called_once()
        mock_db.flush.assert_called()

    def test_sell_reduces_position(self, engine, mock_db):
        pos = MagicMock(spec=PaperTradingPosition)
        pos.shares = Decimal("20")

        engine._update_position_sell(pos, Decimal("5"))

        assert pos.shares == Decimal("15")
        mock_db.delete.assert_not_called()

    def test_sell_all_deletes_position(self, engine, mock_db):
        pos = MagicMock(spec=PaperTradingPosition)
        pos.shares = Decimal("10")

        engine._update_position_sell(pos, Decimal("10"))

        mock_db.delete.assert_called_once_with(pos)


# ── reset_account ────────────────────────────────────────────────────────────


class TestResetAccount:
    def test_resets_balance(self, engine, mock_db, mock_account):
        mock_account.balance = Decimal("5000.00")
        mock_db.query.return_value.get.return_value = mock_account
        mock_db.query.return_value.filter.return_value.delete.return_value = 0

        acct = engine.reset_account(1)

        assert acct.balance == mock_account.initial_balance
        assert mock_db.flush.called

    def test_not_found_raises(self, engine, mock_db):
        mock_db.query.return_value.get.return_value = None
        with pytest.raises(ValueError, match="Account not found"):
            engine.reset_account(999)


# ── get_portfolio_value ──────────────────────────────────────────────────────


class TestGetPortfolioValue:
    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_cash_plus_positions(self, mock_quote, engine, mock_db, mock_account):
        mock_db.query.return_value.get.return_value = mock_account
        mock_account.balance = Decimal("50000.00")

        pos = MagicMock()
        pos.ticker = "AAPL"
        pos.shares = Decimal("100")
        mock_db.query.return_value.filter.return_value.all.return_value = [pos]
        mock_quote.return_value = 150.0

        value = await engine.get_portfolio_value(1)
        assert value == 50000.0 + 100 * 150.0

    @pytest.mark.asyncio
    async def test_no_account(self, engine, mock_db):
        mock_db.query.return_value.get.return_value = None
        value = await engine.get_portfolio_value(999)
        assert value == 0.0


# ── PaperTradingAdapter ─────────────────────────────────────────────────────


class TestPaperTradingAdapter:
    @pytest.fixture
    def adapter(self, mock_db, mock_account):
        mock_db.query.return_value.filter.return_value.first.return_value = mock_account
        return PaperTradingAdapter(user_id=42, db=mock_db)

    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_get_order_impact(self, mock_quote, adapter):
        mock_quote.return_value = 150.0
        order = OrderRequest(symbol="AAPL", side="buy", order_type="market", qty=10)
        impact = await adapter.get_order_impact(order)

        assert impact.symbol == "AAPL"
        assert impact.estimated_price == 150.0
        assert impact.estimated_total == 1500.0
        assert impact.estimated_commission == 0
        assert "Paper trading" in impact.warnings[0]

    @pytest.mark.asyncio
    @patch("src.services.paper_trading_engine._get_quote_price", new_callable=AsyncMock)
    async def test_get_order_impact_insufficient(self, mock_quote, adapter, mock_account):
        mock_account.balance = Decimal("100.00")
        mock_quote.return_value = 150.0
        order = OrderRequest(symbol="AAPL", side="buy", order_type="market", qty=10)
        impact = await adapter.get_order_impact(order)
        assert any("Insufficient" in w for w in impact.warnings)

    @pytest.mark.asyncio
    async def test_cancel_order_success(self, adapter, mock_db):
        mock_order = MagicMock()
        mock_order.status = PaperOrderStatus.PENDING
        mock_db.query.return_value.filter.return_value.first.return_value = mock_order

        result = await adapter.cancel_order("99")
        assert result is True
        assert mock_order.status == PaperOrderStatus.CANCELLED

    @pytest.mark.asyncio
    async def test_cancel_order_not_found(self, adapter, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        result = await adapter.cancel_order("999")
        assert result is False
