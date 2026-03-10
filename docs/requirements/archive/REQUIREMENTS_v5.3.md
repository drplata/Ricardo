# 🚀 Multi-Agent AI Robo-Advisor: Technical Requirements Specification

> **📂 This document has been split into feature modules for easier maintenance.**  
> **See [`docs/requirements/README.md`](docs/requirements/README.md) for the modular index.**  
> This file is kept as a legacy single-file reference.

**Version:** 5.3.0  
**Status:** Production Live ✅  
**Last Updated:** February 8, 2026  
**Python Version:** ≥3.11  
**Live URL:** <https://strategy-investor.com>

---

## Implementation Status

| Component | Status | Notes |
|-----------|--------|-------|
| **Production Deployment** | ✅ Live | Hostinger VPS + Next.js frontend |
| **Real-time Market Data** | ✅ Working | FMP API integration with fallbacks |
| **User Authentication** | ✅ Working | Login, sessions, password reset |
| **Market Overview** | ✅ Working | Live S&P 500, NASDAQ, Dow, VIX data |
| **AI Sentiment Analysis** | ✅ Working | Claude-powered news analysis |
| **Agent System** | ✅ Complete | 9 agents (exceeds 6 required) |
| **Valuation Models** | ✅ Complete | 10 models (exceeds 6 required) |
| **Risk Metrics** | ✅ Complete | VaR (Historical + Parametric + Monte Carlo), CVaR, Sharpe, Sortino, Treynor, Calmar, R², Avg Drawdown, Recovery Time, Beta |
| **Technical Analysis** | ⚠️ Limited | Awaiting full data population |
| **Fundamental Analysis** | ⚠️ Limited | Rate-limited, needs refresh |
| **Redis Caching** | ✅ Complete | Production caching layer |
| **Export Reports** | ✅ Complete | PDF, Excel, JSON, CSV |
| **PostgreSQL Support** | ✅ Complete | Production-ready with pooling |
| **Strategy-First Flow** | ✅ Complete | Strategy recommendation engine |
| **Two-Tier Valuations** | ✅ Complete | High-level + detailed valuations DB |
| **Portfolio Backtesting** | ✅ Complete | Historical performance testing |
| **Next.js PWA Frontend** | ✅ Live | Modern React frontend at strategy-investor.com |
| **Billing & Subscription** | ✅ Complete | Stripe tiers, credits, invoices |
| **Watchlist Feature** | ✅ Complete | LocalStorage with price alerts |
| **Interactive Charts** | ✅ Working | Real-time price charts |
| **AI Committee** | ✅ Complete | Multi-agent debate panel for investment decisions |
| **AI Professor** | ✅ Complete | In-context financial concept explanations |
| **Market Data Caching** | ✅ Complete | Redis + parallel async fetching (1200x speedup) |
| **Broker Integration** | ✅ Complete | SnapTrade + Alpaca + Paper Trading (Phase 3 §3) |
| **Advanced Analytics** | ✅ Complete | 14 indicators, S/R, chart state save (Phase 3 §9) |
| **AI News Signals** | ✅ Complete | Signal gen, sentiment compare, alerts (Phase 3 §10) |
| **Options Pricing & Strategies** | ✅ Complete | Black-Scholes, Greeks, 8 strategy types (§18) |
| **Cryptocurrency Support** | ✅ Complete | Market overview, top assets, categories, on-chain (§19) |
| **Tax-Loss Harvesting** | ✅ Complete | Opportunities, wash sale tracking, IRS rules (§20) |
| **Custom Strategy Creator** | ✅ Complete | KPI picker, max 4 KPIs, create/edit/delete (§21) |
| **Community Strategies** | ✅ Complete | Publish/browse community strategies (§21) |
| **Strategy Detail Pages** | ✅ Complete | Book recommendations, affiliate tracking (§22) |

### Current Data Provider Status (Feb 3, 2026)
- **Financial Modeling Prep (FMP)**: ✅ Active - 300 req/min (upgraded plan)
- **yfinance**: ⚠️ Rate-limited - 429 errors, resets in ~24 hours
- **Quote Coverage**: ✅ Stocks, ❌ ETFs (using index proxies)
- **Fundamental Data**: ⚠️ Limited until rate limits reset

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [System Architecture](#2-system-architecture)
3. [Strategy-First Flow (v4.0)](#3-strategy-first-flow-v40)
   - 3.8 [Enhanced Features (v4.1)](#38-enhanced-features-v41)
     - 3.8.1 [Portfolio Backtesting](#381-portfolio-backtesting)
     - 3.8.2 [Dynamic Expected Returns](#382-dynamic-expected-returns)
     - 3.8.3 [Market Region Filter](#383-market-region-filter)
     - 3.8.4 [Fundamental Analysis Caching](#384-fundamental-analysis-caching)
     - 3.8.5 [Data Universe Validation](#385-data-universe-validation)
     - 3.8.6 [Alpaca Trading Integration](#386-alpaca-trading-integration)
   - 3.9 [Infrastructure Improvements (v4.2)](#39-infrastructure-improvements-v42)
4. [Agent Specifications](#4-agent-specifications)
5. [Valuation Models](#5-valuation-models)
6. [Financial Ratios](#6-financial-ratios)
7. [Risk Metrics](#7-risk-metrics)
8. [Technical Analysis](#8-technical-analysis)
9. [Sentiment Analysis](#9-sentiment-analysis)
10. [Portfolio Optimization](#10-portfolio-optimization)
11. [Frontend Requirements](#11-frontend-requirements)
12. [Database Schema](#12-database-schema)
13. [API Specifications](#13-api-specifications)
14. [Testing Requirements](#14-testing-requirements)
15. [Non-Functional Requirements](#15-non-functional-requirements)
16. [Enhanced Features (v4.0)](#16-enhanced-features-v40)
17. [AI-Powered Features (v5.2.0)](#17-ai-powered-features-v520)
18. [Options Pricing & Strategies (v5.3)](#18-options-pricing--strategies-v53)
19. [Cryptocurrency Support (v5.3)](#19-cryptocurrency-support-v53)
20. [Tax-Loss Harvesting (v5.3)](#20-tax-loss-harvesting-v53)
21. [Custom Strategy Creator & Community (v5.3)](#21-custom-strategy-creator--community-v53)
22. [Strategy Detail Pages & Book Recommendations (v5.3)](#22-strategy-detail-pages--book-recommendations-v53)

---

## 1. Executive Summary

### 1.1 Vision
Build the world's most advanced open-source robo-advisor using multi-agent AI architecture, combining institutional-grade quantitative analysis with cutting-edge language models.

### 1.2 Core Philosophy
**"Code-First Agents"** - Instead of asking an LLM to chat about stocks, we give it tools and ask it to write Python scripts to analyze securities. This dramatically reduces hallucination for mathematical/data tasks.

### 1.3 Key Differentiators
| Feature | Traditional Robo-Advisors | Our System |
|---------|--------------------------|-------------|
| Analysis | Rule-based algorithms | AI agents with reasoning |
| Valuation | Single model (usually PE) | 10+ institutional models |
| Risk | Basic volatility | VaR, CVaR, Monte Carlo |
| Sentiment | None | Real-time NLP analysis |
| Transparency | Black box | Full explainability |
| Authentication | Basic login | Enterprise 2FA + RBAC |
| Export | Limited | PDF, Excel, JSON, CSV |

---

## 2. System Architecture

### 2.1 Technology Stack

| Layer | Technology | Purpose | Status |
|-------|------------|---------|--------|
| **Agent Framework** | `smolagents` (Hugging Face) | Code-first agent orchestration | ✅ |
| **Primary LLM** | Anthropic Claude 3.5 Sonnet | AI analysis and reasoning | ✅ |
| **Fallback LLM** | GPT-4o / DeepSeek-V3 | Reliability backup | ✅ |
| **Primary Data** | Financial Modeling Prep (FMP) | Real-time quotes, DCF valuations | ✅ |
| **Fallback Data** | yfinance | Yahoo Finance data (currently rate-limited) | ⚠️ |
| **Computation** | NumPy, Pandas, Numba | High-performance numerical computing | ✅ |
| **Optimization** | CVXPY, PyPortfolioOpt | Convex optimization for portfolios | ✅ |
| **Backend API** | FastAPI | RESTful API server | ✅ |
| **Frontend (Prod)** | Next.js 14 + React | Production UI at strategy-investor.com | ✅ |
| **Database** | PostgreSQL 16 | Production database on VPS | ✅ |
| **Caching** | Redis | API response caching | ✅ |
| **Task Queue** | Celery | Background job processing | ✅ |
| **Export** | ReportLab, OpenPyXL | PDF/Excel generation | ✅ |
| **Deployment** | Hostinger VPS | Ubuntu 24.04 LTS + Nginx + SSL | ✅ |

### 2.2 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           STREAMLIT FRONTEND                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐   │
│  │  Dashboard  │  │  Portfolio  │  │  Analysis   │  │  Settings   │   │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘   │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
┌────────────────────────────────▼────────────────────────────────────────┐
│                         DIRECTOR AGENT (Orchestrator)                   │
│                    Manages workflow, delegates tasks                    │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
        ┌────────────────────────┼────────────────────────┐
        │                        │                        │
        ▼                        ▼                        ▼
┌───────────────┐      ┌─────────────────┐      ┌─────────────────┐
│  ASSET FINDER │      │   ANALYST TEAM  │      │  RISK MANAGER   │
│               │      │                 │      │                 │
│ • Screen stocks│     │ ┌─────────────┐ │      │ • VaR/CVaR      │
│ • Filter by   │      │ │ Fundamental │ │      │ • Monte Carlo   │
│   criteria    │      │ │  Analyst    │ │      │ • Stress tests  │
│ • Universe    │      │ └─────────────┘ │      │ • Correlation   │
│   management  │      │ ┌─────────────┐ │      │                 │
└───────────────┘      │ │ Technical   │ │      └─────────────────┘
                       │ │  Analyst    │ │
                       │ └─────────────┘ │
                       │ ┌─────────────┐ │
                       │ │ Sentiment   │ │
                       │ │   Scout     │ │
                       │ └─────────────┘ │
                       └─────────────────┘
                                 │
┌────────────────────────────────▼────────────────────────────────────────┐
│                            BLACKBOARD                                   │
│              Shared state management between all agents                 │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
        ┌────────────────────────┼────────────────────────┐
        │                        │                        │
        ▼                        ▼                        ▼
┌───────────────┐      ┌─────────────────┐      ┌─────────────────┐
│     TOOLS     │      │     MODELS      │      │    DATABASE     │
│               │      │                 │      │                 │
│ • Data Fetcher│      │ • DCF Model     │      │ • Portfolios    │
│ • Ratios      │      │ • DDM Model     │      │ • Analyses      │
│ • Indicators  │      │ • Comparable    │      │ • Transactions  │
│ • Sentiment   │      │ • Residual Inc. │      │ • User Prefs    │
│ • Search      │      │ • Monte Carlo   │      │                 │
└───────────────┘      └─────────────────┘      └─────────────────┘
                                 │
                                 ▼
                    ┌─────────────────────┐
                    │   EXTERNAL APIS     │
                    │                     │
                    │ • Yahoo Finance     │
                    │ • DuckDuckGo Search │
                    │ • News APIs         │
                    └─────────────────────┘
```

---

## 3. Strategy-First Flow (v4.0)

### 3.1 Overview

Version 4.0 introduces a **Strategy-First Architecture** that fundamentally changes how the app operates:

1. **Input**: User provides principal amount, time horizon, risk tolerance, investment goal
2. **Strategy Matching**: System recommends investment strategies that fit the user's criteria
3. **Pre-Aligned Stocks**: Each strategy shows 10+ pre-screened stocks with alignment scores
4. **On-Demand Analysis**: User can trigger detailed analysis on any stock
5. **Interactive Allocation**: Sliders to allocate capital across selected stocks

### 3.2 Two-Tier Valuation System

```
┌─────────────────────────────────────────────────────────────────────────┐
│                      TWO-TIER VALUATION ARCHITECTURE                    │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│   TIER 1: HIGH-LEVEL (Weekly Batch)          TIER 2: DETAILED (On-Demand)
│   ┌─────────────────────────────┐            ┌─────────────────────────┐
│   │  StockStrategyAlignment     │            │    StockValuation       │
│   │  ─────────────────────────  │            │  ─────────────────────  │
│   │  • alignment_score (0-100)  │───────────▶│  • fundamental_score    │
│   │  • alignment_strength       │            │  • technical_score      │
│   │  • last_screened_at         │            │  • sentiment_score      │
│   │  • latest_valuation_id (FK) │◀───────────│  • intrinsic_value      │
│   │  • last_detailed_at         │   Updates  │  • 100+ detailed fields │
│   └─────────────────────────────┘            └─────────────────────────┘
│                                                                         │
│   Refreshed: Weekly via batch job            Refreshed: User-triggered  │
│   Source: Screening criteria matching        Source: Full AI analysis   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### 3.3 Database Models (New)

```python
# AlignmentStrength Enum
class AlignmentStrength(str, Enum):
    STRONG = "strong"      # 80-100% criteria match
    MODERATE = "moderate"  # 60-79% criteria match  
    LOOSE = "loose"        # 40-59% criteria match
    WEAK = "weak"          # < 40% criteria match

# StockValuation - Detailed valuation storage
class StockValuation(Base):
    id: int (PK)
    ticker: str (indexed)
    company_name: str
    sector: str
    
    # Fundamental metrics (100+ fields)
    fundamental_score: float
    pe_ratio, pb_ratio, roe, debt_to_equity...
    intrinsic_value, dcf_value, ddm_value...
    
    # Technical metrics  
    technical_score: float
    sma_50, sma_200, rsi_14, macd...
    
    # Sentiment metrics
    sentiment_score: float
    news_sentiment, social_sentiment...
    
    # Overall verdict
    overall_score: float
    overall_verdict: str  # BUY/HOLD/SELL
    action: str
    
    analyzed_at: datetime

# StockStrategyAlignment - Links stocks to strategies
class StockStrategyAlignment(Base):
    id: int (PK)
    strategy_id: int (FK → InvestmentStrategy)
    ticker: str (indexed)
    
    alignment_score: float (0-100)
    alignment_strength: AlignmentStrength
    criteria_matched: JSON
    
    latest_valuation_id: int (FK → StockValuation, nullable)
    last_detailed_at: datetime (nullable)
    last_screened_at: datetime
    
    # Unique constraint: (strategy_id, ticker)

# ValuationHistory - Audit trail
class ValuationHistory(Base):
    id: int (PK)
    valuation_id: int (FK → StockValuation)
    ticker: str
    overall_score: float
    overall_verdict: str
    snapshot_data: JSON
    recorded_at: datetime
```

### 3.4 Strategy Alignment Service

**Location**: `src/services/strategy_alignment.py`

**Key Methods**:

| Method | Purpose |
|--------|---------|
| `get_recommended_strategies()` | Match user criteria to strategies |
| `get_aligned_stocks()` | Get pre-aligned stocks for a strategy |
| `get_loosely_aligned_stocks()` | Suggest new stocks from loose alignments |
| `save_valuation_and_update_alignments()` | Save detailed analysis, update all alignments |
| `run_weekly_analysis()` | Batch job to refresh S&P 500 alignments |

**Matching Algorithm**:
```python
Score = (
    risk_match * 0.30 +      # Risk tolerance alignment
    horizon_match * 0.25 +   # Time horizon alignment  
    category_match * 0.25 +  # Investment category match
    capital_match * 0.10 +   # Minimum capital fit
    performance_adj * 0.10   # Historical performance bonus
)
```

### 3.5 Strategy Explorer UI

**Location**: `app/pages/strategy_explorer.py`

**Flow**:
```
┌───────────────────────────────────────────────────────────────┐
│ Step 1: Investment Parameters                                 │
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐           │
│ │ Principal    │ │ Time Horizon │ │ Risk Level   │           │
│ │ $10,000      │ │ Long-term    │ │ Moderate     │           │
│ └──────────────┘ └──────────────┘ └──────────────┘           │
│                    [Find Matching Strategies]                 │
└───────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌───────────────────────────────────────────────────────────────┐
│ Step 2: Select Strategy                                       │
│ ┌─────────────────────────────────────────────────────────┐  │
│ │ 📊 Dividend Growth Strategy          Match: 92%         │  │
│ │ Focus on companies with consistent dividend increases    │  │
│ │ Risk: Moderate | Horizon: Long | Category: Income       │  │
│ │                                           [Select]      │  │
│ └─────────────────────────────────────────────────────────┘  │
│ ┌─────────────────────────────────────────────────────────┐  │
│ │ 📈 Quality Growth Strategy           Match: 87%         │  │
│ │ High-quality companies with sustainable growth          │  │
│ └─────────────────────────────────────────────────────────┘  │
└───────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌───────────────────────────────────────────────────────────────┐
│ Step 3: Analyze Aligned Stocks                                │
│ ┌─────────────────────────────────────────────────────────┐  │
│ │ ☑ AAPL - Apple Inc          Tech     85% (strong)       │  │
│ │ ☑ MSFT - Microsoft Corp     Tech     82% (strong)       │  │
│ │ ☐ JNJ  - Johnson & Johnson  Health   78% (moderate)     │  │
│ │ ...                                                      │  │
│ │                                                          │  │
│ │ [Run Full Analysis (3 stocks)]    [Suggest New Shares]  │  │
│ └─────────────────────────────────────────────────────────┘  │
│                                                               │
│ Analysis Results:                                             │
│ ┌──────┬──────────┬────────┬────────┬─────────┬───────────┐  │
│ │Ticker│ Price    │ Target │ Upside │ Score   │ Verdict   │  │
│ ├──────┼──────────┼────────┼────────┼─────────┼───────────┤  │
│ │ AAPL │ $178.50  │ $210.00│ +17.6% │ 78/100  │ BUY       │  │
│ │ MSFT │ $375.20  │ $420.00│ +11.9% │ 82/100  │ BUY       │  │
│ └──────┴──────────┴────────┴────────┴─────────┴───────────┘  │
└───────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌───────────────────────────────────────────────────────────────┐
│ Step 4: Allocate Investment                                   │
│ ┌─────────────────────────────────────────────────────────┐  │
│ │ AAPL ████████████████████░░░░ 40% → $4,000              │  │
│ │ MSFT █████████████░░░░░░░░░░░ 35% → $3,500              │  │
│ │ Cash ████████░░░░░░░░░░░░░░░░ 25% → $2,500              │  │
│ └─────────────────────────────────────────────────────────┘  │
│                                                               │
│ Portfolio Metrics:                                            │
│ • Weighted Upside: +14.2%                                     │
│ • Weighted Score: 80/100                                      │
│ • Positions: 2                                                │
│                                                               │
│                    [✅ Confirm Allocation]                    │
└───────────────────────────────────────────────────────────────┘
```

### 3.6 Weekly Batch Analysis

**Purpose**: Keep stock-strategy alignments fresh for instant recommendations

**Schedule**: Every Sunday at 2:00 AM UTC (configurable)

**Process**:
1. Load all active strategies from database
2. For each strategy, screen S&P 500 against criteria
3. Calculate alignment scores for matching stocks
4. Upsert into `StockStrategyAlignment` table
5. Log results and send notification

**Configuration** (via environment variables):
```bash
WEEKLY_ANALYSIS_ENABLED=true
WEEKLY_ANALYSIS_CRON="0 2 * * 0"  # Sunday 2 AM
WEEKLY_ANALYSIS_UNIVERSE=sp500
```

### 3.7 Navigation Integration

The Strategy Explorer is now the **default mode** when users log in:

```python
# In streamlit_app.py
nav_mode = st.sidebar.radio(
    "Choose Mode",
    ["🎯 Strategy Explorer (NEW)", "🔍 Direct Analysis (Legacy)"]
)

if "Strategy Explorer" in nav_mode:
    render_strategy_explorer()  # New strategy-first flow
else:
    # Original direct analysis flow
```

---

## 3.8 Enhanced Features (v4.1)

### 3.8.1 Portfolio Backtesting

**Location**: `app/pages/strategy_explorer.py` - Step 5

Full portfolio backtesting capability with:

- **Time Periods**: 3M, 6M, 1Y, 2Y, 3Y, 5Y, Custom
- **Rebalancing Options**: Buy & Hold, Monthly, Quarterly, Annually
- **Market-Aware Benchmarks**: Auto-selects appropriate benchmark based on market region
- **Dividend Reinvestment**: Configurable DRIP simulation
- **Performance Metrics**:
  - Total Return, CAGR
  - Volatility (annualized)
  - Sharpe Ratio, Sortino Ratio
  - Maximum Drawdown
  - Win Rate (daily returns)
- **Interactive Charts**: Plotly visualizations comparing portfolio vs benchmark

### 3.8.2 Dynamic Expected Returns

**Location**: `src/services/strategy_alignment.py`

Instead of static expected returns from strategy definitions, calculates **real 3-year historical CAGR** from aligned stocks:

```python
def calculate_dynamic_expected_return(
    self,
    strategy_id: int,
    min_alignment: float = 60.0
) -> Optional[float]:
    """
    Calculate expected return based on aligned stocks' 3-year historical performance.
    
    Returns:
        Average annualized return (CAGR) of top aligned stocks, or None if insufficient data.
    """
```

**UI Display**: Shows both static (research-based) and dynamic (performance-based) returns with info icon explaining methodology.

### 3.8.3 Market Region Filter

**Location**: Multiple files

Filters the entire analysis pipeline by geographic market region:

| Region | Universe Files | Benchmark ETFs |
|--------|----------------|----------------|
| 🇺🇸 US | sp500.json, nasdaq100.json, sp100.json | SPY, QQQ, DIA, IWM |
| 🇪🇺 Europe | europe.json (ADRs) | FEZ, EFA, EWU, EWG |
| 🌏 Asia | asia.json (ADRs) | EFA, EWJ, FXI, EWY |
| 🌐 Emerging | emerging.json (ADRs) | EEM, FXI, EWZ, INDA |
| 🌎 Global | All universes combined | ACWI, SPY, EFA, EEM |

**Database Model**:
```python
class MarketRegion(str, Enum):
    US = "us"
    EUROPE = "europe"
    ASIA = "asia"
    EMERGING = "emerging"
    GLOBAL = "global"
```

**Implementation**:
- Universe files include `"market": "us"` metadata
- `_get_universe_stocks()` filters by market region
- Service constructor accepts `market_region` parameter
- UI stores selection in `st.session_state.market_region`

### 3.8.4 Fundamental Analysis Caching

**Location**: `src/services/fundamental_cache.py`, `src/agents/earnings_monitor.py`

Caches fundamental analysis results in the database with intelligent refresh based on earnings calendar:

**Database Models**:
```python
class FundamentalAnalysisCache(Base):
    __tablename__ = 'fundamental_analysis_cache'
    
    id: int (PK)
    ticker: str (indexed, unique)
    analysis_data: JSON  # Full FundamentalResult as JSON
    
    # FMP API data
    fmp_dcf_value: float
    fmp_rating: str  # S, A, B, C, D, F
    fmp_rating_score: int
    fmp_rating_recommendation: str
    
    # Staleness tracking
    last_earnings_date: datetime
    next_earnings_date: datetime
    fiscal_year: str
    fiscal_quarter: str
    
    created_at: datetime
    updated_at: datetime
    is_stale: bool (computed)

class EarningsCalendarCache(Base):
    __tablename__ = 'earnings_calendar_cache'
    
    id: int (PK)
    ticker: str (indexed, unique)
    
    # FMP earnings calendar data
    last_earnings_date: datetime
    next_earnings_date: datetime (indexed)
    fiscal_date_ending: str
    eps_estimated: float
    eps_actual: float
    revenue_estimated: float
    revenue_actual: float
    
    updated_at: datetime
```

**Refresh Logic**:
1. Check if cached analysis exists
2. If exists, check if stale (new earnings released since cache)
3. If stale or missing, fetch fresh data from FMP API
4. Cache results with earnings calendar metadata

**CLI Commands**:
```bash
# Refresh all fundamentals in cache
python -m scripts.refresh_fundamentals --all

# Refresh specific ticker
python -m scripts.refresh_fundamentals --ticker AAPL

# Refresh stale entries only
python -m scripts.refresh_fundamentals --stale-only
```

### 3.8.5 Data Universe Validation

**Location**: `data/universes/*.json`, `scripts/validate_universe.py`

All stock universes are validated against three data providers:

| Provider | Validation Check |
|----------|------------------|
| **Alpaca** | Asset is tradeable via API |
| **Yahoo Finance** | Historical price data available |
| **FMP** | Fundamental data available |

**Universe File Structure**:
```json
{
  "name": "S&P 500 Tradeable",
  "description": "...",
  "lastUpdated": "2026-01-30",
  "totalAssets": 100,
  "market": "us",
  "exchange": "NYSE/NASDAQ",
  "stocks": [
    {
      "symbol": "AAPL",
      "name": "Apple Inc.",
      "sector": "Technology",
      "industry": "Consumer Electronics",
      "validated": {
        "alpaca": true,
        "yahooFinance": true,
        "fmp": true,
        "validatedAt": "2026-01-30"
      }
    }
  ]
}
```

**Available Universes**:
- `sp500.json` - Top 100 S&P 500 stocks (US)
- `nasdaq100.json` - Top 50 NASDAQ 100 stocks (US)
- `sp100.json` - S&P 100 stocks (US)
- `europe.json` - 25 European ADRs
- `asia.json` - 20 Asian ADRs
- `emerging.json` - 20 Emerging Market ADRs

### 3.8.6 Alpaca Trading Integration

**Location**: `app/pages/strategy_explorer.py` - Step 6

Enables real trade execution via Alpaca API after backtesting:

**Features**:
- Paper/Live trading mode detection
- Account balance display (buying power, portfolio value, cash)
- Order preview with share calculations
- Market order execution
- Position verification after trades

**Configuration**:
```bash
ALPACA_API_KEY=your_api_key
ALPACA_API_SECRET=your_secret_key
ALPACA_PAPER=true  # Set to false for live trading
```

**Safety Features**:
- Backtest strongly recommended before trading
- Skip backtest requires explicit acknowledgment
- Clear paper vs live mode indicators
- Order preview before execution

---

### 3.9 Infrastructure Improvements (v4.2)

Version 4.2 focuses on production hardening, code quality, and developer experience.

#### 3.9.1 Integration Monitor Agent

**Location**: `src/agents/integration_monitor.py`

New agent that monitors external integrations and package versions:

**Features**:
- PyPI version checking for all dependencies
- API health checks (Anthropic, yfinance, Stripe, Alpaca)
- Breaking change detection with changelog URLs
- Upgrade risk assessment (low/medium/high)
- Admin dashboard integration

**Usage**:
```python
from src.agents.integration_monitor import get_integration_monitor

monitor = get_integration_monitor()
report = monitor.generate_report()

# Access via Admin Panel → System → Integration & Package Versions
```

**Monitored Packages**:
| Package | Risk Assessment | Breaking Changes Detection |
|---------|-----------------|---------------------------|
| stripe | High | v14 migration notes |
| anthropic | Medium | API changes tracked |
| pandas | Medium | 3.0 compatibility |
| yfinance | Low | Rate limit changes |
| alpaca-py | Medium | SDK version changes |

#### 3.9.2 Pydantic API Schemas

**Location**: `src/api/schemas.py`

Comprehensive Pydantic v2 schemas for strict API validation:

**Schema Categories**:
- **Trade Schemas**: `TradeOrderRequest`, `TradeOrderResponse`
- **Portfolio Schemas**: `PortfolioCreateRequest`, `PortfolioAllocation`
- **Analysis Schemas**: `AnalysisRequest`, `ValuationResult`
- **User Schemas**: `UserRegistrationRequest`, `UserLoginRequest`
- **Strategy Schemas**: `StrategyCreateRequest`, `StrategyScreeningCriteria`
- **Health Schemas**: `HealthCheckResponse`, `IntegrationStatus`

**Key Validations**:
```python
# Investment amount: $0.01 - $100M
InvestmentAmount = Annotated[float, Field(gt=0, le=100_000_000)]

# Risk score: 1-10
RiskScore = Annotated[int, Field(ge=1, le=10)]

# Portfolio allocations must sum to 100%
@model_validator(mode="after")
def validate_allocations(self) -> "PortfolioCreateRequest":
    total_weight = sum(a.weight for a in self.target_allocations)
    if abs(total_weight - 100) > 0.01:
        raise ValueError("Allocation weights must sum to 100%")
```

#### 3.9.3 Request Timeout Configuration

**Location**: `src/utils/resilience.py`

Centralized timeout configuration for all external services:

```python
class TimeoutConfig:
    ANTHROPIC_TIMEOUT: int = 120   # AI requests can be slow
    GROK_TIMEOUT: int = 60
    YFINANCE_TIMEOUT: int = 30
    FMP_TIMEOUT: int = 30
    ALPACA_TIMEOUT: int = 30
    STRIPE_TIMEOUT: int = 30
    DB_QUERY_TIMEOUT: int = 60
    NEWS_API_TIMEOUT: int = 15
    DEFAULT_TIMEOUT: int = 30
```

**Environment Override**:
```bash
ANTHROPIC_TIMEOUT=180
YFINANCE_TIMEOUT=45
DEFAULT_API_TIMEOUT=60
```

**Usage**:
```python
from src.utils.resilience import TimeoutConfig, timeout

@timeout(TimeoutConfig.YFINANCE_TIMEOUT)
def fetch_stock_data(ticker: str):
    ...
```

#### 3.9.4 Docker Consolidation

**Location**: Root `Dockerfile` and `compose.yaml`

Consolidated Docker setup for production deployment:

**Services**:
| Service | Port | Purpose |
|---------|------|---------|
| web | 8501 | Streamlit frontend |
| webhook | 8000 | FastAPI webhook server |
| postgres | 5432 | PostgreSQL database |
| redis | 6379 | Caching layer |
| migrate | - | Database migrations (run once) |

**Docker Compose Commands**:
```bash
# Development
docker compose up

# Production with migrations
docker compose --profile migrations up

# Webhook development with Stripe CLI
stripe listen --forward-to localhost:8000/webhook/stripe
```

#### 3.9.5 Stripe v14 Migration

**Location**: `src/services/stripe_service.py`

Migrated from Stripe SDK v11 to v14 using new StripeClient pattern:

**Before (v11)**:
```python
import stripe
stripe.api_key = api_key
stripe.Customer.create(email=email)
```

**After (v14)**:
```python
from stripe import StripeClient
client = StripeClient(api_key)
client.customers.create(params={"email": email})
```

**Key Changes**:
- All API calls use `StripeClient` instance
- Method signatures use `params={}` pattern
- Better type safety and IDE support
- Improved error handling

#### 3.9.6 pandas 3.0 Compatibility

Fixed deprecated `inplace=True` patterns for pandas 3.0:

**Before**:
```python
df.dropna(inplace=True)
df.fillna(0, inplace=True)
```

**After**:
```python
df = df.dropna()
df = df.fillna(0)
```

**Affected Files**:
- `src/models/factor_models.py`
- `src/models/ml_pipeline.py`

---

### 2.3 Data Flow (Legacy Direct Analysis)

```
User Input (Goal + Capital + Risk Tolerance)
         │
         ▼
    ┌─────────┐
    │Director │ ──────► Parse goal, create strategy
    └────┬────┘
         │
         ▼
    ┌───────────┐
    │AssetFinder│ ──────► Screen universe, return candidates
    └─────┬─────┘
          │
    ┌─────▼─────┬────────────┬────────────┐
    │           │            │            │
    ▼           ▼            ▼            ▼
┌────────┐ ┌────────┐ ┌──────────┐ ┌──────────┐
│Fund.   │ │Tech.   │ │Sentiment │ │  Risk    │
│Analyst │ │Analyst │ │Scout     │ │ Manager  │
└───┬────┘ └───┬────┘ └────┬─────┘ └────┬─────┘
    │          │           │            │
    └──────────┴─────┬─────┴────────────┘
                     │
                     ▼
              ┌────────────┐
              │ Blackboard │ ◄── Aggregate all analysis
              └─────┬──────┘
                    │
                    ▼
           ┌────────────────┐
           │   Portfolio    │
           │   Optimizer    │ ──────► Generate optimal allocation
           └───────┬────────┘
                   │
                   ▼
            ┌─────────────┐
            │ Final Plan  │ ──────► Return to user
            └─────────────┘
```

---

## 3. Agent Specifications

### 3.1 Director Agent (Orchestrator)

**Purpose:** Central coordinator that manages the entire investment analysis workflow.

#### User Stories
| ID | As a... | I want to... | So that... |
|----|---------|--------------|------------|
| D-001 | User | Input my investment goal in natural language | I don't need financial expertise |
| D-002 | User | See the analysis progress in real-time | I understand what's happening |
| D-003 | System | Coordinate multiple agents | Analysis is comprehensive |
| D-004 | System | Handle agent failures gracefully | The system remains stable |

#### Acceptance Criteria
- [x] **AC-D-001:** Parse natural language goals into structured strategy objects
- [x] **AC-D-002:** Manage agent lifecycle (start, monitor, terminate)
- [x] **AC-D-003:** Implement retry logic with exponential backoff (max 3 retries)
- [x] **AC-D-004:** Emit status events for UI streaming
- [x] **AC-D-005:** Aggregate results from all agents into unified recommendation
- [x] **AC-D-006:** Handle timeout (30s per agent, 5min total)
- [x] **AC-D-007:** Log all decisions for audit trail

#### Interface Specification
```python
class Director:
    """
    Central orchestrator for multi-agent investment analysis.
    
    Attributes:
        blackboard (Blackboard): Shared state management
        agents (Dict[str, BaseAgent]): Registered sub-agents
        llm (LLMClient): Language model client
        config (Settings): Application configuration
    """
    
    def __init__(
        self,
        llm_provider: str = "deepseek",
        model: str = "deepseek-chat",
        api_key: Optional[str] = None
    ) -> None:
        """Initialize Director with LLM configuration."""
        
    async def analyze(
        self,
        goal: str,
        capital: float,
        risk_tolerance: int,  # 1-10 scale
        constraints: Optional[Dict[str, Any]] = None
    ) -> AnalysisResult:
        """
        Execute full investment analysis workflow.
        
        Args:
            goal: Natural language investment goal
            capital: Available investment capital in USD
            risk_tolerance: Risk tolerance (1=conservative, 10=aggressive)
            constraints: Optional constraints (sectors, ESG, etc.)
            
        Returns:
            AnalysisResult with portfolio recommendation
            
        Raises:
            AnalysisError: If critical agents fail
            TimeoutError: If analysis exceeds 5 minutes
        """
        
    def get_status(self) -> Dict[str, AgentStatus]:
        """Get current status of all agents."""
        
    def cancel(self) -> None:
        """Cancel ongoing analysis."""
```

#### State Machine
```
                    ┌─────────────┐
                    │    IDLE     │
                    └──────┬──────┘
                           │ analyze()
                           ▼
                    ┌─────────────┐
                    │  PLANNING   │ ──── Parse goal, select strategy
                    └──────┬──────┘
                           │
                           ▼
                    ┌─────────────┐
                    │  SCREENING  │ ──── AssetFinder active
                    └──────┬──────┘
                           │
                           ▼
                    ┌─────────────┐
                    │  ANALYZING  │ ──── Analysts working in parallel
                    └──────┬──────┘
                           │
                           ▼
                    ┌─────────────┐
                    │ OPTIMIZING  │ ──── Portfolio optimization
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
       ┌──────────┐ ┌──────────┐ ┌──────────┐
       │ COMPLETE │ │  FAILED  │ │ TIMEOUT  │
       └──────────┘ └──────────┘ └──────────┘
```

---

### 3.2 Asset Finder Agent

**Purpose:** Screen and filter stocks from defined universes based on investment criteria.

#### User Stories
| ID | As a... | I want to... | So that... |
|----|---------|--------------|------------|
| AF-001 | Director | Get candidates matching criteria | I can analyze relevant stocks |
| AF-002 | System | Use pre-defined universes | I avoid API rate limits |
| AF-003 | System | Fallback to mock data | Development isn't blocked |

#### Acceptance Criteria
- [x] **AC-AF-001:** Support multiple universes (SP100, SP500, NASDAQ100)
- [x] **AC-AF-002:** Filter by: PE ratio, PEG, revenue growth, market cap, sector
- [x] **AC-AF-003:** Return maximum 20 candidates (configurable)
- [x] **AC-AF-004:** Cache API responses for 1 hour
- [x] **AC-AF-005:** Graceful fallback to mock data with warning log
- [x] **AC-AF-006:** Complete screening within 30 seconds

#### Filter Criteria Matrix
| Strategy | PE Filter | Growth Filter | Sector Filter | Additional |
|----------|-----------|---------------|---------------|------------|
| Value | PE < 15 | - | - | P/B < 2 |
| Growth | - | Revenue Growth > 15% | - | PEG < 2 |
| Dividend | - | - | - | Dividend Yield > 3% |
| Tech Growth | PE < 30 | Revenue Growth > 20% | Technology | - |
| Defensive | PE < 20 | - | Healthcare, Utilities | Beta < 1 |
| Momentum | - | - | - | 52-week high within 10% |

#### Interface Specification
```python
class AssetFinder:
    """
    Stock screening agent using predefined universes.
    
    Universes:
        - sp100: Top 100 S&P 500 by market cap
        - sp500: Full S&P 500
        - nasdaq100: Top 100 NASDAQ
        - custom: User-defined ticker list
    """
    
    def __init__(
        self,
        universe: str = "sp100",
        cache_ttl: int = 3600  # seconds
    ) -> None:
        """Initialize with stock universe."""
        
    async def find_candidates(
        self,
        strategy: str,
        filters: Optional[Dict[str, Any]] = None,
        max_results: int = 20
    ) -> List[StockCandidate]:
        """
        Screen stocks matching investment criteria.
        
        Args:
            strategy: Investment strategy name
            filters: Custom filter overrides
            max_results: Maximum candidates to return
            
        Returns:
            List of StockCandidate objects
        """
        
    def get_universe_tickers(self) -> List[str]:
        """Get all tickers in current universe."""
```

---

### 3.3 Fundamental Analyst Agent

**Purpose:** Perform deep fundamental analysis using multiple valuation models.

#### User Stories
| ID | As a... | I want to... | So that... |
|----|---------|--------------|------------|
| FA-001 | Director | Get intrinsic value estimates | I can identify undervalued stocks |
| FA-002 | Director | See multiple valuation methods | I have confidence in the analysis |
| FA-003 | System | Self-correct calculation errors | Analysis is reliable |

#### Acceptance Criteria
- [x] **AC-FA-001:** Implement 6 valuation models (see Section 4)
- [x] **AC-FA-002:** Calculate 25+ financial ratios (see Section 5)
- [x] **AC-FA-003:** Handle missing data gracefully (use industry averages)
- [x] **AC-FA-004:** Provide confidence score (0-100) for each valuation
- [x] **AC-FA-005:** Self-correct code errors (max 3 attempts)
- [x] **AC-FA-006:** Complete analysis within 45 seconds per stock
- [x] **AC-FA-007:** Return structured JSON with all metrics

#### Interface Specification
```python
class FundamentalAnalyst:
    """
    Deep fundamental analysis using institutional-grade models.
    
    Features:
        - Multiple valuation models with weighted average
        - Self-correcting code execution
        - Comprehensive ratio analysis
    """
    
    def __init__(
        self,
        llm: Optional[LLMClient] = None,
        models: List[str] = ["dcf", "ddm", "comparable", "residual_income"]
    ) -> None:
        """Initialize with valuation models."""
        
    async def analyze(
        self,
        ticker: str,
        years_historical: int = 5,
        years_forecast: int = 5
    ) -> FundamentalAnalysis:
        """
        Perform comprehensive fundamental analysis.
        
        Returns:
            FundamentalAnalysis with:
                - intrinsic_value: Weighted average from all models
                - model_results: Individual model outputs
                - ratios: All calculated financial ratios
                - confidence: Confidence score (0-100)
                - verdict: BUY/HOLD/SELL recommendation
        """
        
    def get_financial_statements(
        self,
        ticker: str,
        years: int = 5
    ) -> FinancialStatements:
        """Fetch income statement, balance sheet, cash flow."""
```

---

### 3.4 Technical Analyst Agent

**Purpose:** Analyze price action and generate technical signals.

#### User Stories
| ID | As a... | I want to... | So that... |
|----|---------|--------------|------------|
| TA-001 | Director | Get technical signals | I can time entry/exit points |
| TA-002 | User | See chart patterns | I understand price action |
| TA-003 | System | Combine multiple indicators | Signals are more reliable |

#### Acceptance Criteria
- [x] **AC-TA-001:** Implement 15+ technical indicators (see Section 7)
- [x] **AC-TA-002:** Generate composite signal (-1 to +1)
- [x] **AC-TA-003:** Identify support/resistance levels
- [ ] **AC-TA-004:** Detect chart patterns (head & shoulders, double top/bottom)
- [x] **AC-TA-005:** Provide trend classification (bullish/bearish/neutral)
- [ ] **AC-TA-006:** Calculate optimal entry/exit zones

#### Interface Specification
```python
class TechnicalAnalyst:
    """
    Technical analysis using price action and indicators.
    
    Indicators:
        - Trend: SMA, EMA, MACD, ADX
        - Momentum: RSI, Stochastic, CCI, Williams %R
        - Volatility: Bollinger Bands, ATR, Keltner Channels
        - Volume: OBV, VWAP, Accumulation/Distribution
    """
    
    async def analyze(
        self,
        ticker: str,
        period: str = "1y",
        interval: str = "1d"
    ) -> TechnicalAnalysis:
        """
        Perform technical analysis on price data.
        
        Returns:
            TechnicalAnalysis with:
                - signal: Composite signal (-1 to +1)
                - trend: Current trend classification
                - indicators: All calculated indicators
                - support_resistance: Key price levels
                - patterns: Detected chart patterns
        """
```

---

### 3.5 Sentiment Scout Agent

**Purpose:** Analyze market sentiment from news and social media.

#### User Stories
| ID | As a... | I want to... | So that... |
|----|---------|--------------|------------|
| SS-001 | Director | Get sentiment score | I understand market perception |
| SS-002 | System | Detect risk keywords | I can flag potential issues |
| SS-003 | User | See news summary | I'm informed about recent events |

#### Acceptance Criteria
- [x] **AC-SS-001:** Fetch news from multiple sources (DuckDuckGo, RSS feeds)
- [x] **AC-SS-002:** Analyze sentiment using VADER + FinBERT
- [x] **AC-SS-003:** Detect panic keywords ("fraud", "investigation", "lawsuit", "bankruptcy")
- [x] **AC-SS-004:** Calculate aggregate sentiment (-1.0 to +1.0)
- [x] **AC-SS-005:** Summarize top 5 news items
- [x] **AC-SS-006:** Cache results for 30 minutes

#### Panic Keywords
```python
PANIC_KEYWORDS = [
    "fraud", "investigation", "sec probe", "lawsuit", "bankruptcy",
    "default", "delisting", "accounting scandal", "ceo resign",
    "fbi", "indictment", "ponzi", "misleading", "restatement"
]
```

#### Interface Specification
```python
class SentimentScout:
    """
    News and sentiment analysis agent.
    
    Sources:
        - DuckDuckGo News Search
        - RSS Feeds (configurable)
        - Social media (future: Reddit, Twitter)
    """
    
    async def analyze(
        self,
        ticker: str,
        company_name: str,
        days_back: int = 7
    ) -> SentimentAnalysis:
        """
        Analyze market sentiment for a stock.
        
        Returns:
            SentimentAnalysis with:
                - score: Aggregate sentiment (-1 to +1)
                - news_items: List of analyzed articles
                - panic_detected: Boolean flag
                - panic_reasons: List of detected issues
                - summary: AI-generated news summary
        """
```

---

### 3.6 Risk Manager Agent

**Purpose:** Assess and manage portfolio risk.

#### User Stories
| ID | As a... | I want to... | So that... |
|----|---------|--------------|------------|
| RM-001 | Director | Get risk metrics | I can size positions appropriately |
| RM-002 | User | Understand potential losses | I can make informed decisions |
| RM-003 | System | Run stress tests | Portfolio is resilient |

#### Acceptance Criteria
- [x] **AC-RM-001:** Calculate VaR (95%, 99%) using historical and parametric methods
- [x] **AC-RM-002:** Calculate CVaR (Expected Shortfall)
- [x] **AC-RM-003:** Run Monte Carlo simulation (10,000 paths)
- [x] **AC-RM-004:** Perform stress tests (2008 crisis, COVID crash scenarios)
- [x] **AC-RM-005:** Calculate correlation matrix for portfolio
- [x] **AC-RM-006:** Determine position limits based on risk tolerance
- [x] **AC-RM-007:** Calculate Sharpe, Sortino, Calmar ratios

#### Interface Specification
```python
class RiskManager:
    """
    Risk assessment and management agent.
    
    Metrics:
        - VaR: Value at Risk (historical, parametric, Monte Carlo)
        - CVaR: Conditional Value at Risk
        - Greeks: Beta, correlation
        - Drawdown: Maximum, average, recovery time
    """
    
    async def assess_stock(
        self,
        ticker: str,
        position_size: float,
        holding_period: int = 30  # days
    ) -> StockRiskAssessment:
        """Assess risk for a single stock position."""
        
    async def assess_portfolio(
        self,
        holdings: Dict[str, float],  # ticker -> weight
        total_capital: float
    ) -> PortfolioRiskAssessment:
        """
        Comprehensive portfolio risk assessment.
        
        Returns:
            PortfolioRiskAssessment with:
                - var_95: 95% VaR in dollars
                - var_99: 99% VaR in dollars
                - cvar_95: Expected shortfall
                - max_drawdown: Historical max drawdown
                - sharpe_ratio: Risk-adjusted return
                - stress_test_results: Scenario analysis
        """
        
    def get_position_limits(
        self,
        risk_tolerance: int,  # 1-10
        capital: float
    ) -> PositionLimits:
        """Calculate position limits based on risk tolerance."""
```

---

## 4. Valuation Models

### 4.1 Discounted Cash Flow (DCF) Model

**Purpose:** Estimate intrinsic value based on projected free cash flows.

#### Formula
```
Intrinsic Value = Σ(FCF_t / (1 + WACC)^t) + Terminal Value / (1 + WACC)^n

Where:
- FCF_t = Free Cash Flow in year t
- WACC = Weighted Average Cost of Capital
- Terminal Value = FCF_n × (1 + g) / (WACC - g)
- g = Terminal growth rate (typically 2-3%)
```

#### Acceptance Criteria
- [x] Calculate Free Cash Flow from financial statements
- [x] Estimate WACC using CAPM for cost of equity
- [x] Project FCF using historical CAGR or analyst estimates
- [x] Apply sensitivity analysis on WACC and growth rate
- [x] Handle negative FCF scenarios
- [x] Return per-share intrinsic value

#### Input Parameters
| Parameter | Source | Default |
|-----------|--------|---------|
| FCF Historical | Financial statements | 5 years |
| Revenue Growth | Historical CAGR or input | Calculated |
| WACC | CAPM calculation | 10% |
| Terminal Growth | Input | 2.5% |
| Projection Years | Input | 5 years |

---

### 4.2 Dividend Discount Model (DDM)

**Purpose:** Value dividend-paying stocks based on expected dividends.

#### Models
1. **Gordon Growth Model (Single-Stage)**
   ```
   P = D₁ / (r - g)
   ```

2. **Two-Stage DDM**
   ```
   P = Σ(D₀ × (1+g₁)^t / (1+r)^t) + (D_n × (1+g₂) / (r-g₂)) / (1+r)^n
   ```

3. **H-Model (Declining Growth)**
   ```
   P = D₀ × (1+g_L) / (r-g_L) + D₀ × H × (g_S - g_L) / (r-g_L)
   ```

#### Acceptance Criteria
- [x] Implement all three DDM variants
- [x] Auto-select model based on dividend history
- [x] Handle non-dividend-paying stocks (return N/A)
- [x] Estimate required return using CAPM
- [x] Validate dividend growth sustainability (payout ratio check)

---

### 4.3 Comparable Company Analysis

**Purpose:** Value company relative to peer group multiples.

#### Multiples
| Multiple | Formula | Best For |
|----------|---------|----------|
| P/E | Price / EPS | Profitable companies |
| EV/EBITDA | Enterprise Value / EBITDA | Capital-intensive |
| P/S | Price / Sales | Growth companies |
| P/B | Price / Book Value | Financial firms |
| EV/Revenue | Enterprise Value / Revenue | SaaS/Tech |
| PEG | P/E / Growth Rate | Growth at reasonable price |

#### Acceptance Criteria
- [x] Auto-select peer group by sector and market cap
- [x] Calculate all 6 multiples for target and peers
- [x] Compute median, mean, and range for each multiple
- [x] Apply multiples to target's metrics
- [x] Return range of implied values
- [x] Flag statistical outliers

---

### 4.4 Residual Income Model

**Purpose:** Value based on economic profit above required return.

#### Formula
```
V₀ = B₀ + Σ(RI_t / (1+r)^t)

Where:
- B₀ = Current book value
- RI_t = Net Income_t - (r × B_{t-1})
- r = Required return on equity
```

#### Acceptance Criteria
- [x] Calculate book value from balance sheet
- [x] Project residual income for 5 years
- [x] Apply terminal value using persistence factor
- [x] Handle negative book value scenarios

---

### 4.5 Monte Carlo Simulation

**Purpose:** Model price distribution using stochastic processes.

#### Method
```
S_t = S₀ × exp((μ - σ²/2)t + σ√t × Z)

Where:
- S₀ = Current price
- μ = Expected return (drift)
- σ = Volatility
- Z = Standard normal random variable
```

#### Acceptance Criteria
- [x] Run 10,000+ simulation paths
- [x] Use historical volatility (252-day rolling)
- [x] Output percentile distribution (5th, 25th, 50th, 75th, 95th)
- [x] Visualize price cone
- [x] Calculate probability of profit

---

### 4.6 Earnings Power Value (EPV)

**Purpose:** Value based on sustainable earnings capacity.

#### Formula
```
EPV = Adjusted Earnings / Cost of Capital
```

#### Acceptance Criteria
- [ ] Normalize earnings (remove one-time items)
- [ ] Adjust for business cycle position
- [ ] Compare EPV to reproduction cost of assets
- [ ] Identify franchise value (EPV - Asset Value)

---

### 4.7 Valuation Output Structure

```python
@dataclass
class ValuationResult:
    ticker: str
    current_price: float
    
    # Individual model results
    dcf_value: Optional[float]
    dcf_confidence: float  # 0-100
    
    ddm_value: Optional[float]
    ddm_confidence: float
    
    comparable_value_low: float
    comparable_value_high: float
    comparable_confidence: float
    
    residual_income_value: Optional[float]
    residual_income_confidence: float
    
    # Monte Carlo results
    monte_carlo_median: float
    monte_carlo_5th: float
    monte_carlo_95th: float
    
    # Weighted composite
    intrinsic_value: float  # Confidence-weighted average
    upside_potential: float  # (intrinsic - current) / current
    
    # Recommendation
    verdict: Literal["STRONG_BUY", "BUY", "HOLD", "SELL", "STRONG_SELL"]
    confidence: float  # Overall confidence 0-100
```

---

## 5. Financial Ratios

### 5.1 Profitability Ratios
| Ratio | Formula | Interpretation |
|-------|---------|----------------|
| Gross Margin | (Revenue - COGS) / Revenue | Pricing power |
| Operating Margin | Operating Income / Revenue | Operational efficiency |
| Net Margin | Net Income / Revenue | Bottom-line profitability |
| ROE | Net Income / Shareholders' Equity | Return to shareholders |
| ROA | Net Income / Total Assets | Asset utilization |
| ROIC | NOPAT / Invested Capital | Capital efficiency |

### 5.2 Liquidity Ratios
| Ratio | Formula | Healthy Range |
|-------|---------|---------------|
| Current Ratio | Current Assets / Current Liabilities | 1.5 - 3.0 |
| Quick Ratio | (Current Assets - Inventory) / Current Liabilities | > 1.0 |
| Cash Ratio | Cash / Current Liabilities | > 0.5 |

### 5.3 Solvency Ratios
| Ratio | Formula | Threshold |
|-------|---------|-----------|
| Debt/Equity | Total Debt / Equity | < 2.0 (varies by industry) |
| Debt/Assets | Total Debt / Total Assets | < 0.6 |
| Interest Coverage | EBIT / Interest Expense | > 3.0 |
| Debt/EBITDA | Total Debt / EBITDA | < 4.0 |

### 5.4 Efficiency Ratios
| Ratio | Formula | Interpretation |
|-------|---------|----------------|
| Asset Turnover | Revenue / Total Assets | Higher = better utilization |
| Inventory Turnover | COGS / Average Inventory | Higher = faster sales |
| Receivables Turnover | Revenue / Average Receivables | Collection efficiency |
| Payables Turnover | COGS / Average Payables | Payment practices |
| Cash Conversion Cycle | DIO + DSO - DPO | Working capital efficiency |

### 5.5 Valuation Ratios
| Ratio | Formula | Usage |
|-------|---------|-------|
| P/E | Price / EPS | Relative valuation |
| Forward P/E | Price / Forward EPS | Future expectations |
| PEG | P/E / EPS Growth | Growth-adjusted value |
| P/B | Price / Book Value | Asset-based valuation |
| P/S | Price / Sales | Revenue-based valuation |
| EV/EBITDA | Enterprise Value / EBITDA | Acquisition valuation |
| Dividend Yield | DPS / Price | Income potential |
| Payout Ratio | DPS / EPS | Dividend sustainability |

### 5.6 Growth Metrics
| Metric | Formula | Period |
|--------|---------|--------|
| Revenue CAGR | (Revenue_end / Revenue_start)^(1/n) - 1 | 3, 5 year |
| EPS CAGR | (EPS_end / EPS_start)^(1/n) - 1 | 3, 5 year |
| Book Value CAGR | (BV_end / BV_start)^(1/n) - 1 | 3, 5 year |
| FCF CAGR | (FCF_end / FCF_start)^(1/n) - 1 | 3, 5 year |

---

## 6. Risk Metrics

### 6.1 Value at Risk (VaR)

#### Methods
1. **Historical VaR**
   - Sort historical returns
   - Select percentile (5th for 95% VaR)
   
2. **Parametric VaR**
   ```
   VaR = μ - z × σ × √t
   Where z = 1.645 (95%) or 2.326 (99%)
   ```

3. **Monte Carlo VaR**
   - Simulate 10,000+ paths
   - Calculate percentile of terminal values

### 6.2 Expected Shortfall (CVaR)
```
CVaR = E[Loss | Loss > VaR]
```
Average of losses exceeding VaR threshold.

### 6.3 Greek Metrics
| Metric | Formula | Interpretation |
|--------|---------|----------------|
| Beta | Cov(Ri, Rm) / Var(Rm) | Market sensitivity |
| Alpha | Ri - (Rf + β(Rm - Rf)) | Excess return |
| Correlation | Cov(Ri, Rj) / (σi × σj) | Diversification benefit |
| R-squared | Correlation² | Market dependency |

### 6.4 Drawdown Metrics
| Metric | Formula | Usage |
|--------|---------|-------|
| Max Drawdown | Max((Peak - Trough) / Peak) | Worst-case loss |
| Avg Drawdown | Mean of all drawdowns | Typical loss |
| Recovery Time | Days from trough to new peak | Recovery speed |
| Calmar Ratio | CAGR / Max Drawdown | Return per unit drawdown |

### 6.5 Performance Ratios
| Ratio | Formula | Interpretation |
|-------|---------|----------------|
| Sharpe Ratio | (Rp - Rf) / σp | Return per unit risk |
| Sortino Ratio | (Rp - Rf) / σ_downside | Downside-adjusted return |
| Treynor Ratio | (Rp - Rf) / β | Return per unit market risk |
| Information Ratio | (Rp - Rb) / Tracking Error | Active return efficiency |

---

## 7. Technical Analysis

### 7.1 Trend Indicators
| Indicator | Parameters | Signal |
|-----------|------------|--------|
| SMA | 20, 50, 200 days | Price vs SMA |
| EMA | 12, 26, 50 days | Faster trend |
| MACD | 12, 26, 9 | Line crossover |
| ADX | 14 | Trend strength (>25 = strong) |
| Parabolic SAR | 0.02, 0.2 | Trend direction |

### 7.2 Momentum Indicators
| Indicator | Parameters | Overbought/Oversold |
|-----------|------------|---------------------|
| RSI | 14 | >70 / <30 |
| Stochastic | 14, 3, 3 | >80 / <20 |
| CCI | 20 | >100 / <-100 |
| Williams %R | 14 | >-20 / <-80 |
| ROC | 10 | Positive/Negative |

### 7.3 Volatility Indicators
| Indicator | Parameters | Usage |
|-----------|------------|-------|
| Bollinger Bands | 20, 2σ | Mean reversion |
| ATR | 14 | Position sizing |
| Keltner Channels | 20, 1.5×ATR | Breakout detection |
| Standard Deviation | 20 | Volatility measurement |

### 7.4 Volume Indicators
| Indicator | Formula | Signal |
|-----------|---------|--------|
| OBV | Cumulative volume | Divergence with price |
| VWAP | Σ(Price × Volume) / Σ(Volume) | Intraday fair value |
| A/D Line | ((Close - Low) - (High - Close)) / (High - Low) × Volume | Money flow |
| CMF | Sum(A/D × Volume) / Sum(Volume) | Buying/selling pressure |

### 7.5 Signal Aggregation
```python
def calculate_composite_signal(indicators: Dict) -> float:
    """
    Aggregate multiple indicators into single signal.
    
    Returns: Float from -1.0 (strong sell) to +1.0 (strong buy)
    
    Weights:
        - Trend indicators: 40%
        - Momentum indicators: 30%
        - Volume indicators: 20%
        - Volatility indicators: 10%
    """
```

---

## 8. Sentiment Analysis

### 8.1 NLP Pipeline

```
News Article → Preprocessing → Tokenization → Sentiment Model → Score
                    ↓
            (Clean HTML, normalize)
                    ↓
            FinBERT / VADER
                    ↓
            Aggregate Score (-1 to +1)
```

### 8.2 Sentiment Models

| Model | Type | Best For |
|-------|------|----------|
| VADER | Rule-based | Social media, short text |
| TextBlob | Lexicon-based | General text |
| FinBERT | Transformer | Financial news |

### 8.3 Panic Detection

```python
PANIC_KEYWORDS = {
    "critical": ["fraud", "bankrupt", "delisted", "sec investigation"],
    "high": ["lawsuit", "recall", "breach", "scandal"],
    "medium": ["downgrade", "layoffs", "guidance cut", "miss estimates"]
}

def detect_panic(text: str) -> Tuple[bool, List[str]]:
    """
    Detect panic indicators in text.
    
    Returns:
        (is_panic, list of detected keywords)
    """
```

### 8.4 Source Weighting
| Source | Weight | Reason |
|--------|--------|--------|
| SEC Filings | 1.0 | Official, factual |
| Major News (Reuters, Bloomberg) | 0.9 | Reliable |
| Financial News (CNBC, WSJ) | 0.8 | Established |
| General News | 0.6 | Variable quality |
| Social Media | 0.3 | Noisy, speculative |

---

## 9. Portfolio Optimization

### 9.1 Optimization Methods

#### Mean-Variance Optimization (Markowitz)
```
Minimize: w'Σw (portfolio variance)
Subject to: 
    w'μ ≥ target_return
    Σw = 1
    w ≥ 0 (no short selling)
```

#### Black-Litterman Model
```
Combined Return = [(τΣ)⁻¹ + P'Ω⁻¹P]⁻¹ × [(τΣ)⁻¹π + P'Ω⁻¹Q]

Where:
- π = Equilibrium returns (from CAPM)
- P = View matrix
- Q = View returns
- Ω = View uncertainty
```

#### Hierarchical Risk Parity (HRP)
1. Calculate distance matrix from correlations
2. Hierarchical clustering
3. Quasi-diagonalization
4. Recursive bisection allocation

### 9.2 Constraints
| Constraint | Description | Default |
|------------|-------------|---------|
| Min Weight | Minimum position size | 2% |
| Max Weight | Maximum position size | 25% |
| Sector Max | Maximum sector exposure | 40% |
| Min Stocks | Minimum diversification | 5 |
| Max Stocks | Maximum holdings | 20 |

### 9.3 Rebalancing Rules
| Trigger | Condition | Action |
|---------|-----------|--------|
| Drift | Position deviates >5% from target | Rebalance |
| Calendar | Monthly/Quarterly | Review & rebalance |
| New Analysis | Agent provides new data | Re-optimize |

---

## 10. Frontend Requirements

### 10.1 Pages

#### Dashboard (Main)
| Component | Description | Priority |
|-----------|-------------|----------|
| Goal Input | Natural language text area | P0 |
| Capital Input | Numeric input with currency | P0 |
| Risk Slider | 1-10 scale with labels | P0 |
| Start Button | Trigger analysis | P0 |
| Status Display | Real-time agent updates | P0 |
| Results Table | Final recommendations | P0 |
| Price Chart | Historical + projected | P1 |

#### Portfolio View
| Component | Description | Priority |
|-----------|-------------|----------|
| Holdings Table | Current positions | P0 |
| Allocation Chart | Pie/donut chart | P0 |
| Performance Chart | Time series | P1 |
| Risk Metrics | VaR, Sharpe, Treynor, Calmar, R², Drawdowns, Recovery Time display | P1 ✅ |
| Rebalance Button | Trigger rebalancing | P2 |

#### Analysis Deep Dive
| Component | Description | Priority |
|-----------|-------------|----------|
| Stock Selector | Dropdown/search | P0 |
| Valuation Models | Tabbed display | P0 |
| Financial Ratios | Categorized tables | P1 |
| Technical Charts | Interactive candlestick | P1 |
| Sentiment Display | News + score | P1 |
| **AI Committee Tab** | Multi-agent investment debate | P1 |
| **AI Professor Buttons** | Contextual concept explanations | P1 |

### 10.2 UI/UX Requirements
- [x] Mobile-responsive design
- [x] Dark mode support
- [x] Loading states for all async operations
- [x] Error messages with retry options
- [x] Tooltips explaining financial terms
- [x] **AI Professor info buttons** next to financial concepts
- [x] Export to PDF/CSV

### 10.3 Accessibility
- [x] WCAG 2.1 AA compliance
- [x] Keyboard navigation
- [x] Screen reader support
- [x] Color contrast ratios

---

## 11. Database Schema

### 11.1 Entity Relationship Diagram

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│    User     │────<│  Portfolio  │────<│   Holding   │
└─────────────┘     └─────────────┘     └─────────────┘
       │                   │
       │                   │
       ▼                   ▼
┌─────────────┐     ┌─────────────┐
│  Analysis   │     │ Transaction │
└─────────────┘     └─────────────┘
       │
       ▼
┌─────────────┐
│   Signal    │
└─────────────┘
```

### 11.2 Table Definitions

```sql
-- Users table
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    risk_tolerance INTEGER CHECK (risk_tolerance BETWEEN 1 AND 10),
    preferences JSONB
);

-- Portfolios table
CREATE TABLE portfolios (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    name VARCHAR(100) NOT NULL,
    total_value DECIMAL(15, 2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Holdings table
CREATE TABLE holdings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    portfolio_id UUID REFERENCES portfolios(id),
    ticker VARCHAR(10) NOT NULL,
    shares DECIMAL(15, 6) NOT NULL,
    avg_cost DECIMAL(15, 4) NOT NULL,
    current_price DECIMAL(15, 4),
    weight DECIMAL(5, 4),
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Analyses table
CREATE TABLE analyses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticker VARCHAR(10) NOT NULL,
    analysis_type VARCHAR(50) NOT NULL,
    result JSONB NOT NULL,
    confidence DECIMAL(5, 2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP
);

-- Transactions table
CREATE TABLE transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    portfolio_id UUID REFERENCES portfolios(id),
    ticker VARCHAR(10) NOT NULL,
    action VARCHAR(10) CHECK (action IN ('BUY', 'SELL')),
    shares DECIMAL(15, 6) NOT NULL,
    price DECIMAL(15, 4) NOT NULL,
    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 12. API Specifications

### 12.1 Internal API (FastAPI)

#### Endpoints
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/analyze` | Start analysis |
| GET | `/api/v1/analyze/{id}/status` | Get analysis status |
| GET | `/api/v1/analyze/{id}/result` | Get analysis result |
| GET | `/api/v1/stock/{ticker}` | Get stock data |
| GET | `/api/v1/portfolio/{id}` | Get portfolio |
| POST | `/api/v1/portfolio/{id}/rebalance` | Trigger rebalance |
| POST | `/api/v1/analysis/committee` | AI Committee debate (25 credits) |
| POST | `/api/v1/analysis/explain` | AI Professor explanation (2 credits, cached) |
| GET | `/api/v1/analysis/concepts/popular` | Popular explained concepts (free) |

#### WebSocket
| Endpoint | Purpose |
|----------|---------|
| `/ws/analysis/{id}` | Stream analysis progress |

### 12.2 External APIs

| API | Purpose | Rate Limit | Fallback |
|-----|---------|------------|----------|
| Financial Modeling Prep (FMP) | Primary market data | 300/min | yfinance |
| Yahoo Finance (yfinance) | Price/fundamental data | ~2000/hour | Cache |
| DuckDuckGo Search | News search | Unlimited | Mock data |
| Alpha Vantage | Production data | 5/min (free) | yfinance |
| OpenAI | LLM inference | Varies | DeepSeek |
| DeepSeek | LLM inference | Varies | OpenAI |

---

## 13. Testing Requirements

### 13.1 Test Coverage Targets
| Component | Coverage Target |
|-----------|-----------------|
| Agents | 80% |
| Tools | 90% |
| Models | 95% |
| Core | 85% |
| API | 80% |
| **Overall** | **85%** |

### 13.2 Test Types
| Type | Framework | Scope |
|------|-----------|-------|
| Unit | pytest | Individual functions |
| Integration | pytest | Agent interactions |
| E2E | pytest + selenium | Full workflow |
| Performance | locust | Load testing |
| Property | hypothesis | Edge cases |

### 13.3 Critical Test Cases

#### Agent Tests
- [x] Director handles agent failures gracefully
- [x] AssetFinder returns valid tickers
- [x] FundamentalAnalyst handles missing data
- [x] SentimentScout detects panic keywords
- [x] RiskManager calculates VaR correctly

#### Valuation Tests
- [x] DCF handles negative cash flows
- [ ] DDM handles zero dividends
- [ ] Comparable Analysis finds valid peers
- [ ] Monte Carlo produces reasonable distribution

#### Integration Tests
- [ ] Full analysis workflow completes
- [ ] Database transactions are atomic
- [x] Cache invalidation works correctly
- [x] WebSocket streams updates

---

## 14. Non-Functional Requirements

### 14.1 Performance
| Metric | Target |
|--------|--------|
| Analysis latency | < 60 seconds |
| API response time | < 200ms (p95) |
| UI interaction | < 100ms |
| Database queries | < 50ms (p95) |

### 14.2 Scalability
| Metric | Target |
|--------|--------|
| Concurrent users | 100 |
| Analyses per hour | 500 |
| Database size | 10GB |

### 14.3 Reliability
| Metric | Target |
|--------|--------|
| Uptime | 99.5% |
| Error rate | < 1% |
| Data loss | 0% |

### 14.4 Security
- [x] API authentication (JWT)
- [x] Input validation
- [x] SQL injection prevention
- [x] XSS prevention
- [x] Rate limiting
- [x] Secrets management (env vars)

### 14.5 Monitoring
- [x] Structured logging (JSON)
- [x] Error tracking (Sentry)
- [x] Performance metrics (Prometheus)
- [x] Health checks

---

## Appendix A: Glossary

| Term | Definition |
|------|------------|
| CAGR | Compound Annual Growth Rate |
| CAPM | Capital Asset Pricing Model |
| CVaR | Conditional Value at Risk |
| DCF | Discounted Cash Flow |
| DDM | Dividend Discount Model |
| EPS | Earnings Per Share |
| FCF | Free Cash Flow |
| NOPAT | Net Operating Profit After Tax |
| ROE | Return on Equity |
| ROIC | Return on Invested Capital |
| VaR | Value at Risk |
| WACC | Weighted Average Cost of Capital |

---

## Appendix B: Configuration Reference

```python
# config/settings.py defaults
DEFAULT_SETTINGS = {
    "llm": {
        "provider": "deepseek",
        "model": "deepseek-chat",
        "temperature": 0.1,
        "max_tokens": 4096
    },
    "analysis": {
        "max_candidates": 20,
        "timeout_seconds": 300,
        "retry_attempts": 3
    },
    "valuation": {
        "wacc_default": 0.10,
        "terminal_growth": 0.025,
        "projection_years": 5
    },
    "risk": {
        "var_confidence": 0.95,
        "monte_carlo_simulations": 10000,
        "lookback_days": 252
    },
    "cache": {
        "price_ttl": 300,  # 5 minutes
        "fundamental_ttl": 86400,  # 24 hours
        "news_ttl": 1800  # 30 minutes
    }
}
```

---

## Appendix C: File Structure

```
robo-advisor/
├── src/
│   ├── main.py                    # Application entry point
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── base.py                # BaseAgent abstract class
│   │   ├── director.py            # Director orchestrator
│   │   ├── asset_finder.py        # Stock screening
│   │   ├── fundamental_analyst.py # Valuation analysis
│   │   ├── technical_analyst.py   # Technical signals
│   │   ├── sentiment_scout.py     # News sentiment
│   │   └── risk_manager.py        # Risk assessment
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── data_fetcher.py        # yfinance wrapper
│   │   ├── financial_ratios.py    # 25+ ratios
│   │   ├── valuation_models.py    # Model implementations
│   │   ├── technical_indicators.py # 15+ indicators
│   │   ├── sentiment_analyzer.py  # NLP pipeline
│   │   └── search_tools.py        # Web search
│   ├── models/
│   │   ├── __init__.py
│   │   ├── dcf_model.py
│   │   ├── ddm_model.py
│   │   ├── comparable_analysis.py
│   │   ├── residual_income.py
│   │   └── monte_carlo.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── blackboard.py          # Shared state
│   │   ├── portfolio_optimizer.py # Optimization
│   │   └── risk_metrics.py        # Risk calculations
│   ├── types/
│   │   ├── __init__.py
│   │   ├── agents.py              # Agent protocols
│   │   ├── portfolio.py           # Portfolio types
│   │   └── analysis.py            # Analysis results
│   ├── database/
│   │   ├── __init__.py
│   │   ├── connection.py          # DB connection
│   │   └── models.py              # SQLAlchemy models
│   ├── config/
│   │   ├── __init__.py
│   │   ├── settings.py            # Configuration
│   │   └── constants.py           # Constants
│   └── utils/
│       ├── __init__.py
│       ├── logger.py              # Logging setup
│       ├── validators.py          # Input validation
│       └── formatters.py          # Output formatting
├── app/
│   ├── __init__.py
│   ├── streamlit_app.py           # Main Streamlit app
│   ├── components/
│   │   ├── __init__.py
│   │   ├── sidebar.py
│   │   ├── charts.py
│   │   ├── tables.py
│   │   └── status_display.py
│   └── pages/
│       ├── __init__.py
│       ├── dashboard.py
│       ├── portfolio.py
│       └── analysis.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_agents/
│   ├── test_models/
│   └── test_tools/
├── data/
│   ├── mock_data.py
│   ├── universes/
│   │   ├── sp100.json
│   │   ├── sp500.json
│   │   └── nasdaq100.json
│   └── schemas/
│       └── portfolio_schema.json
├── docs/
│   ├── architecture.md
│   ├── valuation_models.md
│   ├── financial_ratios.md
│   └── api_reference.md
├── scripts/
│   ├── setup_db.py
│   └── seed_data.py
├── requirements.txt
├── pyproject.toml
├── Dockerfile
├── docker-compose.yml
└── README.md
```

---

## 15. Enhanced Features (v3.0)

### 15.1 Enterprise Authentication System ✅

The system includes a complete enterprise-grade authentication system:

| Feature | Implementation | Status |
|---------|---------------|--------|
| Password Hashing | Argon2id (PHC winner) | ✅ |
| 2FA/TOTP | RFC 6238 compliant | ✅ |
| JWT Tokens | HS256 with secure secrets | ✅ |
| Session Management | 24-hour expiry, secure cookies | ✅ |
| RBAC | 6 roles with permission hierarchy | ✅ |
| Password Policy | Zxcvbn strength estimation | ✅ |
| Account Security | Lockout, breach detection | ✅ |

#### Role Hierarchy
```
super_admin > admin > portfolio_manager > analyst > viewer > guest
```

### 15.2 Advanced Valuation Models ✅

Beyond the original 6 required models, we've implemented:

| Model | Type | Description |
|-------|------|-------------|
| Factor Models | Multi-factor | Fama-French, Carhart 4-factor |
| Black-Litterman | Bayesian | Views-based optimization |
| Regime Detection | ML | Hidden Markov Models |
| ML Pipeline | Deep Learning | LSTM, Transformer forecasting |
| Backtesting | Historical | Walk-forward validation |

### 15.3 Alternative Data Sources ✅

| Source | Data Type | Use Case |
|--------|-----------|----------|
| SEC EDGAR | Filings | 10-K, 10-Q, insider trades |
| FRED | Economic | Macro indicators, rates |
| Congressional Trades | Alternative | Insider government trading |

### 15.4 Redis Caching Layer ✅

Production-ready caching with automatic fallback:

```python
# Usage example
from src.utils.redis_cache import RedisCache, redis_cached

# Direct cache usage
cache = RedisCache(namespace="stocks", default_ttl=300)
cache.set("AAPL", stock_data)
data = cache.get("AAPL")

# Decorator for automatic caching
@redis_cached(ttl=3600, namespace="analysis")
def get_stock_analysis(ticker: str):
    ...
```

**Configuration:**
```bash
REDIS_URL=redis://localhost:6379/0
REDIS_ENABLED=true
```

### 15.5 Report Export System ✅

Full export capabilities with multiple formats:

| Format | Features | Library |
|--------|----------|---------|
| **Excel** | Multi-sheet, formatted tables | openpyxl |
| **PDF** | Professional reports with charts | reportlab |
| **JSON** | Structured data export | stdlib |
| **CSV** | Individual data sections | pandas |

**Usage in Streamlit:**
```python
from src.utils.exports import export_to_streamlit

exports = export_to_streamlit(analysis_results)
st.download_button("📊 Excel", exports['excel']['data'], ...)
st.download_button("📄 PDF", exports['pdf']['data'], ...)
```

### 15.6 PostgreSQL Production Support ✅

Enhanced database connection with production-ready settings:

```python
# Automatic detection and configuration
DATABASE_URL=postgresql://user:pass@host:5432/robo_advisor

# Configurable pool settings
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=10
DB_POOL_TIMEOUT=30
DB_POOL_RECYCLE=1800
```

**Features:**
- Connection pooling with pre-ping health checks
- Automatic UTC timezone for consistency
- Application name identification
- SQLite fallback for development

### 15.7 Performance Optimizations ✅

| Optimization | Impact | Implementation |
|-------------|--------|----------------|
| Fast Mode Screening | 10x faster | Pre-categorized ticker lists |
| ThreadPool Analysis | 5x faster | Parallel fundamental analysis |
| TTL Cache | 80% fewer API calls | In-memory with Redis fallback |
| Rate Limiting | No API blocks | Token bucket algorithm |

---

## 16. Next.js Production Frontend (v5.0)

### 16.1 Overview

Version 5.0 introduces a production-ready Next.js frontend that complements the Streamlit pre-production app. The frontend is deployed as a static export for optimal performance and reliability.

**Technology Stack:**
| Layer | Technology | Purpose |
|-------|------------|---------|
| Framework | Next.js 14 (App Router) | React server components, routing |
| Styling | Tailwind CSS | Utility-first CSS framework |
| State | Zustand | Client-side state management |
| Data Fetching | TanStack Query | Server state caching and sync |
| Charts | HTML5 Canvas | Custom high-performance charts |
| Auth | JWT + HttpOnly cookies | Secure authentication |

### 16.2 Page Structure

| Page | Route | Features | Status |
|------|-------|----------|--------|
| Login | `/login` | JWT auth, remember me | ✅ |
| Register | `/register` | Email validation, password strength | ✅ |
| Dashboard | `/dashboard` | Portfolio summary, SPY chart, sectors | ✅ |
| Portfolio | `/portfolio` | Holdings, allocation, performance | ✅ |
| Analysis | `/analysis` | Deep AI analysis, price charts, watchlist | ✅ |
| Trading | `/trading` | Order form, Alpaca status, order history | ✅ |
| Strategies | `/strategies` | Strategy explorer, backtesting | ✅ |
| Billing | `/billing` | Subscriptions, credits, invoices | ✅ |
| Watchlist | `/watchlist` | Price alerts, local storage | ✅ |
| Forgot Password | `/forgot-password` | Password reset request | ✅ |
| Reset Password | `/reset-password` | Token-based password reset | ✅ |
| Admin | `/admin` | User management, billing admin | ✅ |

### 16.3 Component Library

**Core Components:**
```
frontend/src/components/
├── Charts.tsx          # SPYChart, SectorBarChart, DonutChart
├── ui/
│   ├── button.tsx      # Reusable button variants
│   ├── input.tsx       # Form inputs
│   ├── card.tsx        # Card container
│   └── ...
```

**Chart Components:**
| Component | Purpose | Data Source |
|-----------|---------|-------------|
| `SPYChart` | S&P 500 3-month chart with MA20 | `marketApi.spyChart()` |
| `SectorBarChart` | Sector performance comparison | `marketApi.sectors()` |
| `SPYSparkline` | Mini sparkline for dashboards | `marketApi.spyChart()` |
| `SimpleLineChart` | Generic line chart | Any time series |
| `DonutChart` | Portfolio allocation | Portfolio holdings |

### 16.4 API Integration

**API Client Structure:**
```typescript
// frontend/src/lib/api.ts
export const authApi = {
  login: (email, password) => POST('/api/v1/auth/login'),
  register: (data) => POST('/api/v1/auth/register'),
  forgotPassword: (email) => POST('/api/v1/auth/forgot-password'),
  resetPassword: (token, password) => POST('/api/v1/auth/reset-password'),
};

export const portfolioApi = {
  list: () => GET('/api/v1/portfolios'),
  get: (id) => GET(`/api/v1/portfolios/${id}`),
  create: (data) => POST('/api/v1/portfolios', data),
  update: (id, data) => PATCH(`/api/v1/portfolios/${id}`, data),
  delete: (id) => DELETE(`/api/v1/portfolios/${id}`),
};

export const analysisApi = {
  deep: (symbol, forceRefresh) => GET('/api/v1/analysis/deep'),
  quick: (symbol) => GET('/api/v1/analysis/quick'),
};

export const marketApi = {
  search: (query) => GET('/api/v1/market/search'),
  quote: (symbol) => GET('/api/v1/market/quote'),
  spyChart: () => GET('/api/v1/market/spy/history'),
  sectors: () => GET('/api/v1/market/sectors'),
};

export const billingApi = {
  getSubscription: () => GET('/api/v1/billing/subscription'),
  getTiers: () => GET('/api/v1/billing/tiers'),
  changeTier: (tierId) => POST('/api/v1/billing/subscribe'),
  getCredits: () => GET('/api/v1/billing/credits'),
  purchaseCredits: (amount) => POST('/api/v1/billing/credits/purchase'),
  getUsage: () => GET('/api/v1/billing/usage'),
  getInvoices: () => GET('/api/v1/billing/invoices'),
};
```

### 16.5 Authentication Flow

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Login     │────▶│   API       │────▶│   Backend   │
│   Form      │     │   POST      │     │   Auth      │
└─────────────┘     └─────────────┘     └─────────────┘
                           │
                           ▼
                    ┌─────────────┐
                    │   JWT       │
                    │   Token     │
                    └─────────────┘
                           │
          ┌────────────────┼────────────────┐
          ▼                ▼                ▼
   ┌─────────────┐  ┌─────────────┐  ┌─────────────┐
   │  Zustand    │  │  HttpOnly   │  │  LocalStorage│
   │  Store      │  │  Cookie     │  │  (optional) │
   └─────────────┘  └─────────────┘  └─────────────┘
```

**Password Reset Flow:**
1. User requests password reset via email
2. Backend generates secure token (6 hours expiry)
3. Email sent with reset link
4. User clicks link → `/reset-password?token=xxx`
5. Frontend validates token, user enters new password
6. Backend verifies token and updates password

### 16.6 Watchlist Feature

**Storage:** Local Storage (browser-based)
**Data Structure:**
```typescript
interface WatchlistItem {
  id: string;
  symbol: string;
  name: string;
  addedAt: string;
  alertPrice?: number;
  alertType?: 'above' | 'below';
}
```

**Features:**
- Add/remove stocks with search modal
- Set price alerts (above/below threshold)
- Real-time price updates via `marketApi.quote()`
- Persisted across sessions via localStorage
- Quick navigation to Analysis or Trading

### 16.7 Billing & Subscription

**Subscription Tiers:**
| Tier | Price | Credit Discount | Features |
|------|-------|-----------------|----------|
| Free | $0/mo | 0% | 100 credits/month, basic features |
| Starter | $9/mo | 10% | 500 credits/month, email support |
| Professional | $29/mo | 30% | 2000 credits/month, priority support |
| Enterprise | $99/mo | **Unlimited** | No credit limits, API access, custom integrations |

**Credit System:**
- Credits consumed per API action (analysis, market data, trading, etc.)
- Purchase packages: 10 ($9), 50 ($39), 200 ($129)
- Never expire, tracked in user account

**Unlimited Access Tiers:**
The following user types bypass all credit requirements:
- **Enterprise Tier**: Full platform access with no credit deductions
- **Super Admins**: System administrators with unrestricted access

Implementation: `UNLIMITED_TIERS = {"enterprise", "superadmin"}` in `credit_costs.py`

**Credit Costs by Action:**
| Action Category | Base Cost | Notes |
|-----------------|-----------|-------|
| Market Data | 1-5 credits | Quotes, indices, sector data |
| Analysis | 5-20 credits | Fundamental, technical, sentiment |
| Portfolio | 10-25 credits | Optimization, backtesting |
| Trading | 5-15 credits | Order execution, signals |
| AI Agents | 20-50 credits | Complex multi-step analysis |
| **AI Committee** | 25 credits | Multi-agent investment debate |
| **AI Professor** | 2 credits | Concept explanation (free if cached) |

**Tier Discount Example:**
- Action costs 10 credits base
- Free tier: 10 credits
- Starter tier: 9 credits (10% off)
- Professional: 7 credits (30% off)
- Enterprise: 0 credits (unlimited)

**Usage Tracking:**
- Real-time credit balance in API responses
- Credit consumption history
- Invoice generation for paid tiers

### 16.8 Trading Integration

**Alpaca Connection:**
```typescript
interface AlpacaStatus {
  connected: boolean;
  account: {
    equity: number;
    buying_power: number;
    cash: number;
    daytrading_buying_power: number;
  };
  lastSync: string;
}
```

**Order History:**
| Field | Type | Description |
|-------|------|-------------|
| id | string | Unique order ID |
| symbol | string | Stock ticker |
| side | 'buy' \| 'sell' | Order direction |
| quantity | number | Shares |
| price | number | Execution price |
| status | string | filled, pending, cancelled, rejected |
| timestamp | string | Order time |
| orderType | string | market, limit |

**Trading Modes:**
- **Paper Mode**: Simulated trading (default, safe)
- **Live Mode**: Real trading (requires broker setup)

### 16.9 Deployment

**Build Process:**
```bash
cd frontend
npm run build    # Creates static export in 'out/'
```

**Production Deployment:**
```bash
# Rsync to VPS
rsync -avz --delete out/ root@server:/var/www/html/

# Nginx serves static files
# API proxied to FastAPI backend on port 8000
```

**Nginx Configuration:**
```nginx
server {
    listen 443 ssl http2;
    server_name strategy-investor.com;
    
    root /var/www/html;
    index index.html;
    
    # Static frontend
    location / {
        try_files $uri $uri.html $uri/ /index.html;
    }
    
    # API proxy
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## 17. AI-Powered Features (v5.2.0)

### 17.1 AI Committee

The AI Committee is a multi-agent debate panel that evaluates investment decisions from multiple perspectives.

**Endpoint:** `POST /api/v1/analysis/committee`  
**Credit Cost:** 25 credits

**Request:**
```json
{
  "symbol": "AAPL",
  "action": "buy" | "sell" | "hold",
  "context": "Planning 5-year hold, concerned about AI competition"
}
```

**Response:**
```json
{
  "symbol": "AAPL",
  "action_evaluated": "buy",
  "recommendation": "MODERATE_BUY",
  "confidence": 0.72,
  "agent_opinions": {
    "fundamental_analyst": "Strong balance sheet, reasonable PE...",
    "technical_analyst": "RSI neutral, MACD showing bullish crossover...",
    "risk_manager": "Beta of 1.2, moderate volatility...",
    "sentiment_scout": "Positive news flow, strong brand sentiment..."
  },
  "debate": [...],
  "key_factors": ["Strong cash position", "Market leadership"],
  "risks": ["High valuation", "Regulatory scrutiny"],
  "credits_used": 25
}
```

**Frontend Integration:**
- Located in Analysis page under "AI Committee" tab
- Purple themed UI with gradient header
- Action selector (buy/sell/hold)
- Optional context input
- Displays individual analyst opinions, debate transcript, key factors, and risks

### 17.2 AI Professor

The AI Professor provides plain-language explanations of financial concepts with intelligent caching.

**Endpoint:** `POST /api/v1/analysis/explain`  
**Credit Cost:** 2 credits (FREE if cached)

**Request:**
```json
{
  "concept": "P/E Ratio",
  "context": "For evaluating tech stocks"
}
```

**Response:**
```json
{
  "concept": "P/E Ratio",
  "explanation": "The Price-to-Earnings ratio measures...",
  "simple_explanation": "It's like comparing the price of a pizza to how many slices you get.",
  "category": "valuation",
  "from_cache": false,
  "credits_used": 2
}
```

**Database Schema:**
```sql
CREATE TABLE ai_explanations (
    id SERIAL PRIMARY KEY,
    concept_key VARCHAR(100) UNIQUE NOT NULL,
    concept_name VARCHAR(200) NOT NULL,
    explanation TEXT NOT NULL,
    explanation_simple TEXT,
    category VARCHAR(50),
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    query_count INTEGER DEFAULT 1
);
```

**Frontend Integration:**
- Purple info buttons (ℹ️) next to financial concepts
- Modal popup with gradient header
- Shows both detailed and "ELI5" explanations
- Category badge
- Cache status indicator

**Integrated Locations:**
- Valuation Models (DCF, DDM, Comparable, Intrinsic Value)
- Financial Ratios (all ratio names)
- Technical Indicators (RSI, MACD, etc.)
- Support/Resistance Levels

### 17.3 Popular Concepts Endpoint

**Endpoint:** `GET /api/v1/analysis/concepts/popular?limit=20`  
**Credit Cost:** FREE

Returns most frequently queried concepts with explanations, useful for educational features.

---

## 18. Options Pricing & Strategies (v5.3)

### 18.1 Overview

Full options analysis suite with Black-Scholes pricing, Greeks computation, and multi-leg strategy building.

### 18.2 Features

- **Options Pricing Calculator**: Black-Scholes model for call/put theoretical pricing
- **Greeks Display**: Delta, Gamma, Theta, Vega, Rho — with plain-language explanations
- **Strategy Builder**: 8 pre-built strategy templates (Long Call, Long Put, Covered Call, Protective Put, Bull Call Spread, Bear Put Spread, Iron Condor, Straddle)
- **Strategy Analysis**: Max profit/loss, breakeven points, cost, risk/reward ratio
- **Educational Content**: Greeks explanation endpoint, strategy reference table

### 18.3 API Endpoints

| Method | Endpoint | Description | Credits |
|--------|----------|-------------|---------|
| POST | `/api/v1/options/price` | Black-Scholes pricing | 1 |
| POST | `/api/v1/options/implied-volatility` | IV calculation | 1 |
| POST | `/api/v1/options/strategy/build` | Build a strategy | 1 |
| POST | `/api/v1/options/strategy/analyze` | Analyze P&L | 1 |
| GET | `/api/v1/options/strategy/recommendations` | Recommended strategies | 0 |
| GET | `/api/v1/options/greeks/explain` | Educational content | 0 |
| GET | `/api/v1/options/strategies/list` | Available strategies | 0 |

### 18.4 Frontend

**Route:** `/options`  
**Component:** Two-column layout — Pricing Calculator + Strategy Builder  
**Auth:** Required  

---

## 19. Cryptocurrency Support (v5.3)

### 19.1 Overview

Cryptocurrency market overview, asset browsing, portfolio metrics, and on-chain data.

### 19.2 Features

- **Market Overview**: Total market cap, 24h volume, BTC/ETH dominance, top gainers/losers
- **Asset Browser**: Top 20 crypto assets with search and category filter
- **Categories**: DeFi, Layer 1, Layer 2, Meme, Stablecoin, etc.
- **On-Chain Metrics**: Network data per symbol
- **Portfolio Metrics**: Crypto portfolio valuation
- **Recommendations**: AI-powered crypto recommendations
- **Education**: Crypto educational content

### 19.3 API Endpoints

| Method | Endpoint | Description | Credits |
|--------|----------|-------------|---------|
| GET | `/api/v1/crypto/asset/{symbol}` | Asset detail | 0 |
| GET | `/api/v1/crypto/assets` | List assets | 0 |
| GET | `/api/v1/crypto/top` | Top assets | 0 |
| GET | `/api/v1/crypto/market-overview` | Market overview | 0 |
| POST | `/api/v1/crypto/portfolio/metrics` | Portfolio metrics | 1 |
| GET | `/api/v1/crypto/on-chain/{symbol}` | On-chain data | 1 |
| GET | `/api/v1/crypto/recommendations` | Recommendations | 1 |
| GET | `/api/v1/crypto/categories` | Categories list | 0 |
| GET | `/api/v1/crypto/networks` | Networks list | 0 |
| GET | `/api/v1/crypto/education` | Educational content | 0 |

### 19.4 Frontend

**Route:** `/crypto`  
**Component:** Market overview cards, asset table with filters, category selector  
**Auth:** Not required for browsing, required for portfolio/recommendations  

---

## 20. Tax-Loss Harvesting (v5.3)

### 20.1 Overview

Automated tax-loss harvesting analysis with wash sale rule tracking, IRS compliance, and year-end strategy planning.

### 20.2 Features

- **Harvesting Opportunities**: Identifies losing positions eligible for tax-loss harvesting
- **Wash Sale Tracking**: 30-day lookback/forward calendar with active window indicators
- **Tax Bracket Calculator**: Estimated savings at 0%, 15%, and 20% capital gains rates
- **Replacement Securities**: Suggests correlated alternatives to maintain market exposure
- **Year-End Strategy**: Comprehensive end-of-year tax planning
- **IRS Rules Reference**: Wash sale rule, $3,000 annual limit, capital gains rates, best practices

### 20.3 API Endpoints

| Method | Endpoint | Description | Credits |
|--------|----------|-------------|---------|
| POST | `/api/v1/tax-harvesting/opportunities` | Find opportunities | 2 |
| POST | `/api/v1/tax-harvesting/record-harvest` | Record a harvest | 0 |
| POST | `/api/v1/tax-harvesting/check-wash-sale` | Check wash sale | 0 |
| GET | `/api/v1/tax-harvesting/wash-sale-calendar` | Wash sale calendar | 0 |
| POST | `/api/v1/tax-harvesting/year-end-strategy` | Year-end plan | 2 |
| GET | `/api/v1/tax-harvesting/replacement-securities/{symbol}` | Alternatives | 1 |
| GET | `/api/v1/tax-harvesting/rules` | IRS rules reference | 0 |

### 20.4 Frontend

**Route:** `/tax`  
**Component:** Summary cards, bracket selector, opportunities list, wash sale calendar, rules reference  
**Auth:** Required  

---

## 21. Custom Strategy Creator & Community (v5.3)

### 21.1 Overview

Users can build custom investment strategies by selecting up to 4 KPIs from the database, setting thresholds, and optionally publishing them for the community.

### 21.2 Features

- **KPI Picker**: Searchable/filterable grid of all available KPIs (fundamental, technical, risk, sentiment, growth, valuation)
- **Strategy Builder**: 3-step wizard — Name & Describe → Select KPIs (max 4) → Review & Save
- **Conditions**: Operator (>, <, >=, <=, between, equals) + numeric threshold per KPI
- **Visibility Toggle**: Private or Published (community)
- **My Strategies**: Management view with edit, publish/unpublish, delete
- **Community Browse**: Filter by category, sort by popular/recent/alphabetical
- **Integration**: Custom strategies integrate with the existing Strategy-First Flow and alignment engine

### 21.3 Database Models

- `KPIDefinition` — all selectable metrics (35+ pre-seeded)
- `CustomStrategy` — user-created strategies
- `StrategyKPISelection` — links KPIs to strategies (max 4 per strategy)

### 21.4 API Endpoints

| Method | Endpoint | Description | Credits |
|--------|----------|-------------|---------|
| GET | `/api/v1/kpis` | List all KPIs (filterable) | 0 |
| GET | `/api/v1/kpis/{id}` | KPI detail | 0 |
| POST | `/api/v1/strategies/custom` | Create custom strategy | 5 |
| GET | `/api/v1/strategies/custom` | List user's strategies | 0 |
| GET | `/api/v1/strategies/custom/{id}` | Strategy detail | 0 |
| PATCH | `/api/v1/strategies/custom/{id}` | Update strategy | 0 |
| DELETE | `/api/v1/strategies/custom/{id}` | Delete strategy | 0 |
| POST | `/api/v1/strategies/custom/{id}/publish` | Toggle publish | 0 |
| GET | `/api/v1/strategies/community` | Browse community strategies | 0 |

### 21.5 Frontend

**Create Route:** `/strategies/create` — 3-step wizard + My Strategies management  
**Community Route:** `/strategies/community` — Browse grid with category filters and sort  
**Auth:** Required for create/manage, browsing is public  

---

## 22. Strategy Detail Pages & Book Recommendations (v5.3)

### 22.1 Overview

Each strategy (system and custom) has a dedicated detail page with KPI criteria, explanations, and up to 3 recommended books with Amazon affiliate links.

### 22.2 Features

- **Strategy Detail Page**: Full description, KPI criteria table, risk/horizon/category metadata
- **Book Recommendations**: Up to 3 books per strategy with title, author, cover, description, Amazon link
- **Affiliate Tracking**: Click tracking for analytics
- **Admin Management**: CRUD for book recommendations per strategy

### 22.3 Database Models

- `StrategyBookRecommendation` — book links per strategy with display order and click count

### 22.4 API Endpoints

| Method | Endpoint | Description | Credits |
|--------|----------|-------------|---------|
| GET | `/api/v1/strategies/{id}/books` | Get book recommendations | 0 |
| POST | `/api/v1/strategies/{id}/books/{bookId}/click` | Track affiliate click | 0 |
| POST | `/api/v1/admin/strategies/{id}/books` | Add book (admin) | 0 |
| PATCH | `/api/v1/admin/strategies/{id}/books/{bookId}` | Update book (admin) | 0 |
| DELETE | `/api/v1/admin/strategies/{id}/books/{bookId}` | Remove book (admin) | 0 |

### 22.5 Frontend

**Route:** `/strategies/[slug]` — Dynamic detail page with StrategyDetailClient component  
**Auth:** Not required for viewing  

---

## Future Roadmap

### Phase 4: Q2 2026
- [x] Celery task queue for background jobs
- [x] WebSocket real-time updates
- [x] Mobile-responsive redesign

### Phase 5: Q3 2026
- [x] Options strategies integration (§18)
- [x] Crypto asset support (§19)
- [ ] Social trading features

### Phase 6: Q4 2026 — see REQUIREMENTS_v6.0.md
- [x] API rate limiting and throttling
- [x] Custom Strategy Creator (§21, v6.0 §1)
- [x] Strategy Detail Pages & Affiliate Links (§22, v6.0 §2)
- [x] Broker Integration via SnapTrade (v6.0 §3)
- [x] Multi-Provider DB Architecture (v6.0 §4)
- [ ] Enhanced Tooltips & AI Professor Expansion (v6.0 §5)
- [ ] Portfolio Creation Fix + Export (v6.0 §6)
- [ ] Admin Panels (v6.0 §7)
- [ ] Jurisdiction, Currency & Language (v6.0 §8) — scaffolded
- [ ] Advanced Analytics MetaTrader-like (v6.0 §9) — partially complete
- [ ] Stock News & AI Signal Discovery (v6.0 §10) — complete
- [ ] UX/Navigation Overhaul (v6.0 §11)
- [ ] LLM Provider Overhaul Gemini Primary (v6.0 §12) — scaffolded
- [ ] Multi-tenant architecture
- [ ] White-label capabilities

### Phase 7: 2027
- [ ] Regulatory compliance (SEC, FINRA)
- [x] Automated tax-loss harvesting (§20)
- [x] Direct brokerage integration

---

**Document Version:** 5.3.0  
**Created:** January 27, 2026  
**Last Updated:** February 8, 2026  
**Maintainer:** AI Robo-Advisor Team
