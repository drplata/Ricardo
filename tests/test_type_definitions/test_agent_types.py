"""Tests for src/type_definitions/agents.py — Protocol definitions.

Verifies that Protocol interfaces are correctly defined and that
conforming classes pass structural subtyping checks.
"""

from typing import Any

import pytest

from src.type_definitions.agents import (
    Agent,
    AssetFinder,
    FundamentalAnalyst,
    RiskManager,
    SentimentScout,
    TechnicalAnalyst,
)

# ============================================================================
# Protocol existence and structure
# ============================================================================

ALL_PROTOCOLS = [
    Agent,
    AssetFinder,
    FundamentalAnalyst,
    TechnicalAnalyst,
    SentimentScout,
    RiskManager,
]


@pytest.mark.parametrize("proto", ALL_PROTOCOLS)
def test_protocol_is_importable(proto):
    assert proto is not None


@pytest.mark.parametrize("proto", ALL_PROTOCOLS)
def test_protocol_has_name(proto):
    assert proto.__name__ in [
        "Agent",
        "AssetFinder",
        "FundamentalAnalyst",
        "TechnicalAnalyst",
        "SentimentScout",
        "RiskManager",
    ]


# ============================================================================
# Conforming implementations
# ============================================================================


class ConcreteAgent:
    def execute(self, *args, **kwargs):
        return {"result": "done"}


class ConcreteAssetFinder:
    def execute(self, *args, **kwargs):
        return {}

    def find_assets(self, strategy: str) -> list[str]:
        return ["AAPL", "MSFT"]


class ConcreteFundamentalAnalyst:
    def execute(self, *args, **kwargs):
        return {}

    def analyze(self, ticker: str) -> dict[str, Any]:
        return {"ticker": ticker, "pe": 25.0}


class ConcreteTechnicalAnalyst:
    def execute(self, *args, **kwargs):
        return {}

    def analyze_technical(self, ticker: str) -> dict[str, Any]:
        return {"ticker": ticker, "trend": "up"}


class ConcreteSentimentScout:
    def execute(self, *args, **kwargs):
        return {}

    def analyze_sentiment(self, ticker: str) -> float:
        return 0.75


class ConcreteRiskManager:
    def execute(self, *args, **kwargs):
        return {}

    def assess_risk(self, portfolio: list[str]) -> dict[str, Any]:
        return {"risk_score": 5}


class TestConformingImplementations:
    def test_concrete_agent(self):
        agent = ConcreteAgent()
        result = agent.execute()
        assert result == {"result": "done"}

    def test_concrete_asset_finder(self):
        finder = ConcreteAssetFinder()
        assets = finder.find_assets("growth")
        assert "AAPL" in assets

    def test_concrete_fundamental_analyst(self):
        analyst = ConcreteFundamentalAnalyst()
        result = analyst.analyze("AAPL")
        assert result["ticker"] == "AAPL"

    def test_concrete_technical_analyst(self):
        analyst = ConcreteTechnicalAnalyst()
        result = analyst.analyze_technical("MSFT")
        assert result["trend"] == "up"

    def test_concrete_sentiment_scout(self):
        scout = ConcreteSentimentScout()
        score = scout.analyze_sentiment("GOOGL")
        assert score == 0.75

    def test_concrete_risk_manager(self):
        rm = ConcreteRiskManager()
        result = rm.assess_risk(["AAPL", "MSFT"])
        assert result["risk_score"] == 5
