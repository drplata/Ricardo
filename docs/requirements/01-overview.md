<!-- Part of Requirements Specification v7.2.1 -->
<!-- See [Index](README.md) for full table of contents -->

# 🚀 Multi-Agent AI Robo-Advisor: Technical Requirements Specification

**Version:** 7.2.1
**Status:** Production Live ✅
**Last Updated:** February 26, 2026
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
| **AI Sentiment Analysis** | ✅ Working | Multi-provider news analysis (Gemini primary) |
| **Agent System** | ✅ Complete | 11 agents (exceeds 6 required) |
| **Valuation Models** | ✅ Complete | 10 models (exceeds 6 required) |
| **Risk Metrics** | ✅ Complete | VaR (Historical + Parametric + Monte Carlo), CVaR, Sharpe, Sortino, Treynor, Calmar, R², Avg Drawdown, Recovery Time, Beta |
| **Technical Analysis** | ✅ Working | 14 indicators, FMP → Polygon → Tiingo failover |
| **Fundamental Analysis** | ✅ Working | 4-provider failover chain, circuit breakers |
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
| **Broker Integration** | ✅ Complete | SnapTrade + Paper Trading (Phase 3 §3, Alpaca removed v7.0.1) |
| **Live Broker Trading** | ✅ Complete | SnapTrade checked order flow, OAuth, batch orders, options, crypto, fractional (v7.0 §14) |
| **Unified Portfolio View** | ✅ Complete | Multi-asset positions (stocks/options/crypto/untracked) from broker sync (v7.0 §14) |
| **Rebalancing Agent** | ✅ Complete | Autonomous drift detection, 3 modes, event triggers, kill switch (v7.0 §14) |
| **Advanced Analytics** | ✅ Complete | 14 indicators, S/R, chart state save (Phase 3 §9) |
| **AI News Signals** | ✅ Complete | Signal gen, sentiment compare, alerts (Phase 3 §10) |
| **Options Pricing & Strategies** | ✅ Complete | Black-Scholes, Greeks, 8 strategy types (§18) |
| **Cryptocurrency Support** | ✅ Complete | Market overview, top assets, categories, on-chain (§19) |
| **Tax-Loss Harvesting** | ✅ Complete | Opportunities, wash sale tracking, IRS rules (§20) |
| **Custom Strategy Creator** | ✅ Complete | KPI picker, max 4 KPIs, create/edit/delete (§21) |
| **Community Strategies** | ✅ Complete | Publish/browse community strategies (§21) |
| **Strategy Detail Pages** | ✅ Complete | Book recommendations, affiliate tracking (§22) |
| **WhatsApp Signal Distribution** | ✅ Backend ready | Distribution lists, member management, signal send audit trail |
| **Admin Cost Dashboard** | ✅ Backend ready | API cost tracking across all providers, admin spend analysis |
| **Cmd+K Command Palette** | ✅ Complete | Global search across tickers, strategies, and pages |
| **Risk Assessment Questionnaire** | ✅ Complete | 5-question wizard, scoring 5-21, allocation recommendations |
| **Macro Dashboard (FRED)** | ✅ Working | Federal Reserve economic indicators, recession scoring |

### Current Data Provider Status (Feb 26, 2026)
- **Financial Modeling Prep (FMP)**: ✅ Active (primary) — 300 req/min (upgraded plan)
- **Polygon.io**: ✅ Active (secondary) — ticker overview, company info, market cap
- **Tiingo**: ✅ Active (tertiary) — EOD prices, P/E, P/B, PEG, market cap
- **yfinance**: ✅ Active (fallback) — last resort when all others fail
- **Failover**: FMP → Polygon → Tiingo → yfinance (circuit-breaker managed)
- **Quote Coverage**: ✅ Stocks, ❌ ETFs (using index proxies)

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
     - 3.8.6 [Trading Integration](#386-trading-integration)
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
