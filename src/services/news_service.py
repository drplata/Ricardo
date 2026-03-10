"""
News Aggregator Service

Fetches news from multiple free sources and uses Claude AI for
filtering, summarization, and sentiment analysis.

Free Sources:
- Yahoo Finance RSS
- Google News RSS
- Finnhub (free tier)
- Alpha Vantage News (free tier)
"""

import asyncio
import hashlib
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any
from urllib.parse import quote_plus

import requests

logger = logging.getLogger(__name__)


class NewsSentiment(StrEnum):
    """News sentiment classification."""

    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


class NewsCategory(StrEnum):
    """News category."""

    MARKET = "market"
    EARNINGS = "earnings"
    MACRO = "macro"
    SECTOR = "sector"
    COMPANY = "company"
    CRYPTO = "crypto"
    COMMODITIES = "commodities"


@dataclass
class NewsArticle:
    """Represents a news article."""

    id: str
    title: str
    summary: str
    source: str
    url: str
    published_at: datetime
    tickers: list[str] = field(default_factory=list)
    sentiment: NewsSentiment = NewsSentiment.NEUTRAL
    sentiment_score: float = 0.0  # -1 to 1
    category: NewsCategory = NewsCategory.MARKET
    ai_summary: str | None = None
    relevance_score: float = 0.5  # 0 to 1
    image_url: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "summary": self.summary,
            "source": self.source,
            "url": self.url,
            "published_at": self.published_at.isoformat(),
            "tickers": self.tickers,
            "sentiment": self.sentiment.value,
            "sentiment_score": self.sentiment_score,
            "category": self.category.value,
            "ai_summary": self.ai_summary,
            "relevance_score": self.relevance_score,
            "image_url": self.image_url,
        }


class NewsAggregator:
    """
    Aggregates news from multiple free sources.
    """

    # RSS Feed URLs
    YAHOO_FINANCE_RSS = "https://finance.yahoo.com/news/rssindex"
    GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
    MARKETWATCH_RSS = "https://feeds.marketwatch.com/marketwatch/topstories/"
    CNBC_RSS = "https://www.cnbc.com/id/100003114/device/rss/rss.html"

    # Finnhub API (free tier: 60 calls/minute)
    FINNHUB_NEWS_URL = "https://finnhub.io/api/v1/news"
    FINNHUB_COMPANY_NEWS_URL = "https://finnhub.io/api/v1/company-news"

    def __init__(self, finnhub_api_key: str = None, alpha_vantage_key: str = None):
        self.finnhub_api_key = finnhub_api_key
        self.alpha_vantage_key = alpha_vantage_key
        self._cache: dict[str, tuple] = {}  # key -> (data, timestamp)
        self._cache_ttl = 300  # 5 minutes
        self._cache_max_size = 200  # max cached queries

    def _get_cached(self, key: str) -> list[NewsArticle] | None:
        """Get cached data if not expired."""
        if key in self._cache:
            data, timestamp = self._cache[key]
            if datetime.now(UTC) - timestamp < timedelta(seconds=self._cache_ttl):
                return data
        return None

    def _set_cache(self, key: str, data: list[NewsArticle]):
        """Cache data with timestamp, evicting oldest if at capacity."""
        if len(self._cache) >= self._cache_max_size:
            # Evict expired entries first
            now = datetime.now(UTC)
            expired = [
                k
                for k, (_, ts) in self._cache.items()
                if now - ts >= timedelta(seconds=self._cache_ttl)
            ]
            for k in expired:
                del self._cache[k]
            # If still full, evict oldest 20%
            if len(self._cache) >= self._cache_max_size:
                oldest = sorted(self._cache, key=lambda k: self._cache[k][1])
                for k in oldest[: max(1, len(oldest) // 5)]:
                    del self._cache[k]
        self._cache[key] = (data, datetime.now(UTC))

    def _generate_id(self, title: str, url: str) -> str:
        """Generate unique ID for article."""
        return hashlib.md5(f"{title}{url}".encode()).hexdigest()[:12]

    def _parse_rss_date(self, date_str: str) -> datetime:
        """Parse various RSS date formats. Returns timezone-naive datetime."""
        formats = [
            "%a, %d %b %Y %H:%M:%S %z",
            "%a, %d %b %Y %H:%M:%S %Z",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d %H:%M:%S",
        ]
        for fmt in formats:
            try:
                dt = datetime.strptime(date_str.strip(), fmt)
                # Convert to UTC-aware datetime
                if dt.tzinfo is not None:
                    dt = dt.astimezone(UTC)
                else:
                    dt = dt.replace(tzinfo=UTC)
                return dt
            except ValueError:
                continue
        return datetime.now(UTC)

    def _extract_tickers(self, text: str) -> list[str]:
        """Extract stock tickers from text."""
        # Common patterns: $AAPL, (NASDAQ: AAPL), ticker: AAPL
        patterns = [
            r"\$([A-Z]{1,5})\b",
            r"\((?:NASDAQ|NYSE|AMEX):\s*([A-Z]{1,5})\)",
            r"\b([A-Z]{2,5})\b(?:\s+(?:stock|shares|Inc\.|Corp\.))",
        ]
        tickers = set()
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            tickers.update([m.upper() for m in matches])

        # Filter out common false positives
        false_positives = {
            "CEO",
            "CFO",
            "IPO",
            "ETF",
            "SEC",
            "FED",
            "GDP",
            "CPI",
            "API",
            "USA",
            "USD",
            "EUR",
        }
        return [t for t in tickers if t not in false_positives]

    def fetch_rss_feed(self, url: str, source_name: str) -> list[NewsArticle]:
        """Fetch and parse an RSS feed."""
        articles = []
        try:
            response = requests.get(
                url, timeout=10, headers={"User-Agent": "Mozilla/5.0 (compatible; NewsBot/1.0)"}
            )
            response.raise_for_status()

            root = ET.fromstring(response.content)

            # Handle both RSS and Atom formats
            items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")

            for item in items[:20]:  # Limit to 20 articles
                try:
                    # RSS format
                    title = item.findtext("title", "")
                    link = item.findtext("link", "")
                    description = item.findtext("description", "")
                    pub_date = item.findtext("pubDate", "")

                    # Atom format fallback
                    if not title:
                        title = item.findtext("{http://www.w3.org/2005/Atom}title", "")
                    if not link:
                        link_elem = item.find("{http://www.w3.org/2005/Atom}link")
                        link = link_elem.get("href", "") if link_elem is not None else ""
                    if not description:
                        description = item.findtext("{http://www.w3.org/2005/Atom}summary", "")
                    if not pub_date:
                        pub_date = item.findtext("{http://www.w3.org/2005/Atom}published", "")

                    if title and link:
                        # Clean HTML from description
                        description = re.sub(r"<[^>]+>", "", description)[:500]

                        article = NewsArticle(
                            id=self._generate_id(title, link),
                            title=title.strip(),
                            summary=description.strip(),
                            source=source_name,
                            url=link.strip(),
                            published_at=self._parse_rss_date(pub_date)
                            if pub_date
                            else datetime.now(UTC),
                            tickers=self._extract_tickers(f"{title} {description}"),
                        )
                        articles.append(article)
                except Exception as e:
                    logger.debug(f"Error parsing RSS item: {e}")
                    continue

        except Exception as e:
            logger.warning(f"Error fetching RSS feed {url}: {e}")

        return articles

    def fetch_finnhub_news(self, category: str = "general") -> list[NewsArticle]:
        """Fetch general market news from Finnhub."""
        if not self.finnhub_api_key:
            return []

        articles = []
        try:
            response = requests.get(
                self.FINNHUB_NEWS_URL,
                params={"category": category, "token": self.finnhub_api_key},
                timeout=10,
            )
            response.raise_for_status()

            for item in response.json()[:20]:
                try:
                    article = NewsArticle(
                        id=str(item.get("id", self._generate_id(item["headline"], item["url"]))),
                        title=item.get("headline", ""),
                        summary=item.get("summary", "")[:500],
                        source=item.get("source", "Finnhub"),
                        url=item.get("url", ""),
                        published_at=datetime.fromtimestamp(item.get("datetime", 0)),
                        tickers=self._extract_tickers(item.get("headline", "")),
                        image_url=item.get("image"),
                    )
                    articles.append(article)
                except Exception as e:
                    logger.debug(f"Error parsing Finnhub item: {e}")

        except Exception as e:
            logger.warning(f"Error fetching Finnhub news: {e}")

        return articles

    def fetch_company_news(self, ticker: str) -> list[NewsArticle]:
        """Fetch news for a specific company."""
        if not self.finnhub_api_key:
            # Fallback to Google News RSS
            return self.fetch_rss_feed(
                self.GOOGLE_NEWS_RSS.format(query=quote_plus(f"{ticker} stock")), "Google News"
            )

        articles = []
        try:
            today = datetime.now(UTC)
            from_date = (today - timedelta(days=7)).strftime("%Y-%m-%d")
            to_date = today.strftime("%Y-%m-%d")

            response = requests.get(
                self.FINNHUB_COMPANY_NEWS_URL,
                params={
                    "symbol": ticker.upper(),
                    "from": from_date,
                    "to": to_date,
                    "token": self.finnhub_api_key,
                },
                timeout=10,
            )
            response.raise_for_status()

            for item in response.json()[:15]:
                try:
                    article = NewsArticle(
                        id=str(item.get("id", self._generate_id(item["headline"], item["url"]))),
                        title=item.get("headline", ""),
                        summary=item.get("summary", "")[:500],
                        source=item.get("source", "Finnhub"),
                        url=item.get("url", ""),
                        published_at=datetime.fromtimestamp(item.get("datetime", 0)),
                        tickers=[ticker.upper()],
                        image_url=item.get("image"),
                    )
                    articles.append(article)
                except Exception as e:
                    logger.debug(f"Error parsing company news item: {e}")

        except Exception as e:
            logger.warning(f"Error fetching company news for {ticker}: {e}")
            # Fallback to Google News
            return self.fetch_rss_feed(
                self.GOOGLE_NEWS_RSS.format(query=quote_plus(f"{ticker} stock")), "Google News"
            )

        return articles

    def get_market_news(self, refresh: bool = False) -> list[NewsArticle]:
        """Get aggregated market news from all sources."""
        cache_key = "market_news"

        if not refresh:
            cached = self._get_cached(cache_key)
            if cached:
                return cached

        all_articles = []

        # Fetch from multiple sources
        sources = [
            (self.YAHOO_FINANCE_RSS, "Yahoo Finance"),
            (self.MARKETWATCH_RSS, "MarketWatch"),
            (self.CNBC_RSS, "CNBC"),
        ]

        for url, name in sources:
            articles = self.fetch_rss_feed(url, name)
            all_articles.extend(articles)

        # Add Finnhub news if available
        finnhub_articles = self.fetch_finnhub_news()
        all_articles.extend(finnhub_articles)

        # Deduplicate by title similarity
        seen_titles = set()
        unique_articles = []
        for article in all_articles:
            title_key = article.title.lower()[:50]
            if title_key not in seen_titles:
                seen_titles.add(title_key)
                unique_articles.append(article)

        # Sort by date
        unique_articles.sort(key=lambda x: x.published_at, reverse=True)

        self._set_cache(cache_key, unique_articles[:50])
        return unique_articles[:50]

    def get_portfolio_news(self, tickers: list[str], refresh: bool = False) -> list[NewsArticle]:
        """Get news relevant to portfolio tickers."""
        if not tickers:
            return []

        cache_key = f"portfolio_news_{'_'.join(sorted(tickers[:5]))}"

        if not refresh:
            cached = self._get_cached(cache_key)
            if cached:
                return cached

        all_articles = []

        # Fetch news for each ticker (limit to avoid rate limits)
        for ticker in tickers[:10]:
            articles = self.fetch_company_news(ticker)
            all_articles.extend(articles)

        # Deduplicate
        seen_ids = set()
        unique_articles = []
        for article in all_articles:
            if article.id not in seen_ids:
                seen_ids.add(article.id)
                unique_articles.append(article)

        # Sort by date
        unique_articles.sort(key=lambda x: x.published_at, reverse=True)

        self._set_cache(cache_key, unique_articles[:30])
        return unique_articles[:30]


class NewsAIAnalyzer:
    """
    Uses Claude AI to analyze, filter, and summarize news.
    """

    def __init__(self):
        self._claude_service = None

    @property
    def claude_service(self):
        """Lazy load Claude service."""
        if self._claude_service is None:
            try:
                from src.services.claude_service import get_claude_service

                self._claude_service = get_claude_service()
            except ImportError:
                logger.warning("Claude service not available")
        return self._claude_service

    def analyze_sentiment(self, article: NewsArticle) -> NewsArticle:
        """Analyze sentiment of a news article using VADER (fast, no API needed)."""
        try:
            from nltk.sentiment import SentimentIntensityAnalyzer

            sia = SentimentIntensityAnalyzer()

            text = f"{article.title} {article.summary}"
            scores = sia.polarity_scores(text)

            compound = scores["compound"]
            article.sentiment_score = compound

            if compound >= 0.2:
                article.sentiment = NewsSentiment.BULLISH
            elif compound <= -0.2:
                article.sentiment = NewsSentiment.BEARISH
            else:
                article.sentiment = NewsSentiment.NEUTRAL

        except Exception as e:
            logger.debug(f"Sentiment analysis failed: {e}")

        return article

    def categorize_article(self, article: NewsArticle) -> NewsArticle:
        """Categorize article based on keywords."""
        text = f"{article.title} {article.summary}".lower()

        category_keywords = {
            NewsCategory.EARNINGS: ["earnings", "revenue", "profit", "eps", "quarter", "fiscal"],
            NewsCategory.MACRO: [
                "fed",
                "interest rate",
                "inflation",
                "gdp",
                "unemployment",
                "economy",
            ],
            NewsCategory.CRYPTO: ["bitcoin", "crypto", "ethereum", "blockchain", "btc", "eth"],
            NewsCategory.COMMODITIES: ["oil", "gold", "silver", "commodity", "crude", "wti"],
            NewsCategory.SECTOR: [
                "sector",
                "industry",
                "tech stocks",
                "financial sector",
                "healthcare",
            ],
        }

        for category, keywords in category_keywords.items():
            if any(kw in text for kw in keywords):
                article.category = category
                break

        if article.tickers:
            article.category = NewsCategory.COMPANY

        return article

    def generate_ai_summary(self, articles: list[NewsArticle], context: str = "market") -> str:
        """Generate AI summary of multiple articles using Claude."""
        if not self.claude_service or not articles:
            return self._generate_fallback_summary(articles)

        # Prepare articles text
        articles_text = "\n\n".join(
            [f"**{a.title}** ({a.source})\n{a.summary}" for a in articles[:10]]
        )

        prompt = f"""Analyze the following {context} news articles and provide:

1. **Key Themes** (3-4 bullet points of major market themes)
2. **Market Sentiment** (overall bullish/bearish/neutral with brief explanation)
3. **Key Movers** (stocks/sectors mentioned and why they're moving)
4. **What to Watch** (2-3 things investors should monitor)

Keep the response concise and actionable for retail investors.

NEWS ARTICLES:
{articles_text}
"""

        try:
            response = self.claude_service.generate_response(
                prompt,
                system_prompt="You are a financial news analyst providing clear, concise market summaries for retail investors. Be objective and factual.",
                max_tokens=800,
            )
            return response
        except Exception as e:
            logger.warning(f"Claude summary failed: {e}")
            return self._generate_fallback_summary(articles)

    def _generate_fallback_summary(self, articles: list[NewsArticle]) -> str:
        """Generate a simple summary without AI."""
        if not articles:
            return "No news articles available at this time."

        # Count sentiments
        bullish = sum(1 for a in articles if a.sentiment == NewsSentiment.BULLISH)
        bearish = sum(1 for a in articles if a.sentiment == NewsSentiment.BEARISH)

        sentiment = "neutral"
        if bullish > bearish * 1.5:
            sentiment = "slightly bullish"
        elif bearish > bullish * 1.5:
            sentiment = "slightly bearish"

        # Get top tickers mentioned
        ticker_counts = {}
        for article in articles:
            for ticker in article.tickers:
                ticker_counts[ticker] = ticker_counts.get(ticker, 0) + 1

        top_tickers = sorted(ticker_counts.items(), key=lambda x: x[1], reverse=True)[:5]

        summary = f"""### Market News Summary

**Overall Sentiment:** {sentiment.title()} ({bullish} positive, {bearish} negative articles)

**Most Mentioned Stocks:** {", ".join([t[0] for t in top_tickers]) if top_tickers else "None identified"}

**Recent Headlines:**
"""
        for article in articles[:5]:
            emoji = (
                "🟢"
                if article.sentiment == NewsSentiment.BULLISH
                else "🔴"
                if article.sentiment == NewsSentiment.BEARISH
                else "⚪"
            )
            summary += f"\n{emoji} {article.title}"

        return summary

    def process_articles(self, articles: list[NewsArticle]) -> list[NewsArticle]:
        """Process all articles with sentiment and categorization."""
        processed = []
        for article in articles:
            article = self.analyze_sentiment(article)
            article = self.categorize_article(article)
            processed.append(article)
        return processed


# Global instances
_news_aggregator: NewsAggregator | None = None
_news_analyzer: NewsAIAnalyzer | None = None


def get_news_aggregator() -> NewsAggregator:
    """Get or create news aggregator singleton."""
    global _news_aggregator
    if _news_aggregator is None:
        # Try to get API keys from config
        try:
            from src.config.settings import config

            finnhub_key = getattr(config, "FINNHUB_API_KEY", None)
            alpha_key = getattr(config, "ALPHA_VANTAGE_KEY", None)
        except Exception:
            finnhub_key = None
            alpha_key = None

        _news_aggregator = NewsAggregator(finnhub_api_key=finnhub_key, alpha_vantage_key=alpha_key)
    return _news_aggregator


def get_news_analyzer() -> NewsAIAnalyzer:
    """Get or create news analyzer singleton."""
    global _news_analyzer
    if _news_analyzer is None:
        _news_analyzer = NewsAIAnalyzer()
    return _news_analyzer


# Convenience functions
def get_market_news(refresh: bool = False) -> list[NewsArticle]:
    """Get processed market news."""
    aggregator = get_news_aggregator()
    analyzer = get_news_analyzer()

    articles = aggregator.get_market_news(refresh=refresh)
    return analyzer.process_articles(articles)


def get_portfolio_news(tickers: list[str], refresh: bool = False) -> list[NewsArticle]:
    """Get processed news for portfolio tickers."""
    aggregator = get_news_aggregator()
    analyzer = get_news_analyzer()

    articles = aggregator.get_portfolio_news(tickers, refresh=refresh)
    return analyzer.process_articles(articles)


def get_ai_market_summary(articles: list[NewsArticle] = None) -> str:
    """Get AI-generated market summary."""
    analyzer = get_news_analyzer()

    if articles is None:
        articles = get_market_news()

    return analyzer.generate_ai_summary(articles, context="market")


def get_ai_portfolio_summary(tickers: list[str]) -> str:
    """Get AI-generated portfolio news summary."""
    analyzer = get_news_analyzer()
    articles = get_portfolio_news(tickers)

    return analyzer.generate_ai_summary(articles, context=f"portfolio ({', '.join(tickers[:5])})")


class NewsService:
    """
    High-level news service for API routes.
    Wraps NewsAggregator and NewsAIAnalyzer.
    """

    def __init__(self):
        self._aggregator = get_news_aggregator()
        self._analyzer = get_news_analyzer()

    async def get_market_news(
        self, limit: int = 20, category: str | None = None
    ) -> list[dict[str, Any]]:
        """
        Get latest market news.

        Args:
            limit: Maximum number of articles to return
            category: Optional category filter

        Returns:
            List of news articles as dictionaries
        """
        try:
            # Get articles from aggregator (synchronous)
            loop = asyncio.get_event_loop()
            articles = await loop.run_in_executor(
                None, lambda: self._aggregator.get_market_news(refresh=True)
            )

            # Process with AI analyzer
            processed = self._analyzer.process_articles(articles)

            # Filter by category if specified
            if category:
                category_enum = NewsCategory(category.lower())
                processed = [a for a in processed if a.category == category_enum]

            # Limit results
            processed = processed[:limit]

            return [a.to_dict() for a in processed]

        except Exception as e:
            logger.error(f"Error getting market news: {e}")
            # Return empty list on error
            return []

    async def get_stock_news(self, symbol: str, limit: int = 10) -> list[dict[str, Any]]:
        """
        Get news for a specific stock.

        Args:
            symbol: Stock ticker symbol
            limit: Maximum number of articles to return

        Returns:
            List of news articles as dictionaries
        """
        try:
            # Get articles from aggregator
            loop = asyncio.get_event_loop()
            articles = await loop.run_in_executor(
                None, lambda: self._aggregator.get_portfolio_news([symbol], refresh=True)
            )

            # Process with AI analyzer
            processed = self._analyzer.process_articles(articles)

            # Limit results
            processed = processed[:limit]

            return [a.to_dict() for a in processed]

        except Exception as e:
            logger.error(f"Error getting news for {symbol}: {e}")
            return []
