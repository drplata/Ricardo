<!-- Part of Requirements Specification v5.3.0 -->
<!-- See [Index](README.md) for full table of contents -->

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

