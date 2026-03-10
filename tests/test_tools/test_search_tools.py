"""Tests for tools/search_tools.py – mock DuckDuckGo calls."""

from unittest.mock import MagicMock, patch

from src.tools.search_tools import (
    _get_mock_news,
    search_company_info,
    search_financial_news,
    search_stock_news,
    search_web,
)

# ---------------------------------------------------------------------------
# _get_mock_news (pure)
# ---------------------------------------------------------------------------


class TestGetMockNews:
    def test_returns_list(self):
        news = _get_mock_news("AAPL")
        assert isinstance(news, list)
        assert len(news) == 2

    def test_contains_ticker(self):
        news = _get_mock_news("MSFT")
        assert any("MSFT" in a["title"] for a in news)

    def test_article_keys(self):
        news = _get_mock_news("TSLA")
        for article in news:
            assert "title" in article
            assert "link" in article
            assert "body" in article


# ---------------------------------------------------------------------------
# search_stock_news
# ---------------------------------------------------------------------------


class TestSearchStockNews:
    @patch("src.tools.search_tools.DDGS")
    def test_success(self, mock_ddgs_cls):
        mock_ddgs = MagicMock()
        mock_ddgs.__enter__ = MagicMock(return_value=mock_ddgs)
        mock_ddgs.__exit__ = MagicMock(return_value=False)
        mock_ddgs.news.return_value = [
            {
                "title": "News 1",
                "url": "http://a.com",
                "body": "Body 1",
                "source": "S",
                "date": "2026-01-01",
            }
        ]
        mock_ddgs_cls.return_value = mock_ddgs

        result = search_stock_news("AAPL", num_results=1)
        assert len(result) == 1
        assert result[0]["title"] == "News 1"
        assert result[0]["link"] == "http://a.com"

    @patch("src.tools.search_tools.DDGS")
    def test_fallback_on_error(self, mock_ddgs_cls):
        mock_ddgs_cls.side_effect = Exception("API down")
        result = search_stock_news("AAPL")
        # Should fall back to mock data
        assert len(result) == 2
        assert "AAPL" in result[0]["title"]


# ---------------------------------------------------------------------------
# search_company_info
# ---------------------------------------------------------------------------


class TestSearchCompanyInfo:
    @patch("src.tools.search_tools.DDGS")
    def test_returns_dict(self, mock_ddgs_cls):
        mock_ddgs = MagicMock()
        mock_ddgs.__enter__ = MagicMock(return_value=mock_ddgs)
        mock_ddgs.__exit__ = MagicMock(return_value=False)
        mock_ddgs.text.return_value = [
            {"title": "Apple Inc", "href": "http://apple.com", "body": "Tech company"}
        ]
        mock_ddgs_cls.return_value = mock_ddgs

        result = search_company_info("Apple Inc")
        assert result["title"] == "Apple Inc"

    @patch("src.tools.search_tools.DDGS")
    def test_empty_on_error(self, mock_ddgs_cls):
        mock_ddgs_cls.side_effect = Exception("fail")
        result = search_company_info("Apple")
        assert result == {}


# ---------------------------------------------------------------------------
# search_web
# ---------------------------------------------------------------------------


class TestSearchWeb:
    @patch("src.tools.search_tools.DDGS")
    def test_returns_list(self, mock_ddgs_cls):
        mock_ddgs = MagicMock()
        mock_ddgs.__enter__ = MagicMock(return_value=mock_ddgs)
        mock_ddgs.__exit__ = MagicMock(return_value=False)
        mock_ddgs.text.return_value = [
            {"title": "Result", "href": "http://r.com", "body": "Content"}
        ]
        mock_ddgs_cls.return_value = mock_ddgs

        result = search_web("test query", num_results=1)
        assert len(result) == 1

    @patch("src.tools.search_tools.DDGS")
    def test_empty_on_error(self, mock_ddgs_cls):
        mock_ddgs_cls.side_effect = Exception("fail")
        result = search_web("test")
        assert result == []


# ---------------------------------------------------------------------------
# search_financial_news
# ---------------------------------------------------------------------------


class TestSearchFinancialNews:
    @patch("src.tools.search_tools.DDGS")
    def test_combines_keywords(self, mock_ddgs_cls):
        mock_ddgs = MagicMock()
        mock_ddgs.__enter__ = MagicMock(return_value=mock_ddgs)
        mock_ddgs.__exit__ = MagicMock(return_value=False)
        mock_ddgs.news.return_value = [
            {
                "title": "Fed News",
                "url": "http://fed.com",
                "body": "Interest rates",
                "source": "S",
                "date": "2026-01-01",
            }
        ]
        mock_ddgs_cls.return_value = mock_ddgs

        result = search_financial_news(["interest rates", "fed"], num_results=1)
        assert len(result) == 1

    @patch("src.tools.search_tools.DDGS")
    def test_empty_on_error(self, mock_ddgs_cls):
        mock_ddgs_cls.side_effect = Exception("fail")
        result = search_financial_news(["test"])
        assert result == []
