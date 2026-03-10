from typing import Any, Protocol


class Agent(Protocol):
    def execute(self, *args: Any, **kwargs: Any) -> Any: ...


class AssetFinder(Agent):
    def find_assets(self, strategy: str) -> list[str]: ...


class FundamentalAnalyst(Agent):
    def analyze(self, ticker: str) -> dict[str, Any]: ...


class TechnicalAnalyst(Agent):
    def analyze_technical(self, ticker: str) -> dict[str, Any]: ...


class SentimentScout(Agent):
    def analyze_sentiment(self, ticker: str) -> float: ...


class RiskManager(Agent):
    def assess_risk(self, portfolio: list[str]) -> dict[str, Any]: ...
