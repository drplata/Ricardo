# API Zone — CLAUDE.md

> **75 files · ~270K tokens** — FastAPI application entry point, routes, schemas, middleware.

## Structure

```
src/api/
├── main.py              # FastAPI app creation, middleware stack, router includes
├── dependencies.py      # Dependency injection (get_db, get_current_user, etc.)
├── error_codes.py       # Centralized error code constants
├── error_responses.py   # Standard error response factories
├── pagination.py        # Cursor & offset pagination helpers
├── rate_limit.py        # slowapi rate-limit config
├── webhook_server.py    # Stripe webhook receiver
├── middleware/           # SmartTrailingSlashMiddleware, SafeJSONResponse, CORS
├── routes/              # 48 route modules (all under /api/v1/)
└── schemas/             # 16 Pydantic schema files (request/response models)
```

## Route Registration Pattern

```python
# ALWAYS use add_api_route to handle both /path and /path/ (avoids 307→405 on CORS)
router = APIRouter(prefix="/api/v1/portfolios", tags=["portfolios"])
router.add_api_route("", create_portfolio, methods=["POST"])
router.add_api_route("/{portfolio_id}", get_portfolio, methods=["GET"])
```

## Key Routes (48 modules in routes/)

| Module | Prefix | Purpose |
|--------|--------|---------|
| `auth.py` | `/api/v1/auth` | Login, register, refresh, TOTP 2FA |
| `portfolios.py` | `/api/v1/portfolios` | Portfolio CRUD, rebalance |
| `analysis.py` | `/api/v1/analysis` | Deep analysis, stock metrics |
| `trading.py` | `/api/v1/trading` | Paper trading orders |
| `billing.py` | `/api/v1/billing` | Subscription management |
| `strategies.py` | `/api/v1/strategies` | 87 investment strategies |
| `admin.py` | `/api/v1/admin` | Admin panel routes |
| `health.py` | `/api/v1/health` | Health check + detailed status |
| `websocket.py` | `/api/v1/ws` | WebSocket for real-time analysis |

## Schemas (16 files in schemas/)

Pydantic v2 models mirroring frontend `types/api.ts`. Each schema file corresponds to a domain:
`user_schemas.py`, `portfolio_schemas.py`, `billing_schemas.py`, `trade_schemas.py`, `strategy_schemas.py`, `analysis_response_schemas.py`, `alert_schemas.py`, `analytics_schemas.py`, `broker_schemas.py`, `chat_schemas.py`, `compliance_schemas.py`, `market_schemas.py`, `misc_schemas.py`, `options_schemas.py`, `base_schemas.py`.

## Middleware Stack (order matters)

1. `SmartTrailingSlashMiddleware` — normalize trailing slashes
2. CORS — allow configured origins
3. `slowapi` rate limiter — per-IP, per-endpoint
4. Sentry integration — 10% transaction sampling
5. `SafeJSONResponse` — handles `inf`/`nan`/`Decimal`

## Rules

- **Routes are thin**: Validate input → call service → return response. No business logic.
- **All routes under `/api/v1/`** — never create routes outside this prefix.
- **Use `add_api_route`** not `@router.get()` for dual-slash compatibility.
- **Auth dependency**: Most routes use `current_user: User = Depends(get_current_user)`.
- **Rate limits**: 100/min standard, 20/min analysis, 30/min trading.
- **Schema naming**: `{Entity}Request` for input, `{Entity}Response` for output.
