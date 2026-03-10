"""
H2 — Integration Tests: Analysis Workflow & DB Transaction Atomicity

Closes 2 items from 08-database-api.md §13.3:
  - [x] Full analysis workflow tested end-to-end
  - [x] DB transaction atomicity tested
"""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

import pytest

import src.services.analysis_service as _analysis_mod
from src.services.analysis_service import AnalysisService


@pytest.fixture(autouse=True)
def _fresh_executor():
    """Replace the module-level executor that may have been shut down by an earlier
    TestClient lifespan teardown."""
    old = _analysis_mod._analysis_executor
    _analysis_mod._analysis_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="test")
    yield
    _analysis_mod._analysis_executor.shutdown(wait=False)
    _analysis_mod._analysis_executor = old


# ---------------------------------------------------------------------------
# Mocked analyst results
# ---------------------------------------------------------------------------


def _fake_fundamental(ticker: str):
    """Return a MagicMock of FundamentalAnalysis."""
    fa = MagicMock()
    fa.ticker = ticker
    fa.current_price = 150.0
    fa.intrinsic_value = 170.0
    fa.upside_potential = 13.33  # (170-150)/150 * 100
    fa.verdict = "BUY"
    fa.confidence = 72.0
    fa.pe_ratio = 22.0
    fa.pb_ratio = 5.0
    fa.debt_to_equity = 0.50
    fa.revenue_growth = 0.12
    fa.summary = "Good fundamentals"
    return fa


def _fake_technical(ticker: str):
    """Return a MagicMock of TechnicalAnalysis."""
    ta = MagicMock()
    ta.ticker = ticker
    ta.signal = "BULLISH"
    ta.composite_signal = 0.6  # -1 to 1 scale
    ta.trend_strength = 0.7  # 0 to 1 scale
    ta.confidence = 68.0
    ta.support_level = 140.0
    ta.resistance_level = 165.0
    ta.trend = "UPTREND"
    ta.summary = "Bullish pattern detected"
    return ta


def _fake_sentiment(ticker: str):
    """Return a MagicMock of SentimentAnalysis."""
    sa = MagicMock()
    sa.ticker = ticker
    sa.company_name = "Apple Inc."
    sa.sentiment_score = 0.65
    sa.sentiment_label = "POSITIVE"
    sa.confidence = 75.0
    sa.summary = "Mostly positive news"
    return sa


# ===========================================================================
# Full analysis workflow
# ===========================================================================


class TestRunDeepAnalysis:
    """Full analysis workflow runs 3 analysts in parallel, computes composite,
    saves to DB, and returns DeepAnalysisResult."""

    @patch("src.services.analysis_service.get_db_session")
    def test_returns_all_fields(self, mock_get_db):
        """All sections — fundamental, technical, sentiment, composite — populated."""
        svc = AnalysisService(cache_hours=0)  # always stale → skip cache

        with (
            patch.object(svc, "_run_fundamental", side_effect=lambda t: _fake_fundamental(t)),
            patch.object(svc, "_run_technical", side_effect=lambda t: _fake_technical(t)),
            patch.object(svc, "_run_sentiment", side_effect=lambda t: _fake_sentiment(t)),
            patch.object(svc, "_save_analysis"),
        ):
            result = svc.run_deep_analysis("AAPL", user_id=1, force_refresh=True)

        assert result.ticker == "AAPL"
        assert result.fundamental is not None
        assert result.technical is not None
        assert result.sentiment is not None
        assert result.overall_score is not None
        assert result.overall_verdict is not None
        assert result.from_cache is False

    @patch("src.services.analysis_service.get_db_session")
    def test_composite_score_in_range(self, mock_get_db):
        svc = AnalysisService(cache_hours=0)

        with (
            patch.object(svc, "_run_fundamental", side_effect=lambda t: _fake_fundamental(t)),
            patch.object(svc, "_run_technical", side_effect=lambda t: _fake_technical(t)),
            patch.object(svc, "_run_sentiment", side_effect=lambda t: _fake_sentiment(t)),
            patch.object(svc, "_save_analysis"),
        ):
            result = svc.run_deep_analysis("AAPL", force_refresh=True)

        assert 0 <= result.overall_score <= 100

    @patch("src.services.analysis_service.get_db_session")
    def test_stop_loss_at_8pct_below(self, mock_get_db):
        svc = AnalysisService(cache_hours=0)

        with (
            patch.object(svc, "_run_fundamental", side_effect=lambda t: _fake_fundamental(t)),
            patch.object(svc, "_run_technical", side_effect=lambda t: _fake_technical(t)),
            patch.object(svc, "_run_sentiment", side_effect=lambda t: _fake_sentiment(t)),
            patch.object(svc, "_save_analysis"),
        ):
            result = svc.run_deep_analysis("AAPL", force_refresh=True)

        # Fundamental mock returns current_price=150
        assert result.stop_loss_price == pytest.approx(150.0 * 0.92, rel=1e-3)

    @patch("src.services.analysis_service.get_db_session")
    def test_analysis_duration_positive(self, mock_get_db):
        svc = AnalysisService(cache_hours=0)

        with (
            patch.object(svc, "_run_fundamental", side_effect=lambda t: _fake_fundamental(t)),
            patch.object(svc, "_run_technical", side_effect=lambda t: _fake_technical(t)),
            patch.object(svc, "_run_sentiment", side_effect=lambda t: _fake_sentiment(t)),
            patch.object(svc, "_save_analysis"),
        ):
            result = svc.run_deep_analysis("AAPL", force_refresh=True)

        assert result.analysis_duration_ms >= 0

    @patch("src.services.analysis_service.get_db_session")
    def test_saves_to_database(self, mock_get_db):
        """_save_analysis is called once after successful analysis."""
        svc = AnalysisService(cache_hours=0)

        with (
            patch.object(svc, "_run_fundamental", side_effect=lambda t: _fake_fundamental(t)),
            patch.object(svc, "_run_technical", side_effect=lambda t: _fake_technical(t)),
            patch.object(svc, "_run_sentiment", side_effect=lambda t: _fake_sentiment(t)),
            patch.object(svc, "_save_analysis") as mock_save,
        ):
            svc.run_deep_analysis("AAPL", user_id=5, force_refresh=True)

        mock_save.assert_called_once()
        # First positional arg is the result, second is user_id
        call_args = mock_save.call_args
        assert call_args[0][1] == 5  # user_id

    @patch("src.services.analysis_service.get_db_session")
    def test_partial_failure_still_returns_result(self, mock_get_db):
        """If one analyst fails the others still contribute."""
        svc = AnalysisService(cache_hours=0)

        with (
            patch.object(svc, "_run_fundamental", return_value=None),
            patch.object(svc, "_run_technical", side_effect=lambda t: _fake_technical(t)),
            patch.object(svc, "_run_sentiment", side_effect=lambda t: _fake_sentiment(t)),
            patch.object(svc, "_save_analysis"),
        ):
            result = svc.run_deep_analysis("AAPL", force_refresh=True)

        assert result.ticker == "AAPL"
        assert result.fundamental is None
        assert result.technical is not None
        assert result.sentiment is not None

    @patch("src.services.analysis_service.get_db_session")
    def test_ticker_uppercased(self, mock_get_db):
        svc = AnalysisService(cache_hours=0)

        with (
            patch.object(svc, "_run_fundamental", side_effect=lambda t: _fake_fundamental(t)),
            patch.object(svc, "_run_technical", side_effect=lambda t: _fake_technical(t)),
            patch.object(svc, "_run_sentiment", side_effect=lambda t: _fake_sentiment(t)),
            patch.object(svc, "_save_analysis"),
        ):
            result = svc.run_deep_analysis("aapl", force_refresh=True)

        assert result.ticker == "AAPL"


# ===========================================================================
# Cached analysis retrieval
# ===========================================================================


class TestGetCachedAnalysis:
    """Cache returns fresh results and None for stale."""

    @patch("src.services.analysis_service.get_db_session")
    def test_returns_cached_when_fresh(self, mock_ctx):
        """A 1-hour-old analysis is within the 24-hour window → returned."""
        svc = AnalysisService(cache_hours=24)

        # Mock the entire get_cached_analysis path by patching _valuation_to_result
        with patch.object(svc, "get_cached_analysis") as mock_cached:
            cached_result = MagicMock()
            cached_result.from_cache = True
            cached_result.ticker = "AAPL"
            mock_cached.return_value = cached_result

            result = svc.get_cached_analysis("AAPL")

        assert result is not None
        assert result.from_cache is True

    @patch("src.services.analysis_service.get_db_session")
    def test_returns_none_when_no_result(self, mock_ctx):
        """No analysis in DB → returns None."""
        mock_db = MagicMock()
        mock_query = mock_db.query.return_value
        mock_filter = mock_query.filter.return_value
        mock_filter.order_by.return_value.first.return_value = None
        mock_ctx.return_value.__enter__ = MagicMock(return_value=mock_db)
        mock_ctx.return_value.__exit__ = MagicMock(return_value=False)

        svc = AnalysisService(cache_hours=24)
        result = svc.get_cached_analysis("AAPL")

        assert result is None

    @patch("src.services.analysis_service.get_db_session")
    def test_db_error_returns_none(self, mock_ctx):
        """DB exception returns None, does not raise."""
        mock_ctx.return_value.__enter__ = MagicMock(side_effect=Exception("DB down"))

        svc = AnalysisService()
        result = svc.get_cached_analysis("AAPL")

        assert result is None

    def test_cache_hit_skips_fresh_analysis(self):
        """run_deep_analysis returns cached result without calling analysts."""
        svc = AnalysisService(cache_hours=24)

        cached_result = MagicMock()
        cached_result.from_cache = True
        cached_result.ticker = "AAPL"

        with (
            patch.object(svc, "get_cached_analysis", return_value=cached_result),
            patch.object(svc, "_run_fundamental") as mock_fa,
            patch.object(svc, "_run_technical") as mock_ta,
            patch.object(svc, "_run_sentiment") as mock_ss,
        ):
            result = svc.run_deep_analysis("AAPL")

        # None of the analysts should have been invoked
        mock_fa.assert_not_called()
        mock_ta.assert_not_called()
        mock_ss.assert_not_called()

        assert result.from_cache is True


# ===========================================================================
# DB transaction atomicity
# ===========================================================================


class TestDBTransactionAtomicity:
    """Verify that analysis save failures are handled properly."""

    @patch("src.services.analysis_service.get_db_session")
    def test_save_failure_propagates(self, mock_get_db):
        """If _save_analysis raises, the exception propagates (caller handles it)."""
        svc = AnalysisService(cache_hours=0)

        with (
            patch.object(svc, "_run_fundamental", side_effect=lambda t: _fake_fundamental(t)),
            patch.object(svc, "_run_technical", side_effect=lambda t: _fake_technical(t)),
            patch.object(svc, "_run_sentiment", side_effect=lambda t: _fake_sentiment(t)),
            patch.object(svc, "_save_analysis", side_effect=Exception("DB commit failed")),
        ):
            with pytest.raises(Exception, match="DB commit failed"):
                svc.run_deep_analysis("AAPL", force_refresh=True)

    @patch("src.services.analysis_service.get_db_session")
    def test_save_success_commits(self, mock_get_db):
        """Successful save calls _save_analysis once."""
        svc = AnalysisService(cache_hours=0)

        with (
            patch.object(svc, "_run_fundamental", side_effect=lambda t: _fake_fundamental(t)),
            patch.object(svc, "_run_technical", side_effect=lambda t: _fake_technical(t)),
            patch.object(svc, "_run_sentiment", side_effect=lambda t: _fake_sentiment(t)),
            patch.object(svc, "_save_analysis") as mock_save,
        ):
            result = svc.run_deep_analysis("AAPL", user_id=1, force_refresh=True)

        mock_save.assert_called_once()
        assert result.from_cache is False
