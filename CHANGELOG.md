# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [5.8.1] — 2026-03-08

### Added
- **Audit system round 2**: 47+ new checks across 11 phases (script grew 4,595 → 5,194 lines)
  - Phase 2 (Architecture): route cross-imports, deeply nested files, services creating DB sessions directly
  - Phase 3 (Code Quality): `# type: ignore` abuse, blanket `# noqa`, magic numbers, unused imports via ruff
  - Phase 4 (Security): `subprocess shell=True` detection, sensitive data in log messages, open redirect patterns
  - Phase 5 (API Contracts): deprecated endpoints, GET mutations, missing `response_model`, POST without 201
  - Phase 8 (Accessibility): focus indicator removal, missing `autoComplete`, `prefers-reduced-motion` check
  - Phase 9 (Performance): font-display swap, sync localStorage in render, inline arrow fn props, React.memo, next/font
  - Phase 10 (Financial): unguarded divisions in financial code, large exponent overflow risk
  - Phase 12 (Infrastructure): systemd restart policy, fail2ban, NGINX rate limiting/gzip, kernel tuning
  - Phase 13 (Sentry): breadcrumb config, performance sampling, exception handler middleware
  - Phase 15 (Documentation): runbook/incident docs, broken doc links, inline comment density
  - Phase 19 (Testing): assertion quality, test isolation, conftest coverage, frontend test coverage
  - Phase 20 (CI/CD Deep): CODEOWNERS, PR template, Dependabot/Renovate, SAST integration
  - Phase 22 (SEO): meta description quality, favicon check, noindex on authenticated pages
- Zone-level CLAUDE.md files for `src/api/`, `src/database/`, `src/models/`, `src/services/`

### Changed
- Audit findings: 63 → 82 (+19 newly detected issues), health score: 79% → 70% (more checks = more findings)
- Audit severity breakdown: 0 P0, 2 P1 (+1), 9 P2 (+2), 39 P3 (+10), 32 P4 (+6)

## [5.8.0] — 2026-03-05

### Added
- KLineChart interactive drawing canvas for advanced chart annotations
- Dashboard widget grid with drag-drop customization (Batch 6)
- Analysis page tab redesign — extracted 5 tab components (Batch 4)
- Asset class coverage audit + heatmap stale-while-revalidate caching
- ADR-009: utility module architecture documentation (cache, resilience, rate-limiter)

### Changed
- **Schema split**: monolithic `src/api/schemas.py` (1,209 lines, 89 classes) refactored into 16 domain-specific modules under `src/api/schemas/` (`base_schemas.py`, `user_schemas.py`, `trade_schemas.py`, `portfolio_schemas.py`, `strategy_schemas.py`, `market_schemas.py`, `analysis_response_schemas.py`, `billing_schemas.py`, and more)
- Upgraded lightweight-charts v4 → v5 for charting
- Admin panel: circuit breaker labels changed from raw states (`closed`/`open`/`half_open`) to user-friendly labels (`HEALTHY`/`DOWN`/`RECOVERING`)
- Workspace root cleanup: consolidated 52 loose files into organized `archive/` directory
- Updated all doc references from `schemas.py` to `schemas/` package

### Fixed
- Watchlist 500 errors, billing schema validation, route-level caching, merge migrations
- Nginx CSP: added Sentry ingest domain to `connect-src` directive
- Admin panel test assertions aligned with new HEALTHY/DOWN labels (CI fix)
- `SubscriptionTier` enum corrected (BASIC/PREMIUM → STARTER matching DB values)

## [5.7.1] — 2026-02-18

### Added
- Comprehensive Playwright E2E test suite: 99 tests across 8 spec files (94 pass, 5 graceful skips for prod-only endpoints)
- E2E coverage: public pages, auth flows, authenticated pages (27 routes), navigation, user flows, API integration, critical paths, smoke tests
- Shared auth fixture with module-level token caching to avoid production rate limits (5 req/min on auth)
- CSS fix to hide TradingView lightweight-charts watermark/branding on advanced charts
- CI: "Seed E2E test user" step — registers user via API, verifies email directly in DB (CI has no SMTP), smoke-checks login before running E2E tests
- `frontend/.env.local.example` template for local E2E credentials
- `dotenv` loaded in `playwright.config.ts` so `frontend/.env.local` is read automatically

### Changed
- E2E auth fixtures (`auth.ts`, `auth-flows.spec.ts`) now require env vars — no hardcoded credential fallbacks
- `TEST_USER.full_name` and `.username` configurable via `E2E_USER_NAME` / `E2E_USER_USERNAME` env vars

### Security
- Removed hardcoded admin email/password from E2E source files (previously committed as plaintext fallback defaults)
- Full codebase audit: removed 133 lines of dead code across 21 files (14 frontend pages, 4 components, 1 backend service)
- Frontend: removed ~50 unused Phosphor icon imports, dead interfaces (`AiProviderConfig`, `SRLevel`), unused state variables, stale React hooks
- Backend: eliminated unnecessary DB session acquisition in `data_provider_router` health log method

### Fixed
- Null-safety guards in strategy-explorer for `.toFixed()`, `.replace()`, `.slice()` on potentially undefined values
- Strategy-explorer risk badge mismatch: backend sends `suitability_score`, not `match_score`
- Strategy recommendations API return type corrected in `api.ts`
- Signals + Analysis pages: null-safe rendering for backend response shapes
- Reports endpoint: return `formats` as string array to match frontend expectation
- News page: pass category filter to backend API correctly

## [5.7.0] — 2026-02-18

### Added
- GDPR account deletion service (`src/services/gdpr_deletion_service.py`) — cascading user data deletion with audit trail, Stripe subscription cancellation, and Signal cleanup
- GDPR deletion tests — 10 tests covering service logic and endpoint behavior
- Alembic migration 020 — Signal FK `ondelete=CASCADE` + 19 Float→Numeric monetary column conversions
- i18n keys expanded to 632 per locale (was 489) across all 5 languages (EN/ES/FR/DE/PT)
- i18n wired to 10 additional pages: login, register, reset-password, verify-email, pricing, features, support, leaderboard, landing, forgot-password

### Changed
- 19 monetary Float columns converted to Numeric(14,4) across 6 model files (signal_models, models, community_models, ops_models, ai_models)
- Signal FK columns (`leader_user_id`, `follower_user_id`) now have `ondelete="CASCADE"`
- GDPR delete endpoint upgraded from stub (202 ACCEPTED) to full implementation (200 OK with cascading deletion)
- Frontend test files updated with i18n mock pattern for all newly-wired pages

### Fixed
- Frontend test assertions updated to match i18n key-based rendering (7 test suites, 108 assertions)

## [5.6.0] — 2026-02-17

### Added
- Financial data validation layer (`src/core/data_validation.py`) — validates price, volume, ratios, margins, dividends with configurable thresholds
- AI pipeline hardening — prompt injection defense, financial reasonableness validation, context window management in `UnifiedAIService`
- JSON structured log rotation with 7-day retention (`src/config/log_rotation.py`)
- Trace grep script for production log search (`scripts/trace_grep.sh`)
- 7 Architecture Decision Records (ADR 001–007) documenting key design choices
- API consumer guide (`docs/api_consumer_guide.md`) with curl examples for all major endpoints
- End-user guide (`docs/user_guide.md`) covering account creation through portfolio management
- Playwright E2E smoke tests for critical paths (`frontend/e2e/critical-paths.spec.ts`)
- Mutation testing config (`setup.cfg`) for mutmut

### Changed
- Cache layer upgraded with TTL jitter (±20%) and singleflight deduplication to prevent thundering herd
- Data provider pipeline wired to validation layer — all market data validated before caching
- Prometheus metrics endpoint corrected to `/metrics` (was misconfigured as `/api/v1/health/metrics` in CI)
- Documentation restructured: archived old audit reports, merged consolidation docs, converted Julia evaluation to ADR-008, removed superseded textbook docs

### Fixed
- Ruff lint violations: import order (I001), unused imports (F401), function complexity (C901) in `data_validation.py` and `unified_ai_service.py`
- 30 markdown lint warnings across 7 documentation files (MD036, MD049, MD034, MD029, MD038, MD056)
- Integration monitor test: updated monitored packages count after Streamlit removal
- Plaintext SSH credentials removed from `docs/NEW_CHAT_PROMPT.md`

### Security
- AI prompt injection defense: input sanitization, role separation enforcement, output validation
- Financial reasonableness checks on AI-generated target prices, P/E ratios, and confidence scores

## [5.5.0] — 2026-02-14

### Added
- Unified `TickerSearch` shared component (`frontend/src/components/TickerSearch.tsx`) with auto-suggest, popular stocks quick-picks, and asset type filter.
- Asset type filter panel: Stocks, ETFs, Options, Crypto, Forex.
- Popular stocks quick-picks: AAPL, MSFT, GOOGL, AMZN, NVDA, META, TSLA, JPM.
- Auto-suggest dropdown via `marketApi.search()` with keyboard support (Enter/Escape) and click-outside-close.
- News AI Signals page: auto-suggest for signal ticker search.
- `MarketService.search()`: 3-layer ticker search — local universe (<1ms), FMP API fallback (~400ms), Redis 24h cache (<1ms repeat).
- `FMPClient.search()`: FMP Stable `search-symbol` + `search-name` endpoints.
- Local ticker universe: 164 tickers loaded from `data/universes/*.json` into memory on first search.

### Fixed
- AI Signal DB error: `recorded_at` → `created_at` column name in `LLMProviderHealthLog`.
- Alert conditions using wrong comparison operators.
- **Ticker search 500 error**: `MarketService.search()` method did not exist — every search threw `AttributeError` (Sentry STRATEGY-INVESTOR-API-N/P, 16 events).
- **Password reset broken**: Frontend called `/auth/forgot-password` and `/auth/reset-password` but backend routes are `/auth/password/reset-request` and `/auth/password/reset-confirm`. Fixed in `api.ts`.
- Mobile responsiveness: Analysis page `grid-cols-4` → `grid-cols-2 sm:grid-cols-4` (Key Statistics + Valuation Models grids), `AllocationDonut` flex-wrap for narrow screens, portfolios strategy-plan table `overflow-hidden` → `overflow-x-auto`.

### Added
- Uptime health check (`/usr/local/bin/healthcheck.sh`): pings API `/health` + frontend every 5 min via cron, email alert to admin on failure.
- Cron-compatible scheduled task runner (`scripts/run_scheduled_task.py`): runs Celery-defined compliance tasks without Celery worker.
- 4 new cron jobs: stale recommendation purge (daily 1AM), audit log cleanup (weekly Sun 3AM), compliance report (weekly Mon 6AM), suitability reassessment (monthly 1st 7AM).

### Changed
- 8 pages refactored from inline ticker search to shared `TickerSearch` component: Analysis, Options, Trading, Advanced Analytics, Watchlist, News Signals, News Alert Modal, Alerts.
- Removed duplicated `POPULAR_STOCKS` / `TOP_SHARES` constants from individual pages.
- Search endpoint (`GET /market/search`) no longer costs credits (was 1 credit per keystroke).
- TickerSearch component: 300ms debounce added to prevent per-keystroke API calls.

## [5.4.0] — 2026-02-14

### Added
- Branded sidebar navigation with 6 collapsible groups: Pulse, Playbooks, Intelligence, Wealth, Academy, System.
- German (`de.json`) and Portuguese (`pt.json`) translations — 421 keys each.
- French locale registered in i18n system (was on disk but unused).
- 5 supported languages: EN, ES, FR, DE, PT.
- Auto-expand for active navigation group on route change.

### Fixed
- Billing crash: `TypeError: can't compare offset-naive and offset-aware datetimes` — normalize to UTC.
- Reports API URL mismatch (`/reports/generate` → `/reports`) and unauthenticated download.
- Crypto page: no error handling — added `isError`, retry button, `staleTime`.
- Tax page: non-functional download buttons removed, status messages added.
- Options Hub: ticker selection crash on `null`/`0` price — fallback chain added.
- API Keys: PATCH vs PUT method mismatch with backend.
- Language selector: z-index overlap with sidebar, insufficient spacing.

### Changed
- Navigation redesigned from 22 flat items to 6 branded collapsible groups.
- i18n `SUPPORTED_LOCALES` expanded from 2 to 5 languages.

## [5.3.0] — 2026-02-13

### Added
- Async sleep alternatives (`async_acquire`, `async_retry`, `async_wait_if_needed`) to avoid blocking the event loop.
- `joinedload(Subscription.tier)` in billing service to eliminate N+1 queries.
- Comprehensive 15-section audit report (`docs/AUDIT_REPORT_2026-02-13.md`).
- Reusable audit template (`docs/AUDIT_PROMPT.md`).
- LICENSE, CHANGELOG, and CONTRIBUTING files.

### Fixed
- `time.sleep()` blocking the async event loop in Gemini streaming fallback.
- Ruff format violation in `claude_service.py`.
- Billing test mocks updated for `joinedload` query chains.

### Changed
- CI/CD upgraded from Python 3.11 to Python 3.13.
- AsyncMock `__aiter__` compatibility fixed for Python 3.13.

## [5.2.0] — 2026-02-05

### Added
- 6,110 tests passing with 0 skipped, ~80% coverage.
- WebSocket tests with `httpx-ws` for `/stream`, `/public`, `/analysis`.
- Property-based testing with Hypothesis.
- `pytest-timeout` to prevent hanging tests in CI.

### Fixed
- 19 previously skipped tests eliminated.
- All billing, webhook, and trading route tests at 96–100% coverage.

## [5.1.0] — 2026-01-29

### Added
- Batch API route coverage tests (509 tests).
- Agent coverage tests for 7 agent files (602 tests).
- Service coverage tests for 6 service files (629 tests).
- Ruff formatting and lint enforcement across `src/` and `tests/`.

### Fixed
- First audit findings: Dockerfile `.env` copy, CORS headers, CSP, HSTS, `.gitignore`.
- Ruff formatting across all source and test files.

## [5.0.0] — 2026-01-15

### Added
- WebSocket deep analysis with real-time progress and technical updates.
- Sentry error tracking integration with FastAPI.
- CI/CD pipeline with GitHub Actions (lint, test, security scan, deploy).
- Response caching for AI operations.
- Database backup script.
- Anthropic prompt caching support.
- TTL-based caching for all agents.

### Changed
- Nginx config updated for Next.js production.
- Dependencies updated to latest versions.

### Fixed
- Migration FK name mismatch.
- CI deployment command timeout.

## [4.5.0] — 2025-12-15

### Added
- Mercury design system redesign for frontend.
- Email verification page.
- Custom SI logo and login validation.

### Changed
- Removed staging environment, simplified deployment.

## [4.2.0] — 2025-11-01

### Added
- FMP primary with yfinance fallback for fundamental/technical analysis.
- AI Committee, valuations, and AI Professor features.
- Public strategy exploration pages.
- Portfolio management and Strategy Explorer.

### Fixed
- TechnicalAnalysis attribute compatibility in AI Committee.

## [4.0.0] — 2025-10-01

### Added
- Initial public release.
- Multi-agent AI robo-advisor with Director → Committee → Specialist hierarchy.
- FastAPI backend with PostgreSQL and Redis.
- Next.js frontend with Tailwind CSS.
- Broker integration via SnapTrade.
- Stripe billing with subscription tiers and compute credits.
