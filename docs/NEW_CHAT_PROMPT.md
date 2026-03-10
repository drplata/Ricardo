# New Chat Session — Handoff Prompt

> **Purpose:** Copy this entire document as the first message in a new chat session to provide full context for continuing development.

---

## Project Context

You are working on **Strategy Investor** — a multi-agent AI robo-advisor built with:

- **Backend:** Python 3.13, FastAPI 0.115, PostgreSQL 16, Redis 7, Celery, SQLAlchemy, Alembic
- **Frontend:** Next.js 15.5.12, TypeScript (strict), Tailwind CSS, shadcn/ui, Recharts
- **AI:** Google Gemini (primary), Anthropic Claude (secondary), xAI Grok (tertiary) via `UnifiedAIService` with circuit-breaker failover
- **Data Providers (4-level failover):** FMP (primary, 300 req/min) → Polygon (secondary) → Tiingo (tertiary) → yfinance (fallback). **No Alpha Vantage for market data. No CoinGecko.** Alpha Vantage is used ONLY for news (free tier).
- **Broker:** SnapTrade API for live trading + Paper Trading adapter
- **Deployment:** VPS at `strategy-investor.com` (72.61.16.40), systemd service `strategy-investor-api`, GitHub Actions CI/CD
- **Tests:** 6,864 backend (81% coverage), 2,334 frontend (84.21% coverage)
- **Live URL:** <https://strategy-investor.com>

## Workspace Location

```
/Users/ricardogarciagallego/Desktop/Investment app/robo-advisor/
```

## VPS Access

```bash
# SSH credentials are stored in the team password manager — do NOT commit passwords to Git
ssh root@strategy-investor.com
```

## Current State

- **CI/CD:** All 7 GitHub Actions jobs green (Lint, Frontend, Test, Build, Security, E2E, Deploy)
- **Sentry:** 0 unresolved issues
- **Git:** `main` branch, everything committed and pushed
- **Production:** Running on VPS with `strategy-investor-api.service`

## What Exists (DO NOT re-implement)

### Backend Features
- Multi-agent AI analysis (Director, AssetFinder, FundamentalAnalyst, TechnicalAnalyst, SentimentScout, RiskManager, AI Committee)
- 6 valuation models: DCF, DDM, Comparable Analysis, Residual Income, EPV, Monte Carlo
- Full broker integration (SnapTrade): OAuth, portfolio sync, checked order flow, batch orders, options, crypto, fractional shares
- Autonomous rebalancing agent with 3 modes (manual, semi-auto, full-auto)
- Tax-loss harvesting with 30-day wash sale tracking
- News service (Finnhub, Alpha Vantage news, Yahoo/Google RSS, DuckDuckGo)
- SEC EDGAR integration (filings, insider transactions, institutional holdings)
- FRED economic indicators
- Custom strategy creator with KPI picker
- Community strategies (publish, browse, view counts)
- AI Professor (one-shot concept explanations — NOT conversational)
- Options pricing (Black-Scholes, Greeks)
- Crypto service (exists but uses MOCK data — needs wiring to real APIs)
- Billing (Stripe integration, credit system)
- i18n (English, Spanish, French, German, Portuguese)

### Frontend Features
- All authenticated pages with sidebar + mobile drawer layout
- Dashboard, Analysis, Analytics (advanced with drawing tools), Portfolios, Trading, Watchlist, Strategies, Strategy Explorer, Community, Crypto, Options, Tax, News, Learn, Reports, Alerts, Admin, Billing, API Keys, Broker
- Recharts-based charts: Candlestick, Line, Area, Volume, Sub-indicators, Comparison, Allocation Donut
- Custom Canvas charts: S&P 500 sparkline, sector allocation
- Pattern detection (11 patterns), drawing tools (trendline, horizontal, fibonacci)
- **No "Expert" vs "Simple" chart mode exists** — this needs to be built
- **No conversational AI chat** — only the AI Professor modal (one-shot)

## What Needs to Be Built (REQUIREMENTS_V8.md)

Full requirements are in `docs/REQUIREMENTS_V8.md`. Key phases:

### Phase I — Multi-Asset Expansion & Valuation Framework
- Audit and extend data provider coverage per asset class
- **Asset-class-specific valuation:** You CANNOT DCF crypto — crypto needs NVT, Stock-to-Flow, Metcalfe's Law. ETFs need NAV analysis. Forex needs PPP/IRP.
- `ValuationModelRegistry` mapping asset_class → applicable models
- Wire `CryptoService` to real APIs (Polygon/Tiingo/yfinance support crypto)

### Phase J — Strategy Matching & Parametrisation
- Parametrised strategies (users tune parameters via sliders/dropdowns)
- AI-powered strategy recommendation engine
- **AI Professor must show ratio ranges** (e.g., "P/E in tech is typically 20-40") — not just definitions

### Phase K — Chart Rework
- Add Expert/Simple chart mode toggle
- **Simple charts:** Clean line/area, NO technical indicators, NO drawing tools
- **Expert charts:** Full candlestick, ALL indicators, drawing tools, pattern detection
- **Technical indicators ONLY in Expert mode**
- Consider migrating Expert charts to TradingView Lightweight Charts for performance

### Phase L — Competitive Feature Alignment
- Most competitive features ALREADY EXIST (TLH, rebalancing, risk profiling, fractional, options, crypto)
- This is NOT B2B / multi-tenant — individual retail investors only
- Focus: Community investing extension (performance tracking, copy strategy, ratings, leaderboard)
- Remaining gaps: DRIP, recurring investments, ESG scoring

### Phase M — Frontend ↔ Backend Alignment
- Wire crypto page to real data (currently mock)
- Surface SEC EDGAR data and FRED indicators on frontend
- Wire entry/exit zones to Expert charts
- Verify all pages use real data (not placeholders)

### Phase N — New Features
- **N.1 AI Portfolio Assistant:** Conversational chat (slide-out panel), multi-turn, context-aware, conversation history. COEXISTS with AI Professor (both remain).
- **N.2 Community Trading via Messaging:** Leaders share trade signals via WhatsApp/Telegram/Signal. Message contains deep-link. Followers click link → pre-filled order form → normal trade flow. NOT auto-execution. `community_signals` + `signal_follows` DB tables. Optional Telegram bot.
- **N.3 Stress Testing:** Historical scenario replay (2008, 2020, 2022), custom scenario builder, factor stress testing. **Calculations in Python (NumPy/Pandas) or Julia** (PyJulia bridge) — whatever is most efficient. Performance budget: <5s for 30-position portfolio.
- **N.4 Architecture Validation:** Known-answer tests for all new models, per-asset-class failover chains, performance budgets, reversible Alembic migrations.

## Key Corrections to Keep in Mind

1. **Data providers are ONLY:** FMP, Polygon, Tiingo, yfinance. Nothing else for market data.
2. **Crypto has no external API connected** — `crypto_service.py` uses mock data and needs to be wired.
3. **Broker availability** should NOT always be visible — show it on demand or in strategy description.
4. **Chart modes don't exist yet** — both expert and simple need to be built as a toggle.
5. **We are NOT B2B / multi-tenant.** Individual retail investors only.
6. **AI Professor is NOT a chat** — it's a one-shot modal for concept explanations.
7. **The architecture doc (02-architecture.md)** still references Streamlit in its diagram — all Streamlit was removed.

## Documentation

| Document | Location | Description |
|----------|----------|-------------|
| Requirements v7.0 (production) | `docs/requirements/README.md` | 14-module current spec |
| Requirements v8.0 (new phases) | `docs/REQUIREMENTS_V8.md` | Phases I–N (this work) |
| Implementation Plan (A–H) | `docs/IMPLEMENTATION_PLAN.md` | Completed implementation phases |
| Architecture | `docs/architecture.md` | System overview |
| Data Dictionary | `docs/data_dictionary.md` | 66 database tables |
| API Reference | `docs/api_reference.md` | Endpoint quick-reference |
| API Consumer Guide | `docs/api_consumer_guide.md` | Developer quick-start with curl examples |
| User Guide | `docs/user_guide.md` | End-user feature walkthrough |
| Cache Architecture | `docs/cache_architecture.md` | 3-tier cache design (L1/L2/L3) |
| Consolidation Record | `docs/consolidation_record.md` | Valuation + resilience unification |
| ADRs (001–008) | `docs/adr/` | Architecture decision records |
| Production Status | `docs/PRODUCTION_STATUS.md` | Deployment health |
| Audit Reports | `docs/AUDIT_REPORT_2026-02-17.md` | Latest audit (older in audit_archive/) |

## Workflow

```
1. Read REQUIREMENTS_V8.md for the specific phase/item
2. Describe what you'll implement
3. I approve (or adjust)
4. Implement
5. Run tests
6. git commit -m "feat/fix: <description>"
7. Update relevant docs
8. Move to next item
```

## Start Here

Please begin by reading `docs/REQUIREMENTS_V8.md` and proposing which item to implement first from Phase I (highest priority tier).
