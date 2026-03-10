"""Analysis response schemas."""

from datetime import datetime
from typing import Any

from pydantic import ConfigDict, Field, field_validator

from src.api.schemas.base_schemas import AnalysisType, BaseSchema, StrictInputSchema


class AnalysisRequest(StrictInputSchema):
    """Request for stock analysis."""

    ticker: str = Field(..., min_length=1, max_length=10)
    analysis_type: AnalysisType = AnalysisType.COMPREHENSIVE
    include_news: bool = True
    include_technicals: bool = True
    lookback_days: int = Field(default=365, ge=30, le=3650)

    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, v: str) -> str:
        return v.strip().upper()


class ValuationResult(BaseSchema):
    """Stock valuation result."""

    ticker: str
    company_name: str | None = None
    current_price: float
    intrinsic_value: float | None = None
    upside_potential: float | None = None
    verdict: str  # BUY, SELL, HOLD
    confidence: float = Field(ge=0, le=1)
    analysis_date: datetime

    # Detailed metrics
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    dividend_yield: float | None = None
    dcf_value: float | None = None

    model_config = ConfigDict(extra="allow")


class AnalysisResponse(BaseSchema):
    """Response for stock analysis."""

    ticker: str
    analysis_type: AnalysisType
    valuation: ValuationResult | None = None
    sentiment_score: float | None = Field(None, ge=-1, le=1)
    technical_signals: dict[str, Any] | None = None
    news_summary: str | None = None
    recommendation: str
    risk_factors: list[str] = Field(default_factory=list)
    analyzed_at: datetime


class FundamentalAnalysisResponse(BaseSchema):
    """Response for POST /analysis/fundamental."""

    symbol: str
    analysis: dict[str, Any]
    credits_used: int | float = 0
    credits_remaining: int | float | None = None
    timestamp: str | None = None
    dcf_valuation: dict[str, Any] | None = None

    model_config = ConfigDict(extra="allow")


class TechnicalAnalysisResponse(BaseSchema):
    """Response for POST /analysis/technical."""

    symbol: str
    analysis: dict[str, Any] | None = None
    credits_used: int | float = 0
    credits_remaining: int | float | None = None
    timestamp: str | None = None

    model_config = ConfigDict(extra="allow")


class SentimentAnalysisResponse(BaseSchema):
    """Response for POST /analysis/sentiment."""

    symbol: str
    sentiment: dict[str, Any] | None = None
    credits_used: int | float = 0
    credits_remaining: int | float | None = None
    timestamp: str | None = None

    model_config = ConfigDict(extra="allow")


class DeepAnalysisResponse(BaseSchema):
    """Response for POST /analysis/deep."""

    symbol: str
    credits_used: int | float = 0
    credits_remaining: int | float | None = None
    timestamp: str | None = None

    model_config = ConfigDict(extra="allow")


class ScreenerResponse(BaseSchema):
    """Response for POST /analysis/screen and /screen/advanced."""

    results: list[dict[str, Any]] | None = None
    count: int | None = None
    credits_used: int | float = 0
    credits_remaining: int | float | None = None
    timestamp: str | None = None
    message: str | None = None

    model_config = ConfigDict(extra="allow")


class CompareResponse(BaseSchema):
    """Response for POST /analysis/compare."""

    symbols: list[str]
    comparison: dict[str, Any]
    credits_used: int | float = 0
    credits_remaining: int | float | None = None
    timestamp: str | None = None

    model_config = ConfigDict(extra="allow")


class CommitteeAnalysisResponse(BaseSchema):
    """Response for POST /analysis/committee."""

    symbol: str
    credits_used: int | float = 0
    credits_remaining: int | float | None = None
    timestamp: str | None = None

    model_config = ConfigDict(extra="allow")


class ExplainResponse(BaseSchema):
    """Response for POST /analysis/explain."""

    concept: str | None = None
    explanation: str | None = None
    credits_used: int | float = 0
    cached: bool = False

    model_config = ConfigDict(extra="allow")


class QuoteResponse(BaseSchema):
    """Response for GET /analysis/quote/{symbol}."""

    symbol: str
    price: float | None = None
    change: float | None = None
    change_percent: float | None = None
    volume: int | None = None
    high: float | None = None
    low: float | None = None
    open: float | None = None
    previous_close: float | None = None
    timestamp: str | None = None
    credits_used: int | float = 0


class PopularConceptsResponse(BaseSchema):
    """Response for GET /analysis/concepts/popular."""

    concepts: list[dict[str, Any]]
    count: int
