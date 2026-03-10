# Production Status Report
**Last Updated:** March 3, 2026

## Deployment Summary

| Component | Status | Details |
|-----------|--------|----------|
| **Frontend** | ✅ Live | [strategy-investor.com](https://strategy-investor.com) (Next.js 15.5.12, 52 routes, 5 languages, PWA-enabled) |
| **API** | ✅ Live | [api.strategy-investor.com](https://api.strategy-investor.com) (v7.1.0) |
| **Database** | ✅ Live | PostgreSQL 16.11 on VPS (68 tables, 38 populated, pool 10/20) |
| **Real-time Quotes** | ✅ Working | FMP API integration (300 req/min) |
| **Market Overview** | ✅ Working | Major indices with parallel async fetching |
| **User Auth** | ✅ Working | JWT + Argon2id + TOTP 2FA + Redis blacklist |
| **Strategy Alignment** | ✅ Working | 87 strategies, ~1,512 alignments |
| **Strategy Recommendations** | ✅ Working | 0.13s response time |
| **Fundamental Analysis** | ✅ Working | FMP → Polygon → Tiingo → yfinance failover |
| **Technical Analysis** | ✅ Working | FMP → Polygon → Tiingo → yfinance failover |
| **Portfolio Management** | ✅ Working | Create, view, manage, compare portfolios |
| **Risk Analysis** | ✅ Complete | Full Section 6: VaR (Historical + Parametric + Monte Carlo), CVaR, Sharpe, Sortino, Treynor, Calmar, R², Avg Drawdown, Recovery Time |
| **Strategy Explorer** | ✅ Working | 4-step wizard with portfolio creation |
| **Strategy Backtest** | ✅ Working | Inline auth error handling, RSC payload hardening |
| **CI/CD Pipeline** | ✅ Hardened | SHA-pinned actions, rollback, DB backup, health retries, ruff format check |
| **Expert Chart (TradingChart)** | ✅ Working | 6 chart types, 15 indicators, 7 drawing tools, 11 pattern detections, volume histogram |
| **Advanced Analytics OHLCV** | ✅ Working | FMP stable API, 14 indicators, unified TickerSearch |
| **Unified TickerSearch** | ✅ Working | 8 pages, 300ms debounce, local universe (<1ms) + FMP fallback + Redis 24h cache |
| **Password Reset** | ✅ Working | SMTP via Hostinger, branded HTML email, 1-hour token expiry |
| **Uptime Monitoring** | ✅ Active | Health check every 5 min, email alert on failure |
| **Compliance Cron** | ✅ Active | 4 scheduled tasks (audit cleanup, stale purge, weekly report, suitability check) |
| **WhatsApp Signals** | ✅ Backend ready | Distribution lists, member management, signal send audit trail (3 tables) |
| **Admin Cost Dashboard** | ✅ Backend ready | API cost tracking across all providers, admin endpoints for spend analysis |
| **User Alerts** | ✅ Working | Price/news/indicator alerts with 12 alert types (price above/below, % change, news keyword, RSI, MACD, SMA, Bollinger) |
| **Data Provider Price History** | ✅ Working | FMP + Polygon + Tiingo all support `get_price_history()` with failover |
| **Portfolio Comparison** | ✅ Working | Side-by-side metrics, Jaccard overlap, holdings breakdown (2-5 portfolios) |
| **PWA Support** | ✅ Working | Service worker, install prompt, offline fallback page |
| **E2E Tests (Playwright)** | ✅ 98/98 pass | 8 spec files, 98 tests, token-cached auth |
| **Market Movers** | ✅ Working | Gainers, losers, most active, sector performance with sortable tables |
| **Financial Calendars** | ✅ Working | Earnings, dividends, IPO, and economic event calendars with date range picker |
| **Stock Comparison** | ✅ Working | Side-by-side comparison of 2-5 stocks with metrics, normalized price overlay, radar chart |
| **Sector Heatmap** | ✅ Working | Recharts TreeMap visualization, market-cap sizing, HSL color gradient, sector drill-down |
| **Adaptive Robo-Advisor** | ✅ Working | Regime detection → strategy selection → RL-optimized allocation with one-click rebalance |
| **Macro Data Pipeline** | ✅ Working | FRED + DBnomics dual-provider macro data with failover (US: FRED primary, International: DBnomics primary) |
| **Dynamic Risk-Free Rate** | ✅ Working | Live rates injected into DCF, Sharpe/Sortino, Monte Carlo, backtesting (replaces hardcoded values) |
| **International Macro Dashboard** | ✅ Working | ECB rates, Eurozone CPI, UK/Japan/China indicators via DBnomics |
| **Macro Regime Detection** | ✅ Working | Yield curve, VIX, credit spreads, unemployment enrich price-only regime detection |
| **Frontend Tests** | ✅ 2,877/2,877 pass | 85+ suites, 84% line coverage |
| **Backend Tests** | ✅ 9,900+/9,900+ pass | 0 pre-existing failures |

## Adaptive Robo-Advisor — Phase 7 (Feb 28, 2026)

Full-stack adaptive robo-advisor system that dynamically selects investment strategies based on market regime detection (HMM + rule-based), computes target allocations via RL-based portfolio optimization, and provides a one-click rebalance workflow. Built across 5 sub-phases (7a–7e) with 247 total tests.

### Phase 7a: Adaptive Strategy Orchestrator

| Change | Details |
|--------|---------|
| `AdaptiveStrategyService` | Core orchestrator (`src/services/adaptive_strategy_service.py`, 26KB) — wires regime detection → strategy selection → allocation computation |
| `evaluate_market_state()` | Runs HMM + rule-based regime detectors on current market data (SPY OHLCV), returns `MarketState` with regime label + confidence |
| `select_strategy_for_regime()` | Matches detected regime + user risk profile to optimal strategy using `get_regime_based_allocation()` |
| `compute_target_allocation()` | Computes target portfolio weights from regime-based allocation rules (Bull=70%eq/20%bond, Bear=30%eq/40%bond, etc.) |
| `generate_rebalance_plan()` | Generates trade plan with position limits + transaction cost awareness using rebalancing agent |
| `run_full_analysis()` | End-to-end pipeline: detect regime → select strategy → compute allocation → generate rebalance plan |
| API routes | `src/api/routes/robo_advisor.py` — 5 endpoints (analyze, status, rebalance, history, preferences) |
| DB tables | `robo_advisor_profiles` (user preferences) + `regime_history` (regime transitions + snapshots) |
| Alembic migration | `035_robo_advisor_tables` — creates 2 new tables with FKs to users |
| Backend tests | 83 tests in `test_adaptive_strategy_service.py` + `test_robo_advisor_routes.py` |

### Phase 7b: RL-Based Portfolio Optimization

| Change | Details |
|--------|---------|
| `PortfolioEnv` | OpenAI Gym-compatible environment (`src/models/rl_portfolio.py`, 20KB) — state: OHLCV lookback + weights + regime; action: portfolio weight vector |
| `RLPortfolioOptimizer` | PPO-based optimizer with ensemble fallback (PPO → A2C → DDPG based on regime) |
| Reward function | Risk-adjusted return (Sharpe/Sortino) minus transaction costs; configurable per user profile |
| Training | Chronological split with purge gap for lookahead prevention; model versioning + performance tracking |
| Fallback | If RL underperforms, falls back to mean-variance optimization (existing `portfolio_optimizer.py`) |
| Dependencies | `stable-baselines3`, `gymnasium` (both MIT, free) — added to `requirements.txt` |
| Backend tests | 32 tests in `test_rl_portfolio.py` |

### Phase 7c: State Builder + Reward Functions

| Change | Details |
|--------|---------|
| `StateBuilder` | Builds comprehensive state matrix (`src/models/state_builder.py`, 10KB) for RL agent |
| State components | Core OHLCV (configurable lookback), portfolio context (weights, cash, P/L), regime indicator (1-hot), technical features (40+ via `FeatureEngineer`), sentiment, macro indicators |
| `SharpeReward` | Risk-adjusted return reward function (`src/models/reward_functions.py`, 7KB) |
| `SortinoReward` | Downside-risk adjusted reward |
| `MaxDrawdownPenalty` | Penalises large drawdowns |
| `TransactionCostPenalty` | Realistic slippage + commission modelling |
| `ESGBonus` | Optional reward bonus for ESG-aligned holdings |
| `CompositeReward` | Configurable weighted combination of all reward components |
| Backend tests | 65 tests in `test_state_builder.py` + `test_reward_functions.py` |

### Phase 7d: Train-Test-Trade Pipeline

| Change | Details |
|--------|---------|
| `RLTrainingService` | Full training pipeline (`src/services/rl_training_service.py`, 13KB) |
| Data splitting | Chronological 70/15/15 (train/validate/test) with configurable purge gap |
| Model management | Versioned model storage, performance comparison against benchmark (SPY, equal-weight) |
| Retraining schedule | Configurable periodic retraining (weekly/monthly) |
| Metrics tracking | Sharpe, Sortino, max drawdown, cumulative return, win rate — per model version |
| Backend tests | 22 tests in `test_rl_training_service.py` |

### Phase 7e: Frontend Robo-Advisor Dashboard

| Change | Details |
|--------|---------|
| Dashboard page | `frontend/src/app/robo-advisor/page.tsx` (830 lines) — full robo-advisor UI |
| Regime visualisation | `RegimeCard` with regime name, confidence bar, detected time, colour-coded badge |
| Active strategy | Strategy name, risk profile, timeframe; linked to regime detection rationale |
| Allocation charts | Dual pie charts — base allocation + risk-adjusted allocation with interactive legends |
| Regime history | Timeline of regime transitions with snapshots (date, regime, confidence, strategy) |
| Performance chart | Recharts `AreaChart` showing portfolio value + benchmark comparison over time |
| One-click rebalance | `useMutation` triggers `POST /robo-advisor/rebalance`; trade plan preview before execution |
| Preference editor | Risk tolerance slider, rebalance frequency, max drawdown tolerance; persisted via `PUT /robo-advisor/preferences` |
| Analyse button | Triggers full adaptive analysis (`POST /robo-advisor/analyze`); progressive loading states |
| TypeScript types | 8 interfaces in `types/api.ts`: `RoboAdvisorStatusResponse`, `RoboAdvisorAnalysisResponse`, `RegimeSnapshot`, `AllocationMap`, `RebalancePlan`, `TradeAction`, `PerformancePoint`, `RoboAdvisorPreferences` |
| API client | `roboAdvisorApi` namespace in `lib/api.ts` — 5 methods (getStatus, analyse, rebalance, getHistory, updatePreferences) |
| Sidebar entry | Robot icon in new "Wealth" group with "AI" badge |
| i18n | 5 languages (en, es, fr, pt, de) |
| Frontend tests | 44 tests in `robo-advisor/__tests__/page.test.tsx` (regime card, allocation charts, history, preferences, rebalance, error states, loading) |

### Phase 7: Test Summary

| Sub-phase | Test File(s) | Count |
|-----------|-------------|-------|
| 7a: Orchestrator + Routes | `test_adaptive_strategy_service.py`, `test_robo_advisor_routes.py` | 83 |
| 7b: RL Portfolio | `test_rl_portfolio.py` | 32 |
| 7c: State + Rewards | `test_state_builder.py`, `test_reward_functions.py` | 65 |
| 7d: Training Pipeline | `test_rl_training_service.py` | 22 |
| 7e: Frontend Dashboard | `robo-advisor/__tests__/page.test.tsx` | 44 |
| **Total** | **8 test files** | **246** |

## DBnomics Integration — Macro Data Pipeline (Mar 3, 2026)

5-phase integration adding international macro data coverage via DBnomics (61+ providers) alongside existing FRED infrastructure. Connects live macro data to 8 financial models that previously used hardcoded assumptions, and adds international macro coverage to the dashboard.

### Phase 1: DBnomics Client + Macro Data Service (Foundation)

| Change | Details |
|--------|---------|
| `DBnomicsClient` | New service (`src/services/dbnomics_client.py`) — mirrors `FREDClient` interface with `get_series()`, `get_multiple_series()`, `get_indicator()` |
| `MacroDataService` | Unified interface (`src/services/macro_data_service.py`) — FRED + DBnomics failover with country routing |
| Key methods | `get_risk_free_rate(country)`, `get_inflation_rate()`, `get_yield_curve_spread()`, `get_recession_probability()`, `get_macro_snapshot()` |
| Provider strategy | US data: FRED primary → DBnomics fallback; International: DBnomics primary |
| Caching | In-memory TTL cache (1h rates, 24h GDP/unemployment) |
| Dependencies | `dbnomics` package added to `pyproject.toml` + `requirements.txt` |

### Phase 2: Wire Macro Data into Financial Models (Tier 1)

| System | File | Change |
|--------|------|--------|
| DCF Model | `src/models/dcf_model.py` | Optional `macro_service` for dynamic WACC (risk_free + beta × ERP + credit_spread) |
| Reward Functions | `src/models/reward_functions.py` | Dynamic risk-free rate in Sharpe/Sortino (was hardcoded 0.02) |
| Risk Manager | `src/agents/risk_manager.py` | Dynamic rate fetch, rate sensitivity stress test (+100bps), updated stress scenarios |
| Backtesting | `src/models/backtesting.py` | `risk_free_rate_series` in BacktestConfig, daily interest accrual on cash |
| Monte Carlo | `src/models/monte_carlo.py` | VIX-based volatility scaling, recession-probability drift adjustment |

### Phase 3: Market Condition Detection (Tier 2)

| System | File | Change |
|--------|------|--------|
| Strategy Selector | `src/agents/strategy_selector.py` | `_detect_market_condition()` implemented using T10Y2Y, VIX, UNRATE, CPI signals (was returning ALL_CONDITIONS) |
| Regime Detection | `src/models/regime_detection.py` | `MacroEnrichedRegimeDetector` combining price + macro signals with confidence scoring |
| RL State Builder | `src/models/state_builder.py` | `include_macro=True` block: fed rate, inflation, yield spread, VIX, credit spread, unemployment (6 features) |

### Phase 4: International Macro + Strategy Templates (Tier 3)

| System | File | Change |
|--------|------|--------|
| Macro Dashboard | `frontend/src/components/MacroDashboard.tsx` | International tab with ECB rates, Eurozone CPI, UK/Japan/China indicators, country selector |
| Strategy Creator | `src/agents/strategy_creator.py` | 6 macro-regime strategy templates (Rising Rates, Recession Hedge, Inflation Protection, Rate Cut Beneficiary, Global Diversification, Yield Curve Steepener) |
| Black-Litterman | `src/models/black_litterman.py` | `create_macro_views()` helper auto-generating views from yield curve, inflation, and rate path signals |

### Phase 5: API Routes + Admin Config

| Change | Details |
|--------|---------|
| `GET /macro/international` | International indicators by country via DBnomics |
| `GET /macro/rate/current` | Current risk-free rate (cached, country-selectable) |
| `GET /macro/regime` | Current macro regime classification with signal breakdown |
| `GET /macro/providers` | FRED + DBnomics health status and response times |
| Admin panel | Macro providers tab showing FRED/DBnomics circuit state, response times, and series coverage |

### DBnomics Integration: Test Summary

| Phase | Test File(s) | Count |
|-------|-------------|-------|
| 1: Client + Service | `test_dbnomics_client.py`, `test_macro_data_service.py` | 26 |
| 2: Financial Models | `test_macro_integration.py` | 13 |
| 3: Market Condition | (covered by model tests) | — |
| 4: Dashboard + Templates | `MacroDashboard.test.tsx`, `test_strategy_creator_macro.py`, `test_black_litterman_macro.py` | 34 |
| 5: Routes + Admin | `test_macro_phase4.py`, `test_macro_phase5.py` | 13 |
| **Total** | **8 test files** | **86** |

---

## Enhanced Alerts — Indicator Triggers — Phase K.6 (Feb 28, 2026)

Extended the existing user alert system with 7 technical indicator-based alert types, enabling users to set alerts that trigger on RSI levels, MACD crossovers, SMA crosses, and Bollinger Band breaches.

| Change | Details |
|--------|---------|
| AlertType enum extension | 7 new values: `rsi_above`, `rsi_below`, `macd_crossover`, `sma_cross_above`, `sma_cross_below`, `bollinger_upper`, `bollinger_lower` |
| Alembic migration | `034_indicator_alert_types` — uses `COMMIT/BEGIN` pattern for PostgreSQL enum extension |
| `IndicatorParams` schema | Pydantic model with `period`, `sma_short`, `sma_long`, `bb_window`, `bb_std` — configurable per alert |
| `IndicatorParamsData` dataclass | Service-layer dataclass mirroring the schema, with sensible defaults (period=14, sma_short=20, sma_long=50, bb_window=20, bb_std=2.0) |
| `IndicatorEvaluator` class | Static `evaluate()` method in `alert_service.py` — computes RSI, MACD, SMA, Bollinger using existing `src/tools/technical_indicators.py` functions |
| Indicator params storage | JSON-serialized into the existing `keyword` column (unused for indicator alerts) — avoids new DB column |
| `_last_valid()` helper | Extracts last non-NaN value from pandas Series with optional offset for crossover detection |
| Crossover detection | Compares previous bar vs current bar values for MACD signal line and SMA short/long crossovers |
| `evaluate_indicator_alerts()` | Batch evaluation method for all active indicator alerts via `DataProviderRouter` price history |
| Route updates | `alerts.py` — `IndicatorParamsData` conversion in `create_alert()`, `_ALERT_TYPE_ALIASES` extended |
| Frontend form | `alerts/page.tsx` — 12 alert types in optgroups (Price Alerts / Indicator Alerts), conditional indicator params panel |
| Frontend types | `types/api.ts` — `IndicatorParams` interface, `triggered_value`/`updated_at` on `UserAlert` |
| Frontend API | `lib/api.ts` — `alertsApi.create()` accepts `indicator_params` object |
| Create mutation | Typed conditional spread preserves TypeScript safety: `...(INDICATOR_TYPES.has(type) && { indicator_params: {...} })` |
| Backend tests | 68 tests in `test_alert_indicator_eval.py` (IndicatorEvaluator unit tests, params serialization, batch evaluation) |
| Frontend tests | 112 tests total (82 existing + 30 new indicator tests — optgroups, params panel, threshold logic, create payload, indicator alert display) |

## Sector Heatmap — Phase K.5 (Feb 28, 2026)

TreeMap visualization of sector performance using Recharts, color-coded by daily change with market-cap-weighted sizing. Extends the market movers backend with a dedicated heatmap endpoint.

| Change | Details |
|--------|---------|
| Backend endpoint | Extended `src/api/routes/market_movers.py` — `GET /market-movers/heatmap` with 300s cache TTL |
| Data pipeline | Combines `get_sector_performance()` + `get_sp500_constituents()` (or NASDAQ/Dow) + `get_bulk_quotes()` for full sector-stock data |
| `_build_heatmap()` | Groups stocks by sector, computes market-cap-weighted sector changes, sorts sectors and stocks by market cap descending |
| `_safe_float()` | Robust float sanitisation handling None, NaN, Inf, strings with configurable default |
| Custom cache TTL | `_get_cached()` extended to accept per-key TTL (heatmap uses 300s vs 60s for movers) |
| Index support | Three indices: `sp500`, `nasdaq`, `dowjones` — each maps to different FMP constituent list |
| Frontend page | `app/heatmap/page.tsx` — Recharts `Treemap` with custom SVG cell renderer |
| Color gradient | HSL-based `pctToColor()`: red (hue=0) at -5% → yellow (hue=60) at 0% → green (hue=120) at +5% |
| TreeMap cells | Custom `HeatmapCell` component renders symbol + change% text, adapts to cell size |
| Sector summary | Clickable sector badges with market cap and change percentage |
| Drill-down | Sector badge click opens stock table with symbol, name, price, change, market cap |
| Navigation | Stock click → `/analysis/?ticker=SYMBOL` in both TreeMap and drill-down views |
| Stats bar | Advancing/declining counts, total stocks, index name |
| Market cap footer | Total market cap, sector count, stock count |
| Error/empty states | Graceful error with retry button; empty sectors handled safely |
| Sidebar entry | GridFour icon in "Pulse" group |
| i18n | 5 languages (en, es, fr, pt, de) |
| Backend tests | 24 tests (safe float, build heatmap, cache TTL, endpoint validation) |
| Frontend tests | 19 tests (rendering, index selector, stats bar, sector badges, drill-down, navigation, error/empty states) |

## Stock Comparison Tool — Phase K.4 (Feb 28, 2026)

Side-by-side comparison of 2-5 stocks with company profiles, key financial metrics, normalized price overlay charts, and radar chart visualization.

| Change | Details |
|--------|---------|
| Backend route | `src/api/routes/stock_compare.py` — 1 endpoint with thread-safe in-memory cache (300s TTL) |
| `GET /market/compare` | Accepts `symbols` (comma-separated, 2-5 tickers) + `period` (1M/3M/6M/1Y/2Y/5Y); returns profiles, metrics, normalized prices |
| Parallel data fetching | `asyncio.gather()` fetches profiles + key metrics + historical prices concurrently for all symbols |
| Price normalization | Base=100 normalization for overlay charting — first available close becomes 100, enabling direct % comparison |
| Data sanitisation | `_safe_float()` / `_safe_str()` with inf/nan handling, `_extract_profile()`, `_extract_metrics()` helpers |
| Cache eviction | Expired-first, then oldest-25% when cache exceeds 64 entries |
| Frontend page | `app/compare/page.tsx` — multi-symbol selector, period selector, metrics table, price overlay chart, radar chart |
| Symbol selection | Reuses `TickerSearch` component, max 5 symbols with visual chips and remove buttons |
| Metrics comparison | Side-by-side table showing P/E, P/B, ROE, D/E, dividend yield, EV/EBITDA, etc. for all selected stocks |
| Price overlay | Lightweight Charts-style normalized price overlay using Recharts `LineChart` |
| Radar chart | Recharts `RadarChart` comparing key metrics across stocks on a normalized scale |
| Period return | Calculates % return over selected period for each stock |
| Sidebar entry | ArrowsLeftRight icon in "Intelligence" group |
| i18n | 5 languages (en, es, fr, pt, de) |
| Backend tests | 38 tests (cache, sanitisation, normalization, endpoints, period validation, error handling) |
| Frontend tests | 48 tests (layout, symbol selection, period selection, API triggering, results rendering, edge cases) |

## Financial Calendars Suite — Phase K.3 (Feb 28, 2026)

Exposed existing FMP calendar endpoints (earnings, dividends, IPO, economic) via new API routes, with a full frontend page featuring tab-based navigation, date range selection, and per-type sortable tables.

| Change | Details |
|--------|---------|
| Backend route | `src/api/routes/calendars.py` — 4 endpoints with thread-safe in-memory cache (300s TTL) |
| `GET /calendars/earnings` | Returns earnings calendar with EPS, revenue, and estimates; filterable by symbol |
| `GET /calendars/dividends` | Returns dividend calendar with ex-date, record/payment/declaration dates |
| `GET /calendars/ipo` | Returns IPO calendar with company, exchange, price range, shares |
| `GET /calendars/economic` | Returns economic events with actual/consensus/previous values and impact level |
| Data sanitisation | `_sanitise_earnings()`, `_sanitise_dividends()`, `_sanitise_ipo()`, `_sanitise_economic()` with `_safe_float()`/`_safe_str()` |
| Frontend page | `app/calendars/page.tsx` — 4 tabs (Earnings, Dividends, IPO, Economic) with date range picker |
| Earnings features | EPS beat/miss/in-line badges, compact revenue formatting (B/M/K), time-of-day indicator |
| Dividend features | Ex-date, dividend amount, adjusted dividend, record/payment/declaration dates |
| IPO features | Company name, exchange, price range, shares in compact format, "TBD" for pending symbols |
| Economic features | Impact badges (High/Medium/Low), actual vs consensus color coding, null preservation for future events |
| Sortable columns | Click any column header to sort; sort resets when switching tabs |
| Row click navigation | Click any stock row → `/analysis/?ticker=SYMBOL` |
| Sidebar entry | CalendarDots icon in "Pulse" group |
| i18n | 5 languages (en, es, fr, pt, de) |
| Backend tests | 53 tests (cache, sanitisation, endpoints, safe helpers) |
| Frontend tests | 38 tests (rendering, tabs, sorting, navigation, empty states, error states, date range) |

## Market Movers Dashboard — Phase K.2 (Feb 28, 2026)

Exposed existing `FMPClient.get_market_movers()` and `get_sector_performance()` via new API routes, with a full frontend page for daily movers and sector performance.

| Change | Details |
|--------|---------|
| Backend route | `src/api/routes/market_movers.py` — 2 endpoints with thread-safe in-memory cache (60s TTL) |
| `GET /market-movers/all` | Returns sanitised gainers, losers, and most active stocks |
| `GET /market-movers/sectors` | Returns sector performance with percentage changes |
| Data sanitisation | `_sanitise_movers()` and `_sanitise_sectors()` handle None, inf, nan, string-percent formats |
| Frontend page | `app/market-movers/page.tsx` — 4 tabs (Gainers, Losers, Most Active, Sectors) |
| Sortable tables | Click column headers to sort by symbol, company, price, change, or change % |
| Sector performance bars | Visual bar chart showing relative sector gains/losses |
| Row click navigation | Click any stock row → `/analysis/?ticker=SYMBOL` |
| Sidebar entry | Lightning icon in "Pulse" group |
| i18n | 5 languages (en, es, fr, pt, de) |
| Backend tests | 38 tests (cache, sanitisation, endpoints) |
| Frontend tests | 25 tests (rendering, tabs, sorting, navigation, error states) |

## Expert Chart Upgrade — Phase K.1 (Feb 28, 2026)

Replaced the limited `ExpertChart` (5 indicators, candlestick-only) with the full-featured `TradingChart` component in `ChartWrapper`. This is a frontend-only change — no new backend routes.

| Change | Details |
|--------|---------|
| `ChartWrapper.tsx` rewrite | 107 → 335 lines, now orchestrates TradingChart + IndicatorPanel + DrawingToolbar + SubIndicatorPane |
| Chart types | Candlestick, Heikin-Ashi, Line, Area, OHLC Bar, Baseline |
| Technical indicators | 15 indicators (SMA, EMA, BB, RSI, MACD, Stochastic, VWAP, etc.) with configurable parameters |
| Drawing tools | 7 tools (trendline, horizontal, ray, fibonacci, rectangle, text, crosshair) |
| Pattern detection | 11 candlestick patterns (doji, hammer, engulfing, etc.) |
| Volume histogram | Integrated below price chart |
| Data adapter | Volume fallback (`volume ?? 0`) bridges optional-volume props → required-volume TradingChart |
| Backend indicator data | useQuery fetches from `/analytics/indicators` when indicators are active |
| Sub-indicator panes | Non-overlay indicators (RSI, MACD, Stochastic) render in separate panes below main chart |
| Tests | 41 new tests (ChartWrapper.test.tsx) — mode switching, data adapter, indicator management, drawing management, timeframe, sub-panes, backend fetching |

## Code Audit Completion (Feb 27, 2026)

All 31 items from the 6-phase code audit resolved across 7 batches:

| Batch | Items | Highlights | Commit |
|-------|-------|------------|--------|
| 0 | #7 | AUDIT_INTEGRITY_KEY verified on VPS | — |
| 1 | #6, #19 | API key DB persistence, centralized REDIS_URL | `89a7bcb` |
| 2 | #3, #8, #9, #14, #15, #20, #26 | Risk questionnaire, Cmd+K search, circuit breaker consolidation | PR #24 |
| 3 | #4, #16, #18 | i18n translations, FMP_BASE_URL centralization | PR #25 |
| 4 | #28, E1-E6 | FinBERT sentiment, docs drift fixes | PR #26 |
| 5 | #29 | PWA support — service worker, install prompt, offline page | `3a9e6d8` |
| 6 | #31 | Portfolio comparison tool | `9e04660` |
| 7 | #10, #11 | Orphan service cleanup, notification architecture validation | `39f3ec8` |

## Feature Implementation & Production Fixes (Feb 19-20, 2026)

### New Features Deployed

| Feature | Tables | Migration | Commit |
|---------|--------|-----------|--------|
| WhatsApp Signal Distribution (Issue #12) | `signal_distribution_lists`, `signal_distribution_members`, `signal_sends` | `024_signal_distribution_tables` | Part of Issues #12/#14 batch |
| Admin Cost Dashboard (Issue #14) | `api_cost_tracking` | `025_api_cost_tracking` | Part of Issues #12/#14 batch |
| User Alerts | `user_alerts`, `alert_trigger_logs` | `022_user_alerts` | Part of SDLC scaffold |
| Strategy Origin Paragraphs | Column `origin_paragraph` on `investment_strategies` | `023_origin_paragraph` | Seeded 87/87 strategies |

### Production Sentry Fixes (Feb 20, 2026)

5 Sentry errors investigated and resolved:

| Sentry ID | Error | Root Cause | Fix |
|-----------|-------|-----------|-----|
| API-93 | `UndefinedColumn: origin_paragraph` on list_strategies (26 events) | Production DB at migration 021, ORM expected column from 023 | Manual `ALTER TABLE` + stamp Alembic to 025 |
| API-96 | `UndefinedColumn: origin_paragraph` on get_strategy_recommendations | Same root cause as API-93 | Same fix |
| API-99 | `UndefinedColumn: origin_paragraph` on get_platform_stats | Same root cause as API-93 | Same fix |
| API-95 | `HTTPException: Recommendation service temporarily unavailable` | Downstream of origin_paragraph failure | Resolved by fixing origin_paragraph |
| API-14 | `$SPY: possibly delisted; no price data found` (8 events) | All providers missing `get_price_history()` method, falling through to yfinance | Added `get_price_history()` to Polygon + Tiingo clients, fixed FMP path in DataProviderRouter |

### Data Provider Price History Fix

- Added `get_price_history()` to `PolygonClient` (uses `/v2/aggs/ticker` endpoint)
- Added `get_price_history()` to `TiingoClient` (uses `/tiingo/daily/{ticker}/prices` endpoint)
- Fixed FMP path in `DataProviderRouter` to use `FMPClient.get_historical_prices()` directly
- Added 10 new backend tests (5 Polygon, 5 Tiingo)
- Commit: `329368e`, all 7 CI jobs green including production deploy

### Migration State Fix

Production DB had tables from migrations 022-025 created by `Base.metadata.create_all()` (SDLC agents) but Alembic was at 021. Only the `origin_paragraph` column from migration 023 was missing. Fixed by:
1. `ALTER TABLE investment_strategies ADD COLUMN origin_paragraph TEXT;`
2. `alembic stamp 025_api_cost_tracking` (reconcile state)
3. `python scripts/seed_origin_paragraphs.py` (87/87 strategies seeded)

### Test Suite Status (Feb 26, 2026)

| Suite | Count | Status |
|-------|-------|--------|
| Backend (pytest) | 8,685 | ✅ All passing (0 failures, 0 errors) |
| Frontend (jest) | 2,383 | ✅ All passing (84% lines) |
| E2E (Playwright) | 98 | ✅ All passing |

### Recent Changes (Feb 25-26, 2026)

| Change | Commit | Notes |
|--------|--------|-------|
| Subscription tier restructuring | `51804af` | Enterprise removed; Free (3)/Starter (10)/Professional (unlimited) |
| Portfolio limits now tier-aware | `51804af` | `_get_max_portfolios()` reads from `subscription_tiers.max_portfolios` |
| Admin Redis health fix | `055858b` | `import settings` → `import config` (was masking ImportError) |
| Backend test coverage push | `4eeb598` | 7,175 → 8,685 tests (+1,510), 36 failures + 141 errors → 0 |
| Cmd+K command palette | `6ed54ee` | Global search across tickers, strategies, pages |
| Risk assessment questionnaire | `6ed54ee` | 5-question wizard, scoring 5-21, allocation recommendations |
| FMP URL centralization | `3de5591` | Hardcoded URLs → `settings.py` with env-var overrides |

---

## Audit Remediation (Feb 17-18, 2026)

7 batches of audit findings remediated, verified with full test suite after each batch.

| Batch | Scope | Commit | Tests |
|-------|-------|--------|-------|
| 1 | Constants centralization | `284ef27` | 6,939 |
| 2 | Argon2id backup codes + Redis AI budget | `9a7778b` | 6,944 |
| 3 | Frontend perf (template.tsx + loading skeletons) | `4c58e79` | 6,949 |
| 4 | JSON→JSONB + Float→Numeric (monetary columns) | `62db394` | 6,953 |
| 5 | Real backtests via BacktestEngine + yfinance | `1f1dff2` | 6,954 |
| 6 | CI hardening, version alignment, signal guard | `e5b3e5a` | 6,958 |
| 7 | Idempotency middleware fix (user_id crash) | `98d0be1` | 6,967 |
| 8 | GDPR deletion + Float→Numeric + i18n full coverage | `dc88d94` | 9,361 |

### Audit Debt Status (verified Feb 18)

| Item | Status | Notes |
|------|--------|-------|
| Idempotency keys | ✅ Implemented | Middleware + DB model + tests; fixed user_id=None crash |
| Webhook persistence | ✅ Implemented | WebhookEventLog model + Stripe handler persists to DB + dedup |
| Dead letter queue | ✅ Implemented | Celery task_failure signal → DB + admin retry/resolve endpoints |
| Response model coverage | ✅ ~96% | 310/324 endpoints have response_model; remaining are streaming/downloads |
| i18n | ✅ Complete | 5 languages, 632 keys each, custom system, 47/48 pages wired (~98%) |
| Float→Numeric (monetary) | ✅ Complete | 34 columns in Batch 4 + 19 columns in Batch 8 = 53 total monetary columns |
| GDPR account deletion | ✅ Batch 8 | Cascading delete service with audit trail |
| Row-level security | ✅ App-level | All routes filter by current_user.id; no DB-level RLS (acceptable) |
| SSR migration | ⏸ By Design | Static export for Hostinger hosting; would require Node.js runtime |

---

## A+ Hardening & Test Coverage Push (Feb 15-16, 2026)

### 9-Batch Quality Improvement (commit `c1169cb`)
CI & Config, Error handling, Frontend UX, Performance, response_model enforcement,
Type safety, Code quality, Testing validation, and DevOps improvements.

### Backend Test Coverage (commits `c0f2a17`, `eabcccf`)
- 237 new tests (6,110 → 6,347), coverage 79% → 81%
- Fixed useStreaming stale closure bug
- Eliminated all 13 grandfathered C901 complexity exemptions

### A+ Hardening Fixes (commit `05ac137`)
- Fixed 22 failing backend tests (auth Redis leak, WS/hypothesis importorskip, JWT config)
- Fixed 175+ ruff errors (88 StrEnum, 51 SQLAlchemy `.is_()`, 1 F821 bug, unused imports)
- Added `error.tsx` to 11 route segments
- Updated Dockerfile from Python 3.11-slim → 3.13-slim
- Logged 3 swallowed exceptions (broker, audit, data_providers)
- Added `tsc --noEmit` to CI + fixed 2 TS errors

### Frontend Test Coverage Push (commit `a5fa4c6`)

| Metric | Before | After |
|--------|--------|-------|
| Statements | 52.61% | **83.10%** |
| Branches | 24.47% | **70.83%** |
| Functions | 34.65% | **77.33%** |
| Lines | 53.96% | **84.21%** |
| Tests | 671 | **2,360** |
| Suites | 62 | **73** |

37 test files rewritten/created covering 26 pages, 8 components, and 3 hooks.

### Portfolio Duplicate Name Fix (Feb 16, 2026)
- **Sentry**: STRATEGY-INVESTOR-API-R — `IntegrityError: duplicate key value violates unique constraint "uq_user_portfolio_name"`
- **Fix**: Added `IntegrityError` catch in `create_portfolio` route → returns 409 Conflict with user-friendly message
- **Root cause**: No error handling around `db.commit()` for the unique constraint on `(user_id, portfolio_name)`

### CI/CD Format Fix (Feb 16, 2026)
- `ruff format --check src/` was failing on 27 files
- Applied `ruff format src/` to auto-format all 27 files

---

## Comprehensive TypeScript Typing Overhaul (Feb 15, 2026)

**Commit:** `41483c0` — pushed to `main`, deployed to production

### Summary
Created a fully typed frontend codebase with zero `any` in production code:

| Metric | Value |
|--------|-------|
| Typed interfaces created | 178+ in `frontend/src/types/api.ts` |
| API functions annotated | 258 with explicit return types |
| `any` in production code | **0** (test files excluded) |
| Files changed | 40 (+2,501 / −671 lines) |
| Build errors fixed | 100+ across iterative build→fix cycle |

### Key Changes
- ✅ Created `frontend/src/types/api.ts` — centralized TypeScript interfaces mirroring backend Pydantic schemas
- ✅ Annotated all 258 API functions in `frontend/src/lib/api.ts` with explicit return types
- ✅ Eliminated ALL `any` types from production code (40 files across app/, components/, lib/, types/)
- ✅ Added proper null/undefined handling with `?? 0`, `|| ""`, `?? undefined` fallback defaults
- ✅ Fixed Recharts `shape` prop types, `Record<string, unknown>` vs specific interface conflicts
- ✅ Fixed array vs object return type mismatches (backend returns `{ actions: [...] }`, not bare arrays)
- ✅ Frontend build passing, deployed to production, zero Sentry errors

### Audit Impact
- §2 Type Safety score: **6/10 → addressed** (zero `any`, full interface coverage)
- Frontend code quality significantly improved for maintainability and refactoring safety

---

## Comprehensive Production Audit (Feb 8, 2026)

**215 findings identified and fixed across 10 audit phases:**

| Phase | Scope | Fixes |
|-------|-------|-------|
| Phase 0 | Codebase Reconnaissance | 7 |
| Part 1 | UX & Frontend Design (§1.1–§1.9) | 81 |
| Part 2.1 | Security & Authentication | 9 |
| Part 2.2 | CI/CD & Infrastructure Security | 10 |
| Part 2.3 | Data Protection & Input Validation | 9 |
| Part 3 | Database & Data Models | 9 |
| Part 4 | API & Backend Logic | 12 |
| Part 5 | Services & Business Logic | 11 |
| Part 6 | Testing & CI/CD Quality | 14 |
| Part 7 | Frontend Code Quality & Architecture | 15 |
| Part 8 | Documentation, Configuration & DevOps | 13 |
| Part 9 | Performance & Scalability | 12 |
| Part 10 | Final Integration & Cross-Cutting | 13 |
| **Total** | | **215** |

**Key improvements:**
- Version canonicalized to 5.3.0 across all files
- All GitHub Actions SHA-pinned with least-privilege permissions
- Auto-rollback on failed deploy with pre-migration DB backup
- Parallel async fetching (asyncio.gather) for market data
- Shared Redis connection pool across cache/rate-limiter/response-cache
- DB pool tuned: size=10, max_overflow=20
- Graceful shutdown with connection draining
- Requirements documentation split into 13 feature modules
- Data dictionary expanded from 24 to 68 documented tables

## Analytics Fix Deployment (Feb 8, 2026)

### Advanced Analytics OHLCV Data Fix
- ✅ **Root cause**: `analytics_service.py` used `config.YFINANCE_API_KEY` (placeholder) instead of `FMP_API_KEY`
- ✅ **Root cause**: Used deprecated `/api/v3` URL; all other services use `/stable`
- ✅ **Fix**: Migrated to `FMP_API_KEY = os.getenv("FMP_API_KEY", "")` with `FMP_STABLE_URL = "https://financialmodelingprep.com/stable"`
- ✅ Intraday endpoint: `/stable/historical-chart/{interval}?symbol=TICKER`
- ✅ Daily endpoint: `/stable/historical-price-eod/full?symbol=TICKER`
- ✅ Added `_resample_bars()` for weekly/monthly OHLCV aggregation from daily data
- ✅ Safety guard: early return with error log when `FMP_API_KEY` is not set

### Portfolio Creation Fix (Feb 8, 2026)
- ✅ **Root cause**: Stacking `@router.post("")` and `@router.post("/")` on the same function caused FastAPI to only register the trailing-slash variant
- ✅ **Symptom**: Frontend `POST /api/v1/portfolios` (no trailing slash) returned 405 Method Not Allowed
- ✅ **Fix**: Used `router.add_api_route("", create_portfolio, methods=["POST"])` to register both path variants
- ✅ Verified: portfolio creation returns 201 Created with correct data
### Backtest RSC Flight Data Fix (Feb 8, 2026)
- ✅ **Root cause**: Clicking "Run Backtest" with expired JWT triggered 401 → refresh also 401 → hard redirect to `/login` (no trailing slash)
- ✅ **Symptom**: Next.js detected URL mismatch (`/login` vs `trailingSlash: true`), fetched `/login/index.txt` RSC payload → raw flight data (`1:"$Sreact.fragment"...`) displayed in browser
- ✅ **Fix layer 1 — API client** (`api.ts`): All auth redirects now use trailing slash (`/login/`). Added `_skipAuthRedirect` config flag so components can handle 401 inline
- ✅ **Fix layer 2 — Nginx**: Enforces 301 trailing-slash redirect for directory URLs. Blocks direct `.txt` access (404) unless `_rsc` query param present. Serves RSC payloads as `text/x-component` instead of `text/plain`
- ✅ **Fix layer 3 — BacktestWidget**: Catches 401/403 errors inline, shows "Session Expired" prompt with login link instead of triggering hard redirect
- ✅ Verified: `/login` → 301 → `/login/` ✅, `/index.txt` (direct) → 404 ✅, `/index.txt?_rsc=...` → 200 `text/x-component` ✅
### Frontend Enhancements
- ✅ Added top 5 shares quick-selector: AAPL, MSFT, NVDA, AMZN, GOOGL
- ✅ Search input no longer pre-populated (empty state with prompt)
- ✅ Empty state with MagnifyingGlass icon: "Select a stock to get started"

### Deployment Verification
- ✅ Backend rsync’d to VPS, uvicorn restarted (PID 849969)
- ✅ Frontend rebuilt (`npx next build`) and uploaded to `/var/www/html/`
- ✅ API health check: v5.3.0 healthy
- ✅ Frontend: HTTP 200 on strategy-investor.com
- ✅ Test suite: 2501 passed, 0 failed, 88 skipped

## Recent Deployment (Feb 9, 2026 - v7.0.1 Data Provider Expansion)

### Data Provider Expansion
- ✅ Added Polygon.io client (`src/services/polygon_client.py`) — ticker overview, snapshots, fundamentals
- ✅ Added Tiingo client (`src/services/tiingo_client.py`) — meta, EOD prices, daily fundamentals, statements
- ✅ Updated `DataProviderRouter` — 4-provider failover: FMP → Polygon → Tiingo → yfinance
- ✅ Seeded DB with Polygon (17 field mappings) and Tiingo (13 field mappings)
- ✅ Total: 123 provider_field_mappings (FMP:48, yfinance:45, Polygon:17, Tiingo:13), 61 canonical_fields
- ✅ Both providers verified live on VPS (Polygon overview ✅, Tiingo meta+EOD ✅)

### Alpaca Direct Removal
- ✅ Removed all Alpaca config from `settings.py` (API keys, paper mode, live trading)
- ✅ Removed Alpaca direct fallback from `broker_adapter.py`
- ✅ Replaced Alpaca health checks with Polygon + Tiingo in `integration_monitor.py`
- ✅ Updated `BROKER_PRIORITY` from `snaptrade,alpaca_direct,paper` → `snaptrade,paper`
- ✅ VPS `.env` cleaned: Alpaca vars removed, Gemini/HF/Polygon/Tiingo keys added

### New Environment Variables
- `POLYGON_API_KEY` — Polygon.io API key
- `TIINGO_API_TOKEN` — Tiingo API token
- `GEMINI_API_KEY` — Google Gemini API key
- `HF_TOKEN` — Hugging Face access token
- `GEMINI_MODEL` — Gemini model name (default: `gemini-2.0-flash`)

### Test Suite
- ✅ 2631 passed, 0 failed, 88 skipped

---

## Test Coverage Push (Feb 12-13, 2026)

### Coverage Milestones
- **Before**: 2,631 tests, ~58% coverage
- **After**: 6,110 passing, 0 skipped — **80% line coverage**
- CI Python version upgraded from 3.11 → 3.13 to match development environment

### Test Batches
| Batch | Tests | Focus | Commit | Coverage |
|-------|-------|-------|--------|----------|
| Batch 1 | 629 | 6 service files | `595f454` | 58% → 64% |
| Batch 2 | 602 | 7 agent files | `6a60f72` | 64% → 70% |
| Batch 3 | 509 | API routes (6 files) | `b45dec3` | ~70% |
| Batch 4a | 169 | Money-critical paths | `f0e3468` | 75% |
| Batch 4b | 151 | Resilience + webhooks + portfolios | `4e76f10` | — |
| Batch 4c | 181 | Analytics + technical + AI ops | `971872d` | — |
| Batch 4d | 176 | Valuation + factor models + SEC | `6b8df3d` | — |
| Batch 4e+4f | 268 | Claude + alt data + more | `78218ba` | 80% |
| Money files | 100 | Billing/webhooks/trading | `83444e5` | 80% |

### Money File Coverage (Feb 13, 2026)
| File | Coverage |
|------|----------|
| `billing.py` (routes) | 100% |
| `webhooks.py` (routes) | 100% |
| `billing_models.py` | 100% |
| `stripe_service.py` | 99% |
| `trading.py` (routes) | 98% |
| `billing_service.py` | 97% |
| `paper_trading_engine.py` | 97% |
| `webhook_handler.py` | 96% |
| `portfolio_sync_service.py` | 96% |
| `broker_adapter.py` | 93% |
| `broker.py` (routes) | 87% |

### Known Pre-Existing Failures (5)
- `test_broker_routes_coverage.py::TestConnectBroker` (4 tests) — AsyncMock side_effect Python 3.11 incompatibility (fixed by CI upgrade to 3.13)
- `test_broker_routes_coverage.py::TestBatchOrders::test_batch_partial_failure` — related to above

---

## Remediation Batch R1–R6 (Feb 13–14, 2026)

Six large-effort improvements identified in the Feb 13 audit (105.56/150, C+) and implemented:

| # | Recommendation | Scope | Key Changes |
|---|----------------|-------|-------------|
| R1 | N+1 Query Elimination | Backend | Shared `apply_pagination`, `apply_sorting` query helpers in 5 route files; shared `httpx.AsyncClient` |
| R2 | Lazy-loaded Recharts | Frontend | Dynamic `import()` for all chart components, reduces initial JS bundle ~40% |
| R3 | Client-island SSR Conversion | Frontend | 12 pages converted to server components with `"use client"` islands |
| R4 | Unified Pagination | API | `PaginationParams` dependency injected across 7 routes; consistent `page`/`page_size`/`total`/`pages` envelope |
| R5 | Resilience Facade & Docs | Docs + Backend | CHANGELOG.md, CONTRIBUTING.md, LICENSE, data_dictionary.md created; resilience facade pattern |
| R6 | Response Model Schemas | API | ~70 Pydantic response model classes; `response_model=` on 88 endpoints (44% coverage) |

### Re-Audit Results (Feb 14, 2026)
- **Score:** 115.5 / 150 (77.0%, B−) — up from 105.56 / 150 (70.4%, C+)
- **Delta:** +9.94 points
- **Criticals:** 32 → 22 (−10)
- **Warnings:** 68 → 52 (−16)
- Full report: [AUDIT_REPORT_2026-02-14.md](AUDIT_REPORT_2026-02-14.md)

---

## Production Bug Fixes & Navigation Rebrand (Feb 14, 2026)

### 10 Production Issues Fixed (commit `78c08b1`)

| # | Issue | Root Cause | Fix |
|---|-------|-----------|-----|
| 1 | Billing page crash | `TypeError: can't compare offset-naive and offset-aware datetimes` in `billing.py` | Normalize naive timestamps to UTC before comparison |
| 2 | Reports generation failing | API URL mismatch (`/reports/generate` vs `/reports`) + unauthenticated download | Fixed URL in `api.ts`, added authenticated blob download in reports page |
| 3 | Crypto page spinner forever | No error handling — `isError` state never checked | Added `isError`, error banner, retry button, `staleTime` |
| 4 | Tax page fake download buttons | Buttons with no click handlers | Removed non-functional buttons, added proper status messages |
| 5 | Options ticker selection broken | `null`/`0` price silently accepted | Added price fallback chain with graceful degradation |
| 6 | API Keys not saving | PATCH vs PUT method mismatch with backend | Changed `api.patch` → `api.put` |
| 7 | Language selector overlap | z-index too low, margin too small | Increased to `z-[60]`, added `mb-2`, `w-40`, `max-h-56 overflow-y-auto` |
| 8 | Navigation unscalable | 22 flat items in sidebar, no grouping | Redesigned into 6 branded collapsible groups |

### Navigation Rebrand (commit `e49e08a`)

Sidebar redesigned into 6 branded collapsible groups with emoji identifiers:

| Group | Emoji | Pages |
|-------|-------|-------|
| **Pulse** | 🟢 | Dashboard, Watchlist, News & Signals, Alerts |
| **Playbooks** | ⭐ | Strategy Explorer ★, All Strategies, Community |
| **Intelligence** | 🧠 | AI Stock Analysis, Options Hub, Crypto, Advanced Charts |
| **Wealth** | 💰 | Portfolios, Trading, Performance, Tax Center |
| **Academy** | 🎓 | Learn |
| **System** | ⚙️ | Broker, API Keys, Billing, Settings, Data Export |

- Pulse auto-expands on initial load
- Active route's group auto-expands on navigation
- Collapsible headers with caret indicators
- i18n: All 5 languages updated (EN, ES, FR, DE, PT)

### i18n Expansion
- Registered French (`fr.json`) — was on disk but unregistered
- Created German (`de.json`) — 421 keys
- Created Portuguese (`pt.json`) — 421 keys
- `SUPPORTED_LOCALES` updated: `["en", "es", "fr", "de", "pt"]`

### Deployment Verification
- ✅ Frontend built and deployed to VPS (`/var/www/html/`)
- ✅ Backend deployed and restarted (billing fix)
- ✅ CI/CD: All 5 jobs green (Lint ✅, Build ✅, Test ✅, Security ✅, Deploy ✅)
- ✅ Commit `e49e08a` pushed to `origin/main`

---

## AI Signal Fix & Unified TickerSearch (Feb 14–15, 2026)

### AI Signal & Alerts Fix (commit `23e678f`)
- ✅ Fixed `recorded_at` → `created_at` column name in `LLMProviderHealthLog` (was causing 500 on AI signals page)
- ✅ Added auto-suggest to News AI Signals ticker search
- ✅ Fixed alert conditions using wrong comparison operators

### Unified TickerSearch Component (commit `083d0cd`)
- ✅ Created shared `TickerSearch` component (`frontend/src/components/TickerSearch.tsx`, ~280 lines)
- ✅ Features: auto-suggest dropdown, popular stocks quick-picks (8 tickers), asset type filter (Stocks/ETFs/Options/Crypto/Forex), keyboard support, click-outside-close
- ✅ Integrated into 8 pages replacing inline implementations:
  - Analysis (`/analysis`)
  - Options Hub (`/options`)
  - Trading (`/trading`)
  - Advanced Analytics (`/analytics/advanced`)
  - Watchlist (`/watchlist`) — AddStockModal
  - News Signals (`/news`) — signal ticker search
  - News Alert Modal (`/news`) — alert creation modal
  - Alerts (`/alerts`)
- ✅ Removed duplicated `POPULAR_STOCKS` / `TOP_SHARES` constants from individual pages
- ✅ Frontend build successful (0 errors), deployed to production
- ✅ Commit `083d0cd` pushed to `origin/main`

### Ticker Search Backend Fix (commit `927014a`)
- ✅ Fixed `MarketService.search()` — method did not exist, causing 500 on every search (Sentry STRATEGY-INVESTOR-API-N/P, 16 events)
- ✅ 3-layer search: local universe (164 tickers, <1ms) → FMP stable API fallback (~400ms) → Redis 24h cache (<1ms repeat)
- ✅ `FMPClient.search()`: uses FMP Stable `search-symbol` + `search-name` endpoints
- ✅ TickerSearch frontend: 300ms debounce added to prevent per-keystroke API calls
- ✅ Search endpoint no longer costs credits (was 1 credit per keystroke)
- ✅ Sentry issues resolved: STRATEGY-INVESTOR-API-N, STRATEGY-INVESTOR-API-P
- ✅ Commit `927014a` pushed to `origin/main`

### MVP Launch Checklist (commit `7d9e565`)
- ✅ **Stripe verified**: Webhook live at `api.strategy-investor.com/api/v1/webhooks/stripe` (enabled, 14 event types), 3 products × 2 prices configured
- ✅ **Password reset fixed**: Frontend API URLs corrected (`/forgot-password` → `/password/reset-request`, `/reset-password` → `/password/reset-confirm`). Email delivery verified.
- ✅ **Uptime monitoring**: Health check cron (every 5 min) pings API `/health` + frontend, email alert on failure. Tested — alert delivered within 30 seconds.
- ✅ **Legal pages verified**: Terms of Service (326 lines), Privacy Policy (322 lines), Investment Disclaimer (233 lines) — all comprehensive, dated Feb 1, 2026.
- ✅ **Mobile responsiveness**: 4 fixes applied — analysis grids `cols-4` → `cols-2 sm:cols-4`, AllocationDonut flex-wrap, portfolios table `overflow-x-auto`.
- ✅ **Compliance cron jobs**: Created `scripts/run_scheduled_task.py` (Celery-free task runner). 4 new cron jobs: stale recommendation purge (daily), audit log cleanup (weekly), compliance report (weekly), suitability reassessment (monthly).
- ✅ Commit `7d9e565` pushed to `origin/main`, CI passed.

---

## Recent Deployment (Feb 9, 2026 - Phase 7)

### SnapTrade Broker Integration & Rebalancing (§14 / v7.0)
- ✅ SnapTrade webhook endpoint (`POST /api/v1/broker/webhook`) with HMAC-SHA256 signature verification
- ✅ Webhook URL: `https://api.strategy-investor.com/api/v1/broker/webhook` (registered in SnapTrade dashboard, test passed 200)
- ✅ 9 webhook event handlers: CONNECTION_ADDED/DELETED/BROKEN/FIXED, ACCOUNT_HOLDINGS_UPDATED, ACCOUNT_TRANSACTIONS_UPDATED, NEW_ACCOUNT_AVAILABLE, USER_REGISTERED, CONNECTION_ATTEMPTED
- ✅ PortfolioSyncService: full position sync from SnapTrade + paper trading
- ✅ RebalancingAgent: 3 modes (manual/semi_auto/full_auto) with drift detection
- ✅ Fernet encryption for broker credentials at rest (`BROKER_ENCRYPTION_KEY`)
- ✅ OAuth callback frontend page (`/broker/callback/`) with Suspense wrapper — calls `POST /broker/callback-confirm` to update connection status from PENDING → CONNECTED
- ✅ `POST /broker/callback-confirm` endpoint: confirms SnapTrade connection, fetches brokerage name from SnapTrade accounts API
- ✅ `GET /broker/providers` endpoint: returns available provider status (paper, snaptrade)
- ✅ Replaced hardcoded broker list with SnapTrade Connection Portal (dynamic 50+ brokerage selection)
- ✅ 5 new broker API endpoints (sync positions, rebalance analyze/execute, synced positions, portfolio summary)
- ✅ Migration 009: 3 new tables (synced_portfolio_positions, rebalance_recommendations, rebalance_executions)
- ✅ Nginx: Snap-Trade-Signature header forwarding configured
- ✅ Test suite: 2630 passed, 88 skipped

---

## Previous Deployment (Feb 7, 2026 - Phase 3)

### Broker Integration (§3)
- ✅ Multi-broker adapter pattern: SnapTrade + Paper Trading (Alpaca Direct removed in v7.0.1)
- ✅ Paper trading engine with virtual $100K balance, order history, positions
- ✅ Broker connection management (connect, disconnect, status, health, callback-confirm, providers)
- ✅ Frontend `/broker` page with SnapTrade Connection Portal integration, account overview, order placement, positions table
- ✅ 22 API endpoints under `/api/v1/broker/*` (incl. callback-confirm, providers, sync, rebalance)

### Advanced Analytics (§9)
- ✅ 14 technical indicators: SMA, EMA, Bollinger, RSI, MACD, Stochastic, ATR, ADX, OBV, VWAP, CCI, Williams %R, ROC, MFI
- ✅ Support/resistance computation via 3 methods (pivot_cluster, volume_profile, fractal)
- ✅ Chart state persistence per user per ticker
- ✅ Frontend `/analytics/advanced` page with interactive indicator selection
- ✅ 6 API endpoints under `/api/v1/analytics/*`

### News & AI Signal Discovery (§10)
- ✅ AI-powered signal generation from news articles (heuristic + Claude/Grok reasoning)
- ✅ Sentiment comparison with divergence detection
- ✅ Alert system for signal subscriptions (strong_signal, divergence, any_signal)
- ✅ Frontend `/news` page rebuilt with 3 tabs (Market News, AI Signals, Alerts)
- ✅ 7 API endpoints under `/api/v1/news/*`

### Database Migration
- ✅ Migration `008_phase3` applied: 8 new tables, 5 PostgreSQL enums
- ✅ Tables: broker_connections, paper_trading_accounts, paper_trading_positions, paper_trading_orders, chart_states, support_resistance_cache, news_signal_cache, news_alerts

### Testing
- ✅ 47 new tests: paper trading (9), analytics indicators (24), news signals (14)
- ✅ All tests passing
- ✅ Frontend TypeScript build successful (0 errors)

## Recent Fixes (Feb 4, 2026 - Evening)

### Portfolio Functionality Complete Overhaul
- ✅ Fixed `UserPortfolio` model - added missing columns:
  - `capital` (NUMERIC 15,2) - Initial investment amount
  - `current_value` (NUMERIC 15,2) - Current portfolio value
  - `total_return` (NUMERIC 15,2) - Total return amount
  - `positions` (JSONB) - Stock positions storage
- ✅ Added `name` property alias for API compatibility (`portfolio_name` → `name`)
- ✅ Fixed all portfolio API routes to use correct column names
- ✅ Added GET `/portfolios/{id}/positions` endpoint
- ✅ Enhanced list portfolios response with `holdings_count`, `total_gain_loss`, `total_gain_loss_percent`

### Strategy Explorer Enhancements
- ✅ Added "Create Portfolio" button in Step 4 (was just "Confirm Allocation")
- ✅ Added `createPortfolioMutation` using `portfolioApi.create()`
- ✅ Added "Analyze" button for each stock in Step 3 table
- ✅ "Analyze" links to `/analysis?symbol={ticker}` for deep stock analysis
- ✅ Added `Actions` column to aligned stocks table

### Frontend API URL Fix
- ✅ Fixed `src/lib/api.ts` default URL from `http://localhost:8000` to `https://api.strategy-investor.com`
- ✅ Rebuilt and redeployed Next.js static frontend
- ✅ All API calls now correctly route to production server

### Database Migration Applied
```sql
-- Added to user_portfolios table
ALTER TABLE user_portfolios ADD COLUMN capital NUMERIC(15, 2);
ALTER TABLE user_portfolios ADD COLUMN current_value NUMERIC(15, 2);
ALTER TABLE user_portfolios ADD COLUMN total_return NUMERIC(15, 2) DEFAULT 0;
ALTER TABLE user_portfolios ADD COLUMN positions JSONB;
```

## Recent Fixes (Feb 4, 2026)

### Strategy Recommendations Performance
- ✅ Added `dynamic_expected_return` column to `investment_strategies` table
- ✅ Added `last_return_calculated_at` timestamp for tracking
- ✅ Dynamic returns now pre-calculated during weekly refresh (not on-demand)
- ✅ Recommendations endpoint reduced from **16.8s → 0.13s**
- ✅ FMP-only mode enabled (no Yahoo Finance 429 errors)

### Strategy Alignment Optimization
- ✅ Weekly refresh now fetches stock data ONCE and reuses across all strategies
- ✅ Alignments limited to top 20 per strategy (was 50-98)
- ✅ 83 strategies now have alignment data
- ✅ Aligned stocks endpoint reduced from **93s → 0.24s**
- ✅ Data reuse prevents redundant FMP API calls

### Database Updates
```sql
-- New columns added to investment_strategies table
ALTER TABLE investment_strategies ADD COLUMN dynamic_expected_return FLOAT;
ALTER TABLE investment_strategies ADD COLUMN last_return_calculated_at TIMESTAMP;
```

### Fundamental & Technical Analysis (Feb 4, 2026)
- ✅ Updated `FundamentalAnalyst` to use FMP API as primary data source
- ✅ Updated `TechnicalAnalyst` to use FMP historical prices as primary
- ✅ Added yfinance as automatic fallback when FMP fails
- ✅ Fundamental analysis returns: current price, intrinsic value, DCF, ratios, FMP ratings
- ✅ Technical analysis returns: trend, RSI, MACD, support/resistance levels
- ✅ Data provider fallback pattern ensures resilience against API issues

### AI Committee & Valuations (Feb 4, 2026)
- ✅ Added `convene_committee()` method to Director class
- ✅ AI Committee now features multi-agent debate (Fundamental, Technical, Risk Manager perspectives)
- ✅ Fixed DCF calculation to handle negative FCF (banks like JPM)
  - Uses average of positive FCF years when latest year is negative
  - JPM now correctly shows DCF: $281.22, DDM: $181.71
- ✅ Fixed FMP field name mappings (`marketCap` vs `mktCap`, `lastDividend` vs `lastDiv`)
- ✅ All valuation models now working: DCF, DDM, Comparable Company, Residual Income
- ✅ Added 30+ comprehensive financial ratios to fundamental analysis

### AI Professor (Feb 4, 2026)
- ✅ Migrated from OpenAI to Claude API (claude-sonnet-4-20250514)
- ✅ Added Grok API (grok-2-latest) as fallback
- ✅ `/explain` endpoint now properly returns educational content
- ✅ API keys configured in systemd service file for reliability

### Service Reliability (Feb 4, 2026)
- ✅ Updated systemd service with `ExecStartPre` to kill orphan processes on port 8000
- ✅ Added `--workers 1` to uvicorn to prevent orphan worker processes
- ✅ API keys now set as Environment variables in service file (avoids .env parsing issues)
- ✅ Login page updated with inline error banners

## Recent Fixes (Feb 3, 2026)

### JavaScript Errors
- ✅ Fixed "non-finite" TypeError in all chart components
- ✅ Added `isFinite()` validation throughout Charts.tsx, BacktestWidget.tsx, analysis/page.tsx
- ✅ Fixed division by zero in SectorBarChart

### Backend API
- ✅ Added SafeJSONEncoder to handle inf/nan values in JSON responses
- ✅ Created `/api/v1/market/quote/{symbol}` endpoint (was returning 404)
- ✅ Integrated FMP API with fallback to yfinance
- ✅ ETF-to-Index mapping for free tier compatibility:
  - SPY → ^GSPC (S&P 500)
  - QQQ → ^IXIC (NASDAQ Composite)
  - DIA → ^DJI (Dow Jones)
  - IWM → ^RUT (Russell 2000)
  - VIX → ^VIX

### User Authentication
- ✅ Admin account configured
- ✅ Login and session management working

## Current Data Status

### Working Endpoints

```bash
# Market quotes (real-time)
GET /api/v1/market/quote/{symbol}
# Example: AAPL returns $268.75 (-0.45%)

# Market overview
GET /api/v1/market/overview
# Returns SPY, QQQ, DIA, IWM, VIX with real prices

# Deep analysis (AI + sentiment)
POST /api/v1/analysis/deep
# Body: {"symbol": "AAPL"}
# Returns: AI verdict, sentiment score, overall recommendation
```

### Data Providers

#### Financial Modeling Prep (FMP)

- Status: ✅ Active (Primary)
- Tier: Upgraded (300 requests/minute)
- Coverage: Stock quotes, profile data, DCF valuations, financial ratios, historical prices
- Limitation: No ETF data (using index proxies)

#### Polygon.io (Massive)

- Status: ✅ Active (Secondary)
- Coverage: Ticker overview, company info, market cap, SIC industry, real-time snapshots
- Note: Snapshot endpoint requires paid plan upgrade; overview endpoint active

#### Tiingo

- Status: ✅ Active (Tertiary)
- Coverage: EOD prices, daily fundamentals (P/E, P/B, PEG, market cap, enterprise value)
- Note: Financial statements available via statements endpoint

#### yfinance (Yahoo Finance)

- Status: ✅ Fallback provider (4th)
- Coverage: Stock prices, fundamentals, historical data
- Use: Last-resort fallback when FMP, Polygon, and Tiingo all fail
- Note: May hit rate limits (429) with heavy usage

## Database Population

### Seeded Data (34 populated tables)
- ✅ `stock_strategy_alignments` — 1,512 rows (weekly refresh via `refresh_alignments.py`)
- ✅ `strategy_asset_classes` — 312 rows (seeded via `seed_strategies.py`)
- ✅ `strategy_factors` — 220 rows (seeded via `seed_strategies.py`)
- ✅ `strategy_book_recommendations` — 187 rows (seeded via `seed_book_recommendations.py`)
- ✅ `provider_field_mappings` — 123 rows (seeded via `seed_provider_mappings.py`)
- ✅ `investment_strategies` — 87 rows (seeded via `seed_strategies.py`)
- ✅ `canonical_fields` — 61 rows (seeded via `seed_provider_mappings.py`)
- ✅ `fundamental_analysis_cache` — 36 rows (runtime + `refresh_fundamental_cache.py`)
- ✅ `kpi_definitions` — 35 rows (seeded via `seed_kpis.py`)
- ✅ `platform_config` — 34 rows (seeded via `seed_platform_config.py`)
- ✅ `system_settings` — 25 rows (seeded via `seed_app_defaults.py`)
- ✅ `asset_classes` — 16 rows (seeded via `seed_strategies.py`)
- ✅ `system_config` — 16 rows (seeded via `seed_platform_config.py`)
- ✅ `ai_provider_config` — 3 rows (seeded via `seed_app_defaults.py`)
- ✅ `announcement_banners` — 1 row (seeded via `seed_app_defaults.py`)
- ✅ `system_alerts` — 1 row (seeded via `seed_app_defaults.py`)
- ✅ Plus 18 smaller tables (users, portfolios, orders, caches, etc.)

### Remaining 30 Empty Tables
- User-generated at runtime (custom_strategies, watchlists, paper_trading_*, etc.)
- Auto-populating caches (valuation_history, analysis_results, strategy_performance)
- No further pre-seeding possible or needed

### Stocks in Database
AAPL, MSFT, GOOGL, AMZN, NVDA, META, TSLA, JPM, V, WMT, PG, HD, MA, DIS, NFLX, ADBE, CRM, INTC, AMD, COST

### Seeding Scripts
- `/scripts/seed_strategies.py` — Strategies, factors, asset classes, and relationships
- `/scripts/seed_provider_mappings.py` — Data provider field mappings (FMP, yfinance, Polygon, Tiingo)
- `/scripts/seed_book_recommendations.py` — Curated book recommendations per strategy category
- `/scripts/seed_platform_config.py` — Platform config + system config defaults
- `/scripts/seed_app_defaults.py` — AI provider config, system settings, banners, alerts
- `/scripts/seed_kpis.py` — KPI definitions
- `/scripts/seed_minimal.py` — Minimal stock data via market quotes
- `/scripts/seed_fmp_simple.py` — FMP profile data (rate-limited)
- `/scripts/refresh_fundamental_cache.py` — Full fundamental analysis refresh
- `/scripts/refresh_alignments.py` — Strategy alignment refresh + performance snapshots

## Known Issues & Workarounds

### 1. Data Provider Failover Chain
**Implementation:** FMP → Polygon → Tiingo → yfinance (circuit-breaker failover)
**Benefits:**
- Resilience against single or multi-provider failures
- Automatic recovery via circuit breakers (5-failure threshold, 120s recovery)
- 4 providers ensure near-zero downtime for market data
- DB-driven field normalization (canonical fields mapped per provider)
**Code Locations:**
- `src/services/data_provider_router.py` — `DataProviderRouter` with circuit breakers
- `src/services/fmp_client.py` — FMP primary client
- `src/services/polygon_client.py` — Polygon client (overview + snapshot)
- `src/services/tiingo_client.py` — Tiingo client (meta, EOD, fundamentals, statements)
- `src/agents/fundamental_analyst.py` — `_analyze_with_fmp()` / `_analyze_with_yfinance()`
- `src/agents/technical_analyst.py` — `_fetch_with_fmp()` / `_fetch_with_yfinance()`

### 2. FMP Tier Information
**Status:** Upgraded to 300 requests/minute
**Impact:** Significantly improved data fetching capability
**Benefits:**
- Can fetch data for larger universes without rate limits
- Faster batch operations for stock analysis
- More responsive real-time quotes
- FMP-only mode eliminates Yahoo 429 errors

### 3. Fundamental Data Display
**Status:** ✅ Resolved
**Solution:** Rewrote fundamental analyst to use FMP with Polygon/Tiingo/yfinance failover
**Benefits:**
- DCF valuations from FMP
- Financial ratios populated
- Analyst price targets included
- Company ratings (A-F grade)

### 4. Sector Performance
**Issue:** All sectors show 0% change
**Impact:** Sector comparison charts not useful
**Root Cause:** FMP sector endpoint returns empty array on free tier
**Workaround:** Could use sector ETF quotes (XLK, XLF, etc.) via index proxies
**Status:** Not yet implemented

## Production Environment Details

### VPS Configuration
- **Provider:** Hostinger
- **Server:** <YOUR_VPS_HOST> (<YOUR_VPS_IP>)
- **OS:** Ubuntu 24.04 LTS
- **RAM:** Available
- **Storage:** Available

### Services Running
```bash
# FastAPI API (managed by systemd)
systemctl status strategy-investor-api

# PostgreSQL
Port: 5432 (localhost only)
Database: roboadvisor

# Redis
Port: 6379 (localhost only)

# Nginx
Reverse proxy for api.strategy-investor.com + static files for strategy-investor.com
```

### Environment Variables (VPS)
All secrets are stored in `/opt/robo-advisor/.env` on the VPS (chmod 600, owned by `appuser`).
See `.env.example` for the full list of required environment variables.

## Next Steps

### Immediate
1. ~~Fix Advanced Analytics OHLCV data~~ ✅ Done (Feb 8, 2026)
2. Run `/scripts/refresh_fundamental_cache.py init --universe sp500_top`
3. Run `/scripts/refresh_alignments.py` for strategy matching
4. ~~Enable systemd service for auto-restart on reboot~~ ✅ Done

### Short-term
1. Implement sector performance using sector ETF proxies
2. Add cron job for daily data refresh
3. ~~Set up proper logging rotation~~ ✅ Done
4. ~~Upgrade FMP tier for broader data access~~ ✅ Done (300 req/min)

### Medium-term
1. Implement Redis caching for analytics responses
2. Add monitoring/alerting for service health (Sentry DSN)
3. Optimize database queries for faster analysis
4. WebSocket real-time price streaming

## Testing Checklist

- [x] Frontend loads without JavaScript errors
- [x] User can log in successfully
- [x] Market overview shows real data
- [x] Stock quotes return real prices
- [x] Deep analysis returns AI verdict
- [x] Strategy Explorer loads aligned stocks quickly (~0.24s)
- [x] Strategy recommendations load quickly (~0.13s)
- [x] Strategy alignment calculates scores
- [x] Fundamental tab shows financial ratios
- [x] Technical tab shows indicators
- [ ] Sector performance shows real data
- [x] Broker page loads and connects (Phase 3)
- [x] Paper trading orders execute (Phase 3)
- [x] Advanced analytics indicators render (Phase 3 + OHLCV fix Feb 8)
- [x] News AI signals generate (Phase 3)
- [x] News alerts CRUD works (Phase 3)

## Support & Maintenance

### Daily Checks
- Verify API is responding: `curl https://api.strategy-investor.com/api/v1/health`
- Check error logs: `tail -f /var/log/uvicorn.log`
- Monitor rate limit usage

### Weekly Tasks
- Review database growth
- Check for failed analysis requests
- Update cached data if needed
- Run strategy alignment refresh: `python scripts/refresh_alignments.py`
- Dynamic returns are calculated automatically during weekly refresh

### On API Rate Limit Reset
```bash
# On VPS, run full data seeding
cd /opt/robo-advisor
.venv/bin/python scripts/refresh_fundamental_cache.py init --universe sp500_top

# Verify data
.venv/bin/python -c "
from src.database.connection import get_db_session
from src.services.fundamental_cache import FundamentalAnalysisCache
with get_db_session() as db:
    count = db.query(FundamentalAnalysisCache).count()
    print(f'Cached analyses: {count}')
"
```

## Performance Metrics

### Current Response Times
- Market quote: ~200ms
- Market overview: ~2s (5 quotes)
- Deep analysis: ~2-3s (cached)
- Deep analysis: ~15-20s (fresh)
- Strategy recommendations: ~130ms (optimized Feb 4, 2026)
- Aligned stocks: ~240ms (optimized Feb 4, 2026)

### Database
- Connections: Low (under 10 concurrent)
- Query performance: Good
- Cache hit rate: N/A (minimal data)

---

**Documentation:** See `/docs` folder for detailed technical specs
