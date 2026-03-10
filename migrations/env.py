"""
Alembic Migration Environment

Configures database connection and migration behavior.
Supports both SQLite (development) and PostgreSQL (production).
"""

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Load environment variables
from dotenv import load_dotenv

env_file = project_root / ".env"
if env_file.exists():
    load_dotenv(env_file)

# Import models for autogenerate support
from src.database.connection import Base, DATABASE_URL
from src.database.models import (
    User,
    UserPortfolio,
    Investment,
    Watchlist,
    WatchlistStock,
    AnalysisResult,
    StockData,
    SystemConfig,
    StockValuation,
    StockStrategyAlignment,
    ValuationHistory,
    AuditLog,
    SystemSetting,
)
from src.database.billing_models import (
    SubscriptionTier,
    Subscription,
    ComputeCredit,
    CreditTransaction,
    CreditPurchase,
    Payment,
    PromotionalDiscount,
    DiscountApplication,
    BillingMetrics,
)

# Try importing AI models if they exist
try:
    from src.database.ai_models import (
        AIResponse,
        AIProviderConfig,
        ComplianceAuditLog,
        LLMResponseCache,
        LLMProviderHealthLog,
    )
except ImportError:
    pass

# Admin panel models (§7 Admin Dashboard)
try:
    from src.database.admin_models import (
        SystemAlertModel,
        PlatformConfig,
        AnnouncementBanner,
    )
except ImportError:
    pass

# Custom strategy & KPI models (§1 Custom Strategy Creator, §2 Affiliate)
try:
    from src.database.custom_strategy_models import (
        KPIDefinition,
        CustomStrategy,
        StrategyKPISelection,
        StrategyBookRecommendation,
    )
except ImportError:
    pass

# Strategy models
try:
    from src.database.strategy_models import (
        InvestmentStrategy,
        Factor,
        AssetClass,
        StrategyPerformance,
        StrategyBacktest,
        UserStrategyPreference,
        StrategySignal,
    )
except ImportError:
    pass

# Broker models
try:
    from src.database.broker_models import (
        BrokerConnection,
        PaperTradingAccount,
        PaperTradingPosition,
        PaperTradingOrder,
        SyncedPosition,
        RebalancePreferences,
        RebalanceAction,
    )
except ImportError:
    pass

# Ops models
try:
    from src.database.ops_models import (
        OperationIncident,
        PerformanceMetric,
        CodeIssue,
        FeatureRecommendation,
        ModelOptimization,
        AIAnalysisReport,
        RecommendationImpact,
        AnalysisTask,
        AppNotification,
        SchedulerSettings,
    )
except ImportError:
    pass

# Analytics models
try:
    from src.database.analytics_models import ChartState, SupportResistanceCache
except ImportError:
    pass

# News models
try:
    from src.database.news_models import NewsSignalCache, NewsAlert
except ImportError:
    pass

# Data provider models
try:
    from src.database.data_provider_models import (
        DataProvider,
        CanonicalField,
        ProviderFieldMapping,
    )
except ImportError:
    pass

# Alembic Config object
config = context.config

# Configure logging from alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Set target metadata for autogenerate
target_metadata = Base.metadata


# Override database URL from environment
def get_url():
    """Get database URL from environment."""
    return os.environ.get("DATABASE_URL", DATABASE_URL)


def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well. By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.
    """
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.
    """
    configuration = config.get_section(config.config_ini_section)
    configuration["sqlalchemy.url"] = get_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            # Include specific schemas if using PostgreSQL
            # include_schemas=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
