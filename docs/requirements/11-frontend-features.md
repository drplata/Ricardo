<!-- Part of Requirements Specification v7.2.1 -->
<!-- See [Index](README.md) for full table of contents -->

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
DB_POOL_SIZE=10
DB_MAX_OVERFLOW=20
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
| Framework | Next.js 15.5.12 (App Router) | React server components, routing |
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
| Trading | `/trading` | Order form, broker status, order history | ✅ |
| Strategies | `/strategies` | Strategy explorer, backtesting | ✅ |
| Billing | `/billing` | Subscriptions, credits, invoices | ✅ |
| Watchlist | `/watchlist` | Price alerts, local storage | ✅ |
| Forgot Password | `/forgot-password` | Password reset request | ✅ |
| Reset Password | `/reset-password` | Token-based password reset | ✅ |
| Admin | `/admin` | User management, billing admin | ✅ |
| Risk Assessment | `/risk-assessment` | 5-question wizard, score 5-21, allocation | ✅ |
| Stress Testing | `/stress-testing` | Portfolio stress scenarios | ✅ |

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
  search: (query) => GET('/api/v1/search'),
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

**Subscription Tiers (updated Feb 25, 2026 — Enterprise removed):**
| Tier | Price | Credit Discount | Portfolios | Features |
|------|-------|-----------------|------------|----------|
| Free | $0/mo | 0% | 3 | 100 credits/month, basic features |
| Starter | $9/mo | 10% | 10 | 500 credits/month, email support |
| Professional | $29/mo | 30% | Unlimited | 2000 credits/month, priority support, API access |

**Credit System:**
- Credits consumed per API action (analysis, market data, trading, etc.)
- Purchase packages: 10 ($9), 50 ($39), 200 ($129)
- Never expire, tracked in user account

**Unlimited Access Tiers:**
The following user types bypass all credit requirements:
- **Professional Tier**: Full platform access with no credit deductions
- **Super Admins**: System administrators with unrestricted access

Implementation: `UNLIMITED_TIERS = {"professional", "super_admin"}` in `credit_costs.py`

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
- Professional: 0 credits (unlimited)

**Usage Tracking:**
- Real-time credit balance in API responses
- Credit consumption history
- Invoice generation for paid tiers

### 16.8 Trading Integration

**Broker Connection (SnapTrade):**
```typescript
interface BrokerStatus {
  connected: boolean;
  provider: 'snaptrade' | 'paper';
  account: {
    equity: number;
    buying_power: number;
    cash: number;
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
