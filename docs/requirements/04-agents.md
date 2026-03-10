<!-- Part of Requirements Specification v5.3.0 -->
<!-- See [Index](README.md) for full table of contents -->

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

