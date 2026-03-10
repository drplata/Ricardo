# Strategy Investor — Claude Project Context

> **Last Updated**: March 8, 2026
> **Live**: strategy-investor.com | api.strategy-investor.com
> **Repo**: `rgarcia1991/Robo-advisor` (branch `main`)

## Quick Reference

| Layer | Stack | Version |
|-------|-------|---------|
| Backend | Python, FastAPI, SQLAlchemy 2, Uvicorn | 5.8.1 (`pyproject.toml`), Python 3.11+ (CI: 3.13) |
| Frontend | Next.js (static export), React, TypeScript | 5.3.0 (`package.json`), Next 15.5, React 18.3, TS 5.8 |
| Database | PostgreSQL 16, Redis 7 | 74 tables (38 populated), Alembic 46 migrations |
| State | Zustand (client), TanStack Query 5 (server) | |
| UI | Tailwind 3.4, framer-motion 11, Sonner toasts | "The Mercury Shift" v2.0 design system |
| AI | smolagents 1.24+, 11 agents, 3 LLM providers | Gemini → Claude → Grok failover chain |
| Tests | Pytest 9,582 / Jest 2,382 (82% cov) / Playwright 99 | CI threshold: 80% |
| Audit | 24-phase automated audit (`scripts/audit/run_audit.py`) | 7,516 lines, letter-graded health score |
| Error Tracking | Sentry SDK (FastAPI + Next.js) | |

- **Type Safety**: Zero `any` in production — 190+ typed exports in `types/api.ts`, 37 API namespace objects in `lib/api.ts`
- **Zero pre-existing test failures**. CI fully green.

## Architecture

```text
NGINX (SSL/Certbot) → Next.js Static (80/443) + FastAPI (8000/Uvicorn)
                        ↓                         ↓
                   48 static pages            PostgreSQL 16 + Redis
                   (output: 'export')              ↓
                                         FMP → Polygon → Tiingo → yfinance
                                         (4-level failover, circuit breakers)
```

### AI System

**11 Agents** (`src/agents/`): `director`, `fundamental_analyst`, `technical_analyst`, `sentiment_scout`, `risk_manager`, `asset_finder`, `rebalancing_agent`, `strategy_creator`, `strategy_selector`, `earnings_monitor`, `integration_monitor`. Agents share state via `Blackboard` pattern (`src/core/blackboard.py`). Multi-perspective debates via `convene_committee()`.

**AI Providers** (managed by `UnifiedAIService` with circuit breakers + response caching + cost tracking):
- Primary: Google Gemini 2.0 Flash (`gemini_service.py` via `httpx`)
- Secondary: Anthropic Claude (`claude_service.py` via SDK)
- Tertiary: xAI Grok (`grok_service.py` via `httpx`)
- Config: `DEFAULT_AI_PROVIDER=gemini`, `LLM_PROVIDER_PRIORITY=gemini,claude,grok`

**Data Providers** (`DataProviderRouter` with circuit breakers, DB-driven field mappings in `data_providers`/`canonical_fields`/`provider_field_mappings` tables):
- FMP (300 req/min) → Polygon → Tiingo → yfinance

### Middleware

- `SmartTrailingSlashMiddleware` — rewrites paths to avoid 307 redirects that strip Authorization on CORS
- `SafeJSONResponse` — handles `inf`/`nan`/`Decimal` that break standard JSON
- `slowapi` rate limiting — IP-based, per-endpoint (100/min standard, 20/min analysis, 30/min trading)
- CORS — `localhost:3000`, `localhost:5173`, `strategy-investor.com`, `robo-advisor.app` + subdomain regex
- Sentry — 10% transaction/profile sampling (`src/core/sentry.py`)

## File Structure

```text
robo-advisor/
├── src/
│   ├── agents/           # 11 AI agents
│   ├── api/routes/       # 38 route modules (all /api/v1/ prefix)
│   ├── auth/             # JWT (Argon2id), RBAC, sessions, TOTP 2FA
│   ├── config/           # Config class + Settings singleton
│   ├── core/             # blackboard, redis_pool, cache, sentry, portfolio_optimizer
│   ├── database/         # 20 files: models.py + billing_models, broker_models, alert_models, etc. + connection.py
│   ├── models/           # Financial models: DCF, DDM, comparable, residual_income, Monte Carlo, backtesting, ML, regime detection
│   ├── services/         # 55 service files (business logic layer)
│   ├── tasks/            # Background jobs: analysis, compliance, market, notification, portfolio
│   ├── tools/            # Agent tools: data_fetcher, indicators, sentiment, SEC EDGAR, registry
│   ├── type_definitions/ # Typed interfaces: agents.py, analysis.py, portfolio.py
│   └── utils/            # logger, formatters, validators, resilience, redis_cache, crypto
├── tests/                # 8 subdirs (test_agents/, test_api/, test_services/...) + 31 top-level test files
├── migrations/versions/  # 41 Alembic migrations (001 through 041_rl_models)
├── mcp_servers/          # financial_data_server.py (wraps DataProviderRouter)
├── scripts/              # 11 seed scripts + 21 admin/deploy tools
├── frontend/
│   ├── src/app/          # 48 page.tsx files (Next.js App Router)
│   ├── src/components/   # ~30 components + subdirs: ui/, charts/, analysis/, dashboard/, landing/
│   │   └── ui/           # EmptyState, LanguageSwitcher, Logo, PageTransition, Skeleton, ThemeToggle
│   ├── src/hooks/        # useAnnounce, useDeepAnalysisWS, useFocusTrap, useModalAccessibility, useStreaming, useWebSocket
│   ├── src/lib/          # api.ts (37 namespace objects), i18n.ts, utils.ts
│   └── src/types/api.ts  # 190+ typed exports (zero `any` in production)
└── docs/                 # architecture.md, api_reference.md, data_dictionary.md, requirements/
```

## Key Commands

```bash
# Backend
uvicorn src.api.main:app --reload --port 8000
ruff format src/ && ruff check src/      # MUST pass before push — CI enforces both
pytest -v                                 # All backend tests
pytest --cov=src --cov-report=xml         # With coverage

# Frontend (from frontend/ directory)
npm run dev                               # Dev server :3000
npm test                                  # All 2,382 tests
npm run build                             # Static export → out/
npm run lint                              # ESLint

# Production (VPS via systemd — no docker-compose in repo)
ssh -i ~/.ssh/id_ed25519_hostinger root@72.61.16.40   # SSH to VPS (key-based auth)
systemctl restart strategy-investor-api
journalctl -u strategy-investor-api -f
rsync -avz --delete -e "ssh -i ~/.ssh/id_ed25519_hostinger" frontend/out/ root@72.61.16.40:/var/www/html/
# fail2ban: if SSH refused, flush bans: nft flush set inet f2b-table addr-set-sshd

# Database
alembic revision --autogenerate -m "Description"
alembic upgrade head
sudo -u postgres psql roboadvisor         # On VPS

# Seed scripts (run in order for fresh DB)
python scripts/seed_minimal.py
python scripts/seed_strategies.py           # 87 strategies + join tables
python scripts/seed_kpis.py                 # 35 KPI definitions
python scripts/seed_provider_mappings.py    # 4 providers, 61 fields, 123 mappings
python scripts/seed_platform_config.py      # 34 platform + 16 system config entries
python scripts/seed_book_recommendations.py # 187 book recs across 87 strategies
python scripts/seed_app_defaults.py         # AI config, system settings, banners
python scripts/seed_origin_paragraphs.py    # Strategy intellectual heritage
python scripts/seed_strategy_parameters.py  # Strategy parameter definitions
# Also: seed_data.py (legacy), seed_fmp_simple.py (FMP quick seed)

# Cache refresh
python scripts/refresh_fundamental_cache.py
python scripts/refresh_universes.py
python scripts/refresh_alignments.py        # Also records strategy_performance snapshots
```

## Code Patterns

### Imports

```python
# Backend — ALWAYS absolute imports
from src.database.models import User
from src.database.billing_models import Subscription
from src.services.fmp_client import FMPClient
from src.config.settings import config       # Config() — direct attribute access
from src.config.settings import get_settings  # Settings singleton — for DI
from src.utils.logger import get_logger       # Note: logger.py, NOT logging.py
```

```typescript
// Frontend — @ alias (tsconfig paths)
import { portfolioApi, tradingApi } from '@/lib/api';  // 37 API namespace objects
import type { PortfolioResponse } from '@/types/api';   // 190+ typed exports
import { useAuth } from '@/hooks/useAuth';
import { toast } from 'sonner';                          // Notifications
```

### Two Config Objects (know which to use)

```python
config.GEMINI_API_KEY          # Direct attribute access (most services use this)
settings = get_settings()
settings.anthropic_api_key     # Property-based access (used in dependency injection)
```

### Route Registration

```python
# Use add_api_route to handle both /path and /path/ (avoids 405 errors)
router = APIRouter(prefix="/api/v1/portfolios", tags=["portfolios"])
router.add_api_route("", create_portfolio, methods=["POST"])
```

### Animation System (framer-motion)

`AuthenticatedLayout` wraps all authenticated page content in `<PageTransition>`. Components in `components/ui/PageTransition.tsx`:
- `PageTransition` — fade+slide on page load (applied globally via layout)
- `StaggerContainer` / `StaggerItem` — sequential reveal for lists/grids
- `FadeIn` — configurable delay/duration opacity animation
- `SlideIn` — directional slide from up/down/left/right with configurable distance
- `AnimatedCard` — hover lift (`y: -4`) + tap scale (`0.98`) for cards

### Design System ("The Mercury Shift" v2.0)

- **Colors**: HSL CSS variables — `--primary: 293 91% 28%` (Royal Aubergine `#720886`)
- **Fonts**: Inter (sans), Montserrat (headings), JetBrains Mono (code)
- **Tokens**: `bg-background`, `text-foreground`, `bg-card`, `border-border`, `text-muted-foreground`
- **Radius**: `--radius: 1rem` (16px base), `--radius-card: 1.25rem` (20px)
- **Dark mode**: `darkMode: "class"` in Tailwind config, toggled via `ThemeToggle` component
- **Shadows**: `shadow-card`, `shadow-card-hover`, `shadow-card-elevated` (custom in tailwind.config)
- **Chart colors**: `--chart-positive` (Signal Green #00C896), `--chart-negative` (red), `--chart-primary` (aubergine)
- **Animations**: `fade-in`, `slide-up`, `slide-down`, `scale-in`, `page-enter`, `float` (CSS keyframes in tailwind.config)

### Display Name Fallback

User greeting/sidebar: `display_name → name → email.split('@')[0] → "Investor"`

### Frontend Config (`next.config.js`)

- `output: 'export'` — static site, no SSR/API routes
- `trailingSlash: true` — required for static hosting
- `images.unoptimized: true` — required for export mode
- `removeConsole` in production (preserves `error`/`warn`)
- `@next/bundle-analyzer` via `ANALYZE=true`
- `NEXT_PUBLIC_APP_VERSION: '5.3.0'`

## Critical Rules

### DO

- Run `ruff format src/` before every commit (CI blocks on violations)
- Run `ruff check src/` — rules: E, F, W, I, UP; line-length=100
- Use `isinstance(x, int | float)` NOT `isinstance(x, (int, float))` — ruff UP038 enforced
- Add `@pytest.mark.timeout(10)` to tests with WebSockets/async loops/external I/O
- Patch deferred imports at source: `patch("src.services.foo.Bar")` not `patch("src.api.routes.module.Bar")`
- Use `create=True` when patching deferred imports not at module level
- Pin GitHub Actions to SHA (not tag)
- Use `??` (nullish coalescing) not `||` for numeric fields in TypeScript
- Guard `.toFixed()`/`.toLocaleString()` calls: `Number(v) || 0` before calling
- Use semantic design tokens (`bg-background`, `text-foreground`) not hardcoded colors (`bg-white`, `text-gray-*`)
- Always create Alembic migrations for schema changes (never raw SQL)
- Use service layer for business logic (routes → services → database, never direct queries in routes)

### DON'T

- Use relative imports in backend (`from ..models` → always `from src.database.models`)
- Use `print()` for logging (use `logger` from `src.utils.logger`)
- Mix `fetch`/`axios` in frontend (use `apiClient` from `@/lib/api`)
- Write tests using `client.websocket_connect()` with `while True` endpoints (Starlette deadlocks)
- Push without running `ruff format` (CI will fail and block all downstream jobs)
- Write string literals > 100 chars on one line (Ruff reformats)
- Commit `.env` files or hardcode credentials (all gitignored)
- Use `--amend` after pre-commit hook failure (hook modifies files — re-stage and NEW commit)

## Known Gotchas

### Billing Features Column(JSON)

DB `subscription_tiers.features` is `Column(JSON)` storing a Python dict `{"feature": true}`. Frontend expects `string[]`. Backend must use `_features_to_list()` converter. Frontend must guard with `Array.isArray()`.

### Alert Type Enum Mismatch

Two alert systems: DB `AlertType.pct_change` vs notifications `price_change_pct`. Solution: `_normalise_alert_type()` + `_ALERT_TYPE_ALIASES` dict in `src/api/routes/alerts.py`.

### Session Expiry RSC Payload

URL mismatch `/login` vs `/login/` serves raw RSC flight data. Fixed with 3 layers: API client trailing slash + Nginx 301 redirect + inline 401 catch in components.

### No docker-compose.yml

The repo has a multi-stage `Dockerfile` at the workspace root (`../Dockerfile`) but **no `docker-compose.yml`**. Backend runs via systemd on VPS, not Docker Compose. Local dev: run `uvicorn` directly + external PostgreSQL/Redis.

### MCP Config Location

`.vscode/mcp.json` lives at the **workspace root** (`/Investment app/.vscode/mcp.json`), NOT inside `robo-advisor/`. The `robo-advisor/.vscode/` only contains `settings.json`.

### Macro Dashboard Backend/Frontend Field Mismatch

Backend `_serialise_dashboard()` returns indicators with `current` field. Frontend `IndicatorEntry` expects `value`. Fixed by adding `value`/`date` aliases in backend + `Number(v) || 0` guards in frontend format functions. Always guard `.toFixed()` calls with `Number()`.

### SafeJSONResponse

Custom response class in API handles `inf`/`nan`/`Decimal` types that break standard `json.dumps()`.

## Testing

### Hang Prevention (CRITICAL)

```python
# Always timeout risky tests
@pytest.mark.timeout(10)
def test_websocket_flow(self): ...

# Never use websocket_connect with while-True endpoints — test coroutines directly
ws = AsyncMock()
await _run_deep_analysis_ws(ws, "AAPL", 1, force_refresh=False)

# Break infinite loops via mock side effects
call_count = 0
async def mock_sleep(seconds):
    nonlocal call_count; call_count += 1
    if call_count > 1: raise asyncio.CancelledError

# Patch deferred imports at SOURCE, not consumer
patch("src.services.analysis_service.AnalysisService")  # ✅
patch("src.api.routes.websocket.AnalysisService")        # ❌ AttributeError
```

### Key Test Fixtures (`tests/conftest.py`)

- `db_session` — PostgreSQL test session (auto-rollback)
- `test_client` — FastAPI TestClient
- `mock_fmp_client` — Mocked FMP API responses
- `test_user` — Sample user with auth tokens

### Frontend Testing

```bash
npm test                       # All 2,382 tests (73 suites)
npm run test:coverage          # With coverage report
npx jest dashboard billing     # Specific suites (positional args, not --testPathPattern)
```

## CI/CD Pipeline (v7.0)

`.github/workflows/ci-cd.yml` — triggers on push to `main`/`develop`, PRs. Skips doc-only changes. Python 3.13 + Node 22 in CI.

| # | Job | What it does |
|---|-----|-------------|
| 1 | **Lint & Type Check** | Ruff linter + formatter + MyPy (advisory) |
| 2 | **Test** | Pytest with PostgreSQL 16 + Redis 7 service containers |
| 3 | **Security Scan** | pip-audit + Trivy vulnerability scanner |
| 4 | **Frontend Quality** | ESLint + type check + Jest unit tests |
| 5 | **Build Frontend** | `npm ci && npm run build` → artifact upload |
| 6 | **E2E Smoke Tests** | Playwright against real stack (API + DB + Redis) |
| 7 | **Deploy** | Main only: SSH → git pull → pip install → alembic → restart → health check + auto-rollback |

Deploy gate: `vars.DEPLOY_ENABLED == 'true'` + GitHub environment `production`. Actions pinned to SHA. Concurrency: cancel-in-progress for non-main branches.

## MCP Servers

Config: `../.vscode/mcp.json` (workspace root, NOT inside robo-advisor)

| Server | Package | Purpose |
|--------|---------|---------|
| Stripe | `@stripe/mcp --tools=all` | Customers, subscriptions, invoices, refunds |
| Sentry | `@sentry/mcp-server` | Error search, issue details, resolution (org: `tbd-eu`) |
| PostgreSQL | `@modelcontextprotocol/server-postgres` | Read queries against `roboadvisor` DB |
| GitHub | `@modelcontextprotocol/server-github` | PRs, issues, repo files, code search |
| Redis | `@modelcontextprotocol/server-redis` | Cache keys, TTLs, flush |
| Financial Data | Custom `mcp_servers/financial_data_server.py` | Stock fundamentals, DCF, ratings, screener, provider health |

Custom MCP tools: `get_stock_fundamentals`, `get_bulk_fundamentals`, `get_valuation_data`, `get_dcf_value`, `get_analyst_ratings`, `get_financial_ratios`, `screen_stocks`, `get_provider_status`, `reset_provider_circuit`

## Database

**74 tables** (38 populated). Model files in `src/database/`: `models.py` (core), `billing_models.py`, `broker_models.py`, `alert_models.py`, `analytics_models.py`, `ai_models.py`, `chat_models.py`, `community_models.py`, `cost_models.py`, `custom_strategy_models.py`, `data_provider_models.py`, `news_models.py`, `ops_models.py`, `sdlc_models.py`, `signal_distribution_models.py`, `signal_models.py`, `strategy_models.py`, `admin_models.py`.

Key tables: `users`, `portfolios`, `portfolio_stocks`, `investment_strategies` (87 seeded), `strategy_factors` (220), `strategy_asset_classes` (312), `stock_strategy_alignments` (~1,512), `broker_connections`, `paper_trading_positions/orders`, `data_providers`, `canonical_fields`, `provider_field_mappings`, `signal_distribution_*`, `api_cost_tracking`, `user_alerts`.

Migrations: 46 files in `migrations/versions/` (001 through 046).

Pool config (all env-configurable): `DB_POOL_SIZE=10`, `DB_MAX_OVERFLOW=20`, `DB_POOL_TIMEOUT=30`, `DB_POOL_RECYCLE=1800`. Always `pool_pre_ping=True`.

## Credentials

All credentials, API keys, SSH passwords, and MCP access details are in `.claude.local.md` (gitignored). See that file for environment variables needed to run the application.
