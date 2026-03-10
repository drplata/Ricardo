<!-- Part of Requirements Specification v7.1.0 -->
<!-- See [Index](README.md) for full table of contents -->

## Future Roadmap

### Phase 4: Q2 2026
- [x] Celery task queue for background jobs
- [x] WebSocket real-time updates
- [x] Mobile-responsive redesign

### Phase 5: Q3 2026
- [x] Options strategies integration (§18)
- [x] Crypto asset support (§19)
- [ ] Social trading features — **deferred to 2027+**

### Phase 6: Q4 2026 — see REQUIREMENTS_v6.0.md
- [x] API rate limiting and throttling
- [x] Custom Strategy Creator (§21, v6.0 §1)
- [x] Strategy Detail Pages & Affiliate Links (§22, v6.0 §2)
- [x] Broker Integration via SnapTrade (v6.0 §3)
- [x] Multi-Provider DB Architecture (v6.0 §4)
- [x] Enhanced Tooltips & AI Professor Expansion (v6.0 §5)
- [x] Portfolio Creation Fix + Export (v6.0 §6)
- [x] Admin Panels (v6.0 §7)
- [x] Jurisdiction, Currency & Language (v6.0 §8)
- [x] Advanced Analytics MetaTrader-like (v6.0 §9)
- [x] Stock News & AI Signal Discovery (v6.0 §10)
- [x] UX/Navigation Overhaul (v6.0 §11)
- [x] LLM Provider Overhaul Gemini Primary (v6.0 §12) — complete
- [ ] Multi-tenant architecture — **deferred to 2027+**
- [ ] White-label capabilities — **deferred to 2027+**

### Phase 7: Q1 2027 — v7.0 Live Broker Integration & Rebalancing (see [14-broker-rebalancing.md](14-broker-rebalancing.md))

#### Phase 7.1 — SnapTrade Activation (Week 1)

- [x] Webhook endpoint + HMAC signature verification
- [x] OAuth callback frontend page (`/broker/callback/`)
- [x] Fernet encryption for `provider_user_secret`
- [x] Connection status sync from webhook events

#### Phase 7.2 — Portfolio Sync & Unified View (Week 2)

- [x] `PortfolioSyncService` — pull positions/balances/options/crypto from broker
- [x] `synced_positions` table + Alembic migration
- [x] Position categorization (stocks / options / crypto / untracked)
- [x] Enhanced portfolio page with 4 sub-tabs + summary cards

#### Phase 7.3 — Order Execution (Week 3)

- [x] SnapTrade checked order flow (quote → impact → execute)
- [x] "Trade" button on analysis page
- [x] "Apply Strategy" batch orders on portfolio page
- [x] Order confirmation modal with impact preview

#### Phase 7.4 — Rebalancing Agent (Week 4)

- [x] `RebalancingAgent` class (drift detection + suitability evaluation)
- [x] Substitution engine using existing screening agents
- [x] Three rebalancing modes (manual / semi-auto / full-auto)
- [x] `rebalance_preferences` + `rebalance_actions` tables + migration
- [x] Rebalancing settings UI on portfolio page

#### Phase 7.5 — Event Triggers & Polish (Week 5)

- [x] Scheduled rebalancing (Celery beat: daily / weekly / monthly)
- [x] Event-driven triggers (news signals, earnings, sentiment)
- [x] Notifications for rebalance events
- [x] Full pipeline tests (≥80% coverage)
- [x] SnapTrade pre-launch compliance checklist

### Phase 8: 2027+
- [x] Regulatory compliance (SEC, FINRA)
- [ ] Social trading features
- [ ] Multi-tenant / white-label architecture
- [x] Automated tax-loss harvesting (§20)
- [x] Direct brokerage integration (scaffolded v6.0 §3, activated v7.0 §14)

### Phase 8.1: Q1 2026 — Bug Fixes & Enhancements (v7.2.0+)

See [15-known-issues-and-enhancements.md](15-known-issues-and-enhancements.md) for full specifications.

| Item | Type | Priority | Status |
|------|------|----------|--------|
| Strategy Explorer consolidation — remove Finder duplicate | UX cleanup | High | ✅ Done |
| Backtesting — fix broken end-to-end functionality | Bug | Critical | ✅ Done (position sizing + chart fix) |
| Charts — rework to Simple/Expert modes only | UX / Phase K | High | ✅ Done (formatter guards, chart crash fixes) |
| Ticker search bar + preloaded icon layout fix | UX | Medium | ✅ Done |
| Strategy detail pages — origin story paragraphs + books | Content / UX | Medium | ✅ Done (87 origin paragraphs, 187 books) |
| Reports — fix broken PDF/Excel generation and download | Bug | Critical | ✅ Done (sync processing, 6 types × 4 formats) |
| Signals page — UI consistency + WhatsApp + distribution lists | New Feature | High | ✅ Backend done |
| Admin panel — fix super_admin access (403 bug) | Bug | Critical | ✅ Done (is_admin in login response) |
| Admin — cost dashboard (providers, AI, SnapTrade, revenue) | New Feature | High | ✅ Backend done |
| Credits system — full audit, fix deduction, fix top-up | Bug | Critical | ✅ Done |
| Portfolio allocation — agent-driven ticker selection fix | Bug / Enhancement | Critical | ✅ Done |
| Subscription tier restructuring (Enterprise removal) | Architecture | High | ✅ Done (Feb 25) |
| Cmd+K command palette | New Feature | Medium | ✅ Done (Feb 26) |
| Risk assessment questionnaire | New Feature | Medium | ✅ Done (Feb 26) |
| FMP URL centralization | Refactor | Low | ✅ Done (Feb 26) |

### Phase K: Feature Expansion + Adaptive Robo-Advisor (Feb 28, 2026)

| Phase | Feature | Status |
|-------|---------|--------|
| K.1 | Expert Chart Upgrade (TradingChart, 15 indicators, 6 chart types, 7 drawing tools) | ✅ Done |
| K.2 | Market Movers Dashboard (gainers, losers, most active, sectors) | ✅ Done |
| K.3 | Financial Calendars Suite (earnings, dividends, IPO, economic) | ✅ Done |
| K.4 | Stock Comparison Tool (2-5 stocks, normalized price overlay, radar chart) | ✅ Done |
| K.5 | Sector Heatmap (Recharts TreeMap, HSL gradient, drill-down) | ✅ Done |
| K.6 | Enhanced Alerts — Indicator Triggers (RSI, MACD, SMA, Bollinger — 12 alert types) | ✅ Done |
| K.7a | Adaptive Strategy Orchestrator (regime detection → strategy → allocation) | ✅ Done |
| K.7b | RL-Based Portfolio Optimization (PPO, A2C, DDPG — stable-baselines3) | ✅ Done |
| K.7c | State Builder + Reward Functions (OHLCV, regime, technicals, Sharpe/Sortino/DD) | ✅ Done |
| K.7d | Train-Test-Trade Pipeline (chronological split, model versioning, benchmarks) | ✅ Done |
| K.7e | Frontend Robo-Advisor Dashboard (regime card, allocation charts, rebalance, prefs) | ✅ Done |

### Future Phases (I–N)

See [REQUIREMENTS_V8.md](../REQUIREMENTS_V8.md) for planned Phases I–N:

- Phase I — Multi-Asset Expansion & Valuation Framework
- Phase J — Strategy Matching & Parametrisation
- Phase K — Chart Rework (Expert/Simple modes) ← **accelerated to Phase 8.1**
- Phase L — Competitive Feature Alignment
- Phase M — Frontend ↔ Backend Alignment
- Phase N — New Features (AI Chat, Community Trading, Stress Testing)

---

**Document Version:** 7.3.0
**Created:** January 27, 2026
**Last Updated:** February 28, 2026
**Maintainer:** Strategy Investor Team
