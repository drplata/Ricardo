# Database Zone — CLAUDE.md

> **25 files · ~68K tokens** — SQLAlchemy 2.0 ORM models, connection pool, query helpers.

## Structure

```
src/database/
├── connection.py              # Engine creation, session factory, pool config
├── query_helpers.py           # Common query patterns, pagination
├── models.py                  # Core tables: User, Portfolio, PortfolioStock, InvestmentStrategy, etc.
├── billing_models.py          # SubscriptionTier, Subscription, Invoice, Payment
├── broker_models.py           # BrokerConnection, PaperTradingPosition, PaperTradingOrder
├── alert_models.py            # UserAlert
├── analytics_models.py        # PageView, UserSession, FeatureUsage
├── ai_models.py               # AIConversation, AIMessage
├── api_key_models.py          # APIKey
├── chat_models.py             # ChatRoom, ChatMessage
├── community_models.py        # Post, Comment, Vote
├── cost_models.py             # APICostTracking
├── custom_strategy_models.py  # CustomStrategy
├── data_provider_models.py    # DataProvider, CanonicalField, ProviderFieldMapping
├── i18n_models.py             # Translation
├── news_models.py             # NewsArticle, SavedArticle
├── ops_models.py              # SystemHealth, DeploymentLog
├── rl_models.py               # RLModel, RLTrainingRun
├── robo_advisor_models.py     # RoboAdvisorProfile
├── sdlc_models.py             # SDLCMetric, CodeQualityReport
├── signal_distribution_models.py  # SignalDistribution, SignalSubscription
├── signal_models.py           # TradingSignal
├── strategy_models.py         # StrategyFactor, StrategyAssetClass, StockStrategyAlignment
└── admin_models.py            # AuditLog, SystemConfig
```

## 74 Tables (38 populated)

Key tables: `users`, `portfolios`, `portfolio_stocks`, `investment_strategies` (87 seeded), `strategy_factors` (220), `strategy_asset_classes` (312), `stock_strategy_alignments` (~1,512), `subscription_tiers`, `broker_connections`, `paper_trading_positions/orders`, `data_providers`, `canonical_fields`, `provider_field_mappings`, `api_cost_tracking`, `user_alerts`.

## Connection Pool Config

```python
# All env-configurable in src/database/connection.py
DB_POOL_SIZE=10, DB_MAX_OVERFLOW=20, DB_POOL_TIMEOUT=30, DB_POOL_RECYCLE=1800
# Always: pool_pre_ping=True
```

## Migrations

41 Alembic migrations in `migrations/versions/` (001 through 041_rl_models).

```bash
alembic revision --autogenerate -m "Description"
alembic upgrade head
```

## Rules

- **Always use Alembic** for schema changes — never raw SQL DDL.
- **Model files are grouped by domain** — add new tables to the appropriate `*_models.py`.
- **All relationships use `back_populates`** (not `backref`).
- **Cascades**: Set `cascade="all, delete-orphan"` for parent-child relationships.
- **Indexes**: Add indexes for any column used in WHERE/JOIN/ORDER BY.
- **JSON columns**: `Column(JSON)` stores dicts — frontend expects arrays → use converters.

## Known Gotcha

`subscription_tiers.features` is `Column(JSON)` storing `{"feature": True}`. Frontend expects `string[]`. Backend must use `_features_to_list()` converter.
