# Requirements Specification — v8.0 (Phases I–N)

**Product:** Multi-Agent AI Robo-Advisor (Strategy Investor)
**Version:** 8.0.0
**Status:** Planned — New Feature Phases
**Created:** February 2026
**Extends:** [Requirements v7.0](requirements/README.md) and [Implementation Plan](IMPLEMENTATION_PLAN.md)
**Live URL:** <https://strategy-investor.com>

---

## Table of Contents

| Phase | Title | Priority |
|-------|-------|----------|
| **I** | [Multi-Asset Expansion & Valuation Framework](#phase-i--multi-asset-expansion--valuation-framework) | High |
| **J** | [Intelligent Strategy Matching & Parametrisation](#phase-j--intelligent-strategy-matching--parametrisation) | High |
| **K** | [Chart Rework (Expert & Simple)](#phase-k--chart-rework-expert--simple) | Medium |
| **L** | [Competitive Feature Alignment](#phase-l--competitive-feature-alignment) | Medium |
| **M** | [Frontend ↔ Backend Alignment](#phase-m--frontend--backend-alignment) | High |
| **N** | [New Features](#phase-n--new-features) | Medium |

---

## Current Data Provider Architecture

> **This is the ground truth.** Every requirement in Phases I–N must reference these providers; no others exist in the codebase.

| Provider | File | Tier | Rate Limit | Asset Coverage |
|----------|------|------|-----------|----------------|
| **FMP (Financial Modeling Prep)** | `src/services/fmp_client.py` | Primary | 300 req/min | Stocks, ETFs, indices, crypto (limited), forex, financial statements, DCF, analyst data, screener |
| **Polygon.io** | `src/services/polygon_client.py` | Secondary | Varies by plan | Stocks, ETFs, options, crypto, forex — ticker details, OHLCV aggregates, snapshots |
| **Tiingo** | `src/services/tiingo_client.py` | Tertiary | Varies | Stocks, ETFs, crypto — EOD prices, fundamentals, metadata |
| **yfinance** | `src/services/data_providers.py` | Fallback | Rate-limited (free) | Stocks, ETFs, mutual funds, crypto, forex — fundamentals, historical prices, dividends |
| **Unified Router** | `src/services/data_providers.py` → `DataProviderRouter` | Orchestrator | — | Failover chain: FMP → Polygon → Tiingo → yfinance |

### Additional Data Sources (Non-Market)

| Source | File | Data Type |
|--------|------|-----------|
| **Finnhub** | `src/services/news_service.py` | Market & company news |
| **Alpha Vantage** | `src/services/news_service.py` | News (free tier only — NOT used for market data) |
| **Yahoo Finance RSS** | `src/services/news_service.py` | News headlines |
| **Google News RSS** | `src/services/news_service.py` | News search |
| **MarketWatch / CNBC RSS** | `src/services/news_service.py` | News headlines |
| **DuckDuckGo Search** | `src/tools/search_tools.py` | Web search for sentiment |
| **FRED (Federal Reserve)** | `src/tools/alternative_data.py` | Economic indicators |
| **SEC EDGAR** | `src/tools/sec_edgar.py` | SEC filings, insider transactions, institutional holdings |

### AI Providers

| Provider | File | Role |
|----------|------|------|
| **Google Gemini** | `src/services/gemini_service.py` | Primary LLM |
| **Anthropic Claude** | `src/services/claude_service.py` | Secondary LLM |
| **xAI Grok** | `src/services/grok_service.py` | Tertiary LLM |
| **Unified AI Service** | `src/services/unified_ai_service.py` | Circuit-breaker failover chain |

---

## Phase I — Multi-Asset Expansion & Valuation Framework

### I.1 — Asset Class Data Coverage Audit

**Goal:** Verify and extend each data provider's asset class coverage so the app can reliably fetch data for stocks, ETFs, crypto, forex, and fixed income through the existing failover chain.

| # | Requirement | Priority |
|---|-------------|----------|
| I.1.1 | Audit FMP endpoints for: stocks ✅, ETFs ✅, crypto (limited), forex (limited), commodities, mutual funds. Document which endpoints return data for each asset class. | High |
| I.1.2 | Audit Polygon endpoints for: stocks ✅, ETFs ✅, options ✅, crypto ✅, forex ✅. Verify API key tier supports needed endpoints. | High |
| I.1.3 | Audit Tiingo endpoints for: stocks ✅, ETFs ✅, crypto ✅. Check IEX for real-time data. | Medium |
| I.1.4 | Audit yfinance for: stocks ✅, ETFs ✅, mutual funds ✅, crypto ✅, forex ✅, bonds, commodities. | Medium |
| I.1.5 | Update `DataProviderRouter` to route requests by `asset_class` — e.g., crypto requests may skip FMP and go directly to Polygon/Tiingo/yfinance if FMP's crypto coverage is insufficient. | High |
| I.1.6 | Add `asset_class` field to `DataProviderRouter.get_fundamentals()`, `get_price_history()`, `get_quote()` method signatures. | High |

### I.2 — Asset-Class-Specific Valuation Models

**Goal:** Each asset class must use appropriate valuation methodologies. You **cannot apply DCF to crypto** — crypto, forex, and fixed income each require their own fundamental analysis tools.

| # | Requirement | Priority |
|---|-------------|----------|
| I.2.1 | **Equity Valuation** (existing — verify complete): DCF ✅, DDM ✅, Comparable Analysis ✅, Residual Income ✅, EPV ✅. All in `src/models/valuation.py`. | Done |
| I.2.2 | **ETF Valuation**: Holdings-based NAV analysis, expense ratio comparison, tracking error vs benchmark, premium/discount to NAV, fund flow analysis. | High |
| I.2.3 | **Crypto Valuation**: Network Value to Transactions (NVT) ratio, Stock-to-Flow model, Metcalfe's Law (active addresses), hash rate analysis (PoW chains), staking yield analysis (PoS chains), market cap vs fully diluted valuation, circulating vs max supply ratio. | High |
| I.2.4 | **Forex Valuation**: Purchasing Power Parity (PPP), Interest Rate Parity (IRP), Balance of Payments model, Real Effective Exchange Rate (REER), carry trade yield analysis. | Medium |
| I.2.5 | **Fixed Income Valuation**: Yield to Maturity (YTM), duration & convexity, credit spread analysis, term structure modelling, callable/puttable bond valuation. | Low |
| I.2.6 | **Commodities Valuation**: Cost of carry model, supply/demand fundamentals, seasonal patterns, contango/backwardation analysis. | Low |
| I.2.7 | Create `ValuationModelRegistry` that maps `asset_class` → list of applicable models. The analysis endpoints must auto-select models based on the asset's class. | High |
| I.2.8 | Update `ValuationEngine.analyze()` to check `ValuationModelRegistry` and refuse to run inappropriate models (e.g., return an error if user requests DCF on a crypto asset). | High |

### I.3 — Crypto Service Production Readiness

**Goal:** Replace the mock data in `crypto_service.py` with real API data from existing providers.

| # | Requirement | Priority |
|---|-------------|----------|
| I.3.1 | Wire `CryptoService` to fetch real prices from Polygon/Tiingo/yfinance (all support crypto tickers like `X:BTCUSD`, `BTC-USD`). | High |
| I.3.2 | Implement on-chain metrics fetching where available (Polygon has some crypto metadata; supplement with free endpoints if needed). | Medium |
| I.3.3 | Add crypto-specific screening criteria to the Strategy model's `screening_criteria` JSON field: market cap rank, circulating supply %, network category, DeFi TVL. | Medium |
| I.3.4 | Connect crypto portfolio integration with SnapTrade (brokers that support crypto via SnapTrade). | Medium |

---

## Phase J — Intelligent Strategy Matching & Parametrisation

### J.1 — Parametrised Strategy Profiles

**Goal:** Strategies should expose configurable parameters that users can tune, rather than being fixed templates.

| # | Requirement | Priority |
|---|-------------|----------|
| J.1.1 | Add `parameters` JSON column to `Strategy` model (or extend existing `strategy_config`) with schema: `{ "param_name": { "type": "range\|select\|boolean", "default": <val>, "min": <val>, "max": <val>, "step": <val>, "options": [...], "description": "..." } }` | High |
| J.1.2 | Create `StrategyParameterPreset` model: `id, strategy_id, name, parameter_values (JSON), is_default (bool)`. Users can save their own presets. | Medium |
| J.1.3 | Seed default parameters for each strategy category. Example for "Value Investing": `{ "pe_max": {"type":"range","default":15,"min":5,"max":50}, "pb_max": {"type":"range","default":2,"min":0.5,"max":10}, "div_yield_min": {"type":"range","default":2,"min":0,"max":15}, "market_cap_min": {"type":"select","default":"mid","options":["micro","small","mid","large","mega"]} }` | High |
| J.1.4 | Frontend: Strategy detail page shows a "Customise Parameters" panel. Sliders for range params, dropdowns for select params, toggles for booleans. Live preview of how parameter changes affect screening results. | High |
| J.1.5 | Backtesting must accept parameter overrides: `POST /analytics/backtest` should accept optional `parameter_overrides: dict` that temporarily modify strategy criteria for the backtest run. | Medium |

### J.2 — AI-Powered Strategy Recommendation

**Goal:** Help users find the right strategy based on their profile, goals, and market conditions.

| # | Requirement | Priority |
|---|-------------|----------|
| J.2.1 | `POST /strategies/recommend` — accepts `{ risk_tolerance, investment_horizon, investment_goal, capital_amount, market_outlook }` and returns ranked strategy list with suitability scores (0–100). | High |
| J.2.2 | Suitability scoring algorithm: weighted match on `risk_level`, `time_horizon`, `category`, historical returns, max drawdown, Sharpe ratio. | High |
| J.2.3 | Frontend: "Strategy Finder" wizard — 4 questions → personalised strategy recommendations with suitability badges. | High |
| J.2.4 | Regime-aware recommendations: current market regime (from `RegimeDetector` in `src/models/regime_detection.py`) influences which strategies are highlighted. | Medium |

### J.3 — AI Professor Enhancements

**Goal:** The AI Professor should provide educational ratio ranges and parameter guidance, not just definitions.

| # | Requirement | Priority |
|---|-------------|----------|
| J.3.1 | When explaining a financial ratio (P/E, P/B, ROE, etc.), the AI Professor must include **typical value ranges** by sector/industry. Example: "A P/E ratio of 15 is generally considered average for the market. Technology companies typically range 20–40, while utilities range 10–18." | High |
| J.3.2 | When explaining strategy parameters, include guidance on what "good" vs "aggressive" vs "conservative" settings look like. | High |
| J.3.3 | Add a `ratio_ranges` reference data source (JSON or DB table) that the AI Professor prompt can reference for accuracy. Seed with ranges for at least: P/E, P/B, P/S, EV/EBITDA, ROE, ROA, ROIC, Debt/Equity, Current Ratio, Dividend Yield, Payout Ratio, Operating Margin, Free Cash Flow Yield. | Medium |
| J.3.4 | The AI Professor should be able to compare the user's portfolio or watchlist ratios against the ranges and flag outliers. | Medium |

---

## Phase K — Chart Rework (Expert & Simple)

> **Context:** The app currently uses Recharts for all charts. There are candlestick, line, area, volume, and sub-indicator chart components in `frontend/src/components/lazy-charts/`. There is also a custom Canvas-based chart set in `Charts.tsx`. The advanced analytics page (`/analytics/advanced`) has drawing tools, pattern detection, and chart state persistence. **There is no "expert" vs "simple" mode toggle currently** — this needs to be built.

### K.1 — Chart Mode Architecture

| # | Requirement | Priority |
|---|-------------|----------|
| K.1.1 | Add a **Chart Mode toggle** (Expert / Simple) to the analytics, analysis, strategy detail, and portfolio pages. Persist preference per user in `user_preferences` or localStorage. | High |
| K.1.2 | **Simple Charts**: Clean line/area charts only. No technical indicators, no drawing tools, no pattern detection. Show: price line, volume bars, time range selector (1D/1W/1M/3M/6M/1Y/5Y/ALL), basic tooltip with price/date/change%. | High |
| K.1.3 | **Expert Charts**: Full candlestick/OHLC support, all technical indicators (existing: MA, EMA, MACD, RSI, Bollinger Bands, OBV, Stochastic, ATR, ADX, Ichimoku, VWAP), drawing tools (existing: trendline, horizontal line, Fibonacci), pattern detection (existing: 11 patterns), chart state save/load. | High |
| K.1.4 | Technical indicators must ONLY appear in Expert mode. This includes: indicator overlays on the price chart, sub-indicator panels (RSI, MACD, etc.), pattern detection labels, entry/exit zone markers. | High |
| K.1.5 | Default mode: Simple for new users, Expert for users who have used advanced analytics. | Low |

### K.2 — Simple Chart Rework

| # | Requirement | Priority |
|---|-------------|----------|
| K.2.1 | Redesign Simple chart component: gradient fill area chart with clean typography. Colour: green for positive period, red for negative. | High |
| K.2.2 | Add comparison mode to Simple charts: overlay a benchmark (S&P 500, NASDAQ, sector ETF) as a dotted line. | Medium |
| K.2.3 | Performance summary strip above chart: current price, day change ($/%), period return, 52-week high/low, volume. | High |
| K.2.4 | Responsive design: charts must work well on mobile (touch gestures for zoom/pan). | High |

### K.3 — Expert Chart Rework

| # | Requirement | Priority |
|---|-------------|----------|
| K.3.1 | Evaluate migrating expert charts from Recharts to **TradingView Lightweight Charts** (`lightweight-charts` npm package) for better performance with large datasets and built-in crosshair/tooltip. Keep Recharts for Simple charts. | High |
| K.3.2 | Add indicator selector panel: checkboxes for each indicator, with parameter inputs (e.g., SMA period: 20/50/200). Currently indicators are hardcoded in the advanced analytics page. | High |
| K.3.3 | Multi-timeframe support: 1m, 5m, 15m, 1h, 4h, 1D, 1W, 1M candle intervals. Requires backend OHLCV endpoint to accept `interval` parameter. | Medium |
| K.3.4 | Add additional chart types to Expert mode: Heikin-Ashi candles, Renko, Point & Figure. | Low |
| K.3.5 | Chart alerts: user can right-click a price level and set a price alert. Connects to existing `alerts` system. | Medium |

---

## Phase L — Competitive Feature Alignment

> **Context:** Many features from competitive platforms (Wealthfront, Betterment, M1 Finance, etc.) are **already implemented** in the app. This phase focuses on the gaps. This is NOT a B2B or multi-tenant product — all features are for individual retail investors.

### L.1 — Features Already Implemented (Verify & Polish)

These features should already exist. Verify they work correctly; fix any gaps.

| # | Feature | Existing Location | Action |
|---|---------|-------------------|--------|
| L.1.1 | Tax-Loss Harvesting | `src/services/tax_service.py`, `/tax` page | Verify: wash sale 30-day tracking, replacement security suggestions, year-end strategy. |
| L.1.2 | Portfolio Rebalancing (3 modes) | `src/agents/rebalancing_agent.py`, portfolio page | Verify: drift detection, semi-auto approval, full-auto execution, event triggers. |
| L.1.3 | Risk Assessment & Profiling | `src/services/risk_assessment_service.py`, questionnaire | Verify: risk score calculation, strategy matching based on profile. |
| L.1.4 | **Social/Community Investing** | `strategies/community` page, `publish` endpoint | **Interesting extension opportunity** — see L.2. |
| L.1.5 | Fractional Shares | `BrokerOrderIn.fractional`, trading page | Verify: checkbox enables fractional, broker supports it. |
| L.1.6 | Options & Crypto Trading | `/options`, `/crypto`, `/trading` pages | Verify: order flow works for all asset classes. |
| L.1.7 | AI-Powered Analysis | All agent classes, unified AI service | Verify: multi-agent analysis pipeline runs end-to-end. |
| L.1.8 | Custom Strategies | `/strategies/create`, custom strategy models | Verify: KPI picker, 3-step wizard, publish to community. |

### L.2 — Community Investing Extension (from L.1.4)

**Goal:** Extend the existing community strategies feature into a richer social investing experience.

| # | Requirement | Priority |
|---|-------------|----------|
| L.2.1 | **Strategy performance tracking**: Show real-time performance of community-published strategies (paper trading simulation). Track since-published returns. | High |
| L.2.2 | **Copy strategy**: Allow users to clone a community strategy into their portfolio with one click (creating their own custom strategy copy with the same parameters). | High |
| L.2.3 | **Strategy ratings & reviews**: Users can rate (1–5 stars) and leave short reviews on community strategies. | Medium |
| L.2.4 | **Creator profiles**: Public profile page for strategy creators showing all published strategies, aggregate performance, follower count. | Medium |
| L.2.5 | **Strategy leaderboard**: Rank community strategies by: best returns (1M/3M/6M/1Y), best Sharpe ratio, most copied, most viewed. | Medium |

### L.3 — Remaining Competitive Gaps

| # | Requirement | Priority |
|---|-------------|----------|
| L.3.1 | **Dividend reinvestment (DRIP)**: Auto-reinvest dividends into the same position or across strategy allocations. Requires detecting dividend events from broker sync. | Medium |
| L.3.2 | **Recurring investments**: Schedule automatic deposits + investment on a recurring basis (weekly/biweekly/monthly). Requires broker API support. | Medium |
| L.3.3 | **Cash management**: Sweep uninvested cash into a money market or high-yield savings. Display APY. | Low |
| L.3.4 | **ESG scoring integration**: Add ESG scores to asset analysis (source from FMP or Polygon). Allow filtering strategies by ESG criteria. | Low |

---

## Phase M — Frontend ↔ Backend Alignment

### M.1 — Frontend Pages Missing Backend Wiring

| # | Page | Issue | Fix |
|---|------|-------|-----|
| M.1.1 | `/crypto` | `CryptoService` uses mock data — no real API connection | Wire to Polygon/Tiingo/yfinance crypto endpoints (see I.3.1) |
| M.1.2 | `/reports` | Reports page may use placeholder data | Verify all report sections pull real user data: portfolio performance, tax summary, transaction history |
| M.1.3 | `/strategy-explorer` | Verify strategy explorer fetches real strategy data with backtest performance | Ensure `GET /strategies` returns performance metrics |
| M.1.4 | `/alerts` | Verify alert CRUD operations work end-to-end | Test create/read/update/delete + trigger notification |
| M.1.5 | `/learn` | Education page content source | Verify content is fetched/generated, not hardcoded placeholders |
| M.1.6 | `/analytics/advanced` | Drawing tools may not persist across sessions for all users | Verify localStorage + optional server-side save |
| M.1.7 | `/admin` | Admin panel completeness | Verify all admin functions: user management, strategy moderation, system health, billing overview |

### M.2 — Backend Endpoints Missing Frontend Consumption

| # | Endpoint | Status | Fix |
|---|----------|--------|-----|
| M.2.1 | `POST /analytics/entry-exit-zones` | Backend ✅, Frontend ❌ | Add entry/exit zone markers to Expert chart view |
| M.2.2 | `GET /portfolios/{id}/rebalance/analysis` | Backend ✅, Frontend ⚠️ partial | Ensure dry-run analysis results display in a dedicated rebalance preview panel |
| M.2.3 | `POST /strategies/recommend` | Backend needs building (J.2.1) | Frontend Strategy Finder wizard (J.2.3) |
| M.2.4 | `GET /analytics/monte-carlo` | Backend ✅, Frontend ⚠️ | Verify Monte Carlo results display with probability charts and confidence intervals |
| M.2.5 | `GET /admin/system-health` | Backend ✅ | Verify admin dashboard shows provider status, cache hit rates, API latency |
| M.2.6 | SEC EDGAR data | Backend ✅ (`src/tools/sec_edgar.py`) | Add insider trading + institutional holdings section to analysis page |
| M.2.7 | FRED economic indicators | Backend ✅ (`src/tools/alternative_data.py`) | Add macro dashboard or economic context panel to dashboard/analysis |

---

## Phase N — New Features

### N.1 — AI Portfolio Assistant (Conversational)

> **Context check:** The app currently has an **AI Professor** (`AIProfessorButton.tsx`, `POST /ai/professor/explain`) that provides one-shot concept explanations in a modal. It is NOT conversational. There are NO chat endpoints, no conversation history, no multi-turn AI features. This feature is entirely new and does NOT conflict with the AI Professor.

| # | Requirement | Priority |
|---|-------------|----------|
| N.1.1 | **Backend**: Create `POST /ai/chat` endpoint with conversation support. Schema: `{ "message": str, "conversation_id": Optional[str], "context": Optional[{"page": str, "portfolio_id": str, "strategy_id": str}] }`. Returns streaming response. | High |
| N.1.2 | **Backend**: Create `conversations` and `conversation_messages` DB tables. Fields: `id, user_id, title, created_at, updated_at` and `id, conversation_id, role (user/assistant), content, metadata (JSON), created_at`. | High |
| N.1.3 | **Backend**: The assistant has read-only access to the user's portfolio, watchlist, and analysis history. It can answer questions like "Why did my portfolio drop today?", "What's the P/E ratio of my top holding?", "Summarise my portfolio's sector exposure." | High |
| N.1.4 | **Frontend**: Slide-out chat panel (right side) accessible from all authenticated pages via a floating button. Shows conversation history, supports markdown rendering in responses. | High |
| N.1.5 | **Frontend**: Context-aware prompts — when the user is on the analysis page, suggest questions like "Explain this stock's valuation" or "Compare this to competitors". | Medium |
| N.1.6 | Credit cost: 5 credits per conversation turn (consistent with other AI features). | Medium |
| N.1.7 | The AI Professor (one-shot explanations) remains as a separate feature. It should NOT be replaced by the chat — both coexist. | High |

### N.2 — Community Trading via Messaging (WhatsApp / Telegram / Signal)

> **Concept:** Strategy leaders can share analysis and trade recommendations with their community via messaging platforms. Followers receive the message with a one-click trade link that initiates the trade through our app.

| # | Requirement | Priority |
|---|-------------|----------|
| N.2.1 | **Strategy Leader Flow**: After completing an analysis or placing a trade, the leader can click "Share with Community" which generates a formatted message containing: ticker, action (buy/sell), suggested allocation %, brief rationale, and a deep-link URL back to the app. | High |
| N.2.2 | **Message Distribution**: Support sharing via WhatsApp (Web API / URI scheme `whatsapp://send?text=...`), Telegram (Bot API for channels/groups), and Signal (URI scheme). Leader selects which platform(s) to share to. | High |
| N.2.3 | **Deep-Link Trade Initiation**: The shared message contains a URL like `https://strategy-investor.com/trade/from-signal?ticker=AAPL&action=buy&allocation=5&signal_id=xyz`. When a follower clicks it: (a) authenticate if not logged in, (b) show pre-filled order form with the leader's suggestion, (c) follower inputs their desired number of shares/amount, (d) normal order flow (impact preview → confirm → execute). | High |
| N.2.4 | **Signal Model**: Create `community_signals` DB table: `id, leader_user_id, ticker, action (buy/sell/hold), allocation_pct, rationale, strategy_id, created_at, expires_at (24h default)`. | High |
| N.2.5 | **Signal Tracking**: Track which signals were followed: `signal_follows` table: `id, signal_id, follower_user_id, shares_traded, execution_price, created_at`. Show leaders how many followers acted on their signals. | Medium |
| N.2.6 | **Telegram Bot**: Create a Telegram bot (`@StrategyInvestorBot`) that leaders can add to their groups/channels. Bot posts formatted signal cards. Followers can reply with `/trade AAPL 10` to initiate a trade (bot sends them to the app). | Medium |
| N.2.7 | **Guardrails**: Signals are informational only — always show disclaimer "This is not investment advice." Followers must explicitly confirm each trade. No auto-execution from signals. Leaders must have published at least one community strategy to share signals. | High |
| N.2.8 | **Signal Feed**: In-app feed page showing all signals from leaders the user follows. Filter by: recency, asset class, action type. | Medium |

### N.3 — Stress Testing & Scenario Analysis

> **Note:** Calculations should be done in Python (or Julia if benchmarking shows meaningful efficiency gains for Monte Carlo / matrix operations). The existing `Monte Carlo` model (`src/models/monte_carlo.py`) and `NumPy/Pandas` stack handle most computational needs.

| # | Requirement | Priority |
|---|-------------|----------|
| N.3.1 | **Historical Scenario Replay**: Test portfolio against historical events — 2008 Financial Crisis, 2020 COVID crash, 2022 rate hikes, dot-com bubble. Show projected P&L, max drawdown, recovery time. | High |
| N.3.2 | **Custom Scenario Builder**: User defines: market drop % (e.g., -30%), sector rotation (e.g., tech -50%, healthcare +10%), interest rate change, inflation spike. Run portfolio through the scenario. | High |
| N.3.3 | **Factor Stress Testing**: Stress individual factors — what if momentum reverses? What if value premium disappears? Uses existing `FactorModel` (`src/models/factor_models.py`). | Medium |
| N.3.4 | **Correlation Breakdown Analysis**: During stress events, asset correlations spike toward 1.0. Model portfolio impact under correlation regime shift using the existing `RegimeDetector`. | Medium |
| N.3.5 | **VaR/CVaR Stress Enhancement**: Extend existing `RiskManager` VaR calculations with stressed VaR (2008 volatility regime) and reverse stress testing (what scenario causes a 20% loss?). | Medium |
| N.3.6 | **Backend Implementation**: `POST /analytics/stress-test` endpoint. Input: `{portfolio_id, scenario: "historical\|custom\|factor", parameters: {...}}`. Output: projected returns, drawdown path, risk metrics under stress. Use Python (NumPy/Pandas) or Julia via `PyJulia` bridge if performance benchmarks justify it. | High |
| N.3.7 | **Frontend**: Stress test results page with: scenario selector, interactive drawdown chart, comparison table (normal vs stressed metrics), risk heatmap. | Medium |

### N.4 — Architecture & Math Validation

> **Cross-cutting concerns that apply to all new features.**

| # | Requirement | Priority |
|---|-------------|----------|
| N.4.1 | **Mathematical Model Validation**: All new valuation models (I.2) must include unit tests with known-answer validation (e.g., NVT for BTC with known transaction volume should produce a specific ratio within tolerance). | High |
| N.4.2 | **Data Provider Resilience**: The failover chain (FMP → Polygon → Tiingo → yfinance) must be tested for each asset class — crypto failover may follow a different chain than equities. Add per-asset-class failover configuration. | High |
| N.4.3 | **Performance Budgets**: Chart rendering must complete in < 200ms for 1 year of daily data. Stress test calculations must complete in < 5 seconds for a 30-position portfolio. Monte Carlo (10,000 paths) must complete in < 3 seconds. | Medium |
| N.4.4 | **API Rate Limit Coordination**: When multiple features hit the same provider simultaneously (e.g., crypto prices + equity fundamentals both hitting FMP), the rate limiter must coordinate across features, not per-feature. Verify the existing `RateLimiter` handles this. | Medium |
| N.4.5 | **Database Migration Strategy**: Each phase must include Alembic migrations. No manual SQL. All migrations must be reversible (`downgrade()`). | High |
| N.4.6 | **Credit Cost Audit**: Define credit costs for all new features. Ensure billing integration charges correctly. | Medium |

---

## Implementation Priority

### Tier 1 — Build First (High Business Value)
1. **I.2** — Asset-class-specific valuation (unblocks multi-asset analysis)
2. **I.1** + **I.3** — Data coverage audit + crypto production readiness
3. **J.1** — Strategy parametrisation (core UX improvement)
4. **J.2** — Strategy recommendation (user acquisition)
5. **M.1** + **M.2** — Frontend ↔ Backend alignment (fix existing gaps)

### Tier 2 — Build Second (Competitive Differentiation)
1. **K.1** + **K.2** + **K.3** — Chart rework (both modes)
2. **J.3** — AI Professor ratio ranges
3. **N.1** — AI Portfolio Assistant
4. **L.2** — Community investing extension

### Tier 3 — Build Third (Growth Features)
1. **N.2** — Community trading via messaging
2. **N.3** — Stress testing & scenario analysis
3. **L.3** — DRIP, recurring investments, ESG

### Always (Cross-Cutting)
- **N.4** — Architecture & math validation (applies to every phase)
- **L.1** — Verify existing features (ongoing)

---

## Effort Estimates

| Phase | Items | Estimate | Dependencies |
|-------|-------|----------|--------------|
| I — Multi-Asset | 18 | ~40–60h | None |
| J — Strategy Matching | 13 | ~30–40h | I.1 (for asset classes) |
| K — Chart Rework | 14 | ~40–50h | None |
| L — Competitive | 13 | ~25–35h | I.3, J.1 |
| M — FE↔BE Alignment | 14 | ~20–30h | Various |
| N — New Features | 25 | ~60–80h | I, J, K |
| **Total** | **97** | **~215–295h** | |

---

## Document Version History

| Version | Date | Changes |
|---------|------|---------|
| 8.0.0 | Feb 2026 | Initial creation — Phases I–N with corrected data providers, asset-class valuation, chart mode split, community extensions, messaging integration |

---

**Related Documents:**
- [Requirements v7.0 (current production)](requirements/README.md)
- [Implementation Plan (Phases A–H)](IMPLEMENTATION_PLAN.md)
- [Architecture](architecture.md)
- [Data Dictionary](data_dictionary.md)
- [Production Status](PRODUCTION_STATUS.md)
