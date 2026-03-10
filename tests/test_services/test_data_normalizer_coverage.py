"""
Coverage tests for src/services/data_normalizer.py — static helpers + normalize logic.

Focuses on _apply_transform, _coerce_type, normalize, normalize_multi,
get_provider_priority, get_canonical_fields, get_provider_endpoints,
and the get_data_normalizer singleton.
"""


# ---------------------------------------------------------------------------
# Import DataNormalizer carefully (avoid DB imports)
# ---------------------------------------------------------------------------

import os
import sys
from unittest.mock import MagicMock, patch

# Patch heavy DB imports
_fake_conn = MagicMock()
_fake_models = MagicMock()

import importlib.util

with patch.dict(
    "sys.modules",
    {
        "src.database.connection": _fake_conn,
        "src.database.data_provider_models": _fake_models,
    },
):
    if "src.services.data_normalizer" in sys.modules:
        del sys.modules["src.services.data_normalizer"]

    _spec = importlib.util.spec_from_file_location(
        "data_normalizer_test_mod",
        os.path.join(os.path.dirname(__file__), "../../src/services/data_normalizer.py"),
    )
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    DataNormalizer = _mod.DataNormalizer
    get_data_normalizer = _mod.get_data_normalizer


# ---------------------------------------------------------------------------
# _apply_transform
# ---------------------------------------------------------------------------


class TestApplyTransform:
    def test_multiply(self):
        assert DataNormalizer._apply_transform(0.25, "value * 100") == 25.0

    def test_divide(self):
        assert DataNormalizer._apply_transform(50.0, "value / 100") == 0.5

    def test_add(self):
        assert DataNormalizer._apply_transform(10.0, "value + 5") == 15.0

    def test_subtract(self):
        assert DataNormalizer._apply_transform(10.0, "value - 3") == 7.0

    def test_reverse_multiply(self):
        assert DataNormalizer._apply_transform(0.5, "100 * value") == 50.0

    def test_reverse_divide(self):
        assert DataNormalizer._apply_transform(5.0, "100 / value") == 20.0

    def test_reverse_add(self):
        assert DataNormalizer._apply_transform(10.0, "5 + value") == 15.0

    def test_reverse_subtract(self):
        assert DataNormalizer._apply_transform(3.0, "10 - value") == 7.0

    def test_divide_by_zero(self):
        result = DataNormalizer._apply_transform(0.0, "value / 0")
        assert result == 0.0  # fallback

    def test_reverse_divide_by_zero(self):
        result = DataNormalizer._apply_transform(0.0, "100 / value")
        assert result == 0.0

    def test_no_transform(self):
        assert DataNormalizer._apply_transform(42, None) == 42

    def test_empty_transform(self):
        assert DataNormalizer._apply_transform(42, "") == 42

    def test_unsupported_expression(self):
        result = DataNormalizer._apply_transform(42, "value ** 2")
        assert result == 42  # returns original

    def test_no_value_keyword(self):
        result = DataNormalizer._apply_transform(42, "x + 1")
        assert result == 42

    def test_float_operand(self):
        assert DataNormalizer._apply_transform(10.0, "value * 1.5") == 15.0


# ---------------------------------------------------------------------------
# _coerce_type
# ---------------------------------------------------------------------------


class TestCoerceType:
    def test_float(self):
        assert DataNormalizer._coerce_type("3.14", "float") == 3.14

    def test_int(self):
        assert DataNormalizer._coerce_type("42", "int") == 42

    def test_str(self):
        assert DataNormalizer._coerce_type(42, "str") == "42"

    def test_bool(self):
        assert DataNormalizer._coerce_type(1, "bool") is True

    def test_none(self):
        assert DataNormalizer._coerce_type(None, "float") is None

    def test_unknown_type(self):
        assert DataNormalizer._coerce_type(42, "custom") == 42

    def test_invalid_conversion(self):
        assert DataNormalizer._coerce_type("not_a_number", "float") is None

    def test_int_invalid(self):
        assert DataNormalizer._coerce_type("abc", "int") is None


# ---------------------------------------------------------------------------
# normalize
# ---------------------------------------------------------------------------


class TestNormalize:
    def _make_normalizer(self, mappings, canonical_types=None):
        n = DataNormalizer()
        n._mappings = mappings
        n._canonical_types = canonical_types or {}
        n._providers = {}
        n._loaded = True
        return n

    def test_basic_normalize(self):
        mappings = {
            "fmp": {
                "profile": [
                    {
                        "provider_field": "companyName",
                        "fallback_field": None,
                        "canonical_name": "company_name",
                        "data_type": "str",
                        "transform": None,
                        "priority": 1,
                    }
                ]
            }
        }
        n = self._make_normalizer(mappings)
        result = n.normalize("fmp", "profile", {"companyName": "Apple Inc."})
        assert result == {"company_name": "Apple Inc."}

    def test_fallback_field(self):
        mappings = {
            "fmp": {
                "profile": [
                    {
                        "provider_field": "companyName",
                        "fallback_field": "name",
                        "canonical_name": "company_name",
                        "data_type": "str",
                        "transform": None,
                        "priority": 1,
                    }
                ]
            }
        }
        n = self._make_normalizer(mappings)
        result = n.normalize("fmp", "profile", {"name": "Apple Inc."})
        assert result == {"company_name": "Apple Inc."}

    def test_transform_applied(self):
        mappings = {
            "fmp": {
                "ratios": [
                    {
                        "provider_field": "profitMargin",
                        "fallback_field": None,
                        "canonical_name": "profit_margin",
                        "data_type": "float",
                        "transform": "value * 100",
                        "priority": 1,
                    }
                ]
            }
        }
        n = self._make_normalizer(mappings)
        result = n.normalize("fmp", "ratios", {"profitMargin": 0.25})
        assert result["profit_margin"] == 25.0

    def test_empty_raw_data(self):
        n = self._make_normalizer({"fmp": {"profile": []}})
        assert n.normalize("fmp", "profile", {}) == {}

    def test_unknown_provider(self):
        n = self._make_normalizer({})
        assert n.normalize("unknown", "profile", {"key": "val"}) == {}

    def test_unknown_endpoint(self):
        n = self._make_normalizer({"fmp": {}})
        assert n.normalize("fmp", "unknown", {"key": "val"}) == {}

    def test_none_value_skipped(self):
        mappings = {
            "fmp": {
                "profile": [
                    {
                        "provider_field": "companyName",
                        "fallback_field": None,
                        "canonical_name": "company_name",
                        "data_type": "str",
                        "transform": None,
                        "priority": 1,
                    }
                ]
            }
        }
        n = self._make_normalizer(mappings)
        result = n.normalize("fmp", "profile", {"other_field": "value"})
        assert result == {}


# ---------------------------------------------------------------------------
# normalize_multi
# ---------------------------------------------------------------------------


class TestNormalizeMulti:
    def test_multi_merge(self):
        mappings = {
            "fmp": {
                "profile": [
                    {
                        "provider_field": "companyName",
                        "fallback_field": None,
                        "canonical_name": "company_name",
                        "data_type": "str",
                        "transform": None,
                        "priority": 1,
                    }
                ],
                "ratios": [
                    {
                        "provider_field": "pe",
                        "fallback_field": None,
                        "canonical_name": "pe_ratio",
                        "data_type": "float",
                        "transform": None,
                        "priority": 1,
                    }
                ],
            }
        }
        n = DataNormalizer()
        n._mappings = mappings
        n._canonical_types = {}
        n._providers = {}
        n._loaded = True

        result = n.normalize_multi(
            "fmp",
            {
                "profile": {"companyName": "Apple"},
                "ratios": {"pe": 28.0},
            },
        )
        assert result["company_name"] == "Apple"
        assert result["pe_ratio"] == 28.0

    def test_multi_first_endpoint_wins(self):
        mappings = {
            "fmp": {
                "profile": [
                    {
                        "provider_field": "name",
                        "fallback_field": None,
                        "canonical_name": "company_name",
                        "data_type": "str",
                        "transform": None,
                        "priority": 1,
                    }
                ],
                "overview": [
                    {
                        "provider_field": "name",
                        "fallback_field": None,
                        "canonical_name": "company_name",
                        "data_type": "str",
                        "transform": None,
                        "priority": 1,
                    }
                ],
            }
        }
        n = DataNormalizer()
        n._mappings = mappings
        n._canonical_types = {}
        n._providers = {}
        n._loaded = True

        result = n.normalize_multi(
            "fmp",
            {
                "profile": {"name": "First"},
                "overview": {"name": "Second"},
            },
        )
        assert result["company_name"] == "First"


# ---------------------------------------------------------------------------
# get_provider_priority / get_canonical_fields / get_provider_endpoints
# ---------------------------------------------------------------------------


class TestProviderHelpers:
    def test_get_provider_priority(self):
        n = DataNormalizer()
        n._providers = {
            "fmp": {"priority": 1, "enabled": True},
            "yfinance": {"priority": 2, "enabled": True},
            "polygon": {"priority": 3, "enabled": False},
        }
        n._loaded = True

        result = n.get_provider_priority()
        assert result == ["fmp", "yfinance"]
        assert "polygon" not in result

    def test_get_canonical_fields(self):
        n = DataNormalizer()
        n._canonical_types = {"company_name": "str", "pe_ratio": "float", "market_cap": "float"}
        n._loaded = True

        fields = n.get_canonical_fields()
        assert "company_name" in fields
        assert "pe_ratio" in fields

    def test_get_provider_endpoints(self):
        n = DataNormalizer()
        n._mappings = {"fmp": {"profile": [], "ratios": [], "key-metrics": []}}
        n._loaded = True

        endpoints = n.get_provider_endpoints("fmp")
        assert "profile" in endpoints
        assert "ratios" in endpoints

    def test_get_provider_endpoints_unknown(self):
        n = DataNormalizer()
        n._mappings = {}
        n._loaded = True

        assert n.get_provider_endpoints("unknown") == []


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------


class TestSingleton:
    def test_get_data_normalizer_returns_instance(self):
        # Reset the singleton
        _mod._normalizer = None
        n = get_data_normalizer()
        assert isinstance(n, DataNormalizer)

    def test_get_data_normalizer_returns_same(self):
        _mod._normalizer = None
        n1 = get_data_normalizer()
        n2 = get_data_normalizer()
        assert n1 is n2
