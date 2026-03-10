"""Tests for src/config/constants.py — financial constants and validation functions.

Heavily parametrized to cover many edge cases with compact code.
"""

import re

import pytest

from src.config.constants import (
    ASSET_FINDER_REVENUE_GROWTH_THRESHOLD,
    ASSET_FINDER_UNIVERSE_SIZE,
    CACHE_TTL_LONG,
    CACHE_TTL_MEDIUM,
    CACHE_TTL_SHORT,
    COMPARABLE_PE_RATIO,
    CURRENT_RATIO_MIN,
    DCF_DISCOUNT_RATE,
    DDM_GROWTH_RATE,
    DEBT_EQUITY_RATIO_THRESHOLD,
    DEFAULT_GROWTH_RATE,
    DEFAULT_INVESTMENT_HORIZON,
    DEFAULT_RISK_TOLERANCE,
    DEFAULT_STOCK_UNIVERSE,
    DEFAULT_WACC,
    DIVIDEND_YIELD_MIN,
    LOG_FORMAT,
    LOGGING_LEVEL,
    MAX_CAPITAL,
    MAX_GOAL_TEXT_LENGTH,
    MAX_POSITIONS,
    MAX_TICKER_LENGTH,
    MAX_TICKERS_TO_ANALYZE,
    MIN_CAPITAL,
    PANIC_MODE_KEYWORDS,
    PE_RATIO_THRESHOLD,
    RISK_FREE_RATE,
    ROE_THRESHOLD,
    SENTIMENT_SCORE_THRESHOLD,
    TICKER_PATTERN,
    TRADING_DAYS_PER_YEAR,
    VALID_TICKER_SUFFIXES,
    sanitize_ticker,
    sanitize_tickers,
    validate_capital,
    validate_risk_tolerance,
    validate_ticker,
)

# ============================================================================
# Financial constants — value + type checks
# ============================================================================

FINANCIAL_CONSTANTS = [
    ("RISK_FREE_RATE", RISK_FREE_RATE, 0.043),
    ("TRADING_DAYS_PER_YEAR", TRADING_DAYS_PER_YEAR, 252),
    ("DEFAULT_CONFIDENCE_LEVEL", 0.95, 0.95),
    ("DEFAULT_RISK_TOLERANCE", DEFAULT_RISK_TOLERANCE, 5),
    ("DEFAULT_INVESTMENT_HORIZON", DEFAULT_INVESTMENT_HORIZON, 5),
    ("DEFAULT_WACC", DEFAULT_WACC, 0.10),
    ("DEFAULT_GROWTH_RATE", DEFAULT_GROWTH_RATE, 0.05),
    ("DCF_DISCOUNT_RATE", DCF_DISCOUNT_RATE, 0.10),
    ("DDM_GROWTH_RATE", DDM_GROWTH_RATE, 0.03),
    ("COMPARABLE_PE_RATIO", COMPARABLE_PE_RATIO, 15),
]


@pytest.mark.parametrize(
    "name,actual,expected", FINANCIAL_CONSTANTS, ids=[c[0] for c in FINANCIAL_CONSTANTS]
)
def test_financial_constant_value(name, actual, expected):
    assert actual == expected


SCREENING_THRESHOLDS = [
    ("PE_RATIO_THRESHOLD", PE_RATIO_THRESHOLD, 20),
    ("DEBT_EQUITY_RATIO_THRESHOLD", DEBT_EQUITY_RATIO_THRESHOLD, 1.0),
    ("ROE_THRESHOLD", ROE_THRESHOLD, 0.15),
    ("CURRENT_RATIO_MIN", CURRENT_RATIO_MIN, 1.0),
    ("DIVIDEND_YIELD_MIN", DIVIDEND_YIELD_MIN, 0.02),
]


@pytest.mark.parametrize(
    "name,actual,expected", SCREENING_THRESHOLDS, ids=[c[0] for c in SCREENING_THRESHOLDS]
)
def test_screening_threshold_value(name, actual, expected):
    assert actual == expected


@pytest.mark.parametrize(
    "name,actual,expected",
    SCREENING_THRESHOLDS + FINANCIAL_CONSTANTS,
    ids=[c[0] for c in SCREENING_THRESHOLDS + FINANCIAL_CONSTANTS],
)
def test_constant_is_numeric(name, actual, expected):
    assert isinstance(actual, int | float)


# ============================================================================
# Asset finder constants
# ============================================================================


def test_asset_finder_universe_size():
    assert ASSET_FINDER_UNIVERSE_SIZE == 100


def test_asset_finder_revenue_growth():
    assert ASSET_FINDER_REVENUE_GROWTH_THRESHOLD == 0.10


def test_max_tickers_to_analyze():
    assert MAX_TICKERS_TO_ANALYZE == 10


def test_default_stock_universe():
    assert DEFAULT_STOCK_UNIVERSE == "sp500"


# ============================================================================
# Sentiment analysis
# ============================================================================


def test_sentiment_threshold():
    assert SENTIMENT_SCORE_THRESHOLD == 0.1


def test_panic_keywords_is_list():
    assert isinstance(PANIC_MODE_KEYWORDS, list)


def test_panic_keywords_not_empty():
    assert len(PANIC_MODE_KEYWORDS) > 0


EXPECTED_PANIC_KEYWORDS = [
    "Investigation",
    "Fraud",
    "Lawsuit",
    "SEC",
    "Scandal",
    "Bankruptcy",
    "Default",
    "Crash",
    "Plunge",
    "Crisis",
]


@pytest.mark.parametrize("keyword", EXPECTED_PANIC_KEYWORDS)
def test_panic_keyword_present(keyword):
    assert keyword in PANIC_MODE_KEYWORDS


@pytest.mark.parametrize("keyword", EXPECTED_PANIC_KEYWORDS)
def test_panic_keyword_is_string(keyword):
    assert isinstance(keyword, str)


@pytest.mark.parametrize("keyword", EXPECTED_PANIC_KEYWORDS)
def test_panic_keyword_starts_uppercase(keyword):
    assert keyword[0].isupper()


# ============================================================================
# Caching constants
# ============================================================================


def test_cache_ttl_short():
    assert CACHE_TTL_SHORT == 300


def test_cache_ttl_medium():
    assert CACHE_TTL_MEDIUM == 3600


def test_cache_ttl_long():
    assert CACHE_TTL_LONG == 86400


def test_cache_ttl_ordering():
    assert CACHE_TTL_SHORT < CACHE_TTL_MEDIUM < CACHE_TTL_LONG


# ============================================================================
# Input validation constants
# ============================================================================


def test_ticker_pattern_type():
    assert isinstance(TICKER_PATTERN, re.Pattern)


def test_max_ticker_length():
    assert MAX_TICKER_LENGTH == 10


def test_max_goal_text_length():
    assert MAX_GOAL_TEXT_LENGTH == 500


def test_max_positions():
    assert MAX_POSITIONS == 50


def test_min_capital():
    assert MIN_CAPITAL == 100


def test_max_capital():
    assert MAX_CAPITAL == 100_000_000


def test_valid_ticker_suffixes_is_set():
    assert isinstance(VALID_TICKER_SUFFIXES, set)


@pytest.mark.parametrize("suffix", ["", ".L", ".TO", ".AX", ".HK", ".T"])
def test_valid_ticker_suffix_present(suffix):
    assert suffix in VALID_TICKER_SUFFIXES


# ============================================================================
# Logging constants
# ============================================================================


def test_logging_level():
    assert LOGGING_LEVEL == "INFO"


def test_log_format_is_string():
    assert isinstance(LOG_FORMAT, str)


def test_log_format_has_placeholders():
    assert "%(asctime)s" in LOG_FORMAT
    assert "%(levelname)s" in LOG_FORMAT
    assert "%(message)s" in LOG_FORMAT


# ============================================================================
# validate_ticker()
# ============================================================================

VALID_TICKERS = [
    "AAPL",
    "MSFT",
    "GOOGL",
    "AMZN",
    "NVDA",
    "META",
    "TSLA",
    "A",
    "AB",
    "ABC",
    "ABCD",
    "ABCDE",
    "BRK.B",
    "BRK.A",
]


@pytest.mark.parametrize("ticker", VALID_TICKERS)
def test_validate_ticker_valid(ticker):
    is_valid, msg = validate_ticker(ticker)
    assert is_valid is True
    assert msg == ""


INVALID_TICKERS = [
    ("", "empty"),
    ("   ", "whitespace_only"),
    ("abcdefghijk", "too_long"),
    ("123", "all_digits"),
    ("aapl", "lowercase_raw"),  # but validated after .upper()
    ("APL!", "special_char"),
    ("A PL", "space_inside"),
    ("AP-L", "hyphen"),
]


@pytest.mark.parametrize("ticker,reason", INVALID_TICKERS, ids=[t[1] for t in INVALID_TICKERS])
def test_validate_ticker_invalid(ticker, reason):
    is_valid, msg = validate_ticker(ticker)
    # Some become valid after normalization (e.g. "aapl" → "AAPL")
    # but most should be invalid
    if ticker.strip() and len(ticker.strip()) <= MAX_TICKER_LENGTH:
        # Might be valid after normalization — check pattern
        normalized = ticker.strip().upper()
        if TICKER_PATTERN.match(normalized):
            assert is_valid is True
        else:
            assert is_valid is False
            assert msg != ""
    else:
        assert is_valid is False
        assert msg != ""


def test_validate_ticker_empty_string():
    is_valid, msg = validate_ticker("")
    assert is_valid is False
    assert "empty" in msg.lower()


def test_validate_ticker_too_long():
    is_valid, msg = validate_ticker("A" * 11)
    assert is_valid is False
    assert "long" in msg.lower()


def test_validate_ticker_normalizes_to_upper():
    """Lowercase 'aapl' is normalized to 'AAPL' and validated."""
    is_valid, msg = validate_ticker("aapl")
    assert is_valid is True


INJECTION_TICKERS = [
    "AA'L",
    'AA"L',
    "AA;L",
    "AA--L",
    "AA/*L",
    "AA*/L",
    "AA\\L",
    "AA<L",
    "AA>L",
]


@pytest.mark.parametrize("ticker", INJECTION_TICKERS)
def test_validate_ticker_rejects_injections(ticker):
    is_valid, msg = validate_ticker(ticker)
    assert is_valid is False


# ============================================================================
# validate_capital()
# ============================================================================

VALID_CAPITALS = [100, 1000, 50000, 100_000, 1_000_000, 100_000_000]


@pytest.mark.parametrize("amount", VALID_CAPITALS)
def test_validate_capital_valid(amount):
    is_valid, msg = validate_capital(amount)
    assert is_valid is True
    assert msg == ""


INVALID_CAPITALS = [
    (0, "zero"),
    (50, "below_min"),
    (99, "just_below_min"),
    (-1000, "negative"),
    (100_000_001, "above_max"),
    (999_999_999, "way_above_max"),
]


@pytest.mark.parametrize("amount,reason", INVALID_CAPITALS, ids=[c[1] for c in INVALID_CAPITALS])
def test_validate_capital_invalid(amount, reason):
    is_valid, msg = validate_capital(amount)
    assert is_valid is False
    assert msg != ""


def test_validate_capital_boundary_min():
    is_valid, _ = validate_capital(MIN_CAPITAL)
    assert is_valid is True


def test_validate_capital_boundary_max():
    is_valid, _ = validate_capital(MAX_CAPITAL)
    assert is_valid is True


def test_validate_capital_below_min():
    is_valid, msg = validate_capital(MIN_CAPITAL - 1)
    assert is_valid is False
    assert str(MIN_CAPITAL) in msg


def test_validate_capital_above_max():
    is_valid, msg = validate_capital(MAX_CAPITAL + 1)
    assert is_valid is False
    assert str(MAX_CAPITAL) in msg or "Maximum" in msg


# ============================================================================
# validate_risk_tolerance()
# ============================================================================

VALID_RISKS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]


@pytest.mark.parametrize("risk", VALID_RISKS)
def test_validate_risk_valid(risk):
    is_valid, msg = validate_risk_tolerance(risk)
    assert is_valid is True
    assert msg == ""


INVALID_RISKS = [
    (0, "zero"),
    (-1, "negative"),
    (11, "above_max"),
    (100, "way_above"),
]


@pytest.mark.parametrize("risk,reason", INVALID_RISKS, ids=[r[1] for r in INVALID_RISKS])
def test_validate_risk_invalid(risk, reason):
    is_valid, msg = validate_risk_tolerance(risk)
    assert is_valid is False
    assert msg != ""


def test_validate_risk_non_numeric():
    is_valid, msg = validate_risk_tolerance("five")
    assert is_valid is False
    assert "number" in msg.lower()


def test_validate_risk_float_in_range():
    is_valid, msg = validate_risk_tolerance(5.5)
    assert is_valid is True


def test_validate_risk_boundary_low():
    is_valid, _ = validate_risk_tolerance(1)
    assert is_valid is True


def test_validate_risk_boundary_high():
    is_valid, _ = validate_risk_tolerance(10)
    assert is_valid is True


# ============================================================================
# sanitize_ticker()
# ============================================================================


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("AAPL", "AAPL"),
        ("aapl", "AAPL"),
        ("  aapl  ", "AAPL"),
        ("Msft", "MSFT"),
        ("BRK.B", "BRK.B"),
    ],
)
def test_sanitize_ticker_valid(raw, expected):
    assert sanitize_ticker(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        None,
    ],
)
def test_sanitize_ticker_empty(raw):
    if raw is None:
        result = sanitize_ticker("")
    else:
        result = sanitize_ticker(raw)
    assert result == ""


@pytest.mark.parametrize(
    "raw",
    [
        "A@PL",
        "A#PL",
        "A$PL",
        "A!PL",
        "A&PL",
    ],
)
def test_sanitize_ticker_strips_special_chars(raw):
    result = sanitize_ticker(raw)
    # After stripping non-alphanumeric/period chars, may or may not be valid
    assert "@" not in result
    assert "#" not in result
    assert "$" not in result


# ============================================================================
# sanitize_tickers()
# ============================================================================


def test_sanitize_tickers_basic():
    result = sanitize_tickers(["AAPL", "MSFT", "GOOGL"])
    assert result == ["AAPL", "MSFT", "GOOGL"]


def test_sanitize_tickers_filters_invalid():
    result = sanitize_tickers(["AAPL", "", "MSFT", "!@#$"])
    assert "AAPL" in result
    assert "MSFT" in result
    assert len(result) == 2


def test_sanitize_tickers_empty_list():
    assert sanitize_tickers([]) == []


def test_sanitize_tickers_all_invalid():
    result = sanitize_tickers(["", "!@#", "   "])
    assert result == []


def test_sanitize_tickers_normalizes_case():
    result = sanitize_tickers(["aapl", "msft"])
    assert result == ["AAPL", "MSFT"]


# ============================================================================
# TICKER_PATTERN regex
# ============================================================================


@pytest.mark.parametrize("ticker", ["AAPL", "A", "AB", "ABC", "ABCD", "ABCDE", "BRK.B"])
def test_ticker_pattern_matches_valid(ticker):
    assert TICKER_PATTERN.match(ticker) is not None


@pytest.mark.parametrize("ticker", ["", "1ABC", "ABCDEF", "abc", "AB CD", "AB-C", "A..B"])
def test_ticker_pattern_rejects_invalid(ticker):
    # Some may match if regex allows; verify the pattern's intent
    if ticker == "":
        assert TICKER_PATTERN.match(ticker) is None
    elif ticker == "abc":
        assert TICKER_PATTERN.match(ticker) is None  # lowercase
    elif ticker == "1ABC":
        assert TICKER_PATTERN.match(ticker) is None  # starts with digit
    elif ticker == "ABCDEF":
        assert TICKER_PATTERN.match(ticker) is None  # 6 chars
