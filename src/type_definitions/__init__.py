# type_definitions/__init__.py — barrel file for shared Python types
#
# Usage:
#   from src.type_definitions import Agent, Portfolio, FinancialAnalysisResult
#   from src.type_definitions import AnalysisSummary, FinancialRatios

# Agent protocols
from src.type_definitions.agents import (
    Agent,
    AssetFinder,
    FundamentalAnalyst,
    RiskManager,
    SentimentScout,
    TechnicalAnalyst,
)

# Analysis types
from src.type_definitions.analysis import (
    AnalysisSummary,
    DetailedAnalysis,
    FinancialAnalysisResult,
    FinancialRatios,
    ValuationModelResults,
)

# Portfolio types
from src.type_definitions.portfolio import Portfolio

__all__ = [
    # Agents
    "Agent",
    "AssetFinder",
    "FundamentalAnalyst",
    "TechnicalAnalyst",
    "SentimentScout",
    "RiskManager",
    # Analysis
    "FinancialAnalysisResult",
    "AnalysisSummary",
    "ValuationModelResults",
    "FinancialRatios",
    "DetailedAnalysis",
    # Portfolio
    "Portfolio",
]
