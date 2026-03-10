# ADR-008: Keep Python Over Julia for Financial Calculations

**Date:** 2026-01  
**Status:** Accepted  
**Deciders:** Ricardo García Gallego

## Context

The robo-advisor performs portfolio optimization, Monte Carlo simulation, factor model regression, and valuation calculations. Julia offers superior raw numeric performance for tight loops and custom algorithms. The question was whether to migrate compute-intensive code to Julia (via PyJulia bridge) or stay with Python.

## Decision

**Keep Python** as the sole backend language. Use Numba JIT compilation if any hot-path needs acceleration in the future.

### Rationale

1. **I/O-bound, not CPU-bound:** 90%+ of latency is API calls (FMP, Polygon, Tiingo, AI providers, database). Numeric code is ≤5% of wall-clock time.
2. **Small problem sizes:** Portfolios have <100 assets. Matrix operations are O(n²) with n<100 — already instantaneous in NumPy/SciPy (C/Fortran backend).
3. **Pre-built algorithms:** We use scipy.optimize, sklearn, numpy.random — rewriting these in Julia adds zero value.
4. **Migration cost:** 2–4 weeks of rewrites, PyJulia interop risk, Docker multi-runtime complexity, team ramp-up time.
5. **Numba alternative:** `@jit(nopython=True, parallel=True)` gives Julia-like performance within Python for any future hot-path (e.g., 100K+ Monte Carlo paths).

### When to reconsider

- Real-time HFT backtesting (microsecond latency)
- Full-market Monte Carlo (5,000+ tickers simultaneously)
- Custom differential equation solvers for stochastic models

## Consequences

- **Easier:** Single-language stack, simpler CI/CD, no interop bugs, full team proficiency.
- **Harder:** If we ever need true HFT-speed numerics, we'd need to revisit (unlikely for a retail robo-advisor).
