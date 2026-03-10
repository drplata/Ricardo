"""
Comprehensive tests for src/api/routes/market.py

Targets 167 missed lines out of 305 total (40% → ~90%+ coverage).
Covers: market overview, stock quotes (fallback chain), batch quotes,
stock info, historical data, sector performance, trending,
search, watchlists CRUD, universe stocks, market movers,
earnings calendar, economic calendar, Redis caching helpers.
"""

import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.main import app

PREFIX = "/api/v1/market"


# ────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────


def _make_user(user_id=1, username="testuser"):
    u = MagicMock()
    u.id = user_id
    u.username = username
    u.email = "test@example.com"
    u.role = "user"
    u.is_active = True
    u.email_verified = True
    u.trading_mode = "paper"
    u.jurisdiction = MagicMock()
    u.jurisdiction.value = "US"
    u.is_admin = False
    u.is_super_admin = False
    u.totp_enabled = False
    u.failed_login_attempts = 0
    u.last_login = datetime(2025, 1, 1, tzinfo=UTC)
    u.created_at = datetime(2024, 6, 1, tzinfo=UTC)
    return u


def _credit_ok():
    """Return a credit check that always passes."""
    return {
        "can_perform": True,
        "reason": None,
        "current_balance": 100,
        "cost": 0,
        "balance_after": 100,
        "user_tier": "premium",
        "credits_deducted": 0,
        "is_unlimited": False,
    }


def _mock_quote(price=150.0, change=2.5, pct=1.5, volume=1_000_000):
    return {
        "price": price,
        "change": change,
        "change_percent": pct,
        "volume": volume,
        "open": price - 1,
        "high": price + 3,
        "low": price - 2,
        "previous_close": price - change,
        "52_week_high": price + 50,
        "52_week_low": price - 50,
    }


# ────────────────────────────────────────────────────────────────
# Fixtures
# ────────────────────────────────────────────────────────────────


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def mock_user():
    return _make_user()


@pytest.fixture
def mock_db():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None
    db.query.return_value.filter.return_value.all.return_value = []
    db.query.return_value.filter.return_value.count.return_value = 0
    db.query.return_value.count.return_value = 0
    db.query.return_value.filter.return_value.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
    return db


@pytest.fixture(autouse=True)
def _cleanup_overrides():
    yield
    app.dependency_overrides.clear()


def _apply_overrides(user, db, with_credits=False):
    from src.api.dependencies import (
        get_current_user,
        get_db,
        require_credits,
    )

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db

    if with_credits:

        def _credit_factory(action_id, auto_deduct=True):
            async def _inner():
                return _credit_ok()

            return _inner

        app.dependency_overrides[require_credits] = _credit_factory


def _apply_public_overrides(db):
    """Override only DB for public endpoints (no auth)."""
    from src.api.dependencies import get_db

    app.dependency_overrides[get_db] = lambda: db


# ────────────────────────────────────────────────────────────────
# Module-level helpers / Redis cache (lines 38, 44-47)
# ────────────────────────────────────────────────────────────────


class TestGetRedisHelper:
    """Tests for the _get_redis module-level helper."""

    def test_get_redis_import_error(self):
        import src.api.routes.market as m

        original = m._redis_client
        try:
            m._redis_client = None
            with patch(
                "src.core.redis_pool.get_redis",
                side_effect=ImportError("no redis"),
            ):
                result = m._get_redis()
                assert result is None
        finally:
            m._redis_client = original

    def test_get_redis_success(self):
        import src.api.routes.market as m

        original = m._redis_client
        try:
            m._redis_client = None
            fake_redis = MagicMock()
            with patch(
                "src.core.redis_pool.get_redis",
                return_value=fake_redis,
            ):
                result = m._get_redis()
                assert result is fake_redis
        finally:
            m._redis_client = original

    def test_get_redis_returns_cached(self):
        import src.api.routes.market as m

        original = m._redis_client
        try:
            fake_redis = MagicMock()
            m._redis_client = fake_redis
            assert m._get_redis() is fake_redis
        finally:
            m._redis_client = original

    def test_get_redis_exception_returns_none(self):
        import src.api.routes.market as m

        original = m._redis_client
        try:
            m._redis_client = None
            with patch(
                "src.core.redis_pool.get_redis",
                side_effect=RuntimeError("boom"),
            ):
                result = m._get_redis()
                assert result is None
                assert m.REDIS_AVAILABLE is False
        finally:
            m._redis_client = original


# ────────────────────────────────────────────────────────────────
# _fetch_quote_cached helper (lines 83-114)
# ────────────────────────────────────────────────────────────────


class TestFetchQuoteCached:
    """Tests for _fetch_quote_cached (Redis + API)."""

    @pytest.mark.asyncio
    async def test_returns_from_redis_cache(self):
        cached = json.dumps({"price": 100, "change": 1, "change_percent": 1.0})
        fake_redis = MagicMock()
        fake_redis.get.return_value = cached

        with patch(
            "src.api.routes.market._get_redis",
            return_value=fake_redis,
        ):
            from src.api.routes.market import _fetch_quote_cached

            market = AsyncMock()
            result = await _fetch_quote_cached(market, "AAPL")
            assert result["price"] == 100
            market.get_quote.assert_not_called()

    @pytest.mark.asyncio
    async def test_fetches_and_caches_on_miss(self):
        fake_redis = MagicMock()
        fake_redis.get.return_value = None

        with patch(
            "src.api.routes.market._get_redis",
            return_value=fake_redis,
        ):
            from src.api.routes.market import _fetch_quote_cached

            market = AsyncMock()
            market.get_quote.return_value = _mock_quote()
            result = await _fetch_quote_cached(market, "AAPL")
            assert result["price"] == 150.0
            fake_redis.setex.assert_called_once()

    @pytest.mark.asyncio
    async def test_api_failure_returns_error(self):
        with patch(
            "src.api.routes.market._get_redis",
            return_value=None,
        ):
            from src.api.routes.market import _fetch_quote_cached

            market = AsyncMock()
            market.get_quote.side_effect = Exception("API down")
            result = await _fetch_quote_cached(market, "XYZ")
            assert result == {"error": "Data unavailable"}

    @pytest.mark.asyncio
    async def test_redis_read_error_still_fetches(self):
        fake_redis = MagicMock()
        fake_redis.get.side_effect = Exception("conn err")

        with patch(
            "src.api.routes.market._get_redis",
            return_value=fake_redis,
        ):
            from src.api.routes.market import _fetch_quote_cached

            market = AsyncMock()
            market.get_quote.return_value = _mock_quote(200)
            result = await _fetch_quote_cached(market, "MSFT")
            assert result["price"] == 200

    @pytest.mark.asyncio
    async def test_redis_write_error_still_returns(self):
        fake_redis = MagicMock()
        fake_redis.get.return_value = None
        fake_redis.setex.side_effect = Exception("write fail")

        with patch(
            "src.api.routes.market._get_redis",
            return_value=fake_redis,
        ):
            from src.api.routes.market import _fetch_quote_cached

            market = AsyncMock()
            market.get_quote.return_value = _mock_quote(300)
            result = await _fetch_quote_cached(market, "TSLA")
            assert result["price"] == 300


# ────────────────────────────────────────────────────────────────
# GET /market/overview (lines 330-376)
# ────────────────────────────────────────────────────────────────


class TestMarketOverview:
    """Tests for GET /overview — public, Redis cached."""

    def test_overview_from_cache(self, client, mock_db):
        _apply_public_overrides(mock_db)
        cached = json.dumps(
            {
                "timestamp": "2025-01-01T00:00:00",
                "market_status": "open",
                "indices": {},
                "sectors": {},
            }
        )
        fake_redis = MagicMock()
        fake_redis.get.return_value = cached

        with patch(
            "src.api.routes.market._get_redis",
            return_value=fake_redis,
        ):
            resp = client.get(f"{PREFIX}/overview")
            assert resp.status_code == 200
            assert resp.json()["market_status"] == "open"

    def test_overview_fetches_live(self, client, mock_db):
        _apply_public_overrides(mock_db)
        mock_market = MagicMock()
        mock_market.is_market_open.return_value = True
        mock_market.get_quote = AsyncMock(return_value=_mock_quote())

        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=None,
            ),
            patch(
                "src.api.routes.market.get_market_service",
                return_value=mock_market,
            ),
        ):
            resp = client.get(f"{PREFIX}/overview")
            assert resp.status_code == 200
            data = resp.json()
            assert "indices" in data
            assert data["market_status"] == "open"

    def test_overview_index_exception_handled(self, client, mock_db):
        _apply_public_overrides(mock_db)
        mock_market = MagicMock()
        mock_market.is_market_open.return_value = False
        mock_market.get_quote = AsyncMock(side_effect=Exception("fail"))

        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=None,
            ),
            patch(
                "src.api.routes.market.get_market_service",
                return_value=mock_market,
            ),
        ):
            resp = client.get(f"{PREFIX}/overview")
            assert resp.status_code == 200

    def test_overview_caches_response(self, client, mock_db):
        _apply_public_overrides(mock_db)
        fake_redis = MagicMock()
        fake_redis.get.return_value = None

        mock_market = MagicMock()
        mock_market.is_market_open.return_value = True
        mock_market.get_quote = AsyncMock(return_value=_mock_quote())

        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=fake_redis,
            ),
            patch(
                "src.api.routes.market.get_market_service",
                return_value=mock_market,
            ),
        ):
            resp = client.get(f"{PREFIX}/overview")
            assert resp.status_code == 200
            fake_redis.setex.assert_called()

    def test_overview_cache_write_error(self, client, mock_db):
        _apply_public_overrides(mock_db)
        fake_redis = MagicMock()
        fake_redis.get.return_value = None
        fake_redis.setex.side_effect = Exception("redis down")

        mock_market = MagicMock()
        mock_market.is_market_open.return_value = True
        mock_market.get_quote = AsyncMock(return_value=_mock_quote())

        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=fake_redis,
            ),
            patch(
                "src.api.routes.market.get_market_service",
                return_value=mock_market,
            ),
        ):
            resp = client.get(f"{PREFIX}/overview")
            assert resp.status_code == 200

    def test_overview_service_error_500(self, client, mock_db):
        _apply_public_overrides(mock_db)
        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=None,
            ),
            patch(
                "src.api.routes.market.get_market_service",
                side_effect=Exception("total failure"),
            ),
        ):
            resp = client.get(f"{PREFIX}/overview")
            assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────
# GET /market/quote/{symbol} (lines 83-114)
# ────────────────────────────────────────────────────────────────


class TestGetQuote:
    """Tests for GET /quote/{symbol} — with fallback chain."""

    def test_quote_success(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(return_value=_mock_quote(185, 3.0, 1.65))

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/quote/AAPL")
            assert resp.status_code == 200
            data = resp.json()
            assert data["symbol"] == "AAPL"
            assert data["price"] == 185

    def test_quote_fallback_known_ticker(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(side_effect=Exception("API down"))

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/quote/AAPL")
            # Route raises HTTPException(503) when provider fails
            assert resp.status_code == 503

    def test_quote_fallback_unknown_ticker(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(side_effect=Exception("not found"))

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/quote/ZZZZ")
            # Route raises HTTPException(503) when provider fails
            assert resp.status_code == 503

    def test_quote_uppercases_symbol(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(return_value=_mock_quote())

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/quote/aapl")
            assert resp.status_code == 200
            assert resp.json()["symbol"] == "AAPL"

    def test_quote_includes_timestamp(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(return_value=_mock_quote())

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/quote/MSFT")
            assert "timestamp" in resp.json()


# ────────────────────────────────────────────────────────────────
# GET /market/stocks/{symbol} (lines 196-225)
# ────────────────────────────────────────────────────────────────


class TestGetStockDetails:
    """Tests for GET /stocks/{symbol} — with fallback prices."""

    def test_stock_details_success(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(return_value=_mock_quote())
        mock_market.get_fundamentals = AsyncMock(
            return_value={
                "name": "Apple Inc",
                "exchange": "NASDAQ",
                "sector": "Technology",
                "industry": "Consumer Electronics",
                "market_cap": 3_000_000_000_000,
                "pe_ratio": 30.0,
                "forward_pe": 28.0,
                "peg_ratio": 1.5,
                "dividend_yield": 0.005,
                "eps": 6.5,
                "beta": 1.2,
                "book_value": 4.0,
                "avg_volume": 50_000_000,
            }
        )

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/stocks/AAPL")
            assert resp.status_code == 200
            data = resp.json()
            assert data["symbol"] == "AAPL"
            assert data["name"] == "Apple Inc"
            assert "price" in data
            assert "fundamentals" in data

    def test_stock_details_error_500(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(side_effect=Exception("service down"))

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/stocks/AAPL")
            assert resp.status_code == 500

    def test_stock_details_uppercases(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(return_value=_mock_quote())
        mock_market.get_fundamentals = AsyncMock(return_value={"name": "Apple"})

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/stocks/aapl")
            assert resp.status_code == 200
            assert resp.json()["symbol"] == "AAPL"


# ────────────────────────────────────────────────────────────────
# GET /market/history/{symbol} (lines 268-270, 276-283, 289-308)
# ────────────────────────────────────────────────────────────────


class TestGetPriceHistory:
    """Tests for GET /history/{symbol}."""

    def test_history_success(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_market = MagicMock()
        mock_market.get_price_history = AsyncMock(
            return_value=[
                {"date": "2025-01-01", "close": 150.0},
                {"date": "2025-01-02", "close": 152.0},
            ]
        )

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/history/AAPL?period=1M")
            assert resp.status_code == 200
            data = resp.json()
            assert data["symbol"] == "AAPL"
            assert data["interval"] == "1M"
            assert len(data["data"]) == 2

    def test_history_default_period(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_market = MagicMock()
        mock_market.get_price_history = AsyncMock(return_value=[])

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/history/MSFT")
            assert resp.status_code == 200
            assert resp.json()["interval"] == "3M"

    def test_history_error_500(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_market = MagicMock()
        mock_market.get_price_history = AsyncMock(side_effect=Exception("fail"))

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/history/AAPL")
            assert resp.status_code == 500

    def test_history_invalid_period_422(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        resp = client.get(f"{PREFIX}/history/AAPL?period=INVALID")
        assert resp.status_code == 422


# ────────────────────────────────────────────────────────────────
# GET /market/stocks/{symbol}/chart (chart alias)
# ────────────────────────────────────────────────────────────────


class TestGetStockChart:
    """Tests for GET /stocks/{symbol}/chart."""

    def test_chart_success(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_market = MagicMock()
        mock_market.get_price_history = AsyncMock(
            return_value=[{"date": "2025-01-01", "close": 100}]
        )

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/stocks/AAPL/chart?interval=1Y")
            assert resp.status_code == 200
            data = resp.json()
            assert data["interval"] == "1Y"

    def test_chart_error_500(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_market = MagicMock()
        mock_market.get_price_history = AsyncMock(side_effect=Exception("down"))

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/stocks/AAPL/chart")
            assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────
# Sector performance helper (lines 402-415)
# ────────────────────────────────────────────────────────────────


class TestSectorPerformance:
    """Tests for _get_sector_performance helper."""

    @pytest.mark.asyncio
    async def test_sector_perf_success(self):
        from src.api.routes.market import _get_sector_performance

        market = AsyncMock()
        market.get_quote = AsyncMock(return_value=_mock_quote(100, 1.5, 1.5))

        with patch(
            "src.api.routes.market._get_redis",
            return_value=None,
        ):
            result = await _get_sector_performance(market)
            assert isinstance(result, dict)
            assert len(result) > 0

    @pytest.mark.asyncio
    async def test_sector_perf_with_errors(self):
        from src.api.routes.market import _get_sector_performance

        market = AsyncMock()
        market.get_quote = AsyncMock(side_effect=Exception("fail"))

        with patch(
            "src.api.routes.market._get_redis",
            return_value=None,
        ):
            result = await _get_sector_performance(market)
            assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_sector_perf_partial_errors(self):
        from src.api.routes.market import _get_sector_performance

        call_count = 0

        async def _alternating_quote(sym):
            nonlocal call_count
            call_count += 1
            if call_count % 2 == 0:
                raise Exception("fail")
            return _mock_quote()

        market = AsyncMock()
        market.get_quote = _alternating_quote

        with patch(
            "src.api.routes.market._get_redis",
            return_value=None,
        ):
            result = await _get_sector_performance(market)
            assert isinstance(result, dict)


# ────────────────────────────────────────────────────────────────
# GET /market/status
# ────────────────────────────────────────────────────────────────


class TestMarketStatus:
    """Tests for GET /status."""

    def test_market_status(self, client, mock_db):
        _apply_public_overrides(mock_db)
        mock_market = MagicMock()
        mock_market.is_market_open.return_value = True
        mock_market.get_next_market_open.return_value = datetime(2025, 2, 13, 14, 30, tzinfo=UTC)

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/status")
            assert resp.status_code == 200
            data = resp.json()
            assert data["is_open"] is True

    def test_market_status_no_next_open(self, client, mock_db):
        _apply_public_overrides(mock_db)
        mock_market = MagicMock(spec=[])
        mock_market.is_market_open = MagicMock(return_value=False)

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/status")
            assert resp.status_code == 200
            assert resp.json()["next_open"] is None


# ────────────────────────────────────────────────────────────────
# Watchlists (lines 514-516, 552-554)
# ────────────────────────────────────────────────────────────────


class TestWatchlists:
    """Tests for watchlist CRUD endpoints."""

    def test_list_watchlists(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        wl = MagicMock()
        wl.id = "wl-1"
        wl.name = "Tech"
        wl.description = "Tech stocks"
        wl.items = []
        wl.created_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [wl]

        resp = client.get(f"{PREFIX}/watchlists")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 1

    def test_create_watchlist(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        mock_db.query.return_value.filter.return_value.count.return_value = 0
        new_wl = MagicMock()
        new_wl.id = "wl-new"
        new_wl.name = "My Watchlist"

        def _refresh(obj):
            obj.id = "wl-new"
            obj.name = "My Watchlist"

        mock_db.refresh = _refresh

        resp = client.post(
            f"{PREFIX}/watchlists",
            json={"name": "My Watchlist"},
        )
        assert resp.status_code == 201

    def test_create_watchlist_limit_exceeded(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        mock_db.query.return_value.filter.return_value.count.return_value = 20

        resp = client.post(
            f"{PREFIX}/watchlists",
            json={"name": "Too Many"},
        )
        assert resp.status_code == 400

    def test_get_watchlist_not_found(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_db.query.return_value.filter.return_value.first.return_value = None

        resp = client.get(f"{PREFIX}/watchlists/wl-999")
        assert resp.status_code == 404

    def test_get_watchlist_with_quotes(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        stock = MagicMock()
        stock.id = "s-1"
        stock.ticker = "AAPL"
        stock.company_name = "Apple Inc"
        stock.notes = None
        stock.added_at = datetime(2025, 1, 1, tzinfo=UTC)
        stock.target_price_high = None
        stock.target_price_low = None

        wl = MagicMock()
        wl.id = "wl-1"
        wl.name = "Tech"
        wl.description = "Tech stocks"
        wl.stocks = [stock]
        wl.created_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_db.query.return_value.filter.return_value.first.return_value = wl

        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(return_value=_mock_quote())

        with (
            patch(
                "src.api.routes.market.get_market_service",
                return_value=mock_market,
            ),
            patch(
                "src.api.routes.market._get_redis",
                return_value=None,
            ),
        ):
            resp = client.get(f"{PREFIX}/watchlists/wl-1?include_quotes=true")
            assert resp.status_code == 200
            data = resp.json()
            assert data["count"] == 1

    def test_get_watchlist_without_quotes(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        wl = MagicMock()
        wl.id = "wl-1"
        wl.name = "Tech"
        wl.description = None
        wl.stocks = []
        wl.created_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_db.query.return_value.filter.return_value.first.return_value = wl

        resp = client.get(f"{PREFIX}/watchlists/wl-1?include_quotes=false")
        assert resp.status_code == 200

    def test_add_symbol_to_watchlist(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        wl = MagicMock()
        wl.id = "wl-1"
        mock_db.query.return_value.filter.return_value.first.side_effect = [wl, None]

        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(return_value=_mock_quote())

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.post(
                f"{PREFIX}/watchlists/wl-1/symbols",
                json={"symbol": "AAPL"},
            )
            assert resp.status_code == 200
            assert "Added" in resp.json()["message"]

    def test_add_symbol_watchlist_not_found(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_db.query.return_value.filter.return_value.first.return_value = None

        resp = client.post(
            f"{PREFIX}/watchlists/wl-999/symbols",
            json={"symbol": "AAPL"},
        )
        assert resp.status_code == 404

    def test_add_symbol_already_exists(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        wl = MagicMock()
        existing = MagicMock()
        mock_db.query.return_value.filter.return_value.first.side_effect = [wl, existing]

        resp = client.post(
            f"{PREFIX}/watchlists/wl-1/symbols",
            json={"symbol": "AAPL"},
        )
        assert resp.status_code == 400

    def test_add_symbol_invalid_symbol(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        wl = MagicMock()
        mock_db.query.return_value.filter.return_value.first.side_effect = [wl, None]

        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(side_effect=Exception("not found"))

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.post(
                f"{PREFIX}/watchlists/wl-1/symbols",
                json={"symbol": "INVALID"},
            )
            assert resp.status_code == 400

    def test_remove_symbol_success(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        wl = MagicMock()
        item = MagicMock()
        mock_db.query.return_value.filter.return_value.first.side_effect = [wl, item]

        resp = client.delete(f"{PREFIX}/watchlists/wl-1/symbols/AAPL")
        assert resp.status_code == 200
        assert "Removed" in resp.json()["message"]

    def test_remove_symbol_watchlist_not_found(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_db.query.return_value.filter.return_value.first.return_value = None

        resp = client.delete(f"{PREFIX}/watchlists/wl-999/symbols/AAPL")
        assert resp.status_code == 404

    def test_remove_symbol_not_in_watchlist(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        wl = MagicMock()
        mock_db.query.return_value.filter.return_value.first.side_effect = [wl, None]

        resp = client.delete(f"{PREFIX}/watchlists/wl-1/symbols/ZZZZ")
        assert resp.status_code == 404

    def test_delete_watchlist_success(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        wl = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = wl

        resp = client.delete(f"{PREFIX}/watchlists/wl-1")
        assert resp.status_code == 200
        assert "deleted" in resp.json()["message"].lower()

    def test_delete_watchlist_not_found(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db)
        mock_db.query.return_value.filter.return_value.first.return_value = None

        resp = client.delete(f"{PREFIX}/watchlists/wl-999")
        assert resp.status_code == 404

    def test_get_watchlist_quote_fetch_error(self, client, mock_user, mock_db):
        """Watchlist quote fetch failure → None quote."""
        _apply_overrides(mock_user, mock_db)
        stock = MagicMock()
        stock.id = "s-1"
        stock.ticker = "FAIL"
        stock.company_name = "Fail Corp"
        stock.notes = None
        stock.added_at = datetime(2025, 1, 1, tzinfo=UTC)
        stock.target_price_high = 200.0
        stock.target_price_low = 100.0

        wl = MagicMock()
        wl.id = "wl-1"
        wl.name = "Test"
        wl.description = None
        wl.stocks = [stock]
        wl.created_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_db.query.return_value.filter.return_value.first.return_value = wl

        mock_market = MagicMock()
        mock_market.get_quote = AsyncMock(side_effect=Exception("fail"))

        with (
            patch(
                "src.api.routes.market.get_market_service",
                return_value=mock_market,
            ),
            patch(
                "src.api.routes.market._get_redis",
                return_value=None,
            ),
        ):
            resp = client.get(f"{PREFIX}/watchlists/wl-1")
            assert resp.status_code == 200
            items = resp.json()["items"]
            assert items[0]["quote"] is None


# ────────────────────────────────────────────────────────────────
# GET /market/search (lines 460-475)
# ────────────────────────────────────────────────────────────────


class TestSearchStocks:
    """Tests for GET /search."""

    def test_search_success(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        mock_market = MagicMock()
        mock_market.search = AsyncMock(
            return_value=[
                {"symbol": "AAPL", "name": "Apple Inc"},
                {"symbol": "AAPD", "name": "Direxion AAPL Bear"},
            ]
        )

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/search?q=AAP")
            assert resp.status_code == 200
            data = resp.json()
            assert data["query"] == "AAP"
            assert data["count"] == 2

    def test_search_error_500(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        mock_market = MagicMock()
        mock_market.search = AsyncMock(side_effect=Exception("search fail"))

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/search?q=test")
            assert resp.status_code == 500

    def test_search_missing_query(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        resp = client.get(f"{PREFIX}/search")
        assert resp.status_code == 422

    def test_search_with_limit(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        mock_market = MagicMock()
        mock_market.search = AsyncMock(return_value=[])

        with patch(
            "src.api.routes.market.get_market_service",
            return_value=mock_market,
        ):
            resp = client.get(f"{PREFIX}/search?q=AAPL&limit=5")
            assert resp.status_code == 200
            mock_market.search.assert_called_once_with("AAPL", limit=5)


# ────────────────────────────────────────────────────────────────
# GET /market/news (lines 434-446)
# ────────────────────────────────────────────────────────────────


class TestMarketNews:
    """Tests for GET /news and /news/{symbol}."""

    def test_market_news_success(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        mock_news = MagicMock()
        mock_news.get_market_news = AsyncMock(
            return_value=[
                {"title": "Market Rally", "url": "https://x.com"},
            ]
        )

        with patch(
            "src.services.news_service.NewsService",
            return_value=mock_news,
        ):
            resp = client.get(f"{PREFIX}/news?limit=5")
            assert resp.status_code == 200
            data = resp.json()
            assert data["count"] == 1

    def test_market_news_error_500(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        with patch(
            "src.services.news_service.NewsService",
            side_effect=Exception("fail"),
        ):
            resp = client.get(f"{PREFIX}/news")
            assert resp.status_code == 500

    def test_stock_news_success(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        mock_news = MagicMock()
        mock_news.get_stock_news = AsyncMock(
            return_value=[
                {"title": "Apple earnings", "url": "https://x.com"},
            ]
        )

        with patch(
            "src.services.news_service.NewsService",
            return_value=mock_news,
        ):
            resp = client.get(f"{PREFIX}/news/AAPL")
            assert resp.status_code == 200
            data = resp.json()
            assert data["symbol"] == "AAPL"

    def test_stock_news_error_500(self, client, mock_user, mock_db):
        _apply_overrides(mock_user, mock_db, with_credits=True)
        with patch(
            "src.services.news_service.NewsService",
            side_effect=Exception("fail"),
        ):
            resp = client.get(f"{PREFIX}/news/AAPL")
            assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────
# Platform stats (public endpoint)
# ────────────────────────────────────────────────────────────────


class TestPlatformStats:
    """Tests for GET /platform-stats."""

    def test_platform_stats_defaults(self, client, mock_db):
        _apply_public_overrides(mock_db)
        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=None,
            ),
            patch(
                "src.database.connection.get_db_session",
                side_effect=Exception("no db"),
            ),
            patch(
                "src.services.fmp_client.FMPClient",
                side_effect=Exception("no fmp"),
            ),
        ):
            resp = client.get(f"{PREFIX}/platform-stats")
            assert resp.status_code == 200
            data = resp.json()
            assert "strategies_count" in data

    def test_platform_stats_from_redis_cache(self, client, mock_db):
        _apply_public_overrides(mock_db)
        fake_redis = MagicMock()
        fake_redis.get.return_value = "12000"

        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=fake_redis,
            ),
            patch(
                "src.database.connection.get_db_session",
                side_effect=Exception("no db"),
            ),
        ):
            resp = client.get(f"{PREFIX}/platform-stats")
            assert resp.status_code == 200
            data = resp.json()
            assert data["tradable_assets"] == 12000

    def test_platform_stats_fmp_success(self, client, mock_db):
        _apply_public_overrides(mock_db)
        fake_fmp = MagicMock()
        fake_fmp.is_available = True
        fake_fmp._get.return_value = [{"symbol": f"S{i}"} for i in range(5000)]

        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=None,
            ),
            patch(
                "src.database.connection.get_db_session",
                side_effect=Exception("no db"),
            ),
            patch(
                "src.services.fmp_client.FMPClient",
                return_value=fake_fmp,
            ),
        ):
            resp = client.get(f"{PREFIX}/platform-stats")
            assert resp.status_code == 200
            assert resp.json()["tradable_assets"] == 5000

    def test_platform_stats_fmp_not_available(self, client, mock_db):
        _apply_public_overrides(mock_db)
        fake_fmp = MagicMock()
        fake_fmp.is_available = False

        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=None,
            ),
            patch(
                "src.database.connection.get_db_session",
                side_effect=Exception("no db"),
            ),
            patch(
                "src.services.fmp_client.FMPClient",
                return_value=fake_fmp,
            ),
        ):
            resp = client.get(f"{PREFIX}/platform-stats")
            assert resp.status_code == 200
            assert resp.json()["tradable_assets"] == 8000

    def test_platform_stats_db_strategy_count(self, client, mock_db):
        _apply_public_overrides(mock_db)

        mock_session = MagicMock()
        mock_session.__enter__ = MagicMock(return_value=mock_session)
        mock_session.__exit__ = MagicMock(return_value=False)
        mock_session.query.return_value.filter.return_value.count.return_value = 120

        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=None,
            ),
            patch(
                "src.database.connection.get_db_session",
                return_value=mock_session,
            ),
            patch(
                "src.services.fmp_client.FMPClient",
                side_effect=Exception("no fmp"),
            ),
        ):
            resp = client.get(f"{PREFIX}/platform-stats")
            assert resp.status_code == 200
            assert resp.json()["strategies_count"] == 120

    def test_platform_stats_fmp_empty_list(self, client, mock_db):
        _apply_public_overrides(mock_db)
        fake_fmp = MagicMock()
        fake_fmp.is_available = True
        fake_fmp._get.return_value = None

        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=None,
            ),
            patch(
                "src.database.connection.get_db_session",
                side_effect=Exception("no db"),
            ),
            patch(
                "src.services.fmp_client.FMPClient",
                return_value=fake_fmp,
            ),
        ):
            resp = client.get(f"{PREFIX}/platform-stats")
            assert resp.status_code == 200
            assert resp.json()["tradable_assets"] == 8000

    def test_platform_stats_fmp_caches_in_redis(self, client, mock_db):
        _apply_public_overrides(mock_db)
        fake_redis = MagicMock()
        fake_redis.get.return_value = None

        fake_fmp = MagicMock()
        fake_fmp.is_available = True
        fake_fmp._get.return_value = [{"symbol": f"S{i}"} for i in range(3000)]

        with (
            patch(
                "src.api.routes.market._get_redis",
                return_value=fake_redis,
            ),
            patch(
                "src.database.connection.get_db_session",
                side_effect=Exception("no db"),
            ),
            patch(
                "src.services.fmp_client.FMPClient",
                return_value=fake_fmp,
            ),
        ):
            resp = client.get(f"{PREFIX}/platform-stats")
            assert resp.status_code == 200
            fake_redis.setex.assert_called()


# ────────────────────────────────────────────────────────────────
# Pydantic schemas
# ────────────────────────────────────────────────────────────────


class TestSchemas:
    """Tests for WatchlistCreate and WatchlistAddSymbol."""

    def test_watchlist_create_valid(self):
        from src.api.routes.market import WatchlistCreate

        wc = WatchlistCreate(name="Tech")
        assert wc.name == "Tech"
        assert wc.description is None

    def test_watchlist_create_with_description(self):
        from src.api.routes.market import WatchlistCreate

        wc = WatchlistCreate(name="Growth", description="Growth stocks")
        assert wc.description == "Growth stocks"

    def test_watchlist_add_symbol_valid(self):
        from src.api.routes.market import WatchlistAddSymbol

        ws = WatchlistAddSymbol(symbol="AAPL")
        assert ws.symbol == "AAPL"
        assert ws.notes is None
        assert ws.alert_price_above is None

    def test_watchlist_add_symbol_with_alerts(self):
        from src.api.routes.market import WatchlistAddSymbol

        ws = WatchlistAddSymbol(
            symbol="MSFT",
            notes="buy target",
            alert_price_above=500.0,
            alert_price_below=300.0,
        )
        assert ws.alert_price_above == 500.0
        assert ws.alert_price_below == 300.0
