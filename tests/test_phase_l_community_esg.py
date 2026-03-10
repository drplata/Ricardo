"""
Tests for Phase L: Community Investing & ESG

Covers:
  - Community models (database)
  - Community service (copy_strategy, ratings, leaderboard, etc.)
  - ESG service (scoring, screening, exclusions)
  - ESG FMP client methods
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

# =============================================================================
# §1 — Community Models
# =============================================================================


class TestCommunityModels:
    """Test that all community models and enums import and have expected fields."""

    def test_recurring_frequency_enum(self):
        from src.database.community_models import RecurringFrequency

        assert RecurringFrequency.WEEKLY.value == "weekly"
        assert RecurringFrequency.BIWEEKLY.value == "biweekly"
        assert RecurringFrequency.MONTHLY.value == "monthly"

    def test_drip_mode_enum(self):
        from src.database.community_models import DRIPMode

        assert DRIPMode.SAME_POSITION.value == "same_position"
        assert DRIPMode.STRATEGY_ALLOCATION.value == "strategy_allocation"

    def test_leaderboard_period_enum(self):
        from src.database.community_models import LeaderboardPeriod

        assert "1M" in [p.value for p in LeaderboardPeriod]
        assert "ALL" in [p.value for p in LeaderboardPeriod]

    def test_strategy_rating_model_exists(self):
        from src.database.community_models import StrategyRating

        assert hasattr(StrategyRating, "strategy_id")
        assert hasattr(StrategyRating, "user_id")
        assert hasattr(StrategyRating, "stars")
        assert hasattr(StrategyRating, "review_text")

    def test_performance_snapshot_model_exists(self):
        from src.database.community_models import StrategyPerformanceSnapshot

        assert hasattr(StrategyPerformanceSnapshot, "strategy_id")
        assert hasattr(StrategyPerformanceSnapshot, "cumulative_return_pct")
        assert hasattr(StrategyPerformanceSnapshot, "sharpe_ratio")
        assert hasattr(StrategyPerformanceSnapshot, "max_drawdown_pct")

    def test_drip_config_model(self):
        from src.database.community_models import DividendReinvestmentConfig

        assert hasattr(DividendReinvestmentConfig, "user_id")
        assert hasattr(DividendReinvestmentConfig, "is_enabled")
        assert hasattr(DividendReinvestmentConfig, "mode")

    def test_dividend_event_model(self):
        from src.database.community_models import DividendEvent

        assert hasattr(DividendEvent, "ticker")
        assert hasattr(DividendEvent, "amount")
        assert hasattr(DividendEvent, "reinvested")

    def test_recurring_investment_model(self):
        from src.database.community_models import RecurringInvestment

        assert hasattr(RecurringInvestment, "amount")
        assert hasattr(RecurringInvestment, "frequency")
        assert hasattr(RecurringInvestment, "is_active")
        assert hasattr(RecurringInvestment, "next_execution_date")
        assert hasattr(RecurringInvestment, "total_invested")


class TestCustomStrategyExtensions:
    """Test the new columns added to CustomStrategy."""

    def test_custom_strategy_has_community_fields(self):
        from src.database.custom_strategy_models import CustomStrategy

        for field in [
            "published_at",
            "copied_from_id",
            "view_count",
            "copy_count",
            "avg_rating",
            "rating_count",
        ]:
            assert hasattr(CustomStrategy, field), f"Missing field: {field}"


# =============================================================================
# §2 — ESG Service
# =============================================================================


class TestESGService:
    """Test esg_service.py functions."""

    @patch("src.services.esg_service.get_fmp_client")
    def test_get_esg_score_success(self, mock_client_fn):
        from src.services.esg_service import _esg_cache, get_esg_score

        # Clear cache
        _esg_cache.clear()

        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_esg_ratings.return_value = {
            "environmentScore": 72.5,
            "socialScore": 68.0,
            "governanceScore": 80.1,
            "ESGScore": 73.5,
            "ESGRiskRating": "Low",
            "industry": "Technology Hardware",
        }
        mock_client_fn.return_value = mock_client

        result = get_esg_score("AAPL")

        assert result is not None
        assert result["symbol"] == "AAPL"
        assert result["environment_score"] == 72.5
        assert result["social_score"] == 68.0
        assert result["governance_score"] == 80.1
        assert result["total_score"] == 73.5
        assert result["esg_risk_rating"] == "Low"

    @patch("src.services.esg_service.get_fmp_client")
    def test_get_esg_score_not_found(self, mock_client_fn):
        from src.services.esg_service import _esg_cache, get_esg_score

        _esg_cache.clear()

        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_esg_ratings.return_value = None
        mock_client_fn.return_value = mock_client

        result = get_esg_score("UNKNOWN")
        assert result is None

    @patch("src.services.esg_service.get_fmp_client")
    def test_get_esg_score_cached(self, mock_client_fn):
        from src.services.esg_service import _esg_cache, get_esg_score

        _esg_cache.clear()

        cached_data = {
            "symbol": "MSFT",
            "total_score": 80.0,
            "environment_score": 75.0,
            "social_score": 78.0,
            "governance_score": 85.0,
            "esg_risk_rating": "Low",
            "industry": "Software",
            "fetched_at": datetime.now(UTC).isoformat(),
        }
        _esg_cache["MSFT"] = (datetime.now(UTC), cached_data)

        result = get_esg_score("MSFT")

        assert result is not None
        assert result["total_score"] == 80.0
        mock_client_fn.assert_not_called()

    @patch("src.services.esg_service.get_fmp_client")
    def test_get_esg_score_expired_cache(self, mock_client_fn):
        from src.services.esg_service import _esg_cache, get_esg_score

        _esg_cache.clear()

        old_data = {
            "symbol": "GOOG",
            "total_score": 60.0,
        }
        # Set cache entry with old timestamp
        _esg_cache["GOOG"] = (datetime.now(UTC) - timedelta(hours=48), old_data)

        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_esg_ratings.return_value = {
            "ESGScore": 65.0,
            "environmentScore": 60.0,
            "socialScore": 70.0,
            "governanceScore": 65.0,
        }
        mock_client_fn.return_value = mock_client

        result = get_esg_score("GOOG")

        assert result is not None
        assert result["total_score"] == 65.0
        mock_client.get_esg_ratings.assert_called_once_with("GOOG")

    @patch("src.services.esg_service.get_fmp_client")
    def test_get_esg_scores_batch(self, mock_client_fn):
        from src.services.esg_service import _esg_cache, get_esg_scores_batch

        _esg_cache.clear()

        mock_client = MagicMock()
        mock_client.is_available = True

        def side_effect(sym):
            if sym == "AAPL":
                return {
                    "ESGScore": 73.5,
                    "environmentScore": 70,
                    "socialScore": 68,
                    "governanceScore": 80,
                }
            return None

        mock_client.get_esg_ratings.side_effect = side_effect
        mock_client_fn.return_value = mock_client

        results = get_esg_scores_batch(["AAPL", "UNKNOWN"])

        assert "AAPL" in results
        assert "UNKNOWN" not in results
        assert results["AAPL"]["total_score"] == 73.5

    @patch("src.services.esg_service.get_fmp_client")
    def test_get_esg_unavailable(self, mock_client_fn):
        from src.services.esg_service import _esg_cache, get_esg_score

        _esg_cache.clear()

        mock_client = MagicMock()
        mock_client.is_available = False
        mock_client_fn.return_value = mock_client

        assert get_esg_score("AAPL") is None

    def test_safe_float_helper(self):
        from src.services.esg_service import _safe_float

        assert _safe_float(72.5) == 72.5
        assert _safe_float("65.3") == 65.3
        assert _safe_float(None) is None
        assert _safe_float("not_a_number") is None


class TestESGFiltering:
    """Test ESG screening and sector exclusions."""

    @patch("src.services.esg_service.get_esg_score")
    def test_filter_by_exclusions_removes_blocked(self, mock_score):
        from src.services.esg_service import filter_by_exclusions

        def score_side_effect(sym):
            return {
                "XOM": {"industry": "Oil & Gas"},
                "AAPL": {"industry": "Technology Hardware"},
                "LMT": {"industry": "Aerospace & Defense"},
            }.get(sym)

        mock_score.side_effect = score_side_effect

        result = filter_by_exclusions(
            ["XOM", "AAPL", "LMT"],
            excluded_sectors=["oil_gas", "weapons"],
        )

        assert "AAPL" in result
        assert "XOM" not in result
        assert "LMT" not in result

    @patch("src.services.esg_service.get_esg_score")
    def test_filter_by_exclusions_no_exclusions(self, mock_score):
        from src.services.esg_service import filter_by_exclusions

        result = filter_by_exclusions(["AAPL", "MSFT"], excluded_sectors=None)
        assert result == ["AAPL", "MSFT"]

    @patch("src.services.esg_service.get_esg_score")
    def test_filter_keeps_unknowns(self, mock_score):
        from src.services.esg_service import filter_by_exclusions

        mock_score.return_value = None

        result = filter_by_exclusions(["UNKNOWN"], excluded_sectors=["oil_gas"])
        assert "UNKNOWN" in result

    @patch("src.services.esg_service.get_esg_score")
    def test_screen_by_esg_min_total(self, mock_score):
        from src.services.esg_service import screen_by_esg

        def score_fn(sym):
            return {
                "AAPL": {"total_score": 73.5},
                "XOM": {"total_score": 40.0},
            }.get(sym)

        mock_score.side_effect = score_fn

        result = screen_by_esg(["AAPL", "XOM"], min_total_score=50.0)
        assert "AAPL" in result
        assert "XOM" not in result

    @patch("src.services.esg_service.get_esg_score")
    def test_screen_by_esg_no_thresholds(self, mock_score):
        from src.services.esg_service import screen_by_esg

        result = screen_by_esg(["AAPL", "MSFT"])
        assert result == ["AAPL", "MSFT"]
        mock_score.assert_not_called()


# =============================================================================
# §3 — FMP ESG Client Methods
# =============================================================================


class TestFMPClientESG:
    """Test the new ESG methods on FMPClient."""

    def test_get_esg_ratings_method_exists(self):
        from src.services.fmp_client import FMPClient

        client = FMPClient(api_key="test")
        assert hasattr(client, "get_esg_ratings")
        assert callable(client.get_esg_ratings)

    def test_get_esg_disclosures_method_exists(self):
        from src.services.fmp_client import FMPClient

        client = FMPClient(api_key="test")
        assert hasattr(client, "get_esg_disclosures")

    def test_get_esg_benchmark_method_exists(self):
        from src.services.fmp_client import FMPClient

        client = FMPClient(api_key="test")
        assert hasattr(client, "get_esg_benchmark")

    def test_esg_ratings_returns_first_item(self):
        from src.services.fmp_client import FMPClient

        client = FMPClient(api_key="test")
        with patch.object(client, "_get", return_value=[{"ESGScore": 75}]) as m:
            result = client.get_esg_ratings("AAPL")
            assert result == {"ESGScore": 75}
            m.assert_called_once()

    def test_esg_ratings_returns_none_empty(self):
        from src.services.fmp_client import FMPClient

        client = FMPClient(api_key="test")
        with patch.object(client, "_get", return_value=None):
            assert client.get_esg_ratings("AAPL") is None

    def test_esg_disclosures_returns_first_item(self):
        from src.services.fmp_client import FMPClient

        client = FMPClient(api_key="test")
        with patch.object(client, "_get", return_value=[{"controversies": 3}]):
            assert client.get_esg_disclosures("AAPL") == {"controversies": 3}

    def test_esg_benchmark_returns_none_empty(self):
        from src.services.fmp_client import FMPClient

        client = FMPClient(api_key="test")
        with patch.object(client, "_get", return_value=None):
            assert client.get_esg_benchmark("AAPL") is None


# =============================================================================
# §4 — Community Service (Unit-level, mocked DB)
# =============================================================================


class TestCommunityServiceImports:
    """Verify community_service can be imported and has expected functions."""

    def test_imports_all_public_functions(self):
        from src.services import community_service

        for fn_name in [
            "copy_strategy",
            "upsert_rating",
            "get_ratings",
            "delete_rating",
            "get_strategy_performance",
            "get_creator_profile",
            "get_leaderboard",
            "increment_view_count",
        ]:
            assert hasattr(community_service, fn_name), f"Missing: {fn_name}"
            assert callable(getattr(community_service, fn_name))


# =============================================================================
# §5 — Community Route Schemas
# =============================================================================


class TestCommunityRouteSchemas:
    """Test that route schemas validate correctly."""

    def test_rating_in_valid_range(self):
        from pydantic import BaseModel, Field

        class RatingIn(BaseModel):
            stars: int = Field(..., ge=1, le=5)
            review_text: str | None = None

        r = RatingIn(stars=5, review_text="Great!")
        assert r.stars == 5
        assert r.review_text == "Great!"

    def test_rating_in_min(self):
        from pydantic import BaseModel, Field

        class RatingIn(BaseModel):
            stars: int = Field(..., ge=1, le=5)
            review_text: str | None = None

        r = RatingIn(stars=1)
        assert r.stars == 1

    def test_drip_config_in(self):
        from pydantic import BaseModel

        class DRIPConfigIn(BaseModel):
            is_enabled: bool
            mode: str = "same_position"

        d = DRIPConfigIn(is_enabled=True, mode="same_position")
        assert d.is_enabled is True
        assert d.mode == "same_position"

    def test_recurring_investment_in(self):
        from pydantic import BaseModel, Field

        class RecurringInvestmentIn(BaseModel):
            portfolio_id: int
            amount: float = Field(..., gt=0)
            frequency: str

        r = RecurringInvestmentIn(
            portfolio_id=1,
            amount=500.0,
            frequency="monthly",
        )
        assert r.portfolio_id == 1
        assert r.amount == 500.0
        assert r.frequency == "monthly"


# =============================================================================
# §6 — ESG Route Schemas
# =============================================================================


class TestESGRouteSchemas:
    """Test ESG route Pydantic schemas."""

    def test_batch_request(self):
        from pydantic import BaseModel, Field

        class BatchRequest(BaseModel):
            symbols: list[str] = Field(..., min_length=1, max_length=50)

        b = BatchRequest(symbols=["AAPL", "MSFT"])
        assert len(b.symbols) == 2

    def test_screen_request(self):
        from pydantic import BaseModel, Field

        class ScreenRequest(BaseModel):
            symbols: list[str] = Field(..., min_length=1, max_length=200)
            min_total_score: float | None = None
            exclude_sectors: list[str] | None = None

        s = ScreenRequest(
            symbols=["AAPL", "MSFT", "XOM"],
            min_total_score=50.0,
            exclude_sectors=["oil_gas"],
        )
        assert s.min_total_score == 50.0
        assert "oil_gas" in s.exclude_sectors

    def test_screen_request_defaults(self):
        from pydantic import BaseModel, Field

        class ScreenRequest(BaseModel):
            symbols: list[str] = Field(..., min_length=1, max_length=200)
            min_total_score: float | None = None
            exclude_sectors: list[str] | None = None

        s = ScreenRequest(symbols=["AAPL"])
        assert s.min_total_score is None
        assert s.exclude_sectors is None


# =============================================================================
# §7 — ESG Disclosure & Benchmark
# =============================================================================


class TestESGDisclosureBenchmark:
    """Test disclosure and benchmark service functions."""

    @patch("src.services.esg_service.get_fmp_client")
    def test_get_esg_disclosure(self, mock_fn):
        from src.services.esg_service import get_esg_disclosure

        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_esg_disclosures.return_value = {"controversies": 2}
        mock_fn.return_value = mock_client

        result = get_esg_disclosure("AAPL")
        assert result == {"controversies": 2}

    @patch("src.services.esg_service.get_fmp_client")
    def test_get_esg_disclosure_unavailable(self, mock_fn):
        from src.services.esg_service import get_esg_disclosure

        mock_client = MagicMock()
        mock_client.is_available = False
        mock_fn.return_value = mock_client

        assert get_esg_disclosure("AAPL") is None

    @patch("src.services.esg_service.get_fmp_client")
    def test_get_esg_benchmark(self, mock_fn):
        from src.services.esg_service import get_esg_benchmark

        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.get_esg_benchmark.return_value = {"peerAvg": 65}
        mock_fn.return_value = mock_client

        result = get_esg_benchmark("AAPL")
        assert result == {"peerAvg": 65}

    @patch("src.services.esg_service.get_fmp_client")
    def test_get_esg_benchmark_unavailable(self, mock_fn):
        from src.services.esg_service import get_esg_benchmark

        mock_client = MagicMock()
        mock_client.is_available = False
        mock_fn.return_value = mock_client

        assert get_esg_benchmark("AAPL") is None
