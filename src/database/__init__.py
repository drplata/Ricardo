"""
Database Module

Provides database connectivity, ORM models, and session management.
"""

# API Key & Export Job models (Batch 2f — DB persistence)
# Import AI models for compliance storage and provider configuration
# Admin panel models (§7 Admin Dashboard)
from .admin_models import (
    AnnouncementBanner,
    PlatformConfig,
    SystemAlertModel,
)
from .ai_models import (
    AIProvider,
    AIProviderConfig,
    AIRequestType,
    AIResponse,
    ComplianceAuditLog,
    ComplianceCategory,
    ComplianceEventType,
)
from .alert_models import (
    AlertDelivery,
    AlertStatus,
    AlertTriggerLog,
    AlertType,
    UserAlert,
)
from .api_key_models import DataExportJob, UserApiKey

# Import billing_models BEFORE models to resolve relationship dependencies
# models.py references Subscription from billing_models.py
from .billing_models import (
    ComputeCredit,
    CreditPurchase,
    CreditTransaction,
    DiscountApplication,
    Payment,
    Subscription,
    SubscriptionTier,
)
from .connection import (
    Base,
    Session,
    SessionLocal,
    drop_db,
    engine,
    get_db_session,
    get_session,
    init_db,
)

# API Cost Tracking (BF-4 Admin Cost Dashboard)
from .cost_models import ApiCostTracking

# Custom strategy & KPI models (§1 Custom Strategy Creator, §2 Affiliate Links)
from .custom_strategy_models import (
    CustomStrategy,
    KPICategory,
    KPIDefinition,
    KPIOperator,
    StrategyBookRecommendation,
    StrategyKPISelection,
)

# Data provider field mapping models (§4 Multi-Provider Data Architecture)
from .data_provider_models import (
    CanonicalField,
    DataProvider,
    DataProviderName,
    FieldCategory,
    FieldDataType,
    ProviderFieldMapping,
)
from .models import (
    AnalysisResult,
    AnalysisType,
    AuditLog,
    Investment,
    RiskTolerance,
    StockData,
    StockStrategyAlignment,
    SystemConfig,
    User,
    UserPortfolio,
    Watchlist,
    WatchlistStock,
)

# Query helpers with eager loading (prevents N+1 queries)
from .query_helpers import (
    get_analyses_by_ticker,
    get_investments_by_portfolio,
    get_investments_by_ticker,
    get_portfolio_by_id,
    get_portfolio_with_owner,
    get_portfolios_batch,
    get_portfolios_with_strategy,
    get_recent_analyses,
    get_strategies_by_risk_level,
    get_strategy_with_preferences,
    get_user_by_id,
    get_user_portfolios,
    get_user_strategy_preferences,
    get_user_watchlists,
    get_user_with_all_data,
    get_user_with_portfolios,
    get_user_with_watchlists,
    get_users_batch,
    get_watchlist_by_id,
)

# Signal Distribution (BF-3 WhatsApp Integration)
from .signal_distribution_models import (
    SignalDistributionList,
    SignalDistributionMember,
    SignalSend,
)

# Import strategy_models BEFORE models to resolve relationship dependencies
# models.py references InvestmentStrategy from strategy_models.py
from .strategy_models import (
    AssetClass,
    Factor,
    InvestmentStrategy,
    MarketCondition,
    RiskLevel,
    StrategyBacktest,
    StrategyCategory,
    StrategyPerformance,
    StrategySignal,
    TimeHorizon,
    UserStrategyPreference,
)

__all__ = [
    # Connection
    "Base",
    "engine",
    "SessionLocal",
    "Session",
    "get_session",
    "get_db_session",
    "init_db",
    "drop_db",
    # Strategy Models (must be registered before models that reference them)
    "InvestmentStrategy",
    "StrategyCategory",
    "RiskLevel",
    "TimeHorizon",
    "MarketCondition",
    "Factor",
    "AssetClass",
    "StrategyPerformance",
    "StrategyBacktest",
    "UserStrategyPreference",
    "StrategySignal",
    # Billing Models (must be registered before models that reference them)
    "Subscription",
    "SubscriptionTier",
    "ComputeCredit",
    "Payment",
    "CreditPurchase",
    "CreditTransaction",
    "DiscountApplication",
    # AI Models (compliance, cost tracking)
    "AIResponse",
    "AIProviderConfig",
    "ComplianceAuditLog",
    "AIProvider",
    "AIRequestType",
    "ComplianceEventType",
    "ComplianceCategory",
    # Data Provider Mapping Models (§4)
    "DataProvider",
    "DataProviderName",
    "CanonicalField",
    "FieldCategory",
    "FieldDataType",
    "ProviderFieldMapping",
    # Admin Panel Models (§7)
    "SystemAlertModel",
    "PlatformConfig",
    "AnnouncementBanner",
    # Custom Strategy & KPI Models (§1, §2)
    "KPIDefinition",
    "KPICategory",
    "KPIOperator",
    "CustomStrategy",
    "StrategyKPISelection",
    "StrategyBookRecommendation",
    # Alert Models
    "UserAlert",
    "AlertTriggerLog",
    "AlertType",
    "AlertStatus",
    "AlertDelivery",
    # Core Models
    "User",
    "UserPortfolio",
    "Investment",
    "Watchlist",
    "WatchlistStock",
    "AnalysisResult",
    "StockData",
    "SystemConfig",
    "AuditLog",
    "StockStrategyAlignment",
    # API Cost Tracking (BF-4)
    "ApiCostTracking",
    # Signal Distribution (BF-3)
    "SignalDistributionList",
    "SignalDistributionMember",
    "SignalSend",
    # API Key & Export Job Models
    "UserApiKey",
    "DataExportJob",
    # Enums
    "RiskTolerance",
    "AnalysisType",
    # Query Helpers (use these to prevent N+1 queries)
    "get_user_by_id",
    "get_user_with_portfolios",
    "get_user_with_watchlists",
    "get_user_with_all_data",
    "get_portfolio_by_id",
    "get_portfolio_with_owner",
    "get_user_portfolios",
    "get_portfolios_with_strategy",
    "get_investments_by_portfolio",
    "get_investments_by_ticker",
    "get_watchlist_by_id",
    "get_user_watchlists",
    "get_strategy_with_preferences",
    "get_user_strategy_preferences",
    "get_strategies_by_risk_level",
    "get_recent_analyses",
    "get_analyses_by_ticker",
    "get_users_batch",
    "get_portfolios_batch",
]
