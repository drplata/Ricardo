# ADR-007: Database-Driven Field Mapping

**Date:** November 2025
**Status:** Accepted

## Context

Financial data providers each use different field names for the same concepts:

| Canonical         | FMP                   | yfinance              |
|-------------------|-----------------------|-----------------------|
| `market_cap`      | `mktCap`              | `marketCap`           |
| `pe_ratio`        | `peRatio`             | `trailingPE`          |
| `dividend_yield`  | `dividendYielTTM`     | `dividendYield`       |
| `revenue`         | `revenue`             | `totalRevenue`        |
| `profit_margin`   | `netProfitMargin`     | `profitMargins`       |

Hardcoding these mappings in Python code had multiple problems:

1. **Deployment required** — any field name change by a provider required a code deployment
2. **Scattered logic** — mapping logic was spread across multiple service files
3. **No versioning** — impossible to roll back a bad mapping without reverting code
4. **No audit trail** — no record of when/why a mapping changed

## Decision

Store all provider field mappings in a **`provider_field_mappings` database table**:

```
provider_field_mappings:
  id            SERIAL PRIMARY KEY
  provider      VARCHAR(50)       -- 'fmp', 'yfinance', 'tiingo'
  canonical     VARCHAR(100)      -- our internal field name
  provider_key  VARCHAR(100)      -- provider's field name
  transform     VARCHAR(50)       -- optional: 'multiply_100', 'divide_1000'
  is_active     BOOLEAN DEFAULT TRUE
  updated_at    TIMESTAMP
```

Key behaviors:
1. Mappings loaded and cached on startup (5-minute refresh)
2. Admin endpoint to update mappings without redeployment
3. Alembic migration seeds initial mappings from `data/schemas/provider_field_mappings.py`
4. Inactive mappings preserved for audit trail

## Consequences

### Positive
- Zero-downtime mapping updates — change a field name via admin API, no deploy needed
- Single source of truth — all mappings in one table, not scattered across files
- Audit trail — `updated_at` + database history track all changes
- Easy to onboard new providers — add rows, no code changes
- Transform column handles unit conversions (e.g., percentages)

### Negative
- Database dependency — if DB is down, mappings can't refresh (mitigated by in-memory cache)
- Slight startup latency — must load mappings before first data request
- Admin must understand provider APIs to create correct mappings
- Migration complexity — schema changes to the mapping table itself need careful handling

### Key Files
- `data/schemas/provider_field_mappings.py` — seed data and canonical schema definition
- `src/services/data_providers.py` — loads and applies mappings at runtime
- `migrations/versions/` — Alembic migration creating the table
- `src/api/routes/admin.py` — admin CRUD endpoints for mappings
