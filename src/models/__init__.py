"""
Valuation & Analysis Models Module

This module provides comprehensive models for equity analysis.

=== RECOMMENDED: New Unified Valuation Framework ===

The new unified valuation module (valuation.py) provides academically-grounded
models based on Damodaran's "Investment Valuation" and peer-reviewed research.

Usage:
    from src.models.valuation import ValuationEngine

    engine = ValuationEngine()
    result = engine.value_stock("AAPL")
    logger.info("Intrinsic Value: $%s", f"{result.composite_value:,.2f}")

Or use the model bridge for enhanced fundamental analysis:
    from src.models.model_bridge import EnhancedFundamentalAnalyst

    analyst = EnhancedFundamentalAnalyst()
    analysis = analyst.analyze("AAPL")

=== Legacy Models (Backward Compatibility) ===

Valuation Models:
- DCF (Discounted Cash Flow)
- DDM (Dividend Discount Model)
- Comparable Company Analysis
- Residual Income Model
- Monte Carlo Simulation

Advanced Analytics:
- Fama-French Factor Models
- Backtesting Engine
- ML Prediction Pipeline
- Market Regime Detection
- Black-Litterman Optimization
"""

# ============================================================================
# NEW: Unified Valuation Framework (Damodaran-based)
# ============================================================================
from .backtesting import (
    BacktestConfig,
    BacktestEngine,
    BacktestResult,
    MomentumStrategy,
    Order,
    Portfolio,
    Position,
    Strategy,
    Trade,
    backtest_momentum_strategy,
    compare_strategy_performance,
)
from .black_litterman import (
    BlackLittermanOptimizer,
    InvestorView,
    PortfolioWeights,
    ViewGenerator,
    create_relative_view_portfolio,
    optimize_portfolio_black_litterman,
)
from .comparable_analysis import (
    ComparableCompanyAnalysis,
    ComparableResult,
    PeerMetrics,
    comparable_analysis,  # Legacy function
)

# ============================================================================
# Legacy Models (for backward compatibility)
# ============================================================================
from .dcf_model import DCFModel, DCFResult
from .ddm_model import DDMResult, DDMVariant, DividendDiscountModel

# Advanced Models
from .factor_models import (
    FactorExposure,
    FactorModel,
    FactorModelAnalyzer,
    FactorModelResult,
    FamaFrenchDataLoader,
    analyze_stock_factors,
    compare_factor_exposures,
    get_factor_premiums,
)
from .ml_pipeline import (
    EnsemblePredictor,
    FeatureConfig,
    FeatureEngineer,
    MLPredictor,
    ModelResult,
    ModelType,
    PredictionTarget,
    train_ensemble_predictor,
    train_stock_predictor,
)

# Model Bridge for enhanced analysis
from .model_bridge import (
    EnhancedFundamentalAnalysis,
    EnhancedFundamentalAnalyst,
    analyze_stock,
    compare_to_peers,
    get_intrinsic_value,
)
from .monte_carlo import (
    MonteCarloResult,
    MonteCarloSimulation,
    PortfolioMonteCarloResult,
    PortfolioMonteCarloSimulation,
)
from .regime_detection import (
    HMMRegimeDetector,
    MarketRegime,
    RegimeHistory,
    RegimeState,
    RuleBasedRegimeDetector,
    detect_market_regime,
    get_regime_history,
)
from .residual_income import (
    ResidualIncomeModel,
    ResidualIncomeResult,
    calculate_residual_income,  # Legacy function
)
from .valuation import (
    EQUITY_RISK_PREMIUM,
    MAX_TERMINAL_GROWTH,
    CompanyData,
    ComparableValuation,
    CompositeValuation,
    CostOfCapital,
    DataFetcher,
    DCFValuation,
    DDMValuation,
    GrowthEstimator,
    ResidualIncomeValuation,
    ValuationEngine,
    ValuationResult,
)

__all__ = [
    # ========== NEW UNIFIED FRAMEWORK ==========
    # Valuation Engine
    "ValuationEngine",
    "CompanyData",
    "ValuationResult",
    "CompositeValuation",
    "DataFetcher",
    "CostOfCapital",
    "GrowthEstimator",
    # Individual Valuators
    "DCFValuation",
    "DDMValuation",
    "ComparableValuation",
    "ResidualIncomeValuation",
    # Constants
    "EQUITY_RISK_PREMIUM",
    "MAX_TERMINAL_GROWTH",
    # Model Bridge
    "EnhancedFundamentalAnalyst",
    "EnhancedFundamentalAnalysis",
    "analyze_stock",
    "get_intrinsic_value",
    "compare_to_peers",
    # ========== LEGACY MODELS ==========
    # DCF
    "DCFModel",
    "DCFResult",
    # DDM
    "DividendDiscountModel",
    "DDMResult",
    "DDMVariant",
    # Comparable Analysis
    "ComparableCompanyAnalysis",
    "ComparableResult",
    "PeerMetrics",
    "comparable_analysis",
    # Residual Income
    "ResidualIncomeModel",
    "ResidualIncomeResult",
    "calculate_residual_income",
    # Monte Carlo
    "MonteCarloSimulation",
    "MonteCarloResult",
    "PortfolioMonteCarloSimulation",
    "PortfolioMonteCarloResult",
    # Factor Models
    "FactorModel",
    "FactorExposure",
    "FactorModelResult",
    "FamaFrenchDataLoader",
    "FactorModelAnalyzer",
    "analyze_stock_factors",
    "compare_factor_exposures",
    "get_factor_premiums",
    # Backtesting
    "BacktestConfig",
    "BacktestResult",
    "BacktestEngine",
    "Strategy",
    "MomentumStrategy",
    "Portfolio",
    "Order",
    "Position",
    "Trade",
    "backtest_momentum_strategy",
    "compare_strategy_performance",
    # ML Pipeline
    "ModelType",
    "PredictionTarget",
    "FeatureConfig",
    "ModelResult",
    "FeatureEngineer",
    "MLPredictor",
    "EnsemblePredictor",
    "train_stock_predictor",
    "train_ensemble_predictor",
    # Regime Detection
    "MarketRegime",
    "RegimeState",
    "RegimeHistory",
    "RuleBasedRegimeDetector",
    "HMMRegimeDetector",
    "detect_market_regime",
    "get_regime_history",
    # Black-Litterman
    "InvestorView",
    "PortfolioWeights",
    "BlackLittermanOptimizer",
    "ViewGenerator",
    "optimize_portfolio_black_litterman",
    "create_relative_view_portfolio",
]
