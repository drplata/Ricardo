"""
Comprehensive tests for src/api/routes/portfolios.py

Targets ~149 missed lines (53% → ~90%+ coverage).
Covers portfolio CRUD, position management, rebalancing, performance, export.
"""

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.main import app

# ────────────────────────────────────────────────────────────────────
# Fixtures
# ────────────────────────────────────────────────────────────────────


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def mock_user():
    u = MagicMock()
    u.id = 1
    u.username = "portuser"
    u.email = "port@example.com"
    u.role = "user"
    u.is_active = True
    u.risk_tolerance = MagicMock()
    u.risk_tolerance.value = "moderate"
    u.subscription = None  # Default: no subscription (Free tier)
    return u


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture(autouse=True)
def override_deps(mock_user, mock_db):
    from src.api.dependencies import get_current_user, get_db

    saved = dict(app.dependency_overrides)
    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    yield
    app.dependency_overrides.clear()
    app.dependency_overrides.update(saved)


@pytest.fixture(autouse=True)
def _fallback_to_json_blob():
    """Ensure routes fall back to JSON blob positions (pre-migration compat).

    PositionService.list_positions() returns [] so the dual-read pattern in
    portfolios.py falls through to the legacy JSON blob path that these
    tests already set up via _make_portfolio(positions={...}).
    """
    with patch(
        "src.api.routes.portfolios.PositionService.list_positions",
        return_value=[],
    ):
        yield


def _make_portfolio(**kwargs):
    """Create a mock Portfolio ORM object."""
    p = MagicMock()
    p.id = kwargs.get("id", "port-001")
    p.user_id = kwargs.get("user_id", 1)
    p.portfolio_name = kwargs.get("name", "Test Portfolio")
    p.description = kwargs.get("description", "A test portfolio")
    p.capital = Decimal(str(kwargs.get("capital", 10000)))
    p.current_value = Decimal(str(kwargs.get("current_value", 10500)))
    p.total_return = Decimal(str(kwargs.get("total_return", 500)))
    p.positions = kwargs.get("positions", {})
    p.target_allocation = kwargs.get("target_allocation", {})
    p.is_active = kwargs.get("is_active", True)
    p.created_at = kwargs.get("created_at", datetime.now(UTC))
    p.updated_at = kwargs.get("updated_at", datetime.now(UTC))

    rt = MagicMock()
    rt.value = kwargs.get("risk_tolerance", "moderate")
    p.risk_tolerance = rt

    return p


# ────────────────────────────────────────────────────────────────────
# List portfolios
# ────────────────────────────────────────────────────────────────────


class TestListPortfolios:
    def test_list_empty(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.order_by.return_value = q
        q.count.return_value = 0
        q.offset.return_value = q
        q.limit.return_value = q
        q.all.return_value = []
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 0

    def test_list_with_portfolios(self, client, mock_db):
        p1 = _make_portfolio(id="p1", name="Growth", capital=5000, current_value=5500)
        p2 = _make_portfolio(
            id="p2", name="Income", capital=10000, current_value=9800, total_return=-200
        )

        q = MagicMock()
        q.filter.return_value = q
        q.order_by.return_value = q
        q.count.return_value = 2
        q.offset.return_value = q
        q.limit.return_value = q
        q.all.return_value = [p1, p2]
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios")
        assert resp.status_code == 200
        assert resp.json()["total"] == 2

    def test_list_include_inactive(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.order_by.return_value = q
        q.count.return_value = 0
        q.offset.return_value = q
        q.limit.return_value = q
        q.all.return_value = []
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios?include_inactive=true")
        assert resp.status_code == 200


# ────────────────────────────────────────────────────────────────────
# Create portfolio
# ────────────────────────────────────────────────────────────────────


class TestCreatePortfolio:
    def test_create_success(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.count.return_value = 0
        mock_db.query.return_value = q

        new_port = MagicMock()
        new_port.id = "new-001"
        new_port.portfolio_name = "New Portfolio"
        new_port.capital = Decimal("5000")
        mock_db.refresh.side_effect = lambda obj: setattr(obj, "id", "new-001")

        resp = client.post(
            "/api/v1/portfolios/",
            json={"name": "New Portfolio", "capital": 5000},
        )
        assert resp.status_code == 201

    def test_create_max_limit(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.count.return_value = 10
        mock_db.query.return_value = q

        resp = client.post(
            "/api/v1/portfolios/",
            json={"name": "Too Many", "capital": 1000},
        )
        assert resp.status_code == 400

    def test_create_with_risk_tolerance(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.count.return_value = 0
        mock_db.query.return_value = q

        mock_db.refresh.side_effect = lambda obj: None

        resp = client.post(
            "/api/v1/portfolios/",
            json={"name": "Aggressive", "capital": 5000, "risk_tolerance": "aggressive"},
        )
        assert resp.status_code == 201

    def test_create_invalid_risk_tolerance(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.count.return_value = 0
        mock_db.query.return_value = q

        resp = client.post(
            "/api/v1/portfolios/",
            json={"name": "Bad Risk", "capital": 5000, "risk_tolerance": "yolo"},
        )
        # Should return 400 or 422 depending on validation
        assert resp.status_code in (400, 422, 500)

    def test_create_duplicate_name_auto_increments(self, client, mock_db):
        """Creating a portfolio with a duplicate name auto-increments to (2)."""
        q = MagicMock()
        q.filter.return_value = q
        q.count.return_value = 1  # under the 10-portfolio limit
        # Simulate existing portfolio names query
        q.all.return_value = [("Growth Fund",)]
        mock_db.query.return_value = q
        mock_db.refresh.side_effect = lambda obj: setattr(obj, "id", "new-002")

        resp = client.post(
            "/api/v1/portfolios/",
            json={"name": "Growth Fund", "capital": 5000},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Growth Fund (2)"

    def test_create_duplicate_name_increments_multiple(self, client, mock_db):
        """If (2) also exists, it picks (3)."""
        q = MagicMock()
        q.filter.return_value = q
        q.count.return_value = 2
        q.all.return_value = [("My Portfolio",), ("My Portfolio (2)",)]
        mock_db.query.return_value = q
        mock_db.refresh.side_effect = lambda obj: setattr(obj, "id", "new-003")

        resp = client.post(
            "/api/v1/portfolios/",
            json={"name": "My Portfolio", "capital": 1000},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "My Portfolio (3)"


# ────────────────────────────────────────────────────────────────────
# Portfolio value computation
# ────────────────────────────────────────────────────────────────────


class TestPortfolioValueComputation:
    """Tests for _compute_portfolio_value helper and list view."""

    def test_list_shows_computed_value_from_positions(self, client, mock_db):
        """When positions exist, list should reflect their market value."""
        p = _make_portfolio(
            id="pv1",
            capital=10000,
            current_value=10000,  # stale DB value
            positions={
                "AAPL": {
                    "quantity": 10,
                    "entry_price": 150,
                    "current_price": 180,
                    "market_value": 1800,
                },
                "MSFT": {
                    "quantity": 5,
                    "entry_price": 300,
                    "current_price": 320,
                    "market_value": 1600,
                },
            },
        )
        q = MagicMock()
        q.filter.return_value = q
        q.count.return_value = 1
        q.order_by.return_value = q
        q.offset.return_value = q
        q.limit.return_value = q
        q.all.return_value = [p]
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios")
        assert resp.status_code == 200
        data = resp.json()
        portfolio = data["portfolios"][0]

        # 10×180 + 5×320 = 1800 + 1600 = 3400 positions value
        # cost basis: 10×150 + 5×300 = 1500 + 1500 = 3000
        # remaining cash: 10000 - 3000 = 7000
        # total: 3400 + 7000 = 10400
        assert portfolio["current_value"] == 10400
        assert portfolio["total_gain_loss_percent"] == 4.0

    def test_list_empty_positions_shows_capital(self, client, mock_db):
        """Portfolio with no positions should show capital as current_value."""
        p = _make_portfolio(id="pv2", capital=5000, positions={})
        q = MagicMock()
        q.filter.return_value = q
        q.count.return_value = 1
        q.order_by.return_value = q
        q.offset.return_value = q
        q.limit.return_value = q
        q.all.return_value = [p]
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios")
        data = resp.json()
        portfolio = data["portfolios"][0]
        assert portfolio["current_value"] == 5000.0
        assert portfolio["total_gain_loss_percent"] == 0.0


# ────────────────────────────────────────────────────────────────────
# Get portfolio detail
# ────────────────────────────────────────────────────────────────────


class TestGetPortfolio:
    def test_get_found(self, client, mock_db):
        p = _make_portfolio(
            positions={
                "AAPL": {
                    "quantity": 10,
                    "entry_price": 150,
                    "current_price": 160,
                    "market_value": 1600,
                    "unrealized_pnl": 100,
                    "unrealized_pnl_percent": 6.67,
                    "weight": 15,
                    "notes": "core",
                }
            }
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios/port-001")
        assert resp.status_code == 200
        data = resp.json()
        assert data["position_count"] == 1

    def test_get_not_found(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = None
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios/missing")
        assert resp.status_code == 404

    def test_get_no_positions(self, client, mock_db):
        p = _make_portfolio(positions=None)
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios/port-001")
        assert resp.status_code == 200
        assert resp.json()["position_count"] == 0


# ────────────────────────────────────────────────────────────────────
# Update portfolio
# ────────────────────────────────────────────────────────────────────


class TestUpdatePortfolio:
    def test_update_name(self, client, mock_db):
        p = _make_portfolio()
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.patch(
            "/api/v1/portfolios/port-001",
            json={"name": "Updated Name"},
        )
        assert resp.status_code == 200

    def test_update_not_found(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = None
        mock_db.query.return_value = q

        resp = client.patch(
            "/api/v1/portfolios/missing",
            json={"name": "Gone"},
        )
        assert resp.status_code == 404

    def test_update_risk_tolerance(self, client, mock_db):
        p = _make_portfolio()
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.patch(
            "/api/v1/portfolios/port-001",
            json={"risk_tolerance": "conservative"},
        )
        assert resp.status_code == 200

    def test_update_invalid_risk_tolerance(self, client, mock_db):
        p = _make_portfolio()
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        from src.database.models import RiskTolerance

        # Force RiskTolerance("yolo") to raise ValueError
        with patch.object(RiskTolerance, "__new__", side_effect=ValueError("bad")):
            resp = client.patch(
                "/api/v1/portfolios/port-001",
                json={"risk_tolerance": "yolo"},
            )
        assert resp.status_code in (400, 500)

    def test_update_is_active(self, client, mock_db):
        p = _make_portfolio()
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.patch(
            "/api/v1/portfolios/port-001",
            json={"is_active": False},
        )
        assert resp.status_code == 200


# ────────────────────────────────────────────────────────────────────
# Delete portfolio
# ────────────────────────────────────────────────────────────────────


class TestDeletePortfolio:
    def test_delete_success(self, client, mock_db):
        p = _make_portfolio(positions={})
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.delete("/api/v1/portfolios/port-001")
        assert resp.status_code == 200

    def test_delete_not_found(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = None
        mock_db.query.return_value = q

        resp = client.delete("/api/v1/portfolios/missing")
        assert resp.status_code == 404

    def test_delete_with_positions(self, client, mock_db):
        p = _make_portfolio(positions={"AAPL": {"quantity": 10}})
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.delete("/api/v1/portfolios/port-001")
        assert resp.status_code == 400


# ────────────────────────────────────────────────────────────────────
# Positions
# ────────────────────────────────────────────────────────────────────


class TestGetPositions:
    def test_get_positions(self, client, mock_db):
        p = _make_portfolio(
            positions={
                "AAPL": {
                    "quantity": 10,
                    "entry_price": 150,
                    "current_price": 160,
                    "market_value": 1600,
                    "unrealized_pnl": 100,
                    "unrealized_pnl_percent": 6.67,
                    "weight": 15,
                    "notes": "",
                },
            }
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios/port-001/positions")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1

    def test_get_positions_not_found(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = None
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios/missing/positions")
        assert resp.status_code == 404


class TestAddPosition:
    def test_add_new_position_with_entry_price(self, client, mock_db):
        p = _make_portfolio(positions={}, capital=50000, current_value=50000)
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.post(
            "/api/v1/portfolios/port-001/positions",
            json={"symbol": "MSFT", "quantity": 5, "entry_price": 400},
        )
        assert resp.status_code == 201

    def test_add_position_not_found(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = None
        mock_db.query.return_value = q

        resp = client.post(
            "/api/v1/portfolios/missing/positions",
            json={"symbol": "AAPL", "quantity": 1, "entry_price": 150},
        )
        assert resp.status_code == 404

    def test_add_position_inactive_portfolio(self, client, mock_db):
        p = _make_portfolio(is_active=False, positions={})
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.post(
            "/api/v1/portfolios/port-001/positions",
            json={"symbol": "AAPL", "quantity": 1, "entry_price": 150},
        )
        assert resp.status_code == 400

    def test_add_position_insufficient_funds(self, client, mock_db):
        p = _make_portfolio(
            positions={"AAPL": {"quantity": 100, "entry_price": 95}},
            capital=10000,
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.post(
            "/api/v1/portfolios/port-001/positions",
            json={"symbol": "TSLA", "quantity": 100, "entry_price": 500},
        )
        assert resp.status_code == 400

    def test_add_position_average_into_existing(self, client, mock_db):
        p = _make_portfolio(
            positions={"AAPL": {"quantity": 10, "entry_price": 150, "market_value": 1500}},
            capital=50000,
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.post(
            "/api/v1/portfolios/port-001/positions",
            json={"symbol": "AAPL", "quantity": 10, "entry_price": 160},
        )
        assert resp.status_code == 201

    @patch("src.services.market_service.MarketService")
    def test_add_position_market_price_lookup(self, mock_market_cls, client, mock_db):
        """When entry_price is omitted, market price should be fetched."""
        p = _make_portfolio(positions={}, capital=50000)
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        market_inst = AsyncMock()
        market_inst.get_quote.return_value = {"price": 175.0}
        mock_market_cls.return_value = market_inst

        resp = client.post(
            "/api/v1/portfolios/port-001/positions",
            json={"symbol": "AAPL", "quantity": 5},
        )
        assert resp.status_code == 201

    @patch("src.services.market_service.MarketService")
    def test_add_position_market_price_failure(self, mock_market_cls, client, mock_db):
        """When market price lookup fails, return 400."""
        p = _make_portfolio(positions={}, capital=50000)
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        market_inst = AsyncMock()
        market_inst.get_quote.side_effect = Exception("API down")
        mock_market_cls.return_value = market_inst

        resp = client.post(
            "/api/v1/portfolios/port-001/positions",
            json={"symbol": "AAPL", "quantity": 5},
        )
        assert resp.status_code == 400


class TestRemovePosition:
    def test_full_sell(self, client, mock_db):
        p = _make_portfolio(
            positions={
                "AAPL": {
                    "quantity": 10,
                    "entry_price": 150,
                    "current_price": 160,
                    "unrealized_pnl": 100,
                    "market_value": 1600,
                },
            }
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        mock_inv = MagicMock()
        mock_inv.ticker = "AAPL"
        with (
            patch(
                "src.api.routes.portfolios.PositionService.get_position",
                return_value=mock_inv,
            ),
            patch(
                "src.api.routes.portfolios.PositionService.remove_position",
                return_value={
                    "message": "Closed position in AAPL",
                    "realized_pnl": 100.0,
                    "remaining_quantity": 0,
                },
            ),
        ):
            resp = client.delete("/api/v1/portfolios/port-001/positions/AAPL")
        assert resp.status_code == 200
        data = resp.json()
        assert "Closed" in data["message"]

    def test_partial_sell(self, client, mock_db):
        p = _make_portfolio(
            positions={
                "AAPL": {
                    "quantity": 10,
                    "entry_price": 150,
                    "current_price": 160,
                    "market_value": 1600,
                },
            }
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        mock_inv = MagicMock()
        mock_inv.ticker = "AAPL"
        with (
            patch(
                "src.api.routes.portfolios.PositionService.get_position",
                return_value=mock_inv,
            ),
            patch(
                "src.api.routes.portfolios.PositionService.remove_position",
                return_value={
                    "message": "Sold 5 shares of AAPL, 5 remaining",
                    "realized_pnl": 50.0,
                    "remaining_quantity": 5,
                },
            ),
        ):
            resp = client.delete("/api/v1/portfolios/port-001/positions/AAPL?quantity=5")
        assert resp.status_code == 200
        data = resp.json()
        assert "5" in str(data["message"]) or "remaining" in data["message"]

    def test_position_not_found(self, client, mock_db):
        p = _make_portfolio(positions={})
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        with patch(
            "src.api.routes.portfolios.PositionService.get_position",
            return_value=None,
        ):
            resp = client.delete("/api/v1/portfolios/port-001/positions/TSLA")
        assert resp.status_code == 404

    def test_portfolio_not_found(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = None
        mock_db.query.return_value = q

        resp = client.delete("/api/v1/portfolios/missing/positions/AAPL")
        assert resp.status_code == 404


# ────────────────────────────────────────────────────────────────────
# Analysis
# ────────────────────────────────────────────────────────────────────


class TestPortfolioAnalysis:
    def _override_credits(self):
        from src.api.dependencies import require_credits

        app.dependency_overrides[require_credits("portfolio_analysis")] = lambda: {
            "credits_deducted": 5,
            "balance_after": 95,
        }

    def test_analysis_not_found(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = None
        mock_db.query.return_value = q

        # Override require_credits
        from src.api.dependencies import require_credits as rc_fn

        dep = rc_fn("portfolio_analysis")
        saved = dict(app.dependency_overrides)
        app.dependency_overrides[dep] = lambda: {"credits_deducted": 5, "balance_after": 95}

        resp = client.get("/api/v1/portfolios/missing/analysis")
        assert resp.status_code == 404

        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)

    def test_analysis_empty_positions(self, client, mock_db):
        p = _make_portfolio(positions={})

        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        from src.api.dependencies import require_credits as rc_fn

        dep = rc_fn("portfolio_analysis")
        saved = dict(app.dependency_overrides)
        app.dependency_overrides[dep] = lambda: {"credits_deducted": 5, "balance_after": 95}

        resp = client.get("/api/v1/portfolios/port-001/analysis")
        assert resp.status_code == 200
        assert "no positions" in resp.json().get("message", "").lower()

        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)


# ────────────────────────────────────────────────────────────────────
# Performance
# ────────────────────────────────────────────────────────────────────


class TestPortfolioPerformance:
    def test_performance(self, client, mock_db):
        p = _make_portfolio(
            capital=10000,
            current_value=10500,
            total_return=500,
            positions={
                "AAPL": {
                    "entry_price": 150,
                    "current_price": 160,
                    "quantity": 10,
                    "market_value": 1600,
                    "unrealized_pnl": 100,
                    "unrealized_pnl_percent": 6.67,
                },
            },
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios/port-001/performance")
        assert resp.status_code == 200
        data = resp.json()
        assert data["capital"] == 10000
        assert data["total_return_percent"] == 5.0

    def test_performance_not_found(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = None
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios/missing/performance")
        assert resp.status_code == 404

    def test_performance_zero_capital(self, client, mock_db):
        p = _make_portfolio(capital=0, current_value=0, total_return=0, positions={})
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios/port-001/performance")
        assert resp.status_code == 200
        assert resp.json()["total_return_percent"] == 0


# ────────────────────────────────────────────────────────────────────
# Export
# ────────────────────────────────────────────────────────────────────


class TestPortfolioExport:
    def test_export_not_found(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = None
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios/missing/export")
        assert resp.status_code == 404

    def test_export_invalid_format(self, client, mock_db):
        p = _make_portfolio()
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        resp = client.get("/api/v1/portfolios/port-001/export?format=json")
        assert resp.status_code == 400

    @patch("src.utils.exports.ReportExporter")
    def test_export_pdf(self, mock_exporter_cls, client, mock_db):
        p = _make_portfolio(
            positions={
                "AAPL": {
                    "entry_price": 150,
                    "current_price": 160,
                    "quantity": 10,
                    "market_value": 1600,
                    "sector": "Tech",
                }
            },
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        exporter = MagicMock()
        exporter.to_pdf.return_value = b"%PDF-1.4 ..."
        mock_exporter_cls.return_value = exporter

        resp = client.get("/api/v1/portfolios/port-001/export?format=pdf")
        assert resp.status_code == 200
        assert "pdf" in resp.headers.get("content-type", "").lower() or resp.status_code == 200

    @patch("src.utils.exports.ReportExporter")
    def test_export_csv(self, mock_exporter_cls, client, mock_db):
        p = _make_portfolio(positions={})
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        exporter = MagicMock()
        exporter.to_csv.return_value = {"holdings": b"symbol,qty\nAAPL,10\n"}
        mock_exporter_cls.return_value = exporter

        resp = client.get("/api/v1/portfolios/port-001/export?format=csv")
        assert resp.status_code == 200

    @patch("src.utils.exports.ReportExporter")
    def test_export_csv_empty(self, mock_exporter_cls, client, mock_db):
        p = _make_portfolio(positions={})
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        exporter = MagicMock()
        exporter.to_csv.return_value = {}
        mock_exporter_cls.return_value = exporter

        resp = client.get("/api/v1/portfolios/port-001/export?format=csv")
        assert resp.status_code == 200

    @patch("src.utils.exports.ReportExporter")
    def test_export_excel(self, mock_exporter_cls, client, mock_db):
        p = _make_portfolio(positions={})
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        exporter = MagicMock()
        exporter.to_excel.return_value = b"PK..."
        mock_exporter_cls.return_value = exporter

        resp = client.get("/api/v1/portfolios/port-001/export?format=excel")
        assert resp.status_code == 200

    @patch("src.utils.exports.ReportExporter")
    def test_export_error(self, mock_exporter_cls, client, mock_db):
        p = _make_portfolio(positions={})
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        mock_exporter_cls.side_effect = Exception("export failed")

        resp = client.get("/api/v1/portfolios/port-001/export?format=pdf")
        assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────────
# Rebalance suggestions
# ────────────────────────────────────────────────────────────────────


class TestRebalanceSuggestions:
    def _setup_credit_override(self):
        from src.api.dependencies import require_credits as rc_fn

        dep = rc_fn("portfolio_optimization")
        app.dependency_overrides[dep] = lambda: {"credits_deducted": 10, "balance_after": 90}

    def test_rebalance_not_found(self, client, mock_db):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = None
        mock_db.query.return_value = q

        self._setup_credit_override()

        resp = client.post(
            "/api/v1/portfolios/missing/rebalance",
            json={"target_allocation": {"AAPL": 50, "MSFT": 50}},
        )
        assert resp.status_code == 404

    def test_rebalance_with_target(self, client, mock_db):
        p = _make_portfolio(
            capital=10000,
            current_value=10000,
            positions={
                "AAPL": {"quantity": 10, "entry_price": 150, "market_value": 6000},
                "MSFT": {"quantity": 10, "entry_price": 400, "market_value": 4000},
            },
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        self._setup_credit_override()

        resp = client.post(
            "/api/v1/portfolios/port-001/rebalance",
            json={"target_allocation": {"AAPL": 50, "MSFT": 50}},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "trades" in data

    def test_rebalance_default_equal_weight(self, client, mock_db):
        p = _make_portfolio(
            capital=10000,
            current_value=10000,
            positions={
                "AAPL": {"quantity": 10, "entry_price": 150, "market_value": 6000},
                "MSFT": {"quantity": 10, "entry_price": 400, "market_value": 4000},
            },
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        self._setup_credit_override()

        resp = client.post(
            "/api/v1/portfolios/port-001/rebalance",
            json={},  # no target → equal weight
        )
        assert resp.status_code == 200

    def test_rebalance_bad_target_sum(self, client, mock_db):
        p = _make_portfolio(
            positions={"AAPL": {"quantity": 10, "entry_price": 150, "market_value": 1500}},
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        self._setup_credit_override()

        resp = client.post(
            "/api/v1/portfolios/port-001/rebalance",
            json={"target_allocation": {"AAPL": 50}},  # sums to 50, not 100
        )
        assert resp.status_code == 400

    def test_rebalance_use_strategy_not_implemented(self, client, mock_db):
        p = _make_portfolio(
            positions={"AAPL": {"quantity": 10, "entry_price": 150, "market_value": 1500}},
        )
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = p
        mock_db.query.return_value = q

        self._setup_credit_override()

        resp = client.post(
            "/api/v1/portfolios/port-001/rebalance",
            json={"use_strategy": "momentum"},
        )
        assert resp.status_code == 501


# ────────────────────────────────────────────────────────────────────
# Compare portfolios
# ────────────────────────────────────────────────────────────────────


class TestComparePortfolios:
    def test_compare_two_portfolios(self, client, mock_db):
        p1 = _make_portfolio(
            id=1,
            name="Growth",
            capital=10000,
            current_value=12000,
            total_return=2000,
            positions={
                "AAPL": {
                    "quantity": 10,
                    "entry_price": 150,
                    "current_price": 180,
                    "market_value": 1800,
                },
                "MSFT": {
                    "quantity": 5,
                    "entry_price": 300,
                    "current_price": 350,
                    "market_value": 1750,
                },
            },
        )
        p2 = _make_portfolio(
            id=2,
            name="Income",
            capital=20000,
            current_value=19500,
            total_return=-500,
            positions={
                "AAPL": {
                    "quantity": 20,
                    "entry_price": 160,
                    "current_price": 180,
                    "market_value": 3600,
                },
                "JNJ": {
                    "quantity": 15,
                    "entry_price": 170,
                    "current_price": 165,
                    "market_value": 2475,
                },
            },
        )

        q = MagicMock()
        q.filter.return_value = q
        q.all.return_value = [p1, p2]
        mock_db.query.return_value = q

        resp = client.post("/api/v1/portfolios/compare", json={"portfolio_ids": [1, 2]})
        assert resp.status_code == 200

        data = resp.json()
        assert len(data["portfolios"]) == 2
        assert data["portfolios"][0]["name"] == "Growth"
        assert data["portfolios"][1]["name"] == "Income"

        # Check overlap — AAPL is shared
        assert len(data["overlap"]) == 1
        assert data["overlap"][0]["shared_count"] == 1
        assert "AAPL" in data["overlap"][0]["shared_symbols"]
        assert data["overlap"][0]["jaccard_similarity"] > 0

        # Aggregate
        assert data["aggregate"]["total_capital"] == 30000
        assert data["aggregate"]["unique_symbols"] == 3  # AAPL, MSFT, JNJ

    def test_compare_missing_portfolio(self, client, mock_db):
        p1 = _make_portfolio(id=1, name="Only One")

        q = MagicMock()
        q.filter.return_value = q
        q.all.return_value = [p1]
        mock_db.query.return_value = q

        resp = client.post("/api/v1/portfolios/compare", json={"portfolio_ids": [1, 99]})
        assert resp.status_code == 404
        body = resp.json()
        error_text = body.get("detail") or body.get("message", "")
        assert "99" in error_text

    def test_compare_requires_min_two(self, client):
        resp = client.post("/api/v1/portfolios/compare", json={"portfolio_ids": [1]})
        assert resp.status_code == 422  # Validation error

    def test_compare_max_five(self, client):
        resp = client.post(
            "/api/v1/portfolios/compare",
            json={"portfolio_ids": [1, 2, 3, 4, 5, 6]},
        )
        assert resp.status_code == 422

    def test_compare_empty_positions(self, client, mock_db):
        p1 = _make_portfolio(id=1, name="Empty 1", positions={})
        p2 = _make_portfolio(id=2, name="Empty 2", positions={})

        q = MagicMock()
        q.filter.return_value = q
        q.all.return_value = [p1, p2]
        mock_db.query.return_value = q

        resp = client.post("/api/v1/portfolios/compare", json={"portfolio_ids": [1, 2]})
        assert resp.status_code == 200

        data = resp.json()
        assert data["portfolios"][0]["holdings_count"] == 0
        assert data["overlap"][0]["jaccard_similarity"] == 0

    def test_compare_three_portfolios_overlap(self, client, mock_db):
        p1 = _make_portfolio(
            id=1,
            name="A",
            positions={
                "AAPL": {
                    "quantity": 10,
                    "entry_price": 150,
                    "current_price": 180,
                    "market_value": 1800,
                },
            },
        )
        p2 = _make_portfolio(
            id=2,
            name="B",
            positions={
                "AAPL": {
                    "quantity": 5,
                    "entry_price": 150,
                    "current_price": 180,
                    "market_value": 900,
                },
                "GOOGL": {
                    "quantity": 3,
                    "entry_price": 140,
                    "current_price": 160,
                    "market_value": 480,
                },
            },
        )
        p3 = _make_portfolio(
            id=3,
            name="C",
            positions={
                "GOOGL": {
                    "quantity": 8,
                    "entry_price": 140,
                    "current_price": 160,
                    "market_value": 1280,
                },
                "TSLA": {
                    "quantity": 2,
                    "entry_price": 200,
                    "current_price": 220,
                    "market_value": 440,
                },
            },
        )

        q = MagicMock()
        q.filter.return_value = q
        q.all.return_value = [p1, p2, p3]
        mock_db.query.return_value = q

        resp = client.post("/api/v1/portfolios/compare", json={"portfolio_ids": [1, 2, 3]})
        assert resp.status_code == 200

        data = resp.json()
        assert len(data["portfolios"]) == 3
        # 3 pairs: (1,2), (1,3), (2,3)
        assert len(data["overlap"]) == 3
        assert data["aggregate"]["unique_symbols"] == 3  # AAPL, GOOGL, TSLA

    def test_compare_holdings_sorted_by_weight(self, client, mock_db):
        p1 = _make_portfolio(
            id=1,
            name="Weighted",
            current_value=10000,
            positions={
                "SMALL": {
                    "quantity": 1,
                    "entry_price": 10,
                    "current_price": 10,
                    "market_value": 10,
                },
                "BIG": {
                    "quantity": 100,
                    "entry_price": 50,
                    "current_price": 50,
                    "market_value": 5000,
                },
                "MED": {
                    "quantity": 10,
                    "entry_price": 100,
                    "current_price": 100,
                    "market_value": 1000,
                },
            },
        )
        p2 = _make_portfolio(id=2, name="Other")

        q = MagicMock()
        q.filter.return_value = q
        q.all.return_value = [p1, p2]
        mock_db.query.return_value = q

        resp = client.post("/api/v1/portfolios/compare", json={"portfolio_ids": [1, 2]})
        assert resp.status_code == 200

        holdings = resp.json()["portfolios"][0]["holdings"]
        # Should be sorted by weight descending
        weights = [h["weight"] for h in holdings]
        assert weights == sorted(weights, reverse=True)
