"""Tests for src/services/news_signal_service – NewsSignalAnalyzer (0% → ~80%)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from src.services.news_signal_service import SIGNAL_MAP, NewsSignalAnalyzer

# ── SIGNAL_MAP ──────────────────────────────────────────────────────────────


class TestSignalMap:
    def test_has_all_signals(self):
        expected = {"strong_buy", "buy", "hold", "sell", "strong_sell"}
        assert set(SIGNAL_MAP.keys()) == expected

    def test_each_has_label_and_emoji(self):
        for key, val in SIGNAL_MAP.items():
            assert "label" in val, f"{key} missing label"
            assert "emoji" in val, f"{key} missing emoji"


# ── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def analyzer(mock_db):
    return NewsSignalAnalyzer(mock_db)


@pytest.fixture
def sample_articles():
    return [
        {
            "title": "Apple beats earnings",
            "source": "Reuters",
            "summary": "Q4 strong",
            "sentiment_score": 0.6,
        },
        {
            "title": "iPhone sales surge",
            "source": "Bloomberg",
            "summary": "Record quarter",
            "sentiment_score": 0.4,
        },
        {
            "title": "Minor supply chain concern",
            "source": "CNBC",
            "summary": "Delays in chip supply",
            "sentiment_score": -0.1,
        },
    ]


# ── get_cached_signal ───────────────────────────────────────────────────────


class TestGetCachedSignal:
    def test_returns_cached(self, analyzer, mock_db):
        cached = MagicMock()
        cached.ticker = "AAPL"
        cached.signal = "buy"
        cached.confidence = 75.0
        cached.reasoning = "Strong earnings"
        cached.key_factors = [{"factor": "Beat estimates"}]
        cached.article_count = 5
        cached.sentiment_comparison = None
        cached.created_at = datetime.now(UTC)
        cached.expires_at = datetime.now(UTC) + timedelta(minutes=30)

        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            cached
        )

        result = analyzer.get_cached_signal("AAPL")
        assert result["ticker"] == "AAPL"
        assert result["signal"] == "buy"
        assert result["cached"] is True

    def test_returns_none_when_expired(self, analyzer, mock_db):
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            None
        )

        result = analyzer.get_cached_signal("FAKE")
        assert result is None


# ── _empty_signal ───────────────────────────────────────────────────────────


class TestEmptySignal:
    def test_returns_hold_with_zero_confidence(self, analyzer):
        result = analyzer._empty_signal("AAPL")
        assert result["ticker"] == "AAPL"
        assert result["signal"] == "hold"
        assert result["confidence"] == 0
        assert result["article_count"] == 0
        assert result["cached"] is False


# ── _heuristic_analysis ────────────────────────────────────────────────────


class TestHeuristicAnalysis:
    def test_strong_buy_on_high_scores(self, analyzer):
        articles = [{"sentiment_score": 0.7}, {"sentiment_score": 0.6}, {"sentiment_score": 0.5}]
        result = analyzer._heuristic_analysis("AAPL", articles)
        assert result["signal"] == "strong_buy"
        assert result["confidence"] > 50

    def test_buy_on_moderate_scores(self, analyzer):
        articles = [{"sentiment_score": 0.3}, {"sentiment_score": 0.25}]
        result = analyzer._heuristic_analysis("AAPL", articles)
        assert result["signal"] == "buy"

    def test_strong_sell_on_very_negative(self, analyzer):
        articles = [{"sentiment_score": -0.7}, {"sentiment_score": -0.6}]
        result = analyzer._heuristic_analysis("AAPL", articles)
        assert result["signal"] == "strong_sell"

    def test_sell_on_moderate_negative(self, analyzer):
        articles = [{"sentiment_score": -0.3}, {"sentiment_score": -0.25}]
        result = analyzer._heuristic_analysis("AAPL", articles)
        assert result["signal"] == "sell"

    def test_hold_on_neutral(self, analyzer):
        articles = [{"sentiment_score": 0.05}, {"sentiment_score": -0.05}]
        result = analyzer._heuristic_analysis("AAPL", articles)
        assert result["signal"] == "hold"

    def test_key_factors_bullish(self, analyzer):
        articles = [{"sentiment_score": 0.5}, {"sentiment_score": 0.3}]
        result = analyzer._heuristic_analysis("AAPL", articles)
        assert result["key_factors"][0]["impact"] == "positive"

    def test_key_factors_bearish(self, analyzer):
        articles = [{"sentiment_score": -0.5}, {"sentiment_score": -0.3}]
        result = analyzer._heuristic_analysis("AAPL", articles)
        assert result["key_factors"][0]["impact"] == "negative"

    def test_key_factors_mixed(self, analyzer):
        articles = [{"sentiment_score": 0.0}]
        result = analyzer._heuristic_analysis("AAPL", articles)
        assert result["key_factors"][0]["impact"] == "neutral"


# ── analyze_news_signal ─────────────────────────────────────────────────────


class TestAnalyzeNewsSignal:
    @pytest.mark.asyncio
    async def test_empty_articles_returns_hold(self, analyzer):
        result = await analyzer.analyze_news_signal("AAPL", [])
        assert result["signal"] == "hold"
        assert result["confidence"] == 0

    @pytest.mark.asyncio
    async def test_falls_back_to_heuristic_on_ai_failure(self, analyzer, sample_articles, mock_db):
        with patch.object(analyzer, "_ai_analysis", side_effect=RuntimeError("AI down")):
            result = await analyzer.analyze_news_signal("AAPL", sample_articles)

        assert result["signal"] in ("strong_buy", "buy", "hold", "sell", "strong_sell")
        assert result["article_count"] == 3

    @pytest.mark.asyncio
    async def test_uses_ai_when_available(self, analyzer, sample_articles, mock_db):
        ai_result = {
            "ticker": "AAPL",
            "signal": "buy",
            "confidence": 78.0,
            "reasoning": "Strong Q4",
            "key_factors": [{"factor": "Beat estimates", "impact": "positive", "emoji": "✅"}],
            "article_count": 3,
            "cached": False,
        }
        with patch.object(analyzer, "_ai_analysis", return_value=ai_result):
            result = await analyzer.analyze_news_signal("AAPL", sample_articles)

        assert result["signal"] == "buy"
        assert result["confidence"] == 78.0
        # Should also cache
        mock_db.add.assert_called_once()
        mock_db.flush.assert_called_once()


# ── compare_with_sentiment ──────────────────────────────────────────────────


class TestCompareWithSentiment:
    def test_aligned_positive(self, analyzer, mock_db):
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            None
        )

        signal = {"signal": "buy", "confidence": 75}
        result = analyzer.compare_with_sentiment("AAPL", signal, sentiment_score=0.5)

        assert result["aligned"] is True
        assert result["divergence_alert"] is False

    def test_diverged(self, analyzer, mock_db):
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            None
        )

        signal = {"signal": "buy", "confidence": 75}
        result = analyzer.compare_with_sentiment("AAPL", signal, sentiment_score=-0.5)

        assert result["aligned"] is False
        assert result["divergence_alert"] is True
        assert result["divergence_details"] is not None

    def test_aligned_hold(self, analyzer, mock_db):
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            None
        )

        signal = {"signal": "hold", "confidence": 50}
        result = analyzer.compare_with_sentiment("AAPL", signal, sentiment_score=0.05)

        assert result["aligned"] is True

    def test_updates_cache(self, analyzer, mock_db):
        cached = MagicMock()
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = (
            cached
        )

        signal = {"signal": "sell", "confidence": 60}
        analyzer.compare_with_sentiment("AAPL", signal, sentiment_score=-0.3)

        mock_db.flush.assert_called_once()
        assert cached.sentiment_comparison is not None
