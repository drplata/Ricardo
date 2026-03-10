"""
Fundamental Analysis Cache Service

Caches fundamental analysis results in the database and only updates
when new quarterly or annual financial statements are released.

Uses FMP earnings calendar to monitor for new financial statement releases.
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Boolean, Column, DateTime, Float, Index, Integer, String
from sqlalchemy.orm import Session

from src.database.connection import JSONB as JSON
from src.database.connection import Base, get_db_session
from src.services.fmp_client import get_fmp_client

logger = logging.getLogger(__name__)


def utc_now():
    """Return current UTC time (timezone-aware)."""
    return datetime.now(UTC)


# =============================================================================
# Database Model for Fundamental Analysis Cache
# =============================================================================


class FundamentalAnalysisCache(Base):
    """
    Cached fundamental analysis results for stocks.

    Only updated when new quarterly/annual financial statements are released.
    This dramatically reduces API calls and improves performance.
    """

    __tablename__ = "fundamental_analysis_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(10), nullable=False, unique=True, index=True)

    # Company info
    company_name = Column(String(200))
    sector = Column(String(100))
    industry = Column(String(100))

    # Current price (updated more frequently)
    current_price = Column(Float)
    price_updated_at = Column(DateTime)

    # Intrinsic valuations
    intrinsic_value = Column(Float)
    dcf_value = Column(Float)
    fmp_dcf_value = Column(Float)
    ddm_value = Column(Float)
    comparable_value = Column(Float)
    residual_income_value = Column(Float)

    # Analyst data
    company_rating = Column(String(10))  # A++, A+, A, B+, etc.
    rating_recommendation = Column(String(50))
    analyst_target = Column(Float)
    analyst_count = Column(Integer)

    # Key ratios (snapshot from financial statements)
    pe_ratio = Column(Float)
    pb_ratio = Column(Float)
    ps_ratio = Column(Float)
    peg_ratio = Column(Float)
    ev_ebitda = Column(Float)
    roe = Column(Float)
    roa = Column(Float)
    roic = Column(Float)
    gross_margin = Column(Float)
    operating_margin = Column(Float)
    net_margin = Column(Float)
    current_ratio = Column(Float)
    quick_ratio = Column(Float)
    debt_to_equity = Column(Float)
    dividend_yield = Column(Float)
    payout_ratio = Column(Float)

    # Full ratios as JSON
    ratios_json = Column(JSON)

    # Analysis results
    confidence = Column(Float)
    verdict = Column(String(50))
    undervalued = Column(Boolean)
    upside_potential = Column(Float)

    # Financial statement tracking
    last_fiscal_year = Column(Integer)  # e.g., 2024
    last_fiscal_quarter = Column(String(10))  # e.g., "Q1", "Q2", "Q3", "Q4"
    last_fiscal_period_end = Column(DateTime)  # End date of last statement
    last_statement_filing_date = Column(DateTime)  # When statement was filed

    # Tracking fields
    analysis_data_json = Column(JSON)  # Full FundamentalAnalysis as JSON
    errors_json = Column(JSON)  # Any errors during analysis

    # Timestamps
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)
    last_full_analysis_at = Column(DateTime)  # When full analysis was run
    next_check_at = Column(DateTime)  # When to check for new statements

    # Status
    is_stale = Column(Boolean, default=False)
    needs_refresh = Column(Boolean, default=False)

    __table_args__ = (
        Index("ix_fundamental_cache_needs_refresh", "needs_refresh"),
        Index("ix_fundamental_cache_next_check", "next_check_at"),
        Index("ix_fundamental_cache_updated", "updated_at"),
    )

    def __repr__(self):
        return f"<FundamentalCache(ticker='{self.ticker}', verdict='{self.verdict}')>"

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for API responses."""
        return {
            "ticker": self.ticker,
            "company_name": self.company_name,
            "sector": self.sector,
            "industry": self.industry,
            "current_price": self.current_price,
            "intrinsic_value": self.intrinsic_value,
            "dcf_value": self.dcf_value,
            "fmp_dcf_value": self.fmp_dcf_value,
            "ddm_value": self.ddm_value,
            "comparable_value": self.comparable_value,
            "residual_income_value": self.residual_income_value,
            "company_rating": self.company_rating,
            "rating_recommendation": self.rating_recommendation,
            "analyst_target": self.analyst_target,
            "analyst_count": self.analyst_count,
            "confidence": self.confidence,
            "verdict": self.verdict,
            "undervalued": self.undervalued,
            "upside_potential": self.upside_potential,
            "last_fiscal_period": f"{self.last_fiscal_year} {self.last_fiscal_quarter}"
            if self.last_fiscal_year
            else None,
            "last_updated": self.updated_at.isoformat() if self.updated_at else None,
            "ratios": self.ratios_json,
        }


class EarningsCalendarCache(Base):
    """
    Cache of upcoming and recent earnings announcements.

    Used to determine when to refresh fundamental analysis.
    """

    __tablename__ = "earnings_calendar_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(10), nullable=False, index=True)

    # Earnings info
    earnings_date = Column(DateTime, nullable=False, index=True)
    fiscal_year = Column(Integer)
    fiscal_quarter = Column(String(10))  # Q1, Q2, Q3, Q4

    # Estimates vs actuals
    eps_estimated = Column(Float)
    eps_actual = Column(Float)
    revenue_estimated = Column(Float)
    revenue_actual = Column(Float)

    # Status
    is_confirmed = Column(Boolean, default=False)
    has_reported = Column(Boolean, default=False)

    # Timestamps
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    __table_args__ = (Index("ix_earnings_ticker_date", "ticker", "earnings_date"),)


# =============================================================================
# Fundamental Cache Service
# =============================================================================


class FundamentalCacheService:
    """
    Service for managing cached fundamental analysis.

    Key features:
    - Checks FMP earnings calendar for new statement releases
    - Only runs full analysis when new statements are available
    - Updates price data more frequently (daily)
    - Provides significant performance improvement
    """

    # How often to check for new earnings (default: daily)
    CHECK_INTERVAL_HOURS = 24

    # How long after earnings announcement to wait before refresh
    # (to allow time for filings to be processed)
    REFRESH_DELAY_HOURS = 48

    # Maximum age before forcing a refresh (even without new statements)
    MAX_CACHE_AGE_DAYS = 90

    def __init__(self, db_session: Session = None):
        self.db = db_session
        self.fmp = get_fmp_client()

    def _get_session(self) -> Session:
        """Get database session."""
        if self.db:
            return self.db
        # 12-03 PERF: Avoid bare next() which leaks the generator.
        # Callers that don't supply a session should use the
        # context-manager form.  As a safe fallback we exhaust
        # the generator properly.
        gen = get_db_session()
        session = next(gen)
        # Stash the generator so we can close it in __del__
        if not hasattr(self, "_session_gen"):
            self._session_gen = gen
        return session

    def close(self) -> None:
        """Close any internally-opened DB session."""
        gen = getattr(self, "_session_gen", None)
        if gen is not None:
            try:
                next(gen, None)  # advance to finally block
            except StopIteration:
                pass
            self._session_gen = None

    def get_cached_analysis(self, ticker: str) -> FundamentalAnalysisCache | None:
        """
        Get cached fundamental analysis for a ticker.

        Returns None if no cache exists or if cache needs refresh.
        """
        session = self._get_session()

        cache = (
            session.query(FundamentalAnalysisCache)
            .filter(FundamentalAnalysisCache.ticker == ticker.upper())
            .first()
        )

        if not cache:
            return None

        # Check if cache needs refresh
        if cache.needs_refresh or cache.is_stale:
            return None

        # Check max age
        if cache.last_full_analysis_at:
            age = utc_now() - cache.last_full_analysis_at
            if age.days > self.MAX_CACHE_AGE_DAYS:
                return None

        return cache

    def save_analysis_to_cache(
        self, ticker: str, analysis_data: dict[str, Any], fiscal_info: dict[str, Any] | None = None
    ) -> FundamentalAnalysisCache:
        """
        Save fundamental analysis results to cache.

        Args:
            ticker: Stock ticker
            analysis_data: FundamentalAnalysis dataclass as dict
            fiscal_info: Optional fiscal period info (year, quarter, end date)
        """
        session = self._get_session()

        # Check for existing cache
        cache = (
            session.query(FundamentalAnalysisCache)
            .filter(FundamentalAnalysisCache.ticker == ticker.upper())
            .first()
        )

        if not cache:
            cache = FundamentalAnalysisCache(ticker=ticker.upper())
            session.add(cache)

        # Update core fields
        cache.current_price = analysis_data.get("current_price")
        cache.price_updated_at = utc_now()
        cache.intrinsic_value = analysis_data.get("intrinsic_value")
        cache.dcf_value = analysis_data.get("dcf_value")
        cache.fmp_dcf_value = analysis_data.get("fmp_dcf_value")
        cache.ddm_value = analysis_data.get("ddm_value")
        cache.comparable_value = analysis_data.get("comparable_value")
        cache.residual_income_value = analysis_data.get("residual_income_value")

        # Analyst data
        cache.company_rating = analysis_data.get("company_rating")
        cache.rating_recommendation = analysis_data.get("rating_recommendation")
        cache.analyst_target = analysis_data.get("analyst_target")
        cache.analyst_count = analysis_data.get("analyst_count")

        # Results
        cache.confidence = analysis_data.get("confidence")
        cache.verdict = analysis_data.get("verdict")
        cache.undervalued = analysis_data.get("undervalued")
        cache.upside_potential = analysis_data.get("upside_potential")

        # Ratios
        ratios = analysis_data.get("ratios", {})
        cache.pe_ratio = ratios.get("pe_ratio")
        cache.pb_ratio = ratios.get("pb_ratio")
        cache.ps_ratio = ratios.get("ps_ratio")
        cache.peg_ratio = ratios.get("peg_ratio")
        cache.ev_ebitda = ratios.get("ev_ebitda")
        cache.roe = ratios.get("roe")
        cache.roa = ratios.get("roa")
        cache.roic = ratios.get("roic")
        cache.gross_margin = ratios.get("gross_margin")
        cache.operating_margin = ratios.get("operating_margin")
        cache.net_margin = ratios.get("net_margin")
        cache.current_ratio = ratios.get("current_ratio")
        cache.quick_ratio = ratios.get("quick_ratio")
        cache.debt_to_equity = ratios.get("debt_to_equity")
        cache.dividend_yield = ratios.get("dividend_yield")
        cache.payout_ratio = ratios.get("payout_ratio")
        cache.ratios_json = ratios

        # Full data as JSON
        cache.analysis_data_json = analysis_data
        cache.errors_json = analysis_data.get("errors", [])

        # Fiscal info
        if fiscal_info:
            cache.last_fiscal_year = fiscal_info.get("fiscal_year")
            cache.last_fiscal_quarter = fiscal_info.get("fiscal_quarter")
            if fiscal_info.get("period_end"):
                cache.last_fiscal_period_end = fiscal_info["period_end"]
            if fiscal_info.get("filing_date"):
                cache.last_statement_filing_date = fiscal_info["filing_date"]

        # Timestamps
        cache.last_full_analysis_at = utc_now()
        cache.updated_at = utc_now()
        cache.needs_refresh = False
        cache.is_stale = False

        # Schedule next check
        cache.next_check_at = utc_now() + timedelta(hours=self.CHECK_INTERVAL_HOURS)

        session.commit()
        logger.info(f"Cached fundamental analysis for {ticker}")
        return cache

    def check_for_new_statements(self, ticker: str) -> tuple[bool, dict | None]:
        """
        Check if new financial statements are available for a ticker.

        Uses FMP earnings calendar to detect new quarterly/annual releases.

        Returns:
            (needs_update, earnings_info) tuple
        """
        if not self.fmp.is_available:
            logger.debug("FMP not available, cannot check earnings calendar")
            return False, None

        session = self._get_session()
        cache = (
            session.query(FundamentalAnalysisCache)
            .filter(FundamentalAnalysisCache.ticker == ticker.upper())
            .first()
        )

        if not cache:
            # No cache exists, needs initial analysis
            return True, None

        # Check earnings calendar for this ticker
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        # Look back 60 days for recent earnings
        lookback = (datetime.now(UTC) - timedelta(days=60)).strftime("%Y-%m-%d")

        try:
            earnings = self.fmp.get_earnings_calendar(
                from_date=lookback, to_date=today, symbol=ticker.upper()
            )

            if not earnings:
                logger.debug(f"No recent earnings found for {ticker}")
                return False, None

            # Find the most recent earnings announcement
            for earning in earnings:
                earning_date_str = earning.get("date")
                if not earning_date_str:
                    continue

                try:
                    earning_date = datetime.strptime(earning_date_str, "%Y-%m-%d")
                    earning_date = earning_date.replace(tzinfo=UTC)
                except ValueError:
                    continue

                # Check if this earning is newer than our cached analysis
                if cache.last_full_analysis_at:
                    if earning_date > cache.last_full_analysis_at:
                        # New earnings released after our analysis
                        logger.info(f"New earnings found for {ticker}: {earning_date_str}")

                        # Extract fiscal info
                        fiscal_info = {
                            "fiscal_year": earning.get("fiscalYear"),
                            "fiscal_quarter": f"Q{earning.get('fiscalQuarter', '')}",
                            "eps_estimated": earning.get("epsEstimated"),
                            "eps_actual": earning.get("eps"),
                            "revenue_estimated": earning.get("revenueEstimated"),
                            "revenue_actual": earning.get("revenue"),
                        }
                        return True, fiscal_info

        except Exception as e:
            logger.warning(f"Error checking earnings for {ticker}: {e}")

        return False, None

    def get_upcoming_earnings(
        self, days_ahead: int = 30, tickers: list[str] | None = None
    ) -> list[dict]:
        """
        Get upcoming earnings announcements.

        Args:
            days_ahead: How many days to look ahead
            tickers: Optional list of tickers to filter

        Returns:
            List of upcoming earnings with dates and estimates
        """
        if not self.fmp.is_available:
            return []

        today = datetime.now(UTC).strftime("%Y-%m-%d")
        end_date = (datetime.now(UTC) + timedelta(days=days_ahead)).strftime("%Y-%m-%d")

        try:
            earnings = self.fmp.get_earnings_calendar(from_date=today, to_date=end_date)

            if tickers:
                tickers_upper = [t.upper() for t in tickers]
                earnings = [e for e in earnings if e.get("symbol", "").upper() in tickers_upper]

            return earnings
        except Exception as e:
            logger.error(f"Error fetching earnings calendar: {e}")
            return []

    def mark_for_refresh(self, ticker: str):
        """Mark a ticker's cache as needing refresh."""
        session = self._get_session()
        cache = (
            session.query(FundamentalAnalysisCache)
            .filter(FundamentalAnalysisCache.ticker == ticker.upper())
            .first()
        )

        if cache:
            cache.needs_refresh = True
            session.commit()

    def get_tickers_needing_refresh(self, limit: int = 100) -> list[str]:
        """
        Get list of tickers that need fundamental analysis refresh.

        Returns tickers where:
        - needs_refresh = True
        - next_check_at has passed
        - cache is older than MAX_CACHE_AGE_DAYS
        """
        session = self._get_session()
        now = utc_now()
        max_age = now - timedelta(days=self.MAX_CACHE_AGE_DAYS)

        # Tickers explicitly marked for refresh
        explicit_refresh = (
            session.query(FundamentalAnalysisCache.ticker)
            .filter(FundamentalAnalysisCache.needs_refresh.is_(True))
            .limit(limit)
            .all()
        )

        # Tickers past their check time
        past_check = (
            session.query(FundamentalAnalysisCache.ticker)
            .filter(FundamentalAnalysisCache.next_check_at <= now)
            .limit(limit)
            .all()
        )

        # Tickers that are too old
        too_old = (
            session.query(FundamentalAnalysisCache.ticker)
            .filter(FundamentalAnalysisCache.last_full_analysis_at <= max_age)
            .limit(limit)
            .all()
        )

        # Combine and deduplicate
        tickers = set()
        for row in explicit_refresh + past_check + too_old:
            tickers.add(row[0])

        return list(tickers)[:limit]

    def update_price_only(self, ticker: str, price: float):
        """
        Update just the current price (can be done more frequently).

        This doesn't trigger a full analysis refresh.
        """
        session = self._get_session()
        cache = (
            session.query(FundamentalAnalysisCache)
            .filter(FundamentalAnalysisCache.ticker == ticker.upper())
            .first()
        )

        if cache:
            cache.current_price = price
            cache.price_updated_at = utc_now()

            # Recalculate upside potential
            if cache.intrinsic_value and price:
                cache.upside_potential = (cache.intrinsic_value - price) / price
                cache.undervalued = cache.intrinsic_value > price

            session.commit()

    def get_latest_fiscal_info(self, ticker: str) -> dict | None:
        """
        Get the latest fiscal period info for a ticker from FMP.

        Returns year, quarter, and filing date of most recent financial statement.
        """
        if not self.fmp.is_available:
            return None

        try:
            # Get most recent income statement to find fiscal period
            income = self.fmp.get_income_statement(ticker.upper(), period="quarter", limit=1)
            if income and len(income) > 0:
                latest = income[0]

                # Parse fiscal info
                date_str = latest.get("date", "")
                filing_date_str = latest.get("fillingDate", latest.get("filingDate", ""))
                period = latest.get("period", "")

                fiscal_year = None
                fiscal_quarter = None
                period_end = None
                filing_date = None

                if date_str:
                    try:
                        period_end = datetime.strptime(date_str, "%Y-%m-%d")
                        period_end = period_end.replace(tzinfo=UTC)
                        fiscal_year = period_end.year
                    except ValueError:
                        pass

                if period:
                    # Period is like "Q1", "Q2", "Q3", "Q4", or "FY"
                    fiscal_quarter = period

                if filing_date_str:
                    try:
                        filing_date = datetime.strptime(filing_date_str, "%Y-%m-%d")
                        filing_date = filing_date.replace(tzinfo=UTC)
                    except ValueError:
                        pass

                return {
                    "fiscal_year": fiscal_year,
                    "fiscal_quarter": fiscal_quarter,
                    "period_end": period_end,
                    "filing_date": filing_date,
                }
        except Exception as e:
            logger.debug(f"Error getting fiscal info for {ticker}: {e}")

        return None


# =============================================================================
# Global instance
# =============================================================================

_cache_service: FundamentalCacheService | None = None


def get_fundamental_cache_service(db_session: Session = None) -> FundamentalCacheService:
    """Get or create the fundamental cache service."""
    global _cache_service
    if _cache_service is None or db_session:
        _cache_service = FundamentalCacheService(db_session)
    return _cache_service
