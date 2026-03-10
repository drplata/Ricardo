"""Tests for src/agents/sentiment_scout — SentimentScout, NewsItem, SentimentAnalysis, PANIC_KEYWORDS."""

import time
from unittest.mock import MagicMock, patch

from src.agents.sentiment_scout import (
    PANIC_KEYWORDS,
    NewsItem,
    SentimentAnalysis,
    SentimentScout,
    SentimentScoutAgent,
)

# ── PANIC_KEYWORDS ───────────────────────────────────────────


class TestPanicKeywords:
    def test_has_severity_levels(self):
        assert "critical" in PANIC_KEYWORDS
        assert "high" in PANIC_KEYWORDS
        assert "medium" in PANIC_KEYWORDS

    def test_critical_keywords(self):
        assert "fraud" in PANIC_KEYWORDS["critical"]
        assert "bankrupt" in PANIC_KEYWORDS["critical"]

    def test_high_keywords(self):
        assert "lawsuit" in PANIC_KEYWORDS["high"]
        assert "recall" in PANIC_KEYWORDS["high"]

    def test_medium_keywords(self):
        assert "downgrade" in PANIC_KEYWORDS["medium"]
        assert "layoffs" in PANIC_KEYWORDS["medium"]


# ── NewsItem dataclass ───────────────────────────────────────


class TestNewsItem:
    def test_creation(self):
        ni = NewsItem(
            title="Test",
            body="body",
            source="src",
            date="2024-01-01",
            url="https://example.com",
            sentiment_score=0.5,
            sentiment_label="positive",
        )
        assert ni.title == "Test"
        assert ni.panic_keywords == []
        assert ni.model_used == "textblob"

    def test_with_panic(self):
        ni = NewsItem(
            title="Fraud Alert",
            body="...",
            source="src",
            date="2024-01-01",
            url="https://example.com",
            sentiment_score=-1.0,
            sentiment_label="negative",
            panic_keywords=["fraud"],
        )
        assert "fraud" in ni.panic_keywords

    def test_with_finbert_model(self):
        ni = NewsItem(
            title="Good Q4",
            body="...",
            source="src",
            date="2024-01-01",
            url="https://example.com",
            sentiment_score=0.8,
            sentiment_label="positive",
            model_used="finbert",
        )
        assert ni.model_used == "finbert"


# ── SentimentAnalysis dataclass ──────────────────────────────


class TestSentimentAnalysis:
    def test_defaults(self):
        sa = SentimentAnalysis(
            ticker="AAPL",
            company_name="Apple",
            sentiment_score=0.5,
            sentiment_label="positive",
            panic_detected=False,
        )
        assert sa.panic_keywords == []
        assert sa.panic_severity == "none"
        assert sa.news_analyzed == 0
        assert sa.confidence == 0.0
        assert sa.model_used == "textblob"

    def test_to_dict(self):
        sa = SentimentAnalysis(
            ticker="AAPL",
            company_name="Apple",
            sentiment_score=0.75,
            sentiment_label="positive",
            panic_detected=False,
            confidence=80.0,
            summary="Looking good",
            model_used="finbert",
        )
        d = sa.to_dict()
        assert d["ticker"] == "AAPL"
        assert d["sentiment_score"] == 0.75
        assert d["confidence"] == 80.0
        assert d["summary"] == "Looking good"
        assert d["model_used"] == "finbert"
        # news_items included in to_dict as empty list when no articles
        assert "news_items" in d
        assert d["news_items"] == []

    def test_to_dict_includes_news_items(self):
        """Verify per-article data is serialized in to_dict."""
        item = NewsItem(
            title="Test Article",
            body="Some body text",
            source="Reuters",
            date="2026-02-22",
            url="https://example.com/1",
            sentiment_score=0.85,
            sentiment_label="positive",
            panic_keywords=[],
            model_used="finbert",
        )
        sa = SentimentAnalysis(
            ticker="AAPL",
            company_name="Apple",
            sentiment_score=0.85,
            sentiment_label="positive",
            panic_detected=False,
            news_items=[item],
            news_analyzed=1,
        )
        d = sa.to_dict()
        assert len(d["news_items"]) == 1
        assert d["news_items"][0]["title"] == "Test Article"
        assert d["news_items"][0]["sentiment_score"] == 0.85
        assert d["news_items"][0]["source"] == "Reuters"
        assert d["news_items"][0]["model_used"] == "finbert"
        # body not serialized (too large for API response)
        assert "body" not in d["news_items"][0]

    def test_to_dict_with_panic(self):
        sa = SentimentAnalysis(
            ticker="BAD",
            company_name="Bad Corp",
            sentiment_score=-1.0,
            sentiment_label="negative",
            panic_detected=True,
            panic_keywords=["fraud"],
            panic_severity="critical",
        )
        d = sa.to_dict()
        assert d["panic_detected"] is True
        assert "fraud" in d["panic_keywords"]


# ── SentimentScoutAgent alias ────────────────────────────────


class TestSentimentScoutAgent:
    def test_alias_exists(self):
        assert SentimentScoutAgent is SentimentScout

    def test_alias_instantiation(self):
        agent = SentimentScoutAgent()
        assert isinstance(agent, SentimentScout)


# ── SentimentScout init ──────────────────────────────────────


class TestSentimentScoutInit:
    def test_default_cache_ttl(self):
        ss = SentimentScout()
        assert ss.cache_ttl == 1800

    def test_custom_cache_ttl(self):
        ss = SentimentScout(cache_ttl=60)
        assert ss.cache_ttl == 60

    def test_empty_cache(self):
        ss = SentimentScout()
        assert ss._cache == {}

    def test_use_finbert_default(self):
        ss = SentimentScout()
        assert ss.use_finbert is True

    def test_disable_finbert(self):
        ss = SentimentScout(use_finbert=False)
        assert ss.use_finbert is False


# ── analyze_sentiment ────────────────────────────────────────


class TestSentimentScoutAnalyzeSentiment:
    def test_positive_textblob(self):
        ss = SentimentScout(use_finbert=False)
        score, label, model = ss.analyze_sentiment("This is amazing and wonderful!")
        assert score > 0
        assert label == "positive"
        assert model == "textblob"

    def test_negative_textblob(self):
        ss = SentimentScout(use_finbert=False)
        score, label, model = ss.analyze_sentiment("This is terrible and awful!")
        assert score < 0
        assert label == "negative"
        assert model == "textblob"

    def test_neutral(self):
        ss = SentimentScout(use_finbert=False)
        score, label, model = ss.analyze_sentiment("The stock price is 150.")
        assert label == "neutral"

    def test_empty_string(self):
        ss = SentimentScout()
        score, label, model = ss.analyze_sentiment("")
        assert score == 0.0
        assert label == "neutral"
        assert model == "none"

    def test_whitespace_only(self):
        ss = SentimentScout()
        score, label, model = ss.analyze_sentiment("   ")
        assert score == 0.0
        assert label == "neutral"

    @patch("src.agents.sentiment_scout.SentimentScout._get_finbert")
    def test_finbert_used_when_available(self, mock_get_finbert):
        mock_finbert = MagicMock()
        mock_result = MagicMock()
        mock_result.score = 0.85
        mock_result.label = "positive"
        mock_finbert.analyze_text.return_value = mock_result
        mock_get_finbert.return_value = mock_finbert

        ss = SentimentScout()
        score, label, model = ss.analyze_sentiment("Revenue grew strongly")
        assert model == "finbert"
        assert score == 0.85

    @patch("src.agents.sentiment_scout.SentimentScout._get_finbert")
    def test_fallback_to_textblob_on_finbert_failure(self, mock_get_finbert):
        mock_finbert = MagicMock()
        mock_finbert.analyze_text.return_value = None  # FinBERT failed
        mock_get_finbert.return_value = mock_finbert

        ss = SentimentScout()
        score, label, model = ss.analyze_sentiment("This is amazing and wonderful!")
        assert model == "textblob"
        assert score > 0


# ── detect_panic_keywords ────────────────────────────────────


class TestSentimentScoutDetectPanic:
    def test_no_panic(self):
        ss = SentimentScout()
        keywords, severity = ss.detect_panic_keywords("Good earnings report today")
        assert keywords == []
        assert severity == "none"

    def test_critical_panic(self):
        ss = SentimentScout()
        keywords, severity = ss.detect_panic_keywords("Company faces fraud charges")
        assert "fraud" in keywords
        assert severity == "critical"

    def test_high_panic(self):
        ss = SentimentScout()
        keywords, severity = ss.detect_panic_keywords("New lawsuit filed against company")
        assert "lawsuit" in keywords
        assert severity == "high"

    def test_medium_panic(self):
        ss = SentimentScout()
        keywords, severity = ss.detect_panic_keywords("Analyst downgrade to sell")
        assert "downgrade" in keywords
        assert severity == "medium"

    def test_empty_text(self):
        ss = SentimentScout()
        keywords, severity = ss.detect_panic_keywords("")
        assert keywords == []
        assert severity == "none"

    def test_none_text(self):
        ss = SentimentScout()
        keywords, severity = ss.detect_panic_keywords(None)
        assert keywords == []
        assert severity == "none"

    def test_case_insensitive(self):
        ss = SentimentScout()
        keywords, severity = ss.detect_panic_keywords("FRAUD detected!")
        assert "fraud" in keywords

    def test_multiple_keywords(self):
        ss = SentimentScout()
        keywords, severity = ss.detect_panic_keywords(
            "Company faces fraud charges and lawsuit from SEC investigation"
        )
        assert len(keywords) >= 2


# ── mock news ────────────────────────────────────────────────


class TestSentimentScoutMockNews:
    def test_mock_news(self):
        ss = SentimentScout()
        news = ss._get_mock_news("AAPL")
        assert len(news) == 2
        assert "AAPL" in news[0]["title"]
        assert news[0]["source"] == "Mock Finance"


# ── _generate_summary ────────────────────────────────────────


class TestSentimentScoutGenerateSummary:
    def test_positive_summary(self):
        ss = SentimentScout()
        summary = ss._generate_summary("AAPL", "positive", 5, [])
        assert "positive" in summary

    def test_negative_summary(self):
        ss = SentimentScout()
        summary = ss._generate_summary("AAPL", "negative", 5, [])
        assert "negative" in summary

    def test_neutral_summary(self):
        ss = SentimentScout()
        summary = ss._generate_summary("AAPL", "neutral", 5, [])
        assert "neutral" in summary

    def test_panic_summary(self):
        ss = SentimentScout()
        summary = ss._generate_summary("BAD", "negative", 5, ["fraud", "lawsuit"])
        assert "CAUTION" in summary
        assert "fraud" in summary

    def test_finbert_tag_in_summary(self):
        ss = SentimentScout()
        summary = ss._generate_summary("AAPL", "positive", 5, [], model="finbert")
        assert "(FinBERT)" in summary

    def test_no_finbert_tag_for_textblob(self):
        ss = SentimentScout()
        summary = ss._generate_summary("AAPL", "positive", 5, [], model="textblob")
        assert "(FinBERT)" not in summary


# ── search_news ──────────────────────────────────────────────


class TestSentimentScoutSearchNews:
    @patch("src.agents.sentiment_scout.DDGS")
    def test_search_news_success(self, mock_ddgs):
        mock_instance = MagicMock()
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=False)
        mock_instance.news.return_value = [
            {
                "title": "AAPL Earnings",
                "body": "Good",
                "source": "News",
                "date": "2024-01-01",
                "url": "https://example.com",
            }
        ]
        mock_ddgs.return_value = mock_instance

        ss = SentimentScout()
        result = ss.search_news("AAPL", num_results=1)
        assert len(result) == 1
        assert result[0]["title"] == "AAPL Earnings"

    @patch("src.agents.sentiment_scout.DDGS")
    def test_search_news_error_fallback(self, mock_ddgs):
        mock_ddgs.side_effect = RuntimeError("API down")
        ss = SentimentScout()
        result = ss.search_news("AAPL")
        assert len(result) == 2  # mock news


# ── analyze (full pipeline) ──────────────────────────────────


class TestSentimentScoutAnalyze:
    @patch.object(SentimentScout, "search_news")
    def test_analyze_no_news(self, mock_search):
        mock_search.return_value = []
        ss = SentimentScout(use_finbert=False)
        result = ss.analyze("AAPL")
        assert isinstance(result, SentimentAnalysis)
        assert result.confidence == 0.0
        assert result.sentiment_label == "neutral"

    @patch.object(SentimentScout, "search_news")
    def test_analyze_with_news(self, mock_search):
        mock_search.return_value = [
            {
                "title": "Great earnings!",
                "body": "Revenue up 20%",
                "source": "News",
                "date": "2024-01-01",
                "url": "http://x.com",
            }
        ]
        ss = SentimentScout(use_finbert=False)
        result = ss.analyze("AAPL")
        assert result.news_analyzed >= 1
        assert result.confidence > 0
        assert result.model_used == "textblob"

    @patch.object(SentimentScout, "search_news")
    def test_analyze_caching(self, mock_search):
        mock_search.return_value = [
            {
                "title": "Test",
                "body": "Test",
                "source": "S",
                "date": "2024-01-01",
                "url": "http://x.com",
            }
        ]
        ss = SentimentScout(cache_ttl=300, use_finbert=False)
        ss.analyze("AAPL")
        ss.analyze("AAPL")
        # Second call should use cache
        assert mock_search.call_count == 1

    @patch.object(SentimentScout, "search_news")
    def test_analyze_cache_expired(self, mock_search):
        mock_search.return_value = [
            {
                "title": "Test",
                "body": "Test",
                "source": "S",
                "date": "2024-01-01",
                "url": "http://x.com",
            }
        ]
        ss = SentimentScout(cache_ttl=0, use_finbert=False)
        ss.analyze("AAPL")
        time.sleep(0.01)
        ss.analyze("AAPL")
        assert mock_search.call_count == 2

    @patch.object(SentimentScout, "_try_batch_finbert")
    @patch.object(SentimentScout, "search_news")
    def test_analyze_with_finbert_batch(self, mock_search, mock_batch):
        mock_search.return_value = [
            {
                "title": "Revenue soared",
                "body": "Q4 beat expectations",
                "source": "News",
                "date": "2024-01-01",
                "url": "http://x.com",
            }
        ]
        mock_fb_result = MagicMock()
        mock_fb_result.score = 0.8
        mock_fb_result.label = "positive"
        mock_batch.return_value = [mock_fb_result]

        ss = SentimentScout()
        result = ss.analyze("AAPL")
        assert result.model_used == "finbert"
        assert result.news_items[0].model_used == "finbert"

    @patch.object(SentimentScout, "_try_batch_finbert")
    @patch.object(SentimentScout, "search_news")
    def test_analyze_fallback_when_batch_fails(self, mock_search, mock_batch):
        mock_search.return_value = [
            {
                "title": "Great day!",
                "body": "Amazing results",
                "source": "News",
                "date": "2024-01-01",
                "url": "http://x.com",
            }
        ]
        mock_batch.return_value = None  # Batch failed

        ss = SentimentScout()
        ss._finbert = None  # No FinBERT available
        ss._finbert_initialized = True
        result = ss.analyze("AAPL")
        assert result.model_used == "textblob"


# ── _get_finbert lazy init ───────────────────────────────────


class TestGetFinbert:
    def test_lazy_init_disabled(self):
        ss = SentimentScout(use_finbert=False)
        assert ss._get_finbert() is None
        assert ss._finbert_initialized is True

    @patch("src.agents.sentiment_scout.SentimentScout._get_finbert")
    def test_returns_cached_instance(self, mock_method):
        mock_svc = MagicMock()
        mock_method.return_value = mock_svc

        ss = SentimentScout()
        result1 = ss._get_finbert()
        result2 = ss._get_finbert()
        assert result1 is result2
