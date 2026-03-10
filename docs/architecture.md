# Architecture of the Robo-Advisor System

## Overview

The Robo-Advisor project is designed to provide automated investment advice using advanced AI techniques and financial analysis. The architecture is modular, allowing for easy updates and maintenance. The system leverages agent-based programming with specialized AI agents, a **four-provider market data pipeline** (FMP → Polygon → Tiingo → yfinance) with circuit-breaker failover, a **dual-provider macro data pipeline** (FRED + DBnomics) for economic indicators, and various valuation models and financial ratios for comprehensive analysis.

**Version:** 7.1.0 — DBnomics Macro Integration
**Last Updated:** March 3, 2026

## Data Provider Strategy

The system uses a **four-provider failover chain** with circuit breakers for resilience:

| Provider | Priority | Role | Coverage |
|----------|----------|------|----------|
| **FMP (Primary)** | 1st | Primary data source | Quotes, profiles, DCF, ratings, historical prices, financial ratios |
| **Polygon (Secondary)** | 2nd | Ticker overview & snapshots | Company info, market cap, SIC industry, real-time prices |
| **Tiingo (Tertiary)** | 3rd | EOD prices & fundamentals | Daily prices, P/E, P/B, PEG, market cap, enterprise value |
| **yfinance (Fallback)** | 4th | Last-resort backup | Stock prices, fundamentals, historical data |

**Architecture:** `DataProviderRouter` manages per-provider circuit breakers with configurable failure thresholds and recovery timeouts. Provider field mappings are stored in PostgreSQL (`data_providers`, `canonical_fields`, `provider_field_mappings` tables) and seeded via `scripts/seed_provider_mappings.py`.

**Benefits:**
- 300 requests/minute with FMP (upgraded tier)
- Automatic failover: FMP → Polygon → Tiingo → yfinance
- Circuit breakers prevent hammering failed providers
- DB-driven field normalization maps provider-specific fields to canonical names
- No single point of failure for market data

### Macro Data Provider Strategy

The system uses a **dual-provider macro data pipeline** for economic indicators:

| Provider | Priority | Role | Coverage |
|----------|----------|------|----------|
| **FRED (Primary for US)** | 1st (US data) | Federal Reserve Economic Data | Interest rates (DGS10, DFF), CPI, VIX, yield curve, unemployment, credit spreads |
| **DBnomics (Primary for international)** | 1st (non-US) / 2nd (US fallback) | Open-source data hub (61+ providers) | ECB rates, Eurozone CPI/GDP, BOE rates, Japan/China indicators, IMF/OECD/Eurostat |

**Architecture:** `MacroDataService` (`src/services/macro_data_service.py`) provides a unified interface over `FREDClient` and `DBnomicsClient`. For US data, FRED is primary with DBnomics fallback. For international data (EU, UK, JP, CN), DBnomics is primary.

**Key methods:**
- `get_risk_free_rate(country)` — Current government bond yield (DGS10 for US, ECB/BOE/etc. for others)
- `get_inflation_rate(country)` — CPI year-over-year
- `get_dynamic_growth_rate(country)` — Estimated GDP growth + inflation forecast
- `get_yield_curve_spread(country)` — 10Y-2Y spread
- `get_recession_probability()` — Composite score from yield curve, unemployment, LEI
- `get_macro_snapshot()` — Dict of key indicators for regime detection
- `get_provider_status()` — Health status of FRED + DBnomics

**Integration points:** Dynamic WACC in DCF model, live risk-free rates in Sharpe/Sortino rewards, VIX-scaled Monte Carlo volatility, macro-enriched regime detection, macro observation block in RL state builder, 6 macro strategy templates in strategy creator, auto-generated Black-Litterman macro views.

## System Components

### 1. Core Modules

- **Agents**: The system is built around a set of specialized agents that perform distinct tasks:
  - **Director**: Orchestrates the workflow by coordinating the activities of other agents. Features `convene_committee()` method for multi-agent debates.
  - **AssetFinder**: Identifies potential investment opportunities based on predefined criteria.
  - **Fundamental Analyst**: Conducts in-depth financial analysis using FMP (DCF, ratings, ratios) with Polygon/Tiingo/yfinance fallback. Handles edge cases like negative FCF for banks.
  - **Technical Analyst**: Analyzes stock price movements using FMP historical prices with multi-provider fallback.
  - **Sentiment Scout**: Gathers and analyzes news sentiment related to selected stocks.
  - **Risk Manager**: Assesses the risk profile of selected investments and suggests adjustments.

### 2. Broker Integration (Phase 3 §3 + Phase 7)

Multi-broker support via adapter pattern:

- **BrokerAdapter (ABC)**: Common interface for all broker integrations
  - `SnapTradeAdapter`: Connects to 50+ brokerages dynamically via SnapTrade Connection Portal (no hardcoded broker list — brokerage selection happens in SnapTrade's hosted UI)
  - `PaperTradingAdapter`: Virtual trading engine with PostgreSQL persistence
- **Paper Trading Engine** (`src/services/paper_trading_engine.py`): Full-featured simulation with balance tracking, position management, and order history
- **Connection Flow**: `POST /broker/connect` → SnapTrade registers user → generates Connection Portal URL → user completes OAuth in portal → redirected to `/broker/callback/` → frontend calls `POST /broker/callback-confirm` to update connection status
- **Priority routing**: Configurable via `BROKER_PRIORITY` env var (default: `snaptrade,paper`)

### 3. AI Committee

The **AI Committee** feature enables multi-agent collaborative analysis:

- **convene_committee()**: Director method that orchestrates a debate between agents
- **Participants**: Fundamental Analyst, Technical Analyst, Risk Manager
- **Process**: Each agent provides their perspective, votes (BUY/HOLD/SELL), and reasoning
- **Output**: Synthesized recommendation with majority vote and confidence score
- **Use Case**: Provides balanced, multi-perspective investment recommendations

### 4. Tools

- **Data Fetcher**: Responsible for fetching financial data from external sources:
  - **FMP Client** (`src/services/fmp_client.py`): Primary data provider with quotes, DCF, ratings, historical prices
  - **Polygon Client** (`src/services/polygon_client.py`): Ticker overview, snapshots, company fundamentals
  - **Tiingo Client** (`src/services/tiingo_client.py`): EOD prices, daily fundamentals, financial statements
  - **yfinance**: Last-resort fallback provider
- **Macro Data Pipeline**: Economic data for models and regime detection:
  - **FRED Client** (`src/services/fred_client.py`): US economic indicators (rates, CPI, VIX, yields, employment)
  - **DBnomics Client** (`src/services/dbnomics_client.py`): International macro data from 61+ providers (ECB, BOE, Eurostat, IMF, OECD)
  - **MacroDataService** (`src/services/macro_data_service.py`): Unified interface with FRED↔DBnomics failover
- **AI Professor**: Educational feature using Claude API (primary) with Grok API fallback for explaining investment concepts
- **Financial Ratios**: Implements functions to calculate key financial ratios such as P/E ratio, debt-to-equity ratio, and return on equity.
- **Valuation Models**: Contains implementations of various valuation models, including:
  - **Discounted Cash Flow (DCF) Model**
  - **Dividend Discount Model (DDM)**
  - **Comparable Company Analysis**
  - **Residual Income Model**
  - **Monte Carlo Simulations**
- **Technical Indicators**: Provides functions for calculating technical indicators like moving averages and RSI.
- **Sentiment Analyzer**: Analyzes sentiment from news articles and social media.
- **Search Tools**: Performs web searches to gather news and information about stocks.

### 5. Advanced Analytics Engine (Phase 3 §9)

**Location**: `src/services/analytics_service.py`

14 technical indicators computed on-demand from OHLCV bars:

| Indicator | Function | Parameters |
|-----------|----------|------------|
| SMA | `compute_sma()` | period (default 20) |
| EMA | `compute_ema()` | period (default 20) |
| Bollinger Bands | `compute_bollinger()` | period, std_dev |
| RSI | `compute_rsi()` | period (default 14) |
| MACD | `compute_macd()` | fast, slow, signal |
| Stochastic | `compute_stochastic()` | k, d, smooth |
| ATR | `compute_atr()` | period (default 14) |
| ADX | `compute_adx()` | period (default 14) |
| OBV | `compute_obv()` | — |
| VWAP | `compute_vwap()` | — |
| CCI | `compute_cci()` | period (default 20) |
| Williams %R | `compute_williams_r()` | period (default 14) |
| ROC | `compute_roc()` | period (default 12) |
| MFI | `compute_mfi()` | period (default 14) |

Support/Resistance computation via 3 methods: `pivot_cluster`, `volume_profile`, `fractal`

### 6. News & AI Signal Service (Phase 3 §10)

**Location**: `src/services/news_signal_service.py`

- **Heuristic signal generation**: Analyzes news articles via keyword matching and sentiment
- **AI-powered reasoning**: Uses Claude/Grok to generate natural-language reasoning
- **Sentiment comparison**: Compares AI signal with existing sentiment analysis for divergence detection
- **Alert system**: User-defined alerts for strong signals, divergences, or any new signals

### 6b. Enhanced Alerts System (Phase K.6)

**Location**: `src/services/alert_service.py`, `src/database/alert_models.py`, `src/api/routes/alerts.py`

12 alert types across 3 categories:

| Category | Alert Types | Trigger Mechanism |
|----------|------------|-------------------|
| **Price** | `price_above`, `price_below`, `pct_change` | Real-time price comparison against threshold |
| **News** | `news_keyword` | Keyword match in news headlines |
| **Indicators** | `rsi_above`, `rsi_below`, `macd_crossover`, `sma_cross_above`, `sma_cross_below`, `bollinger_upper`, `bollinger_lower` | `IndicatorEvaluator` computes indicators from OHLCV data via `DataProviderRouter` |

- **IndicatorEvaluator**: Static evaluator class reusing existing `src/tools/technical_indicators.py` functions (RSI, MACD, SMA, Bollinger Bands)
- **Crossover detection**: Compares previous bar vs current bar for MACD signal line and SMA short/long crossovers
- **Indicator params**: JSON-serialized in the `keyword` column (unused for indicator alerts), configurable per alert (period, SMA windows, BB parameters)
- **Batch evaluation**: `evaluate_indicator_alerts()` fetches price history once per ticker and evaluates all active indicator alerts

### 7. Billing & Subscription System

**Location**: `src/services/billing_service.py`, `src/database/billing_models.py`

- **Stripe integration**: Subscriptions, one-time payments, webhook processing
- **Tiered plans**: Free (3 portfolios), Starter (10), Professional (unlimited) with feature gating
- **Compute credits**: Metered billing for AI analysis operations
- **Credit transactions**: Full audit trail with debit/credit ledger
- **Models**: `SubscriptionTier`, `Subscription`, `ComputeCredit`, `CreditTransaction`, `CreditPurchase`, `Payment`, `PromotionalDiscount`

### 7b. Data Management

- **Database**: Utilizes a PostgreSQL database for storing user portfolios and investment data, with a connection manager for handling database interactions.
- **Mock Data**: Includes mock data for testing and development purposes, allowing for rapid iteration without relying on external APIs.

### 8. User Interface

- **Next.js Frontend**: The production frontend (`strategy-investor.com`) built with Next.js 15.5.12, React, and TypeScript. Uses a client-island architecture: pages are server components by default with `"use client"` islands for interactive widgets (R3 conversion, Feb 14, 2026).
  - **Type System**: 130+ TypeScript interfaces in `types/api.ts` mirroring backend Pydantic schemas. All 148 API functions have explicit return types. Zero `any` in production code (Feb 15, 2026).
  - **Navigation**: Branded sidebar with 6 collapsible groups — Pulse (🟢), Playbooks (⭐), Intelligence (🧠), Wealth (💰), Academy (🎓), System (⚙️). Active group auto-expands.
  - **i18n**: 5 languages — English, Spanish, French, German, Portuguese. JSON-based translation files in `frontend/src/lib/i18n/`.
  - **Strategy Explorer**: 4-step wizard for creating personalized investment portfolios:
    1. Define investment parameters (capital, time horizon, risk level, goal, region)
    2. Select from AI-recommended strategies based on parameters
    3. Choose aligned stocks with "Analyze" button for deep analysis
    4. Allocate investments and create portfolio
  - **Portfolio Management**: Full CRUD for portfolios with positions tracking, capital management, and performance metrics
  - **Analysis Pages**: Deep stock analysis with fundamental, technical, and sentiment data
  - **Real-time Data**: Live market quotes and portfolio valuations
  - **Shared Components**:
    - `TickerSearch` (`components/TickerSearch.tsx`): Unified ticker search with auto-suggest via `marketApi.search()`, popular stocks quick-picks, asset type filter (Stocks/ETFs/Options/Crypto/Forex), keyboard navigation, and click-outside-close. Used across 8 pages (Analysis, Options, Trading, Advanced Analytics, Watchlist, News, Alerts).

### 9. Portfolio Management System

- **Database Model** (`UserPortfolio`):
  - `capital`: Initial investment amount
  - `current_value`: Current portfolio value
  - `total_return`: Cumulative return amount
  - `positions`: JSONB storage for stock positions (symbol, quantity, entry price, market value)
  - `target_allocation`: Target portfolio weights
  - `risk_tolerance`: Portfolio-level risk setting

- **API Endpoints** (`/api/v1/portfolios`):
  - `GET /`: List user's portfolios with holdings count and performance
  - `POST /`: Create new portfolio with initial capital
  - `GET /{id}`: Detailed portfolio with positions
  - `GET /{id}/positions`: Get all positions in a portfolio
  - `POST /{id}/positions`: Add position (paper trading)
  - `DELETE /{id}/positions/{symbol}`: Remove position
  - `GET /{id}/analysis`: AI-powered portfolio analysis (5 credits)
  - `POST /{id}/rebalance`: Get rebalancing suggestions (10 credits)

### 10. Adaptive Robo-Advisor (Phase 7)

**Location**: `src/services/adaptive_strategy_service.py`, `src/models/rl_portfolio.py`, `src/models/state_builder.py`, `src/models/reward_functions.py`, `src/services/rl_training_service.py`, `src/api/routes/robo_advisor.py`

The Adaptive Robo-Advisor dynamically adjusts investment strategy based on market conditions using a multi-stage pipeline:

```
Market Data → Regime Detection → Strategy Selection → RL Optimization → Rebalance Plan
                  (HMM +              (regime +           (PPO/A2C/         (drift +
               rule-based)          user profile)          DDPG)         trade actions)
```

#### Core Components

| Component | File | Role |
|-----------|------|------|
| `AdaptiveStrategyService` | `adaptive_strategy_service.py` | Pipeline orchestrator — wires all stages together |
| `RuleBasedRegimeDetector` | `regime_detection.py` (existing) | 7-regime classifier using market indicators |
| `HMMRegimeDetector` | `regime_detection.py` (existing) | Hidden Markov Model regime detection |
| `MacroEnrichedRegimeDetector` | `regime_detection.py` | Combines price-based regimes with macro signals (yield curve, VIX, credit spreads) for higher confidence |
| `PortfolioEnv` | `rl_portfolio.py` | OpenAI Gym-compatible RL environment for portfolio allocation |
| `RLPortfolioOptimizer` | `rl_portfolio.py` | PPO-based optimizer with ensemble fallback (A2C, DDPG) |
| `StateBuilder` | `state_builder.py` | Constructs RL state matrix from OHLCV, portfolio, regime, technicals, macro indicators (fed rate, inflation, yield spread, VIX, credit spread, unemployment) |
| `CompositeReward` | `reward_functions.py` | Configurable reward: Sharpe + Sortino − drawdown − costs + ESG (risk-free rate fetched dynamically from MacroDataService) |
| `RLTrainingService` | `rl_training_service.py` | Chronological train/validate/test pipeline with model versioning |

#### Pipeline Flow

1. **Regime Detection**: `evaluate_market_state()` runs both HMM and rule-based detectors on current SPY data, producing a regime label (Bull, Bear, Recovery, Sideways, High Volatility, Crisis, Transition) with confidence score
2. **Strategy Selection**: `select_strategy_for_regime()` matches the detected regime with user risk profile to pick an optimal strategy from the 87 available strategies
3. **Allocation Computation**: `compute_target_allocation()` uses regime-based allocation rules (e.g., Bull=70% equities/20% bonds, Bear=30% equities/40% bonds) refined by RL optimizer output
4. **Rebalance Planning**: `generate_rebalance_plan()` compares current vs target allocation, generates trade actions respecting position limits and transaction costs

#### RL Architecture

- **State Space**: OHLCV lookback window + current portfolio weights + regime indicator (1-hot) + 40+ technical features + 6 macro indicators (fed rate, inflation, yield spread, VIX, credit spread, unemployment)
- **Action Space**: Continuous portfolio weight vector (sums to 1)
- **Reward**: Configurable weighted combination of Sharpe ratio, Sortino ratio, max drawdown penalty, transaction costs, and optional ESG bonus
- **Training**: Chronological split (70/15/15) with purge gap to prevent lookahead bias
- **Fallback**: If RL underperforms benchmark, reverts to mean-variance optimization

#### API Endpoints (`/api/v1/robo-advisor`)

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/analyze` | Run full adaptive analysis (regime + strategy + allocation) |
| `GET` | `/status` | Current regime, active strategy, allocation targets |
| `POST` | `/rebalance` | Trigger regime-aware rebalance with trade plan |
| `GET` | `/history` | Historical regime transitions + strategy changes |
| `PUT` | `/preferences` | User risk tolerance, rebalance frequency, max drawdown |

#### Database Tables

- **`robo_advisor_profiles`**: User preferences (risk_tolerance, rebalance_frequency, max_drawdown_tolerance)
- **`regime_history`**: Timestamped regime transitions with confidence, strategy selected, allocation snapshot

### 11. Testing and Validation

- **Test Suite**: 9,900+ backend tests passing. CI/CD via GitHub Actions with PostgreSQL + Redis services.
- **Unit Tests**: Comprehensive unit tests for all agents, models, services, routes, and tools.
- **Money-File Coverage**: Billing, webhooks, trading, and paper trading routes at 96–100% coverage.
- **Validation**: Functions for validating user inputs and data integrity are included to maintain high-quality data processing.

## Valuation Models and Financial Ratios

### Valuation Models

1. **Discounted Cash Flow (DCF) Model**: Estimates the value of an investment based on its expected future cash flows, discounted back to their present value. Uses a **per-company WACC** computed via CAPM (live 10Y Treasury yield from `^TNX`) + Damodaran synthetic debt rating. Users can override assumptions via the interactive DCF Assumptions modal.
2. **FMP Institutional DCF**: Third-party DCF from Financial Modeling Prep, displayed alongside our own for comparison.
3. **Dividend Discount Model (DDM)**: Values a stock by predicting its future dividends and discounting them back to their present value.
4. **Comparable Company Analysis**: Values a company by comparing it to similar companies in the industry based on key financial metrics.
5. **Residual Income Model**: Calculates the value of a company based on its ability to generate returns above its cost of capital.
6. **Monte Carlo Simulations**: Uses statistical modeling to assess risk and forecast potential investment outcomes.

### Financial Ratios

- **Price-to-Earnings (P/E) Ratio**: Measures a company's current share price relative to its earnings per share.
- **Debt-to-Equity Ratio**: Indicates the relative proportion of shareholders' equity and debt used to finance a company's assets.
- **Return on Equity (ROE)**: Measures a corporation's profitability by revealing how much profit a company generates with the money shareholders have invested.

### 12. Performance & Infrastructure (v5.3 Audit)

Key performance and infrastructure improvements applied during the production audit:

| Area | Improvement | Impact |
|------|-------------|--------|
| **Parallel Fetching** | `asyncio.gather()` in MarketService for indices/sectors | ~1200x faster market overview |
| **Singleton Services** | MarketService singleton via `get_market_service()` | Eliminates per-request instantiation |
| **Redis Shared Pool** | `src/core/redis_pool.py` — single `ConnectionPool` shared by cache, rate limiter, response cache | Reduces Redis connections by ~3x |
| **Thread Pool** | Module-level `ThreadPoolExecutor` in AnalysisService | No per-request thread creation |
| **DB Pool Tuning** | `pool_size=10`, `max_overflow=20` | Handles higher concurrent load |
| **Graceful Shutdown** | Lifespan context manager drains connections on SIGTERM | Zero-downtime deploys |
| **Admin Query Consolidation** | Single SQL with `CASE WHEN` for dashboard stats | 4 queries → 1 |
| **Window Function Pagination** | `ROW_NUMBER() OVER()` for admin user listing | O(n) → O(log n) pagination |
| **Scheduler Persistence** | `SQLAlchemyJobStore` with `MemoryJobStore` fallback | Jobs survive restarts |
| **CI/CD Hardening** | SHA-pinned actions, rollback, DB backup, health retries | Production-safe deploys |

### 13. Security Architecture (v5.3 Audit)

| Layer | Mechanism | Configuration |
|-------|-----------|---------------|
| **Authentication** | JWT (HS256) via PyJWT | 15min access / 7d refresh |
| **Password Hashing** | Argon2id | memory=65536, time=3, parallelism=4 |
| **2FA** | TOTP (pyotp) + Fernet-encrypted secrets | 6-digit, 30s window |
| **Session Management** | Redis-backed token blacklist | Instant revocation |
| **Rate Limiting** | Sliding window per IP + per user | Configurable per endpoint |
| **Input Validation** | Pydantic v2 schemas on all API endpoints | Strict type enforcement |
| **CORS** | Allowlisted origins only | strategy-investor.com |
| **CSRF** | SameSite cookies + custom headers | Double-submit pattern |
| **Secrets** | Environment variables only, never in code/logs | `.env` + systemd |
| **CI/CD** | All GitHub Actions SHA-pinned, least-privilege permissions | `contents: read` only |

## Conclusion

The architecture of the Robo-Advisor system is designed to be robust, scalable, and efficient, leveraging advanced AI techniques and comprehensive financial analysis to provide users with valuable investment insights. The modular design allows for easy updates and integration of new features, ensuring the system remains at the forefront of automated investment advisory services.
