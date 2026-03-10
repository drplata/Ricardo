"""Tests for news_service – dataclasses, helpers, aggregator logic."""

from datetime import UTC, datetime, timedelta

from src.services.news_service import (
    NewsAggregator,
    NewsAIAnalyzer,
    NewsArticle,
    NewsCategory,
    NewsSentiment,
)

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class TestEnums:
    def test_sentiment_values(self):
        assert NewsSentiment.BULLISH == "bullish"
        assert NewsSentiment.BEARISH == "bearish"

    def test_category_values(self):
        assert NewsCategory.EARNINGS == "earnings"
        assert NewsCategory.MACRO == "macro"


# ---------------------------------------------------------------------------
# NewsArticle dataclass
# ---------------------------------------------------------------------------


class TestNewsArticle:
    def test_to_dict(self):
        a = NewsArticle(
            id="abc",
            title="Test",
            summary="Sum",
            source="TestSrc",
            url="https://example.com",
            published_at=datetime(2025, 1, 1),
            tickers=["AAPL"],
            sentiment=NewsSentiment.BULLISH,
            sentiment_score=0.8,
            category=NewsCategory.COMPANY,
        )
        d = a.to_dict()
        assert d["id"] == "abc"
        assert d["sentiment"] == "bullish"
        assert d["category"] == "company"
        assert d["tickers"] == ["AAPL"]

    def test_defaults(self):
        a = NewsArticle(
            id="x",
            title="T",
            summary="S",
            source="Sr",
            url="u",
            published_at=datetime.now(UTC),
        )
        assert a.sentiment == NewsSentiment.NEUTRAL
        assert a.relevance_score == 0.5
        assert a.ai_summary is None


# ---------------------------------------------------------------------------
# NewsAggregator helpers
# ---------------------------------------------------------------------------


class TestNewsAggregatorHelpers:
    def setup_method(self):
        self.agg = NewsAggregator()

    def test_generate_id_deterministic(self):
        id1 = self.agg._generate_id("Title", "https://example.com")
        id2 = self.agg._generate_id("Title", "https://example.com")
        assert id1 == id2
        assert len(id1) == 12

    def test_generate_id_different(self):
        id1 = self.agg._generate_id("A", "url1")
        id2 = self.agg._generate_id("B", "url2")
        assert id1 != id2

    def test_parse_rss_date_rfc822(self):
        dt = self.agg._parse_rss_date("Mon, 29 Jan 2025 10:30:00 +0000")
        assert dt.year == 2025
        assert dt.month == 1
        assert dt.tzinfo is not None  # UTC-aware

    def test_parse_rss_date_iso(self):
        dt = self.agg._parse_rss_date("2025-01-29T10:30:00Z")
        assert dt.year == 2025

    def test_parse_rss_date_fallback(self):
        dt = self.agg._parse_rss_date("not a date")
        # Should return now (approximately)
        assert (datetime.now(UTC) - dt).total_seconds() < 5

    def test_extract_tickers_dollar(self):
        tickers = self.agg._extract_tickers("$AAPL and $MSFT are up today")
        assert "AAPL" in tickers
        assert "MSFT" in tickers

    def test_extract_tickers_exchange(self):
        tickers = self.agg._extract_tickers("(NASDAQ: NVDA) reported earnings")
        assert "NVDA" in tickers

    def test_extract_tickers_false_positives(self):
        tickers = self.agg._extract_tickers("The CEO said GDP growth is strong")
        assert "CEO" not in tickers
        assert "GDP" not in tickers

    def test_caching(self):
        articles = [
            NewsArticle(
                id="1",
                title="T",
                summary="S",
                source="Sr",
                url="u",
                published_at=datetime.now(UTC),
            )
        ]
        self.agg._set_cache("test_key", articles)
        cached = self.agg._get_cached("test_key")
        assert cached is not None
        assert len(cached) == 1

    def test_cache_expired(self):
        self.agg._cache["old"] = ([], datetime.now(UTC) - timedelta(seconds=600))
        assert self.agg._get_cached("old") is None


# ---------------------------------------------------------------------------
# NewsAIAnalyzer
# ---------------------------------------------------------------------------


class TestNewsAIAnalyzer:
    def setup_method(self):
        self.analyzer = NewsAIAnalyzer()

    def test_categorize_earnings(self):
        article = NewsArticle(
            id="1",
            title="Q4 Earnings Beat",
            summary="Strong revenue growth",
            source="S",
            url="u",
            published_at=datetime.now(UTC),
        )
        result = self.analyzer.categorize_article(article)
        assert result.category == NewsCategory.EARNINGS

    def test_categorize_macro(self):
        article = NewsArticle(
            id="2",
            title="Fed Raises Interest Rate",
            summary="Inflation concerns",
            source="S",
            url="u",
            published_at=datetime.now(UTC),
        )
        result = self.analyzer.categorize_article(article)
        assert result.category == NewsCategory.MACRO

    def test_categorize_crypto(self):
        article = NewsArticle(
            id="3",
            title="Bitcoin Surges Past $100K",
            summary="crypto market",
            source="S",
            url="u",
            published_at=datetime.now(UTC),
        )
        result = self.analyzer.categorize_article(article)
        assert result.category == NewsCategory.CRYPTO

    def test_categorize_company(self):
        article = NewsArticle(
            id="4",
            title="News",
            summary="S",
            source="S",
            url="u",
            published_at=datetime.now(UTC),
            tickers=["AAPL"],
        )
        result = self.analyzer.categorize_article(article)
        assert result.category == NewsCategory.COMPANY

    def test_fallback_summary_empty(self):
        summary = self.analyzer._generate_fallback_summary([])
        assert "No news" in summary

    def test_fallback_summary_bullish(self):
        articles = []
        for i in range(5):
            a = NewsArticle(
                id=str(i),
                title=f"Good {i}",
                summary="up",
                source="S",
                url="u",
                published_at=datetime.now(UTC),
            )
            a.sentiment = NewsSentiment.BULLISH
            articles.append(a)
        summary = self.analyzer._generate_fallback_summary(articles)
        assert "bullish" in summary.lower()

    def test_process_articles(self):
        """process_articles should apply sentiment + categorization."""
        articles = [
            NewsArticle(
                id="1",
                title="Great earnings report",
                summary="Revenue exceeded expectations",
                source="S",
                url="u",
                published_at=datetime.now(UTC),
            )
        ]
        # This calls analyze_sentiment (TextBlob) + categorize_article
        processed = self.analyzer.process_articles(articles)
        assert len(processed) == 1
        assert processed[0].category == NewsCategory.EARNINGS
