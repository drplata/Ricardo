# Models Zone — CLAUDE.md

> **23 files · ~128K tokens** — Financial/quantitative models (NOT database models).

## Purpose

Pure computation: valuation models, risk models, ML pipelines, backtesting, Monte Carlo simulation. These are called by services, never directly by routes.

## Model Inventory

| File | Model | Description |
|------|-------|-------------|
| `dcf_model.py` | DCF | Discounted Cash Flow (multi-stage, WACC-based) |
| `ddm_model.py` | DDM | Dividend Discount Model (Gordon Growth, multi-stage) |
| `comparable_analysis.py` | Comps | Peer comparison via multiples (P/E, EV/EBITDA, etc.) |
| `residual_income.py` | RIM | Residual Income Model |
| `bond_valuation.py` | Bonds | Fixed-income pricing |
| `crypto_valuation.py` | Crypto | Crypto-specific valuation heuristics |
| `commodity_valuation.py` | Commodities | Commodity valuation models |
| `etf_valuation.py` | ETFs | ETF analysis (holdings, overlap) |
| `forex_valuation.py` | Forex | Currency pair analysis |
| `monte_carlo.py` | Monte Carlo | GBM simulation, VaR, scenario analysis |
| `backtesting.py` | Backtesting | Historical strategy performance |
| `factor_models.py` | Fama-French | Multi-factor risk decomposition |
| `advanced_risk.py` | Risk | CVaR, drawdown, Sharpe, Sortino |
| `black_litterman.py` | B-L | Black-Litterman portfolio optimization |
| `ml_pipeline.py` | ML | Gradient boosting, feature engineering |
| `regime_detection.py` | HMM | Hidden Markov Model for market regimes |
| `rl_portfolio.py` | RL | Reinforcement learning portfolio agent |
| `state_builder.py` | RL State | Feature extraction for RL |
| `reward_functions.py` | RL Rewards | Risk-adjusted reward functions |
| `valuation.py` | Hub | Unified valuation entry point |
| `valuation_registry.py` | Registry | Asset-class → model mapping |
| `model_bridge.py` | Bridge | Adapter between old/new model interfaces |

## Patterns

```python
# Models are pure functions or classes — no DB, no HTTP, no side effects
from decimal import Decimal

def calculate_dcf(
    free_cash_flows: list[Decimal],
    discount_rate: Decimal,
    terminal_growth: Decimal,
    periods: int,
) -> Decimal: ...
```

## Rules

- **Use `Decimal` for all financial arithmetic** — never bare `float` for money.
- **Guard against division by zero** — all denominators must be checked.
- **No database imports** — models are pure computation.
- **No HTTP/API calls** — data must be passed in, not fetched inside models.
- **Rounding**: Use `quantize()` with explicit rounding mode, not `round()`.
