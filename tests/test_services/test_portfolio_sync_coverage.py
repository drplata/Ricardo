"""
Comprehensive tests for src/services/portfolio_sync_service.py

Targets 107 missed lines out of 178 total (41% → ~95%+ coverage).
Covers SnapTrade sync, Paper sync, symbol classification, ticker extraction.
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.portfolio_sync_service import (
    PortfolioSyncService,
    _classify_symbol,
    _extract_ticker,
)

# ────────────────────────────────────────────────────────────────────
# _classify_symbol tests
# ────────────────────────────────────────────────────────────────────


class TestClassifySymbol:
    """Cover all classification branches."""

    def test_common_stock_type(self):
        assert _classify_symbol({"symbol": {"type": "cs", "symbol": "AAPL"}}) == "cs"

    def test_common_stock_type_commonstock(self):
        assert _classify_symbol({"symbol": {"type": "commonstock", "symbol": "MSFT"}}) == "cs"

    def test_common_stock_type_equity(self):
        assert _classify_symbol({"symbol": {"type": "equity", "symbol": "GOOG"}}) == "cs"

    def test_etf_type(self):
        assert _classify_symbol({"symbol": {"type": "et", "symbol": "SPY"}}) == "et"

    def test_etf_type_spelled_out(self):
        assert _classify_symbol({"symbol": {"type": "etf", "symbol": "QQQ"}}) == "et"

    def test_crypto_type(self):
        assert _classify_symbol({"symbol": {"type": "crypto", "symbol": "BTC"}}) == "crypto"

    def test_crypto_type_cryptocurrency(self):
        assert _classify_symbol({"symbol": {"type": "cryptocurrency", "symbol": "ETH"}}) == "crypto"

    def test_option_type(self):
        assert (
            _classify_symbol({"symbol": {"type": "option", "symbol": "AAPL230120C00150000"}})
            == "option"
        )

    def test_bond_type(self):
        assert _classify_symbol({"symbol": {"type": "bnd", "symbol": "AGG"}}) == "bnd"

    def test_bond_type_fi(self):
        assert _classify_symbol({"symbol": {"type": "fi", "symbol": "TLT"}}) == "bnd"

    def test_heuristic_crypto_known(self):
        """Known crypto symbol without type field."""
        assert _classify_symbol({"symbol": {"symbol": "BTC"}}) == "crypto"

    def test_heuristic_crypto_usd_suffix(self):
        """Symbol ending in USD treated as crypto."""
        assert _classify_symbol({"symbol": {"symbol": "BTCUSD"}}) == "crypto"

    def test_heuristic_default_cs(self):
        """Unknown type defaults to cs."""
        assert _classify_symbol({"symbol": {"symbol": "UNKNOWN"}}) == "cs"

    def test_string_symbol(self):
        """Symbol passed as plain string."""
        assert _classify_symbol({"symbol": "BTC"}) == "crypto"

    def test_string_symbol_non_crypto(self):
        assert _classify_symbol({"symbol": "AAPL"}) == "cs"

    def test_unknown_type(self):
        """Unknown type value → heuristic fallback."""
        assert _classify_symbol({"symbol": {"type": "warrant", "symbol": "TEST"}}) == "cs"


# ────────────────────────────────────────────────────────────────────
# _extract_ticker tests
# ────────────────────────────────────────────────────────────────────


class TestExtractTicker:
    def test_dict_with_symbol_key(self):
        assert _extract_ticker({"symbol": {"symbol": "AAPL"}}) == "AAPL"

    def test_dict_with_id_key(self):
        assert _extract_ticker({"symbol": {"id": "goog"}}) == "GOOG"

    def test_string_symbol(self):
        assert _extract_ticker({"symbol": "msft"}) == "MSFT"

    def test_empty(self):
        assert _extract_ticker({}) == ""


# ────────────────────────────────────────────────────────────────────
# PortfolioSyncService.sync routing
# ────────────────────────────────────────────────────────────────────


class TestSyncRouting:
    """Test the sync() dispatcher."""

    @pytest.mark.asyncio
    async def test_connection_not_found(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        svc = PortfolioSyncService(db)
        result = await svc.sync(user_id=1, connection_id=999)
        assert result["error"] == "Connection not found"
        assert result["positions_synced"] == 0

    @pytest.mark.asyncio
    async def test_paper_provider_routes_to_paper_sync(self):
        from src.database.broker_models import BrokerProvider

        conn = MagicMock()
        conn.provider = BrokerProvider.PAPER
        conn.user_id = 1
        conn.id = 5
        conn.is_active = True

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = conn

        svc = PortfolioSyncService(db)
        with patch.object(svc, "_sync_paper", new_callable=AsyncMock) as mock_paper:
            mock_paper.return_value = {"positions_synced": 3}
            result = await svc.sync(user_id=1, connection_id=5)
            mock_paper.assert_called_once_with(conn)
            assert result["positions_synced"] == 3

    @pytest.mark.asyncio
    async def test_snaptrade_provider_routes_to_snaptrade_sync(self):
        from src.database.broker_models import BrokerProvider

        conn = MagicMock()
        conn.provider = BrokerProvider.SNAPTRADE
        conn.user_id = 1
        conn.id = 5
        conn.is_active = True

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = conn

        svc = PortfolioSyncService(db)
        with patch.object(svc, "_sync_snaptrade", new_callable=AsyncMock) as mock_snap:
            mock_snap.return_value = {"positions_synced": 5}
            result = await svc.sync(user_id=1, connection_id=5)
            mock_snap.assert_called_once_with(conn)
            assert result["positions_synced"] == 5

    @pytest.mark.asyncio
    async def test_unsupported_provider(self):
        conn = MagicMock()
        conn.provider = "unsupported_broker"
        conn.user_id = 1
        conn.id = 5
        conn.is_active = True

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = conn

        svc = PortfolioSyncService(db)
        result = await svc.sync(user_id=1, connection_id=5)
        assert "Unsupported" in result["error"]


# ────────────────────────────────────────────────────────────────────
# _sync_snaptrade tests
# ────────────────────────────────────────────────────────────────────


class TestSyncSnapTrade:
    """Test SnapTrade sync with mocked HTTP."""

    def _make_svc(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        db.query.return_value.filter.return_value.all.return_value = []
        return PortfolioSyncService(db), db

    @pytest.mark.asyncio
    @patch("src.services.portfolio_sync_service.decrypt_broker_secret")
    async def test_missing_user_secret(self, mock_decrypt):
        mock_decrypt.return_value = ""
        svc, db = self._make_svc()

        conn = MagicMock()
        conn.provider_user_secret = ""
        conn.provider_user_id = "u1"
        conn.id = 1

        result = await svc._sync_snaptrade(conn)
        assert result["error"] == "Missing user secret"

    @pytest.mark.asyncio
    @patch("src.services.portfolio_sync_service.decrypt_broker_secret")
    @patch("src.services.portfolio_sync_service.PortfolioSyncService._snaptrade_auth")
    async def test_no_accounts(self, mock_auth, mock_decrypt):
        mock_decrypt.return_value = "secret"
        mock_auth.return_value = ({"Authorization": "sig"}, {"userId": "u1"})

        svc, db = self._make_svc()
        conn = MagicMock()
        conn.provider_user_secret = "enc"
        conn.provider_user_id = "u1"
        conn.id = 1
        conn.user_id = 1

        mock_acct_resp = MagicMock()
        mock_acct_resp.status_code = 200
        mock_acct_resp.json.return_value = []
        mock_acct_resp.raise_for_status = MagicMock()

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.get.return_value = mock_acct_resp
            mock_get_client.return_value = instance

            result = await svc._sync_snaptrade(conn)
            assert result["positions_synced"] == 0

    @pytest.mark.asyncio
    @patch("src.services.portfolio_sync_service.decrypt_broker_secret")
    @patch("src.services.portfolio_sync_service.PortfolioSyncService._snaptrade_auth")
    async def test_sync_new_positions(self, mock_auth, mock_decrypt):
        """Sync adds new positions."""
        mock_decrypt.return_value = "secret"
        mock_auth.return_value = ({"Authorization": "sig"}, {})

        svc, db = self._make_svc()
        conn = MagicMock()
        conn.provider_user_secret = "enc"
        conn.provider_user_id = "u1"
        conn.id = 1
        conn.user_id = 1

        # Accounts response
        mock_acct_resp = MagicMock()
        mock_acct_resp.status_code = 200
        mock_acct_resp.json.return_value = [{"id": "acct-1"}]
        mock_acct_resp.raise_for_status = MagicMock()

        # Holdings response
        mock_hold_resp = MagicMock()
        mock_hold_resp.status_code = 200
        mock_hold_resp.json.return_value = {
            "positions": [
                {
                    "symbol": {"symbol": "AAPL", "type": "cs"},
                    "units": 10,
                    "price": 150.0,
                    "average_purchase_price": 100.0,
                    "currency": {"code": "USD"},
                },
                {
                    "symbol": {"symbol": "BTC", "type": "crypto"},
                    "units": 0.5,
                    "price": 50000.0,
                    "average_purchase_price": 40000.0,
                },
            ]
        }

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.get.side_effect = iter([mock_acct_resp, mock_hold_resp])
            mock_get_client.return_value = instance

            result = await svc._sync_snaptrade(conn)
            assert result["positions_added"] == 2
            assert result["positions_synced"] == 2
            assert db.add.call_count == 2

    @pytest.mark.asyncio
    @patch("src.services.portfolio_sync_service.decrypt_broker_secret")
    @patch("src.services.portfolio_sync_service.PortfolioSyncService._snaptrade_auth")
    async def test_sync_updates_existing(self, mock_auth, mock_decrypt):
        """Sync updates existing positions."""
        mock_decrypt.return_value = "secret"
        mock_auth.return_value = ({"Authorization": "sig"}, {})

        db = MagicMock()
        existing_pos = MagicMock()
        existing_pos.account_id = "acct-1"
        existing_pos.symbol = "AAPL"
        db.query.return_value.filter.return_value.first.return_value = existing_pos
        db.query.return_value.filter.return_value.all.return_value = [existing_pos]

        svc = PortfolioSyncService(db)
        conn = MagicMock()
        conn.provider_user_secret = "enc"
        conn.provider_user_id = "u1"
        conn.id = 1
        conn.user_id = 1

        mock_acct_resp = MagicMock()
        mock_acct_resp.status_code = 200
        mock_acct_resp.json.return_value = [{"id": "acct-1"}]
        mock_acct_resp.raise_for_status = MagicMock()

        mock_hold_resp = MagicMock()
        mock_hold_resp.status_code = 200
        mock_hold_resp.json.return_value = [
            {
                "symbol": {"symbol": "AAPL", "type": "cs"},
                "units": 20,
                "price": 160.0,
                "average_purchase_price": 100.0,
            }
        ]

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.get.side_effect = iter([mock_acct_resp, mock_hold_resp])
            mock_get_client.return_value = instance

            result = await svc._sync_snaptrade(conn)
            assert result["positions_updated"] == 1
            assert existing_pos.quantity == Decimal("20")
            assert existing_pos.current_price == Decimal("160.0")

    @pytest.mark.asyncio
    @patch("src.services.portfolio_sync_service.decrypt_broker_secret")
    @patch("src.services.portfolio_sync_service.PortfolioSyncService._snaptrade_auth")
    async def test_sync_removes_stale(self, mock_auth, mock_decrypt):
        """Stale positions are removed."""
        mock_decrypt.return_value = "secret"
        mock_auth.return_value = ({"Authorization": "sig"}, {})

        db = MagicMock()
        stale_pos = MagicMock()
        stale_pos.account_id = "acct-1"
        stale_pos.symbol = "GOOG"  # No longer in holdings
        db.query.return_value.filter.return_value.first.return_value = None
        db.query.return_value.filter.return_value.all.return_value = [stale_pos]

        svc = PortfolioSyncService(db)
        conn = MagicMock()
        conn.provider_user_secret = "enc"
        conn.provider_user_id = "u1"
        conn.id = 1
        conn.user_id = 1

        mock_acct_resp = MagicMock()
        mock_acct_resp.status_code = 200
        mock_acct_resp.json.return_value = [{"id": "acct-1"}]
        mock_acct_resp.raise_for_status = MagicMock()

        mock_hold_resp = MagicMock()
        mock_hold_resp.status_code = 200
        mock_hold_resp.json.return_value = {"positions": []}

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.get.side_effect = iter([mock_acct_resp, mock_hold_resp])
            mock_get_client.return_value = instance

            result = await svc._sync_snaptrade(conn)
            assert result["positions_removed"] == 1
            db.delete.assert_called_once_with(stale_pos)

    @pytest.mark.asyncio
    @patch("src.services.portfolio_sync_service.decrypt_broker_secret")
    @patch("src.services.portfolio_sync_service.PortfolioSyncService._snaptrade_auth")
    async def test_sync_option_positions(self, mock_auth, mock_decrypt):
        """Option positions extract option_type, strike, expiry."""
        mock_decrypt.return_value = "secret"
        mock_auth.return_value = ({"Authorization": "sig"}, {})

        svc, db = self._make_svc()
        conn = MagicMock()
        conn.provider_user_secret = "enc"
        conn.provider_user_id = "u1"
        conn.id = 1
        conn.user_id = 1

        mock_acct_resp = MagicMock()
        mock_acct_resp.status_code = 200
        mock_acct_resp.json.return_value = [{"id": "acct-1"}]
        mock_acct_resp.raise_for_status = MagicMock()

        mock_hold_resp = MagicMock()
        mock_hold_resp.status_code = 200
        mock_hold_resp.json.return_value = {
            "positions": [
                {
                    "symbol": {
                        "symbol": "AAPL230120C00150000",
                        "type": "option",
                        "option_symbol": {
                            "option_type": "CALL",
                            "strike_price": 150.0,
                            "expiration_date": "2025-01-20",
                        },
                    },
                    "units": 1,
                    "price": 5.0,
                    "average_purchase_price": 3.0,
                }
            ]
        }

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.get.side_effect = iter([mock_acct_resp, mock_hold_resp])
            mock_get_client.return_value = instance

            result = await svc._sync_snaptrade(conn)
            assert result["positions_added"] == 1
            # Check the SyncedPosition was created with option fields
            added_obj = db.add.call_args[0][0]
            assert added_obj.symbol_type == "option"
            assert added_obj.option_type == "call"
            assert added_obj.strike_price == Decimal("150.0")

    def _make_svc(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        db.query.return_value.filter.return_value.all.return_value = []
        return PortfolioSyncService(db), db

    @pytest.mark.asyncio
    @patch("src.services.portfolio_sync_service.decrypt_broker_secret")
    @patch("src.services.portfolio_sync_service.PortfolioSyncService._snaptrade_auth")
    async def test_sync_exception_rollback(self, mock_auth, mock_decrypt):
        """Exception during sync → rollback, error stored."""
        mock_decrypt.return_value = "secret"
        mock_auth.return_value = ({"Authorization": "sig"}, {})

        svc, db = self._make_svc()
        conn = MagicMock()
        conn.provider_user_secret = "enc"
        conn.provider_user_id = "u1"
        conn.id = 1
        conn.user_id = 1

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.get.side_effect = Exception("Network failure")
            mock_get_client.return_value = instance

            result = await svc._sync_snaptrade(conn)
            assert result["error"] == "Network failure"
            assert result["positions_synced"] == 0
            db.rollback.assert_called_once()

    @pytest.mark.asyncio
    @patch("src.services.portfolio_sync_service.decrypt_broker_secret")
    @patch("src.services.portfolio_sync_service.PortfolioSyncService._snaptrade_auth")
    async def test_holdings_fetch_non_200(self, mock_auth, mock_decrypt):
        """Non-200 holdings response → skip that account."""
        mock_decrypt.return_value = "secret"
        mock_auth.return_value = ({"Authorization": "sig"}, {})

        svc, db = self._make_svc()
        conn = MagicMock()
        conn.provider_user_secret = "enc"
        conn.provider_user_id = "u1"
        conn.id = 1
        conn.user_id = 1

        mock_acct_resp = MagicMock()
        mock_acct_resp.status_code = 200
        mock_acct_resp.json.return_value = [{"id": "acct-1"}]
        mock_acct_resp.raise_for_status = MagicMock()

        mock_hold_resp = MagicMock()
        mock_hold_resp.status_code = 500

        with patch("src.core.http_client.get_http_client") as mock_get_client:
            instance = AsyncMock()
            instance.get.side_effect = iter([mock_acct_resp, mock_hold_resp])
            mock_get_client.return_value = instance

            result = await svc._sync_snaptrade(conn)
            assert result["positions_synced"] == 0


# ────────────────────────────────────────────────────────────────────
# _sync_paper tests
# ────────────────────────────────────────────────────────────────────


class TestSyncPaper:
    """Test paper trading sync."""

    @pytest.mark.asyncio
    async def test_no_paper_account(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        svc = PortfolioSyncService(db)

        conn = MagicMock()
        conn.user_id = 1
        conn.id = 5

        result = await svc._sync_paper(conn)
        assert result["positions_synced"] == 0

    @pytest.mark.asyncio
    async def test_sync_paper_new_positions(self):
        db = MagicMock()
        acct = MagicMock()
        acct.id = 10
        acct.user_id = 1

        paper_pos = MagicMock()
        paper_pos.ticker = "AAPL"
        paper_pos.shares = Decimal("10")
        paper_pos.avg_cost = Decimal("100")

        db.query.return_value.filter.return_value.first.side_effect = [acct, None]
        db.query.return_value.filter.return_value.all.side_effect = [[paper_pos], []]

        svc = PortfolioSyncService(db)
        conn = MagicMock()
        conn.user_id = 1
        conn.id = 5

        result = await svc._sync_paper(conn)
        assert result["positions_added"] == 1
        assert db.add.call_count == 1

    @pytest.mark.asyncio
    async def test_sync_paper_updates_existing(self):
        db = MagicMock()
        acct = MagicMock()
        acct.id = 10
        acct.user_id = 1

        paper_pos = MagicMock()
        paper_pos.ticker = "AAPL"
        paper_pos.shares = Decimal("20")
        paper_pos.avg_cost = Decimal("110")

        synced_pos = MagicMock()
        synced_pos.symbol = "AAPL"

        db.query.return_value.filter.return_value.first.side_effect = [acct, synced_pos]
        db.query.return_value.filter.return_value.all.side_effect = [[paper_pos], [synced_pos]]

        svc = PortfolioSyncService(db)
        conn = MagicMock()
        conn.user_id = 1
        conn.id = 5

        result = await svc._sync_paper(conn)
        assert result["positions_updated"] == 1
        assert synced_pos.quantity == Decimal("20")

    @pytest.mark.asyncio
    async def test_sync_paper_removes_stale(self):
        db = MagicMock()
        acct = MagicMock()
        acct.id = 10

        stale = MagicMock()
        stale.symbol = "GOOG"

        db.query.return_value.filter.return_value.first.side_effect = [acct]
        db.query.return_value.filter.return_value.all.side_effect = [[], [stale]]

        svc = PortfolioSyncService(db)
        conn = MagicMock()
        conn.user_id = 1
        conn.id = 5

        result = await svc._sync_paper(conn)
        assert result["positions_removed"] == 1
        db.delete.assert_called_once_with(stale)


# ────────────────────────────────────────────────────────────────────
# _snaptrade_auth helper
# ────────────────────────────────────────────────────────────────────


class TestSnapTradeAuth:
    def test_auth_calls_snaptrade_request_auth(self):
        with patch("src.utils.snaptrade_auth.snaptrade_request_auth") as mock_auth:
            mock_auth.return_value = ({"Authorization": "sig"}, {"userId": "u1"})
            with patch("src.services.portfolio_sync_service.config") as mock_config:
                mock_config.SNAPTRADE_CLIENT_ID = "cid"
                mock_config.SNAPTRADE_CONSUMER_KEY = "ckey"

                headers, params = PortfolioSyncService._snaptrade_auth(
                    "/api/v1/accounts", extra_params={"userId": "u1"}
                )
                mock_auth.assert_called_once_with(
                    "cid",
                    "ckey",
                    "/api/v1/accounts",
                    extra_params={"userId": "u1"},
                    body=None,
                )
                assert headers == {"Authorization": "sig"}
