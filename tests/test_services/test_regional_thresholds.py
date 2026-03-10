"""
Tests for src/services/regional_thresholds.py

Covers:
- jurisdiction_to_region mapping
- merge_regional_thresholds logic
- resolve_screening_criteria end-to-end
- get_regional_benchmark helper in ratio_ranges
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.services.regional_thresholds import (
    JURISDICTION_TO_REGION,
    jurisdiction_to_region,
    merge_regional_thresholds,
    resolve_screening_criteria,
)

# ── jurisdiction_to_region ───────────────────────────────────────────────────


class TestJurisdictionToRegion:
    """Verify the jurisdiction→region mapping function."""

    @pytest.mark.parametrize(
        "jurisdiction, expected",
        [
            ("us", "us"),
            ("US", "us"),
            ("uk", "europe"),
            ("eu", "europe"),
            ("ch", "europe"),
            ("au", "asia"),
            ("sg", "asia"),
            ("hk", "asia"),
            ("ca", "us"),
            ("other", "global"),
        ],
    )
    def test_known_jurisdictions(self, jurisdiction: str, expected: str) -> None:
        assert jurisdiction_to_region(jurisdiction) == expected

    def test_none_defaults_to_us(self) -> None:
        assert jurisdiction_to_region(None) == "us"

    def test_empty_string_defaults_to_us(self) -> None:
        assert jurisdiction_to_region("") == "us"

    def test_unknown_defaults_to_us(self) -> None:
        assert jurisdiction_to_region("jp") == "us"

    def test_whitespace_trimmed(self) -> None:
        assert jurisdiction_to_region("  uk  ") == "europe"

    def test_all_9_jurisdictions_mapped(self) -> None:
        """Ensure every jurisdiction in the map resolves to a valid region."""
        valid_regions = {"us", "europe", "asia", "emerging", "global"}
        for jur, region in JURISDICTION_TO_REGION.items():
            assert region in valid_regions, f"Jurisdiction '{jur}' → '{region}' not valid"


# ── merge_regional_thresholds ────────────────────────────────────────────────


class TestMergeRegionalThresholds:
    """Verify the merge/overlay logic."""

    def _make_override(self, **kwargs) -> SimpleNamespace:
        """Create a fake StrategyRegionalThreshold."""
        defaults = {
            "pe_ratio_max": None,
            "pe_ratio_min": None,
            "pb_ratio_max": None,
            "pb_ratio_min": None,
            "dividend_yield_min": None,
            "roe_min": None,
            "debt_equity_max": None,
            "current_ratio_min": None,
            "market_cap_min": None,
            "revenue_growth_min": None,
            "operating_margin_min": None,
            "extra_criteria": None,
        }
        defaults.update(kwargs)
        return SimpleNamespace(**defaults)

    def test_none_override_returns_base_unchanged(self) -> None:
        base = {"pe_ratio": {"max": 15, "weight": 2.0}}
        result = merge_regional_thresholds(base, None)
        assert result is base  # Same reference — no copy needed

    def test_empty_base_returns_empty(self) -> None:
        override = self._make_override(pe_ratio_max=12.0)
        assert merge_regional_thresholds({}, override) == {}

    def test_max_override_applied(self) -> None:
        base = {"pe_ratio": {"max": 15, "weight": 2.0}}
        override = self._make_override(pe_ratio_max=12.0)
        result = merge_regional_thresholds(base, override)
        assert result["pe_ratio"]["max"] == 12.0
        assert result["pe_ratio"]["weight"] == 2.0  # weight preserved

    def test_min_override_applied(self) -> None:
        base = {"dividend_yield": {"min": 0.02, "weight": 1.5}}
        override = self._make_override(dividend_yield_min=0.03)
        result = merge_regional_thresholds(base, override)
        assert result["dividend_yield"]["min"] == 0.03

    def test_multiple_overrides(self) -> None:
        base = {
            "pe_ratio": {"max": 20, "weight": 2.0},
            "roe": {"min": 0.15, "weight": 1.5},
        }
        override = self._make_override(pe_ratio_max=15.0, roe_min=0.10)
        result = merge_regional_thresholds(base, override)
        assert result["pe_ratio"]["max"] == 15.0
        assert result["roe"]["min"] == 0.10

    def test_none_override_field_preserves_base(self) -> None:
        """If the override column is None, base value is kept."""
        base = {"pe_ratio": {"max": 20, "weight": 2.0}}
        override = self._make_override(pe_ratio_max=None)
        result = merge_regional_thresholds(base, override)
        assert result["pe_ratio"]["max"] == 20

    def test_non_dict_criteria_passed_through(self) -> None:
        base = {"custom_flag": True, "pe_ratio": {"max": 20}}
        override = self._make_override(pe_ratio_max=15.0)
        result = merge_regional_thresholds(base, override)
        assert result["custom_flag"] is True
        assert result["pe_ratio"]["max"] == 15.0

    def test_extra_criteria_merged(self) -> None:
        base = {"pe_ratio": {"max": 20}}
        override = self._make_override(extra_criteria={"esg_score": {"min": 70}})
        result = merge_regional_thresholds(base, override)
        assert result["esg_score"] == {"min": 70}

    def test_extra_criteria_does_not_overwrite_existing(self) -> None:
        base = {"pe_ratio": {"max": 20}}
        override = self._make_override(
            pe_ratio_max=12.0,
            extra_criteria={"pe_ratio": {"max": 999}},
        )
        result = merge_regional_thresholds(base, override)
        # The column override wins; extra_criteria pe_ratio is ignored
        assert result["pe_ratio"]["max"] == 12.0

    def test_base_not_mutated(self) -> None:
        """Ensure the original base dict is not modified."""
        base = {"pe_ratio": {"max": 20, "weight": 2.0}}
        override = self._make_override(pe_ratio_max=12.0)
        merge_regional_thresholds(base, override)
        assert base["pe_ratio"]["max"] == 20  # unchanged

    def test_debt_to_equity_mapping(self) -> None:
        """'debt_to_equity' criterion maps to 'debt_equity_max' column."""
        base = {"debt_to_equity": {"max": 2.0, "weight": 1.0}}
        override = self._make_override(debt_equity_max=1.5)
        result = merge_regional_thresholds(base, override)
        assert result["debt_to_equity"]["max"] == 1.5


# ── resolve_screening_criteria ───────────────────────────────────────────────


class TestResolveScreeningCriteria:
    """Test the end-to-end resolver."""

    def test_dict_strategy_us_returns_base(self) -> None:
        strategy = {
            "id": 1,
            "screening_criteria": {"pe_ratio": {"max": 15}},
        }
        result = resolve_screening_criteria(strategy, region="us")
        assert result == {"pe_ratio": {"max": 15}}

    def test_dict_strategy_none_region_returns_base(self) -> None:
        strategy = {
            "id": 1,
            "screening_criteria": {"pe_ratio": {"max": 15}},
        }
        result = resolve_screening_criteria(strategy, region=None)
        assert result == {"pe_ratio": {"max": 15}}

    def test_orm_strategy_with_loaded_relationship(self) -> None:
        """When the ORM relationship is loaded, no DB query should occur."""
        rt_europe = SimpleNamespace(
            region=SimpleNamespace(value="europe"),
            pe_ratio_max=12.0,
            pe_ratio_min=None,
            pb_ratio_max=None,
            pb_ratio_min=None,
            dividend_yield_min=None,
            roe_min=None,
            debt_equity_max=None,
            current_ratio_min=None,
            market_cap_min=None,
            revenue_growth_min=None,
            operating_margin_min=None,
            extra_criteria=None,
        )
        strategy = SimpleNamespace(
            id=42,
            screening_criteria={"pe_ratio": {"max": 20, "weight": 2.0}},
            regional_thresholds=[rt_europe],
        )
        result = resolve_screening_criteria(strategy, region="europe")
        assert result["pe_ratio"]["max"] == 12.0

    def test_orm_strategy_falls_back_to_db_query(self) -> None:
        """When relationship not loaded, resolver queries the DB."""
        strategy = SimpleNamespace(
            id=42,
            screening_criteria={"pe_ratio": {"max": 20}},
        )
        # No regional_thresholds attr → triggers DB query
        mock_session = MagicMock()
        mock_session.query.return_value.filter_by.return_value.first.return_value = None

        result = resolve_screening_criteria(strategy, region="europe", db_session=mock_session)
        # No override found → returns base
        assert result == {"pe_ratio": {"max": 20}}
        mock_session.query.assert_called_once()

    def test_dict_strategy_with_db_session_queries(self) -> None:
        """Dict-based strategies always fall through to DB query path."""
        fake_override = SimpleNamespace(
            pe_ratio_max=10.0,
            pe_ratio_min=None,
            pb_ratio_max=None,
            pb_ratio_min=None,
            dividend_yield_min=None,
            roe_min=None,
            debt_equity_max=None,
            current_ratio_min=None,
            market_cap_min=None,
            revenue_growth_min=None,
            operating_margin_min=None,
            extra_criteria=None,
        )
        strategy = {
            "id": 7,
            "screening_criteria": {"pe_ratio": {"max": 25, "weight": 1.0}},
        }
        mock_session = MagicMock()
        mock_session.query.return_value.filter_by.return_value.first.return_value = fake_override

        result = resolve_screening_criteria(strategy, region="asia", db_session=mock_session)
        assert result["pe_ratio"]["max"] == 10.0

    def test_missing_screening_criteria_returns_empty(self) -> None:
        strategy = {"id": 1, "screening_criteria": None}
        result = resolve_screening_criteria(strategy, region="europe")
        assert result == {}

    def test_db_query_exception_handled_gracefully(self) -> None:
        """If DB query fails, base criteria are returned."""
        strategy = {"id": 1, "screening_criteria": {"pe_ratio": {"max": 20}}}
        mock_session = MagicMock()
        mock_session.query.side_effect = Exception("DB down")

        result = resolve_screening_criteria(strategy, region="europe", db_session=mock_session)
        assert result == {"pe_ratio": {"max": 20}}


# ── get_regional_benchmark (in ratio_ranges.py) ─────────────────────────────


class TestGetRegionalBenchmark:
    """Test the ratio_ranges helper function."""

    def test_known_ratio_and_region(self) -> None:
        from data.ratio_ranges import get_regional_benchmark

        result = get_regional_benchmark("pe_ratio", "europe")
        assert result is not None
        assert "low" in result
        assert "typical" in result
        assert "high" in result
        assert result["low"] < result["typical"] < result["high"]

    def test_unknown_ratio_returns_none(self) -> None:
        from data.ratio_ranges import get_regional_benchmark

        assert get_regional_benchmark("nonexistent_ratio", "us") is None

    def test_unknown_region_returns_none(self) -> None:
        from data.ratio_ranges import get_regional_benchmark

        assert get_regional_benchmark("pe_ratio", "antarctica") is None

    def test_all_regions_have_consistent_keys(self) -> None:
        from data.ratio_ranges import REGIONAL_RATIO_BENCHMARKS

        for ratio, regions in REGIONAL_RATIO_BENCHMARKS.items():
            for region, bench in regions.items():
                assert set(bench.keys()) == {"low", "typical", "high"}, (
                    f"{ratio}/{region} missing keys"
                )
                assert bench["low"] < bench["typical"] < bench["high"], (
                    f"{ratio}/{region} not ordered: {bench}"
                )
