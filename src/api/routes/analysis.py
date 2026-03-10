"""
Analysis API Routes

Provides endpoints for:
- Fundamental analysis
- Technical analysis
- Sentiment analysis
- Stock screening
- AI committee debate
"""

import asyncio
import json
import logging
import math
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db, require_credits
from src.api.rate_limit import limiter
from src.api.schemas import (
    CommitteeAnalysisResponse,
    CompareResponse,
    DeepAnalysisResponse,
    ExplainResponse,
    FundamentalAnalysisResponse,
    PopularConceptsResponse,
    QuoteResponse,
    ScreenerResponse,
    SentimentAnalysisResponse,
    TechnicalAnalysisResponse,
)
from src.database.models import User

logger = logging.getLogger(__name__)
router = APIRouter()


def safe_float(value) -> float | None:
    """Return None if value is inf/nan, otherwise return value."""
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


# =============================================================================
# SCHEMAS
# =============================================================================


class WACCInput(BaseModel):
    """Optional WACC configuration.

    Users can provide **either** a direct ``wacc_override`` percentage
    **or** the component inputs (risk-free rate, beta, etc.) used to
    compute WACC via the standard formula.  When neither is provided the
    server falls back to the global default (10 %).
    """

    # ── Direct override ──────────────────────────────────────────────
    wacc_override: float | None = Field(
        None,
        ge=0.001,
        le=1.0,
        description="Direct WACC as a decimal (e.g. 0.10 for 10 %). "
        "Takes precedence over component inputs.",
    )

    # ── Component inputs (used to compute WACC when override absent) ─
    risk_free_rate: float | None = Field(
        None, ge=0.0, le=0.30, description="Risk-free rate (e.g. 0.04 for 4 %)"
    )
    beta: float | None = Field(None, ge=-2.0, le=10.0, description="Equity beta")
    equity_risk_premium: float | None = Field(
        None,
        ge=0.0,
        le=0.30,
        description="Equity risk premium (e.g. 0.05 for 5 %)",
    )
    cost_of_debt: float | None = Field(None, ge=0.0, le=0.50, description="Pre-tax cost of debt")
    tax_rate: float | None = Field(None, ge=0.0, le=1.0, description="Corporate tax rate")
    debt_ratio: float | None = Field(None, ge=0.0, le=1.0, description="D / (D + E) weight")


def compute_wacc(cfg: WACCInput | None) -> tuple[float, dict | None]:
    """Resolve the effective WACC from user input.

    Returns ``(wacc_decimal, breakdown_dict_or_None)``.
    *breakdown_dict* is ``None`` when the global default is used or a
    direct override was supplied, otherwise it contains the component
    values that went into the calculation.
    """
    from src.config.settings import Config

    default_wacc = Config.DEFAULT_WACC

    if cfg is None:
        return default_wacc, None

    # 1. Direct override wins
    if cfg.wacc_override is not None:
        return cfg.wacc_override, None

    # 2. Attempt component-based calculation
    rf = cfg.risk_free_rate
    beta = cfg.beta
    erp = cfg.equity_risk_premium
    kd = cfg.cost_of_debt
    tax = cfg.tax_rate
    wd = cfg.debt_ratio

    # Need at least the cost-of-equity inputs
    if rf is not None and beta is not None and erp is not None:
        ke = rf + beta * erp  # CAPM cost of equity

        # If debt params are provided, blend; otherwise use Ke as WACC
        if kd is not None and tax is not None and wd is not None:
            we = 1.0 - wd
            wacc = we * ke + wd * kd * (1.0 - tax)
        else:
            wacc = ke
            wd = 0.0
            kd = kd or 0.0
            tax = tax or 0.0

        breakdown = {
            "risk_free_rate": rf,
            "beta": beta,
            "equity_risk_premium": erp,
            "cost_of_equity": round(ke, 6),
            "cost_of_debt": kd,
            "tax_rate": tax,
            "debt_ratio": wd,
            "equity_ratio": round(1.0 - (wd or 0.0), 6),
            "computed_wacc": round(wacc, 6),
        }
        return round(wacc, 6), breakdown

    # 3. Incomplete components → fall back to default
    return default_wacc, None


class FundamentalAnalysisRequest(BaseModel):
    """Request fundamental analysis for a stock."""

    symbol: str = Field(..., min_length=1, max_length=10)
    include_dcf: bool = Field(
        False, description="Include DCF valuation model (additional 15 credits)"
    )
    wacc: WACCInput | None = Field(
        None,
        description="Custom WACC configuration. Omit to use the default 10 %.",
    )


class TechnicalAnalysisRequest(BaseModel):
    """Request technical analysis for a stock."""

    symbol: str = Field(..., min_length=1, max_length=10)
    timeframe: str = Field("1D", pattern="^(1D|1W|1M|3M|1Y)$")
    indicators: list[str] = Field(
        default=["sma", "rsi", "macd"], description="Technical indicators to include"
    )


class SentimentAnalysisRequest(BaseModel):
    """Request sentiment analysis for a stock."""

    symbol: str = Field(..., min_length=1, max_length=10)
    include_social: bool = Field(True, description="Include social media sentiment")
    include_news: bool = Field(True, description="Include news sentiment")


class DeepAnalysisRequest(BaseModel):
    """Request comprehensive deep analysis combining all analysis types."""

    symbol: str = Field(..., min_length=1, max_length=10)
    force_refresh: bool = Field(False, description="Skip cache and run fresh analysis")
    wacc: WACCInput | None = Field(
        None,
        description="Custom WACC configuration. Omit to use the default 10 %.",
    )


class StockScreenRequest(BaseModel):
    """Screen stocks based on criteria."""

    market_cap_min: float | None = Field(None, ge=0)
    market_cap_max: float | None = Field(None, ge=0)
    pe_ratio_min: float | None = None
    pe_ratio_max: float | None = None
    dividend_yield_min: float | None = Field(None, ge=0)
    dividend_yield_max: float | None = Field(None, ge=0)
    sector: str | None = None
    industry: str | None = None
    price_change_min: float | None = None  # Percent
    price_change_max: float | None = None
    volume_min: int | None = Field(None, ge=0)
    rsi_min: float | None = Field(None, ge=0, le=100)
    rsi_max: float | None = Field(None, ge=0, le=100)
    limit: int = Field(50, ge=1, le=500)


class CompareStocksRequest(BaseModel):
    """Compare multiple stocks."""

    symbols: list[str] = Field(..., min_length=2, max_length=10)
    metrics: list[str] = Field(
        default=[
            "price",
            "pe_ratio",
            "market_cap",
            "dividend_yield",
            "beta",
            "52w_high",
            "52w_low",
        ],
        description="Metrics to compare",
    )


class CommitteeDebateRequest(BaseModel):
    """Request AI committee debate on investment decision."""

    symbol: str = Field(..., min_length=1, max_length=10)
    action: str = Field("evaluate", pattern="^(buy|sell|hold|evaluate)$")
    context: str | None = Field(
        None, max_length=1000, description="Additional context for the debate"
    )


class StreamAnalysisRequest(BaseModel):
    """Request streaming AI analysis via Server-Sent Events."""

    prompt: str = Field(..., min_length=1, max_length=5000, description="Analysis prompt")
    system_prompt: str | None = Field(None, max_length=2000, description="Optional system prompt")
    max_tokens: int = Field(2000, ge=100, le=8000)
    temperature: float = Field(0.7, ge=0.0, le=1.0)


class ConceptExplanationRequest(BaseModel):
    """Request AI explanation for a financial concept."""

    concept: str = Field(
        ..., min_length=1, max_length=200, description="The financial concept to explain"
    )
    context: str | None = Field(
        None, max_length=500, description="Additional context for the explanation"
    )
    refresh: bool = Field(False, description="Force regenerate explanation even if cached")


# =============================================================================
# FUNDAMENTAL ANALYSIS
# =============================================================================


@router.post("/fundamental", response_model=FundamentalAnalysisResponse)
@limiter.limit("20/minute")
async def fundamental_analysis(
    request: Request,
    body: FundamentalAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("fundamental_analysis")),
) -> dict[str, Any]:
    """
    Perform fundamental analysis on a stock.

    **Cost: 5 credits** (+ 15 credits if DCF included)

    Returns comprehensive fundamental metrics including:
    - Financial ratios (P/E, P/B, ROE, etc.)
    - Growth metrics
    - Profitability analysis
    - Balance sheet health
    """
    symbol = body.symbol.upper()

    # Calculate total cost
    base_cost = 5
    dcf_cost = 15 if body.include_dcf else 0
    total_cost = base_cost + dcf_cost

    # Check credits for full amount
    from src.services.billing_service import BillingService

    billing = BillingService(db)

    if body.include_dcf:
        # Need to check for combined cost
        balance = billing.get_credit_balance(current_user.id)
        if balance < total_cost:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={
                    "message": "Insufficient credits for analysis with DCF",
                    "required": total_cost,
                    "available": balance,
                    "breakdown": {"fundamental": base_cost, "dcf": dcf_cost},
                },
            )

    # Deduct base credits
    # Credits already checked by dependency
    try:
        from src.agents.fundamental_analyst import FundamentalAnalyst

        wacc_value, wacc_breakdown = compute_wacc(body.wacc)
        agent = FundamentalAnalyst(wacc=wacc_value)
        analysis = await asyncio.to_thread(agent.analyze, symbol)

        # Use the actual WACC the agent computed (may be per-company if user
        # didn't override). Fall back to the input value.
        actual_wacc = wacc_value
        if hasattr(analysis, "wacc_used") and analysis.wacc_used is not None:
            actual_wacc = analysis.wacc_used

        # Prefer user-provided breakdown, otherwise use the agent's
        # per-company breakdown (computed via CostOfCapital/CAPM).
        if not wacc_breakdown and hasattr(analysis, "wacc_components") and analysis.wacc_components:
            wacc_breakdown = analysis.wacc_components

        result = {
            "symbol": symbol,
            "timestamp": datetime.now(UTC).isoformat(),
            "analysis": analysis,
            "credits_used": base_cost,
            "wacc_used": round(actual_wacc, 6),
        }

        if wacc_breakdown:
            result["wacc_breakdown"] = wacc_breakdown

        # Add DCF if requested
        if body.include_dcf:
            # Deduct DCF credits
            billing.deduct_credits(current_user.id, dcf_cost, "dcf_valuation")

            dcf_result = await asyncio.to_thread(agent.dcf_valuation, symbol)
            result["dcf_valuation"] = dcf_result
            result["credits_used"] = total_cost

        result["credits_remaining"] = billing.get_credit_balance(current_user.id)

        return result

    except Exception:
        logger.exception(f"Fundamental analysis error for {symbol}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Analysis service temporarily unavailable",
        )


# =============================================================================
# TECHNICAL ANALYSIS
# =============================================================================


@router.post("/technical", response_model=TechnicalAnalysisResponse)
@limiter.limit("20/minute")
async def technical_analysis(
    request: Request,
    body: TechnicalAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("technical_analysis")),
) -> dict[str, Any]:
    """
    Perform technical analysis on a stock.

    **Cost: 3 credits**

    Returns:
    - Price chart data
    - Technical indicators (SMA, RSI, MACD, etc.)
    - Support/resistance levels
    - Pattern detection
    """
    symbol = body.symbol.upper()

    # Deduct credits
    # Credits already checked by dependency
    try:
        from src.agents.technical_analyst import TechnicalAnalystAgent

        agent = TechnicalAnalystAgent()
        analysis = await asyncio.to_thread(agent.analyze, symbol, body.timeframe, body.indicators)

        return {
            "symbol": symbol,
            "timeframe": body.timeframe,
            "timestamp": datetime.now(UTC).isoformat(),
            "analysis": analysis,
            "indicators_used": body.indicators,
            "credits_used": credit_check.get("credits_deducted", 0),
            "credits_remaining": credit_check.get("balance_after", 0),
        }

    except Exception:
        logger.exception(f"Technical analysis error for {symbol}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Analysis service temporarily unavailable",
        )


# =============================================================================
# SENTIMENT ANALYSIS
# =============================================================================


@router.post("/sentiment", response_model=SentimentAnalysisResponse)
@limiter.limit("20/minute")
async def sentiment_analysis(
    request: Request,
    body: SentimentAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("sentiment_analysis")),
) -> dict[str, Any]:
    """
    Perform sentiment analysis on a stock.

    **Cost: 8 credits**

    Returns:
    - Overall sentiment score
    - News sentiment breakdown
    - Social media sentiment (if enabled)
    - Key topics and mentions
    """
    symbol = body.symbol.upper()

    # Deduct credits
    # Credits already checked by dependency
    try:
        from src.agents.sentiment_scout import SentimentScoutAgent

        agent = SentimentScoutAgent()
        analysis = await asyncio.to_thread(
            agent.analyze, symbol, body.include_social, body.include_news
        )

        return {
            "symbol": symbol,
            "timestamp": datetime.now(UTC).isoformat(),
            "sentiment": analysis,
            "sources": {"news": body.include_news, "social": body.include_social},
            "credits_used": credit_check.get("credits_deducted", 0),
            "credits_remaining": credit_check.get("balance_after", 0),
        }

    except Exception:
        logger.exception(f"Sentiment analysis error for {symbol}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Analysis service temporarily unavailable",
        )


# =============================================================================
# DEEP ANALYSIS (COMPREHENSIVE)
# =============================================================================


@router.post("/deep", response_model=DeepAnalysisResponse)
@limiter.limit("20/minute")
async def deep_analysis(
    request: Request,
    body: DeepAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("deep_analysis")),
) -> dict[str, Any]:
    """
    Perform comprehensive deep analysis combining fundamental, technical, and sentiment.

    **Cost: 20 credits**

    Returns:
    - Fundamental analysis (valuation models, ratios)
    - Technical analysis (indicators, patterns)
    - Sentiment analysis (news, social)
    - Composite score and AI verdict
    - Target price and stop-loss recommendations
    """
    symbol = body.symbol.upper()

    # Deduct credits
    # Credits already checked by dependency
    try:
        from src.services.analysis_service import AnalysisService

        wacc_value, wacc_breakdown = compute_wacc(body.wacc)
        service = AnalysisService(wacc=wacc_value)
        result = await asyncio.to_thread(
            service.run_deep_analysis,
            ticker=symbol,
            user_id=current_user.id,
            force_refresh=body.force_refresh,
        )

        # Extract per-company WACC from the fundamental analysis if available
        result_dict = result.to_dict()
        actual_wacc = wacc_value
        fundamental = result_dict.get("fundamental", {})
        if isinstance(fundamental, dict):
            if fundamental.get("wacc_used") is not None:
                actual_wacc = fundamental["wacc_used"]
            if not wacc_breakdown and fundamental.get("wacc_components"):
                wacc_breakdown = fundamental["wacc_components"]

        response = {
            "symbol": symbol,
            "timestamp": datetime.now(UTC).isoformat(),
            "analysis": result_dict,
            "action": result.action,
            "target_price": safe_float(result.target_price),
            "stop_loss_price": safe_float(result.stop_loss_price),
            "overall_score": safe_float(result.overall_score),
            "overall_confidence": safe_float(result.overall_confidence),
            "from_cache": result.from_cache,
            "analysis_duration_ms": result.analysis_duration_ms,
            "credits_used": credit_check.get("credits_deducted", 0),
            "credits_remaining": credit_check.get("balance_after", 0),
            "wacc_used": round(actual_wacc, 6),
            "disclaimer": "This is AI-generated analysis and not financial advice. Always do your own research.",
        }

        if wacc_breakdown:
            response["wacc_breakdown"] = wacc_breakdown

        return response

    except Exception:
        logger.exception(f"Deep analysis error for {symbol}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Analysis service temporarily unavailable",
        )


# =============================================================================
# AI STREAMING (Server-Sent Events)
# =============================================================================


@router.post("/stream")
@limiter.limit("20/minute")
async def stream_analysis(
    request: Request,
    body: StreamAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("ai_analysis")),
) -> StreamingResponse:
    """
    Stream AI analysis via Server-Sent Events (SSE).

    **Cost: 3 credits**

    Returns a stream of SSE events:
    - `event: delta` — partial content chunk
    - `event: complete` — final content with usage stats
    - `event: error` — error message

    Connect using `fetch()` with `ReadableStream` or `EventSource`.
    """
    from src.services.unified_ai_service import UnifiedAIService

    ai_service = UnifiedAIService()

    async def event_generator() -> AsyncGenerator[str]:
        """Generate SSE events from the AI streaming response."""
        try:
            async for chunk in ai_service.analyze_streaming(
                prompt=body.prompt,
                system_prompt=body.system_prompt,
                max_tokens=body.max_tokens,
                temperature=body.temperature,
                user_id=current_user.id,
            ):
                # Check if client disconnected
                if await request.is_disconnected():
                    logger.info("Client disconnected during streaming")
                    break

                event_type = chunk.get("type", "delta")
                data = json.dumps(
                    {
                        "content": chunk.get("content", ""),
                        "usage": chunk.get("usage"),
                    },
                    default=str,
                )
                yield f"event: {event_type}\ndata: {data}\n\n"

        except Exception as e:
            logger.exception("Streaming error")
            error_data = json.dumps({"content": str(e)})
            yield f"event: error\ndata: {error_data}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )


@router.post("/explain/stream")
@limiter.limit("20/minute")
async def stream_explain_concept(
    request: Request,
    body: ConceptExplanationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("concept_explanation")),
) -> StreamingResponse:
    """
    Stream AI Professor explanation via Server-Sent Events.

    **Cost: 2 credits**

    Real-time streaming of financial concept explanations.
    """
    from src.services.unified_ai_service import UnifiedAIService

    ai_service = UnifiedAIService()

    # J.3.1/J.3.2 — Enrich streaming prompt with ratio ranges & param guidance
    from data.ratio_ranges import (
        format_parameter_guidance_for_prompt,
        format_ratio_context_for_prompt,
    )

    matched_ratio, matched_param = _match_ratio_or_param(body.concept)

    system_prompt = (
        "You are an expert financial professor. Explain financial concepts clearly "
        "and concisely to retail investors. Use simple language, analogies, and "
        "examples. Structure your response with clear sections."
    )
    if matched_ratio:
        ratio_block = format_ratio_context_for_prompt(matched_ratio)
        system_prompt += (
            "\n\nWhen explaining this ratio, include typical value ranges by sector "
            "from the reference data below. Mention 3–4 sectors.\n\n"
            f"{ratio_block}"
        )
    if matched_param:
        param_block = format_parameter_guidance_for_prompt(matched_param)
        system_prompt += (
            "\n\nInclude guidance on conservative, moderate, and aggressive settings.\n\n"
            f"{param_block}"
        )

    prompt = f"Explain this financial concept: {body.concept}"
    if body.context:
        prompt += f"\n\nAdditional context: {body.context}"

    async def event_generator() -> AsyncGenerator[str]:
        try:
            async for chunk in ai_service.analyze_streaming(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=1500,
                temperature=0.5,
                user_id=current_user.id,
            ):
                if await request.is_disconnected():
                    break

                event_type = chunk.get("type", "delta")
                data = json.dumps(
                    {"content": chunk.get("content", ""), "usage": chunk.get("usage")},
                    default=str,
                )
                yield f"event: {event_type}\ndata: {data}\n\n"

        except Exception as e:
            logger.exception("Explain streaming error")
            error_data = json.dumps({"content": str(e)})
            yield f"event: error\ndata: {error_data}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# =============================================================================
# STOCK SCREENING
# =============================================================================


@router.post("/screen", response_model=ScreenerResponse)
@limiter.limit("20/minute")
async def screen_stocks(
    request: Request,
    body: StockScreenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("screen_stocks")),
) -> dict[str, Any]:
    """
    Screen stocks based on criteria.

    **Cost: 3 credits**

    Filter stocks by fundamental and technical metrics.
    """
    # Deduct credits
    # Credits already checked by dependency
    try:
        from src.services.screening_service import ScreeningService

        screener = ScreeningService()
        results = await screener.screen(
            market_cap_min=body.market_cap_min,
            market_cap_max=body.market_cap_max,
            pe_ratio_min=body.pe_ratio_min,
            pe_ratio_max=body.pe_ratio_max,
            dividend_yield_min=body.dividend_yield_min,
            dividend_yield_max=body.dividend_yield_max,
            sector=body.sector,
            industry=body.industry,
            price_change_min=body.price_change_min,
            price_change_max=body.price_change_max,
            volume_min=body.volume_min,
            rsi_min=body.rsi_min,
            rsi_max=body.rsi_max,
            limit=body.limit,
        )

        return {
            "timestamp": datetime.now(UTC).isoformat(),
            "criteria": body.model_dump(exclude_none=True),
            "results": results,
            "count": len(results),
            "credits_used": credit_check.get("credits_deducted", 0),
            "credits_remaining": credit_check.get("balance_after", 0),
        }

    except Exception:
        logger.exception("Stock screening error")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Screening service temporarily unavailable",
        )


@router.post("/screen/advanced", response_model=ScreenerResponse)
@limiter.limit("20/minute")
def advanced_screen(
    request: Request,
    body: StockScreenRequest,
    custom_filters: dict | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("advanced_screening")),
) -> dict[str, Any]:
    """
    Advanced stock screening with custom filters.

    **Cost: 10 credits**

    Supports custom filter expressions and combined criteria.
    """
    # Deduct credits
    # Credits already checked by dependency
    # Placeholder for advanced screening
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "message": "Advanced screening endpoint - implementation pending",
        "credits_used": credit_check.get("credits_deducted", 0),
        "credits_remaining": credit_check.get("balance_after", 0),
    }


# =============================================================================
# COMPARE STOCKS
# =============================================================================


@router.post("/compare", response_model=CompareResponse)
@limiter.limit("20/minute")
async def compare_stocks(
    request: Request,
    body: CompareStocksRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("compare_stocks")),
) -> dict[str, Any]:
    """
    Compare multiple stocks side by side.

    **Cost: 3 credits**

    Returns comparison table with requested metrics.
    """
    symbols = [s.upper() for s in body.symbols]

    # Deduct credits
    # Credits already checked by dependency
    try:
        from src.services.market_service import MarketService

        market = MarketService()
        comparison = {}

        for symbol in symbols:
            quote = await market.get_quote(symbol)
            fundamentals = await market.get_fundamentals(symbol)

            comparison[symbol] = {
                metric: _get_metric_value(quote, fundamentals, metric) for metric in body.metrics
            }

        return {
            "timestamp": datetime.now(UTC).isoformat(),
            "symbols": symbols,
            "metrics": body.metrics,
            "comparison": comparison,
            "credits_used": credit_check.get("credits_deducted", 0),
            "credits_remaining": credit_check.get("balance_after", 0),
        }

    except Exception:
        logger.exception("Stock comparison error")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Comparison service temporarily unavailable",
        )


def _get_metric_value(quote: dict, fundamentals: dict, metric: str) -> Any:
    """Extract metric value from quote/fundamentals data."""
    metric_mapping = {
        "price": ("quote", "price"),
        "pe_ratio": ("fundamentals", "pe_ratio"),
        "market_cap": ("fundamentals", "market_cap"),
        "dividend_yield": ("fundamentals", "dividend_yield"),
        "beta": ("fundamentals", "beta"),
        "52w_high": ("quote", "52_week_high"),
        "52w_low": ("quote", "52_week_low"),
        "volume": ("quote", "volume"),
        "change": ("quote", "change_percent"),
    }

    if metric not in metric_mapping:
        return None

    source, key = metric_mapping[metric]
    data = quote if source == "quote" else fundamentals
    return data.get(key)


# =============================================================================
# AI COMMITTEE DEBATE
# =============================================================================


@router.post("/committee", response_model=CommitteeAnalysisResponse)
@limiter.limit("20/minute")
async def committee_debate(
    request: Request,
    body: CommitteeDebateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("committee_debate")),
) -> dict[str, Any]:
    """
    AI Committee debate on an investment decision.

    **Cost: 25 credits**

    Multiple AI agents debate the investment merits:
    - Fundamental Analyst
    - Technical Analyst
    - Risk Manager
    - Sentiment Scout
    - Director (synthesizes final recommendation)

    Returns detailed debate transcript and final recommendation.
    """
    symbol = body.symbol.upper()

    # Deduct credits
    # Credits already checked by dependency
    try:
        from src.agents.director import Director

        director = Director()
        debate_result = await director.convene_committee(
            symbol=symbol,
            action=body.action,
            context=body.context,
            user_risk_tolerance=current_user.risk_tolerance.value
            if current_user.risk_tolerance
            else "moderate",
        )

        return {
            "symbol": symbol,
            "action_evaluated": body.action,
            "timestamp": datetime.now(UTC).isoformat(),
            "debate": debate_result.get("transcript", []),
            "agent_opinions": debate_result.get("opinions", {}),
            "recommendation": debate_result.get("recommendation"),
            "confidence": debate_result.get("confidence"),
            "key_factors": debate_result.get("key_factors", []),
            "risks": debate_result.get("risks", []),
            "credits_used": credit_check.get("credits_deducted", 0),
            "credits_remaining": credit_check.get("balance_after", 0),
            "disclaimer": "This is AI-generated analysis and not financial advice. Always do your own research.",
        }

    except Exception:
        logger.exception(f"Committee debate error for {symbol}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Analysis service temporarily unavailable",
        )


# =============================================================================
# QUICK LOOKUP
# =============================================================================


@router.get("/quote/{symbol}", response_model=QuoteResponse)
@limiter.limit("20/minute")
async def get_quote(
    request: Request,
    symbol: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("price_quote")),
) -> dict[str, Any]:
    """
    Get current price quote for a symbol.

    **Cost: 1 credit**
    """
    symbol = symbol.upper()

    # Deduct credits
    # Credits already checked by dependency
    try:
        from src.services.market_service import MarketService

        market = MarketService()
        quote = await market.get_quote(symbol)

        return {
            "symbol": symbol,
            "price": quote.get("price"),
            "change": quote.get("change"),
            "change_percent": quote.get("change_percent"),
            "volume": quote.get("volume"),
            "high": quote.get("high"),
            "low": quote.get("low"),
            "open": quote.get("open"),
            "previous_close": quote.get("previous_close"),
            "timestamp": datetime.now(UTC).isoformat(),
            "credits_used": credit_check.get("credits_deducted", 0),
        }

    except Exception:
        logger.exception(f"Quote error for {symbol}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Quote service temporarily unavailable",
        )


# =============================================================================
# AI PROFESSOR - CONCEPT EXPLANATIONS
# =============================================================================


def _match_ratio_or_param(concept: str) -> tuple[str | None, str | None]:
    """Return ``(ratio_key, param_key)`` if *concept* matches a known ratio or param.

    Simple keyword matching — good enough to inject the right reference data
    into the AI Professor prompt.
    """
    from data.ratio_ranges import RATIO_RANGES, STRATEGY_PARAMETER_GUIDANCE

    concept_lower = concept.lower().replace("-", " ").replace("/", " ")

    # Ratio matching — check name, key, and common aliases
    _RATIO_ALIASES: dict[str, list[str]] = {
        "pe_ratio": ["p e", "pe ratio", "price to earnings", "price earnings"],
        "pb_ratio": ["p b", "pb ratio", "price to book", "price book"],
        "ps_ratio": ["p s", "ps ratio", "price to sales", "price sales"],
        "ev_ebitda": ["ev ebitda", "enterprise value ebitda", "ev to ebitda"],
        "roe": ["roe", "return on equity"],
        "roa": ["roa", "return on assets"],
        "roic": ["roic", "return on invested capital"],
        "operating_margin": ["operating margin"],
        "free_cash_flow_yield": ["free cash flow yield", "fcf yield"],
        "debt_to_equity": ["debt to equity", "d e ratio", "de ratio", "leverage ratio"],
        "current_ratio": ["current ratio"],
        "dividend_yield": ["dividend yield"],
        "payout_ratio": ["payout ratio", "dividend payout"],
    }
    matched_ratio = None
    for key, aliases in _RATIO_ALIASES.items():
        if key in RATIO_RANGES and any(alias in concept_lower for alias in aliases):
            matched_ratio = key
            break

    # Parameter matching — check key (underscore & space forms) and display name
    matched_param = None
    concept_no_underscore = concept_lower.replace("_", " ")
    for key, info in STRATEGY_PARAMETER_GUIDANCE.items():
        key_spaced = key.replace("_", " ")
        name_normalised = info["name"].lower().replace("-", " ").replace("/", " ")
        if (
            key in concept_lower
            or key_spaced in concept_no_underscore
            or name_normalised in concept_lower
        ):
            matched_param = key
            break

    return matched_ratio, matched_param


def _build_professor_system_prompt(
    concept: str,
    context: str | None = None,
) -> str:
    """Build the AI Professor system prompt, enriched with ratio ranges (J.3.1)
    and parameter guidance (J.3.2) when the concept matches known data."""
    from data.ratio_ranges import (
        build_parameter_guidance_prompt_block,
        format_parameter_guidance_for_prompt,
        format_ratio_context_for_prompt,
    )

    matched_ratio, matched_param = _match_ratio_or_param(concept)

    # Base system prompt
    prompt = (
        "You are the AI Professor, an expert financial educator.\n"
        "Your role is to explain financial concepts in plain, accessible language.\n"
        "Provide two explanations:\n"
        "1. A detailed explanation (2-3 paragraphs) - clear, informative, with examples\n"
        '2. A simple "explain like I\'m 5" version (1-2 sentences)\n\n'
        "Also categorize the concept as one of: valuation, technical, risk, market, "
        "accounting, strategy, or general.\n"
    )

    # J.3.1 — Inject sector-specific ratio ranges
    if matched_ratio:
        ratio_block = format_ratio_context_for_prompt(matched_ratio)
        prompt += (
            "\n--- REFERENCE DATA (use in your explanation) ---\n"
            "When explaining this ratio, you MUST include typical value ranges "
            "by sector from the data below. Mention 3–4 sectors as examples.\n\n"
            f"{ratio_block}\n"
            "--- END REFERENCE DATA ---\n"
        )

    # J.3.2 — Inject parameter guidance
    if matched_param:
        param_block = format_parameter_guidance_for_prompt(matched_param)
        prompt += (
            "\n--- PARAMETER GUIDANCE ---\n"
            "When explaining this parameter, include what conservative, moderate, "
            "and aggressive settings look like and why an investor might choose each.\n\n"
            f"{param_block}\n"
            "--- END PARAMETER GUIDANCE ---\n"
        )

    # If no specific match but concept is clearly about strategy parameters
    if (
        not matched_ratio
        and not matched_param
        and any(
            kw in concept.lower()
            for kw in ["strategy parameter", "strategy setting", "backtest parameter"]
        )
    ):
        prompt += (
            "\n--- PARAMETER GUIDANCE ---\n"
            "Include guidance on what conservative, moderate, and aggressive settings "
            "look like for common strategy parameters.\n\n"
            f"{build_parameter_guidance_prompt_block()}\n"
            "--- END PARAMETER GUIDANCE ---\n"
        )

    prompt += (
        "\nIMPORTANT: Return ONLY valid JSON in this exact format, nothing else:\n"
        '{"explanation": "detailed explanation here", "simple": "ELI5 version here", '
        '"category": "category"}'
    )

    return prompt


def _generate_explanation_with_claude(concept: str, context: str | None = None) -> dict:
    """Generate explanation using Claude API."""
    import json
    import os

    import anthropic

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY not configured")

    client = anthropic.Anthropic(api_key=api_key)

    system_prompt = _build_professor_system_prompt(concept, context)

    user_message = f"Explain this financial concept: {concept}"
    if context:
        user_message += f"\n\nContext: {context}"

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1500,
        messages=[{"role": "user", "content": f"{system_prompt}\n\n{user_message}"}],
    )

    content = response.content[0].text.strip()

    # Parse JSON from response
    try:
        # Try to find JSON in the response
        if content.startswith("{"):
            result = json.loads(content)
        else:
            # Try to extract JSON from text
            import re

            json_match = re.search(r'\{[^{}]*"explanation"[^{}]*\}', content, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group())
            else:
                # Fallback: use the content as explanation
                result = {
                    "explanation": content,
                    "simple": content[:200] + "..." if len(content) > 200 else content,
                    "category": "general",
                }
    except json.JSONDecodeError:
        result = {
            "explanation": content,
            "simple": content[:200] + "..." if len(content) > 200 else content,
            "category": "general",
        }

    return result


async def _generate_explanation_with_grok(concept: str, context: str | None = None) -> dict:
    """Generate explanation using Grok API (xAI) as fallback."""
    import json
    import os

    from src.core.http_client import get_http_client

    api_key = os.environ.get("XAI_API_KEY") or os.environ.get("GROK_API_KEY")
    if not api_key:
        raise ValueError("GROK/XAI API key not configured")

    system_prompt = _build_professor_system_prompt(concept, context)

    user_message = f"Explain this financial concept: {concept}"
    if context:
        user_message += f"\n\nContext: {context}"

    client = get_http_client()
    response = await client.post(
        "https://api.x.ai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": "grok-2-latest",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            "temperature": 0.7,
            "max_tokens": 1500,
        },
        timeout=30.0,
    )
    response.raise_for_status()
    data = response.json()

    content = data["choices"][0]["message"]["content"].strip()

    try:
        if content.startswith("{"):
            result = json.loads(content)
        else:
            import re

            json_match = re.search(r'\{[^{}]*"explanation"[^{}]*\}', content, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group())
            else:
                result = {
                    "explanation": content,
                    "simple": content[:200] + "..." if len(content) > 200 else content,
                    "category": "general",
                }
    except json.JSONDecodeError:
        result = {
            "explanation": content,
            "simple": content[:200] + "..." if len(content) > 200 else content,
            "category": "general",
        }

    return result


@router.post("/explain", response_model=ExplainResponse)
@limiter.limit("20/minute")
async def explain_concept(
    request: Request,
    body: ConceptExplanationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("concept_explanation")),
) -> dict[str, Any]:
    """
    AI Professor: Get a plain-language explanation of a financial concept.

    **Cost: 2 credits** (free if cached)

    Explanations are cached in the database for faster subsequent lookups.
    If a cached explanation exists, it will be returned immediately (no credit cost).

    Set `refresh: true` to force regenerate the explanation.

    Example concepts:
    - P/E Ratio
    - Market Cap
    - DCF Analysis
    - RSI Indicator
    - Beta
    - Dividend Discount Model (DDM)
    """
    import hashlib

    from src.database.models import AiExplanation

    # Normalize concept key
    concept_key = hashlib.md5(body.concept.lower().strip().encode()).hexdigest()[:20]

    # DB-004: Use ORM model instead of raw DDL + raw SQL
    # Table is created by Alembic migration from the AiExplanation model

    # Check cache first (unless refresh is requested)
    if not body.refresh:
        try:
            cached = (
                db.query(AiExplanation).filter(AiExplanation.concept_key == concept_key).first()
            )

            if cached and cached.explanation:
                # Update query count
                cached.query_count += 1
                db.commit()

                return {
                    "concept": body.concept,
                    "explanation": cached.explanation,
                    "simple_explanation": cached.explanation_simple,
                    "category": cached.category,
                    "from_cache": True,
                    "credits_used": 0,
                    "message": "Retrieved from cache - no credits used",
                }
        except Exception as e:
            logger.warning(f"Cache lookup failed: {e}")
            db.rollback()

    # Generate new explanation with AI (Claude primary, Grok fallback)
    result = None
    ai_source = None
    errors = []

    # Try Claude first
    try:
        result = await asyncio.to_thread(
            _generate_explanation_with_claude, body.concept, body.context
        )
        ai_source = "claude"
        logger.info(f"Generated explanation with Claude for: {body.concept}")
    except Exception as claude_err:
        errors.append(f"Claude: {str(claude_err)}")
        logger.warning(f"Claude API failed: {claude_err}")

        # Try Grok as fallback
        try:
            result = await _generate_explanation_with_grok(body.concept, body.context)
            ai_source = "grok"
            logger.info(f"Generated explanation with Grok (fallback) for: {body.concept}")
        except Exception as grok_err:
            errors.append(f"Grok: {str(grok_err)}")
            logger.error(f"Grok API also failed: {grok_err}")

    if not result:
        logger.error("All AI providers failed: %s", "; ".join(errors))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service temporarily unavailable. Please try again later.",
        )

    # Cache the result (DB-004: ORM upsert)
    try:
        existing = db.query(AiExplanation).filter(AiExplanation.concept_key == concept_key).first()

        if existing:
            existing.explanation = result.get("explanation", "")
            existing.explanation_simple = result.get("simple", "")
            existing.category = result.get("category", "general")
            existing.query_count += 1
        else:
            new_entry = AiExplanation(
                concept_key=concept_key,
                concept_name=body.concept,
                explanation=result.get("explanation", ""),
                explanation_simple=result.get("simple", ""),
                category=result.get("category", "general"),
            )
            db.add(new_entry)
        db.commit()
        logger.info(f"Cached explanation for: {body.concept}")
    except Exception as cache_err:
        logger.warning(f"Failed to cache explanation: {cache_err}")
        db.rollback()

    return {
        "concept": body.concept,
        "explanation": result.get("explanation", ""),
        "simple_explanation": result.get("simple", ""),
        "category": result.get("category", "general"),
        "from_cache": False,
        "ai_source": ai_source,
        "credits_used": credit_check.get("credits_deducted", 0),
        "credits_remaining": credit_check.get("balance_after", 0),
    }


@router.get("/concepts/popular", response_model=PopularConceptsResponse)
@limiter.limit("20/minute")
def get_popular_concepts(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Get most frequently queried financial concepts with their explanations.

    **Cost: Free**
    """
    from src.database.models import AiExplanation

    try:
        # DB-004: ORM query replaces raw SQL
        results = (
            db.query(AiExplanation).order_by(AiExplanation.query_count.desc()).limit(limit).all()
        )

        return {
            "concepts": [
                {
                    "name": row.concept_name,
                    "simple_explanation": row.explanation_simple,
                    "category": row.category,
                    "popularity": row.query_count,
                }
                for row in results
            ],
            "count": len(results),
        }
    except Exception as e:
        logger.error(f"Popular concepts error: {e}")
        return {"concepts": [], "count": 0}


# =============================================================================
# AI PROFESSOR - RATIO COMPARISON (J.3.4)
# =============================================================================


class RatioComparisonItem(BaseModel):
    """A single ratio value for a holding."""

    ticker: str = Field(..., description="Stock ticker symbol")
    sector: str | None = Field(None, description="GICS sector (e.g. 'technology')")
    ratios: dict[str, float] = Field(
        ...,
        description="Map of ratio_key → value, e.g. {'pe_ratio': 25.3, 'roe': 18.5}",
    )


class RatioComparisonRequest(BaseModel):
    """Request to compare portfolio/watchlist ratios against benchmarks."""

    holdings: list[RatioComparisonItem] = Field(
        ...,
        min_length=1,
        max_length=50,
        description="List of holdings with their ratio values",
    )


@router.post("/professor/compare-ratios", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def compare_portfolio_ratios(
    request: Request,
    body: RatioComparisonRequest,
    current_user: User = Depends(get_current_user),
    credit_check: dict = Depends(require_credits("professor_explain")),
) -> dict[str, Any]:
    """
    AI Professor: Compare portfolio/watchlist ratios against sector benchmarks.

    **Cost: 1 credit**

    For each holding, flags ratios that fall outside the typical sector range
    and provides a plain-language summary of outliers.
    """
    from data.ratio_ranges import RATIO_RANGES, classify_ratio_value, get_sector_range

    results: list[dict[str, Any]] = []

    for holding in body.holdings:
        ticker_result: dict[str, Any] = {
            "ticker": holding.ticker,
            "sector": holding.sector,
            "assessments": {},
            "outliers": [],
        }

        for ratio_key, value in holding.ratios.items():
            entry = RATIO_RANGES.get(ratio_key)
            if not entry:
                continue

            classification = classify_ratio_value(ratio_key, value, holding.sector)
            unit = entry.get("unit", "x")
            sector_range = get_sector_range(ratio_key, holding.sector) if holding.sector else None

            assessment: dict[str, Any] = {
                "ratio_name": entry["name"],
                "value": value,
                "classification": classification,
                "market_average": entry["market_average"],
                "market_range": {"low": entry["low"], "high": entry["high"]},
            }

            if sector_range:
                assessment["sector_range"] = sector_range

            # Flag outliers
            is_outlier = False
            direction = ""
            if sector_range:
                if value < sector_range["low"]:
                    is_outlier = True
                    direction = "below"
                elif value > sector_range["high"]:
                    is_outlier = True
                    direction = "above"
            else:
                if value < entry["low"]:
                    is_outlier = True
                    direction = "below"
                elif value > entry["high"]:
                    is_outlier = True
                    direction = "above"

            assessment["is_outlier"] = is_outlier

            if is_outlier:
                sector_label = (
                    holding.sector.replace("_", " ").title() if holding.sector else "market"
                )
                if sector_range:
                    range_str = f"{sector_range['low']}–{sector_range['high']}{unit}"
                else:
                    range_str = f"{entry['low']}–{entry['high']}{unit}"

                warning = (
                    f"{holding.ticker}: {entry['name']} = {value}{unit} is "
                    f"{direction} {sector_label} range ({range_str})"
                )
                assessment["warning"] = warning
                ticker_result["outliers"].append(warning)

            ticker_result["assessments"][ratio_key] = assessment

        results.append(ticker_result)

    # Build summary
    all_outliers = [o for r in results for o in r["outliers"]]
    total_ratios = sum(len(h.ratios) for h in body.holdings)

    return {
        "holdings": results,
        "summary": {
            "total_holdings": len(body.holdings),
            "total_ratios_checked": total_ratios,
            "total_outliers": len(all_outliers),
            "outlier_warnings": all_outliers,
        },
        "credits_used": credit_check.get("credits_deducted", 0),
        "credits_remaining": credit_check.get("balance_after", 0),
    }


@router.get("/professor/ratio-ranges", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_ratio_ranges(
    request: Request,
    ratio: str | None = Query(None, description="Specific ratio key, or omit for all"),
    sector: str | None = Query(None, description="Filter sector ranges by sector name"),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Get reference ratio ranges used by the AI Professor.

    **Cost: Free**

    Returns sector-specific benchmarks for one or all financial ratios.
    """
    from data.ratio_ranges import RATIO_RANGES, get_ratio_info

    if ratio:
        info = get_ratio_info(ratio)
        if not info:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown ratio key: {ratio}. Available: {list(RATIO_RANGES.keys())}",
            )
        result = dict(info)
        if sector:
            sector_key = sector.lower().replace(" ", "_")
            result["sectors"] = {sector_key: info["sectors"].get(sector_key, {})}
        return {"ratio": ratio, "data": result}

    # Return all ratios (optionally filtered to one sector)
    all_ratios: dict[str, Any] = {}
    for key, entry in RATIO_RANGES.items():
        summary: dict[str, Any] = {
            "name": entry["name"],
            "market_average": entry["market_average"],
            "low": entry["low"],
            "high": entry["high"],
            "interpretation": entry["interpretation"],
        }
        if sector:
            sector_key = sector.lower().replace(" ", "_")
            sr = entry.get("sectors", {}).get(sector_key)
            if sr:
                summary["sector_range"] = sr
        all_ratios[key] = summary

    return {"ratios": all_ratios, "count": len(all_ratios)}


# =============================================================================
# AI COMPANY DESCRIPTION
# =============================================================================


class CompanyDescriptionResponse(BaseModel):
    """Response for AI-generated company description."""

    ticker: str
    company_name: str | None = None
    description: str | None = None
    ai_provider: str | None = None
    model_used: str | None = None
    generated_at: str | None = None
    expires_at: str | None = None
    hit_count: int = 0
    cached: bool = False
    error: str | None = None


@router.get(
    "/company-description/{symbol}",
    response_model=CompanyDescriptionResponse,
)
@limiter.limit("10/minute")
async def get_company_description(
    request: Request,
    symbol: str,
    force_refresh: bool = Query(False, description="Force regeneration even if cached"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("analysis")),
) -> dict[str, Any]:
    """
    Get an AI-generated company description for a stock.

    Combines FMP company profile, SEC 10-K annual reports, and recent news
    into a comprehensive, investor-focused company overview.

    Results are cached for 30 days. Use `force_refresh=true` to regenerate.

    **Cost: 1 credit**
    """
    symbol = symbol.upper().strip()

    try:
        from src.services.company_description_service import (
            CompanyDescriptionService,
        )

        service = CompanyDescriptionService(db)
        result = await service.get_description(
            ticker=symbol,
            user_id=current_user.id,
            force_refresh=force_refresh,
        )
        return result

    except Exception:
        logger.exception(f"Company description error for {symbol}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Company description service temporarily unavailable",
        )
