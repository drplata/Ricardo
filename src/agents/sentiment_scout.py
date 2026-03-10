"""
Sentiment Scout Agent

Analyzes market sentiment from news and social media.
Uses FinBERT (finance-tuned BERT) as the primary NLP model with
TextBlob as a lightweight fallback. Panic keyword detection runs
independently of the model choice.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from duckduckgo_search import DDGS
from textblob import TextBlob

logger = logging.getLogger(__name__)


# Panic keywords that trigger negative sentiment override
PANIC_KEYWORDS = {
    "critical": [
        "fraud",
        "bankrupt",
        "bankruptcy",
        "delisted",
        "sec investigation",
        "securities fraud",
        "ponzi",
        "indictment",
        "criminal charges",
        "accounting fraud",
    ],
    "high": [
        "lawsuit",
        "class action",
        "recall",
        "data breach",
        "scandal",
        "accounting irregularities",
        "restatement",
        "ceo resign",
        "cfo resign",
        "investigation",
        "subpoena",
        "whistleblower",
    ],
    "medium": [
        "downgrade",
        "layoffs",
        "guidance cut",
        "miss estimates",
        "warning",
        "default risk",
        "debt concern",
        "margin pressure",
        "revenue decline",
    ],
}


@dataclass
class NewsItem:
    """Analyzed news article."""

    title: str
    body: str
    source: str
    date: str
    url: str
    sentiment_score: float
    sentiment_label: str
    panic_keywords: list[str] = field(default_factory=list)
    model_used: str = "textblob"


@dataclass
class SentimentAnalysis:
    """Complete sentiment analysis result."""

    ticker: str
    company_name: str

    # Aggregate sentiment
    sentiment_score: float  # -1.0 to 1.0
    sentiment_label: str  # "positive", "negative", "neutral"

    # Panic detection
    panic_detected: bool
    panic_keywords: list[str] = field(default_factory=list)
    panic_severity: str = "none"  # "none", "medium", "high", "critical"

    # News analysis
    news_analyzed: int = 0
    news_items: list[NewsItem] = field(default_factory=list)

    # Confidence
    confidence: float = 0.0

    # Summary
    summary: str = ""

    # Model transparency
    model_used: str = "textblob"

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "company_name": self.company_name,
            "sentiment_score": self.sentiment_score,
            "sentiment_label": self.sentiment_label,
            "panic_detected": self.panic_detected,
            "panic_keywords": self.panic_keywords,
            "panic_severity": self.panic_severity,
            "news_analyzed": self.news_analyzed,
            "news_items": [
                {
                    "title": item.title,
                    "source": item.source,
                    "date": item.date,
                    "url": item.url,
                    "sentiment_score": item.sentiment_score,
                    "sentiment_label": item.sentiment_label,
                    "panic_keywords": item.panic_keywords,
                    "model_used": item.model_used,
                }
                for item in self.news_items
            ],
            "confidence": self.confidence,
            "summary": self.summary,
            "model_used": self.model_used,
        }


class SentimentScout:
    """
    News and sentiment analysis agent.

    Sources:
        - DuckDuckGo News Search
        - RSS Feeds (configurable)

    Analysis:
        - FinBERT (primary) — finance-tuned BERT via HuggingFace Inference API
        - TextBlob (fallback) — lexicon-based sentiment
        - Panic keyword detection (always runs)
    """

    def __init__(self, cache_ttl: int = 1800, use_finbert: bool = True):
        """
        Initialize Sentiment Scout.

        Args:
            cache_ttl: Cache time-to-live in seconds (default 30 min)
            use_finbert: Whether to attempt FinBERT before falling back to TextBlob
        """
        self.cache_ttl = cache_ttl
        self.use_finbert = use_finbert
        # Cache with TTL: {key: (data, timestamp)}
        self._cache: dict[str, tuple[SentimentAnalysis, float]] = {}
        # Lazy-initialized FinBERT service
        self._finbert = None
        self._finbert_initialized = False

    def _get_finbert(self):
        """Lazy-load FinBertService to avoid import-time side effects."""
        if not self._finbert_initialized:
            self._finbert_initialized = True
            if self.use_finbert:
                try:
                    from src.services.finbert_service import FinBertService

                    svc = FinBertService()
                    if svc.is_configured:
                        self._finbert = svc
                        logger.info("FinBERT sentiment model enabled")
                    else:
                        logger.info("FinBERT disabled — no HF_TOKEN configured")
                except Exception as e:
                    logger.warning("Failed to initialize FinBERT: %s", e)
        return self._finbert

    def search_news(self, ticker: str, num_results: int = 5) -> list[dict]:
        """
        Search for news articles about a stock.

        Args:
            ticker: Stock ticker symbol
            num_results: Number of articles to fetch

        Returns:
            List of news article dictionaries
        """
        query = f"{ticker} stock news"
        news_items = []

        try:
            with DDGS() as ddgs:
                results = list(ddgs.news(query, max_results=num_results))

                for result in results:
                    news_items.append(
                        {
                            "title": result.get("title", ""),
                            "body": result.get("body", ""),
                            "source": result.get("source", ""),
                            "date": result.get("date", ""),
                            "url": result.get("url", ""),
                        }
                    )

        except Exception as e:
            logger.warning(f"Failed to fetch news for {ticker}: {e}")
            news_items = self._get_mock_news(ticker)

        return news_items

    def analyze_sentiment(self, text: str) -> tuple[float, str, str]:
        """
        Analyze sentiment — tries FinBERT first, falls back to TextBlob.

        Args:
            text: Text to analyze

        Returns:
            Tuple of (polarity score, label, model_used)
        """
        if not text or not text.strip():
            return 0.0, "neutral", "none"

        # Try FinBERT first
        finbert = self._get_finbert()
        if finbert is not None:
            result = finbert.analyze_text(text)
            if result is not None:
                return result.score, result.label, "finbert"

        # Fallback to TextBlob
        return self._textblob_sentiment(text)

    @staticmethod
    def _textblob_sentiment(text: str) -> tuple[float, str, str]:
        """TextBlob lexicon-based sentiment analysis."""
        try:
            analysis = TextBlob(text)
            polarity = analysis.sentiment.polarity

            if polarity > 0.1:
                label = "positive"
            elif polarity < -0.1:
                label = "negative"
            else:
                label = "neutral"

            return polarity, label, "textblob"

        except Exception as e:
            logger.warning(f"TextBlob sentiment error: {e}")
            return 0.0, "neutral", "textblob"

    def detect_panic_keywords(self, text: str) -> tuple[list[str], str]:
        """
        Detect panic-inducing keywords in text.

        Args:
            text: Text to analyze

        Returns:
            Tuple of (keywords found, severity level)
        """
        if not text:
            return [], "none"

        text_lower = text.lower()
        found_keywords = []
        max_severity = "none"

        severity_order = {"none": 0, "medium": 1, "high": 2, "critical": 3}

        for severity, keywords in PANIC_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text_lower:
                    found_keywords.append(keyword)
                    if severity_order.get(severity, 0) > severity_order.get(max_severity, 0):
                        max_severity = severity

        return list(set(found_keywords)), max_severity

    def get_sentiment_score(self, ticker: str, num_articles: int = 5) -> dict[str, Any]:
        """
        Legacy interface returning dictionary.

        Args:
            ticker: Stock ticker symbol
            num_articles: Number of articles to analyze

        Returns:
            Dictionary with sentiment results
        """
        analysis = self.analyze(ticker, num_articles=num_articles)
        return {
            "ticker": analysis.ticker,
            "sentiment_score": analysis.sentiment_score,
            "average_sentiment": analysis.sentiment_score,
            "panic_detected": analysis.panic_detected,
            "panic_keywords": analysis.panic_keywords,
        }

    def analyze(
        self, ticker: str, company_name: str = "", num_articles: int = 5, days_back: int = 7
    ) -> SentimentAnalysis:
        """
        Perform comprehensive sentiment analysis.

        Args:
            ticker: Stock ticker symbol
            company_name: Company name for search
            num_articles: Number of articles to analyze
            days_back: Look back period (for future RSS implementation)

        Returns:
            SentimentAnalysis with all metrics
        """
        # Check cache with TTL
        cache_key = f"{ticker}_{num_articles}"
        if cache_key in self._cache:
            cached_result, cached_time = self._cache[cache_key]
            if time.time() - cached_time < self.cache_ttl:
                return cached_result
            # Expired, remove from cache
            del self._cache[cache_key]

        # Fetch news
        news_items = self.search_news(ticker, num_articles)

        # Also search by company name if provided
        if company_name and company_name != ticker:
            company_news = self.search_news(company_name, num_articles // 2)
            # Deduplicate by title
            existing_titles = {item["title"] for item in news_items}
            for item in company_news:
                if item["title"] not in existing_titles:
                    news_items.append(item)

        if not news_items:
            return SentimentAnalysis(
                ticker=ticker,
                company_name=company_name or ticker,
                sentiment_score=0.0,
                sentiment_label="neutral",
                panic_detected=False,
                confidence=0.0,
                summary="No news articles found",
            )

        # Analyze each article
        analyzed_items = []
        sentiment_scores = []
        all_panic_keywords = []
        max_severity = "none"
        severity_order = {"none": 0, "medium": 1, "high": 2, "critical": 3}
        models_used: set[str] = set()

        # Try batch FinBERT for efficiency
        texts = [f"{a.get('title', '')} {a.get('body', '')}" for a in news_items]
        finbert_results = self._try_batch_finbert(texts)

        for idx, article in enumerate(news_items):
            full_text = texts[idx]

            # Use batch FinBERT result if available, otherwise per-article fallback
            if finbert_results and finbert_results[idx] is not None:
                fb = finbert_results[idx]
                score, label, model = fb.score, fb.label, "finbert"
            else:
                score, label, model = self.analyze_sentiment(full_text)

            sentiment_scores.append(score)
            models_used.add(model)

            # Check for panic keywords
            keywords, severity = self.detect_panic_keywords(full_text)

            if keywords:
                all_panic_keywords.extend(keywords)
                if severity_order.get(severity, 0) > severity_order.get(max_severity, 0):
                    max_severity = severity

            analyzed_items.append(
                NewsItem(
                    title=article.get("title", ""),
                    body=article.get("body", ""),
                    source=article.get("source", ""),
                    date=article.get("date", ""),
                    url=article.get("url", ""),
                    sentiment_score=score,
                    sentiment_label=label,
                    panic_keywords=keywords,
                    model_used=model,
                )
            )

        # Calculate aggregate sentiment
        unique_panic_keywords = list(set(all_panic_keywords))

        if unique_panic_keywords and max_severity in ["critical", "high"]:
            # Override sentiment if critical panic detected
            avg_sentiment = -1.0
            sentiment_label = "negative"
        else:
            avg_sentiment = sum(sentiment_scores) / len(sentiment_scores)

            if avg_sentiment > 0.1:
                sentiment_label = "positive"
            elif avg_sentiment < -0.1:
                sentiment_label = "negative"
            else:
                sentiment_label = "neutral"

        # Calculate confidence — FinBERT gets a bonus
        if len(sentiment_scores) > 1:
            agreement = 1 - (max(sentiment_scores) - min(sentiment_scores)) / 2
        else:
            agreement = 0.5

        base_confidence = min((len(news_items) / num_articles) * 50 + agreement * 50, 100)
        # FinBERT confidence bonus (up to +10 points)
        finbert_ratio = sum(1 for m in models_used if m == "finbert") / max(len(models_used), 1)
        confidence = min(base_confidence + finbert_ratio * 10, 100)

        # Determine primary model
        primary_model = "finbert" if "finbert" in models_used else "textblob"

        # Generate summary
        summary = self._generate_summary(
            ticker, sentiment_label, len(news_items), unique_panic_keywords, primary_model
        )

        result = SentimentAnalysis(
            ticker=ticker,
            company_name=company_name or ticker,
            sentiment_score=avg_sentiment,
            sentiment_label=sentiment_label,
            panic_detected=len(unique_panic_keywords) > 0,
            panic_keywords=unique_panic_keywords,
            panic_severity=max_severity,
            news_analyzed=len(news_items),
            news_items=analyzed_items,
            confidence=confidence,
            summary=summary,
            model_used=primary_model,
        )

        # Cache result with timestamp for TTL
        self._cache[cache_key] = (result, time.time())

        return result

    def _try_batch_finbert(self, texts: list[str]) -> list | None:
        """Attempt batch FinBERT analysis. Returns None if unavailable."""
        finbert = self._get_finbert()
        if finbert is None:
            return None
        try:
            results = finbert.analyze_batch(texts)
            # If all results are None, batch failed
            if all(r is None for r in results):
                return None
            return results
        except Exception as e:
            logger.warning("Batch FinBERT failed: %s", e)
            return None

    def _generate_summary(
        self,
        ticker: str,
        sentiment_label: str,
        news_count: int,
        panic_keywords: list[str],
        model: str = "textblob",
    ) -> str:
        """Generate a brief summary of sentiment analysis."""
        model_tag = " (FinBERT)" if model == "finbert" else ""
        if panic_keywords:
            return (
                f"⚠️ CAUTION: {ticker} news contains concerning keywords: "
                f"{', '.join(panic_keywords[:3])}. "
                f"Analyzed {news_count} articles{model_tag} with overall negative sentiment."
            )
        elif sentiment_label == "positive":
            return (
                f"✅ {ticker} shows positive market sentiment based on "
                f"{news_count} recent news articles{model_tag}."
            )
        elif sentiment_label == "negative":
            return (
                f"⚠️ {ticker} shows negative market sentiment based on "
                f"{news_count} recent news articles{model_tag}."
            )
        else:
            return (
                f"➡️ {ticker} shows neutral market sentiment based on "
                f"{news_count} recent news articles{model_tag}."
            )

    def _get_mock_news(self, ticker: str) -> list[dict]:
        """Return mock news for development/testing."""
        return [
            {
                "title": f"{ticker} Reports Strong Quarterly Earnings",
                "body": f"{ticker} exceeded analyst expectations with strong revenue growth.",
                "source": "Mock Finance",
                "date": "2026-01-27",
                "url": "https://example.com/news/1",
            },
            {
                "title": f"Analysts Bullish on {ticker}",
                "body": f"Wall Street maintains positive outlook for {ticker}.",
                "source": "Mock Finance",
                "date": "2026-01-26",
                "url": "https://example.com/news/2",
            },
        ]

    async def analyze_async(
        self, ticker: str, company_name: str = "", num_articles: int = 5
    ) -> SentimentAnalysis:
        """Async wrapper for analyze - runs in thread pool to avoid blocking."""
        import asyncio

        return await asyncio.to_thread(self.analyze, ticker, company_name, num_articles)


# Alias for backward compatibility (used by analysis.py route)
SentimentScoutAgent = SentimentScout
