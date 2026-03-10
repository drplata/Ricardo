"""
Sentiment Analyzer Module

Analyzes market sentiment from news articles and text using
FinBERT (primary) or TextBlob (fallback), with panic keyword detection.
"""

import logging
from dataclasses import dataclass, field

from duckduckgo_search import DDGS
from textblob import TextBlob

logger = logging.getLogger(__name__)


# Keywords that trigger panic mode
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
    ],
    "high": [
        "lawsuit",
        "recall",
        "data breach",
        "scandal",
        "accounting irregularities",
        "restatement",
        "class action",
        "ceo resign",
        "cfo resign",
        "investigation",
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
    ],
}

# Module-level lazy FinBERT instance
_finbert_service = None
_finbert_checked = False


def _get_finbert():
    """Lazy-load FinBertService at module level."""
    global _finbert_service, _finbert_checked
    if not _finbert_checked:
        _finbert_checked = True
        try:
            from src.services.finbert_service import FinBertService

            svc = FinBertService()
            if svc.is_configured:
                _finbert_service = svc
        except Exception:
            pass  # FinBERT is optional — TextBlob fallback is always available
    return _finbert_service


@dataclass
class SentimentResult:
    """Result of sentiment analysis."""

    ticker: str
    sentiment_score: float  # -1.0 to 1.0
    sentiment_label: str  # "positive", "negative", "neutral"
    panic_detected: bool
    panic_keywords_found: list[str] = field(default_factory=list)
    panic_severity: str = "none"  # "none", "medium", "high", "critical"
    news_analyzed: int = 0
    news_items: list[dict] = field(default_factory=list)
    confidence: float = 0.0
    model_used: str = "textblob"

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "ticker": self.ticker,
            "sentiment_score": self.sentiment_score,
            "sentiment_label": self.sentiment_label,
            "panic_detected": self.panic_detected,
            "panic_keywords_found": self.panic_keywords_found,
            "panic_severity": self.panic_severity,
            "news_analyzed": self.news_analyzed,
            "confidence": self.confidence,
            "model_used": self.model_used,
        }


def fetch_news(ticker: str, num_results: int = 5) -> list[dict]:
    """
    Fetch news articles for a ticker using DuckDuckGo.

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
        # Return mock data for development
        news_items = _get_mock_news(ticker)

    return news_items


def analyze_sentiment(text: str) -> tuple[float, str]:
    """
    Analyze sentiment — tries FinBERT first, falls back to TextBlob.

    Args:
        text: Text to analyze

    Returns:
        Tuple of (polarity score, label)
    """
    if not text or not text.strip():
        return 0.0, "neutral"

    # Try FinBERT
    finbert = _get_finbert()
    if finbert is not None:
        result = finbert.analyze_text(text)
        if result is not None:
            return result.score, result.label

    # Fallback to TextBlob
    try:
        analysis = TextBlob(text)
        polarity = analysis.sentiment.polarity

        if polarity > 0.1:
            label = "positive"
        elif polarity < -0.1:
            label = "negative"
        else:
            label = "neutral"

        return polarity, label

    except Exception as e:
        logger.warning(f"Sentiment analysis failed: {e}")
        return 0.0, "neutral"


def detect_panic_keywords(text: str) -> tuple[bool, list[str], str]:
    """
    Detect panic-inducing keywords in text.

    Args:
        text: Text to analyze

    Returns:
        Tuple of (panic_detected, keywords_found, severity)
    """
    if not text:
        return False, [], "none"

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

    panic_detected = len(found_keywords) > 0

    return panic_detected, found_keywords, max_severity


def get_sentiment_score(ticker: str, num_articles: int = 5) -> SentimentResult:
    """
    Get comprehensive sentiment analysis for a stock.

    Args:
        ticker: Stock ticker symbol
        num_articles: Number of news articles to analyze

    Returns:
        SentimentResult with all sentiment metrics
    """
    # Fetch news
    news_items = fetch_news(ticker, num_articles)

    if not news_items:
        return SentimentResult(
            ticker=ticker,
            sentiment_score=0.0,
            sentiment_label="neutral",
            panic_detected=False,
            confidence=0.0,
        )

    # Analyze each article
    sentiment_scores = []
    all_panic_keywords = []
    max_severity = "none"
    severity_order = {"none": 0, "medium": 1, "high": 2, "critical": 3}

    analyzed_news = []

    for article in news_items:
        # Combine title and body for analysis
        full_text = f"{article.get('title', '')} {article.get('body', '')}"

        # Get sentiment
        score, label = analyze_sentiment(full_text)
        sentiment_scores.append(score)

        # Check for panic keywords
        panic, keywords, severity = detect_panic_keywords(full_text)

        if panic:
            all_panic_keywords.extend(keywords)
            if severity_order.get(severity, 0) > severity_order.get(max_severity, 0):
                max_severity = severity

        analyzed_news.append(
            {
                **article,
                "sentiment_score": score,
                "sentiment_label": label,
                "panic_keywords": keywords,
            }
        )

    # Calculate aggregate sentiment
    if all_panic_keywords and max_severity in ["critical", "high"]:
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

    # Calculate confidence based on article count and agreement
    agreement = (
        1 - (max(sentiment_scores) - min(sentiment_scores)) / 2
        if len(sentiment_scores) > 1
        else 0.5
    )
    confidence = min((len(news_items) / num_articles) * 50 + agreement * 50, 100)

    # Remove duplicates from panic keywords
    unique_keywords = list(set(all_panic_keywords))

    # Determine model
    finbert = _get_finbert()
    model = "finbert" if (finbert is not None and finbert._available is not False) else "textblob"

    return SentimentResult(
        ticker=ticker,
        sentiment_score=avg_sentiment,
        sentiment_label=sentiment_label,
        panic_detected=len(unique_keywords) > 0,
        panic_keywords_found=unique_keywords,
        panic_severity=max_severity,
        news_analyzed=len(news_items),
        news_items=analyzed_news,
        confidence=confidence,
        model_used=model,
    )


def analyze_text_batch(texts: list[str]) -> list[tuple[float, str]]:
    """
    Analyze sentiment for a batch of texts.

    Args:
        texts: List of texts to analyze

    Returns:
        List of (polarity, label) tuples
    """
    return [analyze_sentiment(text) for text in texts]


def _get_mock_news(ticker: str) -> list[dict]:
    """
    Return mock news data for development/testing.

    Args:
        ticker: Stock ticker symbol

    Returns:
        List of mock news articles
    """
    return [
        {
            "title": f"{ticker} Reports Strong Quarterly Earnings",
            "body": (
                f"{ticker} exceeded analyst expectations with strong revenue growth"
                " and improved margins."
            ),
            "source": "Mock Finance News",
            "date": "2026-01-27",
            "url": "https://example.com/news/1",
        },
        {
            "title": f"Analysts Remain Bullish on {ticker}",
            "body": (
                f"Wall Street analysts maintain positive outlook for {ticker} amid sector growth."
            ),
            "source": "Mock Finance News",
            "date": "2026-01-26",
            "url": "https://example.com/news/2",
        },
    ]


# Async wrapper for compatibility
async def get_sentiment_score_async(ticker: str, num_articles: int = 5) -> SentimentResult:
    """Async wrapper for get_sentiment_score."""
    return get_sentiment_score(ticker, num_articles)
