"""Tests for src/api/routes/search.py — global search API.

Covers: _search_pages, _search_tickers, _search_strategies, SearchResultItem,
UnifiedSearchResponse schemas, and the global_search endpoint.
"""

import pytest

from src.api.routes.search import (
    _PAGES,
    _search_pages,
    _search_tickers,
)
from src.api.schemas.misc_schemas import SearchResultItem, UnifiedSearchResponse

# ============================================================================
# Schema tests
# ============================================================================


class TestSearchResultItem:
    def test_valid_item(self):
        item = SearchResultItem(type="ticker", title="AAPL", href="/analysis?symbol=AAPL")
        assert item.type == "ticker"
        assert item.title == "AAPL"
        assert item.subtitle is None
        assert item.icon is None

    def test_with_optional_fields(self):
        item = SearchResultItem(
            type="page", title="Dashboard", href="/dashboard", subtitle="Home", icon="House"
        )
        assert item.subtitle == "Home"
        assert item.icon == "House"

    def test_extra_fields_forbidden(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            SearchResultItem(type="t", title="t", href="/t", extra_field="bad")


class TestUnifiedSearchResponse:
    def test_empty_response(self):
        r = UnifiedSearchResponse(query="test")
        assert r.query == "test"
        assert r.tickers == []
        assert r.strategies == []
        assert r.pages == []

    def test_with_results(self):
        item = SearchResultItem(type="page", title="Dashboard", href="/dashboard")
        r = UnifiedSearchResponse(query="dash", pages=[item])
        assert len(r.pages) == 1
        assert r.pages[0].title == "Dashboard"


# ============================================================================
# _search_pages
# ============================================================================


class TestSearchPages:
    def test_finds_dashboard(self):
        results = _search_pages("dashboard")
        assert any(r.title == "Dashboard" for r in results)

    def test_finds_by_href(self):
        results = _search_pages("watchlist")
        assert any(r.href == "/watchlist" for r in results)

    def test_case_insensitive(self):
        results = _search_pages("portfolio")
        assert any("Portfolios" in r.title for r in results)

    def test_no_match(self):
        results = _search_pages("zzzznotapage")
        assert results == []

    def test_max_5_results(self):
        # "a" appears in many page titles
        results = _search_pages("a")
        assert len(results) <= 5

    @pytest.mark.parametrize(
        "query,expected_title",
        [
            ("dashboard", "Dashboard"),
            ("news", "News"),
            ("alert", "Alerts"),
            ("crypto", "Crypto"),
            ("billing", "Billing"),
            ("setting", "Settings"),
            ("portfolio", "Portfolios"),
            ("trading", "Trading"),
            ("stress", "Stress Test"),
            ("learn", "Learn"),
            ("broker", "Broker Connections"),
            ("export", "Data Export"),
        ],
    )
    def test_finds_each_page(self, query, expected_title):
        results = _search_pages(query)
        titles = [r.title for r in results]
        assert expected_title in titles

    def test_all_results_are_page_type(self):
        results = _search_pages("a")
        for r in results:
            assert r.type == "page"

    def test_pages_index_not_empty(self):
        assert len(_PAGES) > 10


# ============================================================================
# _search_tickers
# ============================================================================


class TestSearchTickers:
    @pytest.mark.parametrize("query", ["aapl", "MSFT", "goog", "Tsla", "a"])
    def test_valid_ticker_query(self, query):
        results = _search_tickers(query)
        assert len(results) == 1
        assert results[0].type == "ticker"
        assert results[0].title == query.upper().strip()

    @pytest.mark.parametrize(
        "query",
        [
            "123",
            "TOOLONG",
            "",
            "AB12",
            "!@#",
            "A B",
            "ABCDEF",
        ],
    )
    def test_invalid_ticker_query(self, query):
        results = _search_tickers(query)
        assert results == []

    def test_href_contains_symbol(self):
        results = _search_tickers("aapl")
        assert "AAPL" in results[0].href

    def test_has_subtitle(self):
        results = _search_tickers("aapl")
        assert results[0].subtitle == "View analysis"

    def test_has_icon(self):
        results = _search_tickers("msft")
        assert results[0].icon == "ChartLine"
