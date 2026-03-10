"""
Positions API Tests

Tests for the unified positions endpoints:
  - GET    /positions              — list all positions
  - GET    /positions/{id}         — single position detail
  - POST   /positions/bundle       — bundle into new portfolio
  - PATCH  /positions/{id}         — update metadata
  - POST   /positions/prices       — batch price refresh
  - POST   /positions/{id}/analytics — portfolio analytics
"""

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock, Mock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, get_db
from src.api.main import app
from src.database.models import PositionSource

# ═══════════════════════════════════════════════════════════════════════════════
# FIXTURES
# ═══════════════════════════════════════════════════════════════════════════════


def _mock_user():
    user = Mock()
    user.id = 1
    user.username = "testuser"
    user.email = "test@example.com"
    user.role = "user"
    user.is_active = True
    user.email_verified = True
    user.jurisdiction = "US"
    user.risk_tolerance = Mock(value="moderate")
    user.created_at = datetime.now(UTC)
    user.totp_secret = None
    return user


def _mock_db():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None
    return db


@pytest.fixture(autouse=True)
def _override_deps():
    """Use FastAPI dependency_overrides for auth + DB in every test."""
    user = _mock_user()
    db = _mock_db()

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db

    yield user, db

    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def mock_user(_override_deps):
    return _override_deps[0]


@pytest.fixture
def mock_db(_override_deps):
    return _override_deps[1]


def _make_position(
    *,
    id: int = 1,
    portfolio_id: int = 10,
    ticker: str = "AAPL",
    quantity: float = 10.0,
    avg_cost: float = 150.0,
    current_price: float = 175.0,
    is_paper: bool = True,
    source_val: str = "manual",
    side: str = "long",
    weight: float = 0.5,
    notes: str = "",
):
    inv = MagicMock()
    inv.id = id
    inv.portfolio_id = portfolio_id
    inv.ticker = ticker
    inv.company_name = f"{ticker} Inc"
    inv.quantity = Decimal(str(quantity))
    inv.avg_cost = Decimal(str(avg_cost))
    inv.purchase_price = Decimal(str(avg_cost))
    inv.current_price = Decimal(str(current_price))
    inv.current_value = Decimal(str(quantity * current_price))
    inv.cost_basis = Decimal(str(quantity * avg_cost))
    inv.unrealized_pnl = inv.current_value - inv.cost_basis
    inv.realized_pnl = Decimal("0")
    inv.weight = weight
    inv.target_weight = None
    inv.source = PositionSource(source_val)
    inv.side = side
    inv.is_paper = is_paper
    inv.notes = notes
    inv.created_at = datetime.now(UTC)
    inv.updated_at = datetime.now(UTC)
    return inv


# ═══════════════════════════════════════════════════════════════════════════════
# GET /positions — list all
# ═══════════════════════════════════════════════════════════════════════════════


class TestListPositions:
    def test_returns_positions(self, client):
        positions = [
            _make_position(id=1, ticker="AAPL"),
            _make_position(id=2, ticker="MSFT", avg_cost=300, current_price=350),
        ]
        with patch(
            "src.api.routes.positions.PositionService.list_user_positions",
            return_value=positions,
        ):
            resp = client.get("/api/v1/positions")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 2
        assert data["positions"][0]["ticker"] in ("AAPL", "MSFT")
        assert "total_value" in data
        assert "total_unrealized_pnl" in data

    def test_empty_positions(self, client):
        with patch(
            "src.api.routes.positions.PositionService.list_user_positions",
            return_value=[],
        ):
            resp = client.get("/api/v1/positions")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 0
        assert data["total_value"] == 0

    def test_filter_by_source(self, client):
        pos_manual = _make_position(id=1, ticker="AAPL", source_val="manual")
        pos_strat = _make_position(id=2, ticker="MSFT", source_val="strategy")
        with patch(
            "src.api.routes.positions.PositionService.list_user_positions",
            return_value=[pos_manual, pos_strat],
        ):
            resp = client.get("/api/v1/positions?source=manual")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 1
        assert data["positions"][0]["ticker"] == "AAPL"

    def test_filter_invalid_source(self, client):
        with patch(
            "src.api.routes.positions.PositionService.list_user_positions",
            return_value=[],
        ):
            resp = client.get("/api/v1/positions?source=invalid_source")
        assert resp.status_code == 400
        assert "Invalid source" in resp.json()["message"]

    def test_filter_paper_only(self, client):
        pos_paper = _make_position(id=1, is_paper=True)
        pos_live = _make_position(id=2, is_paper=False, ticker="MSFT")
        with patch(
            "src.api.routes.positions.PositionService.list_user_positions",
            return_value=[pos_paper, pos_live],
        ):
            resp = client.get("/api/v1/positions?is_paper=true")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1

    def test_filter_by_portfolio(self, client):
        pos_a = _make_position(id=1, portfolio_id=10)
        pos_b = _make_position(id=2, portfolio_id=20, ticker="MSFT")
        with patch(
            "src.api.routes.positions.PositionService.list_user_positions",
            return_value=[pos_a, pos_b],
        ):
            resp = client.get("/api/v1/positions?portfolio_id=10")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1

    def test_aggregate_stats_correct(self, client):
        # AAPL: value=1750, cost=1500, pnl=250
        # MSFT: value=3500, cost=3000, pnl=500
        positions = [
            _make_position(id=1, ticker="AAPL", quantity=10, avg_cost=150, current_price=175),
            _make_position(id=2, ticker="MSFT", quantity=10, avg_cost=300, current_price=350),
        ]
        with patch(
            "src.api.routes.positions.PositionService.list_user_positions",
            return_value=positions,
        ):
            resp = client.get("/api/v1/positions")
        data = resp.json()
        assert data["total_value"] == 5250.0
        assert data["total_cost_basis"] == 4500.0
        assert data["total_unrealized_pnl"] == 750.0


# ═══════════════════════════════════════════════════════════════════════════════
# GET /positions/{id} — single position
# ═══════════════════════════════════════════════════════════════════════════════


class TestGetPositionDetail:
    def test_found(self, client, mock_db):
        pos = _make_position(id=1, portfolio_id=10)
        portfolio = Mock()
        portfolio.id = 10
        portfolio.user_id = 1  # matches mock_user.id
        mock_db.query.return_value.filter.return_value.first.return_value = portfolio

        with patch(
            "src.api.routes.positions.PositionService.get_position_by_id",
            return_value=pos,
        ):
            resp = client.get("/api/v1/positions/1")
        assert resp.status_code == 200
        assert resp.json()["ticker"] == "AAPL"

    def test_not_found(self, client):
        with patch(
            "src.api.routes.positions.PositionService.get_position_by_id",
            return_value=None,
        ):
            resp = client.get("/api/v1/positions/999")
        assert resp.status_code == 404

    def test_wrong_owner(self, client, mock_db):
        pos = _make_position(id=1, portfolio_id=10)
        portfolio = Mock()
        portfolio.id = 10
        portfolio.user_id = 999  # wrong owner
        mock_db.query.return_value.filter.return_value.first.return_value = portfolio

        with patch(
            "src.api.routes.positions.PositionService.get_position_by_id",
            return_value=pos,
        ):
            resp = client.get("/api/v1/positions/1")
        assert resp.status_code == 404


# ═══════════════════════════════════════════════════════════════════════════════
# POST /positions/bundle — bundle into new portfolio
# ═══════════════════════════════════════════════════════════════════════════════


class TestBundlePositions:
    def test_bundle_success(self, client, mock_db):
        positions = [
            _make_position(id=1, ticker="AAPL"),
            _make_position(id=2, ticker="MSFT"),
        ]
        mock_db.add = MagicMock()
        mock_db.flush = MagicMock()
        mock_db.commit = MagicMock()

        with (
            patch(
                "src.api.routes.positions.PositionService.list_user_positions",
                return_value=positions,
            ),
            patch(
                "src.api.routes.positions.PositionService.move_positions",
                return_value=2,
            ),
            patch(
                "src.api.routes.positions.PositionService.list_positions",
                return_value=positions,
            ),
            patch(
                "src.api.routes.positions.PositionService.update_weights",
            ),
        ):
            resp = client.post(
                "/api/v1/positions/bundle",
                json={
                    "name": "Tech Bundle",
                    "description": "My tech stocks",
                    "position_ids": [1, 2],
                },
            )
        assert resp.status_code == 201
        data = resp.json()
        assert data["portfolio_name"] == "Tech Bundle"
        assert data["positions_moved"] == 2

    def test_bundle_invalid_ids(self, client):
        positions = [_make_position(id=1, ticker="AAPL")]
        with patch(
            "src.api.routes.positions.PositionService.list_user_positions",
            return_value=positions,
        ):
            resp = client.post(
                "/api/v1/positions/bundle",
                json={"name": "Bad Bundle", "position_ids": [1, 999]},
            )
        assert resp.status_code == 404
        assert "999" in resp.json()["message"]

    def test_bundle_empty_name(self, client):
        """Pydantic validation: name must be non-empty."""
        resp = client.post(
            "/api/v1/positions/bundle",
            json={"name": "", "position_ids": [1]},
        )
        assert resp.status_code == 422


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH /positions/{id} — update metadata
# ═══════════════════════════════════════════════════════════════════════════════


class TestUpdatePosition:
    def test_update_notes(self, client, mock_db):
        pos = _make_position(id=1, portfolio_id=10)
        portfolio = Mock()
        portfolio.id = 10
        portfolio.user_id = 1
        mock_db.query.return_value.filter.return_value.first.return_value = portfolio
        mock_db.commit = MagicMock()

        with patch(
            "src.api.routes.positions.PositionService.get_position_by_id",
            return_value=pos,
        ):
            resp = client.patch(
                "/api/v1/positions/1",
                json={"notes": "Long-term hold"},
            )
        assert resp.status_code == 200
        assert pos.notes == "Long-term hold"

    def test_update_target_weight(self, client, mock_db):
        pos = _make_position(id=1, portfolio_id=10)
        portfolio = Mock()
        portfolio.id = 10
        portfolio.user_id = 1
        mock_db.query.return_value.filter.return_value.first.return_value = portfolio
        mock_db.commit = MagicMock()

        with patch(
            "src.api.routes.positions.PositionService.get_position_by_id",
            return_value=pos,
        ):
            resp = client.patch(
                "/api/v1/positions/1",
                json={"target_weight": 25.5},
            )
        assert resp.status_code == 200
        assert pos.target_weight == 25.5

    def test_update_not_found(self, client):
        with patch(
            "src.api.routes.positions.PositionService.get_position_by_id",
            return_value=None,
        ):
            resp = client.patch(
                "/api/v1/positions/999",
                json={"notes": "test"},
            )
        assert resp.status_code == 404


# ═══════════════════════════════════════════════════════════════════════════════
# POST /positions/prices — batch price refresh
# ═══════════════════════════════════════════════════════════════════════════════


class TestRefreshPrices:
    def test_refresh_all(self, client, mock_db):
        positions = [
            _make_position(id=1, ticker="AAPL", portfolio_id=10),
            _make_position(id=2, ticker="MSFT", portfolio_id=10),
        ]
        mock_db.commit = MagicMock()

        with (
            patch(
                "src.api.routes.positions.PositionService.list_user_positions",
                return_value=positions,
            ),
            patch(
                "src.api.routes.positions._fetch_current_prices",
                return_value={"AAPL": 180.0, "MSFT": 360.0},
            ),
            patch(
                "src.api.routes.positions.PositionService.update_prices",
                return_value=1,
            ),
        ):
            resp = client.post("/api/v1/positions/prices", json={})
        assert resp.status_code == 200
        data = resp.json()
        assert data["updated"] >= 1
        assert "AAPL" in data["tickers"]

    def test_refresh_empty_portfolio(self, client):
        with patch(
            "src.api.routes.positions.PositionService.list_user_positions",
            return_value=[],
        ):
            resp = client.post("/api/v1/positions/prices", json={})
        assert resp.status_code == 200
        assert resp.json()["updated"] == 0

    def test_refresh_specific_tickers(self, client, mock_db):
        positions = [_make_position(id=1, ticker="AAPL", portfolio_id=10)]
        mock_db.commit = MagicMock()

        with (
            patch(
                "src.api.routes.positions.PositionService.list_user_positions",
                return_value=positions,
            ),
            patch(
                "src.api.routes.positions._fetch_current_prices",
                return_value={"AAPL": 180.0},
            ),
            patch(
                "src.api.routes.positions.PositionService.update_prices",
                return_value=1,
            ),
        ):
            resp = client.post(
                "/api/v1/positions/prices",
                json={"tickers": ["AAPL"]},
            )
        assert resp.status_code == 200


# ═══════════════════════════════════════════════════════════════════════════════
# SERIALISATION
# ═══════════════════════════════════════════════════════════════════════════════


class TestSerialisation:
    """Verify _serialise_position output matches API contract."""

    def test_all_fields_present(self, client, mock_db):
        pos = _make_position(id=1, portfolio_id=10)
        portfolio = Mock()
        portfolio.id = 10
        portfolio.user_id = 1
        mock_db.query.return_value.filter.return_value.first.return_value = portfolio

        with patch(
            "src.api.routes.positions.PositionService.get_position_by_id",
            return_value=pos,
        ):
            resp = client.get("/api/v1/positions/1")
        data = resp.json()
        expected_keys = {
            "id",
            "portfolio_id",
            "ticker",
            "company_name",
            "quantity",
            "avg_cost",
            "current_price",
            "market_value",
            "cost_basis",
            "unrealized_pnl",
            "unrealized_pnl_pct",
            "realized_pnl",
            "weight",
            "target_weight",
            "source",
            "side",
            "is_paper",
            "notes",
            "created_at",
            "updated_at",
        }
        assert expected_keys.issubset(set(data.keys()))

    def test_pnl_percent_zero_cost(self, client, mock_db):
        pos = _make_position(id=1, portfolio_id=10)
        pos.cost_basis = Decimal("0")
        portfolio = Mock()
        portfolio.id = 10
        portfolio.user_id = 1
        mock_db.query.return_value.filter.return_value.first.return_value = portfolio

        with patch(
            "src.api.routes.positions.PositionService.get_position_by_id",
            return_value=pos,
        ):
            resp = client.get("/api/v1/positions/1")
        assert resp.json()["unrealized_pnl_pct"] == 0


# ═══════════════════════════════════════════════════════════════════════════════
# TRADING.PY — Auto-Create Default Portfolio
# ═══════════════════════════════════════════════════════════════════════════════


class TestAutoCreateDefaultPortfolio:
    """Test the _get_or_create_default_portfolio helper in trading.py."""

    def test_returns_existing_default(self):
        from src.api.routes.trading import _get_or_create_default_portfolio

        db = MagicMock()
        user = Mock(id=1)
        existing_default = Mock(id=10, is_default=True)
        db.query.return_value.filter.return_value.first.return_value = existing_default

        result = _get_or_create_default_portfolio(db, user, None)
        assert result.id == 10

    def test_creates_default_when_none_exists(self):
        from src.api.routes.trading import _get_or_create_default_portfolio

        db = MagicMock()
        user = Mock(id=1)
        # First query (existing default) → None
        db.query.return_value.filter.return_value.first.return_value = None

        with (
            patch(
                "src.database.models.PortfolioType",
                create=True,
                DEFAULT="default",
            ) as mock_pt,
            patch(
                "src.database.models.UserPortfolio",
                create=True,
            ) as mock_portfolio_cls,
        ):
            mock_pt.DEFAULT = "default"
            instance = MagicMock()
            instance.id = 99
            mock_portfolio_cls.return_value = instance

            _get_or_create_default_portfolio(db, user, None)

        assert db.add.called
        assert db.flush.called

    def test_returns_specified_portfolio(self):
        from src.api.routes.trading import _get_or_create_default_portfolio

        db = MagicMock()
        user = Mock(id=1)
        portfolio = Mock(id=42)
        db.query.return_value.filter.return_value.first.return_value = portfolio

        result = _get_or_create_default_portfolio(db, user, "42")
        assert result.id == 42
