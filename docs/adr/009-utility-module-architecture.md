# ADR-009: Utility Module Architecture — Cache, Resilience, Rate Limiting

**Date:** 2026-03-05
**Status:** Accepted
**Category:** Architecture

## Context

During a codebase audit, several seemingly duplicated utility modules were identified across `src/core/`, `src/utils/`, and `src/services/`. This ADR documents the *intentional* architecture behind each group and clarifies which module to use in each context.

## Decisions

### 1. Resilience (`core/resilience.py` vs `utils/resilience.py`)

| Module | Purpose |
|--------|---------|
| `src/utils/resilience.py` | Low-level implementation of circuit breakers, retry logic, and fallback chains |
| `src/core/resilience.py` | **Façade** — imports and re-exports from `utils/resilience.py` for convenience |

**Rule:** Import from `src.core.resilience` in route/service code. Only import from `src.utils.resilience` if you need a specific internal helper not re-exported by the façade.

### 2. Caching (5 cache-related files)

| Module | Purpose |
|--------|---------|
| `src/core/cache.py` | Central cache manager — Redis connection, `@cached` decorator, TTL management |
| `src/utils/cache_utils.py` | Lightweight helpers (key generation, serialization, cache warming) |
| `src/services/cache_service.py` | High-level business cache operations (bulk invalidation, cache stats for admin) |
| `src/utils/distributed_cache.py` | Multi-node cache coordination (pub/sub invalidation, cache tags) |
| `src/core/cache_warming.py` | Startup cache warming logic (pre-populates hot paths on boot) |

**Rule:** For most service code, use `src.core.cache.cached` decorator. For advanced patterns, use `cache_service`. Avoid direct Redis calls outside these modules.

### 3. Rate Limiting (`core/rate_limiter.py` vs `utils/rate_limiter.py`)

| Module | Purpose |
|--------|---------|
| `src/core/rate_limiter.py` | Production rate limiter used by middleware (Redis-backed, sliding window) |
| `src/utils/rate_limiter.py` | Legacy/unused prototype — **candidate for removal** |

**Rule:** Always use `src.core.rate_limiter`. The utils version is dead code retained only for reference.

## Consequences

- No modules should be merged — they serve distinct purposes
- `src/utils/rate_limiter.py` may be deleted in a future cleanup sprint
- New cache or resilience utilities should be added to the existing module whose scope fits
