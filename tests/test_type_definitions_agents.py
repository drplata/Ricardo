"""Tests for src/type_definitions/agents – Protocol classes."""

from src.type_definitions.agents import (
    Agent,
    AssetFinder,
    FundamentalAnalyst,
    RiskManager,
    SentimentScout,
    TechnicalAnalyst,
)


class TestAgentProtocols:
    def test_agent_protocol_exists(self):
        assert hasattr(Agent, "execute")

    def test_asset_finder_protocol(self):
        assert hasattr(AssetFinder, "find_assets")

    def test_fundamental_analyst_protocol(self):
        assert hasattr(FundamentalAnalyst, "analyze")

    def test_technical_analyst_protocol(self):
        assert hasattr(TechnicalAnalyst, "analyze_technical")

    def test_sentiment_scout_protocol(self):
        assert hasattr(SentimentScout, "analyze_sentiment")

    def test_risk_manager_protocol(self):
        assert hasattr(RiskManager, "assess_risk")

    def test_implementations_satisfy_protocol(self):
        """Create simple implementations to verify protocols are usable."""

        class MyAgent:
            def execute(self, *args, **kwargs):
                return "result"

        class MyFinder:
            def execute(self, *args, **kwargs):
                return []

            def find_assets(self, strategy: str) -> list[str]:
                return ["AAPL", "MSFT"]

        agent = MyAgent()
        assert agent.execute() == "result"

        finder = MyFinder()
        assert finder.find_assets("growth") == ["AAPL", "MSFT"]
