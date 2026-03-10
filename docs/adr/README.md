# Architecture Decision Records

This directory contains Architecture Decision Records (ADRs) for the Strategy Investor platform.

ADRs document the key architectural choices made during development, along with their context, rationale, and consequences. They serve as a permanent record for future developers.

## Index

| # | Title | Date | Status |
|---|-------|------|--------|
| 001 | [Use FastAPI over Django](001-fastapi-over-django.md) | 2025-06 | Accepted |
| 002 | [Remove Alpaca broker integration](002-remove-alpaca-integration.md) | 2025-11 | Accepted |
| 003 | [Static export for frontend hosting](003-static-export-frontend.md) | 2025-08 | Accepted |
| 004 | [Multi-provider AI failover chain](004-multi-provider-ai-chain.md) | 2025-09 | Accepted |
| 005 | [Unified error handling system](005-unified-error-system.md) | 2026-01 | Accepted |
| 006 | [Financial data provider failover](006-data-provider-failover.md) | 2025-10 | Accepted |
| 007 | [Database-driven field mapping](007-db-driven-field-mapping.md) | 2025-12 | Accepted |
| 008 | [Keep Python over Julia](008-keep-python-over-julia.md) | 2026-01 | Accepted |

## ADR Template

New ADRs should follow the format in each file:
- **Status:** Proposed / Accepted / Superseded / Deprecated
- **Context:** What is the issue?
- **Decision:** What did we decide?
- **Consequences:** What becomes easier or harder?
