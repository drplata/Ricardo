"""
Search Tools Module

Provides web search capabilities for news and company information
using DuckDuckGo Search API.
"""

import logging

from duckduckgo_search import DDGS

logger = logging.getLogger(__name__)


def search_stock_news(ticker: str, num_results: int = 5) -> list[dict[str, str]]:
    """
    Search for news articles related to a specific stock ticker using DuckDuckGo.

    Args:
        ticker: The stock ticker symbol to search for
        num_results: Number of news articles to retrieve (default: 5)

    Returns:
        List of dictionaries containing title, link, and body of each article
    """
    query = f"{ticker} stock news"
    news_articles = []

    try:
        with DDGS() as ddgs:
            results = list(ddgs.news(query, max_results=num_results))

            for result in results:
                news_articles.append(
                    {
                        "title": result.get("title", ""),
                        "link": result.get("url", ""),
                        "body": result.get("body", ""),
                        "source": result.get("source", ""),
                        "date": result.get("date", ""),
                    }
                )

    except Exception as e:
        logger.warning(f"Failed to fetch news for {ticker}: {e}")
        # Return mock data in case of API failure
        news_articles = _get_mock_news(ticker)

    return news_articles


def search_company_info(company_name: str) -> dict[str, str]:
    """
    Search for general information about a company using DuckDuckGo.

    Args:
        company_name: The name of the company to search for

    Returns:
        Dictionary containing title, link, and snippet of the top result
    """
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(company_name, max_results=1))

            if results:
                return {
                    "title": results[0].get("title", ""),
                    "link": results[0].get("href", ""),
                    "snippet": results[0].get("body", ""),
                }

    except Exception as e:
        logger.warning(f"Failed to search for {company_name}: {e}")

    return {}


def search_web(query: str, num_results: int = 10) -> list[dict[str, str]]:
    """
    Perform a general web search using DuckDuckGo.

    Args:
        query: Search query string
        num_results: Number of results to return (default: 10)

    Returns:
        List of search results with title, link, and body
    """
    results_list = []

    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=num_results))

            for result in results:
                results_list.append(
                    {
                        "title": result.get("title", ""),
                        "link": result.get("href", ""),
                        "body": result.get("body", ""),
                    }
                )

    except Exception as e:
        logger.warning(f"Search failed for query '{query}': {e}")

    return results_list


def search_financial_news(keywords: list[str], num_results: int = 10) -> list[dict[str, str]]:
    """
    Search for financial news based on keywords.

    Args:
        keywords: List of keywords to search for
        num_results: Number of results to return

    Returns:
        List of news articles
    """
    query = " ".join(keywords) + " finance news"
    news_articles = []

    try:
        with DDGS() as ddgs:
            results = list(ddgs.news(query, max_results=num_results))

            for result in results:
                news_articles.append(
                    {
                        "title": result.get("title", ""),
                        "link": result.get("url", ""),
                        "body": result.get("body", ""),
                        "source": result.get("source", ""),
                        "date": result.get("date", ""),
                    }
                )

    except Exception as e:
        logger.warning(f"Financial news search failed: {e}")

    return news_articles


def _get_mock_news(ticker: str) -> list[dict[str, str]]:
    """
    Return mock news data for development/testing.

    Args:
        ticker: Stock ticker symbol

    Returns:
        List of mock news articles
    """
    return [
        {
            "title": f"{ticker} Shows Strong Performance in Q4",
            "link": "https://example.com/news/1",
            "body": f"{ticker} reported strong quarterly earnings, beating analyst expectations.",
            "source": "Mock Finance",
            "date": "2026-01-27",
        },
        {
            "title": f"Analysts Upgrade {ticker} to Buy",
            "link": "https://example.com/news/2",
            "body": f"Several analysts have upgraded their rating for {ticker} citing growth potential.",
            "source": "Mock Finance",
            "date": "2026-01-26",
        },
    ]
