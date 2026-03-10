<!-- Part of Requirements Specification v5.3.0 -->
<!-- See [Index](README.md) for full table of contents -->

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

All stock universes are validated against data providers:

| Provider | Validation Check |
|----------|------------------|
| **FMP** | Fundamental data available |
| **Polygon** | Ticker exists, company info available |
| **Tiingo** | EOD price data available |
| **Yahoo Finance** | Historical price data available |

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
        "polygon": true,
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

### 3.8.6 Trading Integration

**Location**: `src/services/broker_adapter.py`, `src/api/routes/broker.py`

Enables real trade execution via SnapTrade multi-broker integration:

**Features**:
- SnapTrade OAuth flow for connecting 15+ brokerages
- Paper trading mode for risk-free testing ($100K virtual balance)
- Account balance display (buying power, portfolio value, cash)
- Order preview with share calculations
- Market order execution via SnapTrade checked orders

**Configuration**:
```bash
SNAPTRADE_CLIENT_ID=your_client_id
SNAPTRADE_CONSUMER_KEY=your_consumer_key
BROKER_PRIORITY=snaptrade,paper
```

**Safety Features**:
- Backtest strongly recommended before trading
- Skip backtest requires explicit acknowledgment
- Clear paper vs live mode indicators
- Order confirmation modal with impact preview

---

### 3.9 Infrastructure Improvements (v4.2)

Version 4.2 focuses on production hardening, code quality, and developer experience.

#### 3.9.1 Integration Monitor Agent

**Location**: `src/agents/integration_monitor.py`

New agent that monitors external integrations and package versions:

**Features**:
- PyPI version checking for all dependencies
- API health checks (Anthropic, yfinance, Stripe, Polygon, Tiingo)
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
| snaptrade-python-sdk | Medium | SDK version changes |

#### 3.9.2 Pydantic API Schemas

**Location**: `src/api/schemas/` (split into domain-specific modules)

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
    ALPACA_TIMEOUT: int = 30  # Legacy, unused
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
