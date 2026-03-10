"""Tests for src/api/routes/custom_strategies.py — helpers and schemas.

Covers: _slugify, _serialize_kpi, _serialize_selection, _serialize_strategy,
KPISelectionIn, CustomStrategyCreate, CustomStrategyUpdate schemas.
"""

from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from src.api.routes.custom_strategies import (
    CustomStrategyCreate,
    CustomStrategyUpdate,
    KPISelectionIn,
    _serialize_kpi,
    _serialize_selection,
    _serialize_strategy,
    _slugify,
)

# ============================================================================
# _slugify
# ============================================================================


class TestSlugify:
    def test_simple(self):
        assert _slugify("Hello World") == "hello-world"

    def test_special_chars(self):
        assert _slugify("My Strategy! #1") == "my-strategy-1"

    def test_multiple_spaces(self):
        assert _slugify("  multiple   spaces  ") == "multiple-spaces"

    def test_already_slug(self):
        assert _slugify("already-a-slug") == "already-a-slug"

    def test_unicode(self):
        result = _slugify("Café Latté")
        assert "caf" in result

    def test_empty_after_strip(self):
        assert _slugify("!!!") == ""

    def test_numbers(self):
        assert _slugify("Strategy 2026") == "strategy-2026"


# ============================================================================
# _serialize_kpi
# ============================================================================


class TestSerializeKPI:
    def test_basic(self):
        kpi = MagicMock()
        kpi.id = 1
        kpi.name = "P/E Ratio"
        kpi.key = "pe_ratio"
        kpi.category = MagicMock()
        kpi.category.value = "valuation"
        kpi.description = "Price to earnings"
        kpi.unit = "ratio"
        kpi.default_operator = "<"
        kpi.default_threshold = 20.0
        kpi.min_value = 0.0
        kpi.max_value = 200.0
        kpi.data_source = "fmp"

        result = _serialize_kpi(kpi)
        assert result["id"] == 1
        assert result["name"] == "P/E Ratio"
        assert result["key"] == "pe_ratio"
        assert result["category"] == "valuation"
        assert result["unit"] == "ratio"
        assert result["data_source"] == "fmp"


# ============================================================================
# _serialize_selection
# ============================================================================


class TestSerializeSelection:
    def test_with_kpi(self):
        sel = MagicMock()
        sel.id = 10
        sel.kpi_id = 1
        sel.kpi.name = "P/E Ratio"
        sel.kpi.key = "pe_ratio"
        sel.kpi.category = MagicMock()
        sel.kpi.category.value = "valuation"
        sel.kpi.unit = "ratio"
        sel.operator = "<"
        sel.threshold_value = 20.0
        sel.threshold_value_upper = None
        sel.priority = 1

        result = _serialize_selection(sel)
        assert result["kpi_name"] == "P/E Ratio"
        assert result["operator"] == "<"
        assert result["priority"] == 1

    def test_without_kpi(self):
        sel = MagicMock()
        sel.id = 10
        sel.kpi_id = 1
        sel.kpi = None
        sel.operator = ">"
        sel.threshold_value = 5.0
        sel.threshold_value_upper = None
        sel.priority = 2

        result = _serialize_selection(sel)
        assert result["kpi_name"] is None
        assert result["kpi_key"] is None
        assert result["kpi_category"] is None


# ============================================================================
# _serialize_strategy
# ============================================================================


class TestSerializeStrategy:
    def _make_strategy(self, with_kpis=True):
        cs = MagicMock()
        cs.id = 1
        cs.user_id = 42
        cs.name = "My Strategy"
        cs.slug = "my-strategy"
        cs.description = "Test"
        cs.risk_level = 5
        cs.time_horizon = "medium"
        cs.investment_category = "growth"
        cs.is_published = True
        cs.is_approved = True
        cs.used_count = 10
        cs.created_at = None
        cs.updated_at = None
        cs.published_at = None
        cs.copied_from_id = None
        cs.view_count = 100
        cs.copy_count = 5
        cs.avg_rating = 4.2
        cs.rating_count = 8
        if with_kpis:
            sel = MagicMock()
            sel.id = 1
            sel.kpi_id = 1
            sel.kpi.name = "PE"
            sel.kpi.key = "pe"
            sel.kpi.category = MagicMock()
            sel.kpi.category.value = "valuation"
            sel.kpi.unit = "ratio"
            sel.operator = "<"
            sel.threshold_value = 20
            sel.threshold_value_upper = None
            sel.priority = 1
            cs.kpi_selections = [sel]
        else:
            cs.kpi_selections = None
        return cs

    def test_with_kpis(self):
        cs = self._make_strategy(with_kpis=True)
        result = _serialize_strategy(cs)
        assert result["id"] == 1
        assert result["name"] == "My Strategy"
        assert "kpi_selections" in result
        assert len(result["kpi_selections"]) == 1

    def test_without_kpis(self):
        cs = self._make_strategy(with_kpis=False)
        result = _serialize_strategy(cs)
        assert "kpi_selections" not in result

    def test_include_kpis_false(self):
        cs = self._make_strategy(with_kpis=True)
        result = _serialize_strategy(cs, include_kpis=False)
        assert "kpi_selections" not in result

    def test_view_count_zero_when_none(self):
        cs = self._make_strategy()
        cs.view_count = None
        result = _serialize_strategy(cs)
        assert result["view_count"] == 0


# ============================================================================
# Schemas
# ============================================================================


class TestKPISelectionIn:
    def test_valid(self):
        sel = KPISelectionIn(kpi_id=1, operator=">", threshold_value=10.0, priority=1)
        assert sel.operator == ">"
        assert sel.priority == 1

    def test_between_operator(self):
        sel = KPISelectionIn(
            kpi_id=1,
            operator="between",
            threshold_value=5.0,
            threshold_value_upper=20.0,
            priority=2,
        )
        assert sel.threshold_value_upper == 20.0

    def test_invalid_operator(self):
        with pytest.raises(ValidationError):
            KPISelectionIn(kpi_id=1, operator="!=", threshold_value=10.0, priority=1)

    def test_priority_too_high(self):
        with pytest.raises(ValidationError):
            KPISelectionIn(kpi_id=1, operator=">", threshold_value=10.0, priority=5)


class TestCustomStrategyCreate:
    def test_valid(self):
        cs = CustomStrategyCreate(
            name="Test",
            risk_level=5,
            time_horizon="medium",
            investment_category="growth",
            kpi_selections=[
                KPISelectionIn(kpi_id=1, operator=">", threshold_value=10.0, priority=1)
            ],
        )
        assert cs.name == "Test"
        assert cs.is_published is False

    def test_empty_name_fails(self):
        with pytest.raises(ValidationError):
            CustomStrategyCreate(
                name="",
                risk_level=5,
                time_horizon="medium",
                investment_category="growth",
                kpi_selections=[
                    KPISelectionIn(kpi_id=1, operator=">", threshold_value=10.0, priority=1)
                ],
            )

    def test_invalid_time_horizon(self):
        with pytest.raises(ValidationError):
            CustomStrategyCreate(
                name="Test",
                risk_level=5,
                time_horizon="very_long",
                investment_category="growth",
                kpi_selections=[
                    KPISelectionIn(kpi_id=1, operator=">", threshold_value=10.0, priority=1)
                ],
            )


class TestCustomStrategyUpdate:
    def test_all_none(self):
        u = CustomStrategyUpdate()
        assert u.name is None
        assert u.kpi_selections is None

    def test_partial(self):
        u = CustomStrategyUpdate(name="New Name", risk_level=8)
        assert u.name == "New Name"
        assert u.risk_level == 8
