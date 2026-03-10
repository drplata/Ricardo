"""
Model Bridge - Connects Agents to Enhanced Valuation Models

This module provides a clean interface for agents to use the new
Damodaran-based valuation framework while maintaining backward compatibility.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

# Import the new unified valuation module
from src.models.valuation import (
    ValuationEngine,
)

logger = logging.getLogger(__name__)


@dataclass
class EnhancedFundamentalAnalysis:
    """
    Enhanced analysis result using Damodaran methodology.

    Includes valuation from multiple academically-grounded models
    with proper cost of capital and growth estimation.
    """

    ticker: str
    current_price: float
    composite_value: float

    # Individual model values
    dcf_value: float | None = None
    ddm_value: float | None = None
    comparable_value: float | None = None
    residual_income_value: float | None = None

    # Key inputs used
    wacc: float | None = None
    cost_of_equity: float | None = None
    growth_rate: float | None = None
    terminal_growth: float | None = None

    # Ratios
    ratios: dict[str, float] = field(default_factory=dict)

    # Analysis
    confidence: float = 0.0
    undervalued: bool = False
    upside_potential: float = 0.0
    margin_of_safety: float = 0.0
    verdict: str = "HOLD"

    # Quality metrics
    data_quality_score: float = 0.0
    model_agreement: float = 0.0

    # Detailed breakdown
    breakdown: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "ticker": self.ticker,
            "current_price": round(self.current_price, 2),
            "composite_value": round(self.composite_value, 2),
            "dcf_value": round(self.dcf_value, 2) if self.dcf_value else None,
            "ddm_value": round(self.ddm_value, 2) if self.ddm_value else None,
            "comparable_value": round(self.comparable_value, 2) if self.comparable_value else None,
            "residual_income_value": round(self.residual_income_value, 2)
            if self.residual_income_value
            else None,
            "wacc": round(self.wacc, 4) if self.wacc else None,
            "cost_of_equity": round(self.cost_of_equity, 4) if self.cost_of_equity else None,
            "growth_rate": round(self.growth_rate, 4) if self.growth_rate else None,
            "terminal_growth": round(self.terminal_growth, 4) if self.terminal_growth else None,
            "ratios": {
                k: round(v, 4) if isinstance(v, float) else v for k, v in self.ratios.items()
            },
            "confidence": round(self.confidence, 2),
            "undervalued": self.undervalued,
            "upside_potential": round(self.upside_potential, 4),
            "margin_of_safety": round(self.margin_of_safety, 4),
            "verdict": self.verdict,
            "data_quality_score": round(self.data_quality_score, 2),
            "model_agreement": round(self.model_agreement, 2),
            "breakdown": self.breakdown,
            "warnings": self.warnings,
            "errors": self.errors,
        }


class EnhancedFundamentalAnalyst:
    """
    Enhanced Fundamental Analyst using Damodaran methodology.

    Key improvements over basic version:
    - Proper WACC calculation with synthetic ratings
    - Fundamental growth rates (g = reinvestment × ROIC)
    - Multi-stage DCF with explicit high-growth and fade periods
    - Lifecycle-appropriate model selection
    - Academic-quality comparable analysis
    """

    def __init__(self, include_monte_carlo: bool = False):
        """
        Initialize Enhanced Fundamental Analyst.

        Args:
            include_monte_carlo: Whether to include Monte Carlo simulation
        """
        self.engine = ValuationEngine()
        self.include_monte_carlo = include_monte_carlo

    def analyze(self, ticker: str, peers: list[str] | None = None) -> EnhancedFundamentalAnalysis:
        """
        Perform comprehensive fundamental analysis.

        Uses academically-grounded valuation models:
        - DCF with proper WACC and fundamental growth
        - DDM with lifecycle-appropriate variant
        - Comparable analysis with regression adjustment
        - Residual Income with ROE fade

        Args:
            ticker: Stock ticker symbol
            peers: Optional list of peer tickers for comparables

        Returns:
            EnhancedFundamentalAnalysis with comprehensive results
        """
        errors = []
        warnings = []

        try:
            # Run the valuation engine
            result = self.engine.value(ticker)

            # Extract current price from result
            current_price = result.current_price

            # Build analysis result
            analysis = EnhancedFundamentalAnalysis(
                ticker=ticker,
                current_price=current_price,
                composite_value=result.composite_value,
                dcf_value=result.dcf_value,
                ddm_value=result.ddm_value,
                comparable_value=result.comparable_value,
                residual_income_value=result.residual_income_value,
                confidence=result.confidence,
                errors=errors,
            )

            # Calculate upside and verdict
            if current_price and current_price > 0:
                analysis.upside_potential = result.upside_potential
                analysis.undervalued = result.composite_value > current_price
                analysis.margin_of_safety = max(0, analysis.upside_potential)
                analysis.verdict = result.recommendation or self._determine_verdict(
                    analysis.upside_potential, analysis.confidence
                )

            # Calculate model agreement
            values = [
                v
                for v in [
                    analysis.dcf_value,
                    analysis.ddm_value,
                    analysis.comparable_value,
                    analysis.residual_income_value,
                ]
                if v is not None and v > 0
            ]
            if len(values) >= 2:
                import numpy as np

                cv = np.std(values) / np.mean(values)  # Coefficient of variation
                analysis.model_agreement = max(0, 1 - cv)  # Higher = better agreement

            # Add breakdown
            analysis.breakdown = {
                "weights": result.weights_used,
            }

            analysis.warnings = warnings

            return analysis

        except Exception as e:
            logger.error(f"Enhanced analysis failed for {ticker}: {e}")
            return EnhancedFundamentalAnalysis(
                ticker=ticker,
                current_price=0.0,
                composite_value=0.0,
                confidence=0.0,
                verdict="ERROR",
                errors=[str(e)],
            )

    def _determine_verdict(self, upside: float, confidence: float) -> str:
        """
        Determine investment verdict based on upside and confidence.

        Uses Benjamin Graham's margin of safety concept:
        - Strong Buy: >30% upside with high confidence
        - Buy: >15% upside with moderate confidence
        - Hold: -15% to +15% or low confidence
        - Sell: <-15% downside
        - Strong Sell: <-30% downside
        """
        if confidence < 0.3:
            return "LOW_CONFIDENCE"

        if upside > 0.30 and confidence > 0.6:
            return "STRONG_BUY"
        elif upside > 0.15 and confidence > 0.4:
            return "BUY"
        elif upside > -0.15:
            return "HOLD"
        elif upside > -0.30:
            return "SELL"
        else:
            return "STRONG_SELL"

    def get_valuation_summary(self, ticker: str, peers: list[str] | None = None) -> str:
        """
        Get a formatted text summary of the valuation.

        Useful for display in UI or reports.
        """
        analysis = self.analyze(ticker, peers)

        lines = [
            f"=== Valuation Summary: {ticker} ===",
            "",
            f"Current Price: ${analysis.current_price:,.2f}",
            f"Intrinsic Value: ${analysis.composite_value:,.2f}",
            f"Upside Potential: {analysis.upside_potential:+.1%}",
            f"Verdict: {analysis.verdict}",
            f"Confidence: {analysis.confidence:.0%}",
            "",
            "--- Individual Models ---",
        ]

        if analysis.dcf_value:
            lines.append(f"DCF Model: ${analysis.dcf_value:,.2f}")
        if analysis.ddm_value:
            lines.append(f"DDM Model: ${analysis.ddm_value:,.2f}")
        if analysis.comparable_value:
            lines.append(f"Comparable Analysis: ${analysis.comparable_value:,.2f}")
        if analysis.residual_income_value:
            lines.append(f"Residual Income: ${analysis.residual_income_value:,.2f}")

        lines.extend(
            [
                "",
                "--- Key Inputs ---",
                f"WACC: {analysis.wacc:.1%}" if analysis.wacc else "WACC: N/A",
                f"Cost of Equity: {analysis.cost_of_equity:.1%}"
                if analysis.cost_of_equity
                else "Cost of Equity: N/A",
                f"Growth Rate: {analysis.growth_rate:.1%}"
                if analysis.growth_rate
                else "Growth Rate: N/A",
            ]
        )

        if analysis.warnings:
            lines.extend(["", "--- Warnings ---"])
            lines.extend([f"⚠ {w}" for w in analysis.warnings[:5]])

        return "\n".join(lines)


# Convenience functions for backward compatibility
def analyze_stock(ticker: str, peers: list[str] | None = None) -> EnhancedFundamentalAnalysis:
    """
    Analyze a stock using enhanced Damodaran methodology.

    This is a convenience function for quick analysis.
    """
    analyst = EnhancedFundamentalAnalyst()
    return analyst.analyze(ticker, peers)


def get_intrinsic_value(ticker: str) -> float | None:
    """
    Get the intrinsic value of a stock.

    Returns composite value from multiple models.
    """
    try:
        engine = ValuationEngine()
        result = engine.value(ticker)
        return result.composite_value
    except Exception:
        return None


def compare_to_peers(ticker: str, peers: list[str]) -> dict[str, Any]:
    """
    Compare a stock to its peers.

    Returns valuation metrics for ticker and peers.
    """
    engine = ValuationEngine()

    results = {"target": None, "peers": {}}

    # Value target
    try:
        target_result = engine.value(ticker)
        results["target"] = {
            "ticker": ticker,
            "composite_value": target_result.composite_value,
            "confidence": target_result.confidence,
        }
    except Exception as e:
        results["target"] = {"error": str(e)}

    # Value peers
    for peer in peers:
        try:
            peer_result = engine.value(peer)
            results["peers"][peer] = {
                "composite_value": peer_result.composite_value,
                "confidence": peer_result.confidence,
            }
        except Exception as e:
            results["peers"][peer] = {"error": str(e)}

    return results
