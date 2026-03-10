"""Tests for tools/sentiment_analyzer.py – pure-logic NLP functions."""

from unittest.mock import MagicMock, patch

from src.tools.sentiment_analyzer import (
    PANIC_KEYWORDS,
    SentimentResult,
    _get_mock_news,
    analyze_sentiment,
    analyze_text_batch,
    detect_panic_keywords,
    fetch_news,
    get_sentiment_score,
)

# ---------------------------------------------------------------------------
# PANIC_KEYWORDS
# ---------------------------------------------------------------------------


class TestPanicKeywords:
    def test_has_levels(self):
        assert "critical" in PANIC_KEYWORDS
        assert "high" in PANIC_KEYWORDS
        assert "medium" in PANIC_KEYWORDS

    def test_critical_keywords(self):
        assert "fraud" in PANIC_KEYWORDS["critical"]
        assert "bankrupt" in PANIC_KEYWORDS["critical"]

    def test_high_keywords(self):
        assert "lawsuit" in PANIC_KEYWORDS["high"]


# ---------------------------------------------------------------------------
# SentimentResult
# ---------------------------------------------------------------------------


class TestSentimentResult:
    def test_to_dict(self):
        r = SentimentResult(
            ticker="AAPL",
            sentiment_score=0.5,
            sentiment_label="positive",
            panic_detected=False,
            news_analyzed=5,
            confidence=80.0,
        )
        d = r.to_dict()
        assert d["ticker"] == "AAPL"
        assert d["sentiment_score"] == 0.5
        assert d["panic_detected"] is False
        assert "news_items" not in d  # excluded from to_dict

    def test_defaults(self):
        r = SentimentResult(
            ticker="X",
            sentiment_score=0.0,
            sentiment_label="neutral",
            panic_detected=False,
        )
        assert r.panic_keywords_found == []
        assert r.panic_severity == "none"
        assert r.news_items == []


# ---------------------------------------------------------------------------
# analyze_sentiment (TextBlob)
# ---------------------------------------------------------------------------


class TestAnalyzeSentiment:
    def test_positive_text(self):
        score, label = analyze_sentiment("This is absolutely great and wonderful!")
        assert score > 0
        assert label == "positive"

    def test_negative_text(self):
        score, label = analyze_sentiment("This is terrible and awful.")
        assert score < 0
        assert label == "negative"

    def test_neutral_text(self):
        score, label = analyze_sentiment("The stock closed at 150.")
        assert label == "neutral"

    def test_empty_text(self):
        score, label = analyze_sentiment("")
        assert score == 0.0
        assert label == "neutral"

    def test_none_like_empty(self):
        score, label = analyze_sentiment("   ")
        assert label == "neutral"

    def test_returns_tuple(self):
        result = analyze_sentiment("Good news!")
        assert isinstance(result, tuple)
        assert len(result) == 2


# ---------------------------------------------------------------------------
# detect_panic_keywords
# ---------------------------------------------------------------------------


class TestDetectPanicKeywords:
    def test_no_panic(self):
        detected, kw, sev = detect_panic_keywords("Earnings beat expectations.")
        assert detected is False
        assert kw == []
        assert sev == "none"

    def test_critical_panic(self):
        detected, kw, sev = detect_panic_keywords("Company facing fraud charges and bankruptcy.")
        assert detected is True
        assert "fraud" in kw
        assert sev == "critical"

    def test_high_panic(self):
        detected, kw, sev = detect_panic_keywords("Class action lawsuit filed.")
        assert detected is True
        assert "class action" in kw
        assert sev == "high"

    def test_medium_panic(self):
        detected, kw, sev = detect_panic_keywords("Company announces layoffs.")
        assert detected is True
        assert "layoffs" in kw
        assert sev == "medium"

    def test_empty_text(self):
        detected, kw, sev = detect_panic_keywords("")
        assert detected is False

    def test_none_text(self):
        detected, kw, sev = detect_panic_keywords(None)
        assert detected is False

    def test_case_insensitive(self):
        detected, kw, sev = detect_panic_keywords("FRAUD AND BANKRUPTCY!")
        assert detected is True

    def test_multiple_keywords_highest_severity(self):
        text = "Fraud allegations and layoffs announced."
        detected, kw, sev = detect_panic_keywords(text)
        assert detected is True
        assert sev == "critical"  # fraud is critical, overrides medium


# ---------------------------------------------------------------------------
# analyze_text_batch
# ---------------------------------------------------------------------------


class TestAnalyzeTextBatch:
    def test_returns_list(self):
        results = analyze_text_batch(["Good", "Bad", "Neutral"])
        assert len(results) == 3

    def test_tuples(self):
        results = analyze_text_batch(["Great!", "Terrible."])
        for r in results:
            assert isinstance(r, tuple)
            assert len(r) == 2

    def test_empty_list(self):
        assert analyze_text_batch([]) == []


# ---------------------------------------------------------------------------
# _get_mock_news
# ---------------------------------------------------------------------------


class TestGetMockNews:
    def test_returns_list(self):
        news = _get_mock_news("AAPL")
        assert len(news) == 2

    def test_contains_ticker(self):
        news = _get_mock_news("TSLA")
        assert any("TSLA" in a["title"] for a in news)


# ---------------------------------------------------------------------------
# fetch_news (mocked)
# ---------------------------------------------------------------------------


class TestFetchNews:
    @patch("src.tools.sentiment_analyzer.DDGS")
    def test_success(self, mock_ddgs_cls):
        mock_ddgs = MagicMock()
        mock_ddgs.__enter__ = MagicMock(return_value=mock_ddgs)
        mock_ddgs.__exit__ = MagicMock(return_value=False)
        mock_ddgs.news.return_value = [
            {
                "title": "News",
                "body": "Body",
                "source": "S",
                "date": "2026-01-01",
                "url": "http://x.com",
            }
        ]
        mock_ddgs_cls.return_value = mock_ddgs
        result = fetch_news("AAPL", 1)
        assert len(result) == 1

    @patch("src.tools.sentiment_analyzer.DDGS")
    def test_fallback_on_error(self, mock_ddgs_cls):
        mock_ddgs_cls.side_effect = Exception("fail")
        result = fetch_news("AAPL")
        assert len(result) == 2  # mock news


# ---------------------------------------------------------------------------
# get_sentiment_score (integration-like, with mocked news)
# ---------------------------------------------------------------------------


class TestGetSentimentScore:
    @patch("src.tools.sentiment_analyzer.fetch_news")
    def test_no_news_returns_neutral(self, mock_fetch):
        mock_fetch.return_value = []
        result = get_sentiment_score("AAPL")
        assert result.sentiment_label == "neutral"
        assert result.confidence == 0.0

    @patch("src.tools.sentiment_analyzer.fetch_news")
    def test_positive_news(self, mock_fetch):
        mock_fetch.return_value = [
            {"title": "Great earnings!", "body": "Revenue soared, wonderful results."},
            {"title": "Bullish outlook!", "body": "Analysts love this stock."},
        ]
        result = get_sentiment_score("AAPL", 2)
        assert result.sentiment_score > 0
        assert result.news_analyzed == 2

    @patch("src.tools.sentiment_analyzer.fetch_news")
    def test_panic_overrides_sentiment(self, mock_fetch):
        mock_fetch.return_value = [
            {"title": "Fraud detected!", "body": "SEC investigation into fraud and bankruptcy."},
        ]
        result = get_sentiment_score("AAPL", 1)
        assert result.panic_detected is True
        assert result.sentiment_score == -1.0
        assert result.sentiment_label == "negative"

    @patch("src.tools.sentiment_analyzer.fetch_news")
    def test_confidence_calculation(self, mock_fetch):
        mock_fetch.return_value = [
            {"title": "Good", "body": "Good earnings."},
            {"title": "Good", "body": "Good revenue."},
            {"title": "Good", "body": "Good outlook."},
        ]
        result = get_sentiment_score("AAPL", 5)
        assert 0 < result.confidence <= 100
