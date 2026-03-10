# 🚀 Multi-Agent AI Robo-Advisor: Technical Requirements Specification — v6.0 Enhancement Package

**Version:** 6.0.0
**Status:** Planning
**Last Updated:** February 6, 2026
**Python Version:** ≥3.11
**Live URL:** <https://strategy-investor.com>
**Base Document:** REQUIREMENTS v5.2.0

---

## Implementation Status (v6.0 Features)

| Component | Status | Notes |
| ----------- | -------- | ------- |
| **Custom Strategy Creator** | 🔲 Planned | User-built strategies from DB KPIs (max 4) |
| **Strategy Detail Pages + Affiliate Links** | 🔲 Planned | Explanation pages with Amazon book links |
| **SnapTrade Integration** | 🔲 Planned | Multi-broker aggregator, Alpaca fallback |
| **Multi-Provider DB Architecture** | 🔲 Planned | Abstracted data layer for multiple providers |
| **Enhanced Tooltips & AI Professor Expansion** | 🔲 Planned | App-wide info buttons + landing page professor |
| **Portfolio Creation Fix + Export** | 🔲 Planned | Fix bugs, add export functionality |
| **Admin Panels** | 🔲 Planned | Full platform administration suite |
| **Jurisdiction, Currency & Language** | 🔲 Planned | i18n/l10n, tax rules, market regulation |
| **Advanced Analytics (MetaTrader-like)** | 🔲 Planned | Professional charting, drawing tools, indicators |
| **Stock News & AI Signal Discovery** | 🔲 Planned | Dedicated news hub with AI buy/sell signals |
| **UX/Navigation Overhaul** | 🔲 Planned | Full audit, dead link fixes, flow improvements |
| **LLM Provider Overhaul (Gemini Primary)** | 🔲 Planned | Gemini as primary, Claude/Grok fallback, response caching |

---

## Table of Contents

1. [Custom Strategy Creator](#1-custom-strategy-creator)
2. [Strategy Detail Pages & Affiliate Links](#2-strategy-detail-pages--affiliate-links)
3. [SnapTrade Broker Integration](#3-snaptrade-broker-integration)
4. [Multi-Provider Database Architecture](#4-multi-provider-database-architecture)
5. [Enhanced Tooltips & AI Professor Expansion](#5-enhanced-tooltips--ai-professor-expansion)
6. [Portfolio Creation Fix & Export](#6-portfolio-creation-fix--export)
7. [Admin Panels](#7-admin-panels)
8. [Jurisdiction, Currency & Language System](#8-jurisdiction-currency--language-system)
9. [Advanced Analytics (MetaTrader-like)](#9-advanced-analytics-metatrader-like)
10. [Stock News & AI Signal Discovery](#10-stock-news--ai-signal-discovery)
11. [UX & Navigation Overhaul](#11-ux--navigation-overhaul)
12. [LLM Provider Overhaul — Gemini Primary](#12-llm-provider-overhaul--gemini-primary)

---

## 1. Custom Strategy Creator

### 1.1 Overview

Allow users to build their own bespoke investment strategies by selecting up to 4 Key Performance Indicators (KPIs) from the database, setting thresholds for each, and saving the strategy. Users can choose to keep strategies private or publish them to the shared strategy universe for other users to discover.

### 1.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| SC-001 | User | Browse all available KPIs in the database | I can pick the metrics that matter to me |
| SC-002 | User | Select up to 4 KPIs for my strategy | My strategy is focused and manageable |
| SC-003 | User | Set a threshold/condition per KPI (e.g., RSI < 30) | I define clear entry/exit criteria |
| SC-004 | User | Name and describe my strategy | I can identify it later |
| SC-005 | User | Save my strategy as private or published | I control who can see my strategy |
| SC-006 | User | Edit or delete my custom strategies | I can refine my approach over time |
| SC-007 | User | See published community strategies | I can learn from other users |
| SC-008 | Admin | Moderate published strategies | Inappropriate content is removed |

### 1.3 Acceptance Criteria

- [ ] **AC-SC-001:** Display a searchable/filterable KPI picker with all available metrics from DB
- [ ] **AC-SC-002:** KPIs include fundamental (P/E, ROE, D/E, etc.), technical (RSI, MACD, ADX, etc.), risk (VaR, Beta, Sharpe, etc.), and sentiment metrics
- [ ] **AC-SC-003:** Enforce a maximum of 4 KPI selections per strategy
- [ ] **AC-SC-004:** Each KPI selection allows a condition operator (>, <, >=, <=, between, equals) and numeric threshold(s)
- [ ] **AC-SC-005:** Strategy requires: name (max 100 chars), description (max 500 chars), risk level (1-10), time horizon, investment category
- [ ] **AC-SC-006:** Saved strategies integrate with the existing Strategy-First Flow (section 3 of v5.2)
- [ ] **AC-SC-007:** Published strategies appear in the strategy recommendation engine alongside system strategies
- [ ] **AC-SC-008:** User can toggle visibility (private/published) at any time
- [ ] **AC-SC-009:** Community strategies show author username, creation date, and a "used by X users" counter
- [ ] **AC-SC-010:** Custom strategies run through the same weekly batch alignment job as system strategies

### 1.4 Database Models

```python
# KPI Registry — all selectable metrics
class KPIDefinition(Base):
    __tablename__ = 'kpi_definitions'

    id: int (PK)
    name: str  # e.g., "RSI (14-day)"
    key: str (unique, indexed)  # e.g., "rsi_14"
    category: KPICategory  # fundamental, technical, risk, sentiment
    description: str  # Plain-language explanation
    unit: str  # e.g., "ratio", "percentage", "dollars", "score"
    default_operator: str  # e.g., "<", ">", "between"
    default_threshold: float
    min_value: float (nullable)
    max_value: float (nullable)
    data_source: str  # e.g., "fmp", "calculated", "yfinance"
    is_active: bool (default True)

class KPICategory(str, Enum):
    FUNDAMENTAL = "fundamental"
    TECHNICAL = "technical"
    RISK = "risk"
    SENTIMENT = "sentiment"
    GROWTH = "growth"
    VALUATION = "valuation"

# Custom Strategy — user-created
class CustomStrategy(Base):
    __tablename__ = 'custom_strategies'

    id: int (PK)
    user_id: UUID (FK → users.id, indexed)
    name: str (max 100)
    description: str (max 500)
    risk_level: int (1-10)
    time_horizon: TimeHorizon  # short, medium, long
    investment_category: str  # growth, value, income, momentum, etc.
    is_published: bool (default False)
    is_approved: bool (default True)  # admin moderation flag
    used_count: int (default 0)
    created_at: datetime
    updated_at: datetime

    # Unique constraint: (user_id, name)

# KPI Selection — links KPIs to custom strategies
class StrategyKPISelection(Base):
    __tablename__ = 'strategy_kpi_selections'

    id: int (PK)
    strategy_id: int (FK → custom_strategies.id, on_delete CASCADE)
    kpi_id: int (FK → kpi_definitions.id)
    operator: str  # ">", "<", ">=", "<=", "between", "=="
    threshold_value: float
    threshold_value_upper: float (nullable)  # for "between" operator
    priority: int (1-4)  # ordering within strategy

    # Unique constraint: (strategy_id, kpi_id)
    # Check constraint: priority BETWEEN 1 AND 4
    # Check constraint: max 4 selections per strategy_id
```

### 1.5 API Endpoints

| Method | Endpoint | Description | Credits |
| -------- | ---------- | ------------- | --------- |
| GET | `/api/v1/kpis` | List all available KPIs (filterable by category) | 0 |
| GET | `/api/v1/kpis/{id}` | Get KPI detail with description | 0 |
| POST | `/api/v1/strategies/custom` | Create a new custom strategy | 5 |
| GET | `/api/v1/strategies/custom` | List user's custom strategies | 0 |
| GET | `/api/v1/strategies/custom/{id}` | Get strategy detail | 0 |
| PATCH | `/api/v1/strategies/custom/{id}` | Update strategy (name, KPIs, visibility) | 0 |
| DELETE | `/api/v1/strategies/custom/{id}` | Delete strategy (soft delete) | 0 |
| GET | `/api/v1/strategies/community` | List published community strategies | 0 |
| POST | `/api/v1/strategies/custom/{id}/publish` | Toggle publish status | 0 |

### 1.6 UI Flow

```text
┌───────────────────────────────────────────────────────────────┐
│ Step 1: Name & Describe Strategy                              │
│ ┌──────────────────────┐ ┌────────────────────────────────┐  │
│ │ Strategy Name        │ │ Description                    │  │
│ │ [My Value Hunter   ] │ │ [Find undervalued stocks with ] │  │
│ └──────────────────────┘ │ [strong fundamentals         ] │  │
│                          └────────────────────────────────┘  │
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐          │
│ │ Risk Level   │ │ Time Horizon │ │ Category     │          │
│ │ [Moderate ▾] │ │ [Long-term ▾]│ │ [Value    ▾] │          │
│ └──────────────┘ └──────────────┘ └──────────────┘          │
│                              [Next →]                        │
└───────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌───────────────────────────────────────────────────────────────┐
│ Step 2: Select KPIs (max 4)                                   │
│ ┌─────────────────────────────────────────────────────────┐  │
│ │ 🔍 Search KPIs...                    Filter: [All ▾]   │  │
│ ├─────────────────────────────────────────────────────────┤  │
│ │ FUNDAMENTAL                                             │  │
│ │  ☑ P/E Ratio          ☐ P/B Ratio       ☐ ROE          │  │
│ │  ☐ Debt/Equity        ☐ Gross Margin    ☐ ROIC         │  │
│ │ TECHNICAL                                               │  │
│ │  ☑ RSI (14-day)       ☐ MACD           ☐ ADX           │  │
│ │ RISK                                                    │  │
│ │  ☐ Beta               ☑ Sharpe Ratio    ☐ VaR (95%)    │  │
│ │ SENTIMENT                                               │  │
│ │  ☐ News Sentiment     ☐ Social Score                    │  │
│ └─────────────────────────────────────────────────────────┘  │
│                                                               │
│ Selected (3/4):                                               │
│ ┌─────────────────────────────────────────────────────────┐  │
│ │ 1. P/E Ratio         [< ▾]  [15    ]     ℹ️  ✕         │  │
│ │ 2. RSI (14-day)      [< ▾]  [30    ]     ℹ️  ✕         │  │
│ │ 3. Sharpe Ratio      [> ▾]  [1.5   ]     ℹ️  ✕         │  │
│ └─────────────────────────────────────────────────────────┘  │
│                              [Next →]                        │
└───────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌───────────────────────────────────────────────────────────────┐
│ Step 3: Review & Save                                         │
│ ┌─────────────────────────────────────────────────────────┐  │
│ │ 📊 My Value Hunter                                      │  │
│ │ Find undervalued stocks with strong fundamentals         │  │
│ │ Risk: Moderate | Horizon: Long-term | Category: Value    │  │
│ │                                                          │  │
│ │ KPI Criteria:                                            │  │
│ │  • P/E Ratio < 15                                       │  │
│ │  • RSI (14-day) < 30                                    │  │
│ │  • Sharpe Ratio > 1.5                                   │  │
│ └─────────────────────────────────────────────────────────┘  │
│                                                               │
│ Visibility: ○ Private  ● Published                           │
│                                                               │
│               [Save Strategy]    [Back]                       │
└───────────────────────────────────────────────────────────────┘
```

### 1.7 Integration with Existing Strategy Flow

Custom strategies integrate seamlessly with the Strategy-First Flow (v4.0, section 3):

1. Custom strategies appear alongside system strategies in `get_recommended_strategies()`
2. The alignment score algorithm applies selected KPIs as filter criteria against the stock universe
3. Weekly batch job (`run_weekly_analysis()`) includes custom published strategies
4. Custom strategies are tagged with a "Community" or "Custom" badge in the UI
5. The existing `StockStrategyAlignment` table is reused — `strategy_id` can reference either `InvestmentStrategy` or `CustomStrategy` via a discriminator column or a unified strategies table

### 1.8 KPI Seed Data

The following KPIs should be pre-populated in the `kpi_definitions` table:

| Category | KPI Name | Key | Default Operator | Default Threshold |
| ---------- | ---------- | ----- | ------------------- | ------------------- |
| Fundamental | P/E Ratio | `pe_ratio` | < | 20.0 |
| Fundamental | P/B Ratio | `pb_ratio` | < | 3.0 |
| Fundamental | ROE | `roe` | > | 15.0 |
| Fundamental | Debt/Equity | `debt_to_equity` | < | 1.5 |
| Fundamental | Gross Margin | `gross_margin` | > | 30.0 |
| Fundamental | ROIC | `roic` | > | 12.0 |
| Fundamental | Dividend Yield | `dividend_yield` | > | 2.0 |
| Fundamental | Revenue Growth (3Y) | `revenue_cagr_3y` | > | 10.0 |
| Fundamental | EPS Growth (3Y) | `eps_cagr_3y` | > | 10.0 |
| Fundamental | Free Cash Flow Yield | `fcf_yield` | > | 5.0 |
| Fundamental | Current Ratio | `current_ratio` | > | 1.5 |
| Fundamental | Interest Coverage | `interest_coverage` | > | 3.0 |
| Fundamental | Payout Ratio | `payout_ratio` | < | 60.0 |
| Fundamental | PEG Ratio | `peg_ratio` | < | 1.5 |
| Technical | RSI (14-day) | `rsi_14` | < | 30.0 |
| Technical | MACD Signal | `macd_signal` | > | 0.0 |
| Technical | ADX (14-day) | `adx_14` | > | 25.0 |
| Technical | 50-day SMA vs Price | `sma_50_pct` | > | 0.0 |
| Technical | 200-day SMA vs Price | `sma_200_pct` | > | 0.0 |
| Technical | Bollinger Band Position | `bb_position` | between | 0.0–0.3 |
| Technical | Stochastic %K | `stochastic_k` | < | 20.0 |
| Technical | Williams %R | `williams_r` | < | -80.0 |
| Risk | Beta | `beta` | < | 1.2 |
| Risk | Sharpe Ratio (1Y) | `sharpe_1y` | > | 1.0 |
| Risk | Sortino Ratio | `sortino` | > | 1.5 |
| Risk | Max Drawdown (1Y) | `max_drawdown_1y` | > | -20.0 |
| Risk | VaR 95% (30d) | `var_95_30d` | > | -10.0 |
| Risk | Volatility (Annualized) | `volatility_annual` | < | 25.0 |
| Sentiment | News Sentiment Score | `news_sentiment` | > | 0.3 |
| Sentiment | Social Sentiment Score | `social_sentiment` | > | 0.2 |
| Growth | Revenue Growth (YoY) | `revenue_growth_yoy` | > | 10.0 |
| Growth | Earnings Growth (YoY) | `earnings_growth_yoy` | > | 10.0 |
| Valuation | EV/EBITDA | `ev_ebitda` | < | 15.0 |
| Valuation | Price/Sales | `price_to_sales` | < | 5.0 |
| Valuation | Price/FCF | `price_to_fcf` | < | 20.0 |

---

## 2. Strategy Detail Pages & Affiliate Links

### 2.1 Overview

Each strategy (both system and custom) gets a dedicated detail page that explains what the strategy is, which KPIs it monitors, what thresholds are applied, historical performance context, and up to 3 recommended books with Amazon affiliate links. Admin can manage affiliate links from the admin panel.

### 2.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| SD-001 | User | See a full explanation of any strategy | I understand what I'm investing in |
| SD-002 | User | See which KPIs the strategy watches and at what thresholds | I understand the decision criteria |
| SD-003 | User | See recommended books for each strategy | I can educate myself further |
| SD-004 | Admin | Add/edit/remove Amazon affiliate links per strategy | Revenue is generated through referrals |
| SD-005 | Admin | Update book recommendations per strategy | Content stays relevant |

### 2.3 Acceptance Criteria

- [ ] **AC-SD-001:** Each strategy has a `/strategies/{id}/detail` page with full description
- [ ] **AC-SD-002:** KPI section shows each monitored metric with: name, threshold, plain-language explanation, and current pass/fail rate across the stock universe
- [ ] **AC-SD-003:** Display up to 3 book recommendations with: title, author, cover image, short description, Amazon affiliate link
- [ ] **AC-SD-004:** Affiliate links use proper `tag=` parameter for Amazon Associates tracking
- [ ] **AC-SD-005:** Admin panel section for managing book recommendations per strategy (CRUD)
- [ ] **AC-SD-006:** Book recommendation cards are visually distinct (card layout with cover thumbnail)
- [ ] **AC-SD-007:** Affiliate link clicks tracked for analytics (click count per book per strategy)
- [ ] **AC-SD-008:** "Learn More" section with AI Professor integration for each KPI on the page
- [ ] **AC-SD-009:** Show historical backtested performance summary if data is available

### 2.4 Database Models

```python
class StrategyBookRecommendation(Base):
    __tablename__ = 'strategy_book_recommendations'

    id: int (PK)
    strategy_id: int (indexed)  # Can reference system or custom strategy
    strategy_type: str  # "system" or "custom"
    title: str (max 200)
    author: str (max 100)
    description: str (max 500)
    cover_image_url: str (nullable)
    amazon_affiliate_url: str
    amazon_asin: str (nullable)  # Amazon Standard Identification Number
    display_order: int (1-3)
    is_active: bool (default True)
    click_count: int (default 0)
    created_at: datetime
    updated_at: datetime
    created_by: UUID (FK → users.id)  # Admin who added it

    # Unique constraint: (strategy_id, strategy_type, display_order)
```

### 2.5 API Endpoints

| Method | Endpoint | Description | Credits |
| -------- | ---------- | ------------- | --------- |
| GET | `/api/v1/strategies/{id}/detail` | Full strategy detail page data | 0 |
| GET | `/api/v1/strategies/{id}/books` | Get book recommendations | 0 |
| POST | `/api/v1/admin/strategies/{id}/books` | Add book recommendation (admin) | 0 |
| PATCH | `/api/v1/admin/strategies/{id}/books/{bookId}` | Update book recommendation | 0 |
| DELETE | `/api/v1/admin/strategies/{id}/books/{bookId}` | Remove book recommendation | 0 |
| POST | `/api/v1/strategies/{id}/books/{bookId}/click` | Track affiliate click | 0 |

### 2.6 Strategy Detail Page Layout

```text
┌───────────────────────────────────────────────────────────────┐
│ ← Back to Strategies                                          │
│                                                               │
│ 📊 Dividend Growth Strategy                     [Use Strategy]│
│ ─────────────────────────────────────────────────────────────  │
│ Focus on companies with consistent dividend increases that     │
│ provide reliable income with potential for capital growth.     │
│                                                               │
│ Risk: Moderate | Horizon: Long-term | Category: Income        │
│ Created by: System | Used by: 342 investors                   │
│                                                               │
├───────────────────────────────────────────────────────────────┤
│ 📏 KPI Criteria                                          ℹ️   │
│                                                               │
│ ┌─────────────┬──────────┬──────────────────────────────────┐│
│ │ KPI         │Threshold │ What it means                    ││
│ ├─────────────┼──────────┼──────────────────────────────────┤│
│ │Dividend Yld │ > 2.5%   │ Annual dividend income relative  ││
│ │             │          │ to stock price.              ℹ️  ││
│ ├─────────────┼──────────┼──────────────────────────────────┤│
│ │Payout Ratio │ < 60%    │ Portion of earnings paid as      ││
│ │             │          │ dividends. Lower = safer.    ℹ️  ││
│ ├─────────────┼──────────┼──────────────────────────────────┤│
│ │ROE          │ > 15%    │ How efficiently the company uses  ││
│ │             │          │ shareholder equity.           ℹ️  ││
│ └─────────────┴──────────┴──────────────────────────────────┘│
│ 127 of 500 stocks currently pass all criteria                 │
│                                                               │
├───────────────────────────────────────────────────────────────┤
│ 📈 Historical Performance (Backtested)                        │
│ [Interactive chart: strategy vs S&P 500 over 1Y/3Y/5Y]       │
│                                                               │
├───────────────────────────────────────────────────────────────┤
│ 📚 Recommended Reading                                        │
│                                                               │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐                      │
│ │ [cover]  │ │ [cover]  │ │ [cover]  │                      │
│ │ The      │ │ Dividend │ │ The      │                      │
│ │Intelligent│ │ Growth   │ │ Little   │                      │
│ │ Investor │ │ Machine  │ │ Book of  │                      │
│ │          │ │          │ │ Dividends│                      │
│ │B. Graham │ │L. Roberts│ │ T. Carlson│                     │
│ │[View on  │ │[View on  │ │[View on  │                      │
│ │ Amazon →]│ │ Amazon →]│ │ Amazon →]│                      │
│ └──────────┘ └──────────┘ └──────────┘                      │
└───────────────────────────────────────────────────────────────┘
```

### 2.7 Default Book Recommendations

Pre-populate for system strategies:

| Strategy Type | Book 1 | Book 2 | Book 3 |
| --------------- | -------- | -------- | -------- |
| Value | The Intelligent Investor (Graham) | Security Analysis (Graham & Dodd) | The Little Book of Value Investing (Browne) |
| Growth | One Up on Wall Street (Lynch) | Common Stocks and Uncommon Profits (Fisher) | The Little Book That Beats the Market (Greenblatt) |
| Dividend Income | The Little Book of Big Dividends (Carlson) | Dividend Growth Machine (Roberts) | Get Rich with Dividends (Lichtenfeld) |
| Momentum | Stocks on the Move (Clenow) | Dual Momentum Investing (Antonacci) | Quantitative Momentum (Gray & Vogel) |
| Defensive | The Most Important Thing (Marks) | Margin of Safety (Klarman) | The Intelligent Asset Allocator (Bernstein) |
| Tech Growth | The Innovation Stack (McKelvey) | Zero to One (Thiel) | Blitzscaling (Hoffman) |

---

## 3. SnapTrade Broker Integration

### 3.1 Overview

Replace the direct Alpaca-only trading integration with SnapTrade as the primary broker aggregator, enabling users to connect 20+ brokerages (including Alpaca). Maintain direct Alpaca integration as a fallback. Build an in-app paper trading simulator for cases where SnapTrade or the connected broker does not support paper trading.

### 3.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| ST-001 | User | Connect my existing brokerage account | I can trade through the platform |
| ST-002 | User | Choose from 20+ brokers (Fidelity, IBKR, etc.) | I'm not locked into one broker |
| ST-003 | User | Use paper trading to practice | I don't risk real money while learning |
| ST-004 | User | See my real portfolio from my broker | I have a unified view |
| ST-005 | System | Fall back to direct Alpaca if SnapTrade fails | Trading remains available |
| ST-006 | Admin | Monitor broker connection health | I can troubleshoot issues |

### 3.3 Acceptance Criteria

- [ ] **AC-ST-001:** SnapTrade Connection Portal integration for user onboarding (OAuth flow)
- [ ] **AC-ST-002:** Support minimum brokers: Alpaca, Interactive Brokers, Fidelity, E*TRADE, Questrade, Webull, Chase
- [ ] **AC-ST-003:** Real-time holdings sync via SnapTrade Holdings API
- [ ] **AC-ST-004:** Order placement via SnapTrade Trade endpoints (market, limit orders)
- [ ] **AC-ST-005:** Direct Alpaca fallback with automatic failover if SnapTrade is unreachable
- [ ] **AC-ST-006:** Built-in paper trading simulator (see 3.6) when no paper trading available
- [ ] **AC-ST-007:** Account balance, buying power, portfolio value display from connected broker
- [ ] **AC-ST-008:** Order history aggregation across all connected accounts
- [ ] **AC-ST-009:** Connection status monitoring with health check alerts
- [ ] **AC-ST-010:** Secure credential handling — all tokens stored encrypted, never logged

### 3.4 Architecture

```text
┌─────────────────────────────────────────────────────────────────┐
│                        TRADING LAYER                             │
│                                                                  │
│  ┌──────────────┐    ┌──────────────┐    ┌───────────────────┐  │
│  │   Frontend    │───▶│  Trade       │───▶│  Broker           │  │
│  │  Order Form   │    │  Service     │    │  Aggregator       │  │
│  └──────────────┘    └──────────────┘    └───────┬───────────┘  │
│                                                   │              │
│                           ┌───────────────────────┼─────────┐   │
│                           │                       │         │   │
│                           ▼                       ▼         ▼   │
│                    ┌──────────────┐    ┌──────────┐ ┌────────┐  │
│                    │  SnapTrade   │    │  Alpaca  │ │  Paper │  │
│                    │  Adapter     │    │  Direct  │ │Trading │  │
│                    │              │    │  Adapter │ │Simulator│ │
│                    │ 20+ brokers  │    │(fallback)│ │(built-in│ │
│                    └──────────────┘    └──────────┘ └────────┘  │
│                           │                                      │
│              ┌────────────┼────────────┐                        │
│              ▼            ▼            ▼                        │
│        ┌──────────┐ ┌──────────┐ ┌──────────┐                  │
│        │ Fidelity │ │  IBKR    │ │ Webull   │  ...             │
│        └──────────┘ └──────────┘ └──────────┘                  │
└─────────────────────────────────────────────────────────────────┘
```

### 3.5 Database Models

```python
class BrokerConnection(Base):
    __tablename__ = 'broker_connections'

    id: int (PK)
    user_id: UUID (FK → users.id, indexed)
    provider: BrokerProvider  # snaptrade, alpaca_direct, paper
    provider_user_id: str (nullable)  # SnapTrade userId
    provider_user_secret: str (nullable, encrypted)  # SnapTrade userSecret
    brokerage_name: str  # e.g., "Fidelity", "Interactive Brokers"
    account_id: str (nullable)  # External account ID
    is_active: bool (default True)
    is_primary: bool (default False)
    connection_status: ConnectionStatus  # connected, disconnected, error
    last_sync_at: datetime (nullable)
    error_message: str (nullable)
    created_at: datetime
    updated_at: datetime

class BrokerProvider(str, Enum):
    SNAPTRADE = "snaptrade"
    ALPACA_DIRECT = "alpaca_direct"
    PAPER = "paper"

class ConnectionStatus(str, Enum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"
    PENDING = "pending"

class PaperTradingAccount(Base):
    __tablename__ = 'paper_trading_accounts'

    id: int (PK)
    user_id: UUID (FK → users.id, unique)
    balance: Decimal (default 100000.00)  # Starting virtual cash
    initial_balance: Decimal (default 100000.00)
    currency: str (default "USD")
    created_at: datetime
    updated_at: datetime

class PaperTradingPosition(Base):
    __tablename__ = 'paper_trading_positions'

    id: int (PK)
    account_id: int (FK → paper_trading_accounts.id)
    ticker: str (indexed)
    shares: Decimal
    avg_cost: Decimal
    opened_at: datetime
    updated_at: datetime

    # Unique constraint: (account_id, ticker)

class PaperTradingOrder(Base):
    __tablename__ = 'paper_trading_orders'

    id: int (PK)
    account_id: int (FK → paper_trading_accounts.id)
    ticker: str
    side: str  # "buy", "sell"
    order_type: str  # "market", "limit"
    quantity: Decimal
    limit_price: Decimal (nullable)
    filled_price: Decimal (nullable)
    status: str  # "pending", "filled", "cancelled", "rejected"
    submitted_at: datetime
    filled_at: datetime (nullable)
```

### 3.6 Paper Trading Simulator

Built-in paper trading for users who want to practice without connecting a real broker or when SnapTrade paper trading is unavailable.

**Features:**

- Virtual $100,000 starting balance (configurable by admin)
- Market orders filled at current market price (via FMP quote)
- Limit orders filled when market price crosses limit threshold
- Real-time P&L tracking using live quotes
- Full order history and position tracking
- Reset account capability (back to starting balance)
- Performance metrics: total return, win rate, average gain/loss

**Execution Logic:**

```python
class PaperTradingEngine:
    async def execute_order(self, order: PaperTradingOrder) -> PaperTradingOrder:
        """
        Execute a paper trading order.

        Market orders: Fill immediately at current quote.
        Limit orders: Queue and check on each quote refresh.

        Validates: sufficient balance (buy), sufficient shares (sell),
                   ticker exists, market hours (optional enforcement).
        """

    async def check_pending_limits(self) -> List[PaperTradingOrder]:
        """Check and fill any pending limit orders that have crossed."""

    async def get_portfolio_value(self, account_id: int) -> Decimal:
        """Calculate total portfolio value: cash + sum(shares * current_price)."""
```

### 3.7 Broker Adapter Interface

```python
from abc import ABC, abstractmethod

class BrokerAdapter(ABC):
    """Abstract interface for broker integrations."""

    @abstractmethod
    async def get_account(self) -> AccountInfo: ...

    @abstractmethod
    async def get_positions(self) -> List[Position]: ...

    @abstractmethod
    async def place_order(self, order: OrderRequest) -> OrderResponse: ...

    @abstractmethod
    async def get_order_history(self, limit: int = 50) -> List[OrderRecord]: ...

    @abstractmethod
    async def cancel_order(self, order_id: str) -> bool: ...

class SnapTradeAdapter(BrokerAdapter): ...
class AlpacaDirectAdapter(BrokerAdapter): ...
class PaperTradingAdapter(BrokerAdapter): ...

class BrokerAggregator:
    """Routes requests to appropriate adapter with fallback logic."""

    def get_adapter(self, user_id: UUID) -> BrokerAdapter:
        """
        Priority:
        1. SnapTrade (if connected and healthy)
        2. Alpaca Direct (if configured, as fallback)
        3. Paper Trading (always available)
        """
```

### 3.8 API Endpoints

| Method | Endpoint | Description | Credits |
| -------- | ---------- | ------------- | --------- |
| POST | `/api/v1/broker/connect` | Initiate SnapTrade connection portal | 0 |
| GET | `/api/v1/broker/connections` | List user's broker connections | 0 |
| DELETE | `/api/v1/broker/connections/{id}` | Disconnect a broker | 0 |
| GET | `/api/v1/broker/account` | Get active account details | 1 |
| GET | `/api/v1/broker/positions` | Get current positions | 1 |
| POST | `/api/v1/broker/orders` | Place an order | 5 |
| GET | `/api/v1/broker/orders` | Get order history | 1 |
| DELETE | `/api/v1/broker/orders/{id}` | Cancel pending order | 0 |
| POST | `/api/v1/broker/paper/reset` | Reset paper trading account | 0 |
| GET | `/api/v1/broker/health` | Check broker connection health | 0 |

### 3.9 Configuration

```bash
# SnapTrade
SNAPTRADE_CLIENT_ID=your_client_id
SNAPTRADE_CONSUMER_KEY=your_consumer_key

# Alpaca Fallback
ALPACA_API_KEY=your_api_key
ALPACA_API_SECRET=your_secret_key
ALPACA_PAPER=true

# Paper Trading
PAPER_TRADING_DEFAULT_BALANCE=100000
PAPER_TRADING_ENFORCE_MARKET_HOURS=false

# Broker Priority
BROKER_PRIORITY=snaptrade,alpaca_direct,paper
```

---

## 4. Multi-Provider Database Architecture

### 4.1 Overview

Refactor the database and data-fetching layer to accept information from multiple market data providers without being coupled to any single one. This enables seamless provider switching, data quality comparison, and resilience.

### 4.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| MP-001 | System | Fetch data from multiple providers | I have redundancy |
| MP-002 | System | Store provider metadata per data point | I can audit data provenance |
| MP-003 | Admin | See which providers are healthy | I can respond to outages |
| MP-004 | System | Automatically failover between providers | Service is uninterrupted |

### 4.3 Acceptance Criteria

- [ ] **AC-MP-001:** All market data records include `data_provider` and `fetched_at` fields
- [ ] **AC-MP-002:** Abstract data provider interface with implementations for FMP, yfinance, Alpha Vantage, and future providers
- [ ] **AC-MP-003:** Provider health tracking with circuit breaker pattern (open after 5 consecutive failures)
- [ ] **AC-MP-004:** Configurable provider priority per data type (e.g., FMP first for quotes, yfinance first for historical)
- [ ] **AC-MP-005:** Data normalization layer that maps provider-specific fields to unified schema
- [ ] **AC-MP-006:** Admin dashboard showing provider status, latency, and error rates
- [ ] **AC-MP-007:** Provider comparison mode (fetch from multiple, flag discrepancies)

### 4.4 Database Changes

```python
# Add to all market data tables
class ProviderMetadataMixin:
    data_provider: str  # "fmp", "yfinance", "alpha_vantage", etc.
    provider_request_id: str (nullable)  # For debugging
    fetched_at: datetime
    data_quality_score: float (nullable)  # 0-1, auto-calculated

class DataProviderConfig(Base):
    __tablename__ = 'data_provider_configs'

    id: int (PK)
    provider_name: str (unique)  # "fmp", "yfinance", "alpha_vantage"
    is_active: bool (default True)
    priority: int  # Lower = higher priority
    rate_limit_per_minute: int
    api_key_encrypted: str (nullable)
    base_url: str
    health_status: str  # "healthy", "degraded", "down"
    last_health_check: datetime
    consecutive_failures: int (default 0)
    circuit_breaker_open: bool (default False)
    circuit_breaker_reset_at: datetime (nullable)
    supported_data_types: JSON  # ["quotes", "fundamentals", "historical", "news"]
    created_at: datetime
    updated_at: datetime

class ProviderHealthLog(Base):
    __tablename__ = 'provider_health_logs'

    id: int (PK)
    provider_name: str (indexed)
    endpoint: str
    response_time_ms: int
    status_code: int
    is_success: bool
    error_message: str (nullable)
    recorded_at: datetime (indexed)
```

### 4.5 Data Provider Interface

```python
from abc import ABC, abstractmethod

class MarketDataProvider(ABC):
    """Abstract interface for market data providers."""

    @abstractmethod
    async def get_quote(self, ticker: str) -> QuoteData: ...

    @abstractmethod
    async def get_historical(self, ticker: str, period: str) -> pd.DataFrame: ...

    @abstractmethod
    async def get_fundamentals(self, ticker: str) -> FundamentalsData: ...

    @abstractmethod
    async def get_financial_statements(self, ticker: str, years: int) -> FinancialStatements: ...

    @abstractmethod
    async def search(self, query: str) -> List[SearchResult]: ...

    @abstractmethod
    async def health_check(self) -> ProviderHealth: ...

class FMPProvider(MarketDataProvider): ...
class YFinanceProvider(MarketDataProvider): ...
class AlphaVantageProvider(MarketDataProvider): ...

class DataProviderRouter:
    """Routes data requests to appropriate provider with failover."""

    async def get_quote(self, ticker: str) -> QuoteData:
        """Try providers in priority order, failover on error."""
        for provider in self._get_providers_by_priority("quotes"):
            try:
                return await provider.get_quote(ticker)
            except ProviderError:
                self._record_failure(provider)
                continue
        raise AllProvidersFailedError(ticker)
```

---

## 5. Enhanced Tooltips & AI Professor Expansion

### 5.1 Overview

Expand the existing AI Professor (ℹ️ buttons) from its current placement on valuation models, ratios, and technical indicators to cover the entire application. Additionally, integrate the AI Professor prominently on the landing page to make the platform welcoming for financial newcomers.

### 5.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| TP-001 | Newbie | See a friendly AI guide on the landing page | I'm not overwhelmed by financial jargon |
| TP-002 | Newbie | Click ℹ️ on anything I don't understand | I learn as I use the platform |
| TP-003 | User | Have a dedicated help/learn area | I can browse concepts at my own pace |
| TP-004 | User | Understand why strategies matter | I invest more effectively |

### 5.3 Acceptance Criteria

- [ ] **AC-TP-001:** Landing page features an AI Professor welcome section ("Your AI Investment Guide")
- [ ] **AC-TP-002:** Landing page AI Professor offers guided introductions: "What is a strategy?", "How does this platform work?", "What are KPIs?", "How to start investing"
- [ ] **AC-TP-003:** ℹ️ buttons added to all pages and sections listed in 5.5
- [ ] **AC-TP-004:** Dedicated `/learn` page with categorized concept browser
- [ ] **AC-TP-005:** AI Professor icon/area on navigation bar (persistent, accessible from any page)
- [ ] **AC-TP-006:** Hover tooltips (lightweight) for common terms + click for full AI explanation
- [ ] **AC-TP-007:** First-time user onboarding tour using AI Professor (optional, dismissible)
- [ ] **AC-TP-008:** All new ℹ️ explanations use the existing caching system (2 credits, free if cached)

### 5.4 Landing Page AI Professor Section

```text
┌───────────────────────────────────────────────────────────────┐
│                                                               │
│  🎓 Meet Your AI Investment Professor                        │
│  ─────────────────────────────────────                       │
│  New to investing? I'm here to help you understand           │
│  everything on this platform — and beyond.                   │
│                                                               │
│  ┌─────────────────┐  ┌─────────────────┐                   │
│  │ 📖 What is an   │  │ 🎯 Why do       │                   │
│  │ investment       │  │ strategies      │                   │
│  │ strategy?        │  │ matter?         │                   │
│  └─────────────────┘  └─────────────────┘                   │
│  ┌─────────────────┐  ┌─────────────────┐                   │
│  │ 📊 What are     │  │ 🚀 How to get   │                   │
│  │ KPIs and why    │  │ started with    │                   │
│  │ should I care?  │  │ this platform   │                   │
│  └─────────────────┘  └─────────────────┘                   │
│                                                               │
│  💬 Or ask me anything:  [Ask the Professor...         ] [→] │
│                                                               │
└───────────────────────────────────────────────────────────────┘
```

### 5.5 ℹ️ Button Placement Map

| Page | Section | Elements to get ℹ️ |
| ------ | --------- | --------------------- |
| **Landing** | Hero section | "AI-Powered", "Robo-Advisor", "Strategy-First" |
| **Landing** | Features grid | Each feature card |
| **Landing** | AI Professor section | See 5.4 |
| **Dashboard** | Market overview | Each index (S&P 500, NASDAQ, Dow, VIX) |
| **Dashboard** | Portfolio summary | Total value, daily change, allocation % |
| **Dashboard** | Sector chart | Each sector name |
| **Strategies** | Strategy cards | Risk level, time horizon, category, match score |
| **Strategies** | Custom creator | Each KPI in the picker |
| **Analysis** | Valuation models | ✅ Already exists |
| **Analysis** | Financial ratios | ✅ Already exists |
| **Analysis** | Technical indicators | ✅ Already exists |
| **Analysis** | AI Committee | Confidence score, recommendation terms |
| **Portfolio** | Holdings table | Weight, P&L, avg cost |
| **Portfolio** | Risk metrics | VaR, Sharpe, Max Drawdown, Beta |
| **Portfolio** | Allocation chart | Sector names, allocation percentages |
| **Trading** | Order form | Order types, market vs limit, stop loss |
| **Trading** | Account info | Buying power, equity, margin |
| **Billing** | Subscription tiers | Each tier's features |
| **Billing** | Credit system | What credits are, how they work |
| **Advanced Analytics** | All chart indicators | Every indicator name |
| **Advanced Analytics** | Drawing tools | Each tool type |

### 5.6 First-Time User Onboarding Tour

For users registering for the first time, offer an optional guided tour:

1. **Welcome** — "Let me show you around! This tour takes about 2 minutes."
2. **Dashboard** — "This is your command center. You'll see market data and your portfolio here."
3. **Strategies** — "Strategies are the key to successful investing. Start here to find one that fits your goals."
4. **Analysis** — "Want to deep-dive into a stock? This is where AI analyzes every angle."
5. **Trading** — "Ready to invest? Connect your broker or use paper trading to practice."
6. **AI Professor** — "Stuck on a term? Click any ℹ️ button and I'll explain it simply."

Implementation: Step-by-step overlay with highlight boxes, "Next"/"Skip" buttons, progress dots. Stored in user preferences as `onboarding_completed: boolean`.

---

## 6. Portfolio Creation Fix & Export

### 6.1 Overview

Fix existing bugs in the portfolio creation flow and add comprehensive export functionality for portfolio data.

### 6.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| PF-001 | User | Create a portfolio without errors | I can start tracking investments |
| PF-002 | User | Export my portfolio as PDF/Excel/CSV | I have records for my files or accountant |
| PF-003 | User | Export portfolio with performance history | I can analyze outside the platform |

### 6.3 Acceptance Criteria

- [ ] **AC-PF-001:** Full audit and fix of the portfolio creation flow (identify and resolve all current bugs)
- [ ] **AC-PF-002:** Portfolio creation validates: name uniqueness per user, at least 1 holding, allocations sum to 100%
- [ ] **AC-PF-003:** Export button visible on portfolio page (top right)
- [ ] **AC-PF-004:** Export formats: PDF (professional report), Excel (multi-sheet), CSV (raw data), JSON (API-friendly)
- [ ] **AC-PF-005:** PDF export includes: portfolio summary, holdings table, allocation pie chart, performance chart, risk metrics
- [ ] **AC-PF-006:** Excel export includes sheets: Summary, Holdings, Transactions, Performance, Risk Metrics
- [ ] **AC-PF-007:** CSV export includes: holdings with current prices, cost basis, P&L
- [ ] **AC-PF-008:** Export includes generation timestamp and disclaimer text

### 6.4 Export Button UI

```typescript
┌───────────────────────────────────────────────────────────────┐
│ My Growth Portfolio                    [📤 Export ▾]          │
│                                        ├─ 📄 PDF Report      │
│                                        ├─ 📊 Excel           │
│                                        ├─ 📋 CSV             │
│                                        └─ 🔧 JSON            │
└───────────────────────────────────────────────────────────────┘
```

### 6.5 API Endpoints

| Method | Endpoint | Description | Credits |
| -------- | ---------- | ------------- | --------- |
| POST | `/api/v1/portfolios` | Create portfolio (fixed) | 5 |
| GET | `/api/v1/portfolios/{id}/export/pdf` | Export as PDF | 3 |
| GET | `/api/v1/portfolios/{id}/export/excel` | Export as Excel | 2 |
| GET | `/api/v1/portfolios/{id}/export/csv` | Export as CSV | 1 |
| GET | `/api/v1/portfolios/{id}/export/json` | Export as JSON | 1 |

---

## 7. Admin Panels

### 7.1 Overview

Build a comprehensive admin dashboard accessible to `admin` and `super_admin` roles, providing full platform management capabilities including user management, billing oversight, strategy moderation, system health monitoring, content management, and configuration.

### 7.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| AP-001 | Admin | View and manage all users | I can handle support requests |
| AP-002 | Admin | Block/unblock users | I can enforce platform rules |
| AP-003 | Admin | Override billing/credits | I can resolve billing issues |
| AP-004 | Admin | Monitor system health | I can respond to incidents |
| AP-005 | Admin | Manage strategies and content | The platform stays curated |
| AP-006 | Admin | View platform analytics | I understand usage patterns |
| AP-007 | Super Admin | Configure platform settings | The platform adapts to needs |
| AP-008 | Admin | Manage affiliate links and book recommendations | Revenue optimization |

### 7.3 Acceptance Criteria

- [ ] **AC-AP-001:** Admin panel accessible at `/admin` route, restricted to admin/super_admin roles
- [ ] **AC-AP-002:** User management: list, search, view detail, edit role, block/unblock, delete (soft)
- [ ] **AC-AP-003:** Billing admin: view all subscriptions, override tier, adjust credits, view invoices, refund
- [ ] **AC-AP-004:** Strategy moderation: approve/reject published community strategies, edit system strategies
- [ ] **AC-AP-005:** System health dashboard: API provider status, DB performance, cache hit rates, error rates
- [ ] **AC-AP-006:** Platform analytics: DAU/MAU, strategy usage, popular stocks, credit consumption, revenue
- [ ] **AC-AP-007:** Content management: book recommendations, affiliate links, announcement banners
- [ ] **AC-AP-008:** Configuration: default paper trading balance, credit costs per action, feature flags
- [ ] **AC-AP-009:** Audit log: all admin actions logged with timestamp, admin user, and action details
- [ ] **AC-AP-010:** Blocked users see a clear message and cannot access the platform

### 7.4 Admin Panel Structure

```json
/admin
├── /admin/dashboard          — Overview metrics, quick stats
├── /admin/users              — User management
│   ├── /admin/users/{id}     — User detail / edit
│   └── /admin/users/blocked  — Blocked users list
├── /admin/billing            — Subscription & credit management
│   ├── /admin/billing/subscriptions
│   ├── /admin/billing/credits
│   └── /admin/billing/invoices
├── /admin/strategies         — Strategy moderation
│   ├── /admin/strategies/system
│   ├── /admin/strategies/community
│   └── /admin/strategies/pending
├── /admin/content            — Content management
│   ├── /admin/content/books  — Book recommendations / affiliate links
│   └── /admin/content/banners — Announcement banners
├── /admin/analytics          — Platform analytics
├── /admin/system             — System health & config
│   ├── /admin/system/health  — API/DB/Cache health
│   ├── /admin/system/providers — Data provider status
│   ├── /admin/system/config  — Platform configuration
│   └── /admin/system/audit   — Audit log
└── /admin/integrations       — Integration & package monitor (existing v4.2)
```

### 7.5 Admin Dashboard Widgets

```text
┌───────────────────────────────────────────────────────────────┐
│ Admin Dashboard                                    [Refresh]  │
├───────────────┬───────────────┬───────────────┬──────────────┤
│ Total Users   │ Active Today  │ Revenue (MTD) │ Credit Usage │
│   2,847       │     342       │   $4,210      │   45,230     │
│  +127 (30d)   │   +12% (7d)   │  +8% (MoM)   │  +15% (7d)  │
├───────────────┴───────────────┴───────────────┴──────────────┤
│                                                               │
│ System Health                                                 │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐         │
│ │ FMP API  │ │ Database │ │  Redis   │ │ SnapTrade│         │
│ │  ✅ OK   │ │  ✅ OK   │ │  ✅ OK   │ │  ⚠️ Slow │         │
│ │  12ms    │ │  8ms     │ │  2ms     │ │  245ms   │         │
│ └──────────┘ └──────────┘ └──────────┘ └──────────┘         │
│                                                               │
│ Recent Activity                    Pending Actions            │
│ • User "john@..." registered       • 3 strategies pending    │
│ • 45 analyses run (last hour)       • 1 user reported         │
│ • 2 orders executed                 • 2 affiliate links       │
│ • Provider yfinance recovered       •   need review           │
└───────────────────────────────────────────────────────────────┘
```

### 7.6 Database Models

```python
class AdminAuditLog(Base):
    __tablename__ = 'admin_audit_logs'

    id: int (PK)
    admin_user_id: UUID (FK → users.id, indexed)
    action: str  # "user.block", "billing.credit_adjust", "strategy.approve", etc.
    target_type: str  # "user", "strategy", "billing", "config"
    target_id: str  # ID of affected entity
    details: JSON  # Full action details (before/after values)
    ip_address: str
    created_at: datetime (indexed)

class PlatformConfig(Base):
    __tablename__ = 'platform_configs'

    id: int (PK)
    key: str (unique)  # e.g., "paper_trading.default_balance"
    value: JSON
    description: str
    category: str  # "trading", "billing", "features", "display"
    updated_by: UUID (FK → users.id)
    updated_at: datetime

class AnnouncementBanner(Base):
    __tablename__ = 'announcement_banners'

    id: int (PK)
    title: str
    message: str
    banner_type: str  # "info", "warning", "success", "promo"
    target_audience: str  # "all", "free", "paid", "new_users"
    is_active: bool (default False)
    starts_at: datetime
    ends_at: datetime (nullable)
    created_by: UUID (FK → users.id)
    created_at: datetime

class UserBlock(Base):
    __tablename__ = 'user_blocks'

    id: int (PK)
    user_id: UUID (FK → users.id, unique)
    blocked_by: UUID (FK → users.id)
    reason: str
    blocked_at: datetime
    unblocked_at: datetime (nullable)
```

### 7.7 API Endpoints (Admin)

| Method | Endpoint | Description |
| -------- | ---------- | ------------- |
| GET | `/api/v1/admin/dashboard` | Dashboard summary metrics |
| GET | `/api/v1/admin/users` | List/search users (paginated) |
| GET | `/api/v1/admin/users/{id}` | User detail (profile, activity, billing) |
| PATCH | `/api/v1/admin/users/{id}` | Update user (role, status) |
| POST | `/api/v1/admin/users/{id}/block` | Block user with reason |
| POST | `/api/v1/admin/users/{id}/unblock` | Unblock user |
| GET | `/api/v1/admin/billing/subscriptions` | All subscriptions |
| PATCH | `/api/v1/admin/billing/users/{id}/credits` | Adjust user credits |
| PATCH | `/api/v1/admin/billing/users/{id}/tier` | Override user tier |
| GET | `/api/v1/admin/strategies/pending` | Pending community strategies |
| POST | `/api/v1/admin/strategies/{id}/approve` | Approve strategy |
| POST | `/api/v1/admin/strategies/{id}/reject` | Reject strategy with reason |
| GET | `/api/v1/admin/analytics` | Platform analytics (date range) |
| GET | `/api/v1/admin/system/health` | System health check |
| GET | `/api/v1/admin/system/providers` | Data provider status |
| GET | `/api/v1/admin/config` | List platform configs |
| PATCH | `/api/v1/admin/config/{key}` | Update config value |
| GET | `/api/v1/admin/audit-log` | Audit log (paginated, filterable) |
| POST | `/api/v1/admin/banners` | Create announcement banner |
| PATCH | `/api/v1/admin/banners/{id}` | Update banner |
| DELETE | `/api/v1/admin/banners/{id}` | Delete banner |

---

## 8. Jurisdiction, Currency & Language System

### 8.1 Overview

Add a top-level configuration system that lets users set their country jurisdiction, preferred currency, and language. This affects market selection, regulatory compliance reminders, tax treatment guidance, and the entire UI language.

### 8.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| JCL-001 | User | Set my country during registration or in settings | The platform adapts to my context |
| JCL-002 | User | See prices in my local currency | I understand values intuitively |
| JCL-003 | User | Use the platform in my language | I'm not limited to English |
| JCL-004 | User | See regulatory reminders for my country | I stay compliant |
| JCL-005 | User | Understand tax implications for my jurisdiction | I can plan tax-efficiently |
| JCL-006 | User | Select which markets I'm interested in | I see relevant stocks |

### 8.3 Acceptance Criteria

- [ ] **AC-JCL-001:** Registration flow includes country selection (required)
- [ ] **AC-JCL-002:** User settings page with: country, currency, language, preferred markets
- [ ] **AC-JCL-003:** Currency conversion applied to all price displays using live exchange rates
- [ ] **AC-JCL-004:** i18n framework for full UI translation (start with English + Spanish, extensible)
- [ ] **AC-JCL-005:** Regulatory banner system showing jurisdiction-specific disclaimers
- [ ] **AC-JCL-006:** Tax treatment module providing country-specific capital gains guidance
- [ ] **AC-JCL-007:** Market interest configuration filters the stock universe and strategies
- [ ] **AC-JCL-008:** Currency and jurisdiction settings persist across sessions
- [ ] **AC-JCL-009:** Admin can manage regulatory rules and tax rules per country
- [ ] **AC-JCL-010:** Exchange rates cached with 15-minute TTL

### 8.4 Database Models

```python
class CountryJurisdiction(Base):
    __tablename__ = 'country_jurisdictions'

    id: int (PK)
    country_code: str (unique, ISO 3166-1 alpha-2)  # "US", "GB", "ES"
    country_name: str
    default_currency: str  # ISO 4217: "USD", "GBP", "EUR"
    default_language: str  # ISO 639-1: "en", "es", "fr"
    timezone: str  # e.g., "America/New_York"
    available_markets: JSON  # ["us", "europe", "global"]
    is_supported: bool (default True)

class JurisdictionRegulation(Base):
    __tablename__ = 'jurisdiction_regulations'

    id: int (PK)
    country_code: str (FK → country_jurisdictions.country_code, indexed)
    regulation_type: str  # "disclaimer", "restriction", "requirement"
    title: str
    description: str
    banner_text: str  # Short text for UI banners
    severity: str  # "info", "warning", "critical"
    applies_to: str  # "trading", "analysis", "all"
    is_active: bool (default True)
    created_at: datetime
    updated_at: datetime

class JurisdictionTaxRule(Base):
    __tablename__ = 'jurisdiction_tax_rules'

    id: int (PK)
    country_code: str (FK → country_jurisdictions.country_code, indexed)
    tax_type: str  # "capital_gains_short", "capital_gains_long", "dividend"
    rate_percentage: Decimal
    holding_period_days: int (nullable)  # e.g., 365 for long-term in US
    description: str
    exemption_amount: Decimal (nullable)  # e.g., £6,000 CGT allowance in UK
    exemption_description: str (nullable)
    tax_year_start: str  # "01-01" (US), "04-06" (UK)
    effective_from: date
    effective_to: date (nullable)
    source_url: str (nullable)  # Link to official tax authority
    updated_at: datetime

class UserLocalePreference(Base):
    __tablename__ = 'user_locale_preferences'

    id: int (PK)
    user_id: UUID (FK → users.id, unique)
    country_code: str (FK → country_jurisdictions.country_code)
    currency: str  # ISO 4217
    language: str  # ISO 639-1
    interested_markets: JSON  # ["us", "europe", "asia"]
    show_tax_guidance: bool (default True)
    show_regulatory_banners: bool (default True)
    updated_at: datetime

class ExchangeRate(Base):
    __tablename__ = 'exchange_rates'

    id: int (PK)
    base_currency: str  # "USD"
    target_currency: str
    rate: Decimal
    fetched_at: datetime
    provider: str  # "fmp", "ecb", etc.

    # Unique constraint: (base_currency, target_currency)
```

### 8.5 Supported Languages (Initial)

| Language | Code | Status |
| ---------- | ------ | -------- |
| English | `en` | ✅ Default |
| Spanish | `es` | 🔲 Phase 1 |
| French | `fr` | 🔲 Phase 2 |
| German | `de` | 🔲 Phase 2 |
| Portuguese | `pt` | 🔲 Phase 2 |
| Chinese (Simplified) | `zh` | 🔲 Phase 3 |
| Japanese | `ja` | 🔲 Phase 3 |

### 8.6 i18n Implementation

```typescript
// frontend/src/lib/i18n.ts
// Use next-intl or react-i18next for Next.js

// Translation file structure:
// frontend/messages/en.json
// frontend/messages/es.json

// Example keys:
{
  "dashboard.title": "Dashboard",
  "dashboard.portfolio_value": "Portfolio Value",
  "strategies.create_custom": "Create Custom Strategy",
  "trading.buy": "Buy",
  "trading.sell": "Sell",
  "risk.var_explanation": "Value at Risk represents...",
  "tax.us.long_term_cg": "Long-term capital gains (held >1 year)...",
  "regulation.us.disclaimer": "Investing involves risk..."
}
```

### 8.7 Tax Guidance Display

```text
┌───────────────────────────────────────────────────────────────┐
│ 🏛️ Tax Guidance for United States                    ℹ️      │
│                                                               │
│ Capital Gains:                                                │
│ • Short-term (< 1 year): Taxed as ordinary income (10-37%)   │
│ • Long-term (≥ 1 year): 0%, 15%, or 20% depending on income  │
│                                                               │
│ Dividends:                                                    │
│ • Qualified: Same as long-term capital gains rates            │
│ • Non-qualified: Taxed as ordinary income                     │
│                                                               │
│ Tax-Loss Harvesting: ✅ Available                              │
│ Wash Sale Rule: 30-day restriction applies                    │
│                                                               │
│ ⚠️ This is general guidance only. Consult a tax professional. │
│ Source: IRS.gov                                                │
└───────────────────────────────────────────────────────────────┘
```

### 8.8 Configuration UI

```text
┌───────────────────────────────────────────────────────────────┐
│ ⚙️ Regional Settings                                          │
│                                                               │
│ Country         [United States      ▾]                        │
│ Currency        [USD ($)            ▾]                        │
│ Language        [English            ▾]                        │
│                                                               │
│ Markets of Interest:                                          │
│ ☑ 🇺🇸 US (S&P 500, NASDAQ)                                    │
│ ☑ 🇪🇺 Europe (ADRs)                                           │
│ ☐ 🌏 Asia (ADRs)                                              │
│ ☐ 🌐 Emerging Markets                                         │
│                                                               │
│ Tax & Regulation:                                             │
│ ☑ Show tax guidance for my country                            │
│ ☑ Show regulatory disclaimers                                 │
│                                                               │
│                              [Save Settings]                  │
└───────────────────────────────────────────────────────────────┘
```

---

## 9. Advanced Analytics (MetaTrader-like)

### 9.1 Overview

Add a dedicated Advanced Analytics page accessible via an "Advanced Charts" button from the main analysis view. This page provides professional-grade charting with a wider selection of technical indicators, drawing/annotation tools, and multi-timeframe analysis — inspired by MetaTrader but tailored for web.

### 9.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| AA-001 | Trader | View candlestick charts with multiple timeframes | I can analyze price action |
| AA-002 | Trader | Overlay multiple indicators on a chart | I have a comprehensive view |
| AA-003 | Trader | Draw trendlines and annotations | I can mark key levels |
| AA-004 | Trader | See support and resistance levels auto-detected | I identify key price levels |
| AA-005 | Trader | Select a time range and see computed levels | I don't need to draw manually |
| AA-006 | User | Compare two or more stocks on one chart | I evaluate relative performance |

### 9.3 Acceptance Criteria

- [ ] **AC-AA-001:** Dedicated `/analytics/advanced` page with full-width chart
- [ ] **AC-AA-002:** Candlestick, OHLC, Line, and Area chart types
- [ ] **AC-AA-003:** Timeframes: 1m, 5m, 15m, 1h, 4h, 1D, 1W, 1M
- [ ] **AC-AA-004:** Minimum 20 overlay indicators (see 9.5)
- [ ] **AC-AA-005:** Drawing toolbar: trendlines, horizontal lines, rectangles, Fibonacci retracement, text annotations
- [ ] **AC-AA-006:** Auto-detected support/resistance panel (user selects time range, system computes levels)
- [ ] **AC-AA-007:** Multi-chart layout (up to 4 charts in grid)
- [ ] **AC-AA-008:** Cross-hair cursor with price/date readout
- [ ] **AC-AA-009:** Zoom (scroll wheel) and pan (drag) controls
- [ ] **AC-AA-010:** Chart state saves per user per ticker (indicators, drawings, timeframe)
- [ ] **AC-AA-011:** Export chart as PNG/SVG
- [ ] **AC-AA-012:** Responsive but optimized for desktop (minimum 1024px width recommended)

### 9.4 Page Layout

```text
┌───────────────────────────────────────────────────────────────────────┐
│ Advanced Analytics: AAPL ▾        1m 5m 15m 1h 4h [1D] 1W 1M       │
│                                                                       │
│ ┌─────┐ ┌───────────────────────────────────────────────────────────┐│
│ │ 📏  │ │                                                           ││
│ │ ╲   │ │                    CANDLESTICK CHART                      ││
│ │ □   │ │                                                           ││
│ │ ─   │ │            with overlay indicators (SMA, EMA, BB)         ││
│ │ 📐  │ │                                                           ││
│ │ T   │ │      Support/Resistance levels shown as dashed lines      ││
│ │ ✕   │ │                                                           ││
│ │     │ │                    Crosshair + price readout               ││
│ └─────┘ │                                                           ││
│ Drawing │                                                           ││
│ Tools   └───────────────────────────────────────────────────────────┘│
│                                                                       │
│ ┌───────────────────────────────────────────────────────────────────┐│
│ │              VOLUME BAR CHART (synced with main chart)            ││
│ └───────────────────────────────────────────────────────────────────┘│
│                                                                       │
│ ┌───────────────────────────────────────────────────────────────────┐│
│ │         SUB-INDICATOR PANEL (RSI / MACD / Stochastic)            ││
│ └───────────────────────────────────────────────────────────────────┘│
│                                                                       │
│ ┌──────────────────────────────────┐┌────────────────────────────────┐│
│ │ 📊 Indicators Panel              ││ 🎯 Support/Resistance Panel    ││
│ │ Active:                          ││                                 ││
│ │ ✅ SMA (20) [Edit] [✕]          ││ Select range: [3M ▾]           ││
│ │ ✅ SMA (50) [Edit] [✕]          ││ [Compute Levels]               ││
│ │ ✅ Bollinger (20, 2) [Edit] [✕] ││                                 ││
│ │ ✅ RSI (14) [Edit] [✕]          ││ Resistance:                     ││
│ │                                  ││  R3: $198.50  R2: $192.30      ││
│ │ [+ Add Indicator]               ││  R1: $187.10                    ││
│ │                                  ││ Support:                        ││
│ │ Categories:                      ││  S1: $178.20  S2: $172.40      ││
│ │ • Trend   • Momentum            ││  S3: $165.80                    ││
│ │ • Volume  • Volatility          ││                                 ││
│ └──────────────────────────────────┘└────────────────────────────────┘│
└───────────────────────────────────────────────────────────────────────┘
```

### 9.5 Available Indicators

**Overlay Indicators (on main chart):**

| Indicator | Parameters | Category |
| ----------- | ------------ | ---------- |
| SMA | Period (5, 10, 20, 50, 100, 200) | Trend |
| EMA | Period (5, 10, 20, 50, 100, 200) | Trend |
| Bollinger Bands | Period, Std Dev (20, 2) | Volatility |
| Keltner Channels | Period, ATR multiplier (20, 1.5) | Volatility |
| Ichimoku Cloud | Tenkan, Kijun, Senkou (9, 26, 52) | Trend |
| VWAP | — | Volume |
| Parabolic SAR | Step, Max (0.02, 0.2) | Trend |
| Pivot Points | Standard, Fibonacci, Camarilla | Support/Resistance |
| Envelope | Period, Percentage (20, 2.5%) | Volatility |
| Supertrend | Period, Multiplier (10, 3) | Trend |

**Sub-chart Indicators:**

| Indicator | Parameters | Category |
| ----------- | ------------ | ---------- |
| RSI | Period (14) | Momentum |
| MACD | Fast, Slow, Signal (12, 26, 9) | Momentum |
| Stochastic | %K, %D, Smooth (14, 3, 3) | Momentum |
| ADX | Period (14) | Trend |
| CCI | Period (20) | Momentum |
| Williams %R | Period (14) | Momentum |
| ROC | Period (10) | Momentum |
| OBV | — | Volume |
| Accumulation/Distribution | — | Volume |
| Chaikin Money Flow | Period (20) | Volume |
| ATR | Period (14) | Volatility |
| MFI | Period (14) | Volume |

### 9.6 Drawing Tools

| Tool | Description | Behavior |
| ------ | ------------- | ---------- |
| Trendline | Click two points to draw a line | Extends beyond endpoints, snap to price |
| Horizontal Line | Click to place at a price level | Spans full chart width with price label |
| Rectangle | Click-drag to define area | Highlight zone (e.g., consolidation) |
| Fibonacci Retracement | Click swing high and swing low | Auto-draws 23.6%, 38.2%, 50%, 61.8%, 78.6% levels |
| Text Annotation | Click to place text label | Editable, movable, with optional arrow |
| Delete (✕) | Click a drawing to remove it | Confirm before delete |

### 9.7 Support/Resistance Auto-Detection

Instead of requiring users to draw manually, provide a panel where the user selects a time range and the system computes key levels:

```python
def compute_support_resistance(
    ticker: str,
    period: str = "3M",  # 1M, 3M, 6M, 1Y, 2Y
    method: str = "pivot_cluster"  # "pivot_cluster", "volume_profile", "fractal"
) -> SupportResistanceLevels:
    """
    Compute support and resistance levels from historical price data.

    Methods:
    - pivot_cluster: Cluster pivot highs/lows using K-means
    - volume_profile: Identify high-volume price nodes
    - fractal: Williams fractals for reversal points

    Returns:
        SupportResistanceLevels with:
            - resistance_levels: List[PriceLevel] (R1, R2, R3)
            - support_levels: List[PriceLevel] (S1, S2, S3)
            - current_price_position: str ("near_support", "near_resistance", "mid_range")
            - strength: Dict[str, float] (strength score per level)
    """
```

### 9.8 Technology

| Component | Library | Purpose |
| ----------- | --------- | --------- |
| Charting Engine | Lightweight Charts (TradingView) or D3.js | Primary chart rendering |
| Canvas Rendering | HTML5 Canvas | High-performance drawing |
| Drawing Tools | Custom implementation on Canvas | User annotations |
| Indicator Calc | Backend Python (NumPy/Pandas) or frontend JS | Technical computations |
| State Management | Zustand | Chart state per user |

### 9.9 API Endpoints

| Method | Endpoint | Description | Credits |
| -------- | ---------- | ------------- | --------- |
| GET | `/api/v1/analytics/ohlcv/{ticker}` | OHLCV data for charting | 2 |
| GET | `/api/v1/analytics/indicators/{ticker}` | Compute indicators server-side | 3 |
| POST | `/api/v1/analytics/support-resistance` | Compute S/R levels | 3 |
| GET | `/api/v1/analytics/chart-state/{ticker}` | Load saved chart config | 0 |
| PUT | `/api/v1/analytics/chart-state/{ticker}` | Save chart config | 0 |
| GET | `/api/v1/analytics/compare` | Multi-stock comparison data | 3 |

---

## 10. Stock News & AI Signal Discovery

### 10.1 Overview

Create a dedicated area where users can search for any stock and see aggregated recent news, with AI analysis that determines whether the news signals a buy, sell, or hold. This feature integrates with and compares against the existing sentiment analysis functionality.

### 10.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| NS-001 | User | Search for a stock and see all recent news | I'm informed about current events |
| NS-002 | User | Get an AI-generated buy/sell/hold signal from news | I have an actionable insight |
| NS-003 | User | Compare the news signal with sentiment analysis | I see if they agree or diverge |
| NS-004 | User | Filter news by date range and source | I find what's relevant |
| NS-005 | User | See the AI reasoning behind its signal | I understand the logic |

### 10.3 Acceptance Criteria

- [ ] **AC-NS-001:** Dedicated `/news` page with stock search bar
- [ ] **AC-NS-002:** Display 20+ recent news articles per stock (from multiple sources)
- [ ] **AC-NS-003:** Each article shows: title, source, date, AI sentiment tag (positive/negative/neutral), relevance score
- [ ] **AC-NS-004:** AI Signal panel: overall buy/sell/hold recommendation with confidence %, reasoning summary, and key factors
- [ ] **AC-NS-005:** Side-by-side comparison with existing sentiment analysis score
- [ ] **AC-NS-006:** Signal divergence alert when news AI and sentiment analysis disagree
- [ ] **AC-NS-007:** Date range filter (24h, 7d, 30d, custom)
- [ ] **AC-NS-008:** Source filter (major news, financial news, social, SEC filings)
- [ ] **AC-NS-009:** News alerts: user can subscribe to get notified when AI detects a strong signal
- [ ] **AC-NS-010:** Results cached for 30 minutes per ticker

### 10.4 Page Layout

```text
┌───────────────────────────────────────────────────────────────┐
│ 📰 Stock News & AI Signals                                    │
│                                                               │
│ 🔍 [Search stock...        ] [AAPL ▾]    Filter: [7 days ▾] │
│                                                               │
├──────────────────────────────┬────────────────────────────────┤
│                              │                                │
│ 🤖 AI Signal Analysis        │ 📊 Comparison                  │
│ ┌──────────────────────────┐ │ ┌────────────────────────────┐│
│ │   MODERATE BUY (72%)     │ │ │ News AI Signal:  BUY  72% ││
│ │                          │ │ │ Sentiment Score: 0.65      ││
│ │ Key Factors:             │ │ │ Status: ✅ ALIGNED         ││
│ │ ✅ Strong earnings beat  │ │ │                            ││
│ │ ✅ Positive analyst rev. │ │ │ When these agree, signals  ││
│ │ ⚠️ Regulatory concerns   │ │ │ are historically 78% more  ││
│ │ ✅ Product launch hype   │ │ │ accurate.              ℹ️ ││
│ │                          │ │ └────────────────────────────┘│
│ │ Reasoning:               │ │                                │
│ │ "Recent news is          │ │ 🔔 [Set Alert for AAPL]       │
│ │ predominantly positive..." │ │                               │
│ └──────────────────────────┘ │                                │
│                              │                                │
├──────────────────────────────┴────────────────────────────────┤
│                                                               │
│ Recent News                              Source: [All ▾]     │
│ ┌─────────────────────────────────────────────────────────┐  │
│ │ 🟢 Apple Reports Record Q1 Earnings                     │  │
│ │ Reuters • 2 hours ago • Relevance: 95%                  │  │
│ │ "Apple Inc. reported quarterly revenue of..."           │  │
│ ├─────────────────────────────────────────────────────────┤  │
│ │ 🟢 Analysts Raise Apple Price Targets                   │  │
│ │ CNBC • 5 hours ago • Relevance: 88%                     │  │
│ ├─────────────────────────────────────────────────────────┤  │
│ │ 🟡 EU Regulatory Probe Into App Store Practices         │  │
│ │ Financial Times • 1 day ago • Relevance: 72%            │  │
│ ├─────────────────────────────────────────────────────────┤  │
│ │ 🟢 Apple Vision Pro Sales Exceed Expectations           │  │
│ │ Bloomberg • 2 days ago • Relevance: 80%                 │  │
│ └─────────────────────────────────────────────────────────┘  │
│                                                               │
│ [Load More News...]                                          │
└───────────────────────────────────────────────────────────────┘
```

### 10.5 AI Signal Generation

```python
class NewsSignalAnalyzer:
    """
    Analyzes aggregated news to generate buy/sell/hold signals.
    Uses Claude to evaluate news in financial context.
    """

    async def analyze_news_signal(
        self,
        ticker: str,
        articles: List[NewsArticle],
        existing_sentiment: Optional[SentimentAnalysis] = None
    ) -> NewsSignalResult:
        """
        Generate a trading signal from news analysis.

        Returns:
            NewsSignalResult with:
                - signal: "strong_buy", "buy", "hold", "sell", "strong_sell"
                - confidence: float (0-100)
                - reasoning: str (AI-generated explanation)
                - key_factors: List[SignalFactor]
                - sentiment_comparison: SentimentComparison
                - divergence_alert: bool
        """

    async def compare_with_sentiment(
        self,
        news_signal: NewsSignalResult,
        sentiment: SentimentAnalysis
    ) -> SentimentComparison:
        """
        Compare news AI signal with existing sentiment analysis.

        Returns alignment status, divergence details,
        and historical accuracy of aligned vs diverged signals.
        """
```

### 10.6 Database Models

```python
class NewsSignalCache(Base):
    __tablename__ = 'news_signal_cache'

    id: int (PK)
    ticker: str (indexed)
    signal: str
    confidence: float
    reasoning: str
    key_factors: JSON
    article_count: int
    sentiment_comparison: JSON (nullable)
    created_at: datetime (indexed)
    expires_at: datetime

class NewsAlert(Base):
    __tablename__ = 'news_alerts'

    id: int (PK)
    user_id: UUID (FK → users.id, indexed)
    ticker: str (indexed)
    alert_type: str  # "strong_signal", "divergence", "any_signal"
    is_active: bool (default True)
    last_triggered_at: datetime (nullable)
    created_at: datetime
```

### 10.7 API Endpoints

| Method | Endpoint | Description | Credits |
| -------- | ---------- | ------------- | --------- |
| GET | `/api/v1/news/{ticker}` | Get recent news articles | 3 |
| POST | `/api/v1/news/{ticker}/signal` | Generate AI signal from news | 10 |
| GET | `/api/v1/news/{ticker}/signal` | Get cached signal (if exists) | 0 |
| POST | `/api/v1/news/{ticker}/compare` | Compare with sentiment analysis | 5 |
| POST | `/api/v1/news/alerts` | Create news alert | 0 |
| GET | `/api/v1/news/alerts` | List user's news alerts | 0 |
| DELETE | `/api/v1/news/alerts/{id}` | Remove alert | 0 |

---

## 11. UX & Navigation Overhaul

### 11.1 Overview

Conduct a full UX audit of the application to improve navigation flow, fix dead links, populate empty footer sections, ensure consistent navigation patterns, and optimize the user journey from landing to trading.

### 11.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| UX-001 | User | Navigate intuitively between all sections | I don't feel lost |
| UX-002 | User | Have all footer links work | I don't encounter dead ends |
| UX-003 | New User | Understand the platform flow | I know what to do first |
| UX-004 | Mobile User | Use the platform on my phone | I'm not limited to desktop |

### 11.3 Acceptance Criteria

- [ ] **AC-UX-001:** Full audit of all links in header, footer, sidebar, and in-page navigation
- [ ] **AC-UX-002:** All dead links either populated with content or removed
- [ ] **AC-UX-003:** Footer sections populated: About, Legal (Terms, Privacy, Disclaimer), Resources (Blog, FAQ, API Docs), Social links
- [ ] **AC-UX-004:** Consistent navigation pattern across all pages (breadcrumbs where applicable)
- [ ] **AC-UX-005:** Clear primary user flow: Landing → Register → Set Jurisdiction → Choose Strategy → Analyze → Invest
- [ ] **AC-UX-006:** Navigation highlights current active page
- [ ] **AC-UX-007:** Mobile navigation works with hamburger menu and bottom tab bar
- [ ] **AC-UX-008:** Contextual "next step" suggestions on each page (e.g., after analysis: "Ready to invest? →")
- [ ] **AC-UX-009:** Loading skeleton screens for all async content (no blank white screens)
- [ ] **AC-UX-010:** 404 page with helpful navigation suggestions
- [ ] **AC-UX-011:** Keyboard shortcuts for power users (documented in help section)

### 11.4 Proposed Navigation Structure

```text
┌───────────────────────────────────────────────────────────────┐
│ 🏠 Strategy Investor    [🔍 Search]  [🌐 EN|$USD]  [👤 User] │
├───────────────────────────────────────────────────────────────┤
│ Dashboard | Strategies | Analysis | News | Trading | Learn    │
│           |            |          |      |         |          │
│           | • Explorer | • Deep   | • Feed| • Orders| • Concepts│
│           | • Create   | • Quick  | • AI  | • Paper | • Tour   │
│           | • My Custom| • Adv.   |  Signals| • Broker| • FAQ  │
│           |   Strategies| Charts  |       | Connect |          │
└───────────────────────────────────────────────────────────────┘
```

### 11.5 Footer Structure

```text
┌───────────────────────────────────────────────────────────────┐
│                                                               │
│ Strategy Investor          Resources        Legal             │
│ AI-Powered Robo-Advisor    • Blog           • Terms of Service│
│                            • FAQ            • Privacy Policy  │
│ Company                    • API Docs       • Risk Disclaimer │
│ • About Us                 • Help Center    • Cookie Policy   │
│ • Careers                  • Status Page                      │
│ • Contact                                   Social            │
│ • Press Kit                                 • Twitter         │
│                                             • LinkedIn        │
│                                             • GitHub          │
│                                                               │
│ © 2026 Strategy Investor. All rights reserved.                │
│ Investing involves risk. Past performance is not indicative   │
│ of future results. Not financial advice.                      │
└───────────────────────────────────────────────────────────────┘
```

### 11.6 UX Audit Checklist

| Area | Check | Status |
| ------ | ------- | -------- |
| **Header** | All nav links resolve to real pages | 🔲 |
| **Footer** | All links populated and working | 🔲 |
| **Sidebar** | Consistent across pages, active state visible | 🔲 |
| **Breadcrumbs** | Present on all non-root pages | 🔲 |
| **Loading States** | Skeleton screens on all async-loaded content | 🔲 |
| **Error States** | Friendly error messages with retry/back options | 🔲 |
| **Empty States** | Helpful prompts when no data (e.g., "No portfolios yet, create one →") | 🔲 |
| **Mobile** | Responsive at 320px, 768px, 1024px, 1440px breakpoints | 🔲 |
| **Accessibility** | ARIA labels, focus management, keyboard navigation | 🔲 |
| **Onboarding** | First-time user guided tour (see section 5.6) | 🔲 |
| **Contextual CTAs** | "Next step" prompts at bottom of each page | 🔲 |
| **Search** | Global search works for stocks, strategies, concepts | 🔲 |
| **404 Page** | Custom page with search and popular links | 🔲 |

---

## 12. LLM Provider Overhaul — Gemini Primary

### 12.1 Overview

Restructure the AI/LLM layer to use Google Gemini as the primary AI provider, with Anthropic Claude and Grok as ordered fallbacks. All AI responses are cached in the database so identical queries are served from cache without consuming API credits or tokens. This mirrors the existing caching pattern used by the AI Professor (free if cached) and extends it to all LLM calls across the platform.

**Current state (v5.2):** Claude 3.5 Sonnet is primary, GPT-4o / DeepSeek-V3 are fallbacks.

**New state (v6.0):** Gemini is primary, Claude is first fallback, Grok is second fallback.

### 12.2 User Stories

| ID | As a... | I want to... | So that... |
| ---- | --------- | -------------- | ------------ |
| LLM-001 | System | Use Gemini as the primary AI provider | I benefit from its pricing and capabilities |
| LLM-002 | System | Fall back to Claude if Gemini fails | AI features remain available |
| LLM-003 | System | Fall back to Grok if both Gemini and Claude fail | There is always an AI available |
| LLM-004 | System | Cache all AI responses and reuse them for identical queries | I minimize cost and latency |
| LLM-005 | Admin | See which provider is handling requests | I can monitor costs and health |
| LLM-006 | Admin | Configure provider priority and enable/disable providers | I can adjust without code changes |

### 12.3 Acceptance Criteria

- [ ] **AC-LLM-001:** Gemini API integrated as the primary LLM for all AI features (agent analysis, AI Committee, AI Professor, news signal analysis, sentiment analysis)
- [ ] **AC-LLM-002:** Claude API (Anthropic) configured as first fallback — triggered automatically when Gemini returns an error, times out, or is rate-limited
- [ ] **AC-LLM-003:** Grok API (xAI) configured as second fallback — triggered when both Gemini and Claude fail
- [ ] **AC-LLM-004:** All LLM responses cached in DB with a composite key of (prompt_hash + model_context + parameters)
- [ ] **AC-LLM-005:** Cached responses served immediately (0 credits, <50ms latency) when cache hit occurs
- [ ] **AC-LLM-006:** Cache TTL configurable per feature type (e.g., AI Professor = 30 days, sentiment analysis = 6 hours, news signals = 1 hour)
- [ ] **AC-LLM-007:** Provider failover is automatic with circuit breaker (open after 3 consecutive failures, retry after 60 seconds)
- [ ] **AC-LLM-008:** Response metadata includes: provider used, latency, cache status (hit/miss), token count
- [ ] **AC-LLM-009:** Admin dashboard shows: provider usage breakdown, cache hit rate, cost per provider, error rates
- [ ] **AC-LLM-010:** Provider priority configurable via admin panel or environment variables without restart
- [ ] **AC-LLM-011:** All API keys stored as encrypted environment variables — never in code, logs, or DB
- [ ] **AC-LLM-012:** Prompt templates are provider-agnostic (single template works across all 3 providers)

### 12.4 Architecture

```text
┌─────────────────────────────────────────────────────────────────┐
│                         LLM SERVICE LAYER                        │
│                                                                  │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │                    LLM Request Router                     │   │
│  │                                                           │   │
│  │  1. Check cache (prompt_hash + context)                   │   │
│  │     → Cache HIT: return immediately (0 cost, <50ms)       │   │
│  │     → Cache MISS: continue to providers                   │   │
│  │                                                           │   │
│  │  2. Try providers in priority order:                      │   │
│  │     ┌──────────┐   ┌──────────┐   ┌──────────┐          │   │
│  │     │ GEMINI   │──▶│ CLAUDE   │──▶│  GROK    │          │   │
│  │     │ Primary  │   │Fallback 1│   │Fallback 2│          │   │
│  │     └──────────┘   └──────────┘   └──────────┘          │   │
│  │                                                           │   │
│  │  3. Store response in cache                               │   │
│  │  4. Return response with metadata                         │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                  │
│  Features Using LLM Layer:                                       │
│  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐       │
│  │ Agent  │ │  AI    │ │  AI    │ │  News  │ │Sentiment│       │
│  │Analysis│ │Commitee│ │Professor│ │Signals │ │Analysis │       │
│  └────────┘ └────────┘ └────────┘ └────────┘ └────────┘       │
└─────────────────────────────────────────────────────────────────┘
```

### 12.5 Provider Priority & Capabilities

| Priority | Provider | Model | Use Cases | Timeout | Rate Limit |
| ---------- | ---------- | ------- | ----------- | --------- | ------------ |
| 1 (Primary) | Google Gemini | gemini-2.0-flash / gemini-2.0-pro | All AI features | 120s | Per project quota |
| 2 (Fallback 1) | Anthropic Claude | claude-3.5-sonnet | All AI features | 120s | Varies by plan |
| 3 (Fallback 2) | xAI Grok | grok-2 | All AI features | 90s | Varies by plan |

### 12.6 Database Models

```python
class LLMResponseCache(Base):
    __tablename__ = 'llm_response_cache'

    id: int (PK)
    prompt_hash: str (indexed)  # SHA-256 of normalized prompt + context
    feature_type: str (indexed)  # "agent_analysis", "ai_committee", "ai_professor",
                                 # "news_signal", "sentiment", "strategy_alignment"
    prompt_text: str  # Original prompt (for debugging/audit)
    context_hash: str (nullable)  # Hash of additional context (ticker, date range, etc.)

    # Response
    response_text: str  # The AI-generated response
    response_structured: JSON (nullable)  # Parsed structured data if applicable
    provider_used: str  # "gemini", "claude", "grok"
    model_used: str  # e.g., "gemini-2.0-flash", "claude-3.5-sonnet"

    # Metrics
    latency_ms: int  # Response time from provider
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: Decimal  # Estimated cost of this call

    # Cache management
    cache_ttl_seconds: int  # TTL for this entry
    hit_count: int (default 0)  # Number of times served from cache
    created_at: datetime (indexed)
    expires_at: datetime (indexed)
    last_accessed_at: datetime

    # Composite unique index: (prompt_hash, feature_type, context_hash)


class LLMProviderConfig(Base):
    __tablename__ = 'llm_provider_configs'

    id: int (PK)
    provider_name: str (unique)  # "gemini", "claude", "grok"
    display_name: str  # "Google Gemini", "Anthropic Claude", "xAI Grok"
    is_active: bool (default True)
    priority: int  # 1 = primary, 2 = first fallback, 3 = second fallback
    default_model: str  # e.g., "gemini-2.0-flash"
    api_base_url: str
    timeout_seconds: int (default 120)
    max_retries: int (default 2)
    rate_limit_rpm: int (nullable)  # Requests per minute

    # Circuit breaker
    consecutive_failures: int (default 0)
    circuit_breaker_open: bool (default False)
    circuit_breaker_reset_at: datetime (nullable)
    circuit_breaker_threshold: int (default 3)  # Failures before opening

    # Cost tracking
    total_requests: int (default 0)
    total_tokens_used: int (default 0)
    estimated_total_cost_usd: Decimal (default 0)

    updated_at: datetime


class LLMProviderHealthLog(Base):
    __tablename__ = 'llm_provider_health_logs'

    id: int (PK)
    provider_name: str (indexed)
    model: str
    is_success: bool
    latency_ms: int
    error_type: str (nullable)  # "timeout", "rate_limit", "auth", "server_error", "invalid_response"
    error_message: str (nullable)
    tokens_used: int (nullable)
    recorded_at: datetime (indexed)
```

### 12.7 LLM Service Implementation

```python
import hashlib
from abc import ABC, abstractmethod
from typing import Optional

class LLMProvider(ABC):
    """Abstract interface for LLM providers."""

    @abstractmethod
    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        response_format: Optional[str] = None  # "json", "text"
    ) -> LLMResponse: ...

    @abstractmethod
    async def health_check(self) -> bool: ...

class GeminiProvider(LLMProvider):
    """Google Gemini API integration."""
    # Uses google-generativeai Python SDK
    # Models: gemini-2.0-flash (fast/cheap), gemini-2.0-pro (complex tasks)

class ClaudeProvider(LLMProvider):
    """Anthropic Claude API integration."""
    # Uses anthropic Python SDK (existing)
    # Model: claude-3.5-sonnet

class GrokProvider(LLMProvider):
    """xAI Grok API integration."""
    # Uses OpenAI-compatible API (xAI uses the same format)
    # Model: grok-2


class LLMService:
    """
    Central LLM service with caching and automatic failover.
    All AI features in the platform route through this service.
    """

    def __init__(self, db_session, redis_cache=None):
        self.db = db_session
        self.redis = redis_cache  # Optional hot cache layer
        self.providers: Dict[str, LLMProvider] = {}

    async def generate(
        self,
        prompt: str,
        feature_type: str,
        context: Optional[Dict] = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        bypass_cache: bool = False,
        response_format: Optional[str] = None
    ) -> LLMServiceResponse:
        """
        Generate an AI response with caching and failover.

        Flow:
        1. Compute cache key from prompt + feature_type + context
        2. Check Redis hot cache (if available)
        3. Check DB cache (LLMResponseCache)
        4. If cache miss, try providers in priority order
        5. Store response in both Redis and DB cache
        6. Return response with metadata

        Args:
            prompt: The prompt text
            feature_type: Category for cache TTL ("ai_professor", "sentiment", etc.)
            context: Additional context dict (ticker, dates, etc.) included in cache key
            temperature: LLM temperature
            max_tokens: Max response tokens
            bypass_cache: Force fresh generation (e.g., user clicks "refresh")
            response_format: Expected format ("json" for structured responses)

        Returns:
            LLMServiceResponse with:
                - text: The response text
                - structured: Parsed JSON (if response_format="json")
                - provider: Which provider generated it
                - cache_status: "hit" or "miss"
                - latency_ms: Total response time
                - tokens_used: Token count
        """

    def _compute_cache_key(
        self,
        prompt: str,
        feature_type: str,
        context: Optional[Dict]
    ) -> str:
        """
        Create a deterministic cache key.

        Normalizes prompt (lowercase, strip whitespace, remove timestamps)
        and combines with feature_type + sorted context dict.
        Returns SHA-256 hash.
        """
        normalized = prompt.strip().lower()
        context_str = json.dumps(context, sort_keys=True) if context else ""
        raw = f"{feature_type}:{normalized}:{context_str}"
        return hashlib.sha256(raw.encode()).hexdigest()

    async def _try_providers(self, prompt: str, **kwargs) -> LLMResponse:
        """
        Try each active provider in priority order.
        Opens circuit breaker after consecutive failures.
        """
        providers = await self._get_active_providers_by_priority()
        last_error = None

        for config, provider in providers:
            if config.circuit_breaker_open:
                if datetime.utcnow() < config.circuit_breaker_reset_at:
                    continue  # Skip this provider
                else:
                    config.circuit_breaker_open = False  # Try again (half-open)

            try:
                response = await provider.generate(prompt, **kwargs)
                config.consecutive_failures = 0  # Reset on success
                await self._log_health(config.provider_name, True, response.latency_ms)
                return response

            except LLMProviderError as e:
                config.consecutive_failures += 1
                await self._log_health(config.provider_name, False, error=e)

                if config.consecutive_failures >= config.circuit_breaker_threshold:
                    config.circuit_breaker_open = True
                    config.circuit_breaker_reset_at = datetime.utcnow() + timedelta(seconds=60)

                last_error = e
                continue

        raise AllLLMProvidersFailedError(last_error)
```

### 12.8 Cache TTL by Feature Type

| Feature Type | Cache TTL | Rationale |
| ------------- | ----------- | ----------- |
| `ai_professor` | 30 days | Concept explanations rarely change |
| `ai_committee` | 24 hours | Market context changes daily |
| `sentiment_analysis` | 6 hours | News cycle refresh |
| `news_signal` | 1 hour | Fast-moving news |
| `agent_analysis` | 12 hours | Fundamental data is semi-stable |
| `strategy_alignment` | 7 days | KPI criteria are stable |
| `stock_valuation` | 24 hours | Price-sensitive |

### 12.9 Migration from Current LLM Setup

The existing codebase uses Claude as primary with DeepSeek/GPT-4o fallbacks. Migration steps:

1. **Abstract current LLM calls** — Replace all direct `anthropic.Client()` calls with `LLMService.generate()`
2. **Install Gemini SDK** — `pip install google-generativeai`
3. **Install Grok SDK** — `pip install openai` (Grok uses OpenAI-compatible API at `https://api.x.ai/v1`)
4. **Migrate AI Professor** — Already caches in `ai_explanations` table; extend to use `LLMResponseCache` for unified caching
5. **Migrate AI Committee** — Route through `LLMService` with `feature_type="ai_committee"`
6. **Migrate Agent System** — Update `Director.__init__()` to use `LLMService` instead of direct provider
7. **Migrate Sentiment Scout** — Route through `LLMService` with `feature_type="sentiment_analysis"`
8. **Backfill cache** — Existing `ai_explanations` entries migrated to `LLMResponseCache`

### 12.10 Updated Technology Stack

Replace the LLM rows in the v5.2 Technology Stack table:

| Layer | Technology | Purpose | Status |
| ------- | ------------ | --------- | -------- |
| **Primary LLM** | Google Gemini 2.0 (Flash/Pro) | AI analysis and reasoning | 🔲 v6.0 |
| **Fallback LLM 1** | Anthropic Claude 3.5 Sonnet | First fallback | ✅ (existing, re-roled) |
| **Fallback LLM 2** | xAI Grok 2 | Second fallback | 🔲 v6.0 |
| **Deprecated LLM** | GPT-4o / DeepSeek-V3 | Removed from provider chain | ❌ Deprecated |

### 12.11 Configuration

```bash
# Gemini (Primary)
GEMINI_API_KEY=env_variable_here  # NEVER commit actual keys
GEMINI_MODEL=gemini-2.0-flash
GEMINI_TIMEOUT=120
GEMINI_MAX_RPM=60

# Claude (Fallback 1) — existing
ANTHROPIC_API_KEY=env_variable_here
ANTHROPIC_MODEL=claude-3-5-sonnet-20241022
ANTHROPIC_TIMEOUT=120

# Grok (Fallback 2)
GROK_API_KEY=env_variable_here
GROK_API_BASE=https://api.x.ai/v1
GROK_MODEL=grok-2
GROK_TIMEOUT=90

# LLM Service
LLM_PROVIDER_PRIORITY=gemini,claude,grok
LLM_CIRCUIT_BREAKER_THRESHOLD=3
LLM_CIRCUIT_BREAKER_RESET_SECONDS=60
LLM_CACHE_ENABLED=true
LLM_CACHE_DEFAULT_TTL=86400  # 24 hours
```

### 12.12 API Endpoints

| Method | Endpoint | Description | Auth |
| -------- | ---------- | ------------- | ------ |
| GET | `/api/v1/admin/llm/providers` | List provider configs and status | Admin |
| PATCH | `/api/v1/admin/llm/providers/{name}` | Update provider config (priority, active, model) | Admin |
| GET | `/api/v1/admin/llm/stats` | Usage stats: requests, tokens, cost, cache hit rate | Admin |
| GET | `/api/v1/admin/llm/health` | Real-time health check across all providers | Admin |
| POST | `/api/v1/admin/llm/cache/clear` | Clear cache (all or by feature_type) | Super Admin |
| GET | `/api/v1/admin/llm/cache/stats` | Cache size, hit rate, entries by feature type | Admin |

### 12.13 Admin Dashboard — LLM Section

```text
┌───────────────────────────────────────────────────────────────┐
│ 🤖 LLM Providers                                   [Refresh] │
│                                                               │
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐           │
│ │ 🟢 Gemini    │ │ 🟢 Claude    │ │ 🟡 Grok      │           │
│ │ PRIMARY      │ │ FALLBACK 1   │ │ FALLBACK 2   │           │
│ │ 45ms avg     │ │ 89ms avg     │ │ 120ms avg    │           │
│ │ 1,245 reqs   │ │ 23 reqs      │ │ 2 reqs       │           │
│ │ $12.30 (MTD) │ │ $1.80 (MTD)  │ │ $0.15 (MTD)  │           │
│ └──────────────┘ └──────────────┘ └──────────────┘           │
│                                                               │
│ Cache Performance                                             │
│ ┌─────────────────────────────────────────────────────────┐  │
│ │ Hit Rate: 78.4%  │  Entries: 12,450  │  Size: 245 MB   │  │
│ ├─────────────────────────────────────────────────────────┤  │
│ │ ai_professor: 94% hit │ sentiment: 62% hit              │  │
│ │ ai_committee: 71% hit │ news_signal: 45% hit            │  │
│ └─────────────────────────────────────────────────────────┘  │
│                                                               │
│ Cost Savings (from cache): $847.20 this month                │
└───────────────────────────────────────────────────────────────┘
```

---

## Implementation Priority & Phasing

### Phase 1: Foundation (Weeks 1-4)

| Feature | Priority | Complexity | Dependencies |
| --------- | ---------- | ------------ | -------------- |
| LLM Provider Overhaul — Gemini Primary (§12) | P0 | High | None |
| Multi-Provider DB Architecture (§4) | P0 | High | None |
| Portfolio Creation Fix (§6) | P0 | Medium | None |
| UX/Navigation Overhaul (§11) | P0 | Medium | None |
| Jurisdiction/Currency/Language (§8) | P0 | High | None |

### Phase 2: Core Features (Weeks 5-10)

| Feature | Priority | Complexity | Dependencies |
| --------- | ---------- | ------------ | -------------- |
| Custom Strategy Creator (§1) | P1 | High | Multi-Provider DB |
| Strategy Detail Pages + Affiliate (§2) | P1 | Medium | Custom Strategy Creator |
| Admin Panels (§7) | P1 | High | None |
| Enhanced Tooltips + AI Professor (§5) | P1 | Medium | None |

### Phase 3: Advanced Features (Weeks 11-16)

| Feature | Priority | Complexity | Dependencies |
| --------- | ---------- | ------------ | -------------- |
| SnapTrade Integration (§3) | P2 | Very High | Multi-Provider DB |
| Advanced Analytics (§9) | P2 | Very High | None |
| Stock News & AI Signals (§10) | P2 | High | Sentiment Analysis (existing) |

---

## Configuration Reference (New)

```python
# config/settings.py additions for v6.0
V6_SETTINGS = {
    "custom_strategy": {
        "max_kpis_per_strategy": 4,
        "max_strategies_per_user": 20,
        "require_approval_for_publish": True
    },
    "snaptrade": {
        "client_id": "env:SNAPTRADE_CLIENT_ID",
        "consumer_key": "env:SNAPTRADE_CONSUMER_KEY",
        "redirect_uri": "https://strategy-investor.com/broker/callback"
    },
    "paper_trading": {
        "default_balance": 100000,
        "enforce_market_hours": False,
        "max_order_value": 50000
    },
    "i18n": {
        "default_language": "en",
        "default_currency": "USD",
        "supported_languages": ["en", "es"],
        "exchange_rate_cache_ttl": 900
    },
    "advanced_analytics": {
        "max_candles_per_request": 5000,
        "chart_state_max_per_user": 50,
        "sr_computation_max_period": "2Y"
    },
    "news_signals": {
        "articles_per_request": 25,
        "signal_cache_ttl": 1800,
        "max_alerts_per_user": 20
    },
    "admin": {
        "audit_log_retention_days": 365,
        "max_banner_active": 3
    },
    "llm": {
        "provider_priority": ["gemini", "claude", "grok"],
        "cache_enabled": True,
        "cache_default_ttl": 86400,
        "circuit_breaker_threshold": 3,
        "circuit_breaker_reset_seconds": 60,
        "gemini": {
            "model": "gemini-2.0-flash",
            "timeout": 120,
            "max_rpm": 60
        },
        "claude": {
            "model": "claude-3-5-sonnet-20241022",
            "timeout": 120
        },
        "grok": {
            "model": "grok-2",
            "api_base": "https://api.x.ai/v1",
            "timeout": 90
        }
    }
}
```

---

## New File Structure (Additions)

```text
robo-advisor/
├── src/
│   ├── services/
│   │   ├── custom_strategy_service.py      # Custom strategy CRUD + alignment
│   │   ├── snaptrade_service.py            # SnapTrade API wrapper
│   │   ├── paper_trading_engine.py         # Paper trading simulator
│   │   ├── broker_aggregator.py            # Multi-broker routing
│   │   ├── data_provider_router.py         # Multi-provider data fetching
│   │   ├── llm_service.py                  # Unified LLM service with cache + failover
│   │   ├── currency_service.py             # Exchange rate fetching + conversion
│   │   ├── news_signal_analyzer.py         # AI news signal generation
│   │   ├── jurisdiction_service.py         # Tax/regulation rules engine
│   │   └── admin_service.py               # Admin operations
│   ├── adapters/
│   │   ├── __init__.py
│   │   ├── base_broker.py                  # BrokerAdapter ABC
│   │   ├── snaptrade_adapter.py
│   │   ├── alpaca_adapter.py
│   │   ├── paper_trading_adapter.py
│   │   ├── base_data_provider.py           # MarketDataProvider ABC
│   │   ├── fmp_provider.py
│   │   ├── yfinance_provider.py
│   │   ├── alpha_vantage_provider.py
│   │   ├── base_llm_provider.py            # LLMProvider ABC
│   │   ├── gemini_provider.py              # Google Gemini (primary)
│   │   ├── claude_provider.py              # Anthropic Claude (fallback 1)
│   │   └── grok_provider.py               # xAI Grok (fallback 2)
│   ├── i18n/
│   │   ├── __init__.py
│   │   └── translation_loader.py
│   └── analytics/
│       ├── __init__.py
│       ├── support_resistance.py           # Auto S/R computation
│       └── indicator_engine.py             # Server-side indicator calc
├── frontend/
│   ├── messages/
│   │   ├── en.json                         # English translations
│   │   └── es.json                         # Spanish translations
│   ├── src/
│   │   ├── app/
│   │   │   ├── admin/                      # Admin panel pages
│   │   │   │   ├── page.tsx                # Admin dashboard
│   │   │   │   ├── users/page.tsx
│   │   │   │   ├── billing/page.tsx
│   │   │   │   ├── strategies/page.tsx
│   │   │   │   ├── content/page.tsx
│   │   │   │   ├── analytics/page.tsx
│   │   │   │   └── system/page.tsx
│   │   │   ├── analytics/
│   │   │   │   └── advanced/page.tsx       # MetaTrader-like charts
│   │   │   ├── news/page.tsx               # Stock news + AI signals
│   │   │   ├── learn/page.tsx              # AI Professor concept browser
│   │   │   └── settings/page.tsx           # Jurisdiction/currency/language
│   │   ├── components/
│   │   │   ├── AdvancedChart.tsx            # Candlestick + indicators
│   │   │   ├── DrawingToolbar.tsx           # Chart drawing tools
│   │   │   ├── SupportResistancePanel.tsx   # S/R level display
│   │   │   ├── StrategyCreator.tsx          # Custom strategy wizard
│   │   │   ├── KPIPicker.tsx               # KPI selection component
│   │   │   ├── AIProfessorWidget.tsx        # Persistent AI help widget
│   │   │   ├── OnboardingTour.tsx           # First-time user guide
│   │   │   ├── NewsSignalCard.tsx           # News AI signal display
│   │   │   ├── RegionalSettings.tsx         # Jurisdiction/currency config
│   │   │   ├── TaxGuidancePanel.tsx         # Tax info display
│   │   │   └── BookRecommendation.tsx       # Amazon affiliate card
│   │   └── lib/
│   │       ├── i18n.ts                     # Translation utilities
│   │       ├── currency.ts                 # Currency formatting
│   │       └── chartEngine.ts             # TradingView Lightweight Charts
├── data/
│   ├── kpis/
│   │   └── kpi_seed.json                   # KPI seed data
│   ├── jurisdictions/
│   │   ├── countries.json                  # Country configurations
│   │   ├── tax_rules/
│   │   │   ├── us.json
│   │   │   ├── gb.json
│   │   │   └── es.json
│   │   └── regulations/
│   │       ├── us.json
│   │       ├── eu.json
│   │       └── gb.json
│   └── books/
│       └── strategy_books_seed.json        # Default book recommendations
└── scripts/
    ├── seed_kpis.py
    ├── seed_jurisdictions.py
    └── seed_books.py
```

---

**Document Version:** 6.0.0
**Created:** February 6, 2026
**Base Version:** REQUIREMENTS v5.2.0
**Maintainer:** AI Robo-Advisor Team
