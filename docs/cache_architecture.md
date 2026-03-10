# Cache Architecture

> Three-tier caching strategy with documented responsibilities per layer.

## Overview

```
Request → L1 (process-local, < 1 ms)
      miss ↓
         → L2 (Redis, shared, < 5 ms)
      miss ↓
         → L3 (PostgreSQL, persistent, < 50 ms)
      miss ↓
         → Upstream API call → write-back to applicable tiers
```

## L1 — Process-Local Caches (< 1 ms)

In-memory caches local to each worker process. Not shared across workers.
Best for: hot data that's read many times per second.

| Cache | Module | Type | TTL | Max Size | What it Caches |
|-------|--------|------|-----|----------|----------------|
| `TTLCache` (stock_data) | `src/utils/cache.py` | OrderedDict + TTL | 300 s | 500 | Stock quotes, API responses |
| `TTLCache` (market_data) | `src/utils/cache.py` | OrderedDict + TTL | 60 s | 100 | Real-time market data |
| `MarketService._cache` | `src/services/market_service.py` | dict + TTL | 60 s | 500 | Market quotes, sectors, indices |
| `ClaudeResponseCache` | `src/services/claude_service.py` | OrderedDict + TTL | 3600 s | 500 | Claude API dedup (legacy) |
| `NewsAggregator._cache` | `src/services/news_service.py` | dict + TTL | 300 s | 200 | Aggregated news articles |
| `NotificationsService._price_cache` | `src/services/notifications_service.py` | dict + TTL | 300 s | 1000 | Latest symbol prices for alerts |
| `CurrencyService._rates` | `src/services/currency_service.py` | dict + TTL | 3600 s | ~18 | Exchange rates |
| `FactorModelCache._cache` | `src/models/factor_models.py` | dict (no TTL) | ∞ | 3 | Fama-French factor data (static) |
| `ValuationDataCache._cache` | `src/models/valuation.py` | dict + TTL | 300 s | ∞ | yfinance company data |
| `IntegrationMonitor._cache` | `src/agents/integration_monitor.py` | dict + TTL | 3600 s | ∞ | PyPI package metadata |

### Thread Safety
- `TTLCache` uses `threading.Lock` internally — safe for concurrent access.
- Service-level `dict` caches are protected by the GIL in CPython but rely on
  service-level locks (e.g. `NotificationsService._lock`) where present.

### When to Use L1
- Data that doesn't change within 15–60 seconds
- Hot paths called > 10× per second
- Small payloads (< 100 KB per entry)

---

## L2 — Redis (< 5 ms, shared across workers)

Shared across all API worker processes. Backed by the shared connection pool
at `src/core/redis_pool.py` (20 decoded + 10 raw byte connections).

| Cache | Module | Prefix | TTL | Features |
|-------|--------|--------|-----|----------|
| `CacheService` | `src/core/cache.py` | `si:*` | 300 s default | Decorators, memory fallback, namespace, hit/miss stats |
| `ResponseCache` | `src/core/response_cache.py` | `api_cache:`, `rt_cache:`, `mkt_cache:`, `ai_cache:` | 60–3600 s | zlib compression for > 1 KB, per-endpoint TTL |
| `RedisCache` | `src/utils/redis_cache.py` | `market:`, `analytics:`, `users:` | 300–3600 s | TTLCache fallback, shares pool via `get_redis()` |
| `TokenBlacklistService` | `src/auth/auth_service.py` | (direct Redis ops) | Token-lifetime TTL | Blacklisted JWT tokens |

### Connection Pool
All Redis caches use the shared pool from `src/core/redis_pool.py`.
- **Decoded pool**: 20 connections, 2s timeout — for string operations
- **Raw pool**: 10 connections, 2s timeout — for binary/pickle operations

### When to Use L2
- Data shared across worker processes (user sessions, rate limit counters)
- Cached API responses for multiple concurrent users
- Data > 60 seconds old that should survive worker restarts

---

## L3 — PostgreSQL (persistent, < 50 ms)

Database-backed caches for long-lived, expensive computations.

| Cache | Table | Module | TTL | Notes |
|-------|-------|--------|-----|-------|
| `LLMResponseCache` | `llm_response_cache` | `src/database/ai_models.py` | 1 h – 30 d (per feature) | SHA-256 keyed, hit tracking |
| `FundamentalAnalysisCache` | `fundamental_analysis_cache` | `src/services/fundamental_cache.py` | Event-driven + 90 d max | Full fundamental results per ticker |
| `EarningsCalendarCache` | `earnings_calendar_cache` | `src/services/fundamental_cache.py` | Refreshed on schedule | Earnings dates for refresh scheduling |

### When to Use L3
- LLM/AI responses (expensive: $0.01–$0.10 per call)
- Deep financial analysis (minutes of computation)
- Data that should survive Redis restarts and deploys

---

## Cache Key Conventions

```
L1:  Plain Python keys — typically f"{function}:{ticker}:{params_hash}"
L2:  {prefix}:{namespace}:{key} — e.g. "si:market:AAPL:quote"
L3:  DB primary key or composite (ticker + feature_type + prompt_hash)
```

---

## Invalidation Strategy

| Tier | Strategy | Mechanism |
|------|----------|-----------|
| L1 | TTL-based auto-expiry | Each cache entry has a stored timestamp |
| L2 | TTL-based (Redis EXPIRE) | Entries auto-deleted by Redis |
| L3 | TTL + event-driven | `is_stale()` check on read; `refresh_fundamental_cache` task |

**No cross-tier invalidation** — each tier operates independently.
When data is updated upstream, it propagates naturally as TTLs expire
(L1: seconds → L2: minutes → L3: hours/days).

---

## Monitoring

- `CacheService.get_stats()` — L2 hit/miss ratios
- `TTLCache.stats` — L1 hit/miss ratios per instance
- `LLMResponseCache` — `hit_count`, `access_count` per row
- Sentry performance traces include cache timing

---

## Design Decisions

1. **No write-through between tiers**: Avoids complexity. Each tier is self-contained.
2. **L1 fallback in L2 caches**: `CacheService` and `RedisCache` fall back to
   in-memory if Redis is unavailable — the app degrades gracefully.
3. **Compression in ResponseCache**: zlib for payloads > 1 KB reduces Redis memory.
4. **Shared Redis pool**: All L2 caches share the same connection pool (30 connections).
5. **Max sizes on all L1 caches**: Every in-memory cache is bounded to prevent OOM.
