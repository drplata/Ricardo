<!-- Part of Requirements Specification v7.2.1 -->
<!-- See [Index](README.md) for full table of contents -->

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
| **Primary LLM** | Google Gemini | AI analysis and reasoning | ✅ |
| **Secondary LLM** | Anthropic Claude | Failover LLM | ✅ |
| **Tertiary LLM** | xAI Grok | Failover LLM | ✅ |
| **Primary Data** | Financial Modeling Prep (FMP) | Real-time quotes, DCF valuations (300 req/min) | ✅ |
| **Secondary Data** | Polygon.io | Ticker details, OHLCV, snapshots | ✅ |
| **Tertiary Data** | Tiingo | EOD prices, fundamentals | ✅ |
| **Fallback Data** | yfinance | Yahoo Finance data (free, rate-limited) | ⚠️ |
| **Computation** | NumPy, Pandas, Numba | High-performance numerical computing | ✅ |
| **Optimization** | CVXPY, PyPortfolioOpt | Convex optimization for portfolios | ✅ |
| **Backend API** | FastAPI | RESTful API server | ✅ |
| **Frontend (Prod)** | Next.js 15 + React | Production UI at strategy-investor.com | ✅ |
| **Database** | PostgreSQL 16 | Production database on VPS | ✅ |
| **Caching** | Redis | API response caching | ✅ |
| **Task Queue** | Celery | Background job processing | ✅ |
| **Export** | ReportLab, OpenPyXL | PDF/Excel generation | ✅ |
| **Deployment** | Hostinger VPS | Ubuntu 24.04 LTS + Nginx + SSL | ✅ |

### 2.2 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        NEXT.JS FRONTEND (PWA)                           │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐   │
│  │  Dashboard  │  │  Portfolio  │  │  Analysis   │  │  Settings   │   │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘   │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │ FastAPI REST API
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
                    │ • FMP (primary)     │
                    │ • Polygon.io        │
                    │ • Tiingo            │
                    │ • yfinance          │
                    │ • DuckDuckGo Search │
                    │ • News APIs         │
                    │ • SnapTrade (broker)│
                    └─────────────────────┘
```

---
