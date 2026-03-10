"""
Comprehensive tests for src/services/broker_adapter.py

Targets 152 missed lines out of 254 total (33% → ~95%+ coverage).
Covers SnapTradeAdapter, BrokerAggregator, DTOs, error handling.

Strategy: Mock `_request` for high-level methods; mock `httpx.AsyncClient`
only for `_request` and `_build_auth` themselves.
"""

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.broker_adapter import (
    AccountInfo,
    BrokerAdapter,
    BrokerAggregator,
    OrderImpact,
    OrderRecord,
    OrderRequest,
    OrderResponse,
    Position,
    SnapTradeAdapter,
)

# ────────────────────────────────────────────────────────────────────
# DTO Tests
# ────────────────────────────────────────────────────────────────────


class TestDTOs:
    """Test dataclass DTOs."""

    def test_account_info(self):
        a = AccountInfo(
            account_id="acc-1",
            status="active",
            currency="USD",
            cash=5000.0,
            portfolio_value=10000.0,
            buying_power=5000.0,
            equity=10000.0,
        )
        assert a.account_id == "acc-1"
        assert a.cash == 5000.0

    def test_position(self):
        p = Position(
            symbol="AAPL",
            quantity=10,
            side="long",
            market_value=1500.0,
            cost_basis=1000.0,
            unrealized_pnl=500.0,
            unrealized_pnl_pct=50.0,
            current_price=150.0,
            avg_entry_price=100.0,
        )
        assert p.symbol == "AAPL"
        assert p.unrealized_pnl == 500.0

    def test_order_request_defaults(self):
        o = OrderRequest(symbol="AAPL", qty=10, side="buy", order_type="market")
        assert o.time_in_force == "day"
        assert o.asset_class == "equity"
        assert o.fractional is False
        assert o.option_type is None

    def test_order_request_options(self):
        o = OrderRequest(
            symbol="AAPL",
            qty=1,
            side="buy_to_open",
            order_type="limit",
            limit_price=5.0,
            asset_class="option",
            option_type="call",
            strike_price=150.0,
            expiry_date="2025-06-20",
        )
        assert o.asset_class == "option"
        assert o.option_type == "call"

    def test_order_response(self):
        r = OrderResponse(order_id="ord-1", status="filled", filled_qty=10, filled_price=150.0)
        assert r.filled_price == 150.0

    def test_order_record(self):
        r = OrderRecord(
            order_id="ord-1",
            symbol="AAPL",
            side="buy",
            order_type="market",
            qty=10.0,
            filled_qty=10.0,
            filled_price=150.0,
            status="filled",
            submitted_at="2025-01-01T00:00:00",
        )
        assert r.filled_at is None

    def test_order_impact_defaults(self):
        i = OrderImpact(
            trade_id="t1",
            symbol="AAPL",
            side="buy",
            qty=10,
            estimated_price=150.0,
            estimated_total=1500.0,
            estimated_commission=0.0,
        )
        assert i.currency == "USD"
        assert i.buying_power_before == 0
        assert i.warnings == []


# ────────────────────────────────────────────────────────────────────
# SnapTradeAdapter Tests (mock _request)
# ────────────────────────────────────────────────────────────────────


class TestSnapTradeAdapter:
    """Tests for the SnapTradeAdapter class using _request mocking."""

    def _make_adapter(self):
        return SnapTradeAdapter(
            client_id="test-client",
            consumer_key="test-key",
            user_id="snap-user-1",
            user_secret="snap-secret-1",
        )

    def test_init(self):
        adapter = self._make_adapter()
        assert adapter.client_id == "test-client"
        assert adapter.user_id == "snap-user-1"
        assert adapter._rate_limit_remaining is None

    @pytest.mark.asyncio
    async def test_get_account(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value=[
                {
                    "id": "acct-123",
                    "balance": {
                        "cash": 5000,
                        "currency": "USD",
                        "total": {"value": 10000},
                        "buying_power": {"value": 5000},
                    },
                }
            ]
        )
        result = await adapter.get_account()
        assert isinstance(result, AccountInfo)
        assert result.account_id == "acct-123"
        assert result.cash == 5000

    @pytest.mark.asyncio
    async def test_get_account_no_accounts(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(return_value=[])
        with pytest.raises(RuntimeError, match="No accounts"):
            await adapter.get_account()

    @pytest.mark.asyncio
    async def test_get_account_dict_response(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value={
                "id": "acct-solo",
                "balance": {"cash": 1000, "currency": "EUR"},
            }
        )
        result = await adapter.get_account()
        assert result.account_id == "acct-solo"

    @pytest.mark.asyncio
    async def test_get_positions(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value=[
                {
                    "symbol": {"symbol": "AAPL"},
                    "units": 10,
                    "price": 150.0,
                    "average_purchase_price": 100.0,
                },
                {
                    "symbol": "GOOG",
                    "units": 5,
                    "price": 2800.0,
                    "average_purchase_price": 2500.0,
                },
            ]
        )
        result = await adapter.get_positions()
        assert len(result) == 2
        assert result[0].symbol == "AAPL"
        assert result[0].unrealized_pnl == 500.0
        assert result[1].symbol == "GOOG"

    @pytest.mark.asyncio
    async def test_get_positions_dict_response(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value={
                "positions": [{"symbol": {"symbol": "MSFT"}, "units": 20, "price": 400.0}]
            }
        )
        result = await adapter.get_positions()
        assert len(result) == 1
        assert result[0].symbol == "MSFT"

    @pytest.mark.asyncio
    async def test_get_positions_short(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value=[{"symbol": {"symbol": "TSLA"}, "units": -5, "price": 200.0}]
        )
        result = await adapter.get_positions()
        assert result[0].side == "short"

    @pytest.mark.asyncio
    async def test_place_order(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value={
                "brokerage_order_id": "brok-001",
                "status": "filled",
                "filled_quantity": 10,
                "execution_price": 150.0,
            }
        )
        order = OrderRequest(symbol="AAPL", qty=10, side="buy", order_type="market")
        result = await adapter.place_order(order)
        assert isinstance(result, OrderResponse)
        assert result.order_id == "brok-001"
        assert result.status == "filled"

    @pytest.mark.asyncio
    async def test_place_order_with_options_and_fractional(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value={"brokerage_order_id": "opt-001", "status": "pending"}
        )
        order = OrderRequest(
            symbol="AAPL",
            qty=1,
            side="buy_to_open",
            order_type="limit",
            limit_price=5.0,
            stop_price=4.5,
            asset_class="option",
            option_type="call",
            strike_price=150.0,
            expiry_date="2025-06-20",
            fractional=True,
        )
        result = await adapter.place_order(order)
        assert result.order_id == "opt-001"
        call_kwargs = adapter._request.call_args
        body = call_kwargs.kwargs.get("json") or call_kwargs[1].get("json")
        assert body["option_type"] == "call"
        assert body["price"] == 5.0
        assert body["stop"] == 4.5

    @pytest.mark.asyncio
    async def test_get_order_impact(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value={
                "trade": {"id": "trade-1", "price": 150.0},
                "combined_remaining_balance": {
                    "amount": 1500.0,
                    "commission": 0.99,
                    "currency": "USD",
                },
                "buying_power_before": 10000,
                "buying_power_after": 8500,
                "warnings": ["Market volatility is high"],
            }
        )
        order = OrderRequest(symbol="AAPL", qty=10, side="buy", order_type="market")
        result = await adapter.get_order_impact(order)
        assert isinstance(result, OrderImpact)
        assert result.trade_id == "trade-1"
        assert result.estimated_commission == 0.99
        assert "Market volatility is high" in result.warnings

    @pytest.mark.asyncio
    async def test_get_order_impact_with_options(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value={"trade": {"id": "t-opt"}, "combined_remaining_balance": {}}
        )
        order = OrderRequest(
            symbol="AAPL",
            qty=1,
            side="buy_to_open",
            order_type="limit",
            limit_price=5.0,
            stop_price=4.0,
            asset_class="option",
            option_type="call",
            strike_price=150.0,
            expiry_date="2025-06-20",
        )
        result = await adapter.get_order_impact(order)
        assert result.trade_id == "t-opt"

    @pytest.mark.asyncio
    async def test_get_order_impact_fallback(self):
        adapter = self._make_adapter()

        async def side_effect(method, path, **kwargs):
            if path == "/trade/impact":
                raise Exception("Server error")
            if "/marketData/quotes" in path:
                return [{"last_trade_price": 155.0}]
            return {}

        adapter._request = AsyncMock(side_effect=side_effect)
        order = OrderRequest(symbol="AAPL", qty=10, side="buy", order_type="market")
        result = await adapter.get_order_impact(order)
        assert isinstance(result, OrderImpact)
        assert result.trade_id.startswith("local-")
        assert result.estimated_price == 155.0

    @pytest.mark.asyncio
    async def test_execute_checked_order(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value={
                "brokerage_order_id": "exec-001",
                "status": "filled",
                "filled_quantity": 10,
                "execution_price": 150.0,
            }
        )
        result = await adapter.execute_checked_order("trade-1")
        assert result.status == "filled"
        adapter._request.assert_called_once_with("POST", "/trade/trade-1")

    @pytest.mark.asyncio
    async def test_execute_checked_order_local_fails(self):
        adapter = self._make_adapter()
        with pytest.raises(RuntimeError, match="Cannot execute checked order"):
            await adapter.execute_checked_order("local-abc123")

    @pytest.mark.asyncio
    async def test_get_order_history(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(
            return_value=[
                {
                    "id": "hist-1",
                    "symbol": "AAPL",
                    "action": "BUY",
                    "type": "Market",
                    "units": 10,
                    "price": 150.0,
                    "trade_date": "2025-01-15",
                },
                {
                    "id": "hist-2",
                    "symbol": "GOOG",
                    "action": "SELL",
                    "type": "Limit",
                    "units": 5,
                    "price": 2800.0,
                    "trade_date": "2025-01-16",
                },
            ]
        )
        result = await adapter.get_order_history(limit=10)
        assert len(result) == 2
        assert result[0].symbol == "AAPL"
        assert result[0].side == "buy"

    @pytest.mark.asyncio
    async def test_get_order_history_non_list(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(return_value={"activities": []})
        result = await adapter.get_order_history()
        assert result == []

    @pytest.mark.asyncio
    async def test_cancel_order_success(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(return_value={"status": "cancelled"})
        result = await adapter.cancel_order("ord-123")
        assert result is True

    @pytest.mark.asyncio
    async def test_cancel_order_failure(self):
        adapter = self._make_adapter()
        adapter._request = AsyncMock(side_effect=Exception("Network error"))
        result = await adapter.cancel_order("ord-999")
        assert result is False


# ────────────────────────────────────────────────────────────────────
# SnapTradeAdapter._request tests (low-level HTTP mocking)
# ────────────────────────────────────────────────────────────────────


class TestRequestMethod:
    """Test _request with httpx mocking for retry, rate-limit, backoff."""

    def _make_adapter(self):
        return SnapTradeAdapter("c", "k", "u", "s")

    @pytest.mark.asyncio
    @patch("src.utils.snaptrade_auth.snaptrade_request_auth")
    async def test_request_success(self, mock_auth):
        mock_auth.return_value = ({"Authorization": "sig"}, {"userId": "u1"})
        adapter = self._make_adapter()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.json.return_value = {"ok": True}
        mock_response.raise_for_status = MagicMock()

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.request = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = instance

            result = await adapter._request("GET", "/test")
            assert result == {"ok": True}

    @pytest.mark.asyncio
    @patch("src.utils.snaptrade_auth.snaptrade_request_auth")
    async def test_request_retry_on_429(self, mock_auth):
        mock_auth.return_value = ({"Authorization": "sig"}, {})
        adapter = self._make_adapter()

        rate_limited = MagicMock()
        rate_limited.status_code = 429
        rate_limited.headers = {"Retry-After": "0.01"}

        success = MagicMock()
        success.status_code = 200
        success.headers = {}
        success.json.return_value = {"ok": True}
        success.raise_for_status = MagicMock()

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.request = AsyncMock(side_effect=iter([rate_limited, success]))
            mock_get_client.return_value = instance

            result = await adapter._request("GET", "/test", _base_delay=0.001)
            assert result == {"ok": True}

    @pytest.mark.asyncio
    @patch("src.utils.snaptrade_auth.snaptrade_request_auth")
    async def test_request_retry_on_500(self, mock_auth):
        mock_auth.return_value = ({"Authorization": "sig"}, {})
        adapter = self._make_adapter()

        error_resp = MagicMock()
        error_resp.status_code = 500
        error_resp.headers = {}

        success = MagicMock()
        success.status_code = 200
        success.headers = {}
        success.json.return_value = {"recovered": True}
        success.raise_for_status = MagicMock()

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.request = AsyncMock(side_effect=iter([error_resp, success]))
            mock_get_client.return_value = instance

            result = await adapter._request("GET", "/test", _base_delay=0.001)
            assert result == {"recovered": True}

    @pytest.mark.asyncio
    @patch("src.utils.snaptrade_auth.snaptrade_request_auth")
    async def test_request_rate_limit_headers(self, mock_auth):
        mock_auth.return_value = ({"Authorization": "sig"}, {})
        adapter = self._make_adapter()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {
            "X-RateLimit-Remaining": "42",
            "X-RateLimit-Reset": "1700000000",
        }
        mock_response.json.return_value = {"data": True}
        mock_response.raise_for_status = MagicMock()

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.request = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = instance

            await adapter._request("GET", "/test")
            assert adapter._rate_limit_remaining == 42

    @pytest.mark.asyncio
    @patch("src.utils.snaptrade_auth.snaptrade_request_auth")
    async def test_request_connect_error_retry(self, mock_auth):
        import httpx

        mock_auth.return_value = ({"Authorization": "sig"}, {})
        adapter = self._make_adapter()

        success = MagicMock()
        success.status_code = 200
        success.headers = {}
        success.json.return_value = {"ok": True}
        success.raise_for_status = MagicMock()

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.request = AsyncMock(
                side_effect=iter(
                    [
                        httpx.ConnectError("Connection refused"),
                        success,
                    ]
                )
            )
            mock_get_client.return_value = instance

            result = await adapter._request("GET", "/test", _base_delay=0.001)
            assert result == {"ok": True}

    @pytest.mark.asyncio
    @patch("src.utils.snaptrade_auth.snaptrade_request_auth")
    async def test_preemptive_rate_limit_wait(self, mock_auth):
        mock_auth.return_value = ({"Authorization": "sig"}, {})
        adapter = self._make_adapter()
        adapter._rate_limit_remaining = 0
        adapter._rate_limit_reset = time.time() + 0.01

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {}
        mock_response.json.return_value = {"ok": True}
        mock_response.raise_for_status = MagicMock()

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.request = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = instance

            result = await adapter._request("GET", "/test")
            assert result == {"ok": True}


# ────────────────────────────────────────────────────────────────────
# _estimate_impact_locally tests
# ────────────────────────────────────────────────────────────────────


class TestEstimateImpactLocally:
    @pytest.mark.asyncio
    async def test_estimate_with_limit_price(self):
        adapter = SnapTradeAdapter("c", "k", "u", "s")
        order = OrderRequest(
            symbol="AAPL", qty=10, side="buy", order_type="limit", limit_price=150.0
        )
        adapter._request = AsyncMock(side_effect=Exception("Should not be called"))
        result = await adapter._estimate_impact_locally(order)
        assert result.estimated_price == 150.0
        assert result.estimated_total == 1500.0

    @pytest.mark.asyncio
    async def test_estimate_no_price_no_quote(self):
        adapter = SnapTradeAdapter("c", "k", "u", "s")
        order = OrderRequest(symbol="FAKE", qty=10, side="buy", order_type="market")
        adapter._request = AsyncMock(side_effect=Exception("No quote"))
        result = await adapter._estimate_impact_locally(order)
        assert result.estimated_price == 0
        assert "Could not obtain" in result.warnings[0]

    @pytest.mark.asyncio
    async def test_estimate_with_quote(self):
        adapter = SnapTradeAdapter("c", "k", "u", "s")
        order = OrderRequest(symbol="AAPL", qty=10, side="buy", order_type="market")
        adapter._request = AsyncMock(return_value=[{"last_trade_price": 155.0}])
        result = await adapter._estimate_impact_locally(order)
        assert result.estimated_price == 155.0
        assert "estimated locally" in result.warnings[0]


# ────────────────────────────────────────────────────────────────────
# BrokerAggregator Tests
# ────────────────────────────────────────────────────────────────────


class TestBrokerAggregator:
    def test_force_paper_mode(self):
        db = MagicMock()
        agg = BrokerAggregator(db)

        with patch("src.config.settings.config") as cfg:
            cfg.LIVE_TRADING_ENABLED = True
            with patch("src.services.paper_trading_engine.PaperTradingAdapter") as PTA:
                paper = MagicMock()
                PTA.return_value = paper
                result = agg.get_adapter(user_id=1, force_paper=True)
                assert result is paper

    def test_live_trading_disabled(self):
        db = MagicMock()
        agg = BrokerAggregator(db)

        with patch("src.config.settings.config") as cfg:
            cfg.LIVE_TRADING_ENABLED = False
            with patch("src.services.paper_trading_engine.PaperTradingAdapter") as PTA:
                paper = MagicMock()
                PTA.return_value = paper
                result = agg.get_adapter(user_id=1)
                assert result is paper

    def test_snaptrade_connection_available(self):
        db = MagicMock()
        snap_conn = MagicMock()
        snap_conn.provider_user_id = "snap-u1"
        snap_conn.provider_user_secret = "encrypted-secret"
        db.query.return_value.filter.return_value.first.return_value = snap_conn

        agg = BrokerAggregator(db)

        with patch("src.config.settings.config") as cfg:
            cfg.LIVE_TRADING_ENABLED = True
            cfg.SNAPTRADE_CLIENT_ID = "client-id"
            cfg.SNAPTRADE_CONSUMER_KEY = "consumer-key"
            with patch(
                "src.utils.crypto.decrypt_broker_secret",
                return_value="decrypted-secret",
            ):
                result = agg.get_adapter(user_id=1)
                assert isinstance(result, SnapTradeAdapter)
                assert result.user_id == "snap-u1"

    def test_no_snaptrade_connection_falls_back_to_paper(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None

        agg = BrokerAggregator(db)

        with patch("src.config.settings.config") as cfg:
            cfg.LIVE_TRADING_ENABLED = True
            with patch("src.services.paper_trading_engine.PaperTradingAdapter") as PTA:
                paper = MagicMock()
                PTA.return_value = paper
                result = agg.get_adapter(user_id=1)
                assert result is paper


# ────────────────────────────────────────────────────────────────────
# Abstract Interface Tests
# ────────────────────────────────────────────────────────────────────


class TestBrokerAdapterInterface:
    @pytest.mark.asyncio
    async def test_get_order_impact_not_implemented(self):
        class MinimalAdapter(BrokerAdapter):
            async def get_account(self):
                return AccountInfo("a", "active", "USD", 0, 0, 0, 0)

            async def get_positions(self):
                return []

            async def place_order(self, order):
                return OrderResponse("o1", "filled")

            async def get_order_history(self, limit=50):
                return []

            async def cancel_order(self, order_id):
                return True

        adapter = MinimalAdapter()
        with pytest.raises(NotImplementedError):
            await adapter.get_order_impact(OrderRequest("AAPL", 1, "buy", "market"))

        with pytest.raises(NotImplementedError):
            await adapter.execute_checked_order("trade-1")
