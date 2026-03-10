# Strategy Investor - AI-Powered Investment Platform

## Overview

Strategy Investor is an advanced AI-powered investment analysis platform that helps investors make informed decisions through comprehensive fundamental, technical, and sentiment analysis. The platform combines multiple data sources and AI agents to provide institutional-grade analysis accessible to individual investors.

## 🌐 Live Platform

- **Production:** <https://strategy-investor.com>
- **API:** <https://api.strategy-investor.com>
- **API Docs:** <https://api.strategy-investor.com/api/docs>

**Status:** ✅ Live with real-time market data (Updated: Mar 3, 2026)

## Key Features

### Multi-Agent AI Analysis
- **Fundamental Analyst**: DCF, DDM, Comparable Analysis, Residual Income models
- **Technical Analyst**: Trend detection, momentum indicators, support/resistance
- **Sentiment Scout**: Real-time news sentiment analysis
- **Strategy Matcher**: Aligns stocks with investment strategies (Growth, Value, Dividend, etc.)

### Real-Time Market Data
- Live quotes via Financial Modeling Prep (FMP) API
- Major indices tracking (S&P 500, NASDAQ, Dow Jones, Russell 2000, VIX)
- ETF support via index proxies
- Market overview dashboard

### Advanced Valuation
- Multiple valuation models with confidence scoring
- FMP institutional DCF valuations
- Composite intrinsic value calculation
- Automated verdict generation (BUY/SELL/HOLD)

### Advanced Analytics (TradingView-inspired)
- Interactive OHLCV charting with multiple timeframes (1min → monthly)
- 6 chart types: Candlestick, Heikin-Ashi, Line, Area, OHLC Bar, Baseline
- 15 technical indicators: SMA, EMA, Bollinger, RSI, MACD, Stochastic, ATR, ADX, OBV, VWAP, CCI, Williams %R, ROC, MFI, Ichimoku
- 7 drawing tools: Trendline, Horizontal, Ray, Fibonacci, Rectangle, Text, Crosshair
- 11 candlestick pattern detections (doji, hammer, engulfing, etc.)
- Support/resistance auto-detection (pivot cluster, volume profile, fractal)
- Volume histogram integrated below price chart
- Top 5 stock quick-selector (AAPL, MSFT, NVDA, AMZN, GOOGL)

### Market Movers Dashboard
- Daily top gainers, losers, and most active stocks
- Sector performance with visual performance bars
- Sortable tables with click-to-analyze navigation
- 60-second auto-refresh matching backend cache TTL

### Stock Comparison Tool
- Side-by-side comparison of 2-5 stocks
- Company profiles with sector, industry, market cap, and beta
- Key financial metrics table (P/E, P/B, ROE, D/E, dividend yield, EV/EBITDA)
- Normalized price overlay chart (base=100) for direct % move comparison
- Radar chart comparing metrics across stocks
- Configurable time periods (1M, 3M, 6M, 1Y, 2Y, 5Y)

### Sector Heatmap
- TreeMap visualization of sector performance with market-cap-weighted sizing
- HSL color gradient: red (-5%) → yellow (0%) → green (+5%)
- Three index views: S&P 500, NASDAQ 100, Dow Jones
- Click sector badges for drill-down stock table, click stocks for analysis
- Advancing/declining counts and total market cap stats

### Financial Calendars
- Earnings calendar with EPS beat/miss indicators and revenue tracking
- Dividend calendar with ex-date, record, payment, and declaration dates
- IPO calendar with price range, exchange, and share count
- Economic events with impact badges and actual vs consensus comparison
- Date range picker for custom time windows

### Enhanced Alerts System
- 12 alert types across 3 categories: Price (above/below/% change), News (keyword match), and Technical Indicators
- RSI overbought/oversold, MACD crossover, SMA cross above/below, Bollinger Band upper/lower breach
- Configurable indicator parameters (period, SMA short/long, BB window/std)
- Delivery options: in-app, email, or both
- Acknowledge/dismiss workflow with re-arm capability

### Adaptive Robo-Advisor
- Market regime detection (HMM + rule-based) with 7 regime types and confidence scoring
- Dynamic strategy selection matched to detected regime and user risk profile
- RL-based portfolio optimization (PPO with A2C/DDPG ensemble fallback)
- Configurable reward functions: Sharpe, Sortino, max drawdown penalty, transaction costs, ESG bonus
- One-click rebalance with trade plan preview
- Regime history timeline showing transitions and strategy changes
- User preference editor (risk tolerance, rebalance frequency, max drawdown tolerance)
- Performance tracking vs benchmark (SPY, equal-weight)

### Broker Integration
- Multi-broker adapter pattern: SnapTrade, Paper Trading
- Paper trading engine with virtual $100K balance
- Order placement, positions tracking, account overview

### User Features
- Secure authentication with 2FA support (TOTP)
- Portfolio tracking and optimization
- Customizable watchlists
- Strategy exploration and backtesting (graceful session-expired handling)
- AI-powered news sentiment and signal discovery
- Credit-based API access

## Technology Stack

### Backend
- **Language:** Python 3.11+
- **Framework:** FastAPI 0.128.3 (REST API)
- **Database:** PostgreSQL 16 (production & local dev via Docker)
- **AI/LLM:** Google Gemini 2.0 Flash (primary), Anthropic Claude (secondary), xAI Grok (tertiary)
- **Market Data Sources:**
  - Financial Modeling Prep (FMP) — Primary (300 req/min)
  - Polygon.io — Secondary (ticker overview, snapshots, fundamentals)
  - Tiingo — Tertiary (EOD prices, daily fundamentals, statements)
  - yfinance — Last-resort fallback
  - DuckDuckGo Search — News sentiment
- **Macro Data Sources:**
  - FRED (Federal Reserve Economic Data) — Primary for US macro (interest rates, inflation, employment, VIX)
  - DBnomics — 61+ providers (ECB, BOE, Eurostat, IMF, OECD) for international macro + FRED fallback

### Frontend
- **Framework:** Next.js 15.5.12 (React 18, App Router)
- **Styling:** Tailwind CSS 3.4 + custom component library
- **Charts:** Custom canvas-based charts + Recharts
- **State:** Zustand (auth), TanStack React Query v5 (server state), Axios

### Infrastructure
- **Hosting:** Hostinger VPS (Ubuntu 24.04 LTS)
- **Reverse Proxy:** Nginx with SSL (Certbot auto-renewal)
- **Caching:** Redis 7 — sessions, API response caching, rate-limit state
- **CI/CD:** GitHub Actions pipeline (lint → test → security → build → deploy)
- **Monitoring:** Sentry (error tracking), structured JSON logging

### Key Libraries
- `fastapi` / `uvicorn` — REST API + ASGI server
- `sqlalchemy` 2.0 / `alembic` — ORM + migrations
- `pandas` / `numpy` / `scikit-learn` — Data analysis & ML
- `anthropic` / `httpx` — LLM integration (Claude + Gemini REST)
- `stripe` — Billing & subscriptions
- `snaptrade-python-sdk` — Live broker integration (SnapTrade)
- `redis` — Production caching layer
- `stable-baselines3` / `gymnasium` — RL-based portfolio optimization (PPO, A2C, DDPG)
- `dbnomics` — International macro data (61+ providers via DBnomics open API)

## Installation & Setup

### Local Development

1. **Clone the repository:**
   ```bash
   git clone https://github.com/yourusername/robo-advisor.git
   cd robo-advisor
   ```

2. **Create virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables:**
   ```bash
   cp .env.example .env
   # Edit .env with your API keys:
   # - DATABASE_URL (PostgreSQL connection string)
   # - FMP_API_KEY (from financialmodelingprep.com)
   # - ANTHROPIC_API_KEY (for Claude AI)
   # - SECRET_KEY (for JWT tokens)
   ```

5. **Initialize database:**
   ```bash
   python scripts/setup_db.py
   python scripts/seed_strategies.py
   python scripts/seed_provider_mappings.py
   python scripts/seed_kpis.py
   python scripts/seed_platform_config.py
   python scripts/seed_book_recommendations.py
   python scripts/seed_app_defaults.py
   ```

6. **Run the application:**

   **FastAPI (Backend):**
   ```bash
   uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000
   ```

   **Next.js (Frontend):**
   ```bash
   cd frontend && npm install && npm run dev
   ```

7. **Access the application:**
   - API: <http://localhost:8000>
   - API Docs: <http://localhost:8000/api/docs>
   - Frontend: <http://localhost:3000>

### Production Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for complete production deployment guide.

### Documentation

| Document | Description |
|----------|-------------|
| [Architecture](docs/architecture.md) | System design, agent pipelines, data flow |
| [API Reference](docs/api_reference.md) | REST endpoint documentation |
| [API Consumer Guide](docs/api_consumer_guide.md) | Integration guide for frontend/clients |
| [Data Dictionary](docs/data_dictionary.md) | Database schema and field definitions |
| [User Guide](docs/user_guide.md) | End-user feature documentation |
| [Contributing](CONTRIBUTING.md) | Development setup, coding standards, PR process |
| [Deployment](DEPLOYMENT.md) | Production deployment and operations |
| [Production Status](docs/PRODUCTION_STATUS.md) | Current deployment status and metrics |

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src --cov-report=html

# Run specific test file
pytest tests/test_fundamental_analyst.py
```

## API Usage

### Authentication

```python
import requests

# Login
response = requests.post(
    "https://api.strategy-investor.com/api/v1/auth/login",
    json={"email": "user@example.com", "password": "password"}
)
token = response.json()["access_token"]

# Use token in subsequent requests
headers = {"Authorization": f"Bearer {token}"}
```

### Get Market Quote

```python
# Get real-time quote
response = requests.get(
    "https://api.strategy-investor.com/api/v1/market/quote/AAPL",
    headers=headers
)
quote = response.json()
# Returns: {"symbol": "AAPL", "price": 268.75, "change": -1.21, ...}
```

### Deep Stock Analysis

```python
# Run comprehensive analysis
response = requests.post(
    "https://api.strategy-investor.com/api/v1/analysis/deep",
    headers=headers,
    json={"symbol": "AAPL", "use_cache": True}
)
analysis = response.json()
# Returns: fundamental, technical, sentiment analysis + AI verdict
```

### Market Overview

```python
# Get all major indices
response = requests.get(
    "https://api.strategy-investor.com/api/v1/market/overview",
    headers=headers
)
overview = response.json()
# Returns: SPY, QQQ, DIA, IWM, VIX + sector performance
```

## Project Structure

```
robo-advisor/
├── frontend/             # Next.js 15.5 production frontend
│   └── src/             # React components, pages, lib, types
├── src/                  # Core backend code
│   ├── agents/          # AI analyst agents (fundamental, technical, director)
│   ├── api/             # FastAPI routes & middleware
│   ├── auth/            # Authentication, RBAC, TOTP
│   ├── config/          # App configuration & settings
│   ├── core/            # Cache, Redis pool, Sentry, metrics
│   ├── database/        # SQLAlchemy models & connection
│   ├── models/          # Domain models (valuation, backtesting)
│   ├── services/        # Business logic services
│   ├── tasks/           # Celery background jobs
│   ├── tools/           # Data fetchers & alternative data
│   └── utils/           # Resilience, cache, logging utilities
├── scripts/             # Seed data, DB setup, deployment scripts
├── tests/               # Unit & integration tests
├── docs/                # Architecture & API documentation
├── migrations/          # Alembic database migrations
├── deploy/              # Nginx, systemd, deploy scripts
├── data/                # Seed data, universe definitions
├── mcp_servers/         # MCP protocol servers
└── archive/             # Legacy code (gitignored, preserved locally)
```

## Current Status & Known Issues

✅ **Working:**
- Real-time market quotes (SPY, QQQ, AAPL, etc.)
- Market overview dashboard with major indices
- User authentication with 2FA
- AI sentiment analysis & news signals
- Deep analysis endpoint (fundamental + technical + AI verdict)
- Advanced Analytics charting with 14 indicators
- Strategy Explorer with 87 strategies (~0.13s recommendations)
- Portfolio management with holdings tracking
- Broker integration & paper trading
- Portfolio creation from Strategy Explorer
- Adaptive Robo-Advisor with regime detection and RL optimization
- Macro data pipeline (FRED + DBnomics) with international indicators
- Dynamic risk-free rate, WACC, and VIX-scaled Monte Carlo

⚠️ **Limited:**
- Sector performance (FMP tier limitation — workaround via sector ETFs planned)

## Quality & Testing

- **Backend Tests:** 9,900+ passing — **81% line coverage**
- **Frontend Tests:** 2,877 passing (85+ suites) — **84% line coverage**
- **E2E Tests:** 98 passing (Playwright)
- **Audit Score:** ~128 / 150 (A−) — up from 115.5 (B−) after 9-batch hardening
- **CI/CD:** GitHub Actions (lint → test → security → build → deploy) with SHA-pinned actions

### Recent Remediation (R1–R6, Feb 13–14, 2026)

| # | Improvement | Impact |
|---|-------------|--------|
| R1 | N+1 query elimination | Shared query helpers in 5 route files |
| R2 | Lazy-loaded Recharts | ~40% reduction in JS bundle for chart pages |
| R3 | Client-island SSR conversion | 12 pages converted to server components |
| R4 | Unified pagination | `PaginationParams` dependency across 7 routes |
| R5 | Resilience facade & docs overhaul | CHANGELOG, CONTRIBUTING, LICENSE, data dictionary |
| R6 | Response model schemas | `response_model=` on 88 endpoints (44% coverage) |

### A+ Hardening (Feb 15-16, 2026)

9-batch quality improvement covering CI/CD, error handling, performance, type safety, and code quality, plus comprehensive test coverage push:

| Metric | Before | After |
|--------|--------|-------|
| Backend tests | 6,110 | 6,347 (81% coverage) |
| Frontend tests | 671 (54% lines) | 2,334 (84% lines) |
| Ruff errors | 175+ | 0 |
| TS errors | 2 | 0 |
| C901 complexity exemptions | 13 | 0 |
| Route error boundaries | 0 | 11 |

### TypeScript Typing Overhaul (Feb 15, 2026)

| Metric | Value |
|--------|-------|
| Typed interfaces | 130+ in `frontend/src/types/api.ts` |
| API return types | 148 functions with explicit types |
| `any` in production | **0** (test files excluded) |
| Files changed | 40 (+2,501 / −671 lines) |

See [docs/PRODUCTION_STATUS.md](docs/PRODUCTION_STATUS.md) for detailed status.
