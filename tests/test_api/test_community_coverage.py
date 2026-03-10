"""Tests for src/api/routes/community.py — pure helpers and schemas.

Covers: _next_execution_date, _serialize_recurring, RatingIn, DRIPConfigIn,
RecurringInvestmentIn, RecurringInvestmentUpdate schemas.
"""

from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from src.api.routes.community import (
    DRIPConfigIn,
    RatingIn,
    RecurringInvestmentIn,
    RecurringInvestmentUpdate,
    _next_execution_date,
    _serialize_recurring,
)

# ============================================================================
# _next_execution_date
# ============================================================================


class TestNextExecutionDate:
    def test_weekly(self):
        base = date(2026, 1, 1)
        result = _next_execution_date("weekly", from_date=base)
        assert result == date(2026, 1, 8)

    def test_biweekly(self):
        base = date(2026, 1, 1)
        result = _next_execution_date("biweekly", from_date=base)
        assert result == date(2026, 1, 15)

    def test_monthly(self):
        base = date(2026, 1, 15)
        result = _next_execution_date("monthly", from_date=base)
        assert result == date(2026, 2, 15)

    def test_monthly_december_wraps(self):
        base = date(2026, 12, 15)
        result = _next_execution_date("monthly", from_date=base)
        assert result == date(2027, 1, 15)

    def test_monthly_day_31_capped(self):
        base = date(2026, 1, 31)
        result = _next_execution_date("monthly", from_date=base)
        assert result.day == 28  # Capped for safety

    def test_defaults_to_today(self):
        result = _next_execution_date("weekly")
        expected = date.today() + timedelta(weeks=1)
        assert result == expected


# ============================================================================
# _serialize_recurring
# ============================================================================


class TestSerializeRecurring:
    def test_basic(self):
        ri = MagicMock()
        ri.id = 1
        ri.portfolio_id = 10
        ri.strategy_id = 5
        ri.amount = 100.0
        ri.frequency = MagicMock()
        ri.frequency.value = "weekly"
        ri.is_active = True
        ri.next_execution_date = date(2026, 3, 1)
        ri.last_executed_at = None
        ri.total_invested = 500.0
        ri.execution_count = 5
        ri.created_at = None

        result = _serialize_recurring(ri)
        assert result["id"] == 1
        assert result["amount"] == 100.0
        assert result["frequency"] == "weekly"
        assert result["next_execution_date"] == "2026-03-01"
        assert result["last_executed_at"] is None

    def test_no_frequency_value_attr(self):
        ri = MagicMock(
            spec=[
                "id",
                "portfolio_id",
                "strategy_id",
                "amount",
                "frequency",
                "is_active",
                "next_execution_date",
                "last_executed_at",
                "total_invested",
                "execution_count",
                "created_at",
            ]
        )
        ri.id = 1
        ri.portfolio_id = 10
        ri.strategy_id = None
        ri.amount = 50.0
        ri.frequency = "monthly"  # string, not enum
        ri.is_active = True
        ri.next_execution_date = None
        ri.last_executed_at = None
        ri.total_invested = None
        ri.execution_count = None
        ri.created_at = None

        result = _serialize_recurring(ri)
        assert result["frequency"] == "monthly"
        assert result["total_invested"] == 0
        assert result["execution_count"] == 0


# ============================================================================
# Schemas
# ============================================================================


class TestRatingIn:
    def test_valid(self):
        r = RatingIn(stars=5)
        assert r.stars == 5
        assert r.review_text is None

    def test_with_review(self):
        r = RatingIn(stars=3, review_text="Good strategy")
        assert r.review_text == "Good strategy"

    def test_stars_below_1_fails(self):
        with pytest.raises(ValidationError):
            RatingIn(stars=0)

    def test_stars_above_5_fails(self):
        with pytest.raises(ValidationError):
            RatingIn(stars=6)


class TestDRIPConfigIn:
    def test_defaults(self):
        d = DRIPConfigIn()
        assert d.is_enabled is True
        assert d.mode == "same_position"

    def test_strategy_allocation(self):
        d = DRIPConfigIn(mode="strategy_allocation")
        assert d.mode == "strategy_allocation"

    def test_invalid_mode(self):
        with pytest.raises(ValidationError):
            DRIPConfigIn(mode="invalid_mode")


class TestRecurringInvestmentIn:
    def test_valid(self):
        ri = RecurringInvestmentIn(portfolio_id=1, amount=100.0, frequency="monthly")
        assert ri.portfolio_id == 1
        assert ri.start_date is None

    def test_invalid_frequency(self):
        with pytest.raises(ValidationError):
            RecurringInvestmentIn(portfolio_id=1, amount=100.0, frequency="daily")

    def test_zero_amount_fails(self):
        with pytest.raises(ValidationError):
            RecurringInvestmentIn(portfolio_id=1, amount=0, frequency="weekly")


class TestRecurringInvestmentUpdate:
    def test_all_none(self):
        u = RecurringInvestmentUpdate()
        assert u.amount is None
        assert u.frequency is None
        assert u.is_active is None

    def test_partial_update(self):
        u = RecurringInvestmentUpdate(amount=200.0, is_active=False)
        assert u.amount == 200.0
        assert u.is_active is False
