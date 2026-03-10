"""
Tests for NewsSignalAnalyzer – Phase 3 §10.
Heuristic fallback signal generation & comparison logic.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))


# ---------------------------------------------------------------------------
# Test the heuristic signal logic (extracted / mirrored from the service)
# ---------------------------------------------------------------------------


def heuristic_signal(articles: list) -> dict:
    """
    Replicate the heuristic fallback from NewsSignalAnalyzer._heuristic_signal.
    Returns dict with signal, confidence, key_factors.
    """
    if not articles:
        return {"signal": "hold", "confidence": 0.3, "key_factors": ["no_data"]}

    bullish_words = {
        "beat",
        "record",
        "upgrade",
        "surge",
        "growth",
        "rally",
        "strong",
        "soar",
        "profit",
        "gain",
        "rises",
        "buy",
    }
    bearish_words = {
        "miss",
        "downgrade",
        "decline",
        "loss",
        "crash",
        "weak",
        "plunge",
        "sell",
        "drop",
        "cut",
        "falls",
        "warning",
    }

    bull_count = 0
    bear_count = 0
    for art in articles:
        text = (art.get("title", "") + " " + art.get("summary", "")).lower()
        for w in bullish_words:
            if w in text:
                bull_count += 1
        for w in bearish_words:
            if w in text:
                bear_count += 1

    total = bull_count + bear_count
    if total == 0:
        return {"signal": "hold", "confidence": 0.35, "key_factors": ["neutral_coverage"]}

    ratio = bull_count / total
    if ratio > 0.7:
        signal = "strong_buy" if ratio > 0.85 else "buy"
    elif ratio < 0.3:
        signal = "strong_sell" if ratio < 0.15 else "sell"
    else:
        signal = "hold"

    confidence = min(0.4 + (total / 30) * 0.3, 0.7)
    return {
        "signal": signal,
        "confidence": round(confidence, 2),
        "key_factors": [f"bull={bull_count}", f"bear={bear_count}"],
    }


def compare_alignment(news_sentiment: str, ai_signal: str) -> str:
    """Replicate comparison logic."""
    bullish_set = {"bullish", "strong_buy", "buy"}
    bearish_set = {"bearish", "strong_sell", "sell"}

    if news_sentiment in bullish_set and ai_signal in bullish_set:
        return "aligned"
    if news_sentiment in bearish_set and ai_signal in bearish_set:
        return "aligned"
    if news_sentiment == "neutral" or ai_signal == "hold":
        return "partial"
    return "diverged"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestHeuristicSignal:
    def test_empty_articles(self):
        result = heuristic_signal([])
        assert result["signal"] == "hold"
        assert result["confidence"] == 0.3

    def test_bullish_articles(self):
        articles = [
            {"title": "Apple reports record earnings growth", "summary": "Strong rally continues."},
            {
                "title": "Upgrade target raised amid surge",
                "summary": "Analysts see continued profit growth.",
            },
        ]
        result = heuristic_signal(articles)
        assert result["signal"] in ("buy", "strong_buy")
        assert result["confidence"] > 0.3

    def test_bearish_articles(self):
        articles = [
            {
                "title": "Stock plunges after earnings miss",
                "summary": "Weakness in all segments, warning issued.",
            },
            {
                "title": "Downgrade: sell rating as losses mount",
                "summary": "Revenue decline accelerates, drop expected.",
            },
        ]
        result = heuristic_signal(articles)
        assert result["signal"] in ("sell", "strong_sell")

    def test_mixed_articles(self):
        articles = [
            {"title": "Strong earnings beat expectations", "summary": "Growth in revenue."},
            {"title": "Warning of decline in guidance", "summary": "Weak outlook ahead."},
        ]
        result = heuristic_signal(articles)
        assert result["signal"] in ("hold", "buy", "sell")

    def test_neutral_articles(self):
        articles = [
            {"title": "Company announces routine board meeting", "summary": "No material changes."},
        ]
        result = heuristic_signal(articles)
        assert result["signal"] == "hold"

    def test_confidence_capped(self):
        # Many articles should still cap confidence at 0.7
        articles = [
            {"title": f"Stock surges on record growth {i}", "summary": "Strong rally."}
            for i in range(50)
        ]
        result = heuristic_signal(articles)
        assert result["confidence"] <= 0.7

    def test_key_factors_present(self):
        articles = [
            {"title": "Upgrade on strong earnings", "summary": "Buy recommendation."},
        ]
        result = heuristic_signal(articles)
        assert len(result["key_factors"]) > 0


class TestSentimentComparison:
    def test_both_bullish_aligned(self):
        assert compare_alignment("bullish", "buy") == "aligned"
        assert compare_alignment("bullish", "strong_buy") == "aligned"

    def test_both_bearish_aligned(self):
        assert compare_alignment("bearish", "sell") == "aligned"
        assert compare_alignment("bearish", "strong_sell") == "aligned"

    def test_neutral_partial(self):
        assert compare_alignment("neutral", "buy") == "partial"
        assert compare_alignment("bullish", "hold") == "partial"

    def test_diverged(self):
        assert compare_alignment("bullish", "sell") == "diverged"
        assert compare_alignment("bearish", "buy") == "diverged"

    def test_neutral_neutral_partial(self):
        assert compare_alignment("neutral", "hold") == "partial"


class TestSignalValues:
    """Ensure signal values are from the expected enum."""

    VALID_SIGNALS = {"strong_buy", "buy", "hold", "sell", "strong_sell"}

    def test_all_signal_values_valid(self):
        test_cases = [
            [],
            [{"title": "Upgrade", "summary": ""}],
            [{"title": "Downgrade crash", "summary": "sell warning"}],
            [{"title": "Meeting held", "summary": "regular update"}],
        ]
        for articles in test_cases:
            result = heuristic_signal(articles)
            assert result["signal"] in self.VALID_SIGNALS

    def test_confidence_is_float(self):
        result = heuristic_signal([{"title": "Test", "summary": ""}])
        assert isinstance(result["confidence"], float)
