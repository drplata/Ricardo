"""
Property-based tests using Hypothesis.

Each @given test auto-generates 50 random inputs and exercises many code paths,
providing much higher coverage-per-test than hand-written unit tests.

Covers: financial ratios, technical indicators, schemas, auth helpers,
        cache, JSON encoding.
"""

from __future__ import annotations

import json
import math
import os

import pandas as pd
import pytest

# Skip entire module if hypothesis is not installed
pytest.importorskip("hypothesis", reason="hypothesis not installed")

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

# ─── Settings applied to all tests ──────────────────────────────────────────
FAST = settings(
    max_examples=int(os.environ.get("HYPOTHESIS_MAX_EXAMPLES", "50")),
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
    deadline=None,
)

# ─── Reusable strategies ────────────────────────────────────────────────────
ticker_st = st.from_regex(r"[A-Z]{1,5}", fullmatch=True)
price_st = st.floats(min_value=0.01, max_value=1e8, allow_nan=False, allow_infinity=False)
pct_st = st.floats(min_value=-100.0, max_value=100.0, allow_nan=False, allow_infinity=False)
safe_float_st = st.floats(allow_nan=False, allow_infinity=False, min_value=-1e15, max_value=1e15)


# =============================================================================
# 1. FINANCIAL RATIOS  (src/tools/financial_ratios.py)
# =============================================================================
from src.tools.financial_ratios import (
    calculate_current_ratio,
    calculate_debt_to_equity_ratio,
    calculate_dividend_yield,
    calculate_net_profit_margin,
    calculate_operating_margin,
    calculate_pe_ratio,
    calculate_roe,
)


class TestFinancialRatios:
    @FAST
    @given(price_st, safe_float_st)
    def test_pe_ratio(self, price, eps):
        assume(abs(eps) > 0.001)
        try:
            result = calculate_pe_ratio(price, eps)
            assert result is None or isinstance(result, int | float)
        except (ValueError, ZeroDivisionError):
            pass

    @FAST
    @given(safe_float_st, safe_float_st)
    def test_roe(self, net_income, equity):
        assume(abs(equity) > 0.001)
        try:
            result = calculate_roe(net_income, equity)
            assert isinstance(result, int | float)
        except (ValueError, ZeroDivisionError):
            pass

    @FAST
    @given(price_st, price_st)
    def test_current_ratio(self, assets, liabilities):
        assume(liabilities > 0.001)
        try:
            result = calculate_current_ratio(assets, liabilities)
            assert isinstance(result, int | float)
        except (ValueError, ZeroDivisionError):
            pass

    @FAST
    @given(safe_float_st, safe_float_st)
    def test_debt_to_equity(self, debt, equity):
        assume(abs(equity) > 0.001)
        try:
            result = calculate_debt_to_equity_ratio(debt, equity)
            assert isinstance(result, int | float)
        except (ValueError, ZeroDivisionError):
            pass

    @FAST
    @given(safe_float_st, safe_float_st)
    def test_net_profit_margin(self, income, revenue):
        assume(abs(revenue) > 0.001)
        try:
            result = calculate_net_profit_margin(income, revenue)
            assert isinstance(result, int | float)
        except (ValueError, ZeroDivisionError):
            pass

    @FAST
    @given(safe_float_st, safe_float_st)
    def test_operating_margin(self, op_income, revenue):
        assume(abs(revenue) > 0.001)
        try:
            result = calculate_operating_margin(op_income, revenue)
            assert isinstance(result, int | float)
        except (ValueError, ZeroDivisionError):
            pass

    @FAST
    @given(price_st, price_st)
    def test_dividend_yield(self, div, price):
        assume(price > 0.001)
        try:
            result = calculate_dividend_yield(div, price)
            assert isinstance(result, int | float)
        except (ValueError, ZeroDivisionError):
            pass


# =============================================================================
# 4. TECHNICAL INDICATORS  (src/tools/technical_indicators.py)
# =============================================================================
from src.tools.technical_indicators import (
    calculate_bollinger_bands,
    calculate_exponential_moving_average,
    calculate_macd,
    calculate_moving_average,
    calculate_relative_strength_index,
)


def price_series_st(min_size=30, max_size=200):
    """Strategy producing a realistic price series."""
    return st.lists(
        st.floats(min_value=1.0, max_value=10000.0, allow_nan=False, allow_infinity=False),
        min_size=min_size,
        max_size=max_size,
    ).map(lambda xs: pd.Series(xs))


class TestTechnicalIndicators:
    @FAST
    @given(price_series_st(30, 100))
    def test_moving_average(self, series):
        result = calculate_moving_average(series, window=20)
        assert isinstance(result, pd.Series)
        assert len(result) == len(series)

    @FAST
    @given(price_series_st(30, 100))
    def test_ema(self, series):
        result = calculate_exponential_moving_average(series, span=12)
        assert isinstance(result, pd.Series)

    @FAST
    @given(price_series_st(30, 100))
    def test_rsi(self, series):
        result = calculate_relative_strength_index(series, period=14)
        assert isinstance(result, pd.Series)

    @FAST
    @given(price_series_st(30, 100))
    def test_bollinger(self, series):
        result = calculate_bollinger_bands(series, window=20)
        assert isinstance(result, pd.DataFrame)

    @FAST
    @given(price_series_st(50, 150))
    def test_macd(self, series):
        result = calculate_macd(series)
        assert isinstance(result, pd.DataFrame)


# =============================================================================
# 5. AUTH HELPERS  (src/auth/totp.py)
# =============================================================================
from src.auth.totp import TOTPManager


class TestTOTPManager:
    @FAST
    @given(st.integers(min_value=1, max_value=20), st.integers(min_value=4, max_value=16))
    def test_generate_backup_codes(self, count, length):
        tm = TOTPManager()
        plaintext, hashed = tm.generate_backup_codes(count=count, length=length)
        assert len(plaintext) == count
        assert len(hashed) == count
        for code in plaintext:
            # Codes may contain separators like dashes
            assert len(code) >= length

    @FAST
    @given(st.integers(min_value=16, max_value=64))
    def test_generate_secret(self, length):
        tm = TOTPManager()
        secret = tm.generate_secret(length=length)
        assert isinstance(secret, str)
        assert len(secret) >= length  # base32 may be longer


# =============================================================================
# 6. TTL CACHE  (src/utils/resilience.py)
# =============================================================================
from src.utils.resilience import TTLCache


class TestTTLCacheProperties:
    @FAST
    @given(
        st.lists(
            st.tuples(st.text(min_size=1, max_size=10), st.integers()), min_size=1, max_size=30
        )
    )
    def test_set_get_consistency(self, pairs):
        cache = TTLCache(max_size=100, default_ttl=300, name="hyp_test")
        for key, val in pairs:
            cache.set(key, val)
        for key, val in pairs:
            # Last write wins for duplicate keys
            result = cache.get(key)
            assert result is not None

    @FAST
    @given(st.lists(st.text(min_size=1, max_size=10), min_size=1, max_size=20))
    def test_delete_removes(self, keys):
        cache = TTLCache(max_size=100, default_ttl=300, name="hyp_del")
        for k in keys:
            cache.set(k, 1)
        for k in keys:
            cache.delete(k)
            assert cache.get(k) is None


# =============================================================================
# 7. SAFE JSON ENCODER  (src/api/main.py)
# =============================================================================
from src.api.main import SafeJSONEncoder


class TestSafeJSONEncoder:
    @FAST
    @given(
        st.recursive(
            st.none() | st.booleans() | st.integers() | safe_float_st | st.text(max_size=20),
            lambda children: (
                st.lists(children, max_size=5)
                | st.dictionaries(st.text(min_size=1, max_size=10), children, max_size=5)
            ),
            max_leaves=20,
        )
    )
    def test_encodes_without_crash(self, data):
        result = json.dumps(data, cls=SafeJSONEncoder)
        assert isinstance(result, str)
        # Should round-trip
        decoded = json.loads(result)
        assert decoded is not None or data is None

    @FAST
    @given(
        st.lists(
            st.sampled_from([float("inf"), float("-inf"), float("nan"), None, 0, 1.5, "text"]),
            min_size=1,
            max_size=10,
        )
    )
    def test_handles_special_floats(self, values):
        encoder = SafeJSONEncoder()
        sanitized = encoder._sanitize(values)
        # inf/nan should become None
        for v in sanitized:
            if isinstance(v, float):
                assert not math.isinf(v)
                assert not math.isnan(v)


# =============================================================================
# 8. PYDANTIC SCHEMAS — property tests on construction
# =============================================================================
from src.api.routes.analysis import TechnicalAnalysisRequest
from src.api.routes.portfolios import PortfolioCreate


class TestSchemaProperties:
    @FAST
    @given(
        ticker_st,
        st.sampled_from(["1D", "1W", "1M", "3M", "1Y"]),
    )
    def test_technical_analysis_request(self, symbol, timeframe):
        r = TechnicalAnalysisRequest(symbol=symbol, timeframe=timeframe)
        assert r.symbol == symbol
        assert r.timeframe == timeframe

    @FAST
    @given(
        st.text(min_size=1, max_size=50).filter(lambda s: s.strip()),
        st.floats(min_value=100, max_value=1e8, allow_nan=False, allow_infinity=False),
    )
    def test_portfolio_create(self, name, capital):
        r = PortfolioCreate(name=name, capital=capital)
        assert r.name == name
        assert r.capital == capital
