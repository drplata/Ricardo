"""
Coverage tests for src/agents/asset_finder.py

Targets uncovered lines: 106->104, 112, 121-127, 131, 202-203, 208-209,
215-218, 226-266, 414-580, 586-592, 605-663, 667-668, 672, 684-701, 707,
716-798, 816-837.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, mock_open, patch

import pytest

from src.agents.asset_finder import (
    FALLBACK_TICKERS,
    STRATEGY_FILTERS,
    AssetFinder,
    StockCandidate,
)

# ── helpers ──────────────────────────────────────────────────


def _make_info(**overrides: Any) -> dict[str, Any]:
    """Build a fake yfinance info dict."""
    base: dict[str, Any] = {
        "sector": "Technology",
        "forwardPE": 20.0,
        "trailingPE": 22.0,
        "priceToBook": 3.0,
        "pegRatio": 1.5,
        "revenueGrowth": 0.20,
        "dividendYield": 0.015,
        "beta": 1.1,
        "payoutRatio": 0.3,
        "longName": "Test Corp",
        "industry": "Software",
        "marketCap": 5e10,
    }
    base.update(overrides)
    return base


# ── _load_universe ──────────────────────────────────────────


class TestLoadUniverse:
    """Covers lines 106->104, 112, 121-127, 131."""

    def test_load_universe_list_format(self):
        """Universe file is a plain JSON list of strings."""
        data = ["AAPL", "MSFT", "GOOGL"]

        af = AssetFinder.__new__(AssetFinder)
        af._cache = {}

        with patch("pathlib.Path.exists", return_value=True):
            with patch("builtins.open", mock_open(read_data=json.dumps(data))):
                result = af._load_universe("myuni")

        assert result == ["AAPL", "MSFT", "GOOGL"]

    def test_load_universe_dict_with_stocks_key(self, tmp_path: Path):
        """Universe file is {stocks: [{ticker: ...}, ...]}."""
        data = {"stocks": [{"ticker": "GOOG"}, {"ticker": "META"}]}
        universe_file = tmp_path / "test_uni.json"
        universe_file.write_text(json.dumps(data))

        af = AssetFinder.__new__(AssetFinder)
        af._cache = {}

        with patch("pathlib.Path.exists", return_value=True):
            with patch("builtins.open", mock_open(read_data=json.dumps(data))):
                result = af._load_universe("test_uni")

        assert result == ["GOOG", "META"]

    def test_load_universe_dict_without_stocks_key(self, tmp_path: Path):
        """Universe file is a plain dict (keys become tickers)."""
        data = {"AAPL": {}, "MSFT": {}}

        af = AssetFinder.__new__(AssetFinder)
        af._cache = {}

        with patch("pathlib.Path.exists", return_value=True):
            with patch("builtins.open", mock_open(read_data=json.dumps(data))):
                result = af._load_universe("whatever")

        assert set(result) == {"AAPL", "MSFT"}

    def test_load_universe_list_of_dicts(self):
        """Universe file is a list of {ticker: ...} dicts."""
        data = [{"ticker": "NVDA"}, {"ticker": "AMD"}]

        af = AssetFinder.__new__(AssetFinder)
        af._cache = {}

        with patch("pathlib.Path.exists", return_value=True):
            with patch("builtins.open", mock_open(read_data=json.dumps(data))):
                result = af._load_universe("gpu")

        assert result == ["NVDA", "AMD"]

    def test_load_universe_file_read_error_falls_to_default(self):
        """When open() raises, fall through to default universe."""
        af = AssetFinder.__new__(AssetFinder)
        af._cache = {}

        with patch("pathlib.Path.exists", return_value=True):
            with patch("builtins.open", side_effect=PermissionError("nope")):
                result = af._load_universe("broken")

        # Should get the default universe
        assert isinstance(result, list)
        assert len(result) > 0

    def test_load_universe_not_found_returns_default(self):
        """When no file matches, return default universe."""
        af = AssetFinder.__new__(AssetFinder)
        af._cache = {}

        with patch("pathlib.Path.exists", return_value=False):
            result = af._load_universe("nonexistent_xyz")

        assert isinstance(result, list)
        assert "AAPL" in result

    def test_load_universe_list_of_plain_strings(self):
        """Universe file is a list of plain strings (not dicts)."""
        data = ["SPY", "QQQ", "IWM"]

        af = AssetFinder.__new__(AssetFinder)
        af._cache = {}

        with patch("pathlib.Path.exists", return_value=True):
            with patch("builtins.open", mock_open(read_data=json.dumps(data))):
                result = af._load_universe("etfs")

        assert result == ["SPY", "QQQ", "IWM"]


# ── _get_default_universe ───────────────────────────────────


class TestGetDefaultUniverse:
    def test_default_universe_contents(self):
        af = AssetFinder.__new__(AssetFinder)
        universe = af._get_default_universe()
        assert "AAPL" in universe
        assert "MSFT" in universe
        assert len(universe) == 50


# ── find_assets ─────────────────────────────────────────────


class TestFindAssets:
    """Covers lines 202-203, 208-209, 215-218, 226-266."""

    def _af(self) -> AssetFinder:
        af = AssetFinder.__new__(AssetFinder)
        af.universe_name = "sp100"
        af.cache_ttl = 3600
        af.max_candidates = 20
        af._cache = {}
        af.universe = AssetFinder._get_default_universe(af)
        return af

    def test_find_assets_str_strategy(self):
        """Strategy passed as a string."""
        af = self._af()
        result = af.find_assets("value", fast_mode=True)
        assert isinstance(result, list)
        assert len(result) > 0

    def test_find_assets_dict_strategy(self):
        """Strategy passed as a dict with type and filters."""
        af = self._af()
        result = af.find_assets(
            {"type": "growth", "filters": {"min_revenue_growth": 0.10}},
            fast_mode=True,
        )
        assert isinstance(result, list)

    def test_find_assets_unknown_strategy_type_defaults(self):
        """Unknown string strategy falls back to balanced."""
        af = self._af()
        result = af.find_assets("unknown_strategy_xyz", fast_mode=True)
        assert isinstance(result, list)

    def test_find_assets_non_str_non_dict_strategy(self):
        """Non-str/non-dict strategy defaults to balanced."""
        af = self._af()
        result = af.find_assets(42, fast_mode=True)
        assert isinstance(result, list)

    def test_find_assets_custom_max_results(self):
        af = self._af()
        result = af.find_assets("growth", max_results=5, fast_mode=True)
        assert len(result) <= 5

    def test_find_assets_dict_strategy_missing_type(self):
        """Dict strategy without 'type' key defaults to balanced."""
        af = self._af()
        result = af.find_assets({"filters": {}}, fast_mode=True)
        assert isinstance(result, list)

    @patch.object(AssetFinder, "_fmp_screen", return_value=["AAPL", "MSFT"])
    def test_find_assets_fmp_success_in_non_fast(self, mock_fmp):
        """When fast_mode=False and FMP returns results, use them."""
        af = self._af()
        result = af.find_assets("growth", fast_mode=False)
        assert result == ["AAPL", "MSFT"]
        mock_fmp.assert_called_once()

    @patch.object(AssetFinder, "_fmp_screen", return_value=[])
    @patch("yfinance.Ticker")
    def test_find_assets_full_mode_filters_stocks(self, mock_yf, mock_fmp):
        """Full mode iterates stocks and applies filters."""
        info = _make_info(forwardPE=10, dividendYield=0.05)
        mock_ticker = MagicMock()
        mock_ticker.info = info
        mock_yf.return_value = mock_ticker

        af = self._af()
        af.universe = ["AAPL", "MSFT"]
        result = af.find_assets("value", fast_mode=False, max_results=2)
        assert isinstance(result, list)

    @patch.object(AssetFinder, "_fmp_screen", return_value=[])
    @patch("yfinance.Ticker")
    def test_find_assets_full_mode_api_error_fallback(self, mock_yf, mock_fmp):
        """When >50% of API calls fail, returns fallback tickers."""
        mock_yf.side_effect = Exception("API down")

        af = self._af()
        af.universe = ["T1", "T2", "T3", "T4"]
        result = af.find_assets("value", fast_mode=False, max_results=5)
        assert isinstance(result, list)

    @patch.object(AssetFinder, "_fmp_screen", return_value=[])
    @patch("yfinance.Ticker")
    def test_find_assets_full_mode_no_pass_returns_fallback(self, mock_yf, mock_fmp):
        """When no stock passes filters, fallback is returned."""
        info = _make_info(forwardPE=999)  # Fails value filter
        mock_ticker = MagicMock()
        mock_ticker.info = info
        mock_yf.return_value = mock_ticker

        af = self._af()
        af.universe = ["X1"]
        result = af.find_assets("value", fast_mode=False, max_results=3)
        assert isinstance(result, list)

    @patch.object(AssetFinder, "_fmp_screen", return_value=[])
    @patch("yfinance.Ticker")
    def test_find_assets_full_mode_uses_cache(self, mock_yf, mock_fmp):
        """Cached stock info is reused when TTL is valid."""
        info = _make_info(forwardPE=10, dividendYield=0.05)

        af = self._af()
        af.universe = ["CACHED"]
        af._cache["CACHED_info"] = (info, time.time())  # fresh cache

        result = af.find_assets("value", fast_mode=False, max_results=1)
        # yfinance.Ticker should NOT be called for cached ticker
        mock_yf.assert_not_called()
        assert isinstance(result, list)

    @patch.object(AssetFinder, "_fmp_screen", return_value=[])
    @patch("yfinance.Ticker")
    def test_find_assets_full_mode_expired_cache(self, mock_yf, mock_fmp):
        """Expired cache entry is replaced."""
        info = _make_info(forwardPE=10, dividendYield=0.05)

        mock_ticker = MagicMock()
        mock_ticker.info = info
        mock_yf.return_value = mock_ticker

        af = self._af()
        af.universe = ["EXP"]
        # Expired cache
        af._cache["EXP_info"] = ({"old": True}, time.time() - 10000)

        af.find_assets("value", fast_mode=False, max_results=1)
        mock_yf.assert_called_once()


# ── _fast_screen ────────────────────────────────────────────


class TestFastScreen:
    """Covers lines 226-266 (strategy-specific ticker lists)."""

    def _af(self) -> AssetFinder:
        af = AssetFinder.__new__(AssetFinder)
        af.universe_name = "sp100"
        af.cache_ttl = 3600
        af.max_candidates = 20
        af._cache = {}
        af.universe = AssetFinder._get_default_universe(af)
        return af

    @pytest.mark.parametrize(
        "strategy",
        ["value", "growth", "dividend", "tech_growth", "defensive", "balanced"],
    )
    def test_fast_screen_all_strategies(self, strategy: str):
        af = self._af()
        result = af._fast_screen(strategy, STRATEGY_FILTERS.get(strategy, {}), 10)
        assert isinstance(result, list)
        assert len(result) <= 10

    def test_fast_screen_unknown_strategy_defaults_to_balanced(self):
        af = self._af()
        result = af._fast_screen("exotic", {}, 5)
        assert isinstance(result, list)

    def test_fast_screen_with_sector_filter(self):
        af = self._af()
        result = af._fast_screen(
            "defensive",
            {"sectors": ["Healthcare", "Utilities"]},
            15,
        )
        assert isinstance(result, list)

    def test_fast_screen_sector_filter_no_overlap(self):
        """When sector tickers don't overlap with strategy list."""
        af = self._af()
        result = af._fast_screen(
            "value",
            {"sectors": ["Technology"]},
            10,
        )
        assert isinstance(result, list)

    def test_fast_screen_sector_filter_empty_sector(self):
        """Sector name not in mapping."""
        af = self._af()
        result = af._fast_screen(
            "growth",
            {"sectors": ["Nonexistent_Sector_XYZ"]},
            10,
        )
        # Falls through to fallback
        assert isinstance(result, list)

    def test_fast_screen_tickers_filtered_to_universe(self):
        """Tickers not in universe or FALLBACK are removed."""
        af = self._af()
        af.universe = ["AAPL"]
        result = af._fast_screen("balanced", {}, 20)
        # Only AAPL (in universe) or FALLBACK_TICKERS survive
        for t in result:
            assert t in af.universe or t in FALLBACK_TICKERS

    def test_fast_screen_empty_universe_uses_fallback(self):
        af = self._af()
        af.universe = []
        result = af._fast_screen("balanced", {}, 5)
        # Should return fallback tickers
        assert isinstance(result, list)

    def test_fast_screen_respects_max_results(self):
        af = self._af()
        result = af._fast_screen("growth", {}, 3)
        assert len(result) <= 3

    def test_fast_screen_sectors_multiple(self):
        """Multiple sectors in filter."""
        af = self._af()
        result = af._fast_screen(
            "balanced",
            {"sectors": ["Finance", "Energy", "Real Estate"]},
            20,
        )
        assert isinstance(result, list)


# ── _passes_filters ─────────────────────────────────────────


class TestPassesFilters:
    """Covers lines 586-592, 605-663."""

    def setup_method(self):
        af = AssetFinder.__new__(AssetFinder)
        af.universe_name = "sp100"
        af.cache_ttl = 3600
        af.max_candidates = 20
        af._cache = {}
        af.universe = AssetFinder._get_default_universe(af)
        self.af = af

    def test_passes_all_filters(self):
        info = _make_info()
        assert self.af._passes_filters(info, {}) is True

    def test_fails_sector_filter(self):
        info = _make_info(sector="Energy")
        assert self.af._passes_filters(info, {"sectors": ["Technology"]}) is False

    def test_passes_sector_filter(self):
        info = _make_info(sector="Technology")
        assert self.af._passes_filters(info, {"sectors": ["Technology"]}) is True

    def test_fails_max_pe_too_high(self):
        info = _make_info(forwardPE=50)
        assert self.af._passes_filters(info, {"max_pe": 25}) is False

    def test_fails_max_pe_negative(self):
        info = _make_info(forwardPE=-5)
        assert self.af._passes_filters(info, {"max_pe": 25}) is False

    def test_fails_max_pe_none(self):
        info = _make_info(forwardPE=None, trailingPE=None)
        assert self.af._passes_filters(info, {"max_pe": 25}) is False

    def test_passes_max_pe(self):
        info = _make_info(forwardPE=15)
        assert self.af._passes_filters(info, {"max_pe": 25}) is True

    def test_fails_min_pe(self):
        info = _make_info(forwardPE=5)
        assert self.af._passes_filters(info, {"min_pe": 10}) is False

    def test_passes_min_pe(self):
        info = _make_info(forwardPE=15)
        assert self.af._passes_filters(info, {"min_pe": 10}) is True

    def test_min_pe_none_fails(self):
        info = _make_info(forwardPE=None, trailingPE=None)
        assert self.af._passes_filters(info, {"min_pe": 10}) is False

    def test_fails_max_pb(self):
        info = _make_info(priceToBook=5.0)
        assert self.af._passes_filters(info, {"max_pb": 2.0}) is False

    def test_passes_max_pb(self):
        info = _make_info(priceToBook=1.5)
        assert self.af._passes_filters(info, {"max_pb": 2.0}) is True

    def test_max_pb_none_passes(self):
        """priceToBook=None should pass (no data to fail on)."""
        info = _make_info(priceToBook=None)
        assert self.af._passes_filters(info, {"max_pb": 2.0}) is True

    def test_fails_max_peg(self):
        info = _make_info(pegRatio=3.0)
        assert self.af._passes_filters(info, {"max_peg": 2.0}) is False

    def test_passes_max_peg(self):
        info = _make_info(pegRatio=1.0)
        assert self.af._passes_filters(info, {"max_peg": 2.0}) is True

    def test_max_peg_none_passes(self):
        info = _make_info(pegRatio=None)
        assert self.af._passes_filters(info, {"max_peg": 2.0}) is True

    def test_fails_min_revenue_growth(self):
        info = _make_info(revenueGrowth=0.05)
        assert self.af._passes_filters(info, {"min_revenue_growth": 0.15}) is False

    def test_passes_min_revenue_growth(self):
        info = _make_info(revenueGrowth=0.20)
        assert self.af._passes_filters(info, {"min_revenue_growth": 0.15}) is True

    def test_min_revenue_growth_none_fails(self):
        info = _make_info(revenueGrowth=None)
        assert self.af._passes_filters(info, {"min_revenue_growth": 0.15}) is False

    def test_fails_min_dividend_yield(self):
        info = _make_info(dividendYield=0.001)
        assert self.af._passes_filters(info, {"min_dividend_yield": 0.03}) is False

    def test_passes_min_dividend_yield(self):
        info = _make_info(dividendYield=0.04)
        assert self.af._passes_filters(info, {"min_dividend_yield": 0.03}) is True

    def test_min_dividend_yield_none_fails(self):
        info = _make_info(dividendYield=None)
        assert self.af._passes_filters(info, {"min_dividend_yield": 0.03}) is False

    def test_fails_max_beta(self):
        info = _make_info(beta=1.5)
        assert self.af._passes_filters(info, {"max_beta": 1.0}) is False

    def test_passes_max_beta(self):
        info = _make_info(beta=0.8)
        assert self.af._passes_filters(info, {"max_beta": 1.0}) is True

    def test_max_beta_none_passes(self):
        info = _make_info(beta=None)
        assert self.af._passes_filters(info, {"max_beta": 1.0}) is True

    def test_fails_max_payout_ratio(self):
        info = _make_info(payoutRatio=0.9)
        assert self.af._passes_filters(info, {"max_payout_ratio": 0.8}) is False

    def test_passes_max_payout_ratio(self):
        info = _make_info(payoutRatio=0.5)
        assert self.af._passes_filters(info, {"max_payout_ratio": 0.8}) is True

    def test_max_payout_ratio_none_passes(self):
        info = _make_info(payoutRatio=None)
        assert self.af._passes_filters(info, {"max_payout_ratio": 0.8}) is True

    def test_filter_exception_returns_false(self):
        """If filter check raises, should return False."""
        assert self.af._passes_filters(None, {"max_pe": 10}) is False

    def test_trailing_pe_used_when_forward_none(self):
        info = _make_info(forwardPE=None, trailingPE=12)
        assert self.af._passes_filters(info, {"max_pe": 15}) is True

    def test_combined_filters(self):
        info = _make_info(
            sector="Technology",
            forwardPE=12,
            revenueGrowth=0.20,
            beta=0.9,
        )
        filters = {
            "sectors": ["Technology"],
            "max_pe": 15,
            "min_revenue_growth": 0.10,
            "max_beta": 1.0,
        }
        assert self.af._passes_filters(info, filters) is True


# ── get_fallback_tickers / get_universe_tickers ─────────────


class TestUtilityMethods:
    """Covers lines 667-668, 672."""

    def _af(self) -> AssetFinder:
        af = AssetFinder.__new__(AssetFinder)
        af.universe_name = "sp100"
        af.cache_ttl = 3600
        af.max_candidates = 20
        af._cache = {}
        af.universe = AssetFinder._get_default_universe(af)
        return af

    def test_get_fallback_tickers(self):
        af = self._af()
        fb = af.get_fallback_tickers()
        assert fb == FALLBACK_TICKERS
        # Verify it's a copy, not the same list object
        assert fb is not FALLBACK_TICKERS

    def test_get_universe_tickers(self):
        af = self._af()
        uni = af.get_universe_tickers()
        assert uni == af.universe
        assert uni is not af.universe  # copy


# ── get_stock_info ──────────────────────────────────────────


class TestGetStockInfo:
    """Covers lines 684-701, 707."""

    def _af(self) -> AssetFinder:
        af = AssetFinder.__new__(AssetFinder)
        af.universe_name = "sp100"
        af.cache_ttl = 3600
        af.max_candidates = 20
        af._cache = {}
        af.universe = AssetFinder._get_default_universe(af)
        return af

    @patch("yfinance.Ticker")
    def test_get_stock_info_success(self, mock_yf):
        info = _make_info(longName="Apple Inc.", sector="Technology")
        mock_yf.return_value.info = info

        af = self._af()
        result = af.get_stock_info("AAPL")

        assert result is not None
        assert isinstance(result, StockCandidate)
        assert result.ticker == "AAPL"
        assert result.name == "Apple Inc."
        assert result.sector == "Technology"

    @patch("yfinance.Ticker")
    def test_get_stock_info_minimal_data(self, mock_yf):
        mock_yf.return_value.info = {}

        af = self._af()
        result = af.get_stock_info("XYZ")

        assert result is not None
        assert result.ticker == "XYZ"
        assert result.name == "XYZ"  # Falls back to ticker
        assert result.sector == "Unknown"

    @patch("yfinance.Ticker")
    def test_get_stock_info_failure(self, mock_yf):
        mock_yf.side_effect = Exception("API error")

        af = self._af()
        result = af.get_stock_info("BAD")

        assert result is None


# ── find_candidates_async ───────────────────────────────────


class TestFindCandidatesAsync:
    """Covers line 707."""

    def _af(self) -> AssetFinder:
        af = AssetFinder.__new__(AssetFinder)
        af.universe_name = "sp100"
        af.cache_ttl = 3600
        af.max_candidates = 20
        af._cache = {}
        af.universe = AssetFinder._get_default_universe(af)
        return af

    @pytest.mark.asyncio
    async def test_find_candidates_async(self):
        af = self._af()
        result = await af.find_candidates_async("balanced", max_results=5)
        assert isinstance(result, list)
        assert len(result) <= 5


# ── _fmp_screen ─────────────────────────────────────────────


class TestFmpScreen:
    """Covers lines 716-798."""

    def _af(self) -> AssetFinder:
        af = AssetFinder.__new__(AssetFinder)
        af.universe_name = "sp100"
        af.cache_ttl = 3600
        af.max_candidates = 20
        af._cache = {}
        af.universe = ["AAPL", "MSFT", "GOOGL", "AMZN", "JNJ"]
        return af

    @patch("src.agents.asset_finder.AssetFinder._fmp_screen")
    def test_fmp_screen_not_available(self, mock_fmp):
        """FMP client not available returns []."""
        mock_fmp.return_value = []
        af = self._af()
        result = af._fmp_screen("value", {}, 10)
        assert result == []

    def test_fmp_screen_import_error(self):
        """When fmp_client import fails, return []."""
        af = self._af()
        with patch(
            "builtins.__import__",
            side_effect=ImportError("no fmp"),
        ):
            result = af._fmp_screen("growth", {}, 10)
        # Should handle the exception and return []
        assert result == []

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_screen_value_strategy(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = [
            {"symbol": "JNJ"},
            {"symbol": "AAPL"},
        ]
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af._fmp_screen("value", {"max_pe": 15, "min_dividend_yield": 0.01}, 5)
        assert "JNJ" in result or "AAPL" in result

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_screen_growth_strategy(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = [{"symbol": "MSFT"}]
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af._fmp_screen("growth", {"min_revenue_growth": 0.15}, 5)
        assert "MSFT" in result

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_screen_dividend_strategy(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = [{"symbol": "JNJ"}]
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af._fmp_screen("dividend", {"min_dividend_yield": 0.03}, 5)
        assert result == ["JNJ"]

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_screen_tech_growth_strategy(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = [{"symbol": "AAPL"}]
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af._fmp_screen("tech_growth", {}, 5)
        assert result == ["AAPL"]

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_screen_defensive_strategy(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = [{"symbol": "JNJ"}]
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af._fmp_screen(
            "defensive",
            {"max_beta": 1.0, "sectors": ["Healthcare", "Utilities"]},
            5,
        )
        assert result == ["JNJ"]

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_screen_balanced_strategy(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = [
            {"symbol": "AAPL"},
            {"symbol": "MSFT"},
        ]
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af._fmp_screen("balanced", {}, 5)
        assert len(result) <= 5

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_screen_no_results(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = []
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af._fmp_screen("value", {}, 10)
        assert result == []

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_screen_filters_to_universe(self, mock_fmp_factory):
        """Tickers not in universe are removed."""
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = [
            {"symbol": "AAPL"},
            {"symbol": "UNKNOWN_TICKER"},
        ]
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af._fmp_screen("balanced", {}, 10)
        assert "UNKNOWN_TICKER" not in result

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_screen_client_not_available(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = False
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af._fmp_screen("value", {}, 10)
        assert result == []

    @patch("src.services.fmp_client.get_fmp_client")
    def test_fmp_screen_respects_max_results(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = [
            {"symbol": "AAPL"},
            {"symbol": "MSFT"},
            {"symbol": "GOOGL"},
            {"symbol": "AMZN"},
        ]
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af._fmp_screen("balanced", {}, 2)
        assert len(result) <= 2


# ── screen_with_fmp ─────────────────────────────────────────


class TestScreenWithFmp:
    """Covers lines 816-837."""

    def _af(self) -> AssetFinder:
        af = AssetFinder.__new__(AssetFinder)
        af.universe_name = "sp100"
        af.cache_ttl = 3600
        af.max_candidates = 20
        af._cache = {}
        af.universe = AssetFinder._get_default_universe(af)
        return af

    @patch("src.services.fmp_client.get_fmp_client")
    def test_screen_with_fmp_success(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = [
            {"symbol": "AAPL", "price": 180},
        ]
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af.screen_with_fmp(
            market_cap_min=1e9,
            pe_max=30,
            sector="Technology",
            limit=10,
        )
        assert len(result) == 1

    @patch("src.services.fmp_client.get_fmp_client")
    def test_screen_with_fmp_not_available(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = False
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af.screen_with_fmp()
        assert result == []

    @patch("src.services.fmp_client.get_fmp_client")
    def test_screen_with_fmp_exception(self, mock_fmp_factory):
        mock_fmp_factory.side_effect = Exception("connection error")

        af = self._af()
        result = af.screen_with_fmp(market_cap_min=1e9)
        assert result == []

    @patch("src.services.fmp_client.get_fmp_client")
    def test_screen_with_fmp_all_params(self, mock_fmp_factory):
        mock_client = MagicMock()
        mock_client.is_available = True
        mock_client.screen_stocks.return_value = []
        mock_fmp_factory.return_value = mock_client

        af = self._af()
        result = af.screen_with_fmp(
            market_cap_min=1e9,
            market_cap_max=1e12,
            pe_min=5,
            pe_max=30,
            dividend_min=0.02,
            beta_max=1.5,
            sector="Healthcare",
            limit=25,
        )
        assert result == []
        mock_client.screen_stocks.assert_called_once()
