"""
Tests for centralized data sanitization helpers.

Covers all four public functions in src/utils/sanitizers.py:
    safe_float, safe_str, safe_int, safe_pct

These functions are the single entry point for coercing raw external data
(FMP, Polygon, Tiingo, yfinance) into safe Python types. The tests exercise
every branch documented in their docstrings plus adversarial inputs.
"""

from decimal import Decimal
from fractions import Fraction

from src.utils.sanitizers import safe_float, safe_int, safe_pct, safe_str

# ===========================================================================
# safe_float
# ===========================================================================


class TestSafeFloat:
    """Unit tests for safe_float()."""

    # ── Happy-path conversions ───────────────────────────────────────────

    def test_int_value(self):
        assert safe_float(42) == 42.0

    def test_float_value(self):
        assert safe_float(3.14159) == 3.14

    def test_string_number(self):
        assert safe_float("123.456") == 123.46

    def test_negative_float(self):
        assert safe_float(-7.891) == -7.89

    def test_zero(self):
        assert safe_float(0) == 0.0

    def test_string_zero(self):
        assert safe_float("0") == 0.0

    def test_boolean_true(self):
        # bool is subclass of int, True == 1
        assert safe_float(True) == 1.0

    def test_boolean_false(self):
        assert safe_float(False) == 0.0

    # ── Percentage-string stripping ──────────────────────────────────────

    def test_percentage_string(self):
        assert safe_float("2.34%") == 2.34

    def test_negative_percentage_string(self):
        assert safe_float("-1.50%") == -1.50

    def test_percentage_with_spaces(self):
        assert safe_float("  3.75%  ") == 3.75

    def test_bare_percent_sign(self):
        """A lone '%' should return default (empty string after strip)."""
        assert safe_float("%") == 0.0

    # ── None handling ────────────────────────────────────────────────────

    def test_none_returns_default(self):
        assert safe_float(None) == 0.0

    def test_none_with_custom_default(self):
        assert safe_float(None, default=-1.0) == -1.0

    # ── NaN / Inf handling ───────────────────────────────────────────────

    def test_nan_returns_default(self):
        assert safe_float(float("nan")) == 0.0

    def test_inf_returns_default(self):
        assert safe_float(float("inf")) == 0.0

    def test_neg_inf_returns_default(self):
        assert safe_float(float("-inf")) == 0.0

    def test_nan_string(self):
        assert safe_float("nan") == 0.0

    def test_inf_string(self):
        assert safe_float("inf") == 0.0

    # ── Non-numeric strings ──────────────────────────────────────────────

    def test_na_string(self):
        assert safe_float("N/A") == 0.0

    def test_dash(self):
        assert safe_float("-") == 0.0

    def test_empty_string(self):
        assert safe_float("") == 0.0

    def test_whitespace_only(self):
        assert safe_float("   ") == 0.0

    def test_alpha_string(self):
        assert safe_float("hello") == 0.0

    # ── Rounding / decimals ──────────────────────────────────────────────

    def test_default_2_decimals(self):
        assert safe_float(1.23456) == 1.23

    def test_custom_decimals(self):
        assert safe_float(1.23456, decimals=4) == 1.2346

    def test_zero_decimals(self):
        assert safe_float(7.89, decimals=0) == 8.0

    # ── Edge / adversarial types ─────────────────────────────────────────

    def test_list_returns_default(self):
        assert safe_float([1, 2, 3]) == 0.0

    def test_dict_returns_default(self):
        assert safe_float({"price": 10}) == 0.0

    def test_decimal_type(self):
        assert safe_float(Decimal("99.999")) == 100.0

    def test_fraction_type(self):
        assert safe_float(Fraction(1, 3), decimals=4) == 0.3333

    def test_very_large_number(self):
        result = safe_float(1e18, decimals=0)
        assert result == 1e18

    def test_very_small_number(self):
        result = safe_float(1e-10, decimals=12)
        assert result == 1e-10


# ===========================================================================
# safe_str
# ===========================================================================


class TestSafeStr:
    """Unit tests for safe_str()."""

    def test_normal_string(self):
        assert safe_str("hello") == "hello"

    def test_strips_whitespace(self):
        assert safe_str("  hello  ") == "hello"

    def test_none_returns_default(self):
        assert safe_str(None) == ""

    def test_none_with_custom_default(self):
        assert safe_str(None, default="N/A") == "N/A"

    def test_int_converted_to_string(self):
        assert safe_str(42) == "42"

    def test_float_converted_to_string(self):
        assert safe_str(3.14) == "3.14"

    def test_bool_converted(self):
        assert safe_str(True) == "True"

    def test_empty_string(self):
        assert safe_str("") == ""

    def test_only_whitespace(self):
        assert safe_str("   ") == ""

    def test_list_converted(self):
        assert safe_str([1, 2]) == "[1, 2]"


# ===========================================================================
# safe_int
# ===========================================================================


class TestSafeInt:
    """Unit tests for safe_int()."""

    # ── Happy path ───────────────────────────────────────────────────────

    def test_int_value(self):
        assert safe_int(42) == 42

    def test_float_truncated(self):
        assert safe_int(3.7) == 3

    def test_string_int(self):
        assert safe_int("10") == 10

    def test_string_float(self):
        assert safe_int("3.9") == 3

    def test_zero(self):
        assert safe_int(0) == 0

    def test_negative(self):
        assert safe_int(-5.5) == -5

    # ── None / default ───────────────────────────────────────────────────

    def test_none_returns_default(self):
        assert safe_int(None) == 0

    def test_none_custom_default(self):
        assert safe_int(None, default=-1) == -1

    # ── Non-numeric ──────────────────────────────────────────────────────

    def test_alpha_string(self):
        assert safe_int("abc") == 0

    def test_empty_string(self):
        assert safe_int("") == 0

    def test_list_returns_default(self):
        assert safe_int([1, 2]) == 0

    # ── NaN / Inf ────────────────────────────────────────────────────────

    def test_nan_returns_default(self):
        assert safe_int(float("nan")) == 0

    def test_inf_returns_default(self):
        assert safe_int(float("inf")) == 0


# ===========================================================================
# safe_pct
# ===========================================================================


class TestSafePct:
    """Unit tests for safe_pct() — alias for safe_float with % stripping."""

    def test_delegates_to_safe_float(self):
        assert safe_pct("2.34%") == 2.34

    def test_normal_number(self):
        assert safe_pct(5.678) == 5.68

    def test_none(self):
        assert safe_pct(None) == 0.0

    def test_nan(self):
        assert safe_pct(float("nan")) == 0.0

    def test_custom_default(self):
        assert safe_pct(None, default=-1.0) == -1.0

    def test_custom_decimals(self):
        assert safe_pct(1.23456, decimals=3) == 1.235


# ===========================================================================
# Cross-cutting: type consistency
# ===========================================================================


class TestReturnTypes:
    """Verify functions return the correct Python types, not subtypes."""

    def test_safe_float_returns_float(self):
        result = safe_float(42)
        assert type(result) is float

    def test_safe_str_returns_str(self):
        result = safe_str(42)
        assert type(result) is str

    def test_safe_int_returns_int(self):
        result = safe_int(3.7)
        assert type(result) is int

    def test_safe_pct_returns_float(self):
        result = safe_pct("5%")
        assert type(result) is float
