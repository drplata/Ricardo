"""
Tests for the DataNormalizer service and data_provider_models.

Tests normalisation logic WITHOUT touching the database — we mock
the SQLAlchemy queries so the normalizer works from in-memory data.
"""

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

# Ensure project root is on path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

# Patch heavy DB imports before importing our module
_fake_conn = MagicMock()
_fake_models = MagicMock()

# We import data_normalizer directly, not via src.services
import importlib

with patch.dict(
    "sys.modules",
    {
        "src.database.connection": _fake_conn,
        "src.database.data_provider_models": _fake_models,
    },
):
    if "src.services.data_normalizer" in sys.modules:
        del sys.modules["src.services.data_normalizer"]

    # Use importlib to load the specific module without triggering __init__.py
    import importlib.util

    _spec = importlib.util.spec_from_file_location(
        "src.services.data_normalizer",
        os.path.join(os.path.dirname(__file__), "../../src/services/data_normalizer.py"),
    )
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["src.services.data_normalizer"] = _mod
    _spec.loader.exec_module(_mod)
    DataNormalizer = _mod.DataNormalizer


# =============================================================================
# Helpers — build lightweight mock rows that replicate ORM objects
# =============================================================================


class _FakeEnum:
    """Minimal str-enum stand-in for DataProviderName / FieldDataType."""

    def __init__(self, value: str):
        self.value = value

    def __repr__(self):
        return self.value


def _make_provider(id_: int, name_str: str, priority: int = 10, enabled: bool = True):
    p = MagicMock()
    p.id = id_
    p.name = _FakeEnum(name_str)
    p.display_name = name_str.upper()
    p.priority = priority
    p.is_enabled = enabled
    p.rate_limit_rpm = 300
    return p


def _make_field(id_: int, name: str, category_str: str, dtype_str: str = "float"):
    f = MagicMock()
    f.id = id_
    f.name = name
    f.category = _FakeEnum(category_str)
    f.data_type = _FakeEnum(dtype_str)
    return f


def _make_mapping(
    provider,
    canonical,
    endpoint: str,
    provider_field: str,
    priority: int = 0,
    transform: str | None = None,
    fallback: str | None = None,
    enabled: bool = True,
):
    m = MagicMock()
    m.provider = provider
    m.canonical_field = canonical
    m.endpoint = endpoint
    m.provider_field = provider_field
    m.priority = priority
    m.transform = transform
    m.fallback_field = fallback
    m.is_enabled = enabled
    return m


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def fmp_provider():
    return _make_provider(1, "fmp", priority=10)


@pytest.fixture
def yf_provider():
    return _make_provider(2, "yfinance", priority=50)


@pytest.fixture
def canonical_fields():
    return {
        "company_name": _make_field(1, "company_name", "profile", "str"),
        "current_price": _make_field(2, "current_price", "quote", "float"),
        "market_cap": _make_field(3, "market_cap", "quote", "float"),
        "pe_ratio": _make_field(4, "pe_ratio", "valuation", "float"),
        "gross_margin": _make_field(5, "gross_margin", "fundamental", "float"),
        "volume": _make_field(6, "volume", "quote", "int"),
        "beta": _make_field(7, "beta", "risk", "float"),
        "sector": _make_field(8, "sector", "profile", "str"),
    }


@pytest.fixture
def normalizer(fmp_provider, yf_provider, canonical_fields):
    """Build a DataNormalizer with in-memory mock data (no DB)."""
    # Directly populate internal state (bypass DB completely)
    n = DataNormalizer()

    n._providers = {
        "fmp": {
            "id": 1,
            "display_name": "FMP",
            "priority": 10,
            "enabled": True,
            "rate_limit_rpm": 300,
        },
        "yfinance": {
            "id": 2,
            "display_name": "Yahoo Finance",
            "priority": 50,
            "enabled": True,
            "rate_limit_rpm": 30,
        },
    }

    n._canonical_types = {f.name: f.data_type.value for f in canonical_fields.values()}

    # Build mappings structure: {provider: {endpoint: [mapping_dicts]}}
    fmp_mappings_data = [
        ("profile", "companyName", "company_name", 0, None, None),
        ("profile", "price", "current_price", 0, None, None),
        ("profile", "marketCap", "market_cap", 0, None, "mktCap"),
        ("profile", "beta", "beta", 0, None, None),
        ("profile", "sector", "sector", 0, None, None),
        ("ratios", "priceToEarningsRatio", "pe_ratio", 0, None, None),
        ("ratios", "grossProfitMargin", "gross_margin", 0, None, None),
        ("quote", "price", "current_price", 10, None, None),
        ("quote", "volume", "volume", 0, None, None),
    ]

    yf_mappings_data = [
        ("info", "longName", "company_name", 0, None, "shortName"),
        ("info", "currentPrice", "current_price", 0, None, "regularMarketPrice"),
        ("info", "marketCap", "market_cap", 0, None, None),
        ("info", "trailingPE", "pe_ratio", 0, None, "forwardPE"),
        ("info", "grossMargins", "gross_margin", 0, None, None),
        ("info", "regularMarketVolume", "volume", 0, None, None),
        ("info", "beta", "beta", 0, None, None),
        ("info", "sector", "sector", 0, None, None),
    ]

    n._mappings = {"fmp": {}, "yfinance": {}}
    for endpoint, pfield, canonical, priority, transform, fallback in fmp_mappings_data:
        n._mappings["fmp"].setdefault(endpoint, []).append(
            {
                "provider_field": pfield,
                "fallback_field": fallback,
                "canonical_name": canonical,
                "data_type": n._canonical_types[canonical],
                "transform": transform,
                "priority": priority,
            }
        )
    for endpoint, pfield, canonical, priority, transform, fallback in yf_mappings_data:
        n._mappings["yfinance"].setdefault(endpoint, []).append(
            {
                "provider_field": pfield,
                "fallback_field": fallback,
                "canonical_name": canonical,
                "data_type": n._canonical_types[canonical],
                "transform": transform,
                "priority": priority,
            }
        )

    n._loaded = True
    return n


# =============================================================================
# Tests — DataNormalizer.normalize()
# =============================================================================


class TestNormalize:
    """Test single-endpoint normalisation."""

    def test_fmp_profile(self, normalizer):
        raw = {
            "companyName": "Apple Inc.",
            "price": 185.50,
            "marketCap": 2900000000000,
            "beta": 1.2,
            "sector": "Technology",
        }
        result = normalizer.normalize("fmp", "profile", raw)
        assert result["company_name"] == "Apple Inc."
        assert result["current_price"] == 185.50
        assert result["market_cap"] == 2900000000000.0
        assert result["beta"] == 1.2
        assert result["sector"] == "Technology"

    def test_fmp_ratios(self, normalizer):
        raw = {"priceToEarningsRatio": 28.5, "grossProfitMargin": 0.43}
        result = normalizer.normalize("fmp", "ratios", raw)
        assert result["pe_ratio"] == 28.5
        assert result["gross_margin"] == 0.43

    def test_yfinance_info(self, normalizer):
        raw = {
            "longName": "Apple Inc.",
            "currentPrice": 185.50,
            "marketCap": 2900000000000,
            "trailingPE": 28.5,
            "grossMargins": 0.43,
            "regularMarketVolume": 50000000,
            "beta": 1.2,
            "sector": "Technology",
        }
        result = normalizer.normalize("yfinance", "info", raw)
        assert result["company_name"] == "Apple Inc."
        assert result["current_price"] == 185.50
        assert result["pe_ratio"] == 28.5
        assert result["gross_margin"] == 0.43
        assert result["volume"] == 50000000
        assert result["beta"] == 1.2

    def test_fallback_field(self, normalizer):
        """If primary field missing, fallback should be used."""
        raw = {
            "shortName": "Apple",  # longName missing, shortName is the fallback
            "regularMarketPrice": 180.0,  # currentPrice missing
        }
        result = normalizer.normalize("yfinance", "info", raw)
        assert result["company_name"] == "Apple"
        assert result["current_price"] == 180.0

    def test_missing_fields_skipped(self, normalizer):
        """Fields not present in raw data should not appear in result."""
        raw = {"companyName": "Test Corp."}
        result = normalizer.normalize("fmp", "profile", raw)
        assert "company_name" in result
        assert "current_price" not in result

    def test_empty_raw_data(self, normalizer):
        assert normalizer.normalize("fmp", "profile", {}) == {}
        assert normalizer.normalize("fmp", "profile", None) == {}

    def test_unknown_provider(self, normalizer):
        result = normalizer.normalize("polygon", "ticker", {"close": 100})
        assert result == {}

    def test_unknown_endpoint(self, normalizer):
        result = normalizer.normalize("fmp", "nonexistent", {"foo": 1})
        assert result == {}


# =============================================================================
# Tests — DataNormalizer.normalize_multi()
# =============================================================================


class TestNormalizeMulti:
    """Test merging data from multiple endpoints."""

    def test_fmp_multi_endpoint(self, normalizer):
        endpoints = {
            "profile": {
                "companyName": "Apple Inc.",
                "price": 185.50,
                "marketCap": 2900000000000,
                "beta": 1.2,
                "sector": "Technology",
            },
            "ratios": {
                "priceToEarningsRatio": 28.5,
                "grossProfitMargin": 0.43,
            },
        }
        result = normalizer.normalize_multi("fmp", endpoints)
        assert result["company_name"] == "Apple Inc."
        assert result["current_price"] == 185.50
        assert result["pe_ratio"] == 28.5
        assert result["gross_margin"] == 0.43
        assert result["beta"] == 1.2

    def test_first_endpoint_wins(self, normalizer):
        """When the same canonical field appears in multiple endpoints, first wins."""
        endpoints = {
            "profile": {"price": 185.50},
            "quote": {"price": 186.00},  # Also maps to current_price
        }
        result = normalizer.normalize_multi("fmp", endpoints)
        # profile should win because it's processed first
        assert result["current_price"] == 185.50


# =============================================================================
# Tests — Provider priority
# =============================================================================


class TestProviderPriority:
    def test_priority_order(self, normalizer):
        order = normalizer.get_provider_priority()
        assert order[0] == "fmp"
        assert order[1] == "yfinance"

    def test_get_endpoints(self, normalizer):
        fmp_eps = normalizer.get_provider_endpoints("fmp")
        assert "profile" in fmp_eps
        assert "ratios" in fmp_eps
        assert "quote" in fmp_eps

        yf_eps = normalizer.get_provider_endpoints("yfinance")
        assert "info" in yf_eps


# =============================================================================
# Tests — Type coercion
# =============================================================================


class TestTypeCoercion:
    def test_string_to_float(self, normalizer):
        """Price passed as string should be coerced to float."""
        raw = {"price": "185.50"}
        result = normalizer.normalize("fmp", "profile", raw)
        assert isinstance(result["current_price"], float)
        assert result["current_price"] == 185.50

    def test_string_to_int(self, normalizer):
        """Volume passed as string should be coerced to int."""
        raw = {"volume": "50000000"}
        result = normalizer.normalize("fmp", "quote", raw)
        assert isinstance(result["volume"], int)
        assert result["volume"] == 50000000


# =============================================================================
# Tests — Transform
# =============================================================================


class TestTransform:
    def test_apply_transform_multiply(self):
        n = DataNormalizer()
        assert n._apply_transform(0.15, "value * 100") == 15.0

    def test_apply_transform_divide(self):
        n = DataNormalizer()
        assert n._apply_transform(15.0, "value / 100") == 0.15

    def test_apply_transform_none(self):
        n = DataNormalizer()
        assert n._apply_transform(42, None) == 42


# =============================================================================
# Tests — Singleton
# =============================================================================


class TestSingleton:
    def test_get_data_normalizer_returns_same_instance(self):
        _mod._normalizer = None  # Reset
        n1 = _mod.get_data_normalizer()
        n2 = _mod.get_data_normalizer()
        assert n1 is n2
        _mod._normalizer = None  # Cleanup
