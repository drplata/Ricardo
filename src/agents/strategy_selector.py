"""
Strategy Selection Engine

Intelligent agent that matches user profiles to optimal investment strategies
based on risk tolerance, goals, constraints, and market conditions.
"""

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np
from smolagents import ApiModel, CodeAgent, tool

from src.config.settings import config
from src.database.strategy_models import (
    InvestmentStrategy,
    MarketCondition,
    RiskLevel,
    StrategyCategory,
    TimeHorizon,
)
from src.utils.logger import get_logger

logger = get_logger(__name__)


class InvestmentGoal(StrEnum):
    """User investment goals."""

    GROWTH = "growth"
    INCOME = "income"
    PRESERVATION = "preservation"
    BALANCED = "balanced"
    AGGRESSIVE_GROWTH = "aggressive_growth"
    RETIREMENT = "retirement"
    EDUCATION = "education"
    SPECULATION = "speculation"


@dataclass
class UserProfile:
    """User investment profile for strategy matching."""

    # Core attributes
    risk_tolerance: int  # 1-10 scale
    investment_goal: InvestmentGoal
    time_horizon_years: int

    # Financial situation
    available_capital: float
    annual_income: float = 0
    net_worth: float = 0

    # Preferences
    preferred_categories: list[StrategyCategory] = field(default_factory=list)
    excluded_categories: list[StrategyCategory] = field(default_factory=list)
    tax_sensitivity: str = "medium"  # low, medium, high
    esg_preference: bool = False

    # Constraints
    max_drawdown_tolerance: float = 0.30  # 30% max acceptable drawdown
    min_expected_return: float = 0.05  # 5% minimum expected return
    max_complexity: str = "high"  # low, medium, high, very_high
    requires_income: bool = False

    # Experience
    investment_experience: str = "intermediate"  # beginner, intermediate, advanced
    active_management_ok: bool = True


@dataclass
class StrategyMatch:
    """Result of strategy matching with scoring details."""

    strategy_id: int
    strategy_name: str
    category: str
    risk_level: str
    overall_score: float
    component_scores: dict[str, float]
    match_reasons: list[str]
    warnings: list[str]
    expected_return: float | None
    expected_volatility: float | None
    expected_sharpe: float | None


class StrategySelectionEngine:
    """
    Intelligent strategy selection engine that matches user profiles
    to optimal investment strategies.

    Uses multi-factor scoring algorithm considering:
    - Risk alignment
    - Goal compatibility
    - Time horizon match
    - Constraint satisfaction
    - Historical performance
    - Current market conditions
    """

    # Scoring weights
    WEIGHTS = {
        "risk_alignment": 0.22,
        "goal_alignment": 0.18,
        "time_horizon": 0.13,
        "performance": 0.13,
        "complexity": 0.09,
        "constraints": 0.10,
        "market_condition": 0.15,
    }

    def __init__(
        self,
        db_session=None,
        current_market_condition: MarketCondition = None,
        macro_service: object | None = None,
    ):
        """
        Initialize selection engine.

        Args:
            db_session: SQLAlchemy database session
            current_market_condition: Current market regime
            macro_service: Optional MacroDataService for live market
                condition detection (VIX, yield curve, etc.).
        """
        self.db = db_session
        self._macro = macro_service
        self.current_market = current_market_condition or self._detect_market_condition()

    def _detect_market_condition(self) -> MarketCondition:
        """Detect current market condition from macro signals.

        Uses a simple priority-based classifier:

        1. **VIX > 30** → HIGH_VOLATILITY  (fear is dominant)
        2. **VIX < 14** → LOW_VOLATILITY   (complacency)
        3. **Yield curve inverted** (10Y-2Y < 0) → BEAR  (recession signal)
        4. **Recession probability > 50 %** → BEAR
        5. **Else** → ALL_CONDITIONS (no strong signal)

        Falls back to ``ALL_CONDITIONS`` when no macro_service is
        available (backwards compatible).
        """
        if self._macro is None:
            return MarketCondition.ALL_CONDITIONS

        try:
            snapshot = self._macro.get_macro_snapshot()  # type: ignore[union-attr]
        except Exception as exc:
            logger.debug("Market condition detection skipped: %s", exc)
            return MarketCondition.ALL_CONDITIONS

        vix = snapshot.get("vix")
        yield_spread = snapshot.get("yield_spread")
        recession_prob = snapshot.get("recession_probability")

        # Priority 1: extreme VIX levels
        if isinstance(vix, int | float):
            if vix > 30:
                logger.info("Market condition: HIGH_VOLATILITY (VIX=%.1f)", vix)
                return MarketCondition.HIGH_VOLATILITY
            if vix < 14:
                logger.info("Market condition: LOW_VOLATILITY (VIX=%.1f)", vix)
                return MarketCondition.LOW_VOLATILITY

        # Priority 2: inverted yield curve → bearish
        if isinstance(yield_spread, int | float) and yield_spread < 0:
            logger.info("Market condition: BEAR (yield curve inverted: %.2f%%)", yield_spread)
            return MarketCondition.BEAR

        # Priority 3: high recession probability → bearish (0-100 scale)
        if isinstance(recession_prob, int | float) and recession_prob > 50:
            logger.info("Market condition: BEAR (P(recession)=%.0f%%)", recession_prob)
            return MarketCondition.BEAR

        return MarketCondition.ALL_CONDITIONS

    def _map_risk_tolerance_to_level(self, risk_score: int) -> list[RiskLevel]:
        """Map 1-10 risk tolerance to acceptable risk levels."""
        if risk_score <= 2:
            return [RiskLevel.VERY_LOW, RiskLevel.LOW]
        elif risk_score <= 4:
            return [RiskLevel.LOW, RiskLevel.MODERATE]
        elif risk_score <= 6:
            return [RiskLevel.MODERATE, RiskLevel.HIGH]
        elif risk_score <= 8:
            return [RiskLevel.MODERATE, RiskLevel.HIGH, RiskLevel.VERY_HIGH]
        else:
            return [RiskLevel.HIGH, RiskLevel.VERY_HIGH]

    def _map_goal_to_categories(self, goal: InvestmentGoal) -> list[StrategyCategory]:
        """Map investment goals to preferred strategy categories."""
        goal_category_map = {
            InvestmentGoal.GROWTH: [
                StrategyCategory.GROWTH,
                StrategyCategory.MOMENTUM,
                StrategyCategory.QUALITY,
                StrategyCategory.THEMATIC,
            ],
            InvestmentGoal.AGGRESSIVE_GROWTH: [
                StrategyCategory.GROWTH,
                StrategyCategory.MOMENTUM,
                StrategyCategory.THEMATIC,
                StrategyCategory.SECTOR,
            ],
            InvestmentGoal.INCOME: [
                StrategyCategory.INCOME,
                StrategyCategory.VALUE,
                StrategyCategory.QUALITY,
            ],
            InvestmentGoal.PRESERVATION: [
                StrategyCategory.VOLATILITY,
                StrategyCategory.QUALITY,
                StrategyCategory.MULTI_FACTOR,
            ],
            InvestmentGoal.BALANCED: [
                StrategyCategory.MULTI_FACTOR,
                StrategyCategory.QUALITY,
                StrategyCategory.VALUE,
                StrategyCategory.GROWTH,
            ],
            InvestmentGoal.RETIREMENT: [
                StrategyCategory.INCOME,
                StrategyCategory.MULTI_FACTOR,
                StrategyCategory.QUALITY,
                StrategyCategory.VALUE,
            ],
            InvestmentGoal.EDUCATION: [
                StrategyCategory.GROWTH,
                StrategyCategory.MULTI_FACTOR,
                StrategyCategory.QUALITY,
            ],
            InvestmentGoal.SPECULATION: [
                StrategyCategory.MOMENTUM,
                StrategyCategory.EVENT_DRIVEN,
                StrategyCategory.QUANTITATIVE,
                StrategyCategory.ALTERNATIVE,
            ],
        }
        return goal_category_map.get(goal, [])

    def _map_time_horizon(self, years: int) -> TimeHorizon:
        """Map years to time horizon enum."""
        if years < 1:
            return TimeHorizon.SHORT_TERM
        elif years < 3:
            return TimeHorizon.MEDIUM_TERM
        elif years < 10:
            return TimeHorizon.LONG_TERM
        else:
            return TimeHorizon.MULTI_YEAR

    def _score_risk_alignment(
        self, strategy: InvestmentStrategy, profile: UserProfile
    ) -> tuple[float, list[str]]:
        """
        Score how well strategy risk matches user tolerance.
        Returns score (0-100) and reasons.
        """
        acceptable_risks = self._map_risk_tolerance_to_level(profile.risk_tolerance)
        reasons = []

        if strategy.risk_level in acceptable_risks:
            # Check drawdown compatibility
            if strategy.expected_max_drawdown:
                dd = abs(strategy.expected_max_drawdown)
                if dd <= profile.max_drawdown_tolerance:
                    score = 100
                    reasons.append(f"Risk level ({strategy.risk_level.value}) matches tolerance")
                else:
                    # Penalize for exceeding drawdown tolerance
                    excess = dd - profile.max_drawdown_tolerance
                    penalty = min(50, excess * 200)
                    score = max(50, 100 - penalty)
                    reasons.append(
                        f"Max drawdown ({dd:.0%}) exceeds preference ({profile.max_drawdown_tolerance:.0%})"
                    )
            else:
                score = 90
                reasons.append(f"Risk level ({strategy.risk_level.value}) matches tolerance")
        else:
            # Risk level mismatch
            risk_order = list(RiskLevel)
            strategy_idx = risk_order.index(strategy.risk_level)
            acceptable_idxs = [risk_order.index(r) for r in acceptable_risks]

            # Calculate distance from acceptable range
            min_acceptable = min(acceptable_idxs)
            max_acceptable = max(acceptable_idxs)

            if strategy_idx < min_acceptable:
                distance = min_acceptable - strategy_idx
                score = max(40, 80 - distance * 15)
                reasons.append("Strategy may be too conservative for risk tolerance")
            else:
                distance = strategy_idx - max_acceptable
                score = max(20, 70 - distance * 25)
                reasons.append("Strategy may be too aggressive for risk tolerance")

        return score, reasons

    def _score_goal_alignment(
        self, strategy: InvestmentStrategy, profile: UserProfile
    ) -> tuple[float, list[str]]:
        """Score alignment with user's investment goals."""
        preferred_categories = self._map_goal_to_categories(profile.investment_goal)
        reasons = []

        # User-specified preferences override defaults
        if profile.preferred_categories:
            preferred_categories = list(set(preferred_categories + profile.preferred_categories))

        if strategy.category in preferred_categories:
            score = 100
            reasons.append(
                f"Strategy category ({strategy.category.value}) aligns with {profile.investment_goal.value} goal"
            )
        elif strategy.category in profile.excluded_categories:
            score = 0
            reasons.append(f"Strategy category ({strategy.category.value}) is excluded")
        else:
            score = 60
            reasons.append("Strategy category neutral for goal")

        # Additional goal-specific checks
        if profile.investment_goal == InvestmentGoal.INCOME:
            if profile.requires_income and strategy.category != StrategyCategory.INCOME:
                score = min(score, 50)
                reasons.append("Income requirement not directly satisfied")

        return score, reasons

    def _score_time_horizon(
        self, strategy: InvestmentStrategy, profile: UserProfile
    ) -> tuple[float, list[str]]:
        """Score time horizon compatibility."""
        user_horizon = self._map_time_horizon(profile.time_horizon_years)
        strategy_horizon = strategy.time_horizon
        reasons = []

        horizon_order = list(TimeHorizon)
        user_idx = horizon_order.index(user_horizon)
        strategy_idx = horizon_order.index(strategy_horizon)

        distance = abs(user_idx - strategy_idx)

        if distance == 0:
            score = 100
            reasons.append(f"Time horizon perfectly matches ({strategy_horizon.value})")
        elif distance == 1:
            score = 80
            reasons.append("Time horizon close match")
        elif distance == 2:
            score = 50
            reasons.append(
                f"Time horizon differs - strategy is {strategy_horizon.value}, you need {user_horizon.value}"
            )
        else:
            score = 20
            reasons.append("Significant time horizon mismatch")

        return score, reasons

    def _score_performance(
        self, strategy: InvestmentStrategy, profile: UserProfile
    ) -> tuple[float, list[str]]:
        """Score expected performance metrics."""
        reasons = []
        scores = []

        # Return expectation
        if strategy.expected_annual_return:
            if strategy.expected_annual_return >= profile.min_expected_return:
                return_score = min(
                    100, 70 + (strategy.expected_annual_return - profile.min_expected_return) * 200
                )
                reasons.append(
                    f"Expected return ({strategy.expected_annual_return:.1%}) meets minimum"
                )
            else:
                shortfall = profile.min_expected_return - strategy.expected_annual_return
                return_score = max(0, 70 - shortfall * 500)
                reasons.append(
                    f"Expected return ({strategy.expected_annual_return:.1%}) below minimum ({profile.min_expected_return:.1%})"
                )
            scores.append(return_score)

        # Sharpe ratio
        if strategy.expected_sharpe_ratio:
            if strategy.expected_sharpe_ratio >= 0.6:
                sharpe_score = 100
            elif strategy.expected_sharpe_ratio >= 0.4:
                sharpe_score = 80
            elif strategy.expected_sharpe_ratio >= 0.2:
                sharpe_score = 60
            else:
                sharpe_score = 40
            scores.append(sharpe_score)
            reasons.append(f"Sharpe ratio: {strategy.expected_sharpe_ratio:.2f}")

        if scores:
            return np.mean(scores), reasons
        return 70, ["Performance data limited"]

    def _score_complexity(
        self, strategy: InvestmentStrategy, profile: UserProfile
    ) -> tuple[float, list[str]]:
        """Score strategy complexity vs user capability."""
        reasons = []

        complexity_order = ["low", "medium", "high", "very_high"]
        strategy_complexity = strategy.computation_complexity or "medium"

        if strategy_complexity not in complexity_order:
            strategy_complexity = "medium"

        strategy_idx = complexity_order.index(strategy_complexity)
        max_idx = complexity_order.index(profile.max_complexity)

        if strategy_idx <= max_idx:
            score = 100
        else:
            distance = strategy_idx - max_idx
            score = max(0, 100 - distance * 40)
            reasons.append(f"Strategy complexity ({strategy_complexity}) exceeds preference")

        # Experience check
        if profile.investment_experience == "beginner" and not strategy.suitable_for_beginners:
            score = min(score, 50)
            reasons.append("Strategy may be too complex for beginners")

        # Active management check
        if strategy.requires_active_management and not profile.active_management_ok:
            score = min(score, 40)
            reasons.append("Strategy requires active management")

        if not reasons:
            reasons.append(f"Complexity ({strategy_complexity}) is acceptable")

        return score, reasons

    def _score_constraints(
        self, strategy: InvestmentStrategy, profile: UserProfile
    ) -> tuple[float, list[str]]:
        """Score constraint satisfaction."""
        reasons = []
        score = 100

        # Capital requirement
        if strategy.minimum_capital and profile.available_capital < strategy.minimum_capital:
            shortfall_pct = (
                strategy.minimum_capital - profile.available_capital
            ) / strategy.minimum_capital
            score = min(score, max(0, 100 - shortfall_pct * 100))
            reasons.append(
                f"Capital ${profile.available_capital:,.0f} below minimum ${strategy.minimum_capital:,.0f}"
            )

        # Tax efficiency
        if profile.tax_sensitivity == "high":
            if hasattr(strategy, "tax_efficient") and not strategy.tax_efficient:
                score = min(score, 60)
                reasons.append("Strategy is not tax-efficient")
            if strategy.typical_turnover and strategy.typical_turnover > 1.0:
                score = min(score, 50)
                reasons.append(
                    f"High turnover ({strategy.typical_turnover:.0%}) may create tax burden"
                )

        # ESG preference
        if profile.esg_preference and strategy.category != StrategyCategory.ESG:
            score = min(score, 80)
            reasons.append("Strategy is not ESG-focused")

        if not reasons:
            reasons.append("All constraints satisfied")

        return score, reasons

    def _score_market_condition(
        self, strategy: InvestmentStrategy, profile: UserProfile
    ) -> tuple[float, list[str]]:
        """Score strategy suitability for current market conditions."""
        reasons = []

        if strategy.best_market_condition == self.current_market:
            score = 100
            reasons.append(f"Strategy optimal for current {self.current_market.value} conditions")
        elif strategy.best_market_condition == MarketCondition.ALL_CONDITIONS:
            score = 90
            reasons.append("Strategy performs well in all conditions")
        elif strategy.worst_market_condition == self.current_market:
            score = 30
            reasons.append(
                f"Current {self.current_market.value} conditions unfavorable for strategy"
            )
        else:
            score = 70
            reasons.append("Strategy neutral for current conditions")

        return score, reasons

    def score_strategy(self, strategy: InvestmentStrategy, profile: UserProfile) -> StrategyMatch:
        """
        Calculate comprehensive match score for a strategy.

        Args:
            strategy: Investment strategy to score
            profile: User investment profile

        Returns:
            StrategyMatch with detailed scoring
        """
        component_scores = {}
        all_reasons = []
        warnings = []

        # Score each component
        risk_score, risk_reasons = self._score_risk_alignment(strategy, profile)
        component_scores["risk_alignment"] = risk_score
        all_reasons.extend(risk_reasons)

        goal_score, goal_reasons = self._score_goal_alignment(strategy, profile)
        component_scores["goal_alignment"] = goal_score
        all_reasons.extend(goal_reasons)

        time_score, time_reasons = self._score_time_horizon(strategy, profile)
        component_scores["time_horizon"] = time_score
        all_reasons.extend(time_reasons)

        perf_score, perf_reasons = self._score_performance(strategy, profile)
        component_scores["performance"] = perf_score
        all_reasons.extend(perf_reasons)

        complexity_score, complexity_reasons = self._score_complexity(strategy, profile)
        component_scores["complexity"] = complexity_score
        all_reasons.extend(complexity_reasons)

        constraint_score, constraint_reasons = self._score_constraints(strategy, profile)
        component_scores["constraints"] = constraint_score
        all_reasons.extend(constraint_reasons)

        market_score, market_reasons = self._score_market_condition(strategy, profile)
        component_scores["market_condition"] = market_score
        all_reasons.extend(market_reasons)

        # Calculate weighted overall score
        overall_score = sum(component_scores[k] * self.WEIGHTS[k] for k in self.WEIGHTS)

        # Add warnings for low component scores
        for component, score in component_scores.items():
            if score < 40:
                warnings.append(f"Low {component.replace('_', ' ')} score: {score:.0f}")

        return StrategyMatch(
            strategy_id=strategy.id,
            strategy_name=strategy.name,
            category=strategy.category.value,
            risk_level=strategy.risk_level.value,
            overall_score=overall_score,
            component_scores=component_scores,
            match_reasons=all_reasons,
            warnings=warnings,
            expected_return=strategy.expected_annual_return,
            expected_volatility=strategy.expected_volatility,
            expected_sharpe=strategy.expected_sharpe_ratio,
        )

    def select_strategies(
        self,
        profile: UserProfile,
        strategies: list[InvestmentStrategy],
        top_n: int = 10,
        min_score: float = 50,
    ) -> list[StrategyMatch]:
        """
        Select best matching strategies for user profile.

        Args:
            profile: User investment profile
            strategies: List of strategies to evaluate
            top_n: Number of top strategies to return
            min_score: Minimum score threshold

        Returns:
            List of StrategyMatch sorted by score
        """
        matches = []

        for strategy in strategies:
            if not strategy.is_active:
                continue

            match = self.score_strategy(strategy, profile)

            if match.overall_score >= min_score:
                matches.append(match)

        # Sort by overall score
        matches.sort(key=lambda x: x.overall_score, reverse=True)

        return matches[:top_n]

    def explain_selection(self, match: StrategyMatch) -> str:
        """Generate human-readable explanation of strategy selection."""
        lines = [
            f"## {match.strategy_name}",
            f"**Category:** {match.category.replace('_', ' ').title()}",
            f"**Risk Level:** {match.risk_level.replace('_', ' ').title()}",
            f"**Overall Match Score:** {match.overall_score:.0f}/100",
            "",
            "### Component Scores",
        ]

        for component, score in match.component_scores.items():
            emoji = "✅" if score >= 70 else "⚠️" if score >= 40 else "❌"
            lines.append(f"- {emoji} {component.replace('_', ' ').title()}: {score:.0f}")

        if match.expected_return or match.expected_volatility:
            lines.extend(["", "### Expected Performance"])
            if match.expected_return:
                lines.append(f"- Annual Return: {match.expected_return:.1%}")
            if match.expected_volatility:
                lines.append(f"- Volatility: {match.expected_volatility:.1%}")
            if match.expected_sharpe:
                lines.append(f"- Sharpe Ratio: {match.expected_sharpe:.2f}")

        if match.warnings:
            lines.extend(["", "### ⚠️ Warnings"])
            for warning in match.warnings:
                lines.append(f"- {warning}")

        return "\n".join(lines)


# ============================================================================
# SMOLAGENTS TOOLS FOR STRATEGY SELECTION
# ============================================================================


@tool
def get_user_profile_questions() -> str:
    """
    Get the list of questions to ask users to build their investment profile.
    Returns a structured questionnaire for strategy matching.
    """
    return """
    To recommend the best investment strategies, please answer these questions:

    1. **Risk Tolerance** (1-10, where 1 is very conservative, 10 is very aggressive):
       - How comfortable are you with temporary losses?

    2. **Investment Goal** (choose one):
       - Growth: Maximize long-term capital appreciation
       - Income: Generate regular income from investments
       - Preservation: Protect capital from losses
       - Balanced: Mix of growth and income
       - Aggressive Growth: Maximum growth, accepting high risk
       - Retirement: Building retirement nest egg
       - Speculation: Short-term trading opportunities

    3. **Investment Time Horizon**:
       - How many years until you need to access these funds?

    4. **Available Capital**:
       - How much are you planning to invest?

    5. **Maximum Acceptable Drawdown**:
       - What's the largest temporary loss you could tolerate? (e.g., 20%, 30%, 40%)

    6. **Minimum Expected Return**:
       - What's your target annual return?

    7. **Investment Experience**:
       - Beginner, Intermediate, or Advanced?

    8. **Preferences** (optional):
       - Do you have ESG (Environmental, Social, Governance) requirements?
       - Any strategy categories to exclude?
       - Tax sensitivity (Low, Medium, High)?
    """


@tool
def analyze_user_profile(
    risk_tolerance: int,
    investment_goal: str,
    time_horizon_years: int,
    available_capital: float,
    max_drawdown: float = 0.30,
    min_expected_return: float = 0.05,
    experience: str = "intermediate",
    esg_preference: bool = False,
    tax_sensitivity: str = "medium",
) -> dict:
    """
    Analyze user profile and return suitable strategy categories and constraints.

    Args:
        risk_tolerance: Risk tolerance score 1-10
        investment_goal: One of: growth, income, preservation, balanced, aggressive_growth, retirement, speculation
        time_horizon_years: Investment time horizon in years
        available_capital: Amount to invest
        max_drawdown: Maximum acceptable drawdown (e.g., 0.30 for 30%)
        min_expected_return: Minimum expected annual return (e.g., 0.05 for 5%)
        experience: beginner, intermediate, or advanced
        esg_preference: Whether ESG is required
        tax_sensitivity: low, medium, or high

    Returns:
        Analysis of profile with recommended strategy characteristics
    """
    # Map risk tolerance to descriptive level
    if risk_tolerance <= 2:
        risk_desc = "Very Conservative"
        suitable_risks = ["very_low", "low"]
    elif risk_tolerance <= 4:
        risk_desc = "Conservative"
        suitable_risks = ["low", "moderate"]
    elif risk_tolerance <= 6:
        risk_desc = "Moderate"
        suitable_risks = ["moderate", "high"]
    elif risk_tolerance <= 8:
        risk_desc = "Aggressive"
        suitable_risks = ["moderate", "high", "very_high"]
    else:
        risk_desc = "Very Aggressive"
        suitable_risks = ["high", "very_high"]

    # Map goal to categories
    goal_categories = {
        "growth": ["growth", "momentum", "quality", "thematic"],
        "income": ["income", "value"],
        "preservation": ["volatility", "quality", "multi_factor"],
        "balanced": ["multi_factor", "quality", "value", "growth"],
        "aggressive_growth": ["growth", "momentum", "thematic", "sector"],
        "retirement": ["income", "multi_factor", "quality"],
        "speculation": ["momentum", "event_driven", "quantitative"],
    }

    recommended_categories = goal_categories.get(investment_goal.lower(), ["multi_factor"])

    # Time horizon recommendations
    if time_horizon_years < 2:
        horizon_note = "Short time horizon - prefer lower volatility strategies"
    elif time_horizon_years < 5:
        horizon_note = "Medium horizon - balanced risk/reward strategies"
    else:
        horizon_note = "Long horizon - can tolerate higher volatility for better returns"

    return {
        "profile_summary": {
            "risk_description": risk_desc,
            "suitable_risk_levels": suitable_risks,
            "recommended_categories": recommended_categories,
            "time_horizon_note": horizon_note,
        },
        "constraints": {
            "max_drawdown": max_drawdown,
            "min_return": min_expected_return,
            "min_capital_strategies": available_capital >= 10000,
            "beginner_only": experience == "beginner",
        },
        "preferences": {"esg_required": esg_preference, "tax_sensitivity": tax_sensitivity},
        "recommendations": f"""
Based on your profile:
- Risk Level: {risk_desc} (tolerance: {risk_tolerance}/10)
- Goal: {investment_goal.title()}
- Horizon: {time_horizon_years} years
- Capital: ${available_capital:,.0f}

Recommended strategy types:
{", ".join([c.title() for c in recommended_categories])}

{horizon_note}

{"ESG focus recommended" if esg_preference else ""}
{"Consider tax-efficient strategies" if tax_sensitivity == "high" else ""}
""",
    }


@tool
def search_strategies_by_criteria(
    categories: list[str] = None,
    risk_levels: list[str] = None,
    min_sharpe: float = None,
    max_drawdown: float = None,
    beginner_friendly: bool = None,
    time_horizon: str = None,
) -> str:
    """
    Search for strategies matching specific criteria.

    Args:
        categories: List of category names (e.g., ["value", "growth", "momentum"])
        risk_levels: List of risk levels (e.g., ["low", "moderate"])
        min_sharpe: Minimum Sharpe ratio
        max_drawdown: Maximum acceptable drawdown
        beginner_friendly: If True, only return beginner-suitable strategies
        time_horizon: One of: short_term, medium_term, long_term, multi_year

    Returns:
        Description of matching strategies
    """
    # This would query the database in production
    # For now, return guidance on the filter criteria

    criteria_desc = []
    if categories:
        criteria_desc.append(f"Categories: {', '.join(categories)}")
    if risk_levels:
        criteria_desc.append(f"Risk levels: {', '.join(risk_levels)}")
    if min_sharpe:
        criteria_desc.append(f"Minimum Sharpe ratio: {min_sharpe}")
    if max_drawdown:
        criteria_desc.append(f"Maximum drawdown: {max_drawdown:.0%}")
    if beginner_friendly:
        criteria_desc.append("Beginner-friendly only")
    if time_horizon:
        criteria_desc.append(f"Time horizon: {time_horizon}")

    return f"""
Strategy search criteria:
{chr(10).join("- " + c for c in criteria_desc)}

Use the database query to find strategies matching these criteria.
The InvestmentStrategy table has the following relevant columns:
- category (enum: value, growth, momentum, income, quality, volatility, etc.)
- risk_level (enum: very_low, low, moderate, high, very_high)
- expected_sharpe_ratio (float)
- expected_max_drawdown (float, negative values)
- suitable_for_beginners (boolean)
- time_horizon (enum: short_term, medium_term, long_term, multi_year)
"""


def create_strategy_selection_agent() -> CodeAgent:
    """Create the Strategy Selection Agent with all tools."""

    model = ApiModel(model_id=config.LLM_MODEL, token=config.HF_TOKEN)

    agent = CodeAgent(
        tools=[get_user_profile_questions, analyze_user_profile, search_strategies_by_criteria],
        model=model,
        name="StrategySelectionAgent",
        description="""Expert investment strategy selection agent that matches
        user profiles to optimal investment strategies. Analyzes risk tolerance,
        goals, time horizon, and constraints to recommend suitable strategies.""",
    )

    return agent
