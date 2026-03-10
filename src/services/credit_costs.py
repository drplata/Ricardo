"""
Compute Credit Cost Matrix

Defines the cost (in compute credits) for all billable actions in the platform.
This enables usage-based pricing alongside subscription tiers.

Pricing Philosophy:
- Simple actions: Low/no cost (viewing data, basic charts)
- AI-powered actions: Medium cost (analysis, recommendations)
- Heavy compute actions: High cost (backtesting, committee debate)

Cost Formula: base_cost * complexity_multiplier * user_tier_discount
"""

import logging
from dataclasses import dataclass
from enum import StrEnum

logger = logging.getLogger(__name__)


class ActionCategory(StrEnum):
    """Categories of billable actions."""

    FREE = "free"  # No cost actions
    BASIC = "basic"  # Simple operations
    ANALYSIS = "analysis"  # AI-powered analysis
    TRADING = "trading"  # Trade execution
    COMPUTE_HEAVY = "compute_heavy"  # Heavy processing (backtests, simulations)
    PREMIUM = "premium"  # Premium-only features
    COMMUNITY = "community"  # Community trading features


@dataclass
class CreditCost:
    """Definition of credit cost for an action."""

    action_id: str
    name: str
    description: str
    base_cost: float  # Base cost in credits (1 credit ≈ $0.01)
    category: ActionCategory
    requires_subscription: str | None = None  # Minimum tier required (None = any)

    def calculate_cost(
        self, complexity_multiplier: float = 1.0, tier_discount: float = 1.0
    ) -> float:
        """Calculate final cost with multipliers."""
        return max(0, self.base_cost * complexity_multiplier * tier_discount)


# =============================================================================
# COST MATRIX DEFINITION
# =============================================================================

CREDIT_COSTS: dict[str, CreditCost] = {
    # =========================================================================
    # FREE ACTIONS (no credit cost)
    # =========================================================================
    "view_dashboard": CreditCost(
        action_id="view_dashboard",
        name="View Dashboard",
        description="View main dashboard and market overview",
        base_cost=0.0,
        category=ActionCategory.FREE,
    ),
    "view_portfolio": CreditCost(
        action_id="view_portfolio",
        name="View Portfolio",
        description="View portfolio holdings and summary",
        base_cost=0.0,
        category=ActionCategory.FREE,
    ),
    "view_watchlist": CreditCost(
        action_id="view_watchlist",
        name="View Watchlist",
        description="View watchlist items",
        base_cost=0.0,
        category=ActionCategory.FREE,
    ),
    "view_market_data": CreditCost(
        action_id="view_market_data",
        name="View Market Data",
        description="View stock prices and basic charts",
        base_cost=0.0,
        category=ActionCategory.FREE,
    ),
    "news_headlines": CreditCost(
        action_id="news_headlines",
        name="News Headlines",
        description="View market and stock news headlines",
        base_cost=0.0,
        category=ActionCategory.FREE,
    ),
    "view_strategies": CreditCost(
        action_id="view_strategies",
        name="Browse Strategies",
        description="View available investment strategies",
        base_cost=0.0,
        category=ActionCategory.FREE,
    ),
    "create_watchlist": CreditCost(
        action_id="create_watchlist",
        name="Create Watchlist",
        description="Create a new stock watchlist",
        base_cost=0.0,
        category=ActionCategory.FREE,
    ),
    "basic_search": CreditCost(
        action_id="basic_search",
        name="Basic Search",
        description="Search for stocks by name or symbol",
        base_cost=0.0,
        category=ActionCategory.FREE,
    ),
    "price_quote": CreditCost(
        action_id="price_quote",
        name="Price Quote",
        description="Get a real-time price quote for a symbol",
        base_cost=0.0,
        category=ActionCategory.FREE,
    ),
    # =========================================================================
    # BASIC ACTIONS (low cost)
    # =========================================================================
    "stock_quote": CreditCost(
        action_id="stock_quote",
        name="Stock Quote",
        description="Get real-time stock quote with basic metrics",
        base_cost=0.1,
        category=ActionCategory.BASIC,
    ),
    "financial_ratios": CreditCost(
        action_id="financial_ratios",
        name="Financial Ratios",
        description="Calculate standard financial ratios for a stock",
        base_cost=0.5,
        category=ActionCategory.BASIC,
    ),
    "technical_indicators": CreditCost(
        action_id="technical_indicators",
        name="Technical Indicators",
        description="Calculate technical indicators (RSI, MACD, etc.)",
        base_cost=0.5,
        category=ActionCategory.BASIC,
    ),
    "export_report_basic": CreditCost(
        action_id="export_report_basic",
        name="Export Basic Report",
        description="Export portfolio summary as PDF/Excel",
        base_cost=1.0,
        category=ActionCategory.BASIC,
    ),
    # =========================================================================
    # ANALYSIS ACTIONS (AI-powered, medium cost)
    # =========================================================================
    "fundamental_analysis": CreditCost(
        action_id="fundamental_analysis",
        name="Fundamental Analysis",
        description="AI-powered fundamental analysis of a stock",
        base_cost=5.0,
        category=ActionCategory.ANALYSIS,
    ),
    "technical_analysis": CreditCost(
        action_id="technical_analysis",
        name="Technical Analysis",
        description="AI-powered technical analysis with patterns",
        base_cost=3.0,
        category=ActionCategory.ANALYSIS,
    ),
    "sentiment_analysis": CreditCost(
        action_id="sentiment_analysis",
        name="Sentiment Analysis",
        description="News and social sentiment analysis",
        base_cost=4.0,
        category=ActionCategory.ANALYSIS,
    ),
    "comprehensive_analysis": CreditCost(
        action_id="comprehensive_analysis",
        name="Comprehensive Analysis",
        description="Full analysis (fundamental + technical + sentiment)",
        base_cost=10.0,
        category=ActionCategory.ANALYSIS,
    ),
    "deep_analysis": CreditCost(
        action_id="deep_analysis",
        name="Deep Analysis",
        description="Deep combined analysis (fundamental + technical + sentiment)",
        base_cost=20.0,
        category=ActionCategory.ANALYSIS,
    ),
    "strategy_recommendation": CreditCost(
        action_id="strategy_recommendation",
        name="Strategy Recommendation",
        description="AI recommends strategies based on user profile",
        base_cost=3.0,
        category=ActionCategory.ANALYSIS,
    ),
    "guided_portfolio": CreditCost(
        action_id="guided_portfolio",
        name="Guided Portfolio Creation",
        description="Create a strategy-driven portfolio via the guided wizard",
        base_cost=2.0,
        category=ActionCategory.ANALYSIS,
    ),
    "signal_evaluation": CreditCost(
        action_id="signal_evaluation",
        name="Strategy Signal Evaluation",
        description="Evaluate positions against strategy entry/exit criteria",
        base_cost=1.0,
        category=ActionCategory.ANALYSIS,
    ),
    "stock_screening": CreditCost(
        action_id="stock_screening",
        name="Stock Screening",
        description="Screen stocks against strategy criteria",
        base_cost=2.0,
        category=ActionCategory.ANALYSIS,
    ),
    "strategy_preview": CreditCost(
        action_id="strategy_preview",
        name="Strategy Parameter Preview",
        description="Preview screening results with custom parameter overrides",
        base_cost=2.0,
        category=ActionCategory.ANALYSIS,
    ),
    "screen_stocks": CreditCost(
        action_id="screen_stocks",
        name="Screen Stocks",
        description="Screen stocks with custom filters",
        base_cost=2.0,
        category=ActionCategory.ANALYSIS,
    ),
    "advanced_screening": CreditCost(
        action_id="advanced_screening",
        name="Advanced Screening",
        description="Advanced multi-factor stock screening",
        base_cost=3.0,
        category=ActionCategory.ANALYSIS,
    ),
    "compare_stocks": CreditCost(
        action_id="compare_stocks",
        name="Compare Stocks",
        description="Side-by-side comparison of multiple stocks",
        base_cost=3.0,
        category=ActionCategory.ANALYSIS,
    ),
    "portfolio_analysis": CreditCost(
        action_id="portfolio_analysis",
        name="Portfolio Analysis",
        description="AI-powered analysis of portfolio holdings and allocation",
        base_cost=5.0,
        category=ActionCategory.ANALYSIS,
    ),
    "portfolio_optimization": CreditCost(
        action_id="portfolio_optimization",
        name="Portfolio Optimization",
        description="Optimize portfolio weights using modern portfolio theory",
        base_cost=5.0,
        category=ActionCategory.ANALYSIS,
    ),
    "etf_recommendation": CreditCost(
        action_id="etf_recommendation",
        name="ETF Recommendation",
        description="Suggest aligned ETFs for a strategy",
        base_cost=2.0,
        category=ActionCategory.ANALYSIS,
    ),
    "professor_explain": CreditCost(
        action_id="professor_explain",
        name="The Professor (Explain)",
        description="AI explains a financial concept in context",
        base_cost=1.0,
        category=ActionCategory.ANALYSIS,
    ),
    "concept_explanation": CreditCost(
        action_id="concept_explanation",
        name="AI Professor Explanation",
        description="Get a plain-language explanation of any financial concept (cached)",
        base_cost=2.0,
        category=ActionCategory.ANALYSIS,
    ),
    "ai_analysis": CreditCost(
        action_id="ai_analysis",
        name="AI Streaming Analysis",
        description="Real-time streaming AI analysis via SSE",
        base_cost=3.0,
        category=ActionCategory.ANALYSIS,
    ),
    "ai_chat": CreditCost(
        action_id="ai_chat",
        name="AI Portfolio Assistant",
        description="AI Portfolio Assistant conversation turn",
        base_cost=5.0,
        category=ActionCategory.ANALYSIS,
    ),
    "analysis": CreditCost(
        action_id="analysis",
        name="AI Company Description",
        description="AI-generated investor-focused company overview (cached 30 days)",
        base_cost=1.0,
        category=ActionCategory.ANALYSIS,
    ),
    "professor_strategy_walkthrough": CreditCost(
        action_id="professor_strategy_walkthrough",
        name="Strategy Walkthrough",
        description="AI explains a strategy step-by-step",
        base_cost=3.0,
        category=ActionCategory.ANALYSIS,
    ),
    # =========================================================================
    # TRADING ACTIONS
    # =========================================================================
    "cancel_order": CreditCost(
        action_id="cancel_order",
        name="Cancel Order",
        description="Cancel a pending trade order",
        base_cost=0.0,  # Free to cancel
        category=ActionCategory.TRADING,
    ),
    "place_order_paper": CreditCost(
        action_id="place_order_paper",
        name="Paper Trade",
        description="Execute a simulated paper trade",
        base_cost=0.0,  # Free for paper trading
        category=ActionCategory.TRADING,
    ),
    "place_order_live": CreditCost(
        action_id="place_order_live",
        name="Live Trade",
        description="Execute a real trade via broker",
        base_cost=0.5,
        category=ActionCategory.TRADING,
        requires_subscription="starter",
    ),
    "auto_rebalance": CreditCost(
        action_id="auto_rebalance",
        name="Auto-Rebalance Portfolio",
        description="Automatically rebalance portfolio to target weights",
        base_cost=15.0,
        category=ActionCategory.TRADING,
        requires_subscription="professional",
    ),
    "tax_loss_harvest": CreditCost(
        action_id="tax_loss_harvest",
        name="Tax-Loss Harvesting",
        description="Execute tax-loss harvesting trades",
        base_cost=10.0,
        category=ActionCategory.TRADING,
        requires_subscription="professional",
    ),
    # =========================================================================
    # COMPUTE-HEAVY ACTIONS (high cost)
    # =========================================================================
    "backtest_strategy": CreditCost(
        action_id="backtest_strategy",
        name="Strategy Backtest",
        description="Backtest an investment strategy over historical data",
        base_cost=10.0,
        category=ActionCategory.COMPUTE_HEAVY,
    ),
    "backtest_simple": CreditCost(
        action_id="backtest_simple",
        name="Simple Backtest",
        description="Backtest a strategy (1 year, basic metrics)",
        base_cost=5.0,
        category=ActionCategory.COMPUTE_HEAVY,
    ),
    "backtest_comprehensive": CreditCost(
        action_id="backtest_comprehensive",
        name="Comprehensive Backtest",
        description="Full backtest (5+ years, all metrics, Monte Carlo)",
        base_cost=15.0,
        category=ActionCategory.COMPUTE_HEAVY,
    ),
    "monte_carlo_simulation": CreditCost(
        action_id="monte_carlo_simulation",
        name="Monte Carlo Simulation",
        description="Run Monte Carlo portfolio simulation (1000 paths)",
        base_cost=10.0,
        category=ActionCategory.COMPUTE_HEAVY,
    ),
    "stress_test": CreditCost(
        action_id="stress_test",
        name="Stress Test",
        description="Stress test / scenario analysis",
        base_cost=3.0,
        category=ActionCategory.COMPUTE_HEAVY,
    ),
    "dcf_valuation": CreditCost(
        action_id="dcf_valuation",
        name="DCF Valuation",
        description="Full discounted cash flow model",
        base_cost=5.0,
        category=ActionCategory.COMPUTE_HEAVY,
    ),
    "lbo_model": CreditCost(
        action_id="lbo_model",
        name="LBO Model",
        description="Leveraged buyout analysis model",
        base_cost=15.0,
        category=ActionCategory.COMPUTE_HEAVY,
        requires_subscription="professional",
    ),
    # =========================================================================
    # PREMIUM ACTIONS (highest cost, special features)
    # =========================================================================
    "committee_debate": CreditCost(
        action_id="committee_debate",
        name="Call the Committee",
        description="Interactive AI agent debate (Risk, Growth, Macro)",
        base_cost=25.0,
        category=ActionCategory.PREMIUM,
        requires_subscription="starter",
    ),
    "custom_strategy_create": CreditCost(
        action_id="custom_strategy_create",
        name="Create Custom Strategy",
        description="Create and save a custom investment strategy",
        base_cost=10.0,
        category=ActionCategory.PREMIUM,
        requires_subscription="professional",
    ),
    "custom_strategy_creation": CreditCost(
        action_id="custom_strategy_creation",
        name="Create Custom Strategy",
        description="Create and save a custom investment strategy (alias)",
        base_cost=10.0,
        category=ActionCategory.PREMIUM,
        requires_subscription="professional",
    ),
    "portfolio_loan_report": CreditCost(
        action_id="portfolio_loan_report",
        name="Lender Report",
        description="Generate portfolio report for loan applications",
        base_cost=5.0,
        category=ActionCategory.PREMIUM,
        requires_subscription="professional",
    ),
    "export_report_detailed": CreditCost(
        action_id="export_report_detailed",
        name="Detailed Export Report",
        description="Comprehensive PDF report with all analysis",
        base_cost=5.0,
        category=ActionCategory.PREMIUM,
    ),
    # =========================================================================
    # COMMUNITY ACTIONS
    # =========================================================================
    "create_signal": CreditCost(
        action_id="create_signal",
        name="Create Community Signal",
        description="Create community trade signal",
        base_cost=2.0,
        category=ActionCategory.COMMUNITY,
    ),
    "clone_strategy": CreditCost(
        action_id="clone_strategy",
        name="Clone Community Strategy",
        description="Copy a community strategy to your own strategies",
        base_cost=5.0,
        category=ActionCategory.COMMUNITY,
    ),
    # =========================================================================
    # REPORTS (CB-2)
    # =========================================================================
    "report_generation": CreditCost(
        action_id="report_generation",
        name="Generate Report",
        description="Export portfolio, analysis, or backtest report (PDF/Excel/JSON)",
        base_cost=2.0,
        category=ActionCategory.BASIC,
    ),
    # =========================================================================
    # STRATEGY ALIGNMENT REFRESH (CB-5)
    # =========================================================================
    "strategy_alignment_refresh": CreditCost(
        action_id="strategy_alignment_refresh",
        name="Refresh Strategy Alignments",
        description="On-demand run of AssetFinder + Black-Litterman for a strategy",
        base_cost=10.0,
        category=ActionCategory.COMPUTE_HEAVY,
        requires_subscription="starter",
    ),
    # =========================================================================
    # RL PORTFOLIO OPTIMIZATION (Phase 3)
    # =========================================================================
    "rl_train": CreditCost(
        action_id="rl_train",
        name="RL Model Training",
        description="Train a reinforcement learning portfolio optimization model",
        base_cost=5.0,
        category=ActionCategory.COMPUTE_HEAVY,
        requires_subscription="starter",
    ),
    "rl_predict": CreditCost(
        action_id="rl_predict",
        name="RL Prediction",
        description="Get allocation recommendation from trained RL model",
        base_cost=1.0,
        category=ActionCategory.ANALYSIS,
        requires_subscription="starter",
    ),
}


# =============================================================================
# TIER DISCOUNTS
# =============================================================================

TIER_DISCOUNTS: dict[str, float] = {
    "free": 1.0,  # No discount
    "starter": 0.9,  # 10% discount
    "professional": 0.0,  # 100% discount — top tier, full access
    "super_admin": 0.0,  # Unlimited access — matches User.role == "super_admin"
}

# Tiers with unlimited access (no credit consumption).
# NOTE: "super_admin" uses underscore — matches User.role value in database/models.py.
UNLIMITED_TIERS = {"professional", "super_admin"}


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================


def get_action_cost(
    action_id: str, user_tier: str = "free", complexity_multiplier: float = 1.0
) -> float:
    """
    Get the credit cost for an action.

    Args:
        action_id: The action identifier
        user_tier: User's subscription tier
        complexity_multiplier: Optional multiplier for complex operations

    Returns:
        Credit cost (may be 0 for free actions)
    """
    cost_def = CREDIT_COSTS.get(action_id)
    if not cost_def:
        logger.warning(f"Unknown action: {action_id}, defaulting to 1 credit")
        return 1.0

    tier_discount = TIER_DISCOUNTS.get(user_tier, 1.0)
    return cost_def.calculate_cost(complexity_multiplier, tier_discount)


def get_action_info(action_id: str) -> CreditCost | None:
    """Get full action cost information."""
    return CREDIT_COSTS.get(action_id)


def can_perform_action(action_id: str, user_tier: str, user_credits: float) -> tuple[bool, str]:
    """
    Check if user can perform an action.

    Returns:
        Tuple of (can_perform, reason_if_not)
    """
    # Professional and superadmin users have unlimited access
    if user_tier in UNLIMITED_TIERS:
        return True, ""

    cost_def = CREDIT_COSTS.get(action_id)
    if not cost_def:
        return False, f"Unknown action: {action_id}"

    # Check subscription requirement
    if cost_def.requires_subscription:
        tier_order = ["free", "starter", "professional"]
        user_tier_idx = tier_order.index(user_tier) if user_tier in tier_order else 0
        required_tier_idx = tier_order.index(cost_def.requires_subscription)

        if user_tier_idx < required_tier_idx:
            return False, f"Requires {cost_def.requires_subscription} subscription or higher"

    # Check credit balance
    cost = get_action_cost(action_id, user_tier)
    if user_credits < cost:
        return False, f"Insufficient credits. Need {cost:.1f}, have {user_credits:.1f}"

    return True, ""


def estimate_batch_cost(actions: list[str], user_tier: str = "free") -> float:
    """Estimate total cost for a batch of actions."""
    return sum(get_action_cost(a, user_tier) for a in actions)


def get_actions_by_category(category: ActionCategory) -> list[CreditCost]:
    """Get all actions in a category."""
    return [c for c in CREDIT_COSTS.values() if c.category == category]


# =============================================================================
# COST PREVIEW FOR UI
# =============================================================================


def get_cost_preview(action_id: str, user_tier: str = "free") -> dict:
    """
    Get cost preview for UI display.

    Returns dict with:
    - action_name, description
    - base_cost, final_cost
    - discount_applied
    - tier_required
    - is_unlimited (for professional/superadmin)
    """
    # Unlimited access tiers
    is_unlimited = user_tier in UNLIMITED_TIERS

    cost_def = CREDIT_COSTS.get(action_id)
    if not cost_def:
        return {"error": f"Unknown action: {action_id}"}

    tier_discount = TIER_DISCOUNTS.get(user_tier, 1.0)
    final_cost = 0 if is_unlimited else cost_def.calculate_cost(1.0, tier_discount)

    return {
        "action_id": action_id,
        "action_name": cost_def.name,
        "description": cost_def.description,
        "category": cost_def.category.value,
        "base_cost": cost_def.base_cost,
        "final_cost": final_cost,
        "discount_percent": 100 if is_unlimited else int((1 - tier_discount) * 100),
        "tier_required": cost_def.requires_subscription,
        "is_free": cost_def.base_cost == 0 or is_unlimited,
        "is_unlimited": is_unlimited,
    }
