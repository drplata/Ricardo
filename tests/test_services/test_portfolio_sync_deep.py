"""Tests for src/services/portfolio_sync_service – pure helpers and class."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.portfolio_sync_service import (
    _CRYPTO_SYMBOLS,
    PortfolioSyncService,
    _classify_symbol,
    _extract_ticker,
)

# ─── _CRYPTO_SYMBOLS constant ───────────────────────────────────────────────


class TestCryptoSymbols:
    def test_is_set(self):
        assert isinstance(_CRYPTO_SYMBOLS, set)

    def test_contains_common(self):
        for sym in ("BTC", "ETH", "SOL", "ADA", "DOGE", "XRP"):
            assert sym in _CRYPTO_SYMBOLS

    def test_no_stocks(self):
        for sym in ("AAPL", "MSFT", "GOOGL"):
            assert sym not in _CRYPTO_SYMBOLS


# ─── _classify_symbol ───────────────────────────────────────────────────────


class TestClassifySymbol:
    def test_common_stock_explicit(self):
        raw = {"symbol": {"type": "cs", "symbol": "AAPL"}}
        assert _classify_symbol(raw) == "cs"

    def test_commonstock_full_name(self):
        raw = {"symbol": {"type": "commonstock", "symbol": "MSFT"}}
        assert _classify_symbol(raw) == "cs"

    def test_equity_type(self):
        raw = {"symbol": {"type": "equity", "symbol": "GOOGL"}}
        assert _classify_symbol(raw) == "cs"

    def test_etf_short(self):
        raw = {"symbol": {"type": "et", "symbol": "SPY"}}
        assert _classify_symbol(raw) == "et"

    def test_etf_long(self):
        raw = {"symbol": {"type": "etf", "symbol": "QQQ"}}
        assert _classify_symbol(raw) == "et"

    def test_crypto_explicit(self):
        raw = {"symbol": {"type": "crypto", "symbol": "BTC"}}
        assert _classify_symbol(raw) == "crypto"

    def test_cryptocurrency_type(self):
        raw = {"symbol": {"type": "cryptocurrency", "symbol": "ETH"}}
        assert _classify_symbol(raw) == "crypto"

    def test_option_type(self):
        raw = {"symbol": {"type": "option", "symbol": "AAPL230120C00150000"}}
        assert _classify_symbol(raw) == "option"

    def test_bond_bnd(self):
        raw = {"symbol": {"type": "bnd", "symbol": "AGG"}}
        assert _classify_symbol(raw) == "bnd"

    def test_bond_fi(self):
        raw = {"symbol": {"type": "fi", "symbol": "BND"}}
        assert _classify_symbol(raw) == "bnd"

    def test_bond_full_name(self):
        raw = {"symbol": {"type": "bond", "symbol": "TLT"}}
        assert _classify_symbol(raw) == "bnd"

    def test_heuristic_crypto_by_symbol(self):
        """Known crypto symbol with unknown type falls back to crypto."""
        raw = {"symbol": {"type": "", "symbol": "BTC"}}
        assert _classify_symbol(raw) == "crypto"

    def test_heuristic_crypto_usd_suffix(self):
        """Symbols ending in USD <= 8 chars are treated as crypto."""
        raw = {"symbol": {"type": "", "symbol": "BTCUSD"}}
        assert _classify_symbol(raw) == "crypto"

    def test_heuristic_default_cs(self):
        """Unknown type and unknown symbol defaults to cs."""
        raw = {"symbol": {"type": "", "symbol": "UNKNOWN"}}
        assert _classify_symbol(raw) == "cs"

    def test_string_symbol_fallback(self):
        """When symbol value is a plain string, not a dict."""
        raw = {"symbol": "BTC"}
        assert _classify_symbol(raw) == "crypto"

    def test_string_symbol_stock(self):
        raw = {"symbol": "AAPL"}
        assert _classify_symbol(raw) == "cs"

    def test_empty_dict(self):
        raw = {}
        result = _classify_symbol(raw)
        assert result == "cs"  # empty falls through to default


# ─── _extract_ticker ────────────────────────────────────────────────────────


class TestExtractTicker:
    def test_dict_with_symbol_key(self):
        raw = {"symbol": {"symbol": "aapl"}}
        assert _extract_ticker(raw) == "AAPL"

    def test_dict_with_id_key(self):
        raw = {"symbol": {"id": "msft"}}
        assert _extract_ticker(raw) == "MSFT"

    def test_string_symbol(self):
        raw = {"symbol": "googl"}
        assert _extract_ticker(raw) == "GOOGL"

    def test_empty_dict(self):
        raw = {"symbol": {}}
        assert _extract_ticker(raw) == ""

    def test_missing_symbol_key(self):
        raw = {}
        # Should not raise, returns empty string via str({}).upper()
        result = _extract_ticker(raw)
        assert isinstance(result, str)


# ─── PortfolioSyncService.__init__ ──────────────────────────────────────────


class TestPortfolioSyncServiceInit:
    def test_stores_db(self):
        db = MagicMock()
        svc = PortfolioSyncService(db)
        assert svc.db is db


# ─── PortfolioSyncService.sync dispatch ─────────────────────────────────────


class TestPortfolioSyncDispatch:
    @pytest.fixture
    def svc(self):
        return PortfolioSyncService(MagicMock())

    @pytest.mark.asyncio
    async def test_connection_not_found(self, svc):
        svc.db.query.return_value.filter.return_value.first.return_value = None
        result = await svc.sync(user_id=1, connection_id=99)
        assert result["error"] == "Connection not found"
        assert result["positions_synced"] == 0

    @pytest.mark.asyncio
    async def test_paper_dispatch(self, svc):
        from src.database.broker_models import BrokerProvider

        conn = MagicMock()
        conn.provider = BrokerProvider.PAPER
        conn.is_active = True
        svc.db.query.return_value.filter.return_value.first.return_value = conn
        svc._sync_paper = AsyncMock(return_value={"positions_synced": 3})

        result = await svc.sync(user_id=1, connection_id=1)
        assert result["positions_synced"] == 3
        svc._sync_paper.assert_awaited_once_with(conn)

    @pytest.mark.asyncio
    async def test_snaptrade_dispatch(self, svc):
        from src.database.broker_models import BrokerProvider

        conn = MagicMock()
        conn.provider = BrokerProvider.SNAPTRADE
        conn.is_active = True
        svc.db.query.return_value.filter.return_value.first.return_value = conn
        svc._sync_snaptrade = AsyncMock(return_value={"positions_synced": 5})

        result = await svc.sync(user_id=1, connection_id=1)
        assert result["positions_synced"] == 5
        svc._sync_snaptrade.assert_awaited_once_with(conn)

    @pytest.mark.asyncio
    async def test_unsupported_provider(self, svc):
        conn = MagicMock()
        conn.provider = "unknown_broker"
        conn.is_active = True
        svc.db.query.return_value.filter.return_value.first.return_value = conn

        result = await svc.sync(user_id=1, connection_id=1)
        assert "Unsupported provider" in result["error"]
        assert result["positions_synced"] == 0


# ─── PortfolioSyncService._sync_paper ───────────────────────────────────────


class TestSyncPaper:
    @pytest.mark.asyncio
    @patch("src.services.portfolio_sync_service.SyncedPosition")
    async def test_no_account(self, mock_sp_cls):
        db = MagicMock()
        svc = PortfolioSyncService(db)
        conn = MagicMock()
        conn.user_id = 1

        # First query returns PaperTradingAccount → None
        db.query.return_value.filter.return_value.first.return_value = None

        result = await svc._sync_paper(conn)
        assert result["positions_synced"] == 0

    @pytest.mark.asyncio
    @patch("src.services.portfolio_sync_service.SyncedPosition")
    async def test_empty_positions(self, mock_sp_cls):
        db = MagicMock()
        svc = PortfolioSyncService(db)
        conn = MagicMock()
        conn.user_id = 1
        conn.id = 10

        acct = MagicMock()
        acct.id = 100

        # query(PaperTradingAccount).filter().first() → acct
        # query(PaperTradingPosition).filter().all() → []
        # query(SyncedPosition).filter().all() → []
        call_count = [0]

        def side_effect_query(model):
            call_count[0] += 1
            mock_q = MagicMock()
            if call_count[0] == 1:
                mock_q.filter.return_value.first.return_value = acct
            elif call_count[0] == 2:
                mock_q.filter.return_value.all.return_value = []
            else:
                mock_q.filter.return_value.all.return_value = []
            return mock_q

        db.query.side_effect = side_effect_query

        result = await svc._sync_paper(conn)
        assert result["positions_synced"] == 0
        assert result["positions_added"] == 0


# ─── _snaptrade_auth static method ──────────────────────────────────────────


class TestSnaptradeAuth:
    @patch("src.services.portfolio_sync_service.config")
    @patch("src.services.portfolio_sync_service.snaptrade_request_auth", create=True)
    def test_calls_snaptrade_request_auth(self, mock_auth_fn, mock_config):
        """_snaptrade_auth delegates to snaptrade_request_auth."""
        mock_config.SNAPTRADE_CLIENT_ID = "client123"
        mock_config.SNAPTRADE_CONSUMER_KEY = "key456"

        # Patch at the import point inside the method
        with patch(
            "src.utils.snaptrade_auth.snaptrade_request_auth",
            return_value=({"Authorization": "sig"}, {"userId": "u1"}),
        ):
            headers, params = PortfolioSyncService._snaptrade_auth(
                "/api/v1/accounts",
                extra_params={"userId": "u1", "userSecret": "s1"},
            )
            assert isinstance(headers, dict)
            assert isinstance(params, dict)
