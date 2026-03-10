<!-- Part of Requirements Specification v5.3.0 -->
<!-- See [Index](README.md) for full table of contents -->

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
| WACC | Per-company CAPM + synthetic debt rating (live Rf from ^TNX) | Computed; user-overridable |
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
