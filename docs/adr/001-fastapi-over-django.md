# ADR-001: Use FastAPI over Django

**Date:** June 2025
**Status:** Accepted

## Context

We needed a Python web framework for the Strategy Investor API. The primary candidates were:

- **Django + DRF** — battle-tested, ORM included, large ecosystem
- **FastAPI** — modern async, automatic OpenAPI docs, Pydantic validation
- **Flask** — lightweight, familiar, but limited async support

Our requirements favoured:
1. Real-time WebSocket support for live portfolio updates
2. High concurrency for parallel data-provider calls (FMP, Polygon, Tiingo, yfinance)
3. Automatic API documentation for frontend consumption
4. Type safety and request validation

## Decision

We chose **FastAPI** as the backend framework.

## Consequences

### Positive
- Native async/await support — critical for concurrent financial data fetching
- Automatic OpenAPI/Swagger docs from type annotations
- Pydantic v2 request/response validation with zero boilerplate
- WebSocket support built-in (used for live portfolio & AI streaming)
- Dependency injection system (used for auth, pagination, rate limiting)

### Negative
- Smaller ecosystem than Django (fewer plug-and-play admin tools)
- No built-in admin panel — we use custom admin routes instead
- Team needed to learn async patterns and SQLAlchemy (vs Django ORM)
- Some third-party libraries (Stripe, broker SDKs) are sync-only, requiring `asyncio.to_thread()`

### Mitigations
- SQLAlchemy 2.0 provides Django-ORM-like ergonomics with async support
- Alembic handles migrations (equivalent to Django migrations)
- Custom admin endpoints cover the admin panel gap for our use case
