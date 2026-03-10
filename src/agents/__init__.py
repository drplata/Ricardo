"""
Robo-Advisor Agents Module

Multi-agent system for investment analysis and portfolio management.

Core Agents:
- Director: Orchestrates the analysis workflow
- Asset Finder: Identifies investment opportunities
- Fundamental Analyst: Analyzes company financials
- Technical Analyst: Analyzes price patterns and indicators
- Sentiment Scout: Analyzes market sentiment
- Risk Manager: Evaluates and manages portfolio risk

Strategy Agents:
- Strategy Selector: Matches investors to strategies
- Strategy Creator: Generates new investment strategies
"""

from .asset_finder import AssetFinder
from .director import Director
from .earnings_monitor import (
    EarningsEvent,
    EarningsMonitorAgent,
    start_earnings_monitor_background,
)
from .fundamental_analyst import FundamentalAnalyst
from .risk_manager import RiskManager
from .strategy_creator import (
    FactorDefinition,
    StrategyCreatorEngine,
    StrategyHypothesis,
    create_anomaly_strategy,
    create_multi_factor_strategy,
    create_regime_strategy,
    generate_strategy_ideas,
    list_available_factors,
    list_market_anomalies,
    suggest_strategy_improvements,
)

# Strategy Agents
from .strategy_selector import (
    StrategyMatch,
    StrategySelectionEngine,
    UserProfile,
    analyze_user_profile,
    get_user_profile_questions,
    search_strategies_by_criteria,
)

__all__ = [
    # Core Agents
    "Director",
    "AssetFinder",
    "FundamentalAnalyst",
    "RiskManager",
    # Strategy Selection
    "StrategySelectionEngine",
    "UserProfile",
    "StrategyMatch",
    "get_user_profile_questions",
    "analyze_user_profile",
    "search_strategies_by_criteria",
    # Strategy Creation
    "StrategyCreatorEngine",
    "StrategyHypothesis",
    "FactorDefinition",
    "list_available_factors",
    "list_market_anomalies",
    "create_multi_factor_strategy",
    "create_anomaly_strategy",
    "create_regime_strategy",
    "suggest_strategy_improvements",
    "generate_strategy_ideas",
    # Earnings Monitor
    "EarningsMonitorAgent",
    "EarningsEvent",
    "start_earnings_monitor_background",
]
