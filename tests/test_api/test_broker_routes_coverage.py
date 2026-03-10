"""
Comprehensive tests for src/api/routes/broker.py

Targets 337 missed lines out of 546 total (35% → ~90%+ coverage).
Covers helpers, connection management, orders, batch, paper, rebalance.
"""

import time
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
    u.username = "testuser"
    u.email = "test@example.com"
    u.role = "user"
    u.is_active = True
    u.email_verified = True
    u.jurisdiction = "US"
    u.trading_enabled = True
    u.terms_accepted_at = datetime.now(UTC)
    u.terms_version = "1.0"
    u.kyc_verified = True
    u.risk_profile = "moderate"
    return u


@pytest.fixture
def mock_db():
    db = MagicMock()
    # Make .filter() chainable (returns itself so .filter().filter() works)
    filter_mock = db.query.return_value.filter.return_value
    filter_mock.filter.return_value = filter_mock
    filter_mock.first.return_value = None
    filter_mock.all.return_value = []
    filter_mock.order_by.return_value.first.return_value = None
    filter_mock.order_by.return_value.all.return_value = []
    return db


@pytest.fixture(autouse=True)
def override_deps(mock_user, mock_db):
    from src.api.dependencies import get_current_user, get_db

    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    yield mock_db
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def reset_rate_buckets():
    """Clear per-user rate-limit state between tests."""
    from src.api.routes.broker import (
        _activities_timestamps,
        _rate_buckets,
        _sync_timestamps,
    )

    _rate_buckets.clear()
    _sync_timestamps.clear()
    _activities_timestamps.clear()
    yield
    _rate_buckets.clear()
    _sync_timestamps.clear()
    _activities_timestamps.clear()


# ────────────────────────────────────────────────────────────────────
# Helpers for building mock objects
# ────────────────────────────────────────────────────────────────────


def _mock_connection(**overrides):
    c = MagicMock()
    c.id = overrides.get("id", 10)
    c.user_id = overrides.get("user_id", 1)
    c.provider = MagicMock()
    c.provider.value = overrides.get("provider", "paper")
    c.brokerage_name = overrides.get("brokerage_name", "Paper Trading")
    c.is_active = overrides.get("is_active", True)
    c.is_primary = overrides.get("is_primary", False)
    c.connection_status = MagicMock()
    c.connection_status.value = overrides.get("connection_status", "connected")
    c.last_sync_at = overrides.get("last_sync_at", None)
    c.error_message = overrides.get("error_message", None)
    c.created_at = overrides.get("created_at", datetime(2025, 1, 1, tzinfo=UTC))
    c.provider_user_id = overrides.get("provider_user_id", None)
    c.provider_user_secret = overrides.get("provider_user_secret", None)
    return c


def _mock_order_response(**overrides):
    r = MagicMock()
    r.order_id = overrides.get("order_id", "ord-123")
    r.status = overrides.get("status", "filled")
    r.filled_qty = overrides.get("filled_qty", 10.0)
    r.filled_price = overrides.get("filled_price", 150.0)
    return r


def _mock_paper_account(**overrides):
    a = MagicMock()
    a.id = overrides.get("id", 99)
    a.user_id = overrides.get("user_id", 1)
    a.balance = overrides.get("balance", Decimal("100000"))
    a.initial_balance = overrides.get("initial_balance", Decimal("100000"))
    return a


def _mock_adapter(is_paper=True):
    adapter = MagicMock()
    adapter.place_order = AsyncMock(return_value=_mock_order_response())
    adapter.get_account = AsyncMock(
        return_value=MagicMock(
            account_id="acct-1",
            status="active",
            currency="USD",
            cash=50000.0,
            portfolio_value=100000.0,
            buying_power=50000.0,
            equity=100000.0,
        )
    )
    adapter.get_positions = AsyncMock(return_value=[])
    adapter.get_order_impact = AsyncMock(
        return_value=MagicMock(
            trade_id="paper-001",
            symbol="AAPL",
            side="buy",
            qty=10,
            estimated_price=150.0,
            estimated_total=1500.0,
            estimated_commission=0.0,
            currency="USD",
            buying_power_before=50000.0,
            buying_power_after=48500.0,
            warnings=[],
        )
    )
    adapter.get_order_history = AsyncMock(return_value=[])
    adapter.cancel_order = AsyncMock(return_value=True)
    adapter.execute_checked_order = AsyncMock(return_value=_mock_order_response())
    cls_name = "PaperTradingAdapter" if is_paper else "SnapTradeAdapter"
    type(adapter).__name__ = cls_name
    return adapter


def _billing_pass():
    """Return a BillingService mock that allows all actions."""
    b = MagicMock()
    b.check_credits_for_action.return_value = {
        "can_perform": True,
        "current_balance": 999,
    }
    b.deduct_credits_for_action.return_value = None
    return b


# ────────────────────────────────────────────────────────────────────
# 1. Helper functions
# ────────────────────────────────────────────────────────────────────


class TestCheckRateLimit:
    """Lines 42-49: _check_rate_limit (token-bucket)."""

    def test_first_call_passes(self):
        from src.api.routes.broker import _check_rate_limit

        _check_rate_limit(user_id=999)  # should not raise

    def test_rapid_second_call_raises_429(self):
        from fastapi import HTTPException

        from src.api.routes.broker import _check_rate_limit

        _check_rate_limit(user_id=998)
        with pytest.raises(HTTPException) as exc:
            _check_rate_limit(user_id=998)
        assert exc.value.status_code == 429
        assert "Rate limited" in exc.value.detail

    def test_after_cooldown_passes(self):
        from src.api.routes.broker import (
            _TRADE_MIN_INTERVAL,
            _check_rate_limit,
            _rate_buckets,
        )

        _check_rate_limit(user_id=997)
        # Pretend last trade was 2s ago
        import time as _t

        _rate_buckets[997] = _t.monotonic() - (_TRADE_MIN_INTERVAL + 0.1)
        _check_rate_limit(user_id=997)


class TestCheckSyncRateLimit:
    """Lines 60-74: _check_sync_rate_limit (4x/day)."""

    def test_allows_up_to_max(self):
        from src.api.routes.broker import _check_sync_rate_limit

        for _ in range(4):
            _check_sync_rate_limit(user_id=900)

    def test_fifth_call_raises_429(self):
        from fastapi import HTTPException

        from src.api.routes.broker import _check_sync_rate_limit

        for _ in range(4):
            _check_sync_rate_limit(user_id=901)
        with pytest.raises(HTTPException) as exc:
            _check_sync_rate_limit(user_id=901)
        assert exc.value.status_code == 429
        assert "Sync limit" in exc.value.detail

    def test_old_stamps_pruned(self):
        from src.api.routes.broker import (
            _check_sync_rate_limit,
            _sync_timestamps,
        )

        # Add 4 entries that are >24h old
        old = time.time() - 90000
        _sync_timestamps[902] = [old, old, old, old]
        _check_sync_rate_limit(user_id=902)  # should pass


class TestCheckActivitiesRateLimit:
    """Lines 84-95: _check_activities_rate_limit (1x/24h)."""

    def test_first_call_passes(self):
        from src.api.routes.broker import (
            _check_activities_rate_limit,
        )

        _check_activities_rate_limit(user_id=800)

    def test_second_call_raises_429(self):
        from fastapi import HTTPException

        from src.api.routes.broker import (
            _check_activities_rate_limit,
        )

        _check_activities_rate_limit(user_id=801)
        with pytest.raises(HTTPException) as exc:
            _check_activities_rate_limit(user_id=801)
        assert exc.value.status_code == 429
        assert "Activities already fetched" in exc.value.detail

    def test_after_cooldown_passes(self):
        from src.api.routes.broker import (
            _activities_timestamps,
            _check_activities_rate_limit,
        )

        _activities_timestamps[802] = time.time() - 90000
        _check_activities_rate_limit(user_id=802)


class TestCheckMaxTradeSize:
    """Lines 100-102 region: _check_max_trade_size."""

    def test_no_prefs_passes(self):
        from src.api.routes.broker import _check_max_trade_size

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        _check_max_trade_size(1, "AAPL", 5000.0, db)

    def test_under_limit_passes(self):
        from src.api.routes.broker import _check_max_trade_size

        prefs = MagicMock()
        prefs.max_trade_size = Decimal("10000")
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = prefs
        _check_max_trade_size(1, "AAPL", 5000.0, db)

    def test_over_limit_raises_400(self):
        from fastapi import HTTPException

        from src.api.routes.broker import _check_max_trade_size

        prefs = MagicMock()
        prefs.max_trade_size = Decimal("1000")
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = prefs
        with pytest.raises(HTTPException) as exc:
            _check_max_trade_size(1, "AAPL", 5000.0, db)
        assert exc.value.status_code == 400
        assert "exceeds" in exc.value.detail

    def test_no_max_set_passes(self):
        from src.api.routes.broker import _check_max_trade_size

        prefs = MagicMock()
        prefs.max_trade_size = None
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = prefs
        _check_max_trade_size(1, "AAPL", 99999.0, db)


class TestCheckTradingOptedIn:
    """Lines 113-115 region: _check_trading_opted_in."""

    def test_no_prefs_raises_403(self):
        from fastapi import HTTPException

        from src.api.routes.broker import _check_trading_opted_in

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(HTTPException) as exc:
            _check_trading_opted_in(1, db)
        assert exc.value.status_code == 403
        assert "Trading not enabled" in exc.value.detail

    def test_no_mode_raises_403(self):
        from fastapi import HTTPException

        from src.api.routes.broker import _check_trading_opted_in

        prefs = MagicMock()
        prefs.mode = None
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = prefs
        with pytest.raises(HTTPException) as exc:
            _check_trading_opted_in(1, db)
        assert exc.value.status_code == 403

    def test_with_mode_passes(self):
        from src.api.routes.broker import _check_trading_opted_in

        prefs = MagicMock()
        prefs.mode = "manual"
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = prefs
        _check_trading_opted_in(1, db)


class TestRunComplianceGates:
    """Lines 123-190: _run_compliance_gates."""

    @patch(
        "src.api.middleware.compliance_gates._terms_current",
        return_value=True,
    )
    @patch(
        "src.api.middleware.compliance_gates._kyc_verified",
        return_value=True,
    )
    @patch(
        "src.api.middleware.compliance_gates._has_risk_profile",
        return_value=True,
    )
    @patch(
        "src.api.middleware.compliance_gates._has_disclosure_ack",
        return_value=True,
    )
    def test_all_gates_pass(self, _ack, _risk, _kyc, _terms, mock_user):
        from src.api.routes.broker import _run_compliance_gates

        db = MagicMock()
        # paper-only user (no live conn)
        db.query.return_value.filter.return_value.first.return_value = None
        _run_compliance_gates(mock_user, db)

    @patch(
        "src.api.middleware.compliance_gates._terms_current",
        return_value=False,
    )
    @patch(
        "src.api.middleware.compliance_gates._kyc_verified",
        return_value=True,
    )
    @patch(
        "src.api.middleware.compliance_gates._has_risk_profile",
        return_value=True,
    )
    @patch(
        "src.api.middleware.compliance_gates._has_disclosure_ack",
        return_value=True,
    )
    def test_terms_not_current_raises(self, _ack, _risk, _kyc, _terms, mock_user):
        from fastapi import HTTPException

        from src.api.routes.broker import _run_compliance_gates

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(HTTPException) as exc:
            _run_compliance_gates(mock_user, db)
        assert exc.value.status_code == 403

    @patch(
        "src.api.middleware.compliance_gates._terms_current",
        return_value=True,
    )
    @patch(
        "src.api.middleware.compliance_gates._kyc_verified",
        return_value=False,
    )
    @patch(
        "src.api.middleware.compliance_gates._has_risk_profile",
        return_value=True,
    )
    @patch(
        "src.api.middleware.compliance_gates._has_disclosure_ack",
        return_value=True,
    )
    def test_kyc_fails_for_live_user(self, _ack, _risk, _kyc, _terms, mock_user):
        from fastapi import HTTPException

        from src.api.routes.broker import _run_compliance_gates

        db = MagicMock()
        # live connection exists
        live_conn = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = live_conn
        with pytest.raises(HTTPException) as exc:
            _run_compliance_gates(mock_user, db)
        assert exc.value.status_code == 403


class TestLogTradeAudit:
    """Lines ~200-220: _log_trade_audit."""

    def test_logs_buy_action(self):
        from src.api.routes.broker import _log_trade_audit

        db = MagicMock()
        _log_trade_audit(
            db,
            user_id=1,
            portfolio_id=5,
            symbol="AAPL",
            side="buy",
            qty=10,
            order_id="o-1",
            order_status="filled",
        )
        db.add.assert_called_once()

    def test_logs_sell_action(self):
        from src.api.routes.broker import _log_trade_audit

        db = MagicMock()
        _log_trade_audit(
            db,
            user_id=1,
            portfolio_id=None,
            symbol="TSLA",
            side="sell",
            qty=5,
            order_id="o-2",
            order_status="pending",
        )
        db.add.assert_called_once()

    @patch(
        "src.database.broker_models.RebalanceAction",
        side_effect=Exception("DB err"),
    )
    def test_swallows_exception(self, _ra):
        from src.api.routes.broker import _log_trade_audit

        db = MagicMock()
        # Should not raise
        _log_trade_audit(
            db,
            user_id=1,
            portfolio_id=1,
            symbol="X",
            side="buy",
            qty=1,
            order_id="o-3",
            order_status="failed",
        )


# ────────────────────────────────────────────────────────────────────
# 2. Provider listing
# ────────────────────────────────────────────────────────────────────


class TestListProviders:
    """GET /broker/providers."""

    @patch("src.api.routes.broker.config")
    def test_returns_providers(self, mock_cfg, client):
        mock_cfg.SNAPTRADE_CLIENT_ID = "cid"
        mock_cfg.SNAPTRADE_CONSUMER_KEY = "ckey"
        resp = client.get("/api/v1/broker/providers")
        assert resp.status_code == 200
        data = resp.json()
        assert data["providers"]["paper"]["available"] is True
        assert data["providers"]["snaptrade"]["available"] is True

    @patch("src.api.routes.broker.config")
    def test_snaptrade_unavailable_when_unconfigured(self, mock_cfg, client):
        mock_cfg.SNAPTRADE_CLIENT_ID = ""
        mock_cfg.SNAPTRADE_CONSUMER_KEY = ""
        resp = client.get("/api/v1/broker/providers")
        data = resp.json()
        assert data["providers"]["snaptrade"]["available"] is False


# ────────────────────────────────────────────────────────────────────
# 3. POST /broker/connect
# ────────────────────────────────────────────────────────────────────


class TestConnectBroker:
    """Lines 211-231+: POST /broker/connect."""

    def test_connect_paper_new_account(self, client, mock_db):
        # No existing account or connection
        mock_db.query.return_value.filter.return_value.first.return_value = None
        conn = MagicMock()
        conn.id = 42
        # second call to .first() returns None (no conn) then
        # after db.add the conn is available
        mock_db.query.return_value.filter.return_value.first.side_effect = [None, None]

        # Patch BrokerConnection constructor to track it
        with (
            patch("src.api.routes.broker.PaperTradingAccount"),
            patch("src.api.routes.broker.BrokerConnection") as bc_cls,
        ):
            bc_instance = MagicMock()
            bc_instance.id = 42
            bc_cls.return_value = bc_instance
            resp = client.post(
                "/api/v1/broker/connect",
                json={"provider": "paper"},
            )
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "connected"
        assert data["provider"] == "paper"

    def test_connect_paper_existing_account(self, client, mock_db):
        existing_acct = _mock_paper_account()
        existing_conn = _mock_connection(provider="paper")
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            existing_acct,
            existing_conn,
        ]
        resp = client.post(
            "/api/v1/broker/connect",
            json={"provider": "paper"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["provider"] == "paper"

    @patch("src.config.settings.config")
    @patch("src.api.routes.broker.config")
    def test_connect_snaptrade_not_configured(self, mock_cfg, mock_cfg2, client):
        for c in (mock_cfg, mock_cfg2):
            c.SNAPTRADE_CLIENT_ID = ""
            c.SNAPTRADE_CONSUMER_KEY = ""
        resp = client.post(
            "/api/v1/broker/connect",
            json={"provider": "snaptrade"},
        )
        assert resp.status_code == 503

    @patch("src.config.settings.config")
    @patch("src.api.routes.broker.config")
    def test_connect_snaptrade_success(self, mock_cfg, mock_cfg2, client, mock_db):
        for c in (mock_cfg, mock_cfg2):
            c.SNAPTRADE_CLIENT_ID = "cid"
            c.SNAPTRADE_CONSUMER_KEY = "ckey"
            c.SNAPTRADE_REDIRECT_URI = "https://app/callback"

        mock_db.query.return_value.filter.return_value.first.return_value = None

        mock_resp_reg = MagicMock()
        mock_resp_reg.status_code = 200
        mock_resp_reg.json.return_value = {"userSecret": "sec123"}

        mock_resp_login = MagicMock()
        mock_resp_login.status_code = 200
        mock_resp_login.json.return_value = {"redirectURI": "https://snap.example/auth"}

        mock_http_client = AsyncMock()
        mock_http_client.post = AsyncMock(side_effect=iter([mock_resp_reg, mock_resp_login]))

        with (
            patch(
                "src.utils.snaptrade_auth.snaptrade_request_auth",
                return_value=({}, {}),
            ),
            patch("src.core.http_client.get_http_client", return_value=mock_http_client),
            patch(
                "src.utils.crypto.encrypt_broker_secret",
                return_value="enc",
            ),
            patch("src.api.routes.broker.BrokerConnection") as bc_cls,
        ):
            inst = MagicMock()
            inst.id = 77
            bc_cls.return_value = inst
            resp = client.post(
                "/api/v1/broker/connect",
                json={"provider": "snaptrade"},
            )

        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "pending"
        assert data["redirect_url"] == "https://snap.example/auth"

    @patch("src.config.settings.config")
    @patch("src.api.routes.broker.config")
    def test_connect_snaptrade_user_exists_with_secret(self, mock_cfg, mock_cfg2, client, mock_db):
        for c in (mock_cfg, mock_cfg2):
            c.SNAPTRADE_CLIENT_ID = "cid"
            c.SNAPTRADE_CONSUMER_KEY = "ckey"
            c.SNAPTRADE_REDIRECT_URI = "https://app/cb"

        existing_conn = _mock_connection(
            provider="snaptrade",
            provider_user_secret="enc_secret",
        )
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            None,
            existing_conn,
            existing_conn,
        ]

        reg_resp = MagicMock()
        reg_resp.status_code = 409
        reg_resp.json.return_value = {}
        reg_resp.text = "already exists"

        del_resp = MagicMock()
        del_resp.status_code = 200

        rereg_resp = MagicMock()
        rereg_resp.status_code = 200
        rereg_resp.json.return_value = {"userSecret": "newsec"}

        login_resp = MagicMock()
        login_resp.status_code = 200
        login_resp.json.return_value = {"redirectURI": "https://snap/link"}

        mock_http = AsyncMock()
        mock_http.post = AsyncMock(side_effect=iter([reg_resp, rereg_resp, login_resp]))
        mock_http.delete = AsyncMock(return_value=del_resp)

        with (
            patch(
                "src.utils.snaptrade_auth.snaptrade_request_auth",
                return_value=({}, {}),
            ),
            patch("src.core.http_client.get_http_client", return_value=mock_http),
            patch(
                "src.utils.crypto.encrypt_broker_secret",
                return_value="enc2",
            ),
        ):
            resp = client.post(
                "/api/v1/broker/connect",
                json={"provider": "snaptrade"},
            )
        assert resp.status_code == 201

    @patch("src.config.settings.config")
    @patch("src.api.routes.broker.config")
    def test_connect_snaptrade_no_secret_reregister(self, mock_cfg, mock_cfg2, client, mock_db):
        for c in (mock_cfg, mock_cfg2):
            c.SNAPTRADE_CLIENT_ID = "cid"
            c.SNAPTRADE_CONSUMER_KEY = "ckey"
            c.SNAPTRADE_REDIRECT_URI = ""

        existing_conn = _mock_connection(provider="snaptrade", provider_user_secret=None)
        mock_db.query.return_value.filter.return_value.first.side_effect = [
            None,
            existing_conn,
            existing_conn,
        ]

        reg_resp = MagicMock()
        reg_resp.status_code = 400
        reg_resp.text = "already exists"

        del_resp = MagicMock()
        del_resp.status_code = 200

        rereg_resp = MagicMock()
        rereg_resp.status_code = 200
        rereg_resp.json.return_value = {"userSecret": "newsec"}

        login_resp = MagicMock()
        login_resp.status_code = 200
        login_resp.json.return_value = {"loginLink": "https://snap/l"}

        mock_http = AsyncMock()
        mock_http.post = AsyncMock(side_effect=iter([reg_resp, rereg_resp, login_resp]))
        mock_http.delete = AsyncMock(return_value=del_resp)

        with (
            patch(
                "src.utils.snaptrade_auth.snaptrade_request_auth",
                return_value=({}, {}),
            ),
            patch("src.core.http_client.get_http_client", return_value=mock_http),
            patch(
                "src.utils.crypto.encrypt_broker_secret",
                return_value="enc3",
            ),
        ):
            resp = client.post(
                "/api/v1/broker/connect",
                json={"provider": "snaptrade"},
            )
        assert resp.status_code == 201

    @patch("src.config.settings.config")
    @patch("src.api.routes.broker.config")
    def test_connect_snaptrade_no_secret_after_reregister_502(
        self, mock_cfg, mock_cfg2, client, mock_db
    ):
        for c in (mock_cfg, mock_cfg2):
            c.SNAPTRADE_CLIENT_ID = "cid"
            c.SNAPTRADE_CONSUMER_KEY = "ckey"
            c.SNAPTRADE_REDIRECT_URI = ""

        mock_db.query.return_value.filter.return_value.first.return_value = None

        reg_resp = MagicMock()
        reg_resp.status_code = 400
        reg_resp.text = "exists"

        rereg_resp = MagicMock()
        rereg_resp.status_code = 500
        rereg_resp.text = "internal error"

        del_resp = MagicMock()
        del_resp.status_code = 200

        mock_http = AsyncMock()
        mock_http.post = AsyncMock(side_effect=iter([reg_resp, rereg_resp]))
        mock_http.delete = AsyncMock(return_value=del_resp)

        with (
            patch(
                "src.utils.snaptrade_auth.snaptrade_request_auth",
                return_value=({}, {}),
            ),
            patch("src.core.http_client.get_http_client", return_value=mock_http),
        ):
            resp = client.post(
                "/api/v1/broker/connect",
                json={"provider": "snaptrade"},
            )
        assert resp.status_code == 502

    def test_connect_invalid_provider(self, client):
        resp = client.post(
            "/api/v1/broker/connect",
            json={"provider": "robinhood"},
        )
        assert resp.status_code == 422


# ────────────────────────────────────────────────────────────────────
# 4. POST /broker/callback-confirm
# ────────────────────────────────────────────────────────────────────


class TestCallbackConfirm:
    """Lines 328-496: POST /broker/callback-confirm."""

    def test_no_connection_404(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            None
        )
        resp = client.post(
            "/api/v1/broker/callback-confirm",
            json={"authorization_id": "auth-1"},
        )
        assert resp.status_code == 404

    def test_confirm_success_no_snaptrade_lookup(self, client, mock_db):
        conn = _mock_connection(
            provider="snaptrade",
            connection_status="pending",
        )
        conn.connection_status = MagicMock()
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            conn
        )

        with patch("src.api.routes.broker.config") as cfg:
            cfg.SNAPTRADE_CLIENT_ID = ""
            cfg.SNAPTRADE_CONSUMER_KEY = ""
            resp = client.post(
                "/api/v1/broker/callback-confirm",
                json={"authorization_id": "auth-1"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "connected"
        assert data["authorization_id"] == "auth-1"

    def test_confirm_fetches_brokerage_name(self, client, mock_db):
        conn = _mock_connection(
            provider="snaptrade",
            provider_user_secret="enc_s",
            provider_user_id="si_1",
        )
        conn.brokerage_name = None
        conn.connection_status = MagicMock()
        conn.last_sync_at = None
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            conn
        )

        acct_resp = MagicMock()
        acct_resp.status_code = 200
        acct_resp.json.return_value = [{"institution_name": "Fidelity"}]

        mock_http = AsyncMock()
        mock_http.get = AsyncMock(return_value=acct_resp)

        with (
            patch("src.config.settings.config") as cfg2,
            patch("src.api.routes.broker.config") as cfg,
            patch("src.core.http_client.get_http_client", return_value=mock_http),
            patch(
                "src.utils.crypto.decrypt_broker_secret",
                return_value="sec",
            ),
            patch(
                "src.utils.snaptrade_auth.snaptrade_request_auth",
                return_value=({}, {}),
            ),
        ):
            for c in (cfg, cfg2):
                c.SNAPTRADE_CLIENT_ID = "cid"
                c.SNAPTRADE_CONSUMER_KEY = "ckey"
            resp = client.post(
                "/api/v1/broker/callback-confirm",
                json={"authorization_id": "auth-2"},
            )
        assert resp.status_code == 200
        assert resp.json()["brokerage_name"] == "Fidelity"

    def test_confirm_brokerage_lookup_exception_handled(self, client, mock_db):
        conn = _mock_connection(
            provider="snaptrade",
            provider_user_secret="enc_s",
            provider_user_id="si_1",
        )
        conn.brokerage_name = "DefaultBrokerage"
        conn.connection_status = MagicMock()
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            conn
        )

        with (
            patch("src.api.routes.broker.config") as cfg,
            patch(
                "src.utils.crypto.decrypt_broker_secret",
                side_effect=Exception("decrypt fail"),
            ),
        ):
            cfg.SNAPTRADE_CLIENT_ID = "cid"
            cfg.SNAPTRADE_CONSUMER_KEY = "ckey"
            resp = client.post(
                "/api/v1/broker/callback-confirm",
                json={"authorization_id": "auth-3"},
            )
        assert resp.status_code == 200
        assert resp.json()["brokerage_name"] == "DefaultBrokerage"

    def test_confirm_brokerage_dict_response(self, client, mock_db):
        """Handles non-list accounts response."""
        conn = _mock_connection(
            provider="snaptrade",
            provider_user_secret="enc_s",
            provider_user_id="si_1",
        )
        conn.brokerage_name = None
        conn.connection_status = MagicMock()
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            conn
        )

        acct_resp = MagicMock()
        acct_resp.status_code = 200
        acct_resp.json.return_value = [{"brokerage": {"name": "Schwab"}}]

        mock_http = AsyncMock()
        mock_http.get = AsyncMock(return_value=acct_resp)

        with (
            patch("src.config.settings.config") as cfg2,
            patch("src.api.routes.broker.config") as cfg,
            patch("src.core.http_client.get_http_client", return_value=mock_http),
            patch(
                "src.utils.crypto.decrypt_broker_secret",
                return_value="sec",
            ),
            patch(
                "src.utils.snaptrade_auth.snaptrade_request_auth",
                return_value=({}, {}),
            ),
        ):
            for c in (cfg, cfg2):
                c.SNAPTRADE_CLIENT_ID = "cid"
                c.SNAPTRADE_CONSUMER_KEY = "ckey"
            resp = client.post(
                "/api/v1/broker/callback-confirm",
                json={"authorization_id": "auth-4"},
            )
        assert resp.status_code == 200
        assert resp.json()["brokerage_name"] == "Schwab"


# ────────────────────────────────────────────────────────────────────
# 5. GET /broker/connections
# ────────────────────────────────────────────────────────────────────


class TestListConnections:
    """Lines 519-588: GET /broker/connections."""

    def test_empty_connections(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        resp = client.get("/api/v1/broker/connections")
        assert resp.status_code == 200
        assert resp.json()["connections"] == []

    def test_returns_connections(self, client, mock_db):
        c1 = _mock_connection(id=1, provider="paper")
        c2 = _mock_connection(
            id=2,
            provider="snaptrade",
            brokerage_name="Fidelity",
        )
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [
            c1,
            c2,
        ]
        resp = client.get("/api/v1/broker/connections")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["connections"]) == 2
        assert data["connections"][0]["id"] == 1

    def test_connection_with_last_sync(self, client, mock_db):
        c = _mock_connection(last_sync_at=datetime(2025, 6, 1, tzinfo=UTC))
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [c]
        resp = client.get("/api/v1/broker/connections")
        data = resp.json()
        assert data["connections"][0]["last_sync_at"] is not None


# ────────────────────────────────────────────────────────────────────
# 6. DELETE /broker/connections/{id}
# ────────────────────────────────────────────────────────────────────


class TestDisconnectBroker:
    """Lines 602-608: DELETE /broker/connections/{id}."""

    def test_disconnect_success(self, client, mock_db):
        conn = _mock_connection(id=10)
        mock_db.query.return_value.filter.return_value.first.return_value = conn
        resp = client.delete("/api/v1/broker/connections/10")
        assert resp.status_code == 200
        assert resp.json()["id"] == 10
        mock_db.delete.assert_called_once_with(conn)

    def test_disconnect_not_found(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        resp = client.delete("/api/v1/broker/connections/999")
        assert resp.status_code == 404


# ────────────────────────────────────────────────────────────────────
# 7. GET /broker/account
# ────────────────────────────────────────────────────────────────────


class TestGetBrokerAccount:
    """Lines 635-648: GET /broker/account."""

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_get_account_success(self, agg_cls, client):
        adapter = _mock_adapter()
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.get("/api/v1/broker/account")
        assert resp.status_code == 200
        data = resp.json()
        assert data["account_id"] == "acct-1"
        assert data["status"] == "active"

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_get_account_paper_mode(self, agg_cls, client):
        adapter = _mock_adapter(is_paper=True)
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.get("/api/v1/broker/account?mode=paper")
        assert resp.status_code == 200
        agg_cls.return_value.get_adapter.assert_called_once_with(1, force_paper=True)

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_get_account_error(self, agg_cls, client):
        adapter = _mock_adapter()
        adapter.get_account = AsyncMock(side_effect=Exception("boom"))
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.get("/api/v1/broker/account")
        assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────────
# 8. GET /broker/positions
# ────────────────────────────────────────────────────────────────────


class TestGetBrokerPositions:
    """GET /broker/positions."""

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_empty_positions(self, agg_cls, client):
        adapter = _mock_adapter()
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.get("/api/v1/broker/positions")
        assert resp.status_code == 200
        assert resp.json()["count"] == 0

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_positions_error(self, agg_cls, client):
        adapter = _mock_adapter()
        adapter.get_positions = AsyncMock(side_effect=RuntimeError("fail"))
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.get("/api/v1/broker/positions")
        assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────────
# 9. POST /broker/orders/impact (preview)
# ────────────────────────────────────────────────────────────────────


class TestOrderImpact:
    """Lines 770-777: POST /broker/orders/impact."""

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_order_impact_success(self, agg_cls, client):
        adapter = _mock_adapter()
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.post(
            "/api/v1/broker/orders/impact",
            json={
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 10,
                "order_type": "market",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["trade_id"] == "paper-001"
        assert "disclaimer" in data

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_order_impact_not_implemented(self, agg_cls, client):
        adapter = _mock_adapter()
        adapter.get_order_impact = AsyncMock(side_effect=NotImplementedError())
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.post(
            "/api/v1/broker/orders/impact",
            json={
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 10,
                "order_type": "market",
            },
        )
        assert resp.status_code == 501

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_order_impact_generic_error(self, agg_cls, client):
        adapter = _mock_adapter()
        adapter.get_order_impact = AsyncMock(side_effect=RuntimeError("fail"))
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.post(
            "/api/v1/broker/orders/impact",
            json={
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 10,
                "order_type": "market",
            },
        )
        assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────────
# 10. POST /broker/orders (direct order)
# ────────────────────────────────────────────────────────────────────


class TestPlaceBrokerOrder:
    """Lines 826-910: POST /broker/orders."""

    @patch("src.services.compliance_audit_bridge.log_order_placed")
    @patch("src.services.credit_costs.get_action_cost", return_value=1)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_place_order_success(self, agg_cls, bill_cls, _cost, _audit, client):
        adapter = _mock_adapter()
        agg_cls.return_value.get_adapter.return_value = adapter
        bill_cls.return_value = _billing_pass()
        resp = client.post(
            "/api/v1/broker/orders",
            json={
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 10,
                "order_type": "market",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["order_id"] == "ord-123"
        assert "disclaimer" in data

    @patch("src.services.credit_costs.get_action_cost", return_value=1)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_place_order_insufficient_credits(self, agg_cls, bill_cls, _cost, client):
        adapter = _mock_adapter()
        agg_cls.return_value.get_adapter.return_value = adapter
        b = MagicMock()
        b.check_credits_for_action.return_value = {
            "can_perform": False,
            "reason": "No credits",
            "current_balance": 0,
        }
        bill_cls.return_value = b
        resp = client.post(
            "/api/v1/broker/orders",
            json={
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 10,
                "order_type": "market",
            },
        )
        assert resp.status_code == 402

    @patch("src.services.compliance_audit_bridge.log_order_placed")
    @patch("src.services.credit_costs.get_action_cost", return_value=1)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_place_order_exception_rollback(self, agg_cls, bill_cls, _cost, _audit, client):
        adapter = _mock_adapter()
        adapter.place_order = AsyncMock(side_effect=RuntimeError("network"))
        agg_cls.return_value.get_adapter.return_value = adapter
        bill_cls.return_value = _billing_pass()
        resp = client.post(
            "/api/v1/broker/orders",
            json={
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 5,
                "order_type": "market",
            },
        )
        assert resp.status_code == 500

    def test_place_order_invalid_side(self, client):
        resp = client.post(
            "/api/v1/broker/orders",
            json={
                "symbol": "AAPL",
                "side": "short",
                "quantity": 10,
                "order_type": "market",
            },
        )
        assert resp.status_code == 422

    @patch("src.services.compliance_audit_bridge.log_order_placed")
    @patch("src.services.credit_costs.get_action_cost", return_value=0)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_place_order_paper_mode(self, agg_cls, bill_cls, _cost, _audit, client):
        adapter = _mock_adapter(is_paper=True)
        agg_cls.return_value.get_adapter.return_value = adapter
        bill_cls.return_value = _billing_pass()
        resp = client.post(
            "/api/v1/broker/orders",
            json={
                "symbol": "MSFT",
                "side": "sell",
                "quantity": 5,
                "order_type": "market",
                "mode": "paper",
            },
        )
        assert resp.status_code == 201


# ────────────────────────────────────────────────────────────────────
# 11. POST /broker/orders/execute (checked order)
# ────────────────────────────────────────────────────────────────────


class TestExecuteCheckedOrder:
    """POST /broker/orders/execute — checked flow."""

    @patch("src.services.compliance_audit_bridge.log_order_placed")
    @patch("src.services.credit_costs.get_action_cost", return_value=1)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    @patch("src.api.routes.broker._run_compliance_gates")
    def test_execute_paper_order(self, _gates, agg_cls, bill_cls, _cost, _audit, client):
        adapter = _mock_adapter(is_paper=True)
        agg_cls.return_value.get_adapter.return_value = adapter
        bill_cls.return_value = _billing_pass()
        resp = client.post(
            "/api/v1/broker/orders/execute",
            json={
                "trade_id": "paper-001",
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 10,
            },
        )
        assert resp.status_code == 200
        assert resp.json()["order_id"] == "ord-123"

    @patch("src.services.compliance_audit_bridge.log_order_placed")
    @patch("src.services.credit_costs.get_action_cost", return_value=1)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    @patch("src.api.routes.broker._run_compliance_gates")
    def test_execute_snaptrade_checked(self, _gates, agg_cls, bill_cls, _cost, _audit, client):
        adapter = _mock_adapter(is_paper=False)
        agg_cls.return_value.get_adapter.return_value = adapter
        bill_cls.return_value = _billing_pass()
        # opt-in prefs
        prefs = MagicMock()
        prefs.mode = "manual"
        prefs.max_trade_size = None
        with patch("src.api.routes.broker._check_trading_opted_in"):
            resp = client.post(
                "/api/v1/broker/orders/execute",
                json={
                    "trade_id": "snap-trade-123",
                    "symbol": "GOOG",
                    "side": "buy",
                    "quantity": 5,
                    "estimated_total": 800.0,
                },
            )
        assert resp.status_code == 200

    @patch("src.services.credit_costs.get_action_cost", return_value=1)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    @patch("src.api.routes.broker._run_compliance_gates")
    def test_execute_insufficient_credits(self, _gates, agg_cls, bill_cls, _cost, client):
        adapter = _mock_adapter(is_paper=True)
        agg_cls.return_value.get_adapter.return_value = adapter
        b = MagicMock()
        b.check_credits_for_action.return_value = {
            "can_perform": False,
            "reason": "No credits",
            "current_balance": 0,
        }
        bill_cls.return_value = b
        resp = client.post(
            "/api/v1/broker/orders/execute",
            json={
                "trade_id": "paper-001",
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 10,
            },
        )
        assert resp.status_code == 402

    @patch("src.core.sentry.capture_exception")
    @patch("src.services.compliance_audit_bridge.log_order_placed")
    @patch("src.services.credit_costs.get_action_cost", return_value=0)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    @patch("src.api.routes.broker._run_compliance_gates")
    def test_execute_exception_rollback_sentry(
        self, _gates, agg_cls, bill_cls, _cost, _audit, _sentry, client, mock_db
    ):
        adapter = _mock_adapter(is_paper=True)
        adapter.place_order = AsyncMock(side_effect=RuntimeError("boom"))
        agg_cls.return_value.get_adapter.return_value = adapter
        bill_cls.return_value = _billing_pass()
        resp = client.post(
            "/api/v1/broker/orders/execute",
            json={
                "trade_id": "local-001",
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 10,
            },
        )
        assert resp.status_code == 500
        mock_db.rollback.assert_called()


# ────────────────────────────────────────────────────────────────────
# 12. POST /broker/orders/batch
# ────────────────────────────────────────────────────────────────────


class TestBatchOrders:
    """Lines 1037-1141: POST /broker/orders/batch."""

    @patch("src.api.routes.broker._check_trading_opted_in")
    @patch("src.services.credit_costs.get_action_cost", return_value=0)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_batch_success(self, agg_cls, bill_cls, _cost, _opt, client):
        adapter = _mock_adapter()
        agg_cls.return_value.get_adapter.return_value = adapter
        bill_cls.return_value = _billing_pass()
        resp = client.post(
            "/api/v1/broker/orders/batch",
            json={
                "portfolio_id": 1,
                "orders": [
                    {
                        "symbol": "AAPL",
                        "side": "buy",
                        "quantity": 5,
                    },
                ],
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["executed"] == 1
        assert data["failed"] == 0
        assert "disclaimer" in data

    @patch("src.api.routes.broker._check_trading_opted_in")
    @patch("src.services.credit_costs.get_action_cost", return_value=1)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_batch_insufficient_credits(self, agg_cls, bill_cls, _cost, _opt, client):
        adapter = _mock_adapter()
        agg_cls.return_value.get_adapter.return_value = adapter
        b = MagicMock()
        b.check_credits_for_action.return_value = {
            "can_perform": False,
            "reason": "Low balance",
            "current_balance": 0,
        }
        bill_cls.return_value = b
        resp = client.post(
            "/api/v1/broker/orders/batch",
            json={
                "portfolio_id": 1,
                "orders": [
                    {
                        "symbol": "AAPL",
                        "side": "buy",
                        "quantity": 5,
                    },
                ],
            },
        )
        assert resp.status_code == 402

    @patch("src.api.routes.broker._check_trading_opted_in")
    @patch("src.services.credit_costs.get_action_cost", return_value=0)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_batch_partial_failure(self, agg_cls, bill_cls, _cost, _opt, client):
        adapter = _mock_adapter()
        # First order succeeds, second fails
        adapter.place_order = AsyncMock(
            side_effect=iter(
                [
                    _mock_order_response(),
                    RuntimeError("network"),
                ]
            )
        )
        agg_cls.return_value.get_adapter.return_value = adapter
        bill_cls.return_value = _billing_pass()
        resp = client.post(
            "/api/v1/broker/orders/batch",
            json={
                "portfolio_id": 1,
                "orders": [
                    {
                        "symbol": "AAPL",
                        "side": "buy",
                        "quantity": 5,
                    },
                    {
                        "symbol": "TSLA",
                        "side": "sell",
                        "quantity": 3,
                    },
                ],
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["executed"] == 1
        assert data["failed"] == 1

    @patch("src.api.routes.broker._check_trading_opted_in")
    @patch("src.services.credit_costs.get_action_cost", return_value=0)
    @patch("src.services.billing_service.BillingService")
    @patch("src.api.routes.broker.BrokerAggregator")
    def test_batch_http_exception_in_order(self, agg_cls, bill_cls, _cost, _opt, client):
        from fastapi import HTTPException

        adapter = _mock_adapter()
        adapter.place_order = AsyncMock(
            side_effect=HTTPException(status_code=429, detail="rate limited")
        )
        agg_cls.return_value.get_adapter.return_value = adapter
        bill_cls.return_value = _billing_pass()
        resp = client.post(
            "/api/v1/broker/orders/batch",
            json={
                "portfolio_id": 1,
                "orders": [
                    {
                        "symbol": "AAPL",
                        "side": "buy",
                        "quantity": 5,
                    },
                ],
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["failed"] == 1

    def test_batch_empty_orders_rejected(self, client):
        resp = client.post(
            "/api/v1/broker/orders/batch",
            json={"portfolio_id": 1, "orders": []},
        )
        assert resp.status_code == 422


# ────────────────────────────────────────────────────────────────────
# 13. GET /broker/orders (order history)
# ────────────────────────────────────────────────────────────────────


class TestGetBrokerOrders:
    """GET /broker/orders."""

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_get_orders_empty(self, agg_cls, client):
        adapter = _mock_adapter()
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.get("/api/v1/broker/orders")
        assert resp.status_code == 200
        assert resp.json()["count"] == 0

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_get_orders_error(self, agg_cls, client):
        adapter = _mock_adapter()
        adapter.get_order_history = AsyncMock(side_effect=RuntimeError("fail"))
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.get("/api/v1/broker/orders")
        assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────────
# 14. DELETE /broker/orders/{id}
# ────────────────────────────────────────────────────────────────────


class TestCancelBrokerOrder:
    """Lines 1203-1217: DELETE /broker/orders/{id}."""

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_cancel_success(self, agg_cls, client, mock_db):
        adapter = _mock_adapter()
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.delete("/api/v1/broker/orders/ord-1")
        assert resp.status_code == 200
        assert resp.json()["order_id"] == "ord-1"

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_cancel_not_found(self, agg_cls, client):
        adapter = _mock_adapter()
        adapter.cancel_order = AsyncMock(return_value=False)
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.delete("/api/v1/broker/orders/ord-x")
        assert resp.status_code == 400

    @patch("src.api.routes.broker.BrokerAggregator")
    def test_cancel_exception(self, agg_cls, client):
        adapter = _mock_adapter()
        adapter.cancel_order = AsyncMock(side_effect=RuntimeError("err"))
        agg_cls.return_value.get_adapter.return_value = adapter
        resp = client.delete("/api/v1/broker/orders/ord-y")
        assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────────
# 15. POST /broker/paper/reset
# ────────────────────────────────────────────────────────────────────


class TestResetPaperAccount:
    """Lines 1256-1281: POST /broker/paper/reset."""

    def test_reset_no_account_404(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post("/api/v1/broker/paper/reset")
        assert resp.status_code == 404

    @patch("src.services.paper_trading_engine.PaperTradingEngine")
    def test_reset_success(self, engine_cls, client, mock_db):
        acct = _mock_paper_account()
        mock_db.query.return_value.filter.return_value.first.return_value = acct
        resp = client.post("/api/v1/broker/paper/reset")
        assert resp.status_code == 200
        data = resp.json()
        assert data["message"] == "Paper account reset"
        assert data["balance"] == 100000.0


# ────────────────────────────────────────────────────────────────────
# 16. GET /broker/health
# ────────────────────────────────────────────────────────────────────


class TestBrokerHealth:
    """GET /broker/health."""

    @patch("src.api.routes.broker.config")
    def test_health_no_connections(self, mock_cfg, client, mock_db):
        mock_cfg.LIVE_TRADING_ENABLED = False
        mock_db.query.return_value.filter.return_value.all.return_value = []
        mock_db.query.return_value.filter.return_value.first.return_value = None
        resp = client.get("/api/v1/broker/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["paper_trading_available"] is False
        assert data["active_adapter"] == "paper"

    @patch("src.api.routes.broker.config")
    def test_health_with_live_connection(self, mock_cfg, client, mock_db):
        mock_cfg.LIVE_TRADING_ENABLED = True
        c = _mock_connection(
            provider="snaptrade",
            connection_status="connected",
        )
        mock_db.query.return_value.filter.return_value.all.return_value = [c]
        paper_acct = _mock_paper_account()
        mock_db.query.return_value.filter.return_value.first.return_value = paper_acct
        resp = client.get("/api/v1/broker/health")
        data = resp.json()
        assert data["paper_trading_available"] is True
        assert data["has_live_connection"] is True
        assert data["active_adapter"] == "snaptrade"


# ────────────────────────────────────────────────────────────────────
# 17. POST /broker/sync/{connection_id}
# ────────────────────────────────────────────────────────────────────


class TestTriggerSync:
    """POST /broker/sync/{connection_id}."""

    def test_sync_not_found(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post("/api/v1/broker/sync/999")
        assert resp.status_code == 404

    @patch("src.services.portfolio_sync_service.PortfolioSyncService")
    def test_sync_success(self, svc_cls, client, mock_db):
        conn = _mock_connection()
        mock_db.query.return_value.filter.return_value.first.return_value = conn
        svc_cls.return_value.sync = AsyncMock(return_value={"synced": 5})
        resp = client.post("/api/v1/broker/sync/10")
        assert resp.status_code == 200

    @patch("src.services.portfolio_sync_service.PortfolioSyncService")
    def test_sync_returns_error(self, svc_cls, client, mock_db):
        conn = _mock_connection()
        mock_db.query.return_value.filter.return_value.first.return_value = conn
        svc_cls.return_value.sync = AsyncMock(return_value={"error": "connection lost"})
        resp = client.post("/api/v1/broker/sync/10")
        assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────────
# 18. GET /broker/synced-positions
# ────────────────────────────────────────────────────────────────────


class TestGetSyncedPositions:
    """GET /broker/synced-positions."""

    def test_empty(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        resp = client.get("/api/v1/broker/synced-positions")
        assert resp.status_code == 200
        assert resp.json()["count"] == 0

    def test_with_connection_filter(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.filter.return_value.order_by.return_value.all.return_value = []
        resp = client.get("/api/v1/broker/synced-positions?connection_id=5")
        assert resp.status_code == 200


# ────────────────────────────────────────────────────────────────────
# 19. PATCH /broker/synced-positions/{id}/track
# ────────────────────────────────────────────────────────────────────


class TestTrackPosition:
    """PATCH /broker/synced-positions/{id}/track."""

    def test_track_not_found(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        resp = client.patch("/api/v1/broker/synced-positions/99/track?portfolio_id=1")
        assert resp.status_code == 404

    def test_track_success(self, client, mock_db):
        pos = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = pos
        resp = client.patch("/api/v1/broker/synced-positions/5/track?portfolio_id=1&strategy_id=2")
        assert resp.status_code == 200
        assert pos.is_tracked is True


# ────────────────────────────────────────────────────────────────────
# 20. Rebalance prefs GET / PUT
# ────────────────────────────────────────────────────────────────────


class TestRebalancePrefs:
    """GET / PUT /broker/rebalance-prefs/{portfolio_id}."""

    def test_get_defaults_when_none(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        resp = client.get("/api/v1/broker/rebalance-prefs/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["mode"] == "manual"

    def test_get_existing_prefs(self, client, mock_db):
        prefs = MagicMock()
        prefs.portfolio_id = 1
        prefs.mode = MagicMock()
        prefs.mode.value = "semi_auto"
        prefs.frequency = MagicMock()
        prefs.frequency.value = "daily"
        prefs.drift_threshold = 0.03
        prefs.unsuitable_action = MagicMock()
        prefs.unsuitable_action.value = "ask"
        prefs.event_triggers = {"news_signals": True}
        prefs.max_trade_size = Decimal("5000")
        prefs.excluded_sectors = ["Energy"]
        prefs.is_active = True
        prefs.last_rebalance_at = datetime(2025, 6, 1, tzinfo=UTC)
        mock_db.query.return_value.filter.return_value.first.return_value = prefs
        resp = client.get("/api/v1/broker/rebalance-prefs/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["mode"] == "semi_auto"

    @patch(
        "src.database.broker_models.RebalanceMode",
        side_effect=lambda v: v,
    )
    @patch(
        "src.database.broker_models.RebalanceFrequency",
        side_effect=lambda v: v,
    )
    @patch(
        "src.database.broker_models.UnsuitableAction",
        side_effect=lambda v: v,
    )
    def test_put_create_prefs(self, _ua, _rf, _rm, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        resp = client.patch(
            "/api/v1/broker/rebalance-prefs/1",
            json={
                "mode": "manual",
                "frequency": "weekly",
                "drift_threshold": 0.05,
                "unsuitable_action": "ask",
            },
        )
        assert resp.status_code == 200
        mock_db.add.assert_called_once()

    @patch(
        "src.database.broker_models.RebalanceMode",
        side_effect=lambda v: v,
    )
    @patch(
        "src.database.broker_models.RebalanceFrequency",
        side_effect=lambda v: v,
    )
    @patch(
        "src.database.broker_models.UnsuitableAction",
        side_effect=lambda v: v,
    )
    def test_put_update_prefs(self, _ua, _rf, _rm, client, mock_db):
        existing = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = existing
        resp = client.patch(
            "/api/v1/broker/rebalance-prefs/1",
            json={
                "mode": "full_auto",
                "frequency": "daily",
                "drift_threshold": 0.02,
                "unsuitable_action": "sell_to_cash",
                "max_trade_size": 2000,
                "excluded_sectors": ["Tech"],
                "is_active": True,
            },
        )
        assert resp.status_code == 200


# ────────────────────────────────────────────────────────────────────
# 21. Rebalance analysis / history / execute
# ────────────────────────────────────────────────────────────────────


class TestRebalanceAnalysis:
    """GET /broker/rebalance-analysis/{portfolio_id}."""

    @patch("src.agents.rebalancing_agent.RebalancingAgent")
    def test_analysis_success(self, agent_cls, client):
        plan = MagicMock()
        plan.needs_rebalance = True
        plan.max_drift = 0.08
        plan.total_trade_value = 1200.0
        plan.actions = [{"action": "buy AAPL"}]
        agent_cls.return_value.evaluate.return_value = plan
        resp = client.get("/api/v1/broker/rebalance-analysis/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["needs_rebalance"] is True


class TestRebalanceHistory:
    """GET /broker/rebalance-history/{portfolio_id}."""

    @patch("src.agents.rebalancing_agent.RebalancingAgent")
    def test_history(self, agent_cls, client):
        agent_cls.return_value.get_rebalance_history.return_value = [{"id": 1}]
        resp = client.get("/api/v1/broker/rebalance-history/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 1


class TestRebalanceExecute:
    """Lines 1638-1676: POST /broker/rebalance-execute."""

    def test_execute_killswitch_no_prefs(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post("/api/v1/broker/rebalance-execute/1")
        assert resp.status_code == 403
        body = resp.json()
        msg = body.get("detail", body.get("message", ""))
        assert "kill switch" in msg.lower()

    def test_execute_killswitch_inactive(self, client, mock_db):
        prefs = MagicMock()
        prefs.is_active = False
        mock_db.query.return_value.filter.return_value.first.return_value = prefs
        resp = client.post("/api/v1/broker/rebalance-execute/1")
        assert resp.status_code == 403

    @patch("src.agents.rebalancing_agent.RebalancingAgent")
    def test_execute_no_rebalance_needed(self, agent_cls, client, mock_db):
        prefs = MagicMock()
        prefs.is_active = True
        mock_db.query.return_value.filter.return_value.first.return_value = prefs
        plan = MagicMock()
        plan.needs_rebalance = False
        agent_cls.return_value.evaluate.return_value = plan
        resp = client.post("/api/v1/broker/rebalance-execute/1")
        assert resp.status_code == 200
        assert "no rebalance" in resp.json()["message"].lower()

    @patch("src.agents.rebalancing_agent.RebalancingAgent")
    def test_execute_rebalance_runs(self, agent_cls, client, mock_db):
        prefs = MagicMock()
        prefs.is_active = True
        mock_db.query.return_value.filter.return_value.first.return_value = prefs
        plan = MagicMock()
        plan.needs_rebalance = True
        agent_cls.return_value.evaluate.return_value = plan
        agent_cls.return_value.execute = AsyncMock(return_value={"executed": 3, "failed": 0})
        resp = client.post("/api/v1/broker/rebalance-execute/1")
        assert resp.status_code == 200
        assert resp.json()["executed"] == 3


# ────────────────────────────────────────────────────────────────────
# 22. Rebalance approve / reject
# ────────────────────────────────────────────────────────────────────


class TestRebalanceApprove:
    """POST /broker/rebalance-approve/{action_id}."""

    def test_approve_not_found(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post("/api/v1/broker/rebalance-approve/999")
        assert resp.status_code == 404

    def test_approve_killswitch_blocks(self, client, mock_db):
        action = MagicMock()
        action.portfolio_id = 1
        action.status = "pending_approval"
        prefs = MagicMock()
        prefs.is_active = False
        mock_db.query.return_value.filter.return_value.first.side_effect = [action, prefs]
        resp = client.post("/api/v1/broker/rebalance-approve/1")
        assert resp.status_code == 403

    def test_approve_wrong_status(self, client, mock_db):
        action = MagicMock()
        action.portfolio_id = 1
        action.status = "executed"
        prefs = MagicMock()
        prefs.is_active = True
        mock_db.query.return_value.filter.return_value.first.side_effect = [action, prefs]
        resp = client.post("/api/v1/broker/rebalance-approve/1")
        assert resp.status_code == 400

    def test_approve_success(self, client, mock_db):
        action = MagicMock()
        action.portfolio_id = 1
        action.status = "pending_approval"
        prefs = MagicMock()
        prefs.is_active = True
        mock_db.query.return_value.filter.return_value.first.side_effect = [action, prefs]
        resp = client.post("/api/v1/broker/rebalance-approve/1")
        assert resp.status_code == 200
        assert action.status == "approved"


class TestRebalanceReject:
    """POST /broker/rebalance-reject/{action_id}."""

    def test_reject_not_found(self, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        resp = client.post("/api/v1/broker/rebalance-reject/999")
        assert resp.status_code == 404

    def test_reject_wrong_status(self, client, mock_db):
        action = MagicMock()
        action.status = "executed"
        mock_db.query.return_value.filter.return_value.first.return_value = action
        resp = client.post("/api/v1/broker/rebalance-reject/1")
        assert resp.status_code == 400

    def test_reject_pending_approval(self, client, mock_db):
        action = MagicMock()
        action.status = "pending_approval"
        mock_db.query.return_value.filter.return_value.first.return_value = action
        resp = client.post("/api/v1/broker/rebalance-reject/1")
        assert resp.status_code == 200
        assert action.status == "cancelled"

    def test_reject_planned(self, client, mock_db):
        action = MagicMock()
        action.status = "planned"
        mock_db.query.return_value.filter.return_value.first.return_value = action
        resp = client.post("/api/v1/broker/rebalance-reject/1")
        assert resp.status_code == 200
        assert action.status == "cancelled"


# ────────────────────────────────────────────────────────────────────
# 23. Edge cases & schema validation
# ────────────────────────────────────────────────────────────────────


class TestSchemaValidation:
    """Pydantic schema edge cases."""

    def test_order_schema_rejects_zero_qty(self, client):
        resp = client.post(
            "/api/v1/broker/orders",
            json={
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 0,
            },
        )
        assert resp.status_code == 422

    def test_order_schema_rejects_long_symbol(self, client):
        resp = client.post(
            "/api/v1/broker/orders",
            json={
                "symbol": "A" * 11,
                "side": "buy",
                "quantity": 1,
            },
        )
        assert resp.status_code == 422

    def test_checked_order_schema_rejects_empty_trade_id(self, client):
        resp = client.post(
            "/api/v1/broker/orders/execute",
            json={
                "trade_id": "",
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 10,
            },
        )
        assert resp.status_code == 422

    def test_batch_over_50_orders_rejected(self, client):
        orders = [{"symbol": "A", "side": "buy", "quantity": 1} for _ in range(51)]
        resp = client.post(
            "/api/v1/broker/orders/batch",
            json={"portfolio_id": 1, "orders": orders},
        )
        assert resp.status_code == 422

    def test_rebalance_prefs_invalid_mode(self, client):
        resp = client.patch(
            "/api/v1/broker/rebalance-prefs/1",
            json={
                "mode": "turbo",
                "frequency": "weekly",
                "drift_threshold": 0.05,
                "unsuitable_action": "ask",
            },
        )
        assert resp.status_code == 422

    def test_connect_broker_schema(self, client):
        """BrokerConnectIn only accepts snaptrade|paper."""
        resp = client.post(
            "/api/v1/broker/connect",
            json={"provider": "alpaca"},
        )
        assert resp.status_code == 422

    def test_callback_confirm_missing_field(self, client):
        resp = client.post(
            "/api/v1/broker/callback-confirm",
            json={},
        )
        assert resp.status_code == 422
