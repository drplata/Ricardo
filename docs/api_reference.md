# API Reference — Strategy Investor

**Version:** 7.1.0
**Last Updated:** March 3, 2026

## Live Documentation

The primary API reference is auto-generated from source code and available at:

- **Swagger UI:** <https://api.strategy-investor.com/docs>
- **ReDoc:** <https://api.strategy-investor.com/redoc>
- **OpenAPI JSON:** <https://api.strategy-investor.com/openapi.json>

These interactive docs are always in sync with the deployed API and include
request/response schemas, example payloads, and authentication requirements.

---

## REST API Route Groups

All routes are prefixed with `/api/v1/` unless noted otherwise.

| Group | Prefix | Description | Auth |
|-------|--------|-------------|------|
| **Auth** | `/auth` | Login, register, refresh, logout, password reset, 2FA | Partial |
| **Users** | `/users` | Profile, preferences, account management | ✅ |
| **Portfolios** | `/portfolios` | CRUD portfolios, positions, AI analysis, rebalancing | ✅ |
| **Strategies** | `/strategies` | Strategy explorer, recommendations, alignments | ✅ |
| **Custom Strategies** | `/strategies/custom` | User-created strategies, KPI picker, community publish | ✅ |
| **Analysis** | `/analysis` | Deep stock analysis (fundamental + technical + sentiment) | ✅ |
| **Market** | `/market` | Quotes, overview, indices, historical data, search | ✅ |
| **Market Movers** | `/market-movers` | Gainers, losers, most active stocks, sector performance, sector heatmap | ✅ |
| **Stock Compare** | `/market` | Side-by-side comparison of 2-5 stocks (profiles, metrics, normalized prices) | ✅ |
| **Calendars** | `/calendars` | Earnings, dividends, IPO, and economic event calendars | ✅ |
| **Alerts** | `/alerts` | User-defined price, news, and technical indicator alerts (12 types: price above/below, % change, news keyword, RSI, MACD, SMA, Bollinger) with configurable delivery and indicator parameters | ✅ |
| **Macro** | `/macro` | FRED dashboard, international indicators (EU/UK/JP/CN), current rates, regime classification, provider health | ✅ |
| **Robo-Advisor** | `/robo-advisor` | Adaptive regime-based analysis, rebalancing, history, user preferences | ✅ |
| **Watchlist** | `/watchlist` | Watchlist CRUD, price alerts | ✅ |
| **Analytics** | `/analytics` | Advanced technical indicators, support/resistance, chart states | ✅ |
| **News** | `/news` | Market news, AI signals, sentiment comparison, alerts | ✅ |
| **Broker** | `/broker` | SnapTrade Connection Portal, provider listing, callback confirm, order placement, positions | ✅ |
| **Trading** | `/trading` | Paper trading engine, order history | ✅ |
| **Billing** | `/billing` | Subscription tiers, credits, payments, Stripe checkout | ✅ |
| **Options** | `/options` | Black-Scholes pricing, Greeks, strategy builder | ✅ |
| **Crypto** | `/crypto` | Market overview, top assets, categories, on-chain data | ✅ |
| **Tax** | `/tax` | Tax-loss harvesting opportunities, wash sale tracking | ✅ |
| **Reports** | `/reports` | PDF/Excel/CSV export of analyses and portfolios | ✅ |
| **Admin** | `/admin` | System alerts, platform config, user management | Admin |
| **AI Committee** | `/committee` | Multi-agent debate panel for investment decisions | ✅ |
| **AI Professor** | `/professor` | In-context financial concept explanations | ✅ |
| **WebSocket** | `/ws` | Real-time price updates, portfolio notifications | ✅ |
| **Webhooks** | `/webhook`, `/broker/webhook` | Stripe, SnapTrade webhook receivers | Signature |
| **Content** | `/content` | Static content (features, FAQs, learn topics, docs, credit packages, pricing) | None |
| **Health** | `/health` | Readiness probe | None |

---

## Authentication

All authenticated endpoints require a JWT bearer token:

```
Authorization: Bearer <access_token>
```

Tokens are obtained via `POST /api/v1/auth/login` and refreshed via
`POST /api/v1/auth/refresh`. Tokens are blacklisted on logout via Redis.

---

## Internal Modules (Agent Layer)

The backend also includes an internal agent-based analysis layer (not directly
exposed as REST endpoints but invoked by the analysis service):

### Agents (`src/agents/`)
- **Director** — Orchestrates multi-agent workflows; `convene_committee()` for debates
- **AssetFinder** — Identifies investment opportunities matching strategy criteria
- **Fundamental Analyst** — DCF, DDM, Comparable, Residual Income valuations
- **Technical Analyst** — 14 indicators, trend detection, support/resistance
- **Sentiment Scout** — News sentiment scoring and panic-mode detection
- **Risk Manager** — VaR, CVaR, Sharpe, Sortino, portfolio risk assessment

### Macro Data Pipeline (`src/services/`)
- **MacroDataService** — Unified interface over FRED + DBnomics with automatic failover (FRED primary for US, DBnomics primary for international)
- **DBnomicsClient** — Client for DBnomics open API (61+ data providers: ECB, BOE, Eurostat, IMF, OECD)
- **FREDClient** — Client for Federal Reserve Economic Data (US rates, CPI, VIX, yield curve, employment)

### Adaptive Robo-Advisor (`src/services/`, `src/models/`)
- **AdaptiveStrategyService** — Orchestrates regime detection → strategy selection → allocation computation → rebalance planning
- **RLPortfolioOptimizer** — PPO-based portfolio optimization with A2C/DDPG ensemble fallback per regime
- **StateBuilder** — Constructs RL state matrix from OHLCV, portfolio context, regime indicators, technical features, macro indicators (fed rate, inflation, yield spread, VIX, credit spread, unemployment)
- **RewardFunctions** — Configurable reward components (Sharpe, Sortino, max drawdown penalty, transaction costs, ESG bonus) with dynamic risk-free rate from MacroDataService
- **RLTrainingService** — Train-test-trade pipeline with chronological splitting, model versioning, benchmark comparison

### Tools (`src/tools/`)
- **Data Fetcher** — FMP (primary) → Polygon → Tiingo → yfinance (4-provider failover) market data
- **Financial Ratios** — P/E, D/E, ROE, Current Ratio, etc.
- **Valuation Models** — DCF, DDM, Comparable, Residual Income, Monte Carlo
- **Technical Indicators** — SMA, EMA, Bollinger, RSI, MACD, etc.
- **Sentiment Analyzer** — TextBlob + AI-powered news analysis
- **Search Tools** — DuckDuckGo web search for news gathering

---

## Rate Limits

| Endpoint Group | Limit |
|---------------|-------|
| General API | 60 req/min per user |
| Auth (login) | 5 req/min per IP |
| AI Analysis | 10 req/min per user |
| WebSocket | 5 connections per user |

Rate limit headers (`X-RateLimit-Limit`, `X-RateLimit-Remaining`,
`X-RateLimit-Reset`) are included in all responses.

---

## Pagination (R4)

List endpoints use unified pagination via `PaginationParams` dependency:

```
GET /api/v1/strategies?page=1&page_size=20
```

Response envelope:
```json
{
  "items": [...],
  "total": 87,
  "page": 1,
  "page_size": 20,
  "pages": 5
}
```

Applied to: strategies, portfolios, watchlists, news, trading history, admin users, custom strategies.

---

## Response Models (R6)

88 endpoints (44% of total) have explicit `response_model=` declarations with Pydantic
schemas defined in `src/api/schemas/` (16 domain-specific modules, ~90 response model
classes). This ensures auto-generated OpenAPI docs include typed response examples.
