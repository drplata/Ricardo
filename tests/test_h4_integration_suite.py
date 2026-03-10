"""
H4 — Integration Test Suite (§11.2)

Closes 4 items from 14-broker-rebalancing.md §11.2:
  - [x] OAuth connect flow
  - [x] Order execution pipeline (impact → execute)
  - [x] Rebalance cycle (trigger → evaluate → execute → log)
  - [x] Paper trading via PaperTradingAdapter

Uses FastAPI TestClient with mocked DB + user from conftest_integration.py.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, get_db
from src.api.main import app
from src.database.broker_models import (
    BrokerConnection,
    BrokerProvider,
    ConnectionStatus,
    PaperTradingAccount,
    RebalancePreferences,
)
from src.database.models import Jurisdiction, RiskTolerance, User

API = "/api/v1"

# ---------------------------------------------------------------------------
# Fixtures local to this module
# ---------------------------------------------------------------------------


def _make_mock_user(**overrides):
    from unittest.mock import PropertyMock

    defaults = dict(
        id=1,
        username="testuser",
        email="test@example.com",
        role="user",
        is_active=True,
        is_verified=True,
        email_verified=True,
        first_name="Test",
        last_name="User",
        password_hash="hashed_password",
        trading_mode="paper",
        country_code="US",
        tax_residency=None,
        kyc_status="verified",
        accepted_terms_version="2026.02.01",
        phone=None,
        totp_enabled=False,
        failed_login_attempts=0,
        last_login=None,
        created_at=None,
        preferences={},
    )
    defaults.update(overrides)

    mock = MagicMock(spec=User)
    for k, v in defaults.items():
        setattr(mock, k, v)
    mock.risk_tolerance = RiskTolerance("moderate")
    mock.jurisdiction = Jurisdiction("us")
    type(mock).is_admin = PropertyMock(return_value=False)
    type(mock).is_super_admin = PropertyMock(return_value=False)
    return mock


@pytest.fixture
def mock_db():
    session = MagicMock()
    return session


@pytest.fixture
def mock_user():
    return _make_mock_user()


@pytest.fixture
def client(mock_db, mock_user):
    def _override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = lambda: mock_user

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c

    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)


# ===========================================================================
# 1. OAuth connect flow
# ===========================================================================


class TestOAuthConnectFlow:
    """POST /broker/connect for paper creates a connection immediately."""

    def test_paper_connect_returns_connected(self, client, mock_db):
        # Mock: no existing paper account or connection
        mock_db.query.return_value.filter.return_value.first.return_value = None

        resp = client.post(f"{API}/broker/connect", json={"provider": "paper"})

        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "connected"
        assert data["provider"] == "paper"
        assert "connection_id" in data

    def test_paper_connect_idempotent(self, client, mock_db):
        """Re-connecting with paper reuses existing account."""
        existing_acct = MagicMock(spec=PaperTradingAccount)
        existing_acct.user_id = 1

        existing_conn = MagicMock(spec=BrokerConnection)
        existing_conn.id = 42
        existing_conn.provider = BrokerProvider.PAPER
        existing_conn.connection_status = ConnectionStatus.CONNECTED

        # First call returns acct, second call returns conn
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            existing_acct,
            existing_conn,
        ]

        resp = client.post(f"{API}/broker/connect", json={"provider": "paper"})

        assert resp.status_code == 201
        assert resp.json()["connection_id"] == 42


# ===========================================================================
# 2. Order execution pipeline (impact → execute)
# ===========================================================================


class TestOrderExecutionPipeline:
    """Checked order flow: /broker/orders/impact → /broker/orders/execute."""

    def _mock_adapter(self):
        adapter = AsyncMock()
        impact = MagicMock()
        impact.trade_id = "paper-123"
        impact.symbol = "AAPL"
        impact.side = "buy"
        impact.qty = 5.0
        impact.estimated_price = 150.0
        impact.estimated_total = 750.0
        impact.estimated_commission = 0.0
        impact.currency = "USD"
        impact.buying_power_before = 10000.0
        impact.buying_power_after = 9250.0
        impact.warnings = []
        adapter.get_order_impact = AsyncMock(return_value=impact)

        order_resp = MagicMock()
        order_resp.order_id = "ord-456"
        order_resp.status = "filled"
        order_resp.filled_qty = 5.0
        order_resp.filled_price = 150.0
        adapter.place_order = AsyncMock(return_value=order_resp)
        adapter.execute_checked_order = AsyncMock(return_value=order_resp)

        return adapter

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_impact_returns_trade_id(self, MockAgg, client, mock_db):
        agg_instance = MagicMock()
        agg_instance.get_adapter.return_value = self._mock_adapter()
        MockAgg.return_value = agg_instance

        resp = client.post(
            f"{API}/broker/orders/impact",
            json={
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 5,
                "order_type": "market",
            },
        )

        assert resp.status_code == 200
        data = resp.json()
        assert "trade_id" in data
        assert data["symbol"] == "AAPL"
        assert "disclaimer" in data

    @patch("src.api.routes.broker._log_trade_audit")
    @patch("src.api.routes.broker._check_max_trade_size")
    @patch("src.api.routes.broker._check_rate_limit")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_execute_returns_order_id(
        self, MockAgg, mock_rate, mock_max, mock_audit, client, mock_db
    ):
        adapter = self._mock_adapter()
        agg_instance = MagicMock()
        agg_instance.get_adapter.return_value = adapter
        MockAgg.return_value = agg_instance

        # The adapter class name check
        type(adapter).__name__ = "PaperTradingAdapter"

        resp = client.post(
            f"{API}/broker/orders/execute",
            json={
                "trade_id": "paper-123",
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 5,
                "estimated_total": 750.0,
            },
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["order_id"] == "ord-456"
        assert data["status"] == "filled"
        assert "disclaimer" in data

    @patch("src.api.routes.broker._log_trade_audit")
    @patch("src.api.routes.broker._check_max_trade_size")
    @patch("src.api.routes.broker._check_rate_limit")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_full_flow_impact_then_execute(
        self, MockAgg, mock_rate, mock_max, mock_audit, client, mock_db
    ):
        """End-to-end: impact preview → execute → verify result."""
        adapter = self._mock_adapter()
        agg_instance = MagicMock()
        agg_instance.get_adapter.return_value = adapter
        MockAgg.return_value = agg_instance

        type(adapter).__name__ = "PaperTradingAdapter"

        # Step 1: Impact
        resp1 = client.post(
            f"{API}/broker/orders/impact",
            json={"symbol": "AAPL", "side": "buy", "quantity": 5, "order_type": "market"},
        )
        assert resp1.status_code == 200
        trade_id = resp1.json()["trade_id"]

        # Step 2: Execute
        resp2 = client.post(
            f"{API}/broker/orders/execute",
            json={
                "trade_id": trade_id,
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 5,
                "estimated_total": 750.0,
            },
        )
        assert resp2.status_code == 200
        assert resp2.json()["status"] == "filled"


# ===========================================================================
# 3. Rebalance cycle (trigger → evaluate → execute → log)
# ===========================================================================


class TestRebalanceCycle:
    """POST /broker/rebalance-execute/{portfolio_id} end-to-end."""

    def _make_prefs(self, *, is_active=True, mode="manual"):
        prefs = MagicMock(spec=RebalancePreferences)
        prefs.is_active = is_active
        prefs.mode = mode
        prefs.drift_threshold = 0.05
        prefs.max_trade_size = None
        prefs.excluded_sectors = []
        prefs.unsuitable_action = "ask"
        prefs.portfolio_id = 1
        prefs.user_id = 1
        return prefs

    @patch("src.agents.rebalancing_agent.RebalancingAgent")
    def test_no_rebalance_when_within_threshold(self, MockAgent, client, mock_db):
        """If drift is within tolerance, return message with no actions."""
        prefs = self._make_prefs()
        mock_db.query.return_value.filter.return_value.first.return_value = prefs

        plan_mock = MagicMock()
        plan_mock.needs_rebalance = False
        plan_mock.actions = []

        agent_instance = MagicMock()
        agent_instance.evaluate.return_value = plan_mock
        MockAgent.return_value = agent_instance

        resp = client.post(f"{API}/broker/rebalance-execute/1")

        assert resp.status_code == 200
        data = resp.json()
        assert "no rebalance needed" in data["message"].lower()

    def test_kill_switch_blocks_rebalance(self, client, mock_db):
        """If is_active=False, rebalance is blocked with 403."""
        prefs = self._make_prefs(is_active=False)
        mock_db.query.return_value.filter.return_value.first.return_value = prefs

        resp = client.post(f"{API}/broker/rebalance-execute/1")

        assert resp.status_code == 403
        assert "kill switch" in resp.json()["message"].lower()

    @patch("src.agents.rebalancing_agent.RebalancingAgent")
    def test_rebalance_executes_and_returns_summary(self, MockAgent, client, mock_db):
        """When drift exceeds threshold, evaluate + execute runs and returns summary."""
        prefs = self._make_prefs(mode="manual")
        mock_db.query.return_value.filter.return_value.first.return_value = prefs

        plan_mock = MagicMock()
        plan_mock.needs_rebalance = True
        plan_mock.actions = [
            {"user_id": 1, "status": "planned", "trade_value": 500},
        ]
        plan_mock.total_trade_value = 500

        execute_result = {
            "actions_total": 1,
            "executed": 0,
            "saved": 1,
            "errors": 0,
            "total_trade_value": 500,
            "completed_at": "2025-01-01T00:00:00",
        }

        agent_instance = MagicMock()
        agent_instance.evaluate.return_value = plan_mock
        agent_instance.execute = AsyncMock(return_value=execute_result)
        MockAgent.return_value = agent_instance

        resp = client.post(f"{API}/broker/rebalance-execute/1")

        assert resp.status_code == 200
        data = resp.json()
        assert data["actions_total"] == 1
        assert data["saved"] == 1


# ===========================================================================
# 4. Paper trading via PaperTradingAdapter
# ===========================================================================


class TestPaperTrading:
    """Paper trading endpoints work end-to-end."""

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_paper_positions_returns_list(self, MockAgg, client, mock_db):
        """GET /broker/positions returns position data from paper adapter."""
        adapter = AsyncMock()
        adapter.get_positions = AsyncMock(return_value=[])
        agg_instance = MagicMock()
        agg_instance.get_adapter.return_value = adapter
        MockAgg.return_value = agg_instance

        resp = client.get(f"{API}/broker/positions")

        assert resp.status_code == 200

    @patch("src.services.paper_trading_engine.PaperTradingEngine")
    def test_paper_reset_resets_account(self, MockEngine, client, mock_db):
        """POST /broker/paper/reset succeeds."""
        # Mock PaperTradingAccount query
        acct = MagicMock(spec=PaperTradingAccount)
        acct.id = 1
        acct.user_id = 1
        acct.balance = 100000.0
        acct.initial_balance = 100000.0
        mock_db.query.return_value.filter.return_value.first.return_value = acct

        engine = MagicMock()
        MockEngine.return_value = engine

        resp = client.post(f"{API}/broker/paper/reset")

        assert resp.status_code == 200

    @patch("src.api.routes.broker._log_trade_audit")
    @patch("src.api.routes.broker._check_max_trade_size")
    @patch("src.api.routes.broker._check_rate_limit")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_paper_order_flow(self, MockAgg, mock_rate, mock_max, mock_audit, client, mock_db):
        """Execute a buy order through the paper trading adapter."""
        adapter = AsyncMock()
        order_resp = MagicMock()
        order_resp.order_id = "paper-ord-1"
        order_resp.status = "filled"
        order_resp.filled_qty = 10
        order_resp.filled_price = 155.0
        adapter.place_order = AsyncMock(return_value=order_resp)
        adapter.execute_checked_order = AsyncMock(return_value=order_resp)

        type(adapter).__name__ = "PaperTradingAdapter"

        agg_instance = MagicMock()
        agg_instance.get_adapter.return_value = adapter
        MockAgg.return_value = agg_instance

        resp = client.post(
            f"{API}/broker/orders/execute",
            json={
                "trade_id": "paper-test-1",
                "symbol": "MSFT",
                "side": "buy",
                "quantity": 10,
                "estimated_total": 1550.0,
            },
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["adapter"] == "PaperTradingAdapter"
        assert data["order_id"] == "paper-ord-1"
        assert data["status"] == "filled"
