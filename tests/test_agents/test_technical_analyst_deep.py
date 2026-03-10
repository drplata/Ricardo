"""Tests for src/agents/technical_analyst – TechnicalSignal, TechnicalAnalysis, INDICATOR_WEIGHTS."""

from __future__ import annotations

from src.agents.technical_analyst import (
    INDICATOR_WEIGHTS,
    PRICE_CACHE_TTL,
    TechnicalAnalysis,
    TechnicalAnalyst,
    TechnicalSignal,
)

# ── Constants ────────────────────────────────────────────────


class TestConstants:
    def test_price_cache_ttl(self):
        assert PRICE_CACHE_TTL == 300

    def test_indicator_weights_keys(self):
        expected = {"trend", "momentum", "volume", "volatility"}
        assert set(INDICATOR_WEIGHTS.keys()) == expected

    def test_indicator_weights_sum(self):
        total = sum(INDICATOR_WEIGHTS.values())
        assert abs(total - 1.0) < 0.01

    def test_trend_has_highest_weight(self):
        assert INDICATOR_WEIGHTS["trend"] == max(INDICATOR_WEIGHTS.values())


# ── TechnicalSignal ──────────────────────────────────────────


class TestTechnicalSignal:
    def test_creation(self):
        ts = TechnicalSignal(name="RSI", value=65.0, signal="buy", strength=0.8)
        assert ts.name == "RSI"
        assert ts.value == 65.0
        assert ts.signal == "buy"
        assert ts.strength == 0.8

    def test_neutral_signal(self):
        ts = TechnicalSignal(name="MACD", value=0.0, signal="neutral", strength=0.0)
        assert ts.signal == "neutral"


# ── TechnicalAnalysis ────────────────────────────────────────


class TestTechnicalAnalysis:
    def test_defaults(self):
        ta = TechnicalAnalysis(
            ticker="AAPL",
            current_price=180.0,
            composite_signal=0.5,
            signal_label="buy",
            trend="bullish",
            trend_strength=0.7,
        )
        assert ta.indicators == {}
        assert ta.signals == []
        assert ta.support_levels == []
        assert ta.resistance_levels == []
        assert ta.patterns == []

    def test_with_all_fields(self):
        ta = TechnicalAnalysis(
            ticker="MSFT",
            current_price=400.0,
            composite_signal=-0.3,
            signal_label="sell",
            trend="bearish",
            trend_strength=0.6,
            indicators={"rsi": 30.0, "macd": -1.5},
            signals=[TechnicalSignal("RSI", 30.0, "sell", 0.7)],
            support_levels=[380.0, 370.0],
            resistance_levels=[420.0, 440.0],
            patterns=["head_and_shoulders"],
        )
        assert len(ta.signals) == 1
        assert len(ta.support_levels) == 2
        assert ta.patterns == ["head_and_shoulders"]

    def test_to_dict(self):
        ta = TechnicalAnalysis(
            ticker="GOOG",
            current_price=150.0,
            composite_signal=0.2,
            signal_label="neutral",
            trend="neutral",
            trend_strength=0.3,
            indicators={"rsi": 50},
            support_levels=[140.0],
            resistance_levels=[160.0],
            patterns=["double_bottom"],
        )
        d = ta.to_dict()
        assert d["ticker"] == "GOOG"
        assert d["current_price"] == 150.0
        assert d["composite_signal"] == 0.2
        assert d["indicators"]["rsi"] == 50
        assert d["patterns"] == ["double_bottom"]

    def test_to_dict_keys(self):
        ta = TechnicalAnalysis(
            ticker="X",
            current_price=1,
            composite_signal=0,
            signal_label="neutral",
            trend="neutral",
            trend_strength=0,
        )
        d = ta.to_dict()
        expected_keys = {
            "ticker",
            "current_price",
            "composite_signal",
            "signal_label",
            "trend",
            "trend_strength",
            "indicators",
            "support_levels",
            "resistance_levels",
            "patterns",
        }
        assert set(d.keys()) == expected_keys

    def test_list_fields_independent(self):
        ta1 = TechnicalAnalysis(
            ticker="A",
            current_price=1,
            composite_signal=0,
            signal_label="n",
            trend="n",
            trend_strength=0,
        )
        ta2 = TechnicalAnalysis(
            ticker="B",
            current_price=1,
            composite_signal=0,
            signal_label="n",
            trend="n",
            trend_strength=0,
        )
        ta1.patterns.append("x")
        assert ta2.patterns == []


# ── TechnicalAnalyst init ────────────────────────────────────


class TestTechnicalAnalystInit:
    def test_init(self):
        ta = TechnicalAnalyst()
        assert ta._cache == {}

    def test_cache_starts_empty(self):
        ta = TechnicalAnalyst()
        assert len(ta._cache) == 0
