"""Tests for src/api/routes/news.py — schemas.

Covers: AlertCreateIn, CompareIn Pydantic schemas.
"""

import pytest
from pydantic import ValidationError

from src.api.routes.news import AlertCreateIn, CompareIn

# ============================================================================
# AlertCreateIn
# ============================================================================


class TestAlertCreateIn:
    def test_defaults(self):
        a = AlertCreateIn(ticker="AAPL")
        assert a.ticker == "AAPL"
        assert a.alert_type == "strong_signal"

    def test_divergence_type(self):
        a = AlertCreateIn(ticker="MSFT", alert_type="divergence")
        assert a.alert_type == "divergence"

    def test_any_signal_type(self):
        a = AlertCreateIn(ticker="GOOG", alert_type="any_signal")
        assert a.alert_type == "any_signal"

    def test_invalid_type_fails(self):
        with pytest.raises(ValidationError):
            AlertCreateIn(ticker="AAPL", alert_type="invalid_type")

    def test_empty_ticker_fails(self):
        with pytest.raises(ValidationError):
            AlertCreateIn(ticker="")

    def test_long_ticker_fails(self):
        with pytest.raises(ValidationError):
            AlertCreateIn(ticker="A" * 11)


# ============================================================================
# CompareIn
# ============================================================================


class TestCompareIn:
    def test_valid_positive(self):
        c = CompareIn(sentiment_score=0.8)
        assert c.sentiment_score == 0.8

    def test_valid_negative(self):
        c = CompareIn(sentiment_score=-0.5)
        assert c.sentiment_score == -0.5

    def test_boundary_max(self):
        c = CompareIn(sentiment_score=1.0)
        assert c.sentiment_score == 1.0

    def test_boundary_min(self):
        c = CompareIn(sentiment_score=-1.0)
        assert c.sentiment_score == -1.0

    def test_above_max_fails(self):
        with pytest.raises(ValidationError):
            CompareIn(sentiment_score=1.1)

    def test_below_min_fails(self):
        with pytest.raises(ValidationError):
            CompareIn(sentiment_score=-1.1)

    def test_zero(self):
        c = CompareIn(sentiment_score=0.0)
        assert c.sentiment_score == 0.0
