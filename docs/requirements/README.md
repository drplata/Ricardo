# 📋 Requirements Specification — Index

**Product:** Multi-Agent AI Robo-Advisor (Strategy Investor)  
**Version:** 7.0.0  
**Status:** Production Live ✅  
**Last Updated:** February 9, 2026  
**Live URL:** <https://strategy-investor.com>

---

## Module Index

| # | Module | Scope | Lines |
|---|--------|-------|-------|
| 01 | [Overview & Status](01-overview.md) | Vision, implementation status, table of contents | ~90 |
| 02 | [System Architecture](02-architecture.md) | Tech stack, high-level architecture, data flow | ~107 |
| 03 | [Strategy-First Flow](03-strategy-flow.md) | Strategy matching, two-tier valuation, backtesting, market regions, trading integration, infrastructure (v4.0–v4.2) | ~666 |
| 04 | [Agent Specifications](04-agents.md) | Director, AssetFinder, Fundamental Analyst, Technical Analyst, Sentiment Scout, Risk Manager, AI Committee | ~433 |
| 05 | [Valuation Models & Ratios](05-valuation-ratios.md) | DCF, DDM, Comps, Residual Income, Monte Carlo, 30+ financial ratios | ~299 |
| 06 | [Risk, Technical & Sentiment](06-risk-technical-sentiment.md) | VaR/CVaR, Sharpe/Sortino, indicators, NLP sentiment | ~105 |
| 07 | [Portfolio Optimization](07-portfolio-optimization.md) | Mean-variance, Black-Litterman, risk parity, allocation | ~100 |
| 08 | [Database & API](08-database-api.md) | Database schema overview, 228 API endpoint specifications | ~159 |
| 09 | [Testing & NFR](09-testing-nfr.md) | Test strategy, coverage targets, performance, security, scalability | ~95 |
| 10 | [File Structure & Config](10-file-structure.md) | Project layout, configuration reference, glossary | ~98 |
| 11 | [Frontend & AI Features](11-frontend-features.md) | Next.js PWA, AI Committee, AI Professor, billing, watchlist (v3.0–v5.2) | ~496 |
| 12 | [Options, Crypto, Tax & Strategies](12-options-crypto-tax-strategies.md) | Options pricing, crypto support, tax-loss harvesting, custom strategies, book recommendations (v5.3) | ~186 |
| 13 | [Roadmap](13-roadmap.md) | Phase 4–7 future plans, v6.0 feature list | ~41 |
| 14 | [Broker Integration & Rebalancing](14-broker-rebalancing.md) | SnapTrade activation, unified portfolio, order execution, autonomous rebalancing agent (v7.0) | ~450 |

**Total:** ~3,325 lines across 14 modules

---

## Related Documentation

| Document | Path | Description |
|----------|------|-------------|
| [Architecture](../architecture.md) | `docs/architecture.md` | System component overview, data provider strategy |
| [Data Dictionary](../data_dictionary.md) | `docs/data_dictionary.md` | All 66 database tables with columns, types, lineage |
| [API Reference](../api_reference.md) | `docs/api_reference.md` | Quick-reference API endpoint list |
| [Production Status](../PRODUCTION_STATUS.md) | `docs/PRODUCTION_STATUS.md` | Deployment status and health |
| [Audit Report](../AUDIT_REPORT_2026-01-29.md) | `docs/AUDIT_REPORT_2026-01-29.md` | January 2026 audit findings |
| [Deployment Guide](../../DEPLOYMENT.md) | `DEPLOYMENT.md` | VPS deployment runbook |
| [v5.3 Requirements (archived)](archive/REQUIREMENTS_v5.3.md) | `archive/REQUIREMENTS_v5.3.md` | Legacy monolithic requirements (archived) |
| [v6.0 Requirements (archived)](archive/REQUIREMENTS_v6.0.md) | `archive/REQUIREMENTS_v6.0.md` | v6.0 enhancement specs (archived) |

---

## How to Update

1. **Find the right module** — use the index table above to locate the relevant file
2. **Edit that module only** — each file is self-contained by feature area
3. **Update the version** — bump the version in [01-overview.md](01-overview.md) header
4. **Update this index** — if you add/remove/rename a module, update the table above

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 7.0.0 | 2026-02-09 | Live broker integration (SnapTrade activation, webhooks, OAuth), unified multi-asset portfolio view, strategy-driven order execution, autonomous rebalancing agent (3 modes), substitution engine, user rebalancing preferences |
| 5.3.1 | 2026-02-08 | Fix: price chart (missing /history endpoint), resistance/support levels (filter relative to price), technical signal/confidence mapping, OBV display formatting, backtest equity curve (strategy vs benchmark line chart) |
| 5.3.0 | 2026-02-08 | Split monolithic REQUIREMENTS.md into 13 feature modules; comprehensive audit (215 fixes) |
| 5.2.0 | 2026-02-03 | AI Committee, AI Professor, billing, broker integration |
| 4.2.0 | 2026-01-30 | Infrastructure hardening, integration monitor |
| 4.1.0 | 2026-01-28 | Backtesting, fundamental cache, market regions |
| 4.0.0 | 2026-01-27 | Strategy-First architecture, two-tier valuations |
