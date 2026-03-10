"""Tests for src/agents/asset_finder – StockCandidate, STRATEGY_FILTERS, AssetFinder init."""

from __future__ import annotations

from src.agents.asset_finder import (
    FALLBACK_TICKERS,
    STOCK_INFO_CACHE_TTL,
    STRATEGY_FILTERS,
    AssetFinder,
    StockCandidate,
)

# ── Constants ────────────────────────────────────────────────


class TestConstants:
    def test_cache_ttl(self):
        assert STOCK_INFO_CACHE_TTL == 900

    def test_fallback_tickers_non_empty(self):
        assert len(FALLBACK_TICKERS) >= 5
        assert "AAPL" in FALLBACK_TICKERS
        assert "MSFT" in FALLBACK_TICKERS


# ── STRATEGY_FILTERS ─────────────────────────────────────────


class TestStrategyFilters:
    def test_value_strategy(self):
        f = STRATEGY_FILTERS["value"]
        assert "max_pe" in f
        assert f["max_pe"] == 15

    def test_growth_strategy(self):
        f = STRATEGY_FILTERS["growth"]
        assert "min_revenue_growth" in f
        assert f["min_revenue_growth"] == 0.15

    def test_dividend_strategy(self):
        f = STRATEGY_FILTERS["dividend"]
        assert f["min_dividend_yield"] == 0.03

    def test_tech_growth_has_sector(self):
        f = STRATEGY_FILTERS["tech_growth"]
        assert "Technology" in f["sectors"]

    def test_defensive_sectors(self):
        f = STRATEGY_FILTERS["defensive"]
        assert "Healthcare" in f["sectors"]
        assert "Utilities" in f["sectors"]

    def test_balanced_exists(self):
        f = STRATEGY_FILTERS["balanced"]
        assert "max_pe" in f

    def test_all_strategies_present(self):
        expected = {"value", "growth", "dividend", "tech_growth", "defensive", "balanced"}
        assert expected.issubset(set(STRATEGY_FILTERS.keys()))


# ── StockCandidate ───────────────────────────────────────────


class TestStockCandidate:
    def test_creation(self):
        sc = StockCandidate(
            ticker="AAPL",
            name="Apple Inc.",
            sector="Technology",
            industry="Consumer Electronics",
            market_cap=3e12,
            forward_pe=30.0,
            revenue_growth=0.08,
            dividend_yield=0.005,
            beta=1.2,
        )
        assert sc.ticker == "AAPL"
        assert sc.market_cap == 3e12

    def test_optional_none(self):
        sc = StockCandidate(
            ticker="X",
            name="",
            sector="",
            industry="",
            market_cap=0,
            forward_pe=None,
            revenue_growth=None,
            dividend_yield=None,
            beta=None,
        )
        assert sc.forward_pe is None
        assert sc.beta is None

    def test_to_dict(self):
        sc = StockCandidate(
            ticker="MSFT",
            name="Microsoft",
            sector="Tech",
            industry="Software",
            market_cap=2.5e12,
            forward_pe=35.0,
            revenue_growth=0.12,
            dividend_yield=0.008,
            beta=0.95,
        )
        d = sc.to_dict()
        assert d["ticker"] == "MSFT"
        assert d["market_cap"] == 2.5e12
        assert d["beta"] == 0.95
        assert len(d) == 9  # all fields


# ── AssetFinder init ─────────────────────────────────────────


class TestAssetFinderInit:
    def test_defaults(self):
        af = AssetFinder()
        assert af.universe_name == "sp100"
        assert af.cache_ttl == 3600
        assert af.max_candidates == 20
        assert len(af.universe) > 0

    def test_custom_universe_name(self):
        af = AssetFinder(universe="sp500")
        assert af.universe_name == "sp500"

    def test_custom_candidates(self):
        af = AssetFinder(max_candidates=50)
        assert af.max_candidates == 50

    def test_cache_starts_empty(self):
        af = AssetFinder()
        assert af._cache == {}

    def test_default_universe_has_items(self):
        af = AssetFinder()
        assert isinstance(af.universe, list)
        assert len(af.universe) > 0
        # Universe items may be dicts (from JSON) or strings
        item = af.universe[0]
        if isinstance(item, dict):
            # dict format should have a ticker key
            assert "ticker" in item or "symbol" in item
        else:
            assert isinstance(item, str)
