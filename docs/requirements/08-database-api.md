<!-- Part of Requirements Specification v5.3.0 -->
<!-- See [Index](README.md) for full table of contents -->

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
| Financial Modeling Prep (FMP) | Primary market data | 300/min | Polygon → Tiingo → yfinance |
| Polygon.io | Ticker overview, snapshots | Varies by plan | Tiingo → yfinance |
| Tiingo | EOD prices, daily fundamentals | Varies by plan | yfinance |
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
- [x] DDM handles zero dividends
- [x] Comparable Analysis finds valid peers
- [x] Monte Carlo produces reasonable distribution

#### Integration Tests
- [x] Full analysis workflow completes
- [x] Database transactions are atomic
- [x] Cache invalidation works correctly
- [x] WebSocket streams updates

---

