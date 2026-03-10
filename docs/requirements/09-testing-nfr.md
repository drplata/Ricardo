<!-- Part of Requirements Specification v7.2.1 -->
<!-- See [Index](README.md) for full table of contents -->

## 14. Non-Functional Requirements

### 14.1 Performance
| Metric | Target |
|--------|--------|
| Analysis latency | < 60 seconds |
| API response time | < 200ms (p95) |
| UI interaction | < 100ms |
| Database queries | < 50ms (p95) |

### 14.2 Scalability
| Metric | Target |
|--------|--------|
| Concurrent users | 100 |
| Analyses per hour | 500 |
| Database size | 10GB |

### 14.3 Reliability
| Metric | Target |
|--------|--------|
| Uptime | 99.5% |
| Error rate | < 1% |
| Data loss | 0% |

### 14.4 Security
- [x] API authentication (JWT)
- [x] Input validation
- [x] SQL injection prevention
- [x] XSS prevention
- [x] Rate limiting
- [x] Secrets management (env vars)

### 14.5 Monitoring
- [x] Structured logging (JSON)
- [x] Error tracking (Sentry)
- [x] Performance metrics (Prometheus)
- [x] Health checks

---

## Appendix A: Glossary

| Term | Definition |
|------|------------|
| CAGR | Compound Annual Growth Rate |
| CAPM | Capital Asset Pricing Model |
| CVaR | Conditional Value at Risk |
| DCF | Discounted Cash Flow |
| DDM | Dividend Discount Model |
| EPS | Earnings Per Share |
| FCF | Free Cash Flow |
| NOPAT | Net Operating Profit After Tax |
| ROE | Return on Equity |
| ROIC | Return on Invested Capital |
| VaR | Value at Risk |
| WACC | Weighted Average Cost of Capital |

---

## Appendix B: Configuration Reference

```python
# config/settings.py defaults (as of v5.6.0)
# AI Provider chain: gemini → claude → grok (configurable via LLM_PROVIDER_PRIORITY)
DEFAULT_SETTINGS = {
    "llm": {
        "provider": "gemini",           # DEFAULT_AI_PROVIDER
        "model": "gemini-2.0-flash",
        "temperature": 0.1,
        "max_tokens": 4096
    },
    "analysis": {
        "max_candidates": 20,
        "timeout_seconds": 300,
        "retry_attempts": 3
    },
    "valuation": {
        "wacc_default": "per-company (CAPM + synthetic debt rating; live Rf from ^TNX)",
        "wacc_fallback": 0.10,
        "terminal_growth": 0.025,
        "projection_years": 5
    },
    "risk": {
        "var_confidence": 0.95,
        "monte_carlo_simulations": 10000,
        "lookback_days": 252
    },
    "cache": {
        "price_ttl": 300,  # 5 minutes
        "fundamental_ttl": 86400,  # 24 hours
        "news_ttl": 1800  # 30 minutes
    },
    "database": {
        "pool_size": 10,        # DB_POOL_SIZE
        "max_overflow": 20,     # DB_MAX_OVERFLOW
        "pool_timeout": 30,     # DB_POOL_TIMEOUT
        "pool_recycle": 1800    # DB_POOL_RECYCLE
    }
}
```

---
