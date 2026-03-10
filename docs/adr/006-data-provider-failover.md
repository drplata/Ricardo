# ADR-006: Financial Data Provider Failover

**Date:** October 2025
**Status:** Accepted

## Context

The platform retrieves financial data (stock fundamentals, prices, ratios) from external providers. Initial implementation used only a single provider, creating a single point of failure. Key challenges:

1. **Rate limiting** — free-tier providers impose strict daily/minute limits
2. **Data gaps** — no single provider covers all markets, sectors, and data fields
3. **Stale data risk** — provider outages could serve hours-old cached data without warning
4. **Schema differences** — each provider returns data in different formats

Providers evaluated:
- **FMP (Financial Modeling Prep)** — comprehensive fundamentals, paid tiers
- **yfinance** — free, broad coverage, unofficial API (scraping risk)
- **Tiingo** — reliable, limited free tier
- **Polygon.io** — real-time, US-focused

## Decision

Implement a **multi-provider data layer** with the following design:

1. **Primary/fallback architecture** — configurable primary provider per data type, with automatic fallback
2. **Database-driven field mapping** — provider-specific field names mapped to canonical schema in `provider_field_mappings` table (see ADR-007)
3. **Data validation layer** — all provider responses validated before caching (NaN, Inf, negative prices, extreme values)
4. **Merge strategy** — when primary returns partial data, supplement from fallback provider
5. **Cache with TTL jitter** — prevent thundering herd on cache expiration (±10% jitter)
6. **Singleflight pattern** — deduplicate concurrent requests for the same ticker

Default configuration: **FMP (primary) → yfinance (fallback)**

## Consequences

### Positive
- Near-zero data downtime — provider outages handled transparently
- Better data completeness — merge fills gaps from multiple sources
- Validated data — corrupt/anomalous values caught before reaching portfolio engine
- Cache stampede prevention — singleflight + jitter eliminate thundering herd

### Negative
- Data freshness varies between providers (FMP: real-time, yfinance: 15min delay)
- Merged data may have subtle inconsistencies (different calculation methodologies)
- Field mapping table requires maintenance when providers change their APIs
- More complex debugging — must check which provider served each data point

### Key Files
- `src/services/data_providers.py` — multi-provider orchestration with failover
- `src/core/data_validation.py` — validation rules for financial data
- `src/core/cache.py` — TTL jitter + Singleflight implementation
- `data/schemas/provider_field_mappings.py` — canonical field mapping
