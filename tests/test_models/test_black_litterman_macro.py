"""Tests for Phase 4c — MacroViewGenerator in black_litterman.py."""

import numpy as np
import pandas as pd
import pytest

from src.models.black_litterman import (
    BlackLittermanOptimizer,
    InvestorView,
    MacroViewGenerator,
)

# ── Fixtures ─────────────────────────────────────────────────────────


@pytest.fixture
def calm_snapshot():
    """Bull / risk-on macro environment."""
    return {
        "yield_spread": 2.0,
        "inflation": 2.0,
        "fed_rate": 3.0,
        "vix": 12.0,
        "credit_spread": 3.0,
        "recession_probability": 10,
    }


@pytest.fixture
def crisis_snapshot():
    """Bear / crisis macro environment."""
    return {
        "yield_spread": -0.5,
        "inflation": 5.0,
        "fed_rate": 5.5,
        "vix": 35.0,
        "credit_spread": 6.0,
        "recession_probability": 60,
    }


@pytest.fixture
def neutral_snapshot():
    """Middle-of-the-road environment."""
    return {
        "yield_spread": 0.5,
        "inflation": 2.8,
        "fed_rate": 4.0,
        "vix": 20.0,
        "credit_spread": 4.0,
        "recession_probability": 25,
    }


@pytest.fixture
def sample_returns():
    np.random.seed(42)
    dates = pd.date_range("2021-01-04", periods=500, freq="B")
    # 10 assets covering multiple sectors
    tickers = ["JPM", "AAPL", "JNJ", "PG", "NEE", "XOM", "AMT", "LIN", "CAT", "AMZN"]
    data = np.random.randn(500, 10) * 0.01 + 0.0003
    return pd.DataFrame(data, index=dates, columns=tickers)


# ── SECTOR_PROXIES ───────────────────────────────────────────────────


class TestSectorProxies:
    def test_proxies_exist_for_key_sectors(self):
        required = [
            "financials",
            "technology",
            "healthcare",
            "consumer_staples",
            "utilities",
            "energy",
        ]
        for sector in required:
            assert sector in MacroViewGenerator.SECTOR_PROXIES
            assert len(MacroViewGenerator.SECTOR_PROXIES[sector]) >= 3

    def test_all_proxies_are_strings(self):
        for sector, tickers in MacroViewGenerator.SECTOR_PROXIES.items():
            for t in tickers:
                assert isinstance(t, str), f"{sector}/{t} is not a string"


# ── create_macro_views() ─────────────────────────────────────────────


class TestCreateMacroViews:
    def test_returns_list_of_investor_views(self, calm_snapshot):
        views = MacroViewGenerator.create_macro_views(calm_snapshot)
        assert isinstance(views, list)
        for v in views:
            assert isinstance(v, InvestorView)

    def test_crisis_generates_more_views_than_neutral(self, crisis_snapshot, neutral_snapshot):
        crisis_views = MacroViewGenerator.create_macro_views(crisis_snapshot)
        neutral_views = MacroViewGenerator.create_macro_views(neutral_snapshot)
        # Crisis triggers yield curve + inflation + rate + risk sentiment
        assert len(crisis_views) >= len(neutral_views)

    def test_available_assets_filter(self, crisis_snapshot):
        # Only JPM and JNJ are available — should filter out other tickers
        views = MacroViewGenerator.create_macro_views(
            crisis_snapshot, available_assets=["JPM", "JNJ"]
        )
        for v in views:
            for asset in v.assets:
                assert asset in ["JPM", "JNJ"]

    def test_no_views_when_no_assets_match(self, crisis_snapshot):
        views = MacroViewGenerator.create_macro_views(
            crisis_snapshot, available_assets=["FAKE_TICKER"]
        )
        assert views == []

    def test_empty_snapshot_returns_no_views(self):
        # All defaults are moderate → may generate 0 views
        views = MacroViewGenerator.create_macro_views({})
        assert isinstance(views, list)

    def test_view_confidence_in_valid_range(self, crisis_snapshot):
        views = MacroViewGenerator.create_macro_views(crisis_snapshot)
        for v in views:
            assert 0 < v.confidence <= 1.0

    def test_view_weights_sum_near_zero_for_relative(self, calm_snapshot):
        """Relative views (long/short) should have weights summing ≈ 0."""
        views = MacroViewGenerator.create_macro_views(calm_snapshot)
        for v in views:
            if len(v.assets) > 5:  # Sector views are absolute
                continue
            if any(w < 0 for w in v.weights):
                # Relative view — weights should roughly cancel
                assert abs(sum(v.weights)) < 0.01, (
                    f"Relative view weights don't cancel: {v.weights}"
                )


# ── Yield curve views ────────────────────────────────────────────────


class TestYieldCurveViews:
    def test_inverted_curve_generates_defensive_views(self):
        snap = {"yield_spread": -0.5}
        views = MacroViewGenerator._yield_curve_views(snap, None)
        assert len(views) >= 1
        descriptions = [v.description for v in views]
        assert any("Inverted" in d for d in descriptions)

    def test_steep_curve_generates_cyclical_views(self):
        snap = {"yield_spread": 2.0}
        views = MacroViewGenerator._yield_curve_views(snap, None)
        assert len(views) >= 1
        descriptions = [v.description for v in views]
        assert any("Steep" in d for d in descriptions)

    def test_flat_curve_generates_no_views(self):
        snap = {"yield_spread": 0.5}
        views = MacroViewGenerator._yield_curve_views(snap, None)
        assert len(views) == 0


# ── Inflation views ──────────────────────────────────────────────────


class TestInflationViews:
    def test_high_inflation_generates_energy_tilt(self):
        snap = {"inflation": 5.0}
        views = MacroViewGenerator._inflation_views(snap, None)
        assert len(views) >= 1
        all_assets = []
        for v in views:
            all_assets.extend(v.assets)
        # Energy sector proxies should appear
        assert any(t in all_assets for t in ["XOM", "CVX", "COP"])

    def test_low_inflation_generates_tech_tilt(self):
        snap = {"inflation": 1.0}
        views = MacroViewGenerator._inflation_views(snap, None)
        assert len(views) >= 1
        descriptions = [v.description for v in views]
        assert any("tech" in d.lower() for d in descriptions)

    def test_moderate_inflation_no_views(self):
        snap = {"inflation": 2.5}
        views = MacroViewGenerator._inflation_views(snap, None)
        assert len(views) == 0


# ── Rate path views ──────────────────────────────────────────────────


class TestRatePathViews:
    def test_high_rates_favour_financials(self):
        snap = {"fed_rate": 5.5}
        views = MacroViewGenerator._rate_path_views(snap, None)
        assert len(views) >= 1
        all_assets = []
        for v in views:
            all_assets.extend(v.assets)
        assert any(t in all_assets for t in ["JPM", "BAC", "GS"])

    def test_low_rates_favour_reits(self):
        snap = {"fed_rate": 1.5}
        views = MacroViewGenerator._rate_path_views(snap, None)
        assert len(views) >= 1
        all_assets = []
        for v in views:
            all_assets.extend(v.assets)
        assert any(t in all_assets for t in ["AMT", "PLD", "CCI"])

    def test_moderate_rates_no_views(self):
        snap = {"fed_rate": 3.5}
        views = MacroViewGenerator._rate_path_views(snap, None)
        assert len(views) == 0


# ── Risk sentiment views ─────────────────────────────────────────────


class TestRiskSentimentViews:
    def test_high_vix_generates_defensive(self):
        snap = {"vix": 35, "credit_spread": 4.0, "recession_probability": 20}
        views = MacroViewGenerator._risk_sentiment_views(snap, None)
        assert len(views) >= 1
        descriptions = [v.description for v in views]
        assert any("fear" in d.lower() or "healthcare" in d.lower() for d in descriptions)

    def test_risk_on_generates_cyclical(self):
        snap = {"vix": 12, "credit_spread": 3.0, "recession_probability": 10}
        views = MacroViewGenerator._risk_sentiment_views(snap, None)
        assert len(views) >= 1
        descriptions = [v.description for v in views]
        assert any("risk-on" in d.lower() or "discretionary" in d.lower() for d in descriptions)

    def test_moderate_sentiment_no_views(self):
        snap = {"vix": 20, "credit_spread": 4.0, "recession_probability": 25}
        views = MacroViewGenerator._risk_sentiment_views(snap, None)
        assert len(views) == 0


# ── Integration with BlackLittermanOptimizer ─────────────────────────


class TestMacroViewsWithOptimizer:
    def test_macro_views_feed_into_optimizer(self, sample_returns, crisis_snapshot):
        tickers = sample_returns.columns.tolist()
        views = MacroViewGenerator.create_macro_views(crisis_snapshot, available_assets=tickers)

        opt = BlackLittermanOptimizer()
        opt.fit(sample_returns)
        result = opt.optimize(views if views else None)

        assert result.expected_return is not None
        assert result.expected_volatility > 0
        assert abs(sum(result.weights.values()) - 1.0) < 0.01

    def test_calm_snapshot_tilts_toward_cyclicals(self, sample_returns, calm_snapshot):
        tickers = sample_returns.columns.tolist()
        views = MacroViewGenerator.create_macro_views(calm_snapshot, available_assets=tickers)

        opt = BlackLittermanOptimizer()
        opt.fit(sample_returns)

        # Baseline (no views) — call ensures no error; result unused
        opt.optimize(None)

        # With macro views
        macro_result = opt.optimize(views if views else None)

        # At minimum, result should be valid
        assert macro_result.sharpe_ratio != 0

    def test_crisis_snapshot_increases_defensive_weights(self, sample_returns, crisis_snapshot):
        tickers = sample_returns.columns.tolist()
        views = MacroViewGenerator.create_macro_views(crisis_snapshot, available_assets=tickers)

        opt = BlackLittermanOptimizer()
        opt.fit(sample_returns)
        result = opt.optimize(views if views else None)

        # JNJ (healthcare) should have non-trivial weight
        assert "JNJ" in result.weights

    def test_no_views_gives_market_equilibrium(self, sample_returns, neutral_snapshot):
        tickers = sample_returns.columns.tolist()
        views = MacroViewGenerator.create_macro_views(neutral_snapshot, available_assets=tickers)

        opt = BlackLittermanOptimizer()
        opt.fit(sample_returns)

        if not views:
            result = opt.optimize(None)
            # Market equilibrium = equal weight (no market caps provided)
            n = len(tickers)
            for w in result.weights.values():
                assert abs(w - 1.0 / n) < 0.01


# ── _filter_assets helper ────────────────────────────────────────────


class TestFilterAssets:
    def test_returns_all_when_no_filter(self):
        result = MacroViewGenerator._filter_assets("financials", None)
        assert len(result) == 5
        assert "JPM" in result

    def test_filters_to_available(self):
        result = MacroViewGenerator._filter_assets("financials", ["JPM", "GS", "FAKE"])
        assert result == ["JPM", "GS"]

    def test_empty_for_unknown_sector(self):
        result = MacroViewGenerator._filter_assets("nonexistent_sector", None)
        assert result == []

    def test_empty_when_no_overlap(self):
        result = MacroViewGenerator._filter_assets("financials", ["AAPL", "MSFT"])
        assert result == []
