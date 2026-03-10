# Services Zone — CLAUDE.md

> **66 files · ~372K tokens** — Business logic layer between API routes and database.

## Purpose

Every service encapsulates domain logic for a feature. Routes call services; services call the database layer and external APIs. **Never put business logic in routes.**

## Key Services by Domain

| Domain | Files | Notes |
|--------|-------|-------|
| **AI/LLM** | `unified_ai_service.py`, `gemini_service.py`, `claude_service.py`, `grok_service.py` | 3-provider failover chain with circuit breakers. `UnifiedAIService` is the orchestrator. |
| **Data Providers** | `data_provider_router.py`, `fmp_client.py`, `polygon_client.py`, `tiingo_client.py`, `data_providers.py`, `data_normalizer.py` | FMP→Polygon→Tiingo→yfinance failover. `DataProviderRouter` selects provider. |
| **Analysis** | `analysis_service.py`, `fundamental_cache.py`, `finbert_service.py` | Deep analysis orchestration, caching layer, NLP sentiment. |
| **Trading** | `paper_trading_engine.py`, `order_lifecycle.py`, `position_service.py`, `portfolio_sync_service.py` | Paper trading only (info platform, no real broker). |
| **Billing** | `billing_service.py`, `stripe_service.py`, `webhook_handler.py`, `credit_costs.py` | Stripe integration. `webhook_handler.py` processes Stripe events. |
| **Compliance** | `compliance_service.py`, `compliance_audit_bridge.py`, `jurisdiction_service.py`, `gdpr_deletion_service.py`, `tax_harvesting_service.py` | GDPR data export/deletion, jurisdiction feature gates. |
| **Notifications** | `notifications_service.py`, `email_service.py`, `whatsapp_service.py`, `alert_service.py`, `ai_ops_notification_service.py` | Multi-channel alerts. |
| **Market Data** | `market_data.py`, `market_service.py`, `news_service.py`, `news_signal_service.py`, `crypto_service.py`, `options_service.py`, `currency_service.py`, `macro_data_service.py` | Read-only market info endpoints. |
| **Strategy** | `strategy_alignment.py`, `strategy_signal_service.py`, `adaptive_strategy_service.py`, `signal_distribution_service.py` | Strategy-stock alignment scoring, signals. |

## Patterns

```python
# Services use the config singleton and logger
from src.config.settings import config
from src.utils.logger import get_logger
logger = get_logger(__name__)

# Services receive db_session via dependency injection from routes
async def get_portfolio(db: AsyncSession, user_id: int) -> Portfolio: ...

# External API calls use httpx with circuit breakers
from src.core.resilience import circuit_breaker
```

## Rules

- **Absolute imports only**: `from src.services.fmp_client import FMPClient` ✅
- **No direct route logic**: Services must not import `Request`, `Response`, or `APIRouter`.
- **All external I/O must have timeouts** and be wrapped in try/except.
- **Use `Decimal` for financial calculations**, never bare `float` arithmetic.
- **Ruff format + check** must pass before commit.
