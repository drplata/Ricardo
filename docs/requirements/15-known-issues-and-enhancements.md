<!-- Part of Requirements Specification v7.2.0 -->
<!-- See [Index](README.md) for full table of contents -->

# 15. Known Issues & Planned Enhancements (v7.2.0)

> **Status**: Active backlog — first batch for SDLC agentic processing
> **Last Updated**: February 19, 2026
> **Source**: Product owner review of live frontend, cross-referenced with existing requirements

---

## 15.1 Strategy Explorer — Consolidation (BUG + UX)

### Problem

Two separate pages/entry points exist for discovering strategies:

- `/strategies` — **Strategy Explorer** (recommended strategies based on user profile)
- `/strategies/finder` (or equivalent) — **Strategy Finder** (duplicate functionality)

This creates confusing navigation and duplicated maintenance burden.

### Requirement

- **Remove** the Strategy Finder page entirely. The canonical page is `/strategies` (Strategy Explorer).
- All internal links, navigation items, and sidebar entries pointing to "Strategy Finder" must be updated to point to `/strategies`.
- The Strategy Explorer page is the single entry point for browsing, filtering, and selecting strategies.
- Any features unique to the Finder that are not present in the Explorer must be merged into the Explorer before deletion.
- Navigation label: **"Strategy Explorer"** (not "Finder", not "Strategies").

### Acceptance Criteria

- [ ] Zero references to "Strategy Finder" in the navigation, sidebar, or any page heading
- [ ] `/strategies/finder` (or equivalent route) returns 404 or redirects to `/strategies`
- [ ] All existing Strategy Finder features (search, filter, sort) are available in `/strategies`
- [ ] No duplicate code paths for strategy discovery

---

## 15.2 Backtesting — Fix Broken Functionality (BUG)

### Problem

The backtesting feature on the Strategy Explorer page (`/strategies`) is not functioning correctly. Users cannot run a backtest or view results.

### Known Root Causes to Investigate

- API endpoint `/api/v1/analysis/backtest` may be returning errors or timing out
- BacktestWidget component may have broken state after recent auth/RSC fixes (see CLAUDE.md — Backtest RSC Hardening, Feb 8 2026)
- Chart rendering of backtest results may fail silently
- Credit deduction may be blocking the request if the credit balance check is incorrect
- Historical price data fetch (FMP `/stable/historical-price-full`) may be failing

### Requirement

- Backtesting must work end-to-end: parameter selection → API call → result display
- Time periods supported: 3M, 6M, 1Y, 2Y, 3Y, 5Y, Custom
- Rebalancing options: Buy & Hold, Monthly, Quarterly, Annually
- Benchmark auto-selection based on market region (SPY default for US)
- Metrics displayed: Total Return, CAGR, Volatility, Sharpe Ratio, Max Drawdown
- Chart displayed: portfolio vs benchmark line chart (Simple mode) or full analytics (Expert mode)
- Clear error messages shown to the user when data is unavailable (not silent failures)
- Credit cost must be deducted only on successful completion

### Acceptance Criteria

- [ ] Backtest runs successfully for at least AAPL, MSFT over 1Y period
- [ ] Results render without console errors
- [ ] Failed backtest shows a human-readable error message, not a blank panel
- [ ] API endpoint returns 200 with valid payload within 30 seconds
- [ ] Credit deduction recorded in billing history only on success

---

## 15.3 Charts & Graphs — Rework (UX + Phase K)

### Problem

Charts across the platform have multiple issues:

1. Charts do not load reliably — blank panels, failed renders, layout breaking
2. Too many chart type variants with no clear UX distinction between them
3. Charts are scattered/misaligned across the page ("all over the place")
4. No consistent chart mode or complexity level for the user

### Requirement — Two Chart Modes Only

Implement exactly **two** chart display modes throughout the platform:

| Mode | Target User | Content |
|------|------------|---------|
| **Simple** | Casual / new investors | Price line, MA20 overlay, key events markers, clean minimal UI |
| **Expert** | Power users | OHLC candlesticks, volume bars, full indicator overlay panel (RSI, MACD, Bollinger Bands, etc.), support/resistance levels, zoom/pan controls |

**Mode toggle**: Persistent user preference stored in localStorage (and optionally user profile). Defaults to Simple.

### Specific Chart Fixes Required

1. **Layout**: All charts must use a consistent container width and respect their parent's flex/grid layout. No overflow, no misalignment.
2. **Loading states**: Every chart must show a skeleton loader while data is fetching — never a blank panel.
3. **Error states**: If a chart fails to load data, show a message: "Chart data unavailable — [reason if known]".
4. **Responsive**: Charts must not break on screen widths below 768px.
5. **Consolidation**: Remove or merge redundant chart components. The canonical list is:
   - `PriceChart` (replaces SPYChart + SimpleLineChart) — supports Simple/Expert toggle
   - `SectorBarChart` — unchanged
   - `DonutChart` — unchanged (portfolio allocation)
   - `BacktestChart` — portfolio vs benchmark, always in "simple" style (clean line chart)
   - `MiniSparkline` — compact sparklines for watchlist rows and dashboard cards
6. **SPY/Dashboard chart**: Must load on dashboard page visit within 3 seconds on a standard connection.

### Acceptance Criteria

- [ ] Simple/Expert toggle visible on Analysis page, Strategy page, and Dashboard
- [ ] Switching mode persists across page navigation
- [ ] No chart panel is ever blank without a skeleton or error message
- [ ] All charts render correctly at 1440px, 1024px, and 768px viewport widths
- [ ] Removed chart components: no dead imports or unused component files
- [ ] BacktestChart renders correctly in both Simple and Expert contexts

---

## 15.4 Ticker Search Bar & Preloaded Ticker Icons (UX)

### Problem

The ticker search bar area and the pre-loaded "quick pick" ticker icons feel condensed and visually unpolished. The layout does not match the quality of the rest of the platform.

### Requirement

**Search Bar:**

- Minimum input field width: 300px on desktop, full-width on mobile
- Placeholder: "Search by ticker or company name…"
- Debounce: 300ms before firing API call
- Autocomplete dropdown: Shows symbol, company name, exchange badge, sector tag
- Keyboard navigation: arrow keys to move through results, Enter to select
- Loading spinner shown inside the input field during search
- Empty state: "No results found for 'XYZ'" with suggestion to check the ticker

**Preloaded Ticker Icons (Quick-Pick Bar):**

- Display popular tickers as pill/chip buttons with the company logo + ticker symbol
- Layout: horizontal scrollable row on mobile, wrapped grid on desktop — never compressed into a single condensed line
- Each chip: 40px height minimum, rounded corners, subtle border, hover state with light background
- Company logos sourced from a reliable CDN (e.g., `https://logo.clearbit.com/{domain}` or `https://financialmodelingprep.com/image-stock/{ticker}.png`)
- Fallback: if logo fails to load, show the ticker symbol initials in a coloured circle
- Default quick-pick tickers: AAPL, MSFT, GOOGL, AMZN, NVDA, TSLA, META, BRK.B, JPM, V
- Quick-pick selection populates the search input and immediately triggers analysis

### Acceptance Criteria

- [ ] Search input width ≥ 300px on desktop viewports
- [ ] Autocomplete appears within 350ms of the 300ms debounce completing
- [ ] Quick-pick bar shows all 10 tickers without horizontal overlap or compression
- [ ] Company logos load for at least 8/10 default tickers
- [ ] Broken logo falls back to initials avatar correctly
- [ ] Selecting a quick-pick ticker navigates to the correct analysis

---

## 15.5 Strategy Detail Pages — Origin Story & Book References (UX + Content)

### Problem

Individual strategy detail pages (`/strategies/[slug]`) lack educational context. Users do not know where the strategy came from, who created/formalised it, or where to learn more.

### Requirement

Each strategy detail page must include:

1. **Origin Paragraph** (required field, minimum 80 words):
   - Where the strategy originated (academic paper, practitioner, market era)
   - Who formalised it (e.g., Benjamin Graham for Value Investing)
   - Brief historical context (when it was popularised, what market conditions drove it)
   - Example: *"Value Investing was formalised by Benjamin Graham and David Dodd in their 1934 book 'Security Analysis'. The approach gained widespread recognition through Warren Buffett, Graham's student, who adapted it for modern markets. It emerged as a response to the speculative excess of the 1920s and remains the most academically validated equity strategy."*

2. **Book & Resource Recommendations** (1–5 items, already partially implemented):
   - Book title, author, publication year
   - One-sentence description of relevance
   - Amazon affiliate link (already in `strategy_book_recommendations` table)
   - Optional: link to freely available academic paper or article

3. **Website & Further Reading** (0–3 links):
   - Curated external links (Investopedia, academic papers, reputable financial sites)
   - Each link: title + URL + one-line description

### Database Impact

- `investment_strategies` table: add `origin_paragraph` TEXT column (nullable, migrate via Alembic)
- `strategy_book_recommendations` table: already exists — ensure `publication_year` and `author` columns exist
- New table `strategy_resource_links`: `id`, `strategy_id` FK, `title`, `url`, `description`, `link_type` (book|article|website), `display_order`

### Seeding Requirement

All 87 existing strategies must have an `origin_paragraph` populated. The SDLC DocumentationAgent / a seed script should generate these using the AI service (Gemini primary).

### Acceptance Criteria

- [ ] All strategy detail pages show an origin paragraph of ≥ 80 words
- [ ] At least 1 book recommendation shown per strategy
- [ ] Book recommendations display: title, author, year, one-line description, clickable link
- [ ] Resource links section renders below book recommendations (hidden if empty)
- [ ] `origin_paragraph` column exists in DB with migration applied
- [ ] Seed script or SDLC task populates all 87 strategies

---

## 15.6 Reports — Fix Broken Functionality (BUG) -- RESOLVED

> **Status**: Fixed in commit `8c31855` (Feb 24, 2026)

### Problem (resolved)

Reports were stuck at "pending" status forever. The `POST /reports` endpoint created an in-memory `ReportJob` but never processed it. The download button only appeared for `status=completed`, creating a deadlock.

### Root Cause

The report system was designed for async Celery background processing, but the Celery task was never wired up (broken import + never queued). The only code that transitions `pending -> completed` (`process_job()`) was only reachable via the download endpoint, which required `completed` status to show its button.

### Resolution

- `POST /reports` now calls `process_job()` synchronously after job creation (report generation is fast: DB queries + formatting)
- Added `PDFReportFormatter` (real PDF via `reportlab` Platypus) and `ExcelReportFormatter` (proper `.xlsx` via `openpyxl`)
- All 4 formats registered: HTML, JSON, PDF, Excel
- Holdings/Risk report types now route to portfolio summary data gatherer (were returning `{}`)
- Frontend default format changed from `"json"` to `"html"`
- Download button shown for both `completed` and `pending` reports (safety fallback)
- Credits auto-refunded if processing fails

### Working Report Types

| Report Type | Formats | Status |
|------------|---------|--------|
| Portfolio Summary | HTML, JSON, PDF, Excel | Working |
| Performance | HTML, JSON, PDF, Excel | Working |
| Tax Report | HTML, JSON, PDF, Excel | Working |
| Trading Activity | HTML, JSON, PDF, Excel | Working |
| Holdings | HTML, JSON, PDF, Excel | Working |
| Risk | HTML, JSON, PDF, Excel | Working |

### Remaining Enhancements (not critical)

- [x] Native PDF generation using `reportlab` Platypus layout engine — real `%PDF-` binary output (commit `18e6f3a`, Feb 24, 2026)
- [ ] Analysis-specific and Backtest-specific report types
- [ ] Database persistence for report jobs (currently in-memory; lost on server restart)
- [ ] "Export" buttons on Portfolio, Analysis, and Backtest pages (currently only via Reports page)

---

## 15.7 Signals Page — UI Consistency + WhatsApp Integration (NEW FEATURE)

### Problem

1. The Signals page UI is inconsistent with the rest of the platform (different styling, layout, typography)
2. No messaging integration exists — signals are only visible inside the app
3. No way to distribute signals to a group of users
4. No integration with brokerage execution from an external channel

### Requirement

#### 15.7.1 Signals Page UI Consistency

- Apply the same layout structure as other pages: top navigation, left sidebar (if applicable), content area with header + cards
- Use the same typography scale, colour tokens, spacing system, and component library as `/dashboard`, `/analysis`, `/portfolio`
- Signal cards must follow the same card component pattern used elsewhere
- Signal status badges: BUY (green), SELL (red), HOLD (amber) — same colour tokens as analysis recommendation badges

#### 15.7.2 Signal Delivery via WhatsApp

Integrate with **WhatsApp Business API** (via Twilio or Meta Cloud API) to deliver trading signals.

**Configuration (admin-set):**

- WhatsApp Business Account credentials stored in environment variables:
  - `WHATSAPP_PROVIDER=twilio|meta`
  - `WHATSAPP_ACCOUNT_SID` (Twilio) or `WHATSAPP_PHONE_NUMBER_ID` (Meta)
  - `WHATSAPP_AUTH_TOKEN` (Twilio) or `WHATSAPP_ACCESS_TOKEN` (Meta)
  - `WHATSAPP_FROM_NUMBER` — the platform's WhatsApp number

**Signal message format:**

```
🔔 *Strategy Investor Signal*
━━━━━━━━━━━━━━━━━━
📈 *AAPL — BUY*
Strategy: Momentum Growth
Confidence: 87%
Target: $225.00 | Stop: $195.00
━━━━━━━━━━━━━━━━━━
Reply with amount to invest (e.g. *$500*)
or SKIP to ignore this signal.
```

**Reply handling:**

- User replies with a dollar amount (e.g. `$500`) → platform parses it and places a market order via SnapTrade if connected
- User replies `SKIP` → signal marked as dismissed for that user
- User replies `INFO` → platform sends back the full analysis summary
- Unrecognised replies → platform sends: *"Reply with a dollar amount, SKIP, or INFO."*

**Webhook**: Twilio/Meta webhook `POST /api/v1/signals/whatsapp/incoming` (HMAC-verified, no JWT)

#### 15.7.3 Distribution Lists

**Database tables** (new):

```sql
signal_distribution_lists (
    id UUID PRIMARY KEY,
    owner_user_id INTEGER FK users,
    name VARCHAR(100),
    description TEXT,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
)

signal_distribution_members (
    id UUID PRIMARY KEY,
    list_id UUID FK signal_distribution_lists,
    name VARCHAR(100),
    whatsapp_number VARCHAR(20),  -- E.164 format e.g. +447700900000
    email VARCHAR(255) NULLABLE,
    is_active BOOLEAN DEFAULT true,
    snaptrade_connected BOOLEAN DEFAULT false,
    created_at TIMESTAMP
)

signal_sends (
    id UUID PRIMARY KEY,
    signal_id INTEGER FK signals,
    list_id UUID FK signal_distribution_lists,
    member_id UUID FK signal_distribution_members,
    channel VARCHAR(20),  -- whatsapp | email | in_app
    sent_at TIMESTAMP,
    delivered BOOLEAN,
    reply_received TEXT NULLABLE,
    order_placed BOOLEAN DEFAULT false,
    order_id VARCHAR(100) NULLABLE
)
```

**Admin UI** (on `/admin` → Signals tab):

- Create / edit / delete distribution lists
- Add members by WhatsApp number + name
- Send test signal to a list
- View send history and delivery stats

**User UI** (`/signals`):

- Toggle: "Send signals to my distribution list"
- Select which list(s) to broadcast to
- Manual "Send Now" button per signal

#### 15.7.4 Trade Execution from WhatsApp

If a distribution list member has SnapTrade connected (tracked via `snaptrade_connected` flag):

1. Member replies with dollar amount → backend looks up their SnapTrade connection
2. Platform calculates share quantity based on current market price
3. Order confirmation message sent back: *"Buy 2.3 shares of AAPL at ~$216 = $497. Reply CONFIRM or CANCEL."*
4. On `CONFIRM`: SnapTrade order placed, member notified with order ID
5. On `CANCEL` or no reply within 5 minutes: order cancelled, member notified

**Compliance note**: The platform must include regulatory disclaimers in the first WhatsApp message to any new member. This is flagged for ComplianceAgent review before deployment.

### Acceptance Criteria

- [ ] Signals page matches visual style of Dashboard and Portfolio pages
- [ ] WhatsApp message sent when a BUY/SELL signal is generated and distribution list is active
- [ ] Reply parsing correctly handles dollar amounts, SKIP, and INFO
- [ ] Distribution list CRUD works in admin panel
- [ ] Members with SnapTrade connected can confirm a trade via WhatsApp reply
- [ ] `POST /api/v1/signals/whatsapp/incoming` webhook verified with HMAC
- [ ] All WhatsApp credentials stored in environment variables, never in DB or code

---

## 15.8 Admin Panel — Access Fix + Cost Dashboard (BUG + NEW FEATURE)

### 15.8.1 Admin Panel Not Visible to Super Admin (BUG)

#### Problem

A user with `super_admin` role cannot see or access the `/admin` page. The page either does not appear in navigation or returns a 403.

#### Root Causes to Investigate

- The admin navigation guard may check for `role === 'admin'` instead of `role === 'super_admin' OR role === 'admin'`
- The `/admin` page may use a different auth check than the backend RBAC
- The `require_admin` FastAPI dependency may not accept `super_admin` as a valid role
- The frontend `useAuth` hook may not correctly expose the `role` field after login

#### Requirement

- `super_admin` must have full access to all admin panel sections — they are the highest privilege role
- `admin` must have access to all sections except user role management and system config
- RBAC check: any user with role in `{super_admin, admin}` can access `/admin`
- The admin link must appear in navigation for these roles
- Backend `require_admin` dependency must accept both roles

#### Acceptance Criteria

- [ ] Logging in as super_admin shows the Admin link in navigation
- [ ] Navigating to `/admin` with super_admin role shows the full admin panel
- [ ] Backend `require_admin` returns 200 for super_admin-authenticated requests
- [ ] No 403 errors for super_admin on any `/api/v1/admin/*` endpoint

---

### 15.8.2 Cost Dashboard (NEW FEATURE)

#### Requirement

Add a **Cost Dashboard** section to the Admin panel (`/admin/costs` or a tab on `/admin`).

The dashboard shows real-time and historical spend broken down by service provider.

**Data Provider Costs:**

| Provider | Cost Source | Display |
|---------|------------|---------|
| FMP (Financial Modeling Prep) | API call count × estimated cost per call | Daily/monthly calls, estimated USD spend |
| Polygon.io | API call count | Daily/monthly calls |
| Tiingo | API call count | Daily/monthly calls |
| yfinance | Free — show call volume only | |

**AI Provider Costs:**

| Provider | Cost Source | Display |
|---------|------------|---------|
| Gemini (Primary) | Token count × pricing | Input/output tokens, USD cost |
| Anthropic Claude (Secondary) | Token count × pricing (from `ai_provider_costs` table) | Input/output tokens, USD cost |
| Grok (Tertiary) | Token count × pricing | Input/output tokens, USD cost |
| SDLC Agents | Opus + Sonnet token usage from `sdlc_agent_runs` | Per-run cost, monthly total |

**SnapTrade Costs:**

- Monthly subscription cost (fixed, configurable in admin)
- Number of connected brokers
- Number of orders placed this month

**Revenue Summary:**

- Active subscriptions by tier (Free/Starter/Pro/Enterprise) with MRR calculation
- Credits purchased this month
- Total revenue vs total API cost = **net margin estimate**

**Implementation:**

- New DB table: `api_cost_tracking` (`id`, `provider`, `call_type`, `tokens_in`, `tokens_out`, `calls`, `estimated_cost_usd`, `recorded_at`)
- All data providers log calls to this table via a lightweight middleware call
- AI services log token usage to this table (already partially tracked in `sdlc_agent_runs` for SDLC)
- Dashboard queries aggregate this table with date range filters: Today, 7 days, 30 days, Custom
- Chart: stacked bar chart of daily costs by provider
- Alert: admin email notification if daily cost exceeds configurable threshold (`ADMIN_COST_ALERT_THRESHOLD_USD`, default $50)

### Acceptance Criteria

- [ ] `/admin` shows a "Costs" tab visible to super_admin and admin roles
- [ ] FMP, Polygon, Tiingo call counts update in real time as API calls are made
- [ ] AI token costs displayed with correct USD values based on current model pricing
- [ ] SDLC agent costs aggregated from `sdlc_agent_runs` table
- [ ] Revenue vs cost net margin visible for the current calendar month
- [ ] Date range filter works for Today, 7 days, 30 days
- [ ] `api_cost_tracking` table created via Alembic migration

---

## 15.9 Credits System — Fix & Validate (BUG)

### Problem

The credits system is not working correctly. Users may be charged the wrong number of credits, or credit deductions may not occur at all, or balances may be inaccurate.

### Root Causes to Investigate

- `require_credits()` dependency may not be called on all endpoints that should consume credits
- Credit deduction may succeed but the balance update may not persist (transaction not committed)
- The `UNLIMITED_TIERS` set may not correctly exclude `super_admin` from all credit checks
- `credit_costs.py` constants may not match what's actually being deducted in the service layer
- Credit purchase flow via Stripe may not be correctly incrementing the balance on webhook receipt
- The frontend credit balance display may not refresh after a deduction (stale React Query cache)
- Monthly credit allocation (top-up for subscribed users) may not be running or may be adding incorrect amounts

### Requirement

- Every endpoint that consumes credits must call `require_credits(N)` as a FastAPI dependency
- Credit deduction must be atomic with the operation (if the operation fails, credits are refunded)
- `super_admin` and `enterprise` tier users must never be charged credits
- The frontend must show the updated credit balance within 5 seconds of any deduction
- Monthly credit top-up Celery task must run on the 1st of each month and add the correct tier allocation
- A full audit trail of every credit deduction must be stored in `credit_transactions` table (create if missing)
- Stripe webhook handler for `invoice.paid` and `checkout.session.completed` must correctly increment credit balance on subscription activation

### Credit Cost Audit

All endpoints must be audited against `credit_costs.py` and the documented costs in §16.7. Any discrepancy is a bug.

### Acceptance Criteria

- [ ] Free tier user cannot run deep analysis without having 20 credits available
- [ ] Successful analysis deducts exactly the documented credit amount
- [ ] Failed analysis (API error) refunds credits within the same transaction
- [ ] super_admin user runs analysis with zero credit deduction
- [ ] Frontend balance updates without requiring a page refresh
- [ ] `credit_transactions` table has one row per deduction/refund/purchase/top-up
- [ ] Celery monthly top-up task adds correct credits on the 1st of each month for Starter (500), Professional (2000), Enterprise (∞)

---

## 15.10 Portfolio Allocation — Agent-Driven Ticker Selection (BUG + ENHANCEMENT)

### Problem

Portfolio allocation does not correctly use the AI agent pipeline to populate tickers that fit each strategy. Users see either empty allocation panels or pre-filled tickers that do not match the selected strategy's criteria.

### Root Causes to Investigate

- `AssetFinderAgent` may not be invoked when a user selects a strategy in the explorer
- The alignment refresh job may not have run or may have run with incorrect filter criteria
- `stock_strategy_alignments` table may have stale or empty data for the strategy
- The API endpoint for fetching aligned stocks for a strategy may be returning empty results
- The frontend may be showing paper trading positions instead of strategy-recommended stocks

### Requirement

#### Flow: Strategy → Allocation

When a user selects a strategy on the Strategy Explorer:

1. **Immediately**: Show the pre-computed top aligned stocks from `stock_strategy_alignments` (already seeded weekly by the batch job)
2. **On-demand "Refresh" button**: Trigger `AssetFinderAgent` in real time to re-screen stocks for this strategy using the current market data — returns updated top 20 candidates
3. **Allocation step**: User sees the aligned stocks with their alignment scores and can allocate capital using sliders
4. The allocation sliders must reflect the **recommended weights** from the Black-Litterman optimizer as default starting positions (user can override)

#### Weekly Batch Job

- Celery beat: Sunday 02:00 UTC
- Runs `AssetFinderAgent` for all 87 strategies against the configured universe (SP100 default)
- Stores results in `stock_strategy_alignments` with updated `alignment_score` and `criteria_matched`
- Job must complete within 2 hours (timeout enforced)
- Job status visible in Admin panel (last run time, success/failure, stocks updated count)

#### Real-Time Screen (on-demand)

- Endpoint: `POST /api/v1/strategies/{id}/refresh-alignments`
- Credit cost: 10 credits
- Triggers `AssetFinderAgent` for that single strategy
- Returns top 20 stocks within 60 seconds (stream progress via WebSocket or polling)
- Updates `stock_strategy_alignments` for this strategy

#### Allocation Weights

- Default weights: equal weight across top 10 aligned stocks
- Suggested weights: output from Black-Litterman optimizer (based on strategy risk profile and alignment scores)
- User override: sliders allow free adjustment (must sum to 100%)
- "Reset to Suggested" button restores optimizer weights

### Acceptance Criteria

- [ ] Selecting any of the 87 strategies shows at least 5 aligned stocks
- [ ] Stocks shown match the strategy's documented filter criteria (e.g., Value: PE < 15)
- [ ] "Refresh" button triggers real-time screen and updates results within 60 seconds
- [ ] Allocation sliders show suggested weights from Black-Litterman optimizer
- [ ] Weekly batch job completes without errors (verified in Admin panel)
- [ ] `stock_strategy_alignments` has records for all 87 strategies after batch run
- [ ] Empty state shows "No aligned stocks found — try refreshing" with Refresh button

---

## Summary Table

| # | Feature | Type | Priority |
|---|---------|------|----------|
| 15.1 | Strategy Explorer consolidation (remove Finder) | UX / cleanup | High |
| 15.2 | Backtesting — fix broken functionality | Bug | Critical |
| 15.3 | Charts — rework to Simple/Expert only | UX / Phase K | High |
| 15.4 | Ticker search bar + icon layout | UX | Medium |
| 15.5 | Strategy detail — origin story + books | Content / UX | Medium |
| 15.6 | ~~Reports — fix broken functionality~~ | ~~Bug~~ | ~~Critical~~ DONE |
| 15.7 | Signals — UI consistency + WhatsApp integration | New Feature | High |
| 15.8a | Admin panel — super_admin access fix | Bug | Critical |
| 15.8b | Admin — cost dashboard | New Feature | High |
| 15.9 | Credits system — fix & validate | Bug | Critical |
| 15.10 | Portfolio allocation — agent-driven ticker selection | Bug / Enhancement | Critical |

---

**Document Version:** 7.2.0
**Created:** February 19, 2026
**Last Updated:** February 19, 2026
**Maintainer:** Strategy Investor Team
