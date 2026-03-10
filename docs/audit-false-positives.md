# Audit False Positives

Documented false positives from the 24-phase codebase audit (`scripts/audit/run_audit.py`), identified during remediation in March 2026.

## 1. "42 services creating DB sessions directly"

**Phase:** Architecture
**Severity:** P2
**Actual status:** False positive

The audit flags `SessionLocal()` calls. However, these are the correct pattern for background tasks (Celery workers, cron jobs) which cannot use FastAPI's dependency injection. The `get_db_session()` helper in `src/database/connection.py` is the sanctioned pattern outside of request context.

## 2. "1 unpinned dependency"

**Phase:** Security
**Severity:** P2
**Actual status:** False positive

The audit regex matched a comment line in `requirements.txt`, not an actual dependency specification.

## 3. "6 routes without authentication"

**Phase:** Security
**Severity:** P2
**Actual status:** False positive (4 of 6)

Four routes are intentionally public:
- `/api/content/*` — public content endpoints
- `/api/currency/rates` — public exchange rate data
- `/api/snaptrade/webhook` — broker webhook (authenticated via HMAC signature)
- Health check endpoint

Two routes were verified to already have `require_admin` dependency.

## 4. "6 form inputs missing labels"

**Phase:** Accessibility
**Severity:** P3
**Actual status:** False positive (5 of 6)

The audit only checks for `<label>` elements. Five of the six flagged inputs use `aria-label` attributes instead, which is equally valid for accessibility. Only CommandPalette's search input was genuinely missing — fixed in Batch 5A.

## 5. "47 sensitive data in logs"

**Phase:** Security
**Severity:** P1
**Actual status:** Partially false positive (~37 of 47)

The audit flags any log line containing `user_id`, `email`, or `token`. However:
- Logging `user.id` (numeric) is standard practice for request tracing
- Logging `JTI[:8]` (truncated JWT ID) is safe for session correlation
- ~10 genuine PII leaks were fixed in Batch 1C with `SensitiveDataFilter`

## 6. "647 deferred imports"

**Phase:** Code Quality
**Severity:** P4
**Actual status:** False positive (by design)

Deferred imports are a deliberate startup-performance optimization. Importing heavy libraries (numpy, pandas, scipy) at module level would add ~3 seconds to cold start. This pattern is documented in CLAUDE.md.

## 7. "1 dangerouslySetInnerHTML usage"

**Phase:** Security
**Severity:** P4
**Actual status:** False positive

The single usage already sanitizes input via `escapeHtml()` before injection. This is the correct pattern for rendering user-controlled content safely.
