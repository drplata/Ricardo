"""
Company Description Service

Generates AI-powered company descriptions by combining:
1. FMP company profile (sector, industry, market cap, CEO, etc.)
2. SEC 10-K annual report filings (business overview URLs)
3. Recent news headlines (sentiment context)

Results are cached in the `ai_company_descriptions` table with a 30-day TTL.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from src.database.ai_models import AICompanyDescription, AIRequestType
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Cache TTL: 30 days (company descriptions change slowly)
DESCRIPTION_TTL_DAYS = 30

# Maximum news headlines to include in the AI prompt
MAX_NEWS_HEADLINES = 10

# Maximum 10-K filings to reference
MAX_10K_FILINGS = 3


def _safe_str(val: Any, default: str = "") -> str:
    """Safely convert a value to string."""
    if val is None:
        return default
    return str(val).strip()


def _safe_float(val: Any, default: float = 0.0) -> float:
    """Safely convert a value to float."""
    if val is None:
        return default
    try:
        f = float(val)
        if f != f:  # NaN check
            return default
        return f
    except (ValueError, TypeError):
        return default


class CompanyDescriptionService:
    """
    Generates and caches AI-powered company descriptions.

    Usage:
        service = CompanyDescriptionService(db)
        result = await service.get_description("AAPL")
    """

    def __init__(self, db: Session):
        self.db = db

    async def get_description(
        self,
        ticker: str,
        user_id: int | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """
        Get or generate an AI company description.

        Checks the DB cache first. If cached and not expired, returns it
        (incrementing hit_count). Otherwise generates fresh via AI.

        Args:
            ticker: Stock ticker symbol (e.g. "AAPL")
            user_id: Optional user ID for AI service tracking
            force_refresh: Bypass cache and regenerate

        Returns:
            Dict with description, metadata, and cache status.
        """
        ticker = ticker.upper().strip()

        # 1. Check cache (unless force_refresh)
        if not force_refresh:
            cached = self._get_cached(ticker)
            if cached:
                return cached

        # 2. Gather source data
        source_data = await self._gather_source_data(ticker)

        # 3. Build prompt and call AI
        result = self._generate_description(ticker, source_data, user_id)

        return result

    def _get_cached(self, ticker: str) -> dict[str, Any] | None:
        """Return cached description if it exists and hasn't expired."""
        try:
            now = datetime.now(UTC)
            row = (
                self.db.query(AICompanyDescription)
                .filter(
                    AICompanyDescription.ticker == ticker,
                    AICompanyDescription.expires_at > now,
                )
                .first()
            )
            if row:
                # Increment hit count
                row.hit_count = (row.hit_count or 0) + 1
                self.db.commit()

                return {
                    "ticker": ticker,
                    "company_name": row.company_name,
                    "description": row.description,
                    "ai_provider": row.ai_provider,
                    "model_used": row.model_used,
                    "generated_at": (row.generated_at.isoformat() if row.generated_at else None),
                    "expires_at": (row.expires_at.isoformat() if row.expires_at else None),
                    "hit_count": row.hit_count,
                    "cached": True,
                }
        except Exception:
            logger.exception(f"Cache lookup failed for {ticker}")
        return None

    async def _gather_source_data(self, ticker: str) -> dict[str, Any]:
        """
        Gather source data from FMP profile, SEC 10-K filings, and news.

        All calls are best-effort — partial data still produces useful descriptions.
        """
        import asyncio

        source: dict[str, Any] = {
            "profile": None,
            "filings_10k": [],
            "news_headlines": [],
        }

        loop = asyncio.get_event_loop()

        # --- FMP profile ---
        try:
            from src.services.fmp_client import FMPClient

            fmp = FMPClient()
            profile = await loop.run_in_executor(None, fmp.get_profile, ticker)
            if profile:
                source["profile"] = {
                    "company_name": _safe_str(profile.get("companyName")),
                    "description": _safe_str(profile.get("description")),
                    "sector": _safe_str(profile.get("sector")),
                    "industry": _safe_str(profile.get("industry")),
                    "ceo": _safe_str(profile.get("ceo")),
                    "country": _safe_str(profile.get("country")),
                    "exchange": _safe_str(profile.get("exchangeShortName")),
                    "market_cap": _safe_float(profile.get("mktCap")),
                    "full_time_employees": _safe_str(profile.get("fullTimeEmployees")),
                    "website": _safe_str(profile.get("website")),
                    "ipo_date": _safe_str(profile.get("ipoDate")),
                }
        except Exception:
            logger.warning(f"FMP profile fetch failed for {ticker}")

        # --- SEC 10-K filings ---
        try:
            from src.tools.sec_edgar import FilingType, SECEdgarClient

            edgar = SECEdgarClient()
            filings = await loop.run_in_executor(
                None,
                lambda: edgar.get_company_filings(
                    ticker,
                    filing_types=[FilingType.FORM_10K],
                    limit=MAX_10K_FILINGS,
                ),
            )
            for f in filings:
                source["filings_10k"].append(
                    {
                        "filing_date": f.filing_date.strftime("%Y-%m-%d"),
                        "document_url": f.document_url,
                        "accession_number": f.accession_number,
                    }
                )
        except Exception:
            logger.warning(f"SEC Edgar fetch failed for {ticker}")

        # --- Recent news ---
        try:
            from src.services.news_service import NewsService

            news_svc = NewsService()
            articles = await loop.run_in_executor(
                None,
                lambda: news_svc._aggregator.fetch_company_news(ticker),
            )
            for article in (articles or [])[:MAX_NEWS_HEADLINES]:
                source["news_headlines"].append(
                    {
                        "title": _safe_str(getattr(article, "title", "")),
                        "source": _safe_str(getattr(article, "source", "")),
                        "published": _safe_str(getattr(article, "published_at", "")),
                    }
                )
        except Exception:
            logger.warning(f"News fetch failed for {ticker}")

        return source

    def _build_prompt(self, ticker: str, source: dict[str, Any]) -> str:
        """Build the AI prompt from gathered source data."""
        parts: list[str] = [
            f"Write a comprehensive, objective company description for "
            f"{ticker}. The description should be 3-5 paragraphs covering:\n"
            "1. What the company does (products, services, business model)\n"
            "2. Market position and competitive landscape\n"
            "3. Key financial highlights and scale\n"
            "4. Recent developments or strategic direction\n"
            "5. Investment-relevant risks or considerations\n\n"
            "Use a professional, analytical tone suitable for investors. "
            "Do not make buy/sell recommendations."
        ]

        self._append_profile_section(parts, source.get("profile"), ticker)
        self._append_filings_section(parts, source.get("filings_10k", []))
        self._append_news_section(parts, source.get("news_headlines", []))

        return "\n".join(parts)

    @staticmethod
    def _append_profile_section(parts: list[str], profile: dict | None, ticker: str) -> None:
        """Append FMP profile context to prompt parts."""
        if not profile:
            return

        name = profile.get("company_name") or ticker
        parts.append("\n\n--- Company Profile ---")
        parts.append(f"Name: {name}")

        simple_fields = [
            ("sector", "Sector"),
            ("industry", "Industry"),
            ("ceo", "CEO"),
            ("country", "Country"),
            ("exchange", "Exchange"),
            ("full_time_employees", "Employees"),
            ("website", "Website"),
            ("ipo_date", "IPO Date"),
        ]
        for key, label in simple_fields:
            if profile.get(key):
                parts.append(f"{label}: {profile[key]}")

        mkt_cap = profile.get("market_cap", 0)
        if mkt_cap >= 1e12:
            parts.append(f"Market Cap: ${mkt_cap / 1e12:.2f}T")
        elif mkt_cap >= 1e9:
            parts.append(f"Market Cap: ${mkt_cap / 1e9:.2f}B")
        elif mkt_cap >= 1e6:
            parts.append(f"Market Cap: ${mkt_cap / 1e6:.2f}M")

        if profile.get("description"):
            parts.append(
                "\nExisting FMP Description (use as reference, improve upon it):\n"
                f"{profile['description'][:1500]}"
            )

    @staticmethod
    def _append_filings_section(parts: list[str], filings: list[dict]) -> None:
        """Append SEC 10-K filing references to prompt parts."""
        if not filings:
            return
        parts.append("\n\n--- Recent Annual Reports (10-K) ---")
        for f in filings:
            parts.append(f"- Filed {f['filing_date']}: {f['document_url']}")
        parts.append("Reference these filings for authoritative business description.")

    @staticmethod
    def _append_news_section(parts: list[str], headlines: list[dict]) -> None:
        """Append recent news headlines to prompt parts."""
        if not headlines:
            return
        parts.append("\n\n--- Recent News Headlines ---")
        for h in headlines:
            line = h.get("title", "")
            if h.get("source"):
                line += f" ({h['source']})"
            if h.get("published"):
                line += f" [{h['published']}]"
            parts.append(f"- {line}")
        parts.append("Incorporate recent developments if relevant to the company narrative.")

    def _generate_description(
        self,
        ticker: str,
        source: dict[str, Any],
        user_id: int | None = None,
    ) -> dict[str, Any]:
        """Generate the description via UnifiedAIService and cache it."""
        from src.services.unified_ai_service import get_ai_service

        prompt = self._build_prompt(ticker, source)

        system_prompt = (
            "You are a senior equity research analyst. Write factual, well-structured "
            "company descriptions for an investment platform. Be objective, comprehensive, "
            "and avoid promotional language. Do not give investment advice."
        )

        ai = get_ai_service()
        result = ai.analyze(
            prompt=prompt,
            request_type=AIRequestType.COMPANY_DESCRIPTION,
            system_prompt=system_prompt,
            max_tokens=2000,
            temperature=0.4,
            user_id=user_id,
            feature_type="company_description",
            bypass_cache=True,  # We manage our own cache in the DB table
        )

        if not result.success:
            logger.error(f"AI generation failed for {ticker}: {result.error}")
            return {
                "ticker": ticker,
                "company_name": ((source.get("profile") or {}).get("company_name") or ticker),
                "description": None,
                "error": result.error or "AI generation failed",
                "cached": False,
            }

        description = result.content.strip()
        company_name = (source.get("profile") or {}).get("company_name") or ticker

        # Persist to DB cache
        self._save_to_cache(
            ticker=ticker,
            company_name=company_name,
            description=description,
            source_data=source,
            ai_provider=result.provider.value if result.provider else "unknown",
            model_used=result.model or "unknown",
            prompt_tokens=result.input_tokens,
            completion_tokens=result.output_tokens,
            estimated_cost=result.estimated_cost_usd,
        )

        return {
            "ticker": ticker,
            "company_name": company_name,
            "description": description,
            "ai_provider": (result.provider.value if result.provider else "unknown"),
            "model_used": result.model or "unknown",
            "generated_at": datetime.now(UTC).isoformat(),
            "expires_at": (datetime.now(UTC) + timedelta(days=DESCRIPTION_TTL_DAYS)).isoformat(),
            "hit_count": 0,
            "cached": False,
        }

    def _save_to_cache(
        self,
        ticker: str,
        company_name: str,
        description: str,
        source_data: dict,
        ai_provider: str,
        model_used: str,
        prompt_tokens: int | None,
        completion_tokens: int | None,
        estimated_cost: float | None,
    ) -> None:
        """Upsert the AI-generated description into the cache table."""
        now = datetime.now(UTC)
        expires = now + timedelta(days=DESCRIPTION_TTL_DAYS)

        try:
            existing = (
                self.db.query(AICompanyDescription)
                .filter(AICompanyDescription.ticker == ticker)
                .first()
            )
            if existing:
                existing.company_name = company_name
                existing.description = description
                existing.source_data = source_data
                existing.ai_provider = ai_provider
                existing.model_used = model_used
                existing.prompt_tokens = prompt_tokens
                existing.completion_tokens = completion_tokens
                existing.estimated_cost_usd = estimated_cost
                existing.hit_count = 0
                existing.generated_at = now
                existing.expires_at = expires
            else:
                row = AICompanyDescription(
                    ticker=ticker,
                    company_name=company_name,
                    description=description,
                    source_data=source_data,
                    ai_provider=ai_provider,
                    model_used=model_used,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    estimated_cost_usd=estimated_cost,
                    hit_count=0,
                    generated_at=now,
                    expires_at=expires,
                )
                self.db.add(row)

            self.db.commit()
        except Exception:
            logger.exception(f"Failed to save description cache for {ticker}")
            self.db.rollback()
