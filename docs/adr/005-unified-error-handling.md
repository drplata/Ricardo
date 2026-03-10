# ADR-005: Unified Error Handling System

**Date:** January 2026
**Status:** Accepted

## Context

The platform had inconsistent error handling across API endpoints:

1. **Inconsistent error shapes** — some endpoints returned `{"detail": "..."}`, others returned `{"error": {"message": "...", "code": "..."}}`, and some returned raw 500s
2. **Missing error codes** — clients had to parse English error messages to determine failure type
3. **No correlation** — errors logged server-side were not linked to client-visible error responses
4. **Sensitive data leakage** — stack traces and internal paths occasionally appeared in production responses

## Decision

Create a **unified error envelope** with a centralized exception hierarchy:

```python
# Standard error response shape for ALL endpoints
{
    "error": {
        "code": "PORTFOLIO_NOT_FOUND",      # machine-readable
        "message": "Portfolio not found",    # human-readable
        "details": {},                       # optional context
        "request_id": "req_abc123"           # correlation ID
    }
}
```

Implementation:
1. `AppError` base exception class with error code enum
2. FastAPI exception handlers that catch all `AppError` subclasses
3. Error code enum covering all known failure modes (~30 codes)
4. Request ID middleware injecting `X-Request-ID` header
5. All error responses include the request ID for support correlation

## Consequences

### Positive
- Consistent error shape across all 40+ endpoints
- Clients can switch on error codes instead of parsing messages
- Request ID enables fast log correlation for support tickets
- Sensitive details are filtered out in production mode
- Error codes documented in OpenAPI schema

### Negative
- Required touching every endpoint to use `AppError` subclasses
- Error code enum must be maintained as new features are added
- Legacy clients may need adaptation to the new error shape

### Key Files
- `src/core/errors.py` — `AppError`, error code enum, exception hierarchy
- `src/api/middleware.py` — request ID injection, exception handlers
- `src/api/main.py` — FastAPI exception handler registration
