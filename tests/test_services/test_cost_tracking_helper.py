"""Tests for src/services/cost_tracking_helper — track_api_cost."""

from decimal import Decimal
from unittest.mock import MagicMock, patch

from src.services.cost_tracking_helper import track_api_cost


class TestTrackApiCost:
    """Unit tests for the track_api_cost helper."""

    def test_no_op_when_db_is_none(self):
        """Should silently return without error when db is None."""
        track_api_cost(
            db=None,
            provider="gemini",
            call_type="gemini-2.0-flash",
            tokens_in=100,
            tokens_out=50,
            estimated_cost=0.001,
        )
        # No exception means pass

    @patch("src.services.cost_tracking_helper.logger")
    def test_creates_cost_record(self, mock_logger):
        """Should create an ApiCostTracking record and flush."""
        db = MagicMock()

        track_api_cost(
            db=db,
            provider="gemini",
            call_type="gemini-2.0-flash",
            tokens_in=500,
            tokens_out=200,
            estimated_cost=0.00035,
        )

        db.add.assert_called_once()
        db.flush.assert_called_once()

        record = db.add.call_args[0][0]
        assert record.provider == "gemini"
        assert record.call_type == "gemini-2.0-flash"
        assert record.tokens_in == 500
        assert record.tokens_out == 200
        assert record.estimated_cost_usd == Decimal("0.00035")

    def test_default_calls_is_one(self):
        """Default calls count should be 1."""
        db = MagicMock()

        track_api_cost(db=db, provider="fmp", call_type="/stable/profile")

        record = db.add.call_args[0][0]
        assert record.calls == 1

    def test_custom_calls_count(self):
        """Should accept custom calls count."""
        db = MagicMock()

        track_api_cost(
            db=db,
            provider="fmp",
            call_type="/stable/historical-price-full",
            calls=5,
        )

        record = db.add.call_args[0][0]
        assert record.calls == 5

    def test_zero_tokens_stored_as_none(self):
        """Zero tokens should be stored as None (data providers have no tokens)."""
        db = MagicMock()

        track_api_cost(
            db=db,
            provider="polygon",
            call_type="/v3/reference/tickers",
            tokens_in=0,
            tokens_out=0,
        )

        record = db.add.call_args[0][0]
        assert record.tokens_in is None
        assert record.tokens_out is None

    def test_zero_cost_stored_as_none(self):
        """Zero cost should be stored as None."""
        db = MagicMock()

        track_api_cost(
            db=db,
            provider="yfinance",
            call_type="get_quote",
            estimated_cost=0.0,
        )

        record = db.add.call_args[0][0]
        assert record.estimated_cost_usd is None

    def test_exception_is_swallowed(self):
        """Exceptions in cost tracking should never propagate to caller."""
        db = MagicMock()
        db.add.side_effect = RuntimeError("DB error")

        # Should NOT raise
        track_api_cost(
            db=db,
            provider="claude",
            call_type="claude-3-haiku",
            estimated_cost=0.01,
        )

    def test_cost_precision(self):
        """Decimal precision should be preserved via string conversion."""
        db = MagicMock()

        track_api_cost(
            db=db,
            provider="grok",
            call_type="grok-2",
            estimated_cost=0.000001,
        )

        record = db.add.call_args[0][0]
        assert record.estimated_cost_usd == Decimal("0.000001")
