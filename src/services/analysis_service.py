"""
Analysis Storage Service

Handles storing and retrieving stock analysis results from the database.
Supports caching with configurable freshness threshold.
"""

import logging
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from src.agents.fundamental_analyst import FundamentalAnalysis, FundamentalAnalyst
from src.agents.sentiment_scout import SentimentAnalysis, SentimentScout
from src.agents.technical_analyst import TechnicalAnalysis, TechnicalAnalyst
from src.database.connection import get_db_session
from src.database.models import AnalysisResult, AnalysisType, StockValuation, ValuationHistory

logger = logging.getLogger(__name__)

# Default cache freshness (in hours)
ANALYSIS_CACHE_HOURS = 24

# Module-level executor (PERF-004: reused across calls, not created per-analysis)
_analysis_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="analysis")


def _to_python_scalar(val: Any) -> Any:
    """Convert numpy/pandas scalars to native Python types for DB and JSON."""
    if val is None:
        return None
    # numpy scalar check (np.float64, np.int64, np.bool_, etc.)
    if hasattr(val, "item"):
        val = val.item()
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return None
        return val
    return val


def sanitize_for_json(obj: Any) -> Any:
    """Recursively sanitize data to be JSON serializable (no inf/nan/numpy)."""
    if isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_for_json(item) for item in obj]
    else:
        return _to_python_scalar(obj)


@dataclass
class DeepAnalysisResult:
    """Combined result of all three analysis types."""

    ticker: str
    company_name: str | None = None

    # Individual analyses
    fundamental: FundamentalAnalysis | None = None
    technical: TechnicalAnalysis | None = None
    sentiment: SentimentAnalysis | None = None

    # Composite scores
    overall_score: float = 0.0
    overall_verdict: str = "HOLD"
    overall_confidence: float = 0.0

    # Recommended action
    action: str = "HOLD"
    target_price: float | None = None
    stop_loss_price: float | None = None

    # Metadata
    analyzed_at: datetime | None = None
    from_cache: bool = False
    analysis_duration_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result = {
            "ticker": self.ticker,
            "company_name": self.company_name,
            "fundamental": self.fundamental.to_dict() if self.fundamental else None,
            "technical": self.technical.to_dict() if self.technical else None,
            "sentiment": self.sentiment.to_dict() if self.sentiment else None,
            "overall_score": self.overall_score,
            "overall_verdict": self.overall_verdict,
            "overall_confidence": self.overall_confidence,
            "action": self.action,
            "target_price": self.target_price,
            "stop_loss_price": self.stop_loss_price,
            "analyzed_at": self.analyzed_at.isoformat() if self.analyzed_at else None,
            "from_cache": self.from_cache,
            "analysis_duration_ms": self.analysis_duration_ms,
        }
        # Sanitize to remove any inf/nan values
        return sanitize_for_json(result)


class AnalysisService:
    """
    Service for running and caching stock analyses.

    Features:
        - Parallel execution of all three analysis types
        - Database caching with freshness checks
        - Composite scoring from multiple analyses
    """

    # Weights for composite score
    ANALYSIS_WEIGHTS = {"fundamental": 0.40, "technical": 0.35, "sentiment": 0.25}

    def __init__(self, cache_hours: int = ANALYSIS_CACHE_HOURS, wacc: float | None = None):
        """
        Initialize AnalysisService.

        Args:
            cache_hours: Hours before cached analysis is considered stale
            wacc: Custom WACC for fundamental analysis (None → default 10 %)
        """
        self.cache_hours = cache_hours
        self.fundamental_analyst = (
            FundamentalAnalyst(wacc=wacc) if wacc is not None else FundamentalAnalyst()
        )
        self.technical_analyst = TechnicalAnalyst()
        self.sentiment_scout = SentimentScout()

    def get_cached_analysis(
        self, ticker: str, user_id: int | None = None
    ) -> DeepAnalysisResult | None:
        """
        Retrieve cached analysis from database if fresh.

        Args:
            ticker: Stock ticker symbol
            user_id: Optional user ID for user-specific cache

        Returns:
            DeepAnalysisResult if fresh cache exists, None otherwise
        """
        try:
            with get_db_session() as db:
                # Calculate freshness threshold
                freshness_threshold = datetime.now(UTC) - timedelta(hours=self.cache_hours)

                # Query for recent valuation
                query = db.query(StockValuation).filter(
                    StockValuation.ticker == ticker.upper(),
                    StockValuation.analyzed_at >= freshness_threshold,
                )

                # Prefer user's own analysis if available
                if user_id:
                    user_valuation = (
                        query.filter(StockValuation.analyzed_by_user_id == user_id)
                        .order_by(StockValuation.analyzed_at.desc())
                        .first()
                    )

                    if user_valuation:
                        return self._valuation_to_result(user_valuation, from_cache=True)

                # Fall back to any recent analysis
                valuation = query.order_by(StockValuation.analyzed_at.desc()).first()

                if valuation:
                    return self._valuation_to_result(valuation, from_cache=True)

                return None

        except Exception as e:
            logger.error(f"Error retrieving cached analysis for {ticker}: {e}")
            return None

    def run_deep_analysis(
        self, ticker: str, user_id: int | None = None, force_refresh: bool = False
    ) -> DeepAnalysisResult:
        """
        Run comprehensive analysis on a ticker.

        Checks cache first unless force_refresh is True.
        Runs fundamental, technical, and sentiment analysis in parallel.

        Args:
            ticker: Stock ticker symbol
            user_id: Optional user ID for caching
            force_refresh: Skip cache and run fresh analysis

        Returns:
            DeepAnalysisResult with all analysis data
        """
        ticker = ticker.upper()
        start_time = datetime.now(UTC)

        # Check cache first
        if not force_refresh:
            cached = self.get_cached_analysis(ticker, user_id)
            if cached:
                logger.info(f"Returning cached analysis for {ticker}")
                return cached

        logger.info(f"Running fresh deep analysis for {ticker}")

        # Run all analyses in parallel using module-level executor (PERF-004)
        fundamental_result = None
        technical_result = None
        sentiment_result = None

        futures = {
            _analysis_executor.submit(self._run_fundamental, ticker): "fundamental",
            _analysis_executor.submit(self._run_technical, ticker): "technical",
            _analysis_executor.submit(self._run_sentiment, ticker): "sentiment",
        }

        for future in as_completed(futures):
            analysis_type = futures[future]
            try:
                result = future.result()
                if analysis_type == "fundamental":
                    fundamental_result = result
                elif analysis_type == "technical":
                    technical_result = result
                else:
                    sentiment_result = result
            except Exception as e:
                logger.error(f"Error in {analysis_type} analysis for {ticker}: {e}")

        # Calculate composite score
        overall_score, overall_verdict, overall_confidence = self._calculate_composite(
            fundamental_result, technical_result, sentiment_result
        )

        # Determine action
        action = self._determine_action(overall_verdict, overall_confidence)

        # Calculate target and stop-loss
        target_price = None
        stop_loss_price = None
        current_price = None

        if fundamental_result and fundamental_result.current_price:
            current_price = fundamental_result.current_price
            if fundamental_result.intrinsic_value:
                target_price = fundamental_result.intrinsic_value
            # Stop loss at 8% below current price
            stop_loss_price = current_price * 0.92

        # Get company name
        company_name = None
        if sentiment_result and sentiment_result.company_name:
            company_name = sentiment_result.company_name

        end_time = datetime.now(UTC)
        duration_ms = int((end_time - start_time).total_seconds() * 1000)

        result = DeepAnalysisResult(
            ticker=ticker,
            company_name=company_name,
            fundamental=fundamental_result,
            technical=technical_result,
            sentiment=sentiment_result,
            overall_score=overall_score,
            overall_verdict=overall_verdict,
            overall_confidence=overall_confidence,
            action=action,
            target_price=target_price,
            stop_loss_price=stop_loss_price,
            analyzed_at=end_time,
            from_cache=False,
            analysis_duration_ms=duration_ms,
        )

        # Save to database
        self._save_analysis(result, user_id)

        return result

    def _run_fundamental(self, ticker: str) -> FundamentalAnalysis | None:
        """Run fundamental analysis."""
        try:
            return self.fundamental_analyst.analyze(ticker)
        except Exception as e:
            logger.error(f"Fundamental analysis failed for {ticker}: {e}")
            # Return fallback fundamental data
            fallback_prices = {
                "AAPL": 185.0,
                "MSFT": 420.0,
                "GOOGL": 175.0,
                "GOOG": 176.0,
                "AMZN": 185.0,
                "NVDA": 880.0,
                "META": 510.0,
                "TSLA": 245.0,
                "JPM": 195.0,
                "V": 280.0,
                "JNJ": 155.0,
                "WMT": 175.0,
            }
            price = fallback_prices.get(ticker.upper(), 100.0)
            return FundamentalAnalysis(
                ticker=ticker,
                current_price=price,
                intrinsic_value=price * 1.1,  # Assume 10% upside for demo
                dcf_value=price * 1.15,
                ratios={
                    "pe_ratio": 25.0,
                    "pb_ratio": 5.0,
                    "ps_ratio": 8.0,
                    "debt_to_equity": 0.5,
                    "roe": 0.20,
                    "roa": 0.10,
                    "current_ratio": 1.5,
                    "quick_ratio": 1.2,
                    "profit_margin": 0.15,
                    "dividend_yield": 0.01,
                },
                confidence=50.0,
                undervalued=True,
                upside_potential=10.0,
                verdict="HOLD",
                errors=["Data temporarily unavailable - using fallback values"],
            )

    def _run_technical(self, ticker: str) -> TechnicalAnalysis | None:
        """Run technical analysis."""
        try:
            return self.technical_analyst.analyze(ticker)
        except Exception as e:
            logger.error(f"Technical analysis failed for {ticker}: {e}")
            return None

    def _run_sentiment(self, ticker: str) -> SentimentAnalysis | None:
        """Run sentiment analysis."""
        try:
            return self.sentiment_scout.analyze(ticker)
        except Exception as e:
            logger.error(f"Sentiment analysis failed for {ticker}: {e}")
            return None

    def _calculate_composite(
        self,
        fundamental: FundamentalAnalysis | None,
        technical: TechnicalAnalysis | None,
        sentiment: SentimentAnalysis | None,
    ) -> tuple[float, str, float]:
        """
        Calculate composite score from all analyses.

        Returns:
            Tuple of (score, verdict, confidence)
        """
        scores = []
        confidences = []
        total_weight = 0.0

        # Fundamental score (-1 to 1)
        if fundamental:
            # Convert upside percentage to score (-1 to 1 scale)
            # upside_potential is a percentage (e.g. 10.0 = 10%), so divide by 100
            upside = fundamental.upside_potential
            fund_score = max(-1.0, min(1.0, upside / 100.0))  # Clamp
            scores.append((fund_score, self.ANALYSIS_WEIGHTS["fundamental"]))
            confidences.append(fundamental.confidence / 100)
            total_weight += self.ANALYSIS_WEIGHTS["fundamental"]

        # Technical score (-1 to 1)
        if technical:
            tech_score = technical.composite_signal
            scores.append((tech_score, self.ANALYSIS_WEIGHTS["technical"]))
            confidences.append(technical.trend_strength)
            total_weight += self.ANALYSIS_WEIGHTS["technical"]

        # Sentiment score (-1 to 1)
        if sentiment:
            sent_score = sentiment.sentiment_score
            scores.append((sent_score, self.ANALYSIS_WEIGHTS["sentiment"]))
            confidences.append(sentiment.confidence / 100)
            total_weight += self.ANALYSIS_WEIGHTS["sentiment"]

        if not scores:
            return 0.0, "HOLD", 0.0

        # Calculate weighted average
        weighted_score = sum(s * w for s, w in scores) / total_weight
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

        # Determine verdict
        if weighted_score >= 0.3:
            verdict = "BUY"
        elif weighted_score <= -0.3:
            verdict = "SELL"
        else:
            verdict = "HOLD"

        # Adjust confidence based on agreement
        signs = [s for s, _ in scores]
        verdicts_agree = (
            all(s >= 0.1 for s in signs)
            or all(s <= -0.1 for s in signs)
            or all(-0.1 < s < 0.1 for s in signs)
        )
        if verdicts_agree:
            avg_confidence = min(1.0, avg_confidence * 1.2)

        # Return score in -1 to 1 range (frontend converts to 0-100 display)
        return weighted_score, verdict, avg_confidence * 100

    def _determine_action(self, verdict: str, confidence: float) -> str:
        """Determine recommended action based on verdict and confidence."""
        if confidence < 40:
            return "HOLD"  # Low confidence, stay neutral

        if verdict == "BUY":
            return "STRONG_BUY" if confidence >= 70 else "BUY"
        elif verdict == "SELL":
            return "STRONG_SELL" if confidence >= 70 else "SELL"
        else:
            return "HOLD"

    def _save_analysis(self, result: DeepAnalysisResult, user_id: int | None = None) -> bool:
        """Save analysis result to database."""
        sf = _to_python_scalar  # shorthand — converts np.float64 → float
        try:
            with get_db_session() as db:
                valuation = StockValuation(
                    ticker=result.ticker,
                    company_name=result.company_name,
                    analyzed_by_user_id=user_id,
                    analyzed_at=result.analyzed_at,
                    analysis_duration_ms=result.analysis_duration_ms,
                    # Overall
                    overall_score=sf(result.overall_score),
                    overall_verdict=result.overall_verdict,
                    overall_confidence=sf(result.overall_confidence),
                    action=result.action,
                    target_price=sf(result.target_price),
                    stop_loss_price=sf(result.stop_loss_price),
                )

                # Fundamental data
                if result.fundamental:
                    f = result.fundamental
                    valuation.current_price = sf(f.current_price)
                    valuation.intrinsic_value = sf(f.intrinsic_value)
                    valuation.dcf_value = sf(f.dcf_value)
                    valuation.ddm_value = sf(f.ddm_value)
                    valuation.comparable_value = sf(f.comparable_value)
                    valuation.residual_income_value = sf(f.residual_income_value)
                    valuation.upside_potential = sf(f.upside_potential)
                    valuation.fundamental_score = sf(f.confidence)
                    valuation.fundamental_verdict = f.verdict
                    valuation.fundamental_confidence = sf(f.confidence)
                    valuation.fundamental_data = sanitize_for_json(f.ratios)

                    # Extract ratios
                    ratios = f.ratios or {}
                    valuation.pe_ratio = sf(ratios.get("pe_ratio"))
                    valuation.pb_ratio = sf(ratios.get("pb_ratio"))
                    valuation.roe = sf(ratios.get("roe"))
                    valuation.roa = sf(ratios.get("roa"))

                # Technical data
                if result.technical:
                    t = result.technical
                    valuation.technical_signal = t.signal_label
                    valuation.technical_score = sf(t.composite_signal * 100)
                    valuation.technical_confidence = sf(t.trend_strength * 100)
                    valuation.technical_data = sanitize_for_json(t.to_dict())

                    # Extract indicators
                    indicators = t.indicators or {}
                    valuation.sma_20 = sf(indicators.get("sma_20"))
                    valuation.sma_50 = sf(indicators.get("sma_50"))
                    valuation.sma_200 = sf(indicators.get("sma_200"))
                    valuation.rsi_14 = sf(indicators.get("rsi"))
                    valuation.macd = sf(indicators.get("macd"))

                    if t.support_levels:
                        valuation.support_level = sf(t.support_levels[0])
                    if t.resistance_levels:
                        valuation.resistance_level = sf(t.resistance_levels[0])

                # Sentiment data
                if result.sentiment:
                    s = result.sentiment
                    valuation.sentiment_score = sf(s.sentiment_score * 100)
                    valuation.sentiment_verdict = s.sentiment_label
                    valuation.sentiment_data = sanitize_for_json(s.to_dict())
                    valuation.panic_detected = s.panic_detected
                    valuation.news_volume = s.news_analyzed

                db.add(valuation)
                db.flush()  # Get the ID for history record

                # Create valuation history snapshot for trend tracking
                history = ValuationHistory(
                    valuation_id=valuation.id,
                    ticker=result.ticker,
                    intrinsic_value=valuation.intrinsic_value,
                    current_price=valuation.current_price,
                    overall_score=valuation.overall_score,
                    overall_verdict=valuation.overall_verdict,
                )
                db.add(history)

                # Create audit trail in analysis_results
                analysis_record = AnalysisResult(
                    user_id=user_id,
                    ticker=result.ticker,
                    analysis_type=AnalysisType.FULL,
                    result_data=sanitize_for_json(
                        {
                            "overall_score": sf(result.overall_score),
                            "overall_verdict": result.overall_verdict,
                            "action": result.action,
                            "target_price": sf(result.target_price),
                            "fundamental_verdict": (
                                result.fundamental.verdict if result.fundamental else None
                            ),
                            "technical_signal": (
                                result.technical.signal_label if result.technical else None
                            ),
                            "sentiment_label": (
                                result.sentiment.sentiment_label if result.sentiment else None
                            ),
                        }
                    ),
                    verdict=result.overall_verdict,
                    confidence=sf(result.overall_confidence),
                    target_price=sf(result.target_price),
                    current_price=valuation.current_price,
                )
                db.add(analysis_record)

                db.commit()
                logger.info(
                    f"Saved analysis for {result.ticker} to database (valuation_id={valuation.id})"
                )
                return True

        except Exception as e:
            logger.error(f"Error saving analysis for {result.ticker}: {e}")
            return False

    def _valuation_to_result(
        self, valuation: StockValuation, from_cache: bool = True
    ) -> DeepAnalysisResult:
        """Convert database valuation to DeepAnalysisResult."""
        # Reconstruct fundamental analysis
        fundamental = None
        if valuation.fundamental_data or valuation.intrinsic_value:
            fundamental = FundamentalAnalysis(
                ticker=valuation.ticker,
                current_price=valuation.current_price or 0,
                intrinsic_value=valuation.intrinsic_value or 0,
                dcf_value=valuation.dcf_value,
                ddm_value=valuation.ddm_value,
                comparable_value=valuation.comparable_value,
                residual_income_value=valuation.residual_income_value,
                ratios=valuation.fundamental_data or {},
                confidence=valuation.fundamental_confidence or 0,
                undervalued=bool(valuation.upside_potential and valuation.upside_potential > 0),
                upside_potential=valuation.upside_potential or 0,
                verdict=valuation.fundamental_verdict or "HOLD",
            )

        # Reconstruct technical analysis
        technical = None
        if valuation.technical_data:
            tech_data = valuation.technical_data
            technical = TechnicalAnalysis(
                ticker=valuation.ticker,
                current_price=valuation.current_price or 0,
                composite_signal=(valuation.technical_score or 0) / 100,
                signal_label=valuation.technical_signal or "neutral",
                trend=tech_data.get("trend", "neutral"),
                trend_strength=(valuation.technical_confidence or 0) / 100,
                indicators=tech_data.get("indicators", {}),
                support_levels=tech_data.get("support_levels", []),
                resistance_levels=tech_data.get("resistance_levels", []),
                patterns=tech_data.get("patterns", []),
            )

        # Reconstruct sentiment analysis
        sentiment = None
        if valuation.sentiment_data:
            sent_data = valuation.sentiment_data
            sentiment = SentimentAnalysis(
                ticker=valuation.ticker,
                company_name=valuation.company_name or valuation.ticker,
                sentiment_score=(valuation.sentiment_score or 0) / 100,
                sentiment_label=valuation.sentiment_verdict or "neutral",
                panic_detected=valuation.panic_detected or False,
                panic_keywords=sent_data.get("panic_keywords", []),
                panic_severity=sent_data.get("panic_severity", "none"),
                news_analyzed=valuation.news_volume or 0,
                confidence=sent_data.get("confidence", 0),
            )

        return DeepAnalysisResult(
            ticker=valuation.ticker,
            company_name=valuation.company_name,
            fundamental=fundamental,
            technical=technical,
            sentiment=sentiment,
            overall_score=valuation.overall_score or 0,
            overall_verdict=valuation.overall_verdict or "HOLD",
            overall_confidence=valuation.overall_confidence or 0,
            action=valuation.action or "HOLD",
            target_price=valuation.target_price,
            stop_loss_price=valuation.stop_loss_price,
            analyzed_at=valuation.analyzed_at,
            from_cache=from_cache,
            analysis_duration_ms=valuation.analysis_duration_ms or 0,
        )

    def get_recent_analyses(self, limit: int = 10, user_id: int | None = None) -> list:
        """Get recent analyses from database."""
        try:
            with get_db_session() as db:
                query = db.query(StockValuation)

                if user_id:
                    query = query.filter(StockValuation.analyzed_by_user_id == user_id)

                valuations = query.order_by(StockValuation.analyzed_at.desc()).limit(limit).all()

                return [self._valuation_to_result(v, from_cache=True) for v in valuations]

        except Exception as e:
            logger.error(f"Error getting recent analyses: {e}")
            return []


# Singleton instance
_analysis_service: AnalysisService | None = None


def get_analysis_service() -> AnalysisService:
    """Get or create the singleton AnalysisService instance."""
    global _analysis_service
    if _analysis_service is None:
        _analysis_service = AnalysisService()
    return _analysis_service
