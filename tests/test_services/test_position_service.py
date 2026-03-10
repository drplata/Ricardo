"""
Tests for PositionService — unified position CRUD.

Covers:
- list / get / get_by_id / list_user_positions
- add_position (new + cost averaging)
- remove_position (full close + partial sell)
- update_prices
- update_weights
- move_positions (bundling)
- get_positions_dict (legacy compat)
- _sync_to_json_blob (dual-write)
- migrate_json_to_relational (idempotent)
- edge cases (zero quantity, missing fields, deleted positions)
"""

import os
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from src.database.models import Investment, PositionSource, UserPortfolio
from src.services.position_service import PositionService

# ─── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_db():
    """Create a mock database session with chainable query."""
    db = MagicMock()
    return db


@pytest.fixture
def svc(mock_db):
    """Create a PositionService instance with mock DB."""
    return PositionService(mock_db)


def _make_investment(
    *,
    id: int = 1,
    portfolio_id: int = 10,
    ticker: str = "AAPL",
    quantity: float = 10,
    purchase_price: float = 150.0,
    current_price: float = 160.0,
    avg_cost: float | None = None,
    current_value: float | None = None,
    unrealized_pnl: float | None = None,
    realized_pnl: float = 0,
    is_deleted: bool = False,
    source: PositionSource = PositionSource.MANUAL,
    is_paper: bool = True,
    weight: float | None = None,
    notes: str | None = None,
    created_at: datetime | None = None,
    side: str = "long",
) -> MagicMock:
    """Build a mock Investment object with realistic attributes."""
    inv = MagicMock(spec=Investment)
    inv.id = id
    inv.portfolio_id = portfolio_id
    inv.ticker = ticker
    inv.quantity = Decimal(str(quantity))
    inv.purchase_price = Decimal(str(purchase_price))
    inv.current_price = Decimal(str(current_price)) if current_price else None
    inv.avg_cost = Decimal(str(avg_cost)) if avg_cost else Decimal(str(purchase_price))
    inv.current_value = (
        Decimal(str(current_value))
        if current_value is not None
        else Decimal(str(quantity * current_price))
    )
    inv.unrealized_pnl = (
        Decimal(str(unrealized_pnl))
        if unrealized_pnl is not None
        else Decimal(str((current_price - purchase_price) * quantity))
    )
    inv.realized_pnl = Decimal(str(realized_pnl))
    inv.is_deleted = is_deleted
    inv.source = source
    inv.is_paper = is_paper
    inv.weight = weight
    inv.notes = notes
    inv.created_at = created_at or datetime.now(UTC)
    inv.side = side
    inv.cost_basis = Decimal(str(quantity * (avg_cost or purchase_price)))
    inv.updated_at = None
    inv.deleted_at = None
    inv.target_weight = None
    return inv


# ─── Read Operations ──────────────────────────────────────────────────────────


class TestListPositions:
    """Tests for PositionService.list_positions()."""

    def test_returns_active_positions_ordered_by_ticker(self, svc, mock_db):
        """Should return only active (non-deleted) positions sorted by ticker."""
        inv_a = _make_investment(ticker="AAPL")
        inv_m = _make_investment(ticker="MSFT", id=2)
        mock_db.query.return_value.filter.return_value.filter.return_value.order_by.return_value.all.return_value = [
            inv_a,
            inv_m,
        ]

        result = svc.list_positions(10)
        assert len(result) == 2
        assert result[0].ticker == "AAPL"
        assert result[1].ticker == "MSFT"

    def test_include_deleted_flag(self, svc, mock_db):
        """Should include deleted positions when include_deleted=True."""
        inv = _make_investment(is_deleted=True)
        # When include_deleted=True, only one filter call (no is_deleted check)
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [
            inv
        ]

        result = svc.list_positions(10, include_deleted=True)
        assert len(result) == 1

    def test_empty_portfolio(self, svc, mock_db):
        """Should return empty list for a portfolio with no positions."""
        mock_db.query.return_value.filter.return_value.filter.return_value.order_by.return_value.all.return_value = []

        result = svc.list_positions(99)
        assert result == []


class TestGetPosition:
    """Tests for PositionService.get_position()."""

    def test_returns_matching_position(self, svc, mock_db):
        """Should return the position matching ticker (case-insensitive)."""
        inv = _make_investment(ticker="AAPL")
        mock_db.query.return_value.filter.return_value.first.return_value = inv

        result = svc.get_position(10, "aapl")
        assert result is not None
        assert result.ticker == "AAPL"

    def test_returns_none_when_not_found(self, svc, mock_db):
        """Should return None when position doesn't exist."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        result = svc.get_position(10, "ZZZZZ")
        assert result is None


class TestGetPositionById:
    """Tests for PositionService.get_position_by_id()."""

    def test_returns_position_by_id(self, svc, mock_db):
        """Should return position by its primary key."""
        inv = _make_investment(id=42)
        mock_db.query.return_value.filter.return_value.first.return_value = inv

        result = svc.get_position_by_id(42)
        assert result is not None
        assert result.id == 42

    def test_excludes_deleted(self, svc, mock_db):
        """Should not return soft-deleted positions."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        result = svc.get_position_by_id(42)
        assert result is None


class TestListUserPositions:
    """Tests for PositionService.list_user_positions()."""

    def test_returns_positions_across_portfolios(self, svc, mock_db):
        """Should return flat list of positions across all user's portfolios."""
        inv1 = _make_investment(ticker="AAPL", portfolio_id=10)
        inv2 = _make_investment(ticker="MSFT", portfolio_id=20, id=2)
        mock_db.query.return_value.join.return_value.filter.return_value.filter.return_value.order_by.return_value.all.return_value = [
            inv1,
            inv2,
        ]

        result = svc.list_user_positions(user_id=1)
        assert len(result) == 2


class TestGetPositionsDict:
    """Tests for PositionService.get_positions_dict() — legacy compat."""

    def test_returns_legacy_format(self, svc, mock_db):
        """Should return positions in JSON blob format for backward compat."""
        inv = _make_investment(
            ticker="AAPL",
            quantity=10,
            purchase_price=150.0,
            current_price=160.0,
            source=PositionSource.MANUAL,
            is_paper=True,
            notes="Test note",
        )
        # Patch list_positions to return our mock
        with patch.object(svc, "list_positions", return_value=[inv]):
            result = svc.get_positions_dict(10)

        assert "AAPL" in result
        entry = result["AAPL"]
        assert entry["quantity"] == 10.0
        assert entry["entry_price"] == 150.0
        assert entry["current_price"] == 160.0
        assert entry["source"] == "manual"
        assert entry["is_paper"] is True
        assert entry["notes"] == "Test note"

    def test_empty_portfolio_returns_empty_dict(self, svc, mock_db):
        """Should return empty dict for empty portfolio."""
        with patch.object(svc, "list_positions", return_value=[]):
            result = svc.get_positions_dict(10)

        assert result == {}


# ─── Write Operations ─────────────────────────────────────────────────────────


class TestAddPosition:
    """Tests for PositionService.add_position()."""

    def test_creates_new_position(self, svc, mock_db):
        """Should create a new Investment row when ticker doesn't exist."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        # Disable dual-write for simpler test
        with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
            svc.add_position(
                10,
                ticker="AAPL",
                quantity=10,
                price=150.0,
                notes="First buy",
            )

        mock_db.add.assert_called_once()
        added = mock_db.add.call_args[0][0]
        assert added.ticker == "AAPL"
        assert added.quantity == Decimal("10")
        assert added.purchase_price == Decimal("150.0")
        assert added.source == PositionSource.MANUAL
        assert added.is_paper is True
        assert added.notes == "First buy"
        mock_db.flush.assert_called_once()

    def test_cost_averaging_into_existing(self, svc, mock_db):
        """Should average cost when adding to existing position."""
        existing = _make_investment(
            ticker="AAPL",
            quantity=10,
            purchase_price=150.0,
            avg_cost=150.0,
        )
        # get_position returns existing
        with patch.object(svc, "get_position", return_value=existing):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                svc.add_position(
                    10,
                    ticker="AAPL",
                    quantity=10,
                    price=170.0,
                )

        # Weighted average: (10*150 + 10*170) / 20 = 160
        assert existing.quantity == Decimal("20")
        assert existing.avg_cost == Decimal("160.0")
        mock_db.flush.assert_called_once()

    def test_ticker_uppercased_and_stripped(self, svc, mock_db):
        """Should uppercase and strip whitespace from ticker."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
            svc.add_position(10, ticker="  aapl  ", quantity=5, price=100.0)

        added = mock_db.add.call_args[0][0]
        assert added.ticker == "AAPL"

    def test_strategy_source(self, svc, mock_db):
        """Should accept strategy source and strategy_id."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
            svc.add_position(
                10,
                ticker="MSFT",
                quantity=5,
                price=300.0,
                source=PositionSource.STRATEGY,
                strategy_id=42,
            )

        added = mock_db.add.call_args[0][0]
        assert added.source == PositionSource.STRATEGY
        assert added.strategy_id == 42

    def test_rl_model_source(self, svc, mock_db):
        """Should accept rl_model source and rl_model_id."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
            svc.add_position(
                10,
                ticker="TSLA",
                quantity=3,
                price=250.0,
                source=PositionSource.RL_MODEL,
                rl_model_id="ppo-v1.2",
            )

        added = mock_db.add.call_args[0][0]
        assert added.source == PositionSource.RL_MODEL
        assert added.rl_model_id == "ppo-v1.2"

    def test_dual_write_syncs_json_blob(self, svc, mock_db):
        """Should sync to JSON blob when DUAL_WRITE_ENABLED is True."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch.object(svc, "_sync_to_json_blob") as mock_sync:
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", True):
                svc.add_position(10, ticker="GOOG", quantity=2, price=140.0)

        mock_sync.assert_called_once_with(10)

    def test_default_purchase_date_is_today(self, svc, mock_db):
        """Should use today's date if purchase_date not provided."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
            svc.add_position(10, ticker="NVDA", quantity=1, price=800.0)

        added = mock_db.add.call_args[0][0]
        assert added.purchase_date == date.today()

    def test_short_side(self, svc, mock_db):
        """Should accept side='short'."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
            svc.add_position(10, ticker="SPY", quantity=5, price=500.0, side="short")

        added = mock_db.add.call_args[0][0]
        assert added.side == "short"

    def test_live_position(self, svc, mock_db):
        """Should create a live (non-paper) position."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
            svc.add_position(10, ticker="AMZN", quantity=5, price=180.0, is_paper=False)

        added = mock_db.add.call_args[0][0]
        assert added.is_paper is False


class TestRemovePosition:
    """Tests for PositionService.remove_position()."""

    def test_full_close_soft_deletes(self, svc, mock_db):
        """Should soft-delete position when sell_quantity is None (full close)."""
        inv = _make_investment(
            ticker="AAPL",
            quantity=10,
            purchase_price=150.0,
            current_price=160.0,
            avg_cost=150.0,
        )
        with patch.object(svc, "get_position", return_value=inv):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                result = svc.remove_position(10, "AAPL")

        assert inv.is_deleted is True
        assert inv.quantity == Decimal("0")
        assert inv.current_value == Decimal("0")
        assert result["realized_pnl"] == 100.0  # (160-150)*10
        assert result["remaining_quantity"] == 0
        mock_db.flush.assert_called_once()

    def test_partial_sell_reduces_quantity(self, svc, mock_db):
        """Should reduce quantity for partial sell."""
        inv = _make_investment(
            ticker="MSFT",
            quantity=20,
            purchase_price=300.0,
            current_price=320.0,
            avg_cost=300.0,
        )
        with patch.object(svc, "get_position", return_value=inv):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                result = svc.remove_position(10, "MSFT", sell_quantity=5)

        assert inv.is_deleted is not True  # MagicMock: check it wasn't set
        assert inv.quantity == Decimal("15")
        assert result["realized_pnl"] == 100.0  # (320-300)*5
        assert result["remaining_quantity"] == 15

    def test_sell_quantity_exceeds_holdings_closes_fully(self, svc, mock_db):
        """Should close fully if sell_quantity >= current quantity."""
        inv = _make_investment(ticker="TSLA", quantity=5, purchase_price=200.0, avg_cost=200.0)
        with patch.object(svc, "get_position", return_value=inv):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                result = svc.remove_position(10, "TSLA", sell_quantity=100)

        assert inv.is_deleted is True
        assert result["remaining_quantity"] == 0

    def test_position_not_found(self, svc, mock_db):
        """Should return 'not found' message when position doesn't exist."""
        with patch.object(svc, "get_position", return_value=None):
            result = svc.remove_position(10, "ZZZZ")

        assert "not found" in result["message"]
        assert result["realized_pnl"] == 0

    def test_dual_write_on_remove(self, svc, mock_db):
        """Should sync JSON blob on position removal."""
        inv = _make_investment(ticker="AAPL", quantity=10, avg_cost=150.0)
        with patch.object(svc, "get_position", return_value=inv):
            with patch.object(svc, "_sync_to_json_blob") as mock_sync:
                with patch.object(PositionService, "DUAL_WRITE_ENABLED", True):
                    svc.remove_position(10, "AAPL")

        mock_sync.assert_called_once_with(10)

    def test_ticker_uppercased(self, svc, mock_db):
        """Should uppercase ticker before lookup."""
        with patch.object(svc, "get_position", return_value=None) as mock_get:
            svc.remove_position(10, "aapl")

        # Verify get_position was called with uppercased ticker
        mock_get.assert_called_once_with(10, "AAPL")


class TestUpdatePrices:
    """Tests for PositionService.update_prices()."""

    def test_updates_matching_positions(self, svc, mock_db):
        """Should update prices and recalculate P&L for matching tickers."""
        inv_a = _make_investment(ticker="AAPL", quantity=10, purchase_price=150.0, avg_cost=150.0)
        inv_m = _make_investment(ticker="MSFT", quantity=5, purchase_price=300.0, avg_cost=300.0)

        with patch.object(svc, "list_positions", return_value=[inv_a, inv_m]):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                updated = svc.update_prices(10, {"AAPL": 170.0, "MSFT": 310.0})

        assert updated == 2
        assert inv_a.current_price == Decimal("170.0")
        assert inv_a.current_value == Decimal("1700.0")
        assert inv_a.unrealized_pnl == Decimal("200.0")  # (170-150)*10

    def test_skips_unmatched_tickers(self, svc, mock_db):
        """Should only update positions whose tickers appear in prices dict."""
        inv = _make_investment(ticker="AAPL", quantity=10, purchase_price=150.0, avg_cost=150.0)

        with patch.object(svc, "list_positions", return_value=[inv]):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                updated = svc.update_prices(10, {"GOOG": 2800.0})

        assert updated == 0

    def test_empty_prices_dict(self, svc, mock_db):
        """Should return 0 when empty prices dict is provided."""
        inv = _make_investment(ticker="AAPL")

        with patch.object(svc, "list_positions", return_value=[inv]):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                updated = svc.update_prices(10, {})

        assert updated == 0


class TestUpdateWeights:
    """Tests for PositionService.update_weights()."""

    def test_recalculates_weights(self, svc, mock_db):
        """Should set weight = position_value / total_value for each position."""
        inv_a = _make_investment(ticker="AAPL", current_value=6000.0)
        inv_m = _make_investment(ticker="MSFT", current_value=4000.0, id=2)

        with patch.object(svc, "list_positions", return_value=[inv_a, inv_m]):
            svc.update_weights(10)

        assert inv_a.weight == pytest.approx(0.6)
        assert inv_m.weight == pytest.approx(0.4)

    def test_zero_value_portfolio_skips(self, svc, mock_db):
        """Should skip weight calculation when total value is zero."""
        inv = _make_investment(ticker="AAPL", current_value=0)

        with patch.object(svc, "list_positions", return_value=[inv]):
            svc.update_weights(10)

        # weight should not have been changed
        assert inv.weight is None


class TestMovePositions:
    """Tests for PositionService.move_positions() — portfolio bundling."""

    def test_moves_positions_to_target(self, svc, mock_db):
        """Should update portfolio_id for selected positions."""
        inv1 = _make_investment(id=1, portfolio_id=10)
        inv2 = _make_investment(id=2, portfolio_id=10, ticker="MSFT")

        with patch.object(svc, "get_position_by_id", side_effect=[inv1, inv2]):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                moved = svc.move_positions([1, 2], target_portfolio_id=20)

        assert moved == 2
        assert inv1.portfolio_id == 20
        assert inv2.portfolio_id == 20

    def test_skips_already_in_target(self, svc, mock_db):
        """Should not count positions already in target portfolio."""
        inv = _make_investment(id=1, portfolio_id=20)

        with patch.object(svc, "get_position_by_id", return_value=inv):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                moved = svc.move_positions([1], target_portfolio_id=20)

        assert moved == 0

    def test_skips_nonexistent(self, svc, mock_db):
        """Should skip IDs that don't correspond to existing positions."""
        with patch.object(svc, "get_position_by_id", return_value=None):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                moved = svc.move_positions([999], target_portfolio_id=20)

        assert moved == 0

    def test_dual_write_syncs_both_portfolios(self, svc, mock_db):
        """Should sync JSON blob on both source and target portfolios."""
        inv = _make_investment(id=1, portfolio_id=10)

        with patch.object(svc, "get_position_by_id", return_value=inv):
            with patch.object(svc, "_sync_to_json_blob") as mock_sync:
                with patch.object(PositionService, "DUAL_WRITE_ENABLED", True):
                    svc.move_positions([1], target_portfolio_id=20)

        # Should sync both source (10) and target (20)
        sync_calls = [c[0][0] for c in mock_sync.call_args_list]
        assert 10 in sync_calls
        assert 20 in sync_calls


# ─── Dual-Write Sync ──────────────────────────────────────────────────────────


class TestSyncToJsonBlob:
    """Tests for PositionService._sync_to_json_blob()."""

    def test_syncs_positions_to_portfolio(self, svc, mock_db):
        """Should write get_positions_dict() output to portfolio.positions."""
        mock_portfolio = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_portfolio

        with patch.object(svc, "get_positions_dict", return_value={"AAPL": {"quantity": 10}}):
            svc._sync_to_json_blob(10)

        assert mock_portfolio.positions == {"AAPL": {"quantity": 10}}
        assert mock_portfolio.updated_at is not None

    def test_handles_missing_portfolio_gracefully(self, svc, mock_db):
        """Should not crash when portfolio doesn't exist."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        # Should not raise
        svc._sync_to_json_blob(999)

    def test_handles_exceptions_gracefully(self, svc, mock_db):
        """Should log warning but not crash on sync errors."""
        mock_db.query.side_effect = Exception("DB error")

        # Should not raise — just log a warning
        svc._sync_to_json_blob(10)


# ─── Migration ─────────────────────────────────────────────────────────────────


class TestMigrateJsonToRelational:
    """Tests for PositionService.migrate_json_to_relational()."""

    def test_migrates_positions_from_json(self, mock_db):
        """Should create Investment rows from JSON blob positions."""
        portfolio = MagicMock(spec=UserPortfolio)
        portfolio.id = 10
        portfolio.positions = {
            "AAPL": {"quantity": 10, "entry_price": 150.0, "current_price": 160.0},
            "MSFT": {"quantity": 5, "entry_price": 300.0, "current_price": 310.0},
        }
        portfolio.created_at = datetime(2025, 1, 1, tzinfo=UTC)

        # No existing investments
        mock_db.query.return_value.filter.return_value.first.return_value = None

        count = PositionService.migrate_json_to_relational(mock_db, portfolio)

        assert count == 2
        assert mock_db.add.call_count == 2
        mock_db.flush.assert_called_once()

    def test_idempotent_skips_existing(self, mock_db):
        """Should skip positions that already have Investment rows."""
        portfolio = MagicMock(spec=UserPortfolio)
        portfolio.id = 10
        portfolio.positions = {
            "AAPL": {"quantity": 10, "entry_price": 150.0},
        }
        portfolio.created_at = datetime(2025, 1, 1, tzinfo=UTC)

        # Simulate existing investment found
        existing_inv = MagicMock(spec=Investment)
        mock_db.query.return_value.filter.return_value.first.return_value = existing_inv

        count = PositionService.migrate_json_to_relational(mock_db, portfolio)
        assert count == 0
        mock_db.add.assert_not_called()

    def test_skips_invalid_positions(self, mock_db):
        """Should skip positions with zero quantity or price."""
        portfolio = MagicMock(spec=UserPortfolio)
        portfolio.id = 10
        portfolio.positions = {
            "BAD1": {"quantity": 0, "entry_price": 100.0},
            "BAD2": {"quantity": 10, "entry_price": 0},
            "GOOD": {"quantity": 5, "entry_price": 200.0, "current_price": 210.0},
        }
        portfolio.created_at = datetime(2025, 1, 1, tzinfo=UTC)

        # No existing investments
        mock_db.query.return_value.filter.return_value.first.return_value = None

        count = PositionService.migrate_json_to_relational(mock_db, portfolio)
        assert count == 1  # Only GOOD should be migrated

    def test_empty_positions_returns_zero(self, mock_db):
        """Should return 0 for portfolio with empty positions."""
        portfolio = MagicMock(spec=UserPortfolio)
        portfolio.id = 10
        portfolio.positions = {}

        count = PositionService.migrate_json_to_relational(mock_db, portfolio)
        assert count == 0

    def test_none_positions_returns_zero(self, mock_db):
        """Should return 0 for portfolio with None positions."""
        portfolio = MagicMock(spec=UserPortfolio)
        portfolio.id = 10
        portfolio.positions = None

        count = PositionService.migrate_json_to_relational(mock_db, portfolio)
        assert count == 0

    def test_handles_json_string_positions(self, mock_db):
        """Should handle positions stored as JSON string (not dict)."""
        import json

        portfolio = MagicMock(spec=UserPortfolio)
        portfolio.id = 10
        portfolio.positions = json.dumps(
            {"AAPL": {"quantity": 10, "entry_price": 150.0, "current_price": 160.0}}
        )
        portfolio.created_at = datetime(2025, 1, 1, tzinfo=UTC)

        mock_db.query.return_value.filter.return_value.first.return_value = None

        count = PositionService.migrate_json_to_relational(mock_db, portfolio)
        assert count == 1

    def test_uppercases_and_strips_tickers(self, mock_db):
        """Should uppercase and strip whitespace from tickers during migration."""
        portfolio = MagicMock(spec=UserPortfolio)
        portfolio.id = 10
        portfolio.positions = {
            "  aapl  ": {"quantity": 10, "entry_price": 150.0, "current_price": 160.0},
        }
        portfolio.created_at = datetime(2025, 1, 1, tzinfo=UTC)

        mock_db.query.return_value.filter.return_value.first.return_value = None

        count = PositionService.migrate_json_to_relational(mock_db, portfolio)
        assert count == 1
        added = mock_db.add.call_args[0][0]
        assert added.ticker == "AAPL"

    def test_skips_empty_ticker(self, mock_db):
        """Should skip entries with blank ticker names."""
        portfolio = MagicMock(spec=UserPortfolio)
        portfolio.id = 10
        portfolio.positions = {
            "": {"quantity": 10, "entry_price": 150.0},
            "  ": {"quantity": 5, "entry_price": 100.0},
        }
        portfolio.created_at = datetime(2025, 1, 1, tzinfo=UTC)

        mock_db.query.return_value.filter.return_value.first.return_value = None

        count = PositionService.migrate_json_to_relational(mock_db, portfolio)
        assert count == 0

    def test_uses_purchase_price_fallback(self, mock_db):
        """Should fall back to 'purchase_price' if 'entry_price' is missing."""
        portfolio = MagicMock(spec=UserPortfolio)
        portfolio.id = 10
        portfolio.positions = {
            "AAPL": {"quantity": 10, "purchase_price": 145.0, "current_price": 155.0},
        }
        portfolio.created_at = datetime(2025, 1, 1, tzinfo=UTC)

        mock_db.query.return_value.filter.return_value.first.return_value = None

        count = PositionService.migrate_json_to_relational(mock_db, portfolio)
        assert count == 1
        added = mock_db.add.call_args[0][0]
        assert added.purchase_price == Decimal("145.0")


# ─── Model Enums ───────────────────────────────────────────────────────────────


class TestPositionSourceEnum:
    """Tests for the PositionSource enum."""

    def test_all_values(self):
        """Should have exactly 5 position sources."""
        assert len(PositionSource) == 5
        assert PositionSource.MANUAL.value == "manual"
        assert PositionSource.STRATEGY.value == "strategy"
        assert PositionSource.RL_MODEL.value == "rl_model"
        assert PositionSource.CUSTOM.value == "custom"
        assert PositionSource.BROKER_SYNC.value == "broker_sync"


# ─── Edge Cases ────────────────────────────────────────────────────────────────


class TestEdgeCases:
    """Edge case tests for PositionService."""

    def test_add_with_target_weight(self, svc, mock_db):
        """Should store target_weight when provided."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
            svc.add_position(
                10,
                ticker="AAPL",
                quantity=10,
                price=150.0,
                target_weight=0.25,
            )

        added = mock_db.add.call_args[0][0]
        assert added.target_weight == 0.25

    def test_add_with_company_name(self, svc, mock_db):
        """Should store company_name when provided."""
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
            svc.add_position(
                10,
                ticker="AAPL",
                quantity=10,
                price=150.0,
                company_name="Apple Inc.",
            )

        added = mock_db.add.call_args[0][0]
        assert added.company_name == "Apple Inc."

    def test_remove_accumulates_realized_pnl(self, svc, mock_db):
        """Should add to existing realized_pnl (not replace it)."""
        inv = _make_investment(
            ticker="AAPL",
            quantity=20,
            purchase_price=150.0,
            current_price=160.0,
            avg_cost=150.0,
            realized_pnl=50.0,  # Pre-existing P&L from prior partial sell
        )

        with patch.object(svc, "get_position", return_value=inv):
            with patch.object(PositionService, "DUAL_WRITE_ENABLED", False):
                result = svc.remove_position(10, "AAPL", sell_quantity=10)

        # New realized: (160-150)*10 = 100, plus existing 50 = 150
        assert inv.realized_pnl == Decimal("150.0")
        assert result["realized_pnl"] == 100.0  # Current transaction only
