# API Consumer Guide — Strategy Investor

**Last Updated:** February 2026
**Base URL:** `https://api.strategy-investor.com/api/v1`

---

## Quick Start

### 1. Register an Account

```bash
curl -X POST https://api.strategy-investor.com/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "user@example.com",
    "password": "SecurePass123!",
    "full_name": "Jane Doe"
  }'
```

### 2. Obtain an Access Token

```bash
curl -X POST https://api.strategy-investor.com/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "SecurePass123!"}'
```

Response:
```json
{
  "access_token": "eyJhbGciOiJI...",
  "refresh_token": "eyJhbGciOiJI...",
  "token_type": "bearer",
  "expires_in": 3600
}
```

### 3. Make Authenticated Requests

```bash
curl https://api.strategy-investor.com/api/v1/portfolios \
  -H "Authorization: Bearer eyJhbGciOiJI..."
```

---

## Authentication

### Token Lifecycle

| Token          | Lifetime | Renewal Method                    |
|----------------|----------|-----------------------------------|
| Access token   | 60 min   | `POST /auth/refresh`              |
| Refresh token  | 7 days   | Re-login required after expiry    |

### Refreshing a Token

```bash
curl -X POST /api/v1/auth/refresh \
  -H "Authorization: Bearer <refresh_token>"
```

### Logout (Token Blacklisting)

```bash
curl -X POST /api/v1/auth/logout \
  -H "Authorization: Bearer <access_token>"
```

After logout, both access and refresh tokens are blacklisted via Redis.

### Two-Factor Authentication (2FA)

If 2FA is enabled on the account, login returns a `requires_2fa: true` response. Follow up with:

```bash
curl -X POST /api/v1/auth/verify-2fa \
  -H "Content-Type: application/json" \
  -d '{"code": "123456", "session_token": "..."}'
```

---

## Error Handling

All error responses follow a consistent envelope:

```json
{
  "error": {
    "code": "PORTFOLIO_NOT_FOUND",
    "message": "Portfolio with ID 42 not found",
    "details": {},
    "request_id": "req_abc123def456"
  }
}
```

### Common Error Codes

| Code                     | HTTP Status | Description                           |
|--------------------------|-------------|---------------------------------------|
| `VALIDATION_ERROR`       | 422         | Request body failed Pydantic validation |
| `UNAUTHORIZED`           | 401         | Missing or expired token              |
| `FORBIDDEN`              | 403         | Insufficient permissions              |
| `NOT_FOUND`              | 404         | Resource does not exist               |
| `RATE_LIMITED`            | 429         | Rate limit exceeded                   |
| `PORTFOLIO_NOT_FOUND`    | 404         | Specific portfolio not found          |
| `STRATEGY_NOT_FOUND`     | 404         | Specific strategy not found           |
| `PROVIDER_UNAVAILABLE`   | 503         | All data providers are down           |
| `AI_SERVICE_ERROR`       | 502         | AI provider chain exhausted           |
| `INSUFFICIENT_CREDITS`   | 402         | Not enough billing credits            |
| `DUPLICATE_ENTRY`        | 409         | Resource already exists               |

### Correlation

Every response includes an `X-Request-ID` header. Include this ID in support requests to enable fast log lookup.

---

## Pagination

All list endpoints use offset-based pagination:

```
GET /api/v1/strategies?page=1&page_size=20
```

Response:
```json
{
  "items": [...],
  "total": 87,
  "page": 1,
  "page_size": 20,
  "pages": 5
}
```

| Parameter   | Default | Max  | Description              |
|-------------|---------|------|--------------------------|
| `page`      | 1       | —    | 1-indexed page number    |
| `page_size` | 20      | 100  | Items per page           |

---

## Rate Limits

| Endpoint Group    | Limit              | Scope    |
|-------------------|---------------------|----------|
| General API       | 60 req/min         | Per user |
| Auth (login)      | 5 req/min          | Per IP   |
| AI Analysis       | 10 req/min         | Per user |
| WebSocket         | 5 connections      | Per user |

Rate limit state is communicated via response headers:

```
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 42
X-RateLimit-Reset: 1709312400
```

When rate-limited, the API returns HTTP 429 with a `Retry-After` header in seconds.

---

## WebSocket Connection

Real-time updates are available via WebSocket:

```javascript
const ws = new WebSocket(
  'wss://api.strategy-investor.com/api/v1/ws?token=<access_token>'
);

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  // data.type: 'price_update' | 'portfolio_alert' | 'news_signal'
};
```

### Message Types

| Type              | Description                              |
|-------------------|------------------------------------------|
| `price_update`    | Real-time price changes for watched stocks |
| `portfolio_alert` | Rebalancing or risk threshold alerts     |
| `news_signal`     | AI-detected sentiment shifts             |
| `order_update`    | Paper/live trade execution updates       |

---

## Common Workflows

### Create a Portfolio and Add Positions

```bash
# 1. Create portfolio
curl -X POST /api/v1/portfolios \
  -H "Authorization: Bearer <token>" \
  -d '{"name": "Growth Portfolio", "strategy_id": 3}'

# 2. Add positions
curl -X POST /api/v1/portfolios/1/positions \
  -H "Authorization: Bearer <token>" \
  -d '{"ticker": "AAPL", "shares": 10, "purchase_price": 178.50}'
```

### Run AI Analysis on a Stock

```bash
curl -X POST /api/v1/analysis/deep \
  -H "Authorization: Bearer <token>" \
  -d '{"ticker": "MSFT", "analysis_type": "comprehensive"}'
```

This triggers a multi-agent pipeline (fundamental + technical + sentiment) and returns a structured analysis with confidence scores.

### AI Committee Debate

```bash
curl -X POST /api/v1/committee/debate \
  -H "Authorization: Bearer <token>" \
  -d '{"ticker": "TSLA", "question": "Is TSLA a good long-term investment?"}'
```

Multiple AI agents debate the investment thesis and return a consensus recommendation.

---

## SDKs and Tools

- **Interactive Docs:** [Swagger UI](https://api.strategy-investor.com/docs)
- **OpenAPI Spec:** [JSON](https://api.strategy-investor.com/openapi.json)
- **Postman Collection:** Import the OpenAPI spec into Postman for quick testing

---

## Environment Variables for Self-Hosting

If running the API locally for development, see the [Deployment Guide](DEPLOYMENT.md) for required environment variables including database URLs, API keys, and Redis configuration.
