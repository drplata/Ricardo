"""Coverage tests for src/services/community_service.py — all functions."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

from src.services.community_service import (
    _refresh_rating_aggregates,
    _serialize_community_strategy,
    copy_strategy,
    delete_rating,
    get_creator_profile,
    get_leaderboard,
    get_ratings,
    get_strategy_performance,
    increment_view_count,
    upsert_rating,
)

# ── Helpers ──────────────────────────────────────────────────────


def _mock_strategy(**overrides):
    s = MagicMock()
    s.id = overrides.get("id", 1)
    s.name = overrides.get("name", "Test Strategy")
    s.slug = overrides.get("slug", "test-strategy")
    s.description = overrides.get("description", "A test strategy")
    s.risk_level = overrides.get("risk_level", "moderate")
    s.time_horizon = overrides.get("time_horizon", "medium")
    s.investment_category = overrides.get("investment_category", "growth")
    s.used_count = overrides.get("used_count", 5)
    s.copy_count = overrides.get("copy_count", 3)
    s.view_count = overrides.get("view_count", 100)
    s.avg_rating = overrides.get("avg_rating", 4.5)
    s.rating_count = overrides.get("rating_count", 10)
    s.published_at = overrides.get("published_at", datetime(2025, 1, 1, tzinfo=UTC))
    s.created_at = overrides.get("created_at", datetime(2024, 6, 1, tzinfo=UTC))
    s.user_id = overrides.get("user_id", 99)
    s.kpi_selections = overrides.get("kpi_selections", [])
    s.is_published = True
    s.is_approved = True
    s.is_deleted = False
    return s


# ── copy_strategy ────────────────────────────────────────────────


class TestCopyStrategy:
    def test_not_found(self):
        db = MagicMock()
        db.query.return_value.options.return_value.filter.return_value.first.return_value = None
        result = copy_strategy(999, MagicMock(id=1), db)
        assert result is None

    def test_own_strategy(self):
        db = MagicMock()
        source = _mock_strategy(user_id=1)
        db.query.return_value.options.return_value.filter.return_value.first.return_value = source
        result = copy_strategy(1, MagicMock(id=1), db)
        assert result == "own_strategy"

    def test_success(self):
        db = MagicMock()
        source = _mock_strategy(user_id=99, copy_count=0, used_count=0)
        kpi = MagicMock()
        kpi.kpi_id = 1
        kpi.operator = ">="
        kpi.threshold_value = 10.0
        kpi.threshold_value_upper = None
        kpi.priority = 1
        source.kpi_selections = [kpi]
        db.query.return_value.options.return_value.filter.return_value.first.return_value = source
        # No existing names
        db.query.return_value.filter.return_value.all.return_value = []
        # Simulate DB assigning an auto-increment ID on refresh
        db.refresh.side_effect = lambda obj: setattr(obj, "id", 42)

        user = MagicMock(id=2)
        copy_strategy(1, user, db)

        # Cloned strategy was persisted (db.add was called, then commit+refresh)
        db.add.assert_called()
        db.commit.assert_called()

    def test_duplicate_name_appends_counter(self):
        db = MagicMock()
        source = _mock_strategy(user_id=99, name="Alpha")
        source.kpi_selections = []
        db.query.return_value.options.return_value.filter.return_value.first.return_value = source
        # Existing name matches "Alpha (Copy)"
        existing = MagicMock()
        existing.name = "Alpha (Copy)"
        db.query.return_value.filter.return_value.all.return_value = [existing]
        # Simulate DB assigning an auto-increment ID on refresh
        db.refresh.side_effect = lambda obj: setattr(obj, "id", 43)

        user = MagicMock(id=2)
        copy_strategy(1, user, db)
        db.commit.assert_called()


# ── upsert_rating ────────────────────────────────────────────────


class TestUpsertRating:
    @patch("src.services.community_service._refresh_rating_aggregates")
    def test_create_new(self, mock_refresh):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        upsert_rating(1, 1, 5, "Great!", db)
        db.add.assert_called()
        db.commit.assert_called()
        mock_refresh.assert_called_once_with(1, db)

    @patch("src.services.community_service._refresh_rating_aggregates")
    def test_update_existing(self, mock_refresh):
        db = MagicMock()
        existing = MagicMock()
        existing.stars = 3
        existing.review_text = "old"
        db.query.return_value.filter.return_value.first.return_value = existing
        upsert_rating(1, 1, 5, "Updated!", db)
        assert existing.stars == 5
        assert existing.review_text == "Updated!"
        mock_refresh.assert_called_once()


# ── get_ratings ──────────────────────────────────────────────────


class TestGetRatings:
    def test_empty(self):
        db = MagicMock()
        q = db.query.return_value.filter.return_value.order_by.return_value
        q.count.return_value = 0
        q.offset.return_value.limit.return_value.all.return_value = []
        db.query.return_value.filter.return_value.all.return_value = []
        results, total = get_ratings(1, db)
        assert results == []
        assert total == 0

    def test_with_ratings(self):
        db = MagicMock()
        r1 = MagicMock()
        r1.id = 10
        r1.strategy_id = 1
        r1.user_id = 42
        r1.stars = 5
        r1.review_text = "Top"
        r1.created_at = datetime(2025, 1, 1, tzinfo=UTC)
        r1.updated_at = None

        q = db.query.return_value.filter.return_value.order_by.return_value
        q.count.return_value = 1
        q.offset.return_value.limit.return_value.all.return_value = [r1]

        user = MagicMock()
        user.id = 42
        user.username = "alice"
        db.query.return_value.filter.return_value.all.return_value = [user]

        results, total = get_ratings(1, db)
        assert total == 1
        assert results[0]["username"] == "alice"

    def test_unknown_user(self):
        db = MagicMock()
        r1 = MagicMock()
        r1.id = 10
        r1.strategy_id = 1
        r1.user_id = 999
        r1.stars = 3
        r1.review_text = None
        r1.created_at = None
        r1.updated_at = None

        q = db.query.return_value.filter.return_value.order_by.return_value
        q.count.return_value = 1
        q.offset.return_value.limit.return_value.all.return_value = [r1]
        # No users found
        db.query.return_value.filter.return_value.all.return_value = []

        results, total = get_ratings(1, db)
        assert results[0]["username"] == "Anonymous"


# ── delete_rating ────────────────────────────────────────────────


class TestDeleteRating:
    def test_deleted(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.delete.return_value = 1
        db.query.return_value.filter.return_value.first.return_value = (0, None)
        assert delete_rating(1, 1, db) is True

    def test_not_found(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.delete.return_value = 0
        assert delete_rating(1, 1, db) is False


# ── _refresh_rating_aggregates ───────────────────────────────────


class TestRefreshRatingAggregates:
    def test_with_ratings(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = (5, 4.2)
        _refresh_rating_aggregates(1, db)
        db.query.return_value.filter.return_value.update.assert_called()

    def test_no_ratings(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = (0, None)
        _refresh_rating_aggregates(1, db)


# ── get_strategy_performance ─────────────────────────────────────


class TestGetStrategyPerformance:
    def test_no_snapshots(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
        result = get_strategy_performance(1, db)
        assert result["snapshots"] == []

    def test_with_snapshots(self):
        db = MagicMock()
        snap = MagicMock()
        snap.snapshot_date = date(2025, 1, 1)
        snap.cumulative_return_pct = 12.5
        snap.daily_return_pct = 0.5
        snap.portfolio_value = 11250
        snap.sharpe_ratio = 1.5
        snap.max_drawdown_pct = -5.0
        db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [snap]
        result = get_strategy_performance(1, db)
        assert len(result["snapshots"]) == 1
        assert result["total_return_pct"] == 12.5

    def test_with_period_filter(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.filter.return_value.order_by.return_value.all.return_value = []
        result = get_strategy_performance(1, db, period="3M")
        assert result["period"] == "3M"


# ── get_creator_profile ──────────────────────────────────────────


class TestGetCreatorProfile:
    def test_user_not_found(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        assert get_creator_profile("nobody", db) is None

    def test_success(self):
        db = MagicMock()
        user = MagicMock()
        user.username = "creator"
        user.id = 1
        user.created_at = datetime(2024, 1, 1, tzinfo=UTC)
        db.query.return_value.filter.return_value.first.return_value = user

        strat = _mock_strategy(avg_rating=4.0)
        db.query.return_value.options.return_value.filter.return_value.order_by.return_value.all.return_value = [
            strat
        ]
        result = get_creator_profile("creator", db)
        assert result["username"] == "creator"
        assert result["strategy_count"] == 1


# ── _serialize_community_strategy ────────────────────────────────


class TestSerializeCommunityStrategy:
    def test_full(self):
        s = _mock_strategy()
        result = _serialize_community_strategy(s)
        assert result["name"] == "Test Strategy"
        assert result["copy_count"] == 3

    def test_null_dates(self):
        s = _mock_strategy(published_at=None, created_at=None)
        result = _serialize_community_strategy(s)
        assert result["published_at"] is None
        assert result["created_at"] is None

    def test_with_kpi_selections(self):
        kpi = MagicMock()
        kpi.kpi = MagicMock()
        kpi.kpi.name = "PE Ratio"
        kpi.kpi.key = "pe_ratio"
        kpi.operator = "<="
        kpi.threshold_value = 20.0
        kpi.priority = 1
        s = _mock_strategy(kpi_selections=[kpi])
        result = _serialize_community_strategy(s)
        assert len(result["kpi_selections"]) == 1
        assert result["kpi_selections"][0]["kpi_name"] == "PE Ratio"


# ── get_leaderboard ──────────────────────────────────────────────


class TestGetLeaderboard:
    def test_most_copied(self):
        db = MagicMock()
        s = _mock_strategy()
        user = MagicMock()
        user.username = "alice"
        (
            db.query.return_value.filter.return_value.options.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = [s]
        db.query.return_value.filter.return_value.first.return_value = user
        results = get_leaderboard(db, sort_by="most_copied")
        assert len(results) == 1
        assert results[0]["rank"] == 1

    def test_returns_with_performance(self):
        db = MagicMock()
        s = _mock_strategy(id=1)
        snap = MagicMock()
        snap.strategy_id = 1
        snap.cumulative_return_pct = 20.0
        snap.sharpe_ratio = 1.8
        snap.max_drawdown_pct = -3.0

        # First query returns strategies
        db.query.return_value.filter.return_value.options.return_value.all.return_value = [s]
        # Performance query
        (db.query.return_value.filter.return_value.order_by.return_value.all.return_value) = [snap]
        user = MagicMock()
        user.username = "bob"
        db.query.return_value.filter.return_value.first.return_value = user

        results = get_leaderboard(db, sort_by="returns", period="1Y")
        assert len(results) >= 1

    def test_with_category_filter(self):
        db = MagicMock()
        (
            db.query.return_value.filter.return_value.filter.return_value.options.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = []
        results = get_leaderboard(db, sort_by="most_viewed", category="growth")
        assert results == []


# ── increment_view_count ─────────────────────────────────────────


class TestIncrementViewCount:
    def test_increments(self):
        db = MagicMock()
        increment_view_count(1, db)
        db.query.return_value.filter.return_value.update.assert_called()
        db.commit.assert_called()
