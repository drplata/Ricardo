"""
Strategy Creator Agent

Intelligent agent that generates, discovers, and validates new investment strategies
by combining factors, analyzing market anomalies, and backtesting concepts.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from smolagents import ApiModel, CodeAgent, tool

from src.config.settings import config
from src.database.strategy_models import RiskLevel, StrategyCategory, TimeHorizon
from src.utils.logger import get_logger

logger = get_logger(__name__)


class StrategyGenerationMethod(StrEnum):
    """Methods for generating new strategies."""

    FACTOR_COMBINATION = "factor_combination"
    ANOMALY_EXPLOITATION = "anomaly_exploitation"
    REGIME_BASED = "regime_based"
    ML_DISCOVERED = "ml_discovered"
    RULES_MUTATION = "rules_mutation"
    HYBRID = "hybrid"


@dataclass
class StrategyHypothesis:
    """A hypothesis for a new strategy to be tested."""

    name: str
    description: str
    category: StrategyCategory
    generation_method: StrategyGenerationMethod

    # Strategy components
    entry_rules: dict[str, Any]
    exit_rules: dict[str, Any]
    screening_criteria: dict[str, Any]
    position_sizing: dict[str, Any]

    # Expected characteristics
    expected_edge_source: str  # Where does the alpha come from?
    expected_risk_level: RiskLevel
    expected_capacity: str  # small, medium, large

    # Metadata
    rationale: str
    academic_support: str | None = None
    similar_strategies: list[str] = field(default_factory=list)

    # Validation
    is_validated: bool = False
    backtest_results: dict | None = None


@dataclass
class FactorDefinition:
    """Definition of an investment factor."""

    name: str
    code: str
    calculation: str
    long_description: str
    expected_premium: float
    typical_rebalance: str
    data_requirements: list[str]


class StrategyCreatorEngine:
    """
    Strategy creation engine that generates new investment strategies
    through various methods including:

    1. Factor Combination - Combine multiple factors in novel ways
    2. Anomaly Exploitation - Identify and exploit market anomalies
    3. Regime-Based - Create strategies for specific market regimes
    4. ML-Discovered - Use ML to find patterns
    5. Rules Mutation - Modify existing strategy rules
    """

    # Known factors for combination
    FACTORS = {
        "value": FactorDefinition(
            name="Value",
            code="HML",
            calculation="Long cheap (high B/M), short expensive (low B/M)",
            long_description="Exploits the tendency of cheap stocks to outperform expensive ones",
            expected_premium=0.03,
            typical_rebalance="monthly",
            data_requirements=["book_value", "market_cap"],
        ),
        "momentum": FactorDefinition(
            name="Momentum",
            code="MOM",
            calculation="Long winners (12-1 month), short losers",
            long_description="Exploits the tendency of recent winners to continue winning",
            expected_premium=0.04,
            typical_rebalance="monthly",
            data_requirements=["price_history"],
        ),
        "quality": FactorDefinition(
            name="Quality",
            code="QMJ",
            calculation="Long profitable, stable, growing companies",
            long_description="High ROE, low accruals, stable earnings growth",
            expected_premium=0.025,
            typical_rebalance="quarterly",
            data_requirements=["financial_statements"],
        ),
        "size": FactorDefinition(
            name="Size",
            code="SMB",
            calculation="Long small caps, short large caps",
            long_description="Small companies tend to outperform large companies",
            expected_premium=0.02,
            typical_rebalance="quarterly",
            data_requirements=["market_cap"],
        ),
        "low_volatility": FactorDefinition(
            name="Low Volatility",
            code="LVOL",
            calculation="Long low-vol stocks, short high-vol stocks",
            long_description="Low volatility stocks have better risk-adjusted returns",
            expected_premium=0.02,
            typical_rebalance="monthly",
            data_requirements=["price_history"],
        ),
        "profitability": FactorDefinition(
            name="Profitability",
            code="RMW",
            calculation="Long high profitability, short low profitability",
            long_description="Companies with high operating profitability outperform",
            expected_premium=0.025,
            typical_rebalance="quarterly",
            data_requirements=["financial_statements"],
        ),
        "investment": FactorDefinition(
            name="Investment",
            code="CMA",
            calculation="Long conservative, short aggressive investors",
            long_description="Companies that invest conservatively outperform",
            expected_premium=0.02,
            typical_rebalance="annually",
            data_requirements=["financial_statements", "capex"],
        ),
        "dividend_yield": FactorDefinition(
            name="Dividend Yield",
            code="DIV",
            calculation="Long high dividend yield stocks",
            long_description="High dividend stocks provide income and stability",
            expected_premium=0.015,
            typical_rebalance="quarterly",
            data_requirements=["dividends", "price"],
        ),
        "earnings_momentum": FactorDefinition(
            name="Earnings Momentum",
            code="EMOM",
            calculation="Long positive earnings surprises, short negative",
            long_description="Stocks with positive earnings surprises continue to outperform",
            expected_premium=0.03,
            typical_rebalance="event_driven",
            data_requirements=["earnings_estimates", "earnings_actual"],
        ),
        "reversal": FactorDefinition(
            name="Short-term Reversal",
            code="STR",
            calculation="Long recent losers, short recent winners (1 month)",
            long_description="Very short-term mean reversion",
            expected_premium=0.02,
            typical_rebalance="weekly",
            data_requirements=["price_history"],
        ),
    }

    # Known market anomalies
    ANOMALIES = {
        "january_effect": {
            "description": "Small caps outperform in January",
            "implementation": "Long small caps late December, exit late January",
            "historical_premium": 0.03,
        },
        "sell_in_may": {
            "description": "Stocks underperform May-October",
            "implementation": "Reduce equity exposure May-October",
            "historical_premium": 0.02,
        },
        "momentum_crash": {
            "description": "Momentum crashes after market rebounds",
            "implementation": "Reduce momentum after large drawdowns",
            "historical_premium": None,
        },
        "value_spread": {
            "description": "Value premium varies with value spread",
            "implementation": "Increase value exposure when spread is high",
            "historical_premium": 0.02,
        },
        "post_earnings_drift": {
            "description": "Prices continue drifting after earnings",
            "implementation": "Trade in direction of surprise for 60 days",
            "historical_premium": 0.02,
        },
        "low_volatility_anomaly": {
            "description": "Low-vol stocks have better risk-adjusted returns",
            "implementation": "Overweight low volatility stocks",
            "historical_premium": 0.02,
        },
        "accruals_anomaly": {
            "description": "High accrual firms underperform",
            "implementation": "Avoid high accrual companies",
            "historical_premium": 0.015,
        },
        "insider_buying": {
            "description": "Stocks with insider buying outperform",
            "implementation": "Buy stocks with significant insider purchases",
            "historical_premium": 0.02,
        },
    }

    # ── Macro-regime strategy templates ───────────────────────────────────
    # Each template encodes a macro thesis (rising rates, recession, etc.)
    # with specific sector tilts, screening criteria, and position-sizing
    # rules.  They can be generated programmatically via
    #   generate_macro_strategy(template_key)
    # or the smolagents `create_macro_strategy` tool.
    MACRO_TEMPLATES: dict[str, dict[str, Any]] = {
        "rising_rates": {
            "name": "Rising Rates Beneficiary",
            "description": (
                "Positions for a rising interest-rate environment by overweighting "
                "financials (banks, insurance) that benefit from wider net-interest "
                "margins and underweighting rate-sensitive sectors (utilities, REITs)."
            ),
            "macro_trigger": {
                "indicator": "fed_funds_rate",
                "condition": "3-month trend rising AND yield_spread > 0",
            },
            "entry_rules": {
                "sector_overweight": ["Financials", "Energy"],
                "sector_underweight": ["Utilities", "Real Estate"],
                "screens": [
                    "Net interest margin > sector median",
                    "Debt-to-equity < 2.0",
                    "Positive EPS growth last 2 quarters",
                ],
            },
            "exit_rules": {
                "regime_exit": "Fed signals pause or rate cut",
                "stop_loss": "12%",
                "rebalance": "monthly",
            },
            "screening_criteria": {
                "universe": "sp500",
                "min_market_cap": 5_000_000_000,
                "exclude_sectors": ["Utilities", "Real Estate"],
            },
            "position_sizing": {
                "method": "equal_weight",
                "max_positions": 30,
                "max_single_position": 0.05,
            },
            "risk_level": RiskLevel.MODERATE,
            "time_horizon": TimeHorizon.MEDIUM_TERM,
            "expected_edge": "Net interest margin expansion during tightening cycles",
            "academic_support": "English (2002), Flannery & James (1984) — bank equity sensitivity to rates",
        },
        "recession_hedge": {
            "name": "Recession Hedge",
            "description": (
                "Defensive strategy that rotates into non-cyclical sectors "
                "(healthcare, consumer staples, utilities) and increases cash "
                "allocation when recession probability exceeds 40%."
            ),
            "macro_trigger": {
                "indicator": "recession_probability",
                "condition": "recession_probability > 40 OR yield_spread < 0",
            },
            "entry_rules": {
                "sector_overweight": ["Healthcare", "Consumer Staples", "Utilities"],
                "sector_underweight": ["Consumer Discretionary", "Industrials", "Technology"],
                "screens": [
                    "Dividend yield > 2%",
                    "Beta < 0.8",
                    "Free cash flow positive last 4 quarters",
                ],
                "cash_allocation": "20-40% depending on recession probability",
            },
            "exit_rules": {
                "regime_exit": "Recession probability < 20% for 3 consecutive months",
                "stop_loss": "8%",
                "rebalance": "bi-weekly",
            },
            "screening_criteria": {
                "universe": "sp500",
                "min_market_cap": 10_000_000_000,
                "required_sectors": ["Healthcare", "Consumer Staples", "Utilities"],
            },
            "position_sizing": {
                "method": "inverse_volatility",
                "max_positions": 25,
                "max_single_position": 0.06,
            },
            "risk_level": RiskLevel.LOW,
            "time_horizon": TimeHorizon.MEDIUM_TERM,
            "expected_edge": "Defensive sectors outperform by 10-15% during recessions",
            "academic_support": "Fama & French (1989), Lustig & Van Nieuwerburgh (2005)",
        },
        "inflation_protection": {
            "name": "Inflation Protection",
            "description": (
                "Tilts toward real assets and pricing-power companies when CPI "
                "year-over-year exceeds 3.5%.  Favours energy, materials, "
                "commodity producers, and companies with high gross margins."
            ),
            "macro_trigger": {
                "indicator": "cpi_yoy",
                "condition": "CPI YoY > 3.5% OR rising trend for 3+ months",
            },
            "entry_rules": {
                "sector_overweight": ["Energy", "Materials", "Real Estate"],
                "asset_classes": ["Commodities", "TIPS", "Real Assets"],
                "screens": [
                    "Gross margin > 40% (pricing power proxy)",
                    "Revenue growth > inflation rate",
                    "Low debt-to-equity (inflation erodes real debt value)",
                ],
            },
            "exit_rules": {
                "regime_exit": "CPI YoY < 2.5% for 2 consecutive months",
                "stop_loss": "10%",
                "rebalance": "monthly",
            },
            "screening_criteria": {
                "universe": "sp500",
                "min_market_cap": 5_000_000_000,
                "prefer_sectors": ["Energy", "Materials"],
            },
            "position_sizing": {
                "method": "equal_weight",
                "max_positions": 30,
                "max_single_position": 0.05,
            },
            "risk_level": RiskLevel.MODERATE,
            "time_horizon": TimeHorizon.MEDIUM_TERM,
            "expected_edge": "Real assets and pricing-power stocks outperform during inflation",
            "academic_support": "Erb & Harvey (2006), Gorton & Rouwenhorst (2006)",
        },
        "rate_cut_beneficiary": {
            "name": "Rate Cut Beneficiary",
            "description": (
                "Positions for an easing cycle by overweighting long-duration assets "
                "(growth stocks, REITs, long-duration bonds) that benefit most from "
                "falling discount rates."
            ),
            "macro_trigger": {
                "indicator": "fed_funds_rate",
                "condition": "Fed signals easing OR 3-month rate trend falling",
            },
            "entry_rules": {
                "sector_overweight": ["Technology", "Real Estate", "Consumer Discretionary"],
                "sector_underweight": ["Financials"],
                "screens": [
                    "High revenue growth (> 15%)",
                    "Long duration proxy: high P/E relative to sector",
                    "Positive free cash flow or near profitability",
                ],
            },
            "exit_rules": {
                "regime_exit": "Fed signals tightening or rate hikes resume",
                "stop_loss": "15%",
                "rebalance": "monthly",
            },
            "screening_criteria": {
                "universe": "sp500",
                "min_market_cap": 2_000_000_000,
                "prefer_sectors": ["Technology", "Real Estate"],
            },
            "position_sizing": {
                "method": "equal_weight",
                "max_positions": 35,
                "max_single_position": 0.05,
            },
            "risk_level": RiskLevel.HIGH,
            "time_horizon": TimeHorizon.MEDIUM_TERM,
            "expected_edge": "Duration premium during easing cycles; growth re-rates higher",
            "academic_support": "Bernanke & Kuttner (2005), Binsbergen & Koijen (2010)",
        },
        "global_diversification": {
            "name": "Global Macro Diversification",
            "description": (
                "Uses cross-country macro data (DBnomics) to allocate across US, "
                "European, and Asian equity ETFs based on relative economic strength "
                "(PMI, GDP growth, inflation differentials)."
            ),
            "macro_trigger": {
                "indicator": "cross_country_pmi",
                "condition": "Relative economic strength divergence > 1 std dev",
            },
            "entry_rules": {
                "allocation_method": "Overweight regions with improving macro momentum",
                "instruments": [
                    "SPY (US)",
                    "VGK (Europe)",
                    "EWJ (Japan)",
                    "FXI (China)",
                    "EEM (Emerging Markets)",
                ],
                "screens": [
                    "Region PMI > 50 (expansion)",
                    "Region CPI trending toward central bank target",
                    "Positive GDP growth momentum",
                ],
            },
            "exit_rules": {
                "regime_exit": "Macro momentum reversal (2 consecutive months)",
                "stop_loss": "10%",
                "rebalance": "monthly",
            },
            "screening_criteria": {
                "universe": "global_etf",
                "instruments": ["SPY", "VGK", "EWJ", "FXI", "EEM"],
            },
            "position_sizing": {
                "method": "macro_momentum_weighted",
                "max_positions": 5,
                "min_allocation": 0.10,
                "max_allocation": 0.40,
            },
            "risk_level": RiskLevel.MODERATE,
            "time_horizon": TimeHorizon.LONG_TERM,
            "expected_edge": "Cross-country macro divergence creates exploitable mean-reversion",
            "academic_support": "Asness, Moskowitz & Pedersen (2013) — Value and Momentum Everywhere",
        },
        "yield_curve_steepener": {
            "name": "Yield Curve Steepener",
            "description": (
                "Positions for yield-curve normalisation (steepening) after a "
                "period of inversion.  Overweights banks and insurance companies "
                "that benefit from a steeper curve, and underweights sectors "
                "hurt by higher long-term rates."
            ),
            "macro_trigger": {
                "indicator": "yield_spread",
                "condition": "yield_spread was < 0 in past 6 months AND now trending positive",
            },
            "entry_rules": {
                "sector_overweight": ["Financials — Banks", "Financials — Insurance"],
                "sector_underweight": ["Utilities", "Real Estate"],
                "screens": [
                    "Net interest income > 50% of revenue",
                    "Tier 1 capital ratio > 10%",
                    "Positive loan growth",
                ],
            },
            "exit_rules": {
                "regime_exit": "Yield spread > +200bps (fully normalised)",
                "stop_loss": "10%",
                "rebalance": "monthly",
            },
            "screening_criteria": {
                "universe": "sp500",
                "required_sectors": ["Financials"],
                "min_market_cap": 10_000_000_000,
            },
            "position_sizing": {
                "method": "equal_weight",
                "max_positions": 20,
                "max_single_position": 0.07,
            },
            "risk_level": RiskLevel.HIGH,
            "time_horizon": TimeHorizon.MEDIUM_TERM,
            "expected_edge": "Bank NIMs expand 50-100bps during curve steepening episodes",
            "academic_support": "Adrian, Estrella & Shin (2019), Wheelock & Wohar (2009)",
        },
    }

    def __init__(self):
        """Initialize the strategy creator engine."""
        self.generated_strategies: list[StrategyHypothesis] = []

    def generate_macro_strategy(self, template_key: str) -> StrategyHypothesis:
        """
        Generate a strategy from one of the 6 macro-regime templates.

        Args:
            template_key: One of the MACRO_TEMPLATES keys, e.g. "rising_rates"

        Returns:
            StrategyHypothesis ready for backtesting or database storage

        Raises:
            ValueError: If template_key is not recognised
        """
        if template_key not in self.MACRO_TEMPLATES:
            valid = ", ".join(sorted(self.MACRO_TEMPLATES.keys()))
            raise ValueError(f"Unknown macro template: {template_key!r}. Valid templates: {valid}")

        tpl = self.MACRO_TEMPLATES[template_key]

        hypothesis = StrategyHypothesis(
            name=tpl["name"],
            description=tpl["description"],
            category=StrategyCategory.MACRO,
            generation_method=StrategyGenerationMethod.REGIME_BASED,
            entry_rules={
                "macro_trigger": tpl["macro_trigger"],
                **tpl["entry_rules"],
            },
            exit_rules=tpl["exit_rules"],
            screening_criteria=tpl["screening_criteria"],
            position_sizing=tpl["position_sizing"],
            expected_edge_source=tpl["expected_edge"],
            expected_risk_level=tpl["risk_level"],
            expected_capacity="large",
            rationale=(
                f"Macro-regime strategy triggered by {tpl['macro_trigger']['indicator']}. "
                f"{tpl['description']}"
            ),
            academic_support=tpl.get("academic_support"),
        )

        self.generated_strategies.append(hypothesis)
        return hypothesis

    def list_macro_templates(self) -> list[dict[str, str]]:
        """Return a summary of available macro-regime strategy templates."""
        return [
            {
                "key": key,
                "name": tpl["name"],
                "description": tpl["description"],
                "trigger": tpl["macro_trigger"]["condition"],
                "risk_level": tpl["risk_level"].value,
            }
            for key, tpl in self.MACRO_TEMPLATES.items()
        ]

    def generate_factor_combination_strategy(
        self,
        factors: list[str],
        combination_method: str = "intersection",
        factor_weights: dict[str, float] = None,
    ) -> StrategyHypothesis:
        """
        Generate strategy by combining multiple factors.

        Args:
            factors: List of factor codes to combine
            combination_method: How to combine (intersection, union, weighted)
            factor_weights: Weights for each factor if using weighted method

        Returns:
            StrategyHypothesis for the combined factor strategy
        """
        # Validate factors
        valid_factors = [f for f in factors if f in self.FACTORS]
        if len(valid_factors) < 2:
            raise ValueError("Need at least 2 valid factors to combine")

        # Get factor definitions
        factor_defs = [self.FACTORS[f] for f in valid_factors]

        # Create strategy name
        factor_names = [f.name for f in factor_defs]
        name = f"Multi-Factor: {' + '.join(factor_names)}"

        # Estimate expected premium (conservative - assume 50% of sum)
        _expected_premium = sum(f.expected_premium for f in factor_defs) * 0.5

        # Build entry rules
        entry_rules = {"method": combination_method, "factors": {}, "logic": ""}

        if combination_method == "intersection":
            # Stock must be in top quintile of ALL factors
            for f in factor_defs:
                entry_rules["factors"][f.code] = {"min_percentile": 0.80}
            entry_rules["logic"] = "Stock must rank in top 20% for ALL factors"

        elif combination_method == "union":
            # Stock must be in top quintile of ANY factor
            for f in factor_defs:
                entry_rules["factors"][f.code] = {"min_percentile": 0.80}
            entry_rules["logic"] = "Stock must rank in top 20% for at least one factor"

        elif combination_method == "weighted":
            # Weighted average of factor scores
            weights = factor_weights or {f.code: 1.0 / len(factor_defs) for f in factor_defs}
            for f in factor_defs:
                entry_rules["factors"][f.code] = {
                    "weight": weights.get(f.code, 1.0 / len(factor_defs))
                }
            entry_rules["logic"] = "Weighted average factor score in top 20%"

        # Build exit rules
        exit_rules = {
            "rebalance": "monthly",
            "exit_condition": "Factor score falls below median",
            "stop_loss": None,  # Factor strategies typically don't use stops
        }

        # Build screening criteria
        data_reqs = set()
        for f in factor_defs:
            data_reqs.update(f.data_requirements)

        screening_criteria = {
            "universe": "sp500",
            "min_market_cap": 1000000000,
            "min_liquidity": "high",
            "data_requirements": list(data_reqs),
        }

        # Position sizing
        position_sizing = {
            "method": "equal_weight",
            "max_positions": 50,
            "min_positions": 20,
            "max_single_position": 0.05,
        }

        # Determine risk level based on factors
        if "low_volatility" in valid_factors:
            risk_level = RiskLevel.MODERATE
        elif "momentum" in valid_factors and "size" in valid_factors:
            risk_level = RiskLevel.HIGH
        else:
            risk_level = RiskLevel.MODERATE

        hypothesis = StrategyHypothesis(
            name=name,
            description=f"Multi-factor strategy combining {', '.join(factor_names)} using {combination_method} approach",
            category=StrategyCategory.MULTI_FACTOR,
            generation_method=StrategyGenerationMethod.FACTOR_COMBINATION,
            entry_rules=entry_rules,
            exit_rules=exit_rules,
            screening_criteria=screening_criteria,
            position_sizing=position_sizing,
            expected_edge_source=f"Factor premiums from {', '.join(factor_names)}",
            expected_risk_level=risk_level,
            expected_capacity="large",
            rationale=f"""This strategy combines {len(factor_defs)} well-documented factors
            that have shown persistent risk-adjusted returns. The combination approach
            ({combination_method}) helps diversify factor timing risk while maintaining
            exposure to multiple sources of alpha.""",
            academic_support="Fama-French, Carhart, AQR Factor Research",
            similar_strategies=[s.name for s in factor_defs],
        )

        self.generated_strategies.append(hypothesis)
        return hypothesis

    def generate_anomaly_strategy(
        self, anomaly: str, enhancement: str = None
    ) -> StrategyHypothesis:
        """
        Generate strategy to exploit a known market anomaly.

        Args:
            anomaly: Anomaly key to exploit
            enhancement: Optional enhancement (e.g., add factor filter)

        Returns:
            StrategyHypothesis for the anomaly strategy
        """
        if anomaly not in self.ANOMALIES:
            raise ValueError(f"Unknown anomaly: {anomaly}")

        anomaly_def = self.ANOMALIES[anomaly]

        # Format name
        name = f"Anomaly: {anomaly.replace('_', ' ').title()}"
        if enhancement:
            name += f" + {enhancement.title()}"

        # Build strategy based on anomaly type
        if anomaly == "january_effect":
            entry_rules = {
                "timing": "Enter late December (last week)",
                "universe": "small_cap",
                "conditions": ["Market cap < $2B", "Positive earnings last year"],
            }
            exit_rules = {"timing": "Exit late January", "stop_loss": "10%"}
            _time_horizon = TimeHorizon.SHORT_TERM

        elif anomaly == "sell_in_may":
            entry_rules = {
                "timing": "Be fully invested November-April",
                "timing_exit": "Reduce exposure May-October",
                "alternative": "Rotate to bonds/cash May-October",
            }
            exit_rules = {"timing": "Seasonal rotation"}
            _time_horizon = TimeHorizon.MEDIUM_TERM

        elif anomaly == "post_earnings_drift":
            entry_rules = {
                "event": "Earnings announcement",
                "condition": "Surprise > 5%",
                "timing": "Enter within 2 days of announcement",
                "direction": "Same as surprise direction",
            }
            exit_rules = {"timing": "Hold 60-90 days", "stop_loss": "10%"}
            _time_horizon = TimeHorizon.SHORT_TERM

        elif anomaly == "insider_buying":
            entry_rules = {
                "event": "Form 4 filing",
                "condition": "Multiple insiders buying",
                "min_amount": "$100,000 aggregate",
                "exclude": "Exclude option exercises",
            }
            exit_rules = {"timing": "Hold 6-12 months", "stop_loss": "15%"}
            _time_horizon = TimeHorizon.MEDIUM_TERM

        else:
            # Generic anomaly rules
            entry_rules = {"condition": anomaly_def["implementation"]}
            exit_rules = {"condition": "Anomaly condition no longer met"}
            _time_horizon = TimeHorizon.MEDIUM_TERM

        # Add enhancement if specified
        if enhancement == "quality":
            entry_rules["quality_filter"] = "ROE > 15%, Low accruals"
        elif enhancement == "momentum":
            entry_rules["momentum_filter"] = "12-month return > 0"
        elif enhancement == "value":
            entry_rules["value_filter"] = "P/E < sector median"

        screening_criteria = {"universe": "sp500", "liquidity": "high"}

        position_sizing = {
            "method": "equal_weight",
            "max_positions": 30,
            "max_single_position": 0.05,
        }

        hypothesis = StrategyHypothesis(
            name=name,
            description=f"Strategy exploiting the {anomaly.replace('_', ' ')} anomaly",
            category=StrategyCategory.EVENT_DRIVEN
            if "earnings" in anomaly or "insider" in anomaly
            else StrategyCategory.QUANTITATIVE,
            generation_method=StrategyGenerationMethod.ANOMALY_EXPLOITATION,
            entry_rules=entry_rules,
            exit_rules=exit_rules,
            screening_criteria=screening_criteria,
            position_sizing=position_sizing,
            expected_edge_source=anomaly_def["description"],
            expected_risk_level=RiskLevel.HIGH,
            expected_capacity="medium",
            rationale=f"""This strategy exploits the {anomaly.replace("_", " ")} anomaly,
            which has been documented in academic literature. The anomaly persists due to
            behavioral biases and institutional constraints.""",
            academic_support="Various academic papers documenting the anomaly",
        )

        self.generated_strategies.append(hypothesis)
        return hypothesis

    def generate_regime_strategy(
        self, regime_indicator: str, bull_strategy: dict[str, Any], bear_strategy: dict[str, Any]
    ) -> StrategyHypothesis:
        """
        Generate a regime-switching strategy.

        Args:
            regime_indicator: What determines regime (e.g., "vix", "trend", "macro")
            bull_strategy: Strategy rules for bull regime
            bear_strategy: Strategy rules for bear regime

        Returns:
            StrategyHypothesis for regime-switching strategy
        """
        name = f"Regime Switching: {regime_indicator.title()}-Based"

        entry_rules = {
            "regime_detection": {
                "indicator": regime_indicator,
                "thresholds": {
                    "bull": "indicator shows positive environment",
                    "bear": "indicator shows negative environment",
                },
            },
            "bull_regime": bull_strategy,
            "bear_regime": bear_strategy,
        }

        exit_rules = {
            "regime_change": "Switch strategy when regime changes",
            "transition": "Gradual transition over 1 week",
        }

        screening_criteria = {"universe": "etf_multi_asset", "rebalance": "daily_check"}

        position_sizing = {"method": "regime_dependent", "bull_exposure": 1.0, "bear_exposure": 0.5}

        hypothesis = StrategyHypothesis(
            name=name,
            description=f"Adapts portfolio based on {regime_indicator} regime indicator",
            category=StrategyCategory.MACRO,
            generation_method=StrategyGenerationMethod.REGIME_BASED,
            entry_rules=entry_rules,
            exit_rules=exit_rules,
            screening_criteria=screening_criteria,
            position_sizing=position_sizing,
            expected_edge_source=f"Regime adaptation using {regime_indicator}",
            expected_risk_level=RiskLevel.MODERATE,
            expected_capacity="large",
            rationale=f"""This strategy adapts to market conditions using {regime_indicator}
            as the regime indicator. By adjusting exposure based on the environment,
            it aims to capture upside while protecting during downturns.""",
        )

        self.generated_strategies.append(hypothesis)
        return hypothesis

    def mutate_strategy_rules(
        self, base_strategy: dict[str, Any], mutations: list[str]
    ) -> StrategyHypothesis:
        """
        Create new strategy by mutating existing strategy rules.

        Args:
            base_strategy: Base strategy definition
            mutations: List of mutations to apply

        Returns:
            StrategyHypothesis with mutated rules
        """
        name = f"Mutated: {base_strategy.get('name', 'Unknown')} - {', '.join(mutations)}"

        entry_rules = dict(base_strategy.get("entry_rules", {}))
        exit_rules = dict(base_strategy.get("exit_rules", {}))

        # Apply mutations
        for mutation in mutations:
            if mutation == "tighter_stops":
                exit_rules["stop_loss"] = "5% (was 10%)"
            elif mutation == "wider_stops":
                exit_rules["stop_loss"] = "20% (was 10%)"
            elif mutation == "faster_rebalance":
                exit_rules["rebalance"] = "weekly (was monthly)"
            elif mutation == "slower_rebalance":
                exit_rules["rebalance"] = "quarterly (was monthly)"
            elif mutation == "add_momentum_filter":
                entry_rules["momentum_filter"] = "Price above 200-day MA"
            elif mutation == "add_quality_filter":
                entry_rules["quality_filter"] = "ROE > 15%"
            elif mutation == "concentrate_positions":
                base_strategy["max_positions"] = 10
            elif mutation == "diversify_positions":
                base_strategy["max_positions"] = 100

        hypothesis = StrategyHypothesis(
            name=name,
            description=f"Modified version of {base_strategy.get('name', 'base strategy')} with {', '.join(mutations)}",
            category=base_strategy.get("category", StrategyCategory.QUANTITATIVE),
            generation_method=StrategyGenerationMethod.RULES_MUTATION,
            entry_rules=entry_rules,
            exit_rules=exit_rules,
            screening_criteria=base_strategy.get("screening_criteria", {}),
            position_sizing=base_strategy.get("position_sizing", {}),
            expected_edge_source=base_strategy.get("edge_source", "Modified rules"),
            expected_risk_level=base_strategy.get("risk_level", RiskLevel.MODERATE),
            expected_capacity="medium",
            rationale=f"Testing if modifications ({', '.join(mutations)}) improve the base strategy",
            similar_strategies=[base_strategy.get("name", "base")],
        )

        self.generated_strategies.append(hypothesis)
        return hypothesis

    def to_strategy_dict(self, hypothesis: StrategyHypothesis) -> dict[str, Any]:
        """Convert hypothesis to dictionary for database storage."""
        return {
            "name": hypothesis.name,
            "slug": hypothesis.name.lower().replace(" ", "-").replace(":", "").replace("+", "and"),
            "description": hypothesis.description,
            "category": hypothesis.category,
            "risk_level": hypothesis.expected_risk_level,
            "entry_rules": hypothesis.entry_rules,
            "exit_rules": hypothesis.exit_rules,
            "screening_criteria": hypothesis.screening_criteria,
            "position_sizing_rules": hypothesis.position_sizing,
            "computation_complexity": "high"
            if hypothesis.generation_method == StrategyGenerationMethod.ML_DISCOVERED
            else "medium",
            "is_verified": False,
            "author": "Strategy Creator Agent",
            "source": f"Generated via {hypothesis.generation_method.value}",
        }


# ============================================================================
# SMOLAGENTS TOOLS FOR STRATEGY CREATION
# ============================================================================


@tool
def list_available_factors() -> str:
    """
    List all available investment factors that can be combined into strategies.
    Returns descriptions and expected premiums for each factor.
    """
    engine = StrategyCreatorEngine()

    lines = ["# Available Investment Factors\n"]
    for code, factor in engine.FACTORS.items():
        lines.append(f"## {factor.name} ({factor.code})")
        lines.append(f"- **Calculation:** {factor.calculation}")
        lines.append(f"- **Description:** {factor.long_description}")
        lines.append(f"- **Expected Premium:** {factor.expected_premium:.1%}")
        lines.append(f"- **Typical Rebalance:** {factor.typical_rebalance}")
        lines.append(f"- **Data Requirements:** {', '.join(factor.data_requirements)}")
        lines.append("")

    return "\n".join(lines)


@tool
def list_market_anomalies() -> str:
    """
    List known market anomalies that can be exploited for strategy creation.
    Returns descriptions and implementation guidance.
    """
    engine = StrategyCreatorEngine()

    lines = ["# Known Market Anomalies\n"]
    for name, anomaly in engine.ANOMALIES.items():
        lines.append(f"## {name.replace('_', ' ').title()}")
        lines.append(f"- **Description:** {anomaly['description']}")
        lines.append(f"- **Implementation:** {anomaly['implementation']}")
        if anomaly["historical_premium"]:
            lines.append(f"- **Historical Premium:** {anomaly['historical_premium']:.1%}")
        lines.append("")

    return "\n".join(lines)


@tool
def create_multi_factor_strategy(
    factors: list[str], combination_method: str = "intersection"
) -> dict:
    """
    Create a new multi-factor investment strategy by combining factors.

    Args:
        factors: List of factor codes to combine (e.g., ["value", "momentum", "quality"])
        combination_method: How to combine factors - "intersection" (must pass all),
                          "union" (pass any), or "weighted" (weighted average)

    Returns:
        Strategy hypothesis with full rules and rationale
    """
    engine = StrategyCreatorEngine()

    try:
        hypothesis = engine.generate_factor_combination_strategy(
            factors=factors, combination_method=combination_method
        )

        return {
            "status": "success",
            "strategy": {
                "name": hypothesis.name,
                "description": hypothesis.description,
                "category": hypothesis.category.value,
                "entry_rules": hypothesis.entry_rules,
                "exit_rules": hypothesis.exit_rules,
                "screening_criteria": hypothesis.screening_criteria,
                "position_sizing": hypothesis.position_sizing,
                "expected_edge": hypothesis.expected_edge_source,
                "risk_level": hypothesis.expected_risk_level.value,
                "rationale": hypothesis.rationale,
            },
            "next_steps": [
                "Backtest the strategy over historical data",
                "Validate with out-of-sample testing",
                "Check for data-snooping bias",
                "Estimate transaction costs impact",
            ],
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


@tool
def create_anomaly_strategy(anomaly: str, enhancement: str = None) -> dict:
    """
    Create a strategy to exploit a known market anomaly.

    Args:
        anomaly: Anomaly to exploit (e.g., "january_effect", "post_earnings_drift", "insider_buying")
        enhancement: Optional enhancement filter ("quality", "momentum", "value")

    Returns:
        Strategy hypothesis with rules for exploiting the anomaly
    """
    engine = StrategyCreatorEngine()

    try:
        hypothesis = engine.generate_anomaly_strategy(anomaly=anomaly, enhancement=enhancement)

        return {
            "status": "success",
            "strategy": {
                "name": hypothesis.name,
                "description": hypothesis.description,
                "category": hypothesis.category.value,
                "entry_rules": hypothesis.entry_rules,
                "exit_rules": hypothesis.exit_rules,
                "expected_edge": hypothesis.expected_edge_source,
                "risk_level": hypothesis.expected_risk_level.value,
                "rationale": hypothesis.rationale,
            },
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


@tool
def create_regime_strategy(
    regime_indicator: str, bull_allocation: dict, bear_allocation: dict
) -> dict:
    """
    Create a regime-switching strategy that adapts to market conditions.

    Args:
        regime_indicator: What determines regime ("vix", "trend", "macro")
        bull_allocation: Asset allocation for bull regime (e.g., {"stocks": 0.8, "bonds": 0.2})
        bear_allocation: Asset allocation for bear regime (e.g., {"stocks": 0.3, "bonds": 0.7})

    Returns:
        Strategy hypothesis with regime-switching rules
    """
    engine = StrategyCreatorEngine()

    hypothesis = engine.generate_regime_strategy(
        regime_indicator=regime_indicator,
        bull_strategy=bull_allocation,
        bear_strategy=bear_allocation,
    )

    return {
        "status": "success",
        "strategy": {
            "name": hypothesis.name,
            "description": hypothesis.description,
            "entry_rules": hypothesis.entry_rules,
            "exit_rules": hypothesis.exit_rules,
            "risk_level": hypothesis.expected_risk_level.value,
            "rationale": hypothesis.rationale,
        },
    }


@tool
def suggest_strategy_improvements(
    strategy_name: str, current_sharpe: float, current_drawdown: float
) -> str:
    """
    Suggest improvements for an existing strategy based on its performance.

    Args:
        strategy_name: Name of the strategy to improve
        current_sharpe: Current Sharpe ratio
        current_drawdown: Current maximum drawdown (as positive number, e.g., 0.25 for 25%)

    Returns:
        Suggestions for improving the strategy
    """
    suggestions = []

    # Sharpe-based suggestions
    if current_sharpe < 0.3:
        suggestions.append("**Critical: Very low Sharpe ratio**")
        suggestions.append("- Consider adding quality factor filter (ROE > 15%)")
        suggestions.append("- Add momentum filter (price above 200-day MA)")
        suggestions.append("- Review entry timing - may be entering at poor times")
        suggestions.append("- Consider reducing position concentration")
    elif current_sharpe < 0.5:
        suggestions.append("**Moderate Sharpe ratio - room for improvement**")
        suggestions.append("- Test tighter screening criteria")
        suggestions.append("- Consider adding complementary factor exposure")
        suggestions.append("- Review exit rules - may be exiting too early/late")

    # Drawdown-based suggestions
    if current_drawdown > 0.30:
        suggestions.append("\n**High drawdown detected**")
        suggestions.append("- Implement volatility targeting (scale down in high vol)")
        suggestions.append("- Add tail risk hedges (put spreads)")
        suggestions.append("- Consider regime-based position sizing")
        suggestions.append("- Test earlier stop-losses or trailing stops")
    elif current_drawdown > 0.20:
        suggestions.append("\n**Moderate drawdown**")
        suggestions.append("- Consider adding low-volatility filter")
        suggestions.append("- Test sector diversification requirements")

    # General suggestions
    suggestions.append("\n**General Improvements**")
    suggestions.append("- Backtest with transaction costs (0.1% per trade)")
    suggestions.append("- Test on out-of-sample data")
    suggestions.append("- Check for factor exposure overlap with market beta")
    suggestions.append("- Consider tax efficiency (lower turnover)")

    return "\n".join(suggestions)


@tool
def generate_strategy_ideas(market_outlook: str, risk_appetite: str, focus_area: str = None) -> str:
    """
    Generate new strategy ideas based on market outlook and preferences.

    Args:
        market_outlook: Current market view ("bullish", "bearish", "neutral", "uncertain")
        risk_appetite: Risk preference ("conservative", "moderate", "aggressive")
        focus_area: Optional focus (e.g., "income", "growth", "defensive")

    Returns:
        List of strategy ideas with rationale
    """
    ideas = []

    if market_outlook == "bullish":
        ideas.append("## Bullish Market Ideas\n")
        if risk_appetite == "aggressive":
            ideas.append("1. **Momentum + Small Cap Factor Combo**")
            ideas.append("   - Combine momentum (12-1 month) with small cap exposure")
            ideas.append("   - Expected to outperform in strong bull markets")
            ideas.append("   - Higher volatility but potentially higher returns")
            ideas.append("")
            ideas.append("2. **Leveraged Trend Following**")
            ideas.append("   - 1.5x exposure when above 200-day MA")
            ideas.append("   - Cash when below 200-day MA")
            ideas.append("")
        else:
            ideas.append("1. **Quality + Momentum**")
            ideas.append("   - High quality companies with positive momentum")
            ideas.append("   - Captures upside with some downside protection")
            ideas.append("")
            ideas.append("2. **Dividend Growth + Momentum**")
            ideas.append("   - Dividend growers with positive price momentum")
            ideas.append("   - Income + growth potential")

    elif market_outlook == "bearish":
        ideas.append("## Bearish Market Ideas\n")
        ideas.append("1. **Low Volatility + Quality**")
        ideas.append("   - Low beta stocks with high profitability")
        ideas.append("   - Historically outperforms in downturns")
        ideas.append("")
        ideas.append("2. **Defensive Sector Rotation**")
        ideas.append("   - Overweight Consumer Staples, Utilities, Healthcare")
        ideas.append("   - Underweight Cyclicals")
        ideas.append("")
        ideas.append("3. **VIX-Based Hedging**")
        ideas.append("   - Increase cash/bonds when VIX > 25")
        ideas.append("   - Add put protection in high-risk periods")

    elif market_outlook == "uncertain":
        ideas.append("## Uncertain Market Ideas\n")
        ideas.append("1. **Multi-Factor Diversification**")
        ideas.append("   - Equal weight: Value, Momentum, Quality, Low Vol")
        ideas.append("   - Reduces single-factor risk")
        ideas.append("")
        ideas.append("2. **Risk Parity Allocation**")
        ideas.append("   - Allocate by risk contribution, not capital")
        ideas.append("   - More stable returns across environments")
        ideas.append("")
        ideas.append("3. **Volatility Targeting**")
        ideas.append("   - Target constant 10% volatility")
        ideas.append("   - Scale exposure based on realized vol")

    if focus_area == "income":
        ideas.append("\n## Income-Focused Additions\n")
        ideas.append("- Add dividend yield screen (>3%)")
        ideas.append("- Include covered call overlay for extra income")
        ideas.append("- Consider preferred stocks allocation")

    elif focus_area == "growth":
        ideas.append("\n## Growth-Focused Additions\n")
        ideas.append("- Tilt toward high revenue growth (>20%)")
        ideas.append("- Include disruptive technology exposure")
        ideas.append("- Consider small/mid cap growth tilt")

    return "\n".join(ideas)


@tool
def list_macro_strategy_templates() -> str:
    """
    List available macro-regime strategy templates that use live economic data.
    Returns template names, triggers, and risk levels.
    """
    engine = StrategyCreatorEngine()
    templates = engine.list_macro_templates()

    lines = ["# Macro-Regime Strategy Templates\n"]
    for tpl in templates:
        lines.append(f"## {tpl['name']} (`{tpl['key']}`)")
        lines.append(f"- **Trigger:** {tpl['trigger']}")
        lines.append(f"- **Risk Level:** {tpl['risk_level']}")
        lines.append(f"- **Description:** {tpl['description']}")
        lines.append("")

    return "\n".join(lines)


@tool
def create_macro_strategy(template_key: str) -> dict:
    """
    Create a macro-regime investment strategy from a template.

    Available templates: rising_rates, recession_hedge, inflation_protection,
    rate_cut_beneficiary, global_diversification, yield_curve_steepener.

    Args:
        template_key: Template to instantiate

    Returns:
        Strategy hypothesis with macro-driven rules
    """
    engine = StrategyCreatorEngine()

    try:
        hypothesis = engine.generate_macro_strategy(template_key)
        return {
            "status": "success",
            "strategy": {
                "name": hypothesis.name,
                "description": hypothesis.description,
                "category": hypothesis.category.value,
                "entry_rules": hypothesis.entry_rules,
                "exit_rules": hypothesis.exit_rules,
                "screening_criteria": hypothesis.screening_criteria,
                "position_sizing": hypothesis.position_sizing,
                "expected_edge": hypothesis.expected_edge_source,
                "risk_level": hypothesis.expected_risk_level.value,
                "rationale": hypothesis.rationale,
                "academic_support": hypothesis.academic_support,
            },
            "next_steps": [
                "Fetch current macro data via MacroDataService",
                "Verify macro trigger condition is active",
                "Backtest over historical regime periods",
                "Paper-trade before live deployment",
            ],
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def create_strategy_creator_agent() -> CodeAgent:
    """Create the Strategy Creator Agent with all tools."""

    model = ApiModel(model_id=config.LLM_MODEL, token=config.HF_TOKEN)

    agent = CodeAgent(
        tools=[
            list_available_factors,
            list_market_anomalies,
            create_multi_factor_strategy,
            create_anomaly_strategy,
            create_regime_strategy,
            suggest_strategy_improvements,
            generate_strategy_ideas,
            list_macro_strategy_templates,
            create_macro_strategy,
        ],
        model=model,
        name="StrategyCreatorAgent",
        description="""Expert investment strategy creation agent that generates
        new investment strategies by combining factors, exploiting anomalies,
        and adapting to market regimes. Can also improve existing strategies.""",
    )

    return agent
