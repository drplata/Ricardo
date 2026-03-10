"""Tests for the persistent PostgreSQL cache for index constituents.

The write-through cache ensures the heatmap endpoint survives FMP outages
by persisting constituent lists to a database table and falling back to
them when the API returns empty.

Also tests the rebalance-aware scheduling logic that only calls FMP for
fresh constituents when inside a quarterly rebalance window (3rd Friday of
Mar/Jun/Sep/Dec + 3 days), saving hundreds of API calls.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

# ── Helpers ────────────────────────────────────────────────────────────────


def _sample_constituents(n: int = 3) -> list[dict]:
    """Return a minimal but realistic constituent list."""
    return [
        {"symbol": "AAPL", "name": "Apple Inc.", "sector": "Technology"},
        {"symbol": "MSFT", "name": "Microsoft Corp", "sector": "Technology"},
        {"symbol": "JPM", "name": "JPMorgan Chase", "sector": "Financials"},
    ][:n]


# ── _empty_heatmap ────────────────────────────────────────────────────────


class TestEmptyHeatmap:
    """Validate the canonical empty-state response shape."""

    def test_sp500_label(self):
        from src.api.routes.market_movers import _empty_heatmap

        result = _empty_heatmap("sp500")
        assert result["index"] == "S&P 500"
        assert result["sectors"] == []
        assert result["stockCount"] == 0

    def test_nasdaq_label(self):
        from src.api.routes.market_movers import _empty_heatmap

        result = _empty_heatmap("nasdaq")
        assert result["index"] == "NASDAQ 100"

    def test_dowjones_label(self):
        from src.api.routes.market_movers import _empty_heatmap

        result = _empty_heatmap("dowjones")
        assert result["index"] == "Dow Jones"

    def test_unknown_index_uses_raw_name(self):
        from src.api.routes.market_movers import _empty_heatmap

        result = _empty_heatmap("ftse100")
        assert result["index"] == "ftse100"

    def test_all_numeric_fields_are_zero(self):
        from src.api.routes.market_movers import _empty_heatmap

        result = _empty_heatmap("sp500")
        assert result["advancing"] == 0
        assert result["declining"] == 0
        assert result["totalMarketCap"] == 0
        assert result["sectorCount"] == 0


# ── _save_constituents_to_db ──────────────────────────────────────────────


class TestSaveConstituentsToDb:
    """Tests for the write-through persist function."""

    @patch("src.database.connection.get_db_session")
    @patch("src.database.analytics_models.IndexConstituentsCache")
    def test_creates_new_row_when_none_exists(self, mock_model_cls, mock_get_db):
        from src.api.routes.market_movers import _save_constituents_to_db

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        _save_constituents_to_db("sp500", _sample_constituents())

        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()

    @patch("src.database.connection.get_db_session")
    @patch("src.database.analytics_models.IndexConstituentsCache")
    def test_updates_existing_row(self, mock_model_cls, mock_get_db):
        from src.api.routes.market_movers import _save_constituents_to_db

        existing_row = MagicMock()
        existing_row.constituents = []
        existing_row.stock_count = 0

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = existing_row
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        data = _sample_constituents()
        _save_constituents_to_db("sp500", data)

        assert existing_row.constituents == data
        assert existing_row.stock_count == 3
        mock_db.add.assert_not_called()  # update, not insert
        mock_db.commit.assert_called_once()

    @patch("src.database.connection.get_db_session")
    def test_db_error_is_swallowed(self, mock_get_db):
        """DB failures must not crash the heatmap endpoint."""
        from src.api.routes.market_movers import _save_constituents_to_db

        mock_get_db.return_value.__enter__ = MagicMock(
            side_effect=RuntimeError("connection refused")
        )
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        # Should not raise
        _save_constituents_to_db("sp500", _sample_constituents())


# ── _load_constituents_from_db ────────────────────────────────────────────


class TestLoadConstituentsFromDb:
    """Tests for the fallback read function."""

    @patch("src.database.connection.get_db_session")
    @patch("src.database.analytics_models.IndexConstituentsCache")
    def test_returns_cached_data_when_available(self, mock_model_cls, mock_get_db):
        from src.api.routes.market_movers import _load_constituents_from_db

        cached_data = _sample_constituents()
        cached_row = MagicMock()
        cached_row.constituents = cached_data
        cached_row.stock_count = 3
        cached_row.updated_at = datetime(2026, 2, 28, tzinfo=UTC)

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = cached_row
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        result = _load_constituents_from_db("sp500")
        assert result == cached_data
        assert len(result) == 3

    @patch("src.database.connection.get_db_session")
    @patch("src.database.analytics_models.IndexConstituentsCache")
    def test_returns_empty_when_no_row(self, mock_model_cls, mock_get_db):
        from src.api.routes.market_movers import _load_constituents_from_db

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        result = _load_constituents_from_db("sp500")
        assert result == []

    @patch("src.database.connection.get_db_session")
    @patch("src.database.analytics_models.IndexConstituentsCache")
    def test_returns_empty_when_constituents_null(self, mock_model_cls, mock_get_db):
        from src.api.routes.market_movers import _load_constituents_from_db

        row = MagicMock()
        row.constituents = None

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = row
        mock_get_db.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        result = _load_constituents_from_db("sp500")
        assert result == []

    @patch("src.database.connection.get_db_session")
    def test_db_error_returns_empty(self, mock_get_db):
        """DB failures must not crash the heatmap endpoint."""
        from src.api.routes.market_movers import _load_constituents_from_db

        mock_get_db.return_value.__enter__ = MagicMock(
            side_effect=RuntimeError("connection refused")
        )
        mock_get_db.return_value.__exit__ = MagicMock(return_value=False)

        result = _load_constituents_from_db("sp500")
        assert result == []


# ── IndexConstituentsCache ORM model ──────────────────────────────────────


class TestIndexConstituentsCacheModel:
    """Validate the ORM model definition."""

    def test_tablename(self):
        from src.database.analytics_models import IndexConstituentsCache

        assert IndexConstituentsCache.__tablename__ == "index_constituents_cache"

    def test_required_columns(self):
        from src.database.analytics_models import IndexConstituentsCache

        columns = {c.name for c in IndexConstituentsCache.__table__.columns}
        assert "id" in columns
        assert "index_name" in columns
        assert "constituents" in columns
        assert "stock_count" in columns
        assert "updated_at" in columns

    def test_index_name_is_unique(self):
        from src.database.analytics_models import IndexConstituentsCache

        col = IndexConstituentsCache.__table__.columns["index_name"]
        assert col.unique is True


# ── Migration chain ───────────────────────────────────────────────────────


class TestMigrationChain:
    """Verify the migration 036 is correctly chained."""

    def test_migration_036_down_revision(self):
        import importlib

        spec = importlib.util.spec_from_file_location(
            "m036",
            "migrations/versions/2026_03_28_0002_036_index_constituents_cache.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        assert mod.revision == "036_index_constituents_cache"
        assert mod.down_revision == "035_robo_advisor_tables"


# ── _third_friday ──────────────────────────────────────────────────────────


class TestThirdFriday:
    """Validate the 3rd-Friday-of-month calculator."""

    def test_march_2026(self):
        from src.api.routes.market_movers import _third_friday

        # March 2026: 1st Fri=6, 2nd=13, 3rd=20
        assert _third_friday(2026, 3) == date(2026, 3, 20)

    def test_june_2026(self):
        from src.api.routes.market_movers import _third_friday

        # June 2026: 1st Fri=5, 2nd=12, 3rd=19
        assert _third_friday(2026, 6) == date(2026, 6, 19)

    def test_september_2026(self):
        from src.api.routes.market_movers import _third_friday

        # September 2026: 1st Fri=4, 2nd=11, 3rd=18
        assert _third_friday(2026, 9) == date(2026, 9, 18)

    def test_december_2026(self):
        from src.api.routes.market_movers import _third_friday

        # December 2026: 1st Fri=4, 2nd=11, 3rd=18
        assert _third_friday(2026, 12) == date(2026, 12, 18)

    def test_march_2025(self):
        from src.api.routes.market_movers import _third_friday

        # March 2025: 1st Fri=7, 2nd=14, 3rd=21
        assert _third_friday(2025, 3) == date(2025, 3, 21)

    def test_result_is_always_a_friday(self):
        from src.api.routes.market_movers import _third_friday

        for year in (2024, 2025, 2026, 2027):
            for month in (3, 6, 9, 12):
                fri = _third_friday(year, month)
                assert fri.weekday() == 4, f"{fri} is not a Friday"


# ── _in_rebalance_window ──────────────────────────────────────────────────


class TestInRebalanceWindow:
    """Validate the quarterly rebalance window detection."""

    def test_on_third_friday_is_inside(self):
        """The 3rd Friday itself is inside the window."""
        from src.api.routes.market_movers import _in_rebalance_window

        assert _in_rebalance_window(date(2026, 3, 20)) is True

    def test_saturday_after_is_inside(self):
        from src.api.routes.market_movers import _in_rebalance_window

        assert _in_rebalance_window(date(2026, 3, 21)) is True

    def test_sunday_after_is_inside(self):
        from src.api.routes.market_movers import _in_rebalance_window

        assert _in_rebalance_window(date(2026, 3, 22)) is True

    def test_monday_after_is_inside(self):
        """3 days after the Friday = Monday."""
        from src.api.routes.market_movers import _in_rebalance_window

        assert _in_rebalance_window(date(2026, 3, 23)) is True

    def test_tuesday_after_is_outside(self):
        """4 days after the Friday = outside the 3-day window."""
        from src.api.routes.market_movers import _in_rebalance_window

        assert _in_rebalance_window(date(2026, 3, 24)) is False

    def test_day_before_friday_is_outside(self):
        from src.api.routes.market_movers import _in_rebalance_window

        assert _in_rebalance_window(date(2026, 3, 19)) is False

    def test_mid_quarter_is_outside(self):
        """A random date in February is far from any rebalance."""
        from src.api.routes.market_movers import _in_rebalance_window

        assert _in_rebalance_window(date(2026, 2, 15)) is False

    def test_june_rebalance(self):
        from src.api.routes.market_movers import _in_rebalance_window

        # June 2026: 3rd Fri = June 19
        assert _in_rebalance_window(date(2026, 6, 19)) is True
        assert _in_rebalance_window(date(2026, 6, 22)) is True  # +3 days = Mon
        assert _in_rebalance_window(date(2026, 6, 23)) is False  # +4 days = Tue

    def test_september_rebalance(self):
        from src.api.routes.market_movers import _in_rebalance_window

        # September 2026: 3rd Fri = Sep 18
        assert _in_rebalance_window(date(2026, 9, 18)) is True
        assert _in_rebalance_window(date(2026, 9, 21)) is True  # +3 = Mon
        assert _in_rebalance_window(date(2026, 9, 22)) is False

    def test_december_rebalance(self):
        from src.api.routes.market_movers import _in_rebalance_window

        # December 2026: 3rd Fri = Dec 18
        assert _in_rebalance_window(date(2026, 12, 18)) is True
        assert _in_rebalance_window(date(2026, 12, 21)) is True
        assert _in_rebalance_window(date(2026, 12, 22)) is False

    def test_january_catches_prior_december(self):
        """Early January should NOT be in the Dec rebalance window."""
        from src.api.routes.market_movers import _in_rebalance_window

        # Dec 2025: 3rd Fri = Dec 19, window ends Dec 22
        assert _in_rebalance_window(date(2026, 1, 1)) is False

    def test_all_four_quarters_detected(self):
        """Each quarter's 3rd Friday should be inside the window."""
        from src.api.routes.market_movers import _in_rebalance_window, _third_friday

        for month in (3, 6, 9, 12):
            fri = _third_friday(2026, month)
            assert _in_rebalance_window(fri) is True, f"3rd Friday of month {month} not detected"

    def test_no_false_positive_mid_months(self):
        """The 15th of every month should NOT be in a rebalance window."""
        from src.api.routes.market_movers import _in_rebalance_window

        for month in range(1, 13):
            assert _in_rebalance_window(date(2026, month, 15)) is False, (
                f"False positive on 2026-{month:02d}-15"
            )


# ── Heatmap endpoint integration with rebalance logic ────────────────────


class TestHeatmapRebalanceIntegration:
    """Verify the heatmap endpoint skips FMP when outside rebalance window."""

    @staticmethod
    def _make_app():
        from fastapi import FastAPI

        from src.api.dependencies import get_current_user
        from src.api.routes.market_movers import router

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_current_user] = lambda: {"user_id": 1}
        return app

    @patch("src.api.routes.market_movers._in_rebalance_window", return_value=False)
    @patch("src.api.routes.market_movers._load_constituents_from_db")
    @patch("src.api.routes.market_movers._fmp")
    def test_outside_window_uses_db_cache_skips_fmp(self, mock_fmp, mock_load_db, _mock_window):
        """When outside rebalance window with DB cache, FMP should NOT be called."""
        from starlette.testclient import TestClient

        from src.api.routes.market_movers import _cache

        _cache.clear()

        mock_load_db.return_value = [
            {"symbol": "AAPL", "name": "Apple", "sector": "Technology"},
        ]
        mock_fmp.get_bulk_quotes.return_value = [
            {
                "symbol": "AAPL",
                "marketCap": 3_000_000_000_000,
                "changesPercentage": 1.0,
                "price": 195.0,
                "change": 1.93,
            },
        ]

        client = TestClient(self._make_app())
        resp = client.get("/market-movers/heatmap?index=sp500")

        assert resp.status_code == 200
        # FMP constituent endpoints should NOT have been called
        mock_fmp.get_sp500_constituents.assert_not_called()
        mock_fmp.get_nasdaq_constituents.assert_not_called()
        mock_fmp.get_dowjones_constituents.assert_not_called()
        # But bulk quotes should still be called (for live prices)
        mock_fmp.get_bulk_quotes.assert_called_once()

    @patch("src.api.routes.market_movers._in_rebalance_window", return_value=True)
    @patch("src.api.routes.market_movers._save_constituents_to_db")
    @patch("src.api.routes.market_movers._load_constituents_from_db", return_value=[])
    @patch("src.api.routes.market_movers._fmp")
    def test_inside_window_calls_fmp(self, mock_fmp, _mock_load, _mock_save, _mock_window):
        """When inside rebalance window, FMP SHOULD be called for fresh data."""
        from starlette.testclient import TestClient

        from src.api.routes.market_movers import _cache

        _cache.clear()

        mock_fmp.get_sp500_constituents.return_value = [
            {"symbol": "AAPL", "name": "Apple", "sector": "Technology"},
        ]
        mock_fmp.get_bulk_quotes.return_value = [
            {
                "symbol": "AAPL",
                "marketCap": 3_000_000_000_000,
                "changesPercentage": 1.0,
                "price": 195.0,
                "change": 1.93,
            },
        ]

        client = TestClient(self._make_app())
        resp = client.get("/market-movers/heatmap?index=sp500")

        assert resp.status_code == 200
        mock_fmp.get_sp500_constituents.assert_called_once()

    @patch("src.api.routes.market_movers._in_rebalance_window", return_value=False)
    @patch("src.api.routes.market_movers._load_constituents_from_db", return_value=[])
    @patch("src.api.routes.market_movers._fmp")
    def test_empty_cache_outside_window_calls_fmp(self, mock_fmp, _mock_load, _mock_window):
        """Even outside the window, if DB cache is empty, FMP must be called."""
        from starlette.testclient import TestClient

        from src.api.routes.market_movers import _cache

        _cache.clear()

        mock_fmp.get_sp500_constituents.return_value = [
            {"symbol": "AAPL", "name": "Apple", "sector": "Technology"},
        ]
        mock_fmp.get_bulk_quotes.return_value = [
            {
                "symbol": "AAPL",
                "marketCap": 3_000_000_000_000,
                "changesPercentage": 1.0,
                "price": 195.0,
                "change": 1.93,
            },
        ]

        client = TestClient(self._make_app())
        resp = client.get("/market-movers/heatmap?index=sp500")

        assert resp.status_code == 200
        # Must call FMP because DB cache is empty (first-time population)
        mock_fmp.get_sp500_constituents.assert_called_once()
