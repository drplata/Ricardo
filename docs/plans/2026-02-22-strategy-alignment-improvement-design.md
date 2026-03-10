# Strategy Alignment Improvement Design

> **Date**: 2026-02-22
> **Status**: Approved
> **Goal**: Make 57 flat-score-50 strategies produce meaningful, differentiated alignment scores

## Problem

57 of 87 strategies have text-based screening criteria that `_get_metric_value()` cannot resolve to numbers. All get a flat score of 50 with identical stock rankings, making 66% of strategies indistinguishable.

## Solution: Two-Part Approach

### Part 1: Computed Derived Metrics

Add 15 new metrics computed from price history + existing fundamentals. One additional API call per stock (daily price history, cacheable) computes all 15 at once.

| Metric | Computation | Strategies Served |
|--------|-------------|-------------------|
| `momentum_12m` | 12-month total return | Dual Momentum, Cross-Asset Momentum |
| `momentum_6m` | 6-month total return | Momentum strategies |
| `momentum_1m` | 1-month total return | Short-term momentum |
| `return_12m_excl_1m` | 12mo return - 1mo return | Jegadeesh-Titman |
| `volatility_annual` | Annualized std dev of daily returns | Min Vol, Vol Targeting |
| `volatility_20d` | 20-day realized vol | Managed Vol |
| `above_200dma` | 1 if price > 200-day MA | Trend Following |
| `above_50dma` | 1 if price > 50-day MA | Trend Following |
| `trend_strength` | 50dma / 200dma ratio | Trend Following |
| `pct_from_52w_high` | (price - 52w high) / 52w high | 52-Week High |
| `rsi_14d` | 14-day RSI | Mean Reversion |
| `max_drawdown_1y` | Max drawdown over 12 months | Risk strategies |
| `sharpe_1y` | 1-year Sharpe ratio | Quality strategies |
| `dividend_growth_rate` | YoY dividend per share growth | Dividend Growth |
| `earnings_surprise_pct` | Latest EPS surprise % | Earnings Momentum, PEAD |

Implementation: `_compute_derived_metrics(ticker, info)` in `strategy_alignment.py`.

### Part 2: Criteria Rewrites

Rewrite `screening_criteria` for ~47 strategies from text-based to evaluable `{min/max}` thresholds.

**Group A (33 strategies)**: Fully translatable to computed metrics.
**Group B (14 strategies)**: Allocation-model strategies — simplified criteria on ETF universes.
**Group C (6 strategies)**: Derivatives — keep neutral score 50 with explanation.
**Group D (5 strategies)**: Event-driven — keep neutral score 50 with explanation.

### Universe Specialization (Already Complete)

6 dedicated universe files created: `dividend_aristocrats`, `etf_asset_classes`, `reit_sector`, `sector_etfs`, `dow30`, `treasury_etfs`.

## Files Changed

| File | Change |
|------|--------|
| `src/services/strategy_alignment.py` | Add `_compute_derived_metrics()`, update metric_map |
| `data/strategies_seed.py` | Rewrite screening_criteria for ~47 strategies |
| `scripts/seed_strategies.py` | Re-seed to apply new criteria |

No database migration needed (screening_criteria is JSONB, criteria_available/criteria_total already in response).

## Expected Impact

| Metric | Before | After |
|--------|--------|-------|
| Strategies with real scores | 9 (10%) | ~56 (65%) |
| Flat score 50 strategies | 57 (66%) | ~11 (13%) |
