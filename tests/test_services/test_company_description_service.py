"""Tests for CompanyDescriptionService — cache, source gathering, prompt, AI gen, DB save."""

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.company_description_service import (
    DESCRIPTION_TTL_DAYS,
    MAX_10K_FILINGS,
    MAX_NEWS_HEADLINES,
    CompanyDescriptionService,
    _safe_float,
    _safe_str,
)

# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


class TestSafeStr:
    def test_none_returns_default(self):
        assert _safe_str(None) == ""

    def test_none_custom_default(self):
        assert _safe_str(None, "N/A") == "N/A"

    def test_string_value(self):
        assert _safe_str("hello") == "hello"

    def test_strips_whitespace(self):
        assert _safe_str("  padded  ") == "padded"

    def test_integer_to_str(self):
        assert _safe_str(42) == "42"

    def test_float_to_str(self):
        assert _safe_str(3.14) == "3.14"


class TestSafeFloat:
    def test_none_returns_default(self):
        assert _safe_float(None) == 0.0

    def test_none_custom_default(self):
        assert _safe_float(None, -1.0) == -1.0

    def test_valid_float(self):
        assert _safe_float(3.14) == 3.14

    def test_valid_int(self):
        assert _safe_float(42) == 42.0

    def test_string_number(self):
        assert _safe_float("123.45") == 123.45

    def test_nan_returns_default(self):
        assert _safe_float(float("nan")) == 0.0

    def test_invalid_string_returns_default(self):
        assert _safe_float("not_a_number") == 0.0

    def test_decimal_value(self):
        assert _safe_float(Decimal("9.99")) == 9.99


# ---------------------------------------------------------------------------
# Cache lookup
# ---------------------------------------------------------------------------


class TestGetCached:
    def setup_method(self):
        self.db = MagicMock()
        self.svc = CompanyDescriptionService(self.db)

    def test_cache_hit_returns_dict_and_increments_count(self):
        row = MagicMock()
        row.ticker = "AAPL"
        row.company_name = "Apple Inc."
        row.description = "A tech company."
        row.ai_provider = "gemini"
        row.model_used = "gemini-2.0-flash"
        row.generated_at = datetime(2026, 1, 1, tzinfo=UTC)
        row.expires_at = datetime(2026, 2, 1, tzinfo=UTC)
        row.hit_count = 5

        self.db.query.return_value.filter.return_value.first.return_value = row

        result = self.svc._get_cached("AAPL")

        assert result is not None
        assert result["ticker"] == "AAPL"
        assert result["company_name"] == "Apple Inc."
        assert result["description"] == "A tech company."
        assert result["cached"] is True
        assert result["hit_count"] == 6  # incremented
        self.db.commit.assert_called_once()

    def test_cache_miss_returns_none(self):
        self.db.query.return_value.filter.return_value.first.return_value = None
        result = self.svc._get_cached("AAPL")
        assert result is None

    def test_cache_exception_returns_none(self):
        self.db.query.side_effect = Exception("DB error")
        result = self.svc._get_cached("AAPL")
        assert result is None

    def test_cache_hit_with_none_timestamps(self):
        row = MagicMock()
        row.company_name = "Test"
        row.description = "Desc"
        row.ai_provider = "claude"
        row.model_used = "claude-3"
        row.generated_at = None
        row.expires_at = None
        row.hit_count = 0

        self.db.query.return_value.filter.return_value.first.return_value = row

        result = self.svc._get_cached("TEST")
        assert result["generated_at"] is None
        assert result["expires_at"] is None


# ---------------------------------------------------------------------------
# Prompt building
# ---------------------------------------------------------------------------


class TestBuildPrompt:
    def setup_method(self):
        self.db = MagicMock()
        self.svc = CompanyDescriptionService(self.db)

    def test_basic_prompt_structure(self):
        source = {"profile": None, "filings_10k": [], "news_headlines": []}
        prompt = self.svc._build_prompt("AAPL", source)
        assert "AAPL" in prompt
        assert "company description" in prompt.lower()
        assert "products, services" in prompt.lower()

    def test_prompt_with_profile(self):
        source = {
            "profile": {
                "company_name": "Apple Inc.",
                "sector": "Technology",
                "industry": "Consumer Electronics",
                "ceo": "Tim Cook",
                "country": "US",
                "exchange": "NASDAQ",
                "market_cap": 3_000_000_000_000,
                "full_time_employees": "164000",
                "website": "https://apple.com",
                "ipo_date": "1980-12-12",
                "description": "Apple designs and sells consumer electronics.",
            },
            "filings_10k": [],
            "news_headlines": [],
        }
        prompt = self.svc._build_prompt("AAPL", source)
        assert "Apple Inc." in prompt
        assert "Technology" in prompt
        assert "Tim Cook" in prompt
        assert "$3.00T" in prompt  # trillion formatting

    def test_prompt_market_cap_billions(self):
        source = {
            "profile": {
                "company_name": "Test",
                "market_cap": 50_000_000_000,
            },
            "filings_10k": [],
            "news_headlines": [],
        }
        prompt = self.svc._build_prompt("TEST", source)
        assert "$50.00B" in prompt

    def test_prompt_market_cap_millions(self):
        source = {
            "profile": {
                "company_name": "SmallCo",
                "market_cap": 500_000_000,
            },
            "filings_10k": [],
            "news_headlines": [],
        }
        prompt = self.svc._build_prompt("SMALL", source)
        assert "$500.00M" in prompt

    def test_prompt_with_filings(self):
        source = {
            "profile": None,
            "filings_10k": [
                {
                    "filing_date": "2025-02-15",
                    "document_url": "https://sec.gov/doc/123",
                    "accession_number": "0001-25-000123",
                }
            ],
            "news_headlines": [],
        }
        prompt = self.svc._build_prompt("AAPL", source)
        assert "Annual Reports" in prompt
        assert "2025-02-15" in prompt
        assert "https://sec.gov/doc/123" in prompt

    def test_prompt_with_news(self):
        source = {
            "profile": None,
            "filings_10k": [],
            "news_headlines": [
                {
                    "title": "Apple reports record revenue",
                    "source": "Reuters",
                    "published": "2026-01-15",
                }
            ],
        }
        prompt = self.svc._build_prompt("AAPL", source)
        assert "Recent News" in prompt
        assert "Apple reports record revenue" in prompt
        assert "(Reuters)" in prompt
        assert "[2026-01-15]" in prompt

    def test_prompt_news_missing_source_and_date(self):
        source = {
            "profile": None,
            "filings_10k": [],
            "news_headlines": [{"title": "Some headline", "source": "", "published": ""}],
        }
        prompt = self.svc._build_prompt("TEST", source)
        assert "Some headline" in prompt
        # No parentheses for empty source
        assert "()" not in prompt

    def test_prompt_profile_no_description(self):
        source = {
            "profile": {
                "company_name": "NoCorp",
                "description": "",
            },
            "filings_10k": [],
            "news_headlines": [],
        }
        prompt = self.svc._build_prompt("NO", source)
        assert "NoCorp" in prompt
        assert "Existing FMP Description" not in prompt

    def test_prompt_profile_none_fallback_to_ticker(self):
        source = {
            "profile": {
                "company_name": "",
            },
            "filings_10k": [],
            "news_headlines": [],
        }
        prompt = self.svc._build_prompt("XYZ", source)
        assert "Name: XYZ" in prompt


# ---------------------------------------------------------------------------
# Static append methods
# ---------------------------------------------------------------------------


class TestAppendMethods:
    def test_append_profile_section_none_profile(self):
        parts = []
        CompanyDescriptionService._append_profile_section(parts, None, "AAPL")
        assert len(parts) == 0

    def test_append_filings_section_empty(self):
        parts = []
        CompanyDescriptionService._append_filings_section(parts, [])
        assert len(parts) == 0

    def test_append_news_section_empty(self):
        parts = []
        CompanyDescriptionService._append_news_section(parts, [])
        assert len(parts) == 0

    def test_append_profile_section_simple_fields(self):
        parts = []
        profile = {
            "company_name": "TestCo",
            "sector": "Tech",
            "industry": "",
            "ceo": "Jane Doe",
            "country": "",
            "exchange": "NYSE",
            "market_cap": 0,
            "full_time_employees": "",
            "website": "",
            "ipo_date": "",
            "description": "",
        }
        CompanyDescriptionService._append_profile_section(parts, profile, "TST")
        joined = "\n".join(parts)
        assert "TestCo" in joined
        assert "Tech" in joined
        assert "Jane Doe" in joined
        assert "NYSE" in joined
        # Empty fields should be skipped
        assert "Industry:" not in joined

    def test_append_filings_section_multiple(self):
        parts = []
        filings = [
            {"filing_date": "2025-01-01", "document_url": "https://sec.gov/a"},
            {"filing_date": "2024-01-01", "document_url": "https://sec.gov/b"},
        ]
        CompanyDescriptionService._append_filings_section(parts, filings)
        joined = "\n".join(parts)
        assert "2025-01-01" in joined
        assert "2024-01-01" in joined
        assert "authoritative" in joined.lower()

    def test_append_news_section_multiple(self):
        parts = []
        headlines = [
            {"title": "Big news", "source": "BBC", "published": "2026-01-01"},
            {"title": "More news", "source": "", "published": ""},
        ]
        CompanyDescriptionService._append_news_section(parts, headlines)
        joined = "\n".join(parts)
        assert "Big news" in joined
        assert "(BBC)" in joined
        assert "More news" in joined
        assert "Incorporate recent developments" in joined


# ---------------------------------------------------------------------------
# Source data gathering
# ---------------------------------------------------------------------------


class TestGatherSourceData:
    def setup_method(self):
        self.db = MagicMock()
        self.svc = CompanyDescriptionService(self.db)

    @pytest.mark.asyncio
    async def test_gather_all_sources_success(self):
        mock_profile = {
            "companyName": "Apple Inc.",
            "sector": "Technology",
            "industry": "Consumer Electronics",
            "ceo": "Tim Cook",
            "country": "US",
            "exchangeShortName": "NASDAQ",
            "mktCap": 3e12,
            "fullTimeEmployees": "164000",
            "website": "https://apple.com",
            "ipoDate": "1980-12-12",
            "description": "Apple makes iPhones.",
        }

        mock_filing = MagicMock()
        mock_filing.filing_date = datetime(2025, 2, 15)
        mock_filing.document_url = "https://sec.gov/doc"
        mock_filing.accession_number = "0001-25-000123"

        mock_article = MagicMock()
        mock_article.title = "Apple earnings beat"
        mock_article.source = "Reuters"
        mock_article.published_at = "2026-01-15"

        with (
            patch("src.services.fmp_client.FMPClient") as MockFMP,
            patch("src.tools.sec_edgar.SECEdgarClient") as MockEdgar,
            patch("src.services.news_service.NewsService") as MockNews,
        ):
            MockFMP.return_value.get_profile.return_value = mock_profile
            MockEdgar.return_value.get_company_filings.return_value = [mock_filing]
            MockNews.return_value._aggregator.fetch_company_news.return_value = [mock_article]

            result = await self.svc._gather_source_data("AAPL")

        assert result["profile"]["company_name"] == "Apple Inc."
        assert result["profile"]["sector"] == "Technology"
        assert result["profile"]["market_cap"] == 3e12
        assert len(result["filings_10k"]) == 1
        assert result["filings_10k"][0]["filing_date"] == "2025-02-15"
        assert len(result["news_headlines"]) == 1
        assert result["news_headlines"][0]["title"] == "Apple earnings beat"

    @pytest.mark.asyncio
    async def test_gather_fmp_failure_graceful(self):
        with (
            patch(
                "src.services.fmp_client.FMPClient",
                side_effect=Exception("FMP down"),
            ),
            patch("src.tools.sec_edgar.SECEdgarClient") as MockEdgar,
            patch("src.services.news_service.NewsService") as MockNews,
        ):
            MockEdgar.return_value.get_company_filings.return_value = []
            MockNews.return_value._aggregator.fetch_company_news.return_value = []

            result = await self.svc._gather_source_data("AAPL")

        assert result["profile"] is None
        assert result["filings_10k"] == []
        assert result["news_headlines"] == []

    @pytest.mark.asyncio
    async def test_gather_sec_failure_graceful(self):
        with (
            patch("src.services.fmp_client.FMPClient") as MockFMP,
            patch(
                "src.tools.sec_edgar.SECEdgarClient",
                side_effect=Exception("SEC down"),
            ),
            patch("src.services.news_service.NewsService") as MockNews,
        ):
            MockFMP.return_value.get_profile.return_value = None
            MockNews.return_value._aggregator.fetch_company_news.return_value = []

            result = await self.svc._gather_source_data("AAPL")

        assert result["filings_10k"] == []

    @pytest.mark.asyncio
    async def test_gather_news_failure_graceful(self):
        with (
            patch("src.services.fmp_client.FMPClient") as MockFMP,
            patch("src.tools.sec_edgar.SECEdgarClient") as MockEdgar,
            patch(
                "src.services.news_service.NewsService",
                side_effect=Exception("News down"),
            ),
        ):
            MockFMP.return_value.get_profile.return_value = None
            MockEdgar.return_value.get_company_filings.return_value = []

            result = await self.svc._gather_source_data("AAPL")

        assert result["news_headlines"] == []

    @pytest.mark.asyncio
    async def test_gather_limits_news_headlines(self):
        """Only MAX_NEWS_HEADLINES articles should be included."""
        articles = [MagicMock() for _ in range(20)]
        for i, a in enumerate(articles):
            a.title = f"Article {i}"
            a.source = "Src"
            a.published_at = "2026-01-01"

        with (
            patch("src.services.fmp_client.FMPClient") as MockFMP,
            patch("src.tools.sec_edgar.SECEdgarClient") as MockEdgar,
            patch("src.services.news_service.NewsService") as MockNews,
        ):
            MockFMP.return_value.get_profile.return_value = None
            MockEdgar.return_value.get_company_filings.return_value = []
            MockNews.return_value._aggregator.fetch_company_news.return_value = articles

            result = await self.svc._gather_source_data("AAPL")

        assert len(result["news_headlines"]) == MAX_NEWS_HEADLINES

    @pytest.mark.asyncio
    async def test_gather_none_profile_returned(self):
        with (
            patch("src.services.fmp_client.FMPClient") as MockFMP,
            patch("src.tools.sec_edgar.SECEdgarClient") as MockEdgar,
            patch("src.services.news_service.NewsService") as MockNews,
        ):
            MockFMP.return_value.get_profile.return_value = None
            MockEdgar.return_value.get_company_filings.return_value = []
            MockNews.return_value._aggregator.fetch_company_news.return_value = None

            result = await self.svc._gather_source_data("AAPL")

        assert result["profile"] is None
        assert result["news_headlines"] == []


# ---------------------------------------------------------------------------
# AI generation + DB save
# ---------------------------------------------------------------------------


class TestGenerateDescription:
    def setup_method(self):
        self.db = MagicMock()
        self.svc = CompanyDescriptionService(self.db)

    def test_successful_generation(self):
        source = {
            "profile": {"company_name": "Apple Inc."},
            "filings_10k": [],
            "news_headlines": [],
        }

        mock_result = MagicMock()
        mock_result.success = True
        mock_result.content = "  Apple is a technology company.  "
        mock_result.provider = MagicMock()
        mock_result.provider.value = "gemini"
        mock_result.model = "gemini-2.0-flash"
        mock_result.input_tokens = 500
        mock_result.output_tokens = 300
        mock_result.estimated_cost_usd = 0.001

        with patch("src.services.unified_ai_service.get_ai_service") as mock_get_ai:
            mock_ai = MagicMock()
            mock_ai.analyze.return_value = mock_result
            mock_get_ai.return_value = mock_ai

            result = self.svc._generate_description("AAPL", source, user_id=1)

        assert result["ticker"] == "AAPL"
        assert result["company_name"] == "Apple Inc."
        assert result["description"] == "Apple is a technology company."
        assert result["ai_provider"] == "gemini"
        assert result["model_used"] == "gemini-2.0-flash"
        assert result["cached"] is False
        assert result["hit_count"] == 0

    def test_failed_generation(self):
        source = {
            "profile": {"company_name": "FailCorp"},
            "filings_10k": [],
            "news_headlines": [],
        }

        mock_result = MagicMock()
        mock_result.success = False
        mock_result.error = "Rate limit exceeded"

        with patch("src.services.unified_ai_service.get_ai_service") as mock_get_ai:
            mock_ai = MagicMock()
            mock_ai.analyze.return_value = mock_result
            mock_get_ai.return_value = mock_ai

            result = self.svc._generate_description("FAIL", source)

        assert result["ticker"] == "FAIL"
        assert result["description"] is None
        assert result["error"] == "Rate limit exceeded"
        assert result["cached"] is False

    def test_failed_generation_no_profile(self):
        source = {"profile": None, "filings_10k": [], "news_headlines": []}

        mock_result = MagicMock()
        mock_result.success = False
        mock_result.error = "Error"

        with patch("src.services.unified_ai_service.get_ai_service") as mock_get_ai:
            mock_ai = MagicMock()
            mock_ai.analyze.return_value = mock_result
            mock_get_ai.return_value = mock_ai

            result = self.svc._generate_description("XYZ", source)

        # Falls back to ticker as company_name
        assert result["company_name"] == "XYZ"

    def test_generation_calls_ai_with_correct_params(self):
        source = {"profile": None, "filings_10k": [], "news_headlines": []}

        mock_result = MagicMock()
        mock_result.success = True
        mock_result.content = "Description"
        mock_result.provider = MagicMock()
        mock_result.provider.value = "claude"
        mock_result.model = "claude-3"
        mock_result.input_tokens = 100
        mock_result.output_tokens = 200
        mock_result.estimated_cost_usd = 0.005

        with patch("src.services.unified_ai_service.get_ai_service") as mock_get_ai:
            mock_ai = MagicMock()
            mock_ai.analyze.return_value = mock_result
            mock_get_ai.return_value = mock_ai

            self.svc._generate_description("AAPL", source, user_id=42)

        call_kwargs = mock_ai.analyze.call_args
        assert call_kwargs.kwargs["max_tokens"] == 2000
        assert call_kwargs.kwargs["temperature"] == 0.4
        assert call_kwargs.kwargs["user_id"] == 42
        assert call_kwargs.kwargs["bypass_cache"] is True
        assert call_kwargs.kwargs["feature_type"] == "company_description"
        assert "senior equity research" in call_kwargs.kwargs["system_prompt"]


# ---------------------------------------------------------------------------
# DB save (upsert)
# ---------------------------------------------------------------------------


class TestSaveToCache:
    def setup_method(self):
        self.db = MagicMock()
        self.svc = CompanyDescriptionService(self.db)

    def test_insert_new_row(self):
        self.db.query.return_value.filter.return_value.first.return_value = None

        self.svc._save_to_cache(
            ticker="NEW",
            company_name="NewCo",
            description="A new company.",
            source_data={"profile": None},
            ai_provider="gemini",
            model_used="gemini-2.0-flash",
            prompt_tokens=100,
            completion_tokens=200,
            estimated_cost=0.001,
        )

        self.db.add.assert_called_once()
        self.db.commit.assert_called_once()
        added_row = self.db.add.call_args[0][0]
        assert added_row.ticker == "NEW"
        assert added_row.company_name == "NewCo"
        assert added_row.description == "A new company."
        assert added_row.hit_count == 0

    def test_update_existing_row(self):
        existing = MagicMock()
        self.db.query.return_value.filter.return_value.first.return_value = existing

        self.svc._save_to_cache(
            ticker="OLD",
            company_name="OldCo",
            description="Updated description.",
            source_data={"profile": {}},
            ai_provider="claude",
            model_used="claude-3",
            prompt_tokens=50,
            completion_tokens=100,
            estimated_cost=0.002,
        )

        # Should update existing, not add new
        self.db.add.assert_not_called()
        self.db.commit.assert_called_once()
        assert existing.description == "Updated description."
        assert existing.company_name == "OldCo"
        assert existing.ai_provider == "claude"
        assert existing.hit_count == 0

    def test_save_exception_rollback(self):
        self.db.query.side_effect = Exception("DB write error")

        # Should not raise
        self.svc._save_to_cache(
            ticker="ERR",
            company_name="ErrCo",
            description="Desc",
            source_data={},
            ai_provider="gemini",
            model_used="gemini",
            prompt_tokens=None,
            completion_tokens=None,
            estimated_cost=None,
        )

        self.db.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# Full get_description flow
# ---------------------------------------------------------------------------


class TestGetDescription:
    def setup_method(self):
        self.db = MagicMock()
        self.svc = CompanyDescriptionService(self.db)

    @pytest.mark.asyncio
    async def test_returns_cached_when_available(self):
        cached = {
            "ticker": "AAPL",
            "company_name": "Apple Inc.",
            "description": "Cached desc",
            "cached": True,
        }
        self.svc._get_cached = MagicMock(return_value=cached)

        result = await self.svc.get_description("aapl")  # lowercase -> uppercased

        assert result["cached"] is True
        assert result["description"] == "Cached desc"
        self.svc._get_cached.assert_called_with("AAPL")

    @pytest.mark.asyncio
    async def test_bypasses_cache_on_force_refresh(self):
        self.svc._get_cached = MagicMock()
        self.svc._gather_source_data = AsyncMock(
            return_value={"profile": None, "filings_10k": [], "news_headlines": []}
        )
        self.svc._generate_description = MagicMock(
            return_value={"ticker": "AAPL", "description": "Fresh", "cached": False}
        )

        result = await self.svc.get_description("AAPL", force_refresh=True)

        self.svc._get_cached.assert_not_called()
        assert result["description"] == "Fresh"
        assert result["cached"] is False

    @pytest.mark.asyncio
    async def test_generates_on_cache_miss(self):
        self.svc._get_cached = MagicMock(return_value=None)
        self.svc._gather_source_data = AsyncMock(
            return_value={"profile": None, "filings_10k": [], "news_headlines": []}
        )
        self.svc._generate_description = MagicMock(
            return_value={"ticker": "MSFT", "description": "New desc", "cached": False}
        )

        result = await self.svc.get_description("MSFT")

        assert result["description"] == "New desc"
        self.svc._gather_source_data.assert_called_once_with("MSFT")

    @pytest.mark.asyncio
    async def test_ticker_normalisation(self):
        self.svc._get_cached = MagicMock(return_value=None)
        self.svc._gather_source_data = AsyncMock(
            return_value={"profile": None, "filings_10k": [], "news_headlines": []}
        )
        self.svc._generate_description = MagicMock(return_value={"ticker": "GOOG", "cached": False})

        await self.svc.get_description("  goog  ")
        self.svc._get_cached.assert_called_with("GOOG")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestConstants:
    def test_ttl_days(self):
        assert DESCRIPTION_TTL_DAYS == 30

    def test_max_news(self):
        assert MAX_NEWS_HEADLINES == 10

    def test_max_filings(self):
        assert MAX_10K_FILINGS == 3
