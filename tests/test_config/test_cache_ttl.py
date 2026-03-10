"""Tests for src/config/cache_ttl.py — centralized TTL constants."""

import pytest

from src.config.cache_ttl import (
    CACHE_TTL_ANALYSIS,
    CACHE_TTL_PORTFOLIO,
    CACHE_TTL_REALTIME,
    CACHE_TTL_REFERENCE,
    CACHE_TTL_STANDARD,
    CACHE_TTL_STATIC,
)

# ---------------------------------------------------------------------------
# Value correctness
# ---------------------------------------------------------------------------

ALL_TTLS = [
    ("CACHE_TTL_REALTIME", CACHE_TTL_REALTIME, 60),
    ("CACHE_TTL_STANDARD", CACHE_TTL_STANDARD, 300),
    ("CACHE_TTL_ANALYSIS", CACHE_TTL_ANALYSIS, 600),
    ("CACHE_TTL_PORTFOLIO", CACHE_TTL_PORTFOLIO, 1800),
    ("CACHE_TTL_STATIC", CACHE_TTL_STATIC, 3600),
    ("CACHE_TTL_REFERENCE", CACHE_TTL_REFERENCE, 86400),
]


@pytest.mark.parametrize("name,actual,expected", ALL_TTLS, ids=[t[0] for t in ALL_TTLS])
def test_ttl_value(name, actual, expected):
    assert actual == expected, f"{name} should be {expected}"


@pytest.mark.parametrize("name,actual,_", ALL_TTLS, ids=[t[0] for t in ALL_TTLS])
def test_ttl_is_int(name, actual, _):
    assert isinstance(actual, int), f"{name} should be int"


@pytest.mark.parametrize("name,actual,_", ALL_TTLS, ids=[t[0] for t in ALL_TTLS])
def test_ttl_positive(name, actual, _):
    assert actual > 0, f"{name} should be positive"


# ---------------------------------------------------------------------------
# Ordering — faster-changing data should have shorter TTL
# ---------------------------------------------------------------------------


def test_realtime_less_than_standard():
    assert CACHE_TTL_REALTIME < CACHE_TTL_STANDARD


def test_standard_less_than_analysis():
    assert CACHE_TTL_STANDARD < CACHE_TTL_ANALYSIS


def test_analysis_less_than_portfolio():
    assert CACHE_TTL_ANALYSIS < CACHE_TTL_PORTFOLIO


def test_portfolio_less_than_static():
    assert CACHE_TTL_PORTFOLIO < CACHE_TTL_STATIC


def test_static_less_than_reference():
    assert CACHE_TTL_STATIC < CACHE_TTL_REFERENCE


def test_ordering_chain():
    """Full ascending chain: realtime < standard < analysis < portfolio < static < reference."""
    chain = [
        CACHE_TTL_REALTIME,
        CACHE_TTL_STANDARD,
        CACHE_TTL_ANALYSIS,
        CACHE_TTL_PORTFOLIO,
        CACHE_TTL_STATIC,
        CACHE_TTL_REFERENCE,
    ]
    for i in range(len(chain) - 1):
        assert chain[i] < chain[i + 1]


# ---------------------------------------------------------------------------
# Human-readable sanity checks (seconds → minutes/hours)
# ---------------------------------------------------------------------------


def test_realtime_is_one_minute():
    assert CACHE_TTL_REALTIME == 1 * 60


def test_standard_is_five_minutes():
    assert CACHE_TTL_STANDARD == 5 * 60


def test_analysis_is_ten_minutes():
    assert CACHE_TTL_ANALYSIS == 10 * 60


def test_portfolio_is_thirty_minutes():
    assert CACHE_TTL_PORTFOLIO == 30 * 60


def test_static_is_one_hour():
    assert CACHE_TTL_STATIC == 1 * 3600


def test_reference_is_twenty_four_hours():
    assert CACHE_TTL_REFERENCE == 24 * 3600
