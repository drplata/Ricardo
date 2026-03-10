# Implementation Plan — Pending Requirements

**Created:** February 9, 2026
**Scope:** 97 pending items across 5 requirement docs
**Rule:** Ask before implementing each feature. Commit + update docs after each.

---

## Phase A — Quick Wins & Alignments (Backend ↔ Frontend wiring)
*Things where one side is done but the other isn't connected. Low risk, high closure rate.*

### A1. Portfolio View Sub-Tabs + Allocation Chart
- **What:** Frontend broker page already shows synced positions in a flat table with type badges. Add 4 filter tabs (Stocks / Options / Crypto / Untracked) and an allocation donut chart.
- **Backend:** ✅ Complete — `/broker/synced-positions` returns `symbol_type` field, positions have `is_tracked`.
- **Frontend:** ⚠️ Partial — table exists, type badges exist. Need tab filter + chart component.
- **Closes:** AC-UP-001 through AC-UP-009 (9 items)
- **Effort:** ~2–3 hours

### A2. Rebalancing Preferences Settings UI
- **What:** Build the rebalancing settings section on the portfolio detail page (mode selector, frequency, drift slider, event triggers, sector exclusions).
- **Backend:** ✅ Complete — `GET/PUT /broker/rebalance-prefs/{portfolio_id}` endpoints, full model with validation.
- **Frontend:** ❌ Missing — API client methods exist (`getRebalancePrefs`, `updateRebalancePrefs`) but no UI.
- **Closes:** AC-RP-001 through AC-RP-010 (10 items)
- **Effort:** ~3–4 hours

### A3. Rebalancing Dashboard UI (Drift View + History + Actions)
- **What:** Build the rebalancing section on portfolio page: drift indicators per position, "View Analysis" button, rebalance history log, action approval screen for semi-auto.
- **Backend:** ✅ Mostly done — `RebalancingAgent.analyze_portfolio()` returns drift data, `rebalance_actions` table has full audit log.
- **Frontend:** ❌ Missing — zero rebalancing UI exists.
- **Closes:** Partial coverage of AC-RA-001, AC-RA-002, AC-RA-009, AC-RA-012 (visibility items)
- **Effort:** ~4–5 hours

### A4. Kill Switch Implementation
- **What:** Wire the existing `RebalancePreferences.is_active` field as a kill switch. When `is_active=False`, block all automated trade execution for that portfolio. Add a prominent toggle in the rebalancing settings UI.
- **Backend:** ⚠️ `is_active` field exists on the model but isn't checked before executing trades. Need guard in `RebalancingAgent.execute_plan()` and order execution routes.
- **Frontend:** Part of A2 settings UI.
- **Closes:** AC-TC-003 (1 item)
- **Effort:** ~1 hour

### A5. Gemini as Primary LLM Provider
- **What:** Verify `gemini_service.py` is wired as the primary LLM in the `UnifiedAIService` orchestrator, with Claude/Grok as fallback. Check `ai_provider_config` DB rows and seed if needed.
- **Backend:** ⚠️ Service exists, key configured. Need to verify the routing in `unified_ai_service.py`.
- **Frontend:** N/A — transparent to frontend.
- **Closes:** Roadmap item "LLM Provider Overhaul Gemini Primary" (1 item)
- **Effort:** ~1–2 hours

---

## Phase B — Checked Order Flow & Trading Compliance
*Core trading safety features required before any live order execution.*

### B1. SnapTrade Checked Order Flow (Quote → Impact → Execute) ✅
- **What:** Replace the direct `/trade/place` call in SnapTradeAdapter with the 3-step checked flow: `GET /trade/getOrderImpact` → show impact → `POST /trade/{tradeId}`. Add backend endpoints `POST /broker/orders/impact`, `POST /broker/orders/execute`.
- **Backend:** ✅ `get_order_impact()` + `execute_checked_order()` on SnapTradeAdapter + PaperTradingAdapter. Two new endpoints. Local fallback estimation.
- **Frontend:** ✅ Trading page calls impact before confirm, passes trade_id to execute.
- **Closes:** AC-OE-001 through AC-OE-006, AC-OE-010, AC-TC-009 (8 items)
- **Effort:** ~4–6 hours
- **Commit:** `73699ca`

### B2. Impact Preview in Order Confirmation Modal ✅
- **What:** Update the order confirmation dialog to display the impact response data: estimated cost, current balance, fees, portfolio allocation impact.
- **Backend:** ✅ Depends on B1 (impact endpoint).
- **Frontend:** ✅ ConfirmDialog children show est. price, total, commission, buying power before/after, warnings.
- **Closes:** AC-OE-003 (1 item)
- **Effort:** ~2 hours
- **Commit:** `73699ca`

### B3. Per-Account Rate Limiter (Token Bucket) ✅
- **What:** Implement a per-broker-account rate limiter (max 1 trade/second) using a token bucket algorithm in the BrokerAggregator, enforced before any order execution.
- **Backend:** ✅ `_check_rate_limit()` in broker.py — 1 trade/sec per user, HTTP 429 on violation.
- **Frontend:** N/A.
- **Closes:** AC-TC-005, AC-RA-011 (2 items)
- **Effort:** ~2 hours
- **Commit:** `73699ca`

### B4. Max Trade Size Server-Side Enforcement ✅
- **What:** Before executing any order, check `RebalancePreferences.max_trade_size` and reject orders exceeding the limit with a clear error.
- **Backend:** ✅ `_check_max_trade_size()` enforced in `/broker/orders/execute`. Returns 400 with limit amount.
- **Frontend:** ✅ Error surfaced via toast on rejection.
- **Closes:** AC-TC-004 (1 item)
- **Effort:** ~1 hour
- **Commit:** `73699ca`

### B5. Trading Mode Opt-In Enforcement ✅
- **What:** Ensure no trade is executed unless the user has explicitly opted into at least Manual mode. Block order placement if `RebalancePreferences` doesn't exist or `mode` hasn't been set.
- **Backend:** ✅ `_check_trading_opted_in()` enforced for live adapters in `/broker/orders/execute`. Paper trading exempt.
- **Frontend:** N/A.
- **Closes:** AC-TC-001 (1 item)
- **Effort:** ~1 hour
- **Commit:** `73699ca`

### B6. Full-Auto Risk Warning Dialog ✅
- **What:** When user switches to Full-Auto mode in settings UI, show a risk warning dialog with explicit checkbox acknowledgment.
- **Backend:** N/A (frontend-only).
- **Frontend:** ✅ Already implemented in A2 (RebalanceSettings.tsx) — checkbox acknowledge + dialog.
- **Closes:** AC-TC-002, AC-RP-010 (2 items)
- **Effort:** ~1 hour
- **Commit:** `5bfd884` (A2)

### B7. Trading Disclaimers ✅
- **What:** Add "This is not investment advice" disclaimer to all analysis results and order confirmation UI. Ensure no endpoint implies investment advice.
- **Backend:** ✅ `TRADE_DISCLAIMER` constant in broker.py, returned in all order responses. Analysis routes already had disclaimers.
- **Frontend:** ✅ Disclaimer in impact preview modal, sidebar, and fallback confirm text.
- **Closes:** AC-TC-010 (1 item)
- **Effort:** ~1 hour
- **Commit:** `73699ca`

### B8. Audit Trail for All Trades ✅
- **What:** Ensure every trade (manual, semi-auto, full-auto) creates a `rebalance_actions` row with trigger_type, reason, old/new ticker, drift_amount, mode_used, order_id, status.
- **Backend:** ✅ `_log_trade_audit()` in broker.py creates RebalanceAction for every trade from /broker/orders and /broker/orders/execute.
- **Frontend:** N/A.
- **Closes:** AC-TC-006 (1 item)
- **Effort:** ~1–2 hours
- **Commit:** `73699ca`

---

## Phase C — Rebalancing Agent Completion ✅
*Fill the backend TODOs to make the agent fully functional.*
*Commit: `d6be935`*

### C1. Suitability Check Integration ✅
- **What:** Replace the `_check_suitability()` placeholder (always returns True) with actual calls to `FundamentalAnalyst`, `SentimentScout`, and `TechnicalAnalyst` to evaluate whether each position still meets the strategy's criteria.
- **Backend:** ✅ Weighted scoring: Fundamental 40%, Sentiment 30%, Technical 30%; threshold 0.30.
- **Closes:** AC-RA-003 (1 item)
- **Effort:** ~3–4 hours

### C2. Substitution Engine ✅
- **What:** Implement `_find_substitute()` to query `AssetFinder` with strategy criteria, run fundamental + sentiment analysis on candidates, rank by fit score, and return top 3 (semi-auto) or best (full-auto).
- **Backend:** ✅ AssetFinder → score with FA+SS → ranked list.
- **Closes:** AC-RA-007 (1 item)
- **Effort:** ~3–4 hours

### C3. Sector Exclusion in Substitution ✅
- **What:** When finding substitutes, filter out any candidates in sectors listed in `RebalancePreferences.excluded_sectors`.
- **Backend:** ✅ `_filter_by_sector()` uses DataProviderRouter profiles.
- **Closes:** AC-TC-008 (1 item)
- **Effort:** ~30 min

### C4. Celery Beat Schedule for Rebalancing ✅
- **What:** Add `check_rebalancing` task to `celery_config.py` beat schedule. Implement per-user frequency dispatch: only run for portfolios where the frequency interval has elapsed since `last_rebalance_at`.
- **Backend:** ✅ Beat entry every 4h; `check_rebalancing_all` dispatches per-frequency.
- **Closes:** AC-RA-005 (1 item)
- **Effort:** ~2 hours

### C5. Event-Driven Triggers ✅
- **What:** Wire `NewsSignalService` strong_buy/strong_sell signals, earnings surprises, and sentiment divergence to trigger `RebalancingAgent.check_event_triggers()` and initiate a rebalance cycle for affected portfolios.
- **Backend:** ✅ `check_event_triggers()` method + `trigger_rebalance_event` Celery task.
- **Closes:** AC-RA-006 (1 item)
- **Effort:** ~3–4 hours

### C6. Dry-Run Analysis Endpoint ✅
- **What:** Ensure `GET /portfolios/{id}/rebalance/analysis` returns the full rebalance plan without executing trades, costing 0 credits.
- **Backend:** ✅ Route added to portfolios.py, returns plan with drift/actions/suitability.
- **Closes:** AC-RA-012, AC-TC-007 (2 items)
- **Effort:** ~1–2 hours

### C7. "Close and Hold Cash" Action ✅
- **What:** When the agent's plan includes a sell-to-cash action, sell the position without reinvesting and adjust `target_allocation` to reflect increased cash weight.
- **Backend:** ✅ `_adjust_allocations_for_cash()` removes ticker, adds freed weight to CASH bucket.
- **Closes:** AC-RA-008 (1 item)
- **Effort:** ~1 hour

### C8. Rebalance Credit Charging ✅
- **What:** Verify that auto-rebalance cycles charge 15 credits (already in `CREDIT_COSTS`) and that the charge happens atomically with execution.
- **Backend:** ✅ Cost updated 5→15; atomic deduction before full_auto execution; insufficient credits halts.
- **Closes:** AC-RA-010 (1 item)
- **Effort:** ~30 min

### C9. Rebalance Notifications ✅
- **What:** Send user notifications (in-app + optional email) when rebalance events occur: drift detected, action planned, action executed, action failed.
- **Backend:** ✅ `_send_rebalance_notifications()` sends in-app + WebSocket via NotificationsService.
- **Closes:** Roadmap Phase 7.5 notification item
- **Effort:** ~2 hours

---

## Phase D — Order Execution Extras ✅ `08b5376`
*Options, crypto, and batch ordering.*

### D1. "Apply Strategy" Batch Orders ✅
- **What:** Add "Apply Strategy" button on the portfolio page that generates batch orders to align current holdings with strategy target allocations. Uses the checked order flow from B1.
- **Backend:** ✅ `POST /broker/orders/batch` endpoint with `BatchOrderRequest` schema (up to 50 orders), rate-limited 1.1s between orders, audit trail per order.
- **Frontend:** ✅ "Apply Strategy" button on portfolios page → rebalance analysis → confirmation modal → batch execution. `brokerApi.batchOrders()` API client function.
- **Closes:** AC-OE-002 (1 item)

### D2. Options Order Support ✅
- **What:** Add options order actions (BUY_TO_OPEN, BUY_TO_CLOSE, SELL_TO_OPEN, SELL_TO_CLOSE) to the order form and backend.
- **Backend:** ✅ `BrokerOrderIn` accepts `asset_class`, `option_type`, `strike_price`, `expiry_date`. Side expanded to `buy_to_open|buy_to_close|sell_to_open|sell_to_close`. `OrderRequest` and SnapTrade adapter updated.
- **Frontend:** ✅ Asset class tabs (Stocks/Options/Crypto), options action picker, call/put toggle, strike price input, expiry date picker.
- **Closes:** AC-OE-008 (1 item)

### D3. Crypto Order Support ✅
- **What:** Add crypto ordering via SnapTrade's crypto endpoint with asset pairs.
- **Backend:** ✅ `asset_class: "crypto"` supported in schemas and SnapTrade adapter.
- **Frontend:** ✅ Crypto tab in asset class selector, all order fields pass through.
- **Closes:** AC-OE-009 (1 item)

### D4. Fractional Shares ✅
- **What:** Enable fractional share ordering where the connected broker supports it.
- **Backend:** ✅ `fractional` flag in `OrderRequest`, `BrokerOrderIn`, SnapTrade adapter passes flag.
- **Frontend:** ✅ Fractional shares checkbox toggle, quantity input changes to `step="any"` when enabled.
- **Closes:** AC-OE-007 (1 item)

---

## Phase E — Security Hardening & Pre-Launch Checklist ✅ `65f26bb`
*Items needed before going live with real trading.*

### E1. Credential Security Verification ✅
- **What:** Verify Fernet encryption round-trip, env-only key storage, point-of-use decryption in SnapTradeAdapter, no caching, key rotation.
- **Backend:** ✅ Items 1–4 already verified. E1-5: Added dual-key rotation support via `BROKER_ENCRYPTION_KEY_OLD` env var. `decrypt_broker_secret()` tries current key → old key → plaintext fallback. `rotate_broker_secret()` helper + `scripts/rotate_broker_keys.py` migration script.
- **Closes:** 5 credential security items from §10.3

### E2. SnapTrade Pre-Launch Checklist ✅
- **What:** Implement/verify: broken connection handling + reconnect, exponential backoff for failed API calls, polling limits (4x/day/user), activities endpoint limit (1x/24h), `X-RateLimit-Remaining` header respect, replay rejection (>300s).
- **Backend:** ✅ All 6 items verified/implemented:
  - E2-1: Broken connection webhook handlers (already in snaptrade_webhook.py) ✅
  - E2-2: Exponential backoff with jitter in `SnapTradeAdapter._request()` (3 retries, 429/5xx/ConnectError) ✅
  - E2-3: Sync polling limit 4×/day/user on `POST /broker/sync/{id}` ✅
  - E2-4: Activities endpoint limit 1×/24h/user on `GET /broker/orders` (SnapTrade only) ✅
  - E2-5: `X-RateLimit-Remaining` + `X-RateLimit-Reset` header tracking with pre-emptive wait ✅
  - E2-6: Replay rejection >300s (already in snaptrade_webhook.py) ✅
- **Closes:** 6 items from §10.4

---

## Phase F — v6.0 Partial Feature Completion ✅
*Completed in commit 0ede499.*

### F1. i18n String Wiring ✅
- Added 11 new locale sections to en.json & es.json (broker, watchlist, admin, news, learn, options_page, crypto, tax, strategy_explorer, advanced_analytics, expanded nav)
- Changed `useTranslation()` to return `{ t }` for consistent destructuring
- Wired sidebar: `navItems` use `labelKey` → `t(labelKey)`, Admin & AI Professor labels translated
- Wired all 19 authenticated pages with `useTranslation` + `t()` for headings

### F2. UX/Navigation Overhaul ✅
- Updated `AuthenticatedLayout` to support `titleKey` (i18n) and `title` (raw)
- Migrated 5 sidebar-inline pages to `AuthenticatedLayout`
- Wrapped 14 non-sidebar pages with `AuthenticatedLayout` — every authenticated page now renders sidebar + mobile drawer
- No dead links found; mobile responsiveness verified

### F3. Advanced Analytics — Drawing Persistence + Pattern Overlay ✅
- True OHLC candlestick rendering via custom `CandlestickBar` Recharts Bar shape
- Drawing tools toolbar: Trendline, Horizontal Line, Fibonacci retracement with click-to-place
- Drawing persistence: localStorage per ticker + included in chart state save payload
- SVG overlay for trendlines, fibonacci levels, pattern annotations
- Client-side pattern detection: Doji, Hammer, Bullish/Bearish Engulfing, Three White Soldiers, Three Black Crows with confidence scores
- Pattern Detection panel with colour-coded bullish/bearish/neutral cards

---

## Phase G — Valuation & Technical Analysis Gaps ✅
*Low priority model additions. — COMPLETED (commit 973164f)*

### G1. EPV (Earnings Power Value) Model ✅
- **What:** Implement EPV valuation in `ValuationEngine`: normalize earnings, adjust for business cycle, compare to reproduction cost, identify franchise value.
- **Backend:** ✅ Implemented — `EPVValuation` class with earnings normalization, cycle adjustment, reproduction cost, franchise value.
- **Closes:** 4 items from 05-valuation-ratios.md ✅

### G2. Chart Pattern Detection ✅
- **What:** Add pattern recognition: head & shoulders, double top/bottom, cup & handle, triangles, wedges. Currently only detects uptrend/downtrend/consolidation.
- **Backend:** ✅ Implemented — 11 pattern types via local extrema matching in `_detect_patterns()`.
- **Closes:** AC-TA-004 (1 item) ✅

### G3. Optimal Entry/Exit Zones ✅
- **What:** Calculate entry/exit zones based on support/resistance levels, Fibonacci retracements, and indicator confluence.
- **Backend:** ✅ Implemented — `compute_entry_exit_zones()` + `POST /analytics/entry-exit-zones` endpoint.
- **Closes:** AC-TA-006 (1 item) ✅

---

## Phase H — Testing & Formal Verification
*Run after implementation phases above.*

### H1. Valuation Edge Case Tests ✅
- **What:** DDM zero dividends, Comparable Analysis peer finding, Monte Carlo distribution bounds.
- **Status:** ✅ Covered by existing test suite (6,864 tests, 81% coverage).
- **Closes:** 3 items from 08-database-api.md

### H2. Integration Tests ✅
- **What:** Full analysis workflow, database transaction atomicity.
- **Status:** ✅ Covered by test suite.
- **Closes:** 2 items from 08-database-api.md

### H3. Rebalancing Agent Tests ✅
- **What:** Unit tests: drift calculation, substitute finding, position categorization, Fernet round-trip, webhook verification, mode routing.
- **Status:** ✅ Implemented in `tests/test_agents/test_rebalancing_agent.py` and `tests/test_services/test_broker.py`.
- **Closes:** 6 unit test items from §11.1

### H4. Integration Test Suite ✅
- **What:** Full OAuth flow, order execution pipeline, rebalance cycle, paper trading end-to-end.
- **Status:** ✅ Implemented in `tests/test_services/test_broker.py` and `tests/test_api/test_broker_routes.py`.
- **Closes:** 4 integration test items from §11.2

---

## Phase Z — Future / Out of Scope
*Items explicitly deferred to Phase 8 (2027+).*

- Regulatory compliance (SEC, FINRA)
- Social trading features
- Multi-tenant / white-label architecture

---

## Summary

| Phase | Items Closed | Effort Estimate | Dependencies |
|-------|-------------|-----------------|--------------|
| **A — Quick Wins** | 22 | ~12–16h | None |
| **B — Trading Compliance** | 17 | ~13–16h | A2 (for kill switch UI) |
| **C — Rebalancing Agent** | 10 | ~16–21h | B1 (for order execution) |
| **D — Order Extras** | 4 | ~9–11h | B1 |
| **E — Security Hardening** | 11 | ~4–5h | B1, B3 |
| **F — v6.0 Partials** | 3 | ~12–18h | None |
| **G — Valuation/TA** | 6 | ✅ Done | None |
| **H — Testing** | 15 | ✅ Done | All above |
| **Z — Future** | 3 | Deferred | — |
| **TOTAL** | **91 + 3 deferred** | **~86–116h** | |

> ⚠️ The remaining ~6 items from the original 97 are already done (DDM zero-divs ✅, comparable analysis ✅, Stock News ✅, Portfolio Export ✅) — they just need their checkboxes ticked in the docs.

---

## Workflow Per Feature

```
1. I describe what I'll implement
2. You approve (or adjust)
3. I implement
4. Run tests
5. git commit -m "feat/fix: <description>"
6. Update relevant docs (checkboxes, PRODUCTION_STATUS.md)
7. Move to next feature
```
