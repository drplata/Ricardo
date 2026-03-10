# ADR-004: Multi-Provider AI Failover Chain

**Date:** September 2025
**Status:** Accepted

## Context

The platform uses LLMs for investment analysis, portfolio recommendations, educational content, and code review. Depending on a single AI provider creates:

1. **Availability risk** — any provider outage blocks all AI features
2. **Cost concentration** — no ability to optimise spend across providers
3. **Quality risk** — different models excel at different tasks

Available providers:
- **Google Gemini** — generous free tier, good for general analysis
- **Anthropic Claude** — best reasoning, highest cost
- **xAI Grok** — fast, competitive pricing, OpenAI-compatible API

## Decision

Implement a **provider chain with automatic failover** in `UnifiedAIService`:

1. Primary provider configurable per-user or globally via database
2. Circuit breaker per provider (3 failures → OPEN → 60s recovery)
3. Automatic fallback to next provider in chain on failure
4. Response caching in database (LLM response cache with per-feature TTLs)

Default chain: **Gemini → Claude → Grok**

## Consequences

### Positive
- Zero-downtime AI features — provider outages are transparent to users
- Cost optimisation — use Gemini free tier for bulk, Claude for high-value analysis
- Streaming support — Claude and Grok support server-sent events
- Built-in cost tracking per provider (token costs logged to `ai_responses` table)

### Negative
- Response format differences across providers require normalisation
- Fallback latency — switching providers adds ~1-2s on first failure
- Cached responses may come from a different provider than expected
- Three API keys to manage and rotate

### Key Files
- `src/services/unified_ai_service.py` — main service with circuit breaker + failover
- `src/database/ai_models.py` — AIResponse, LLMResponseCache, LLMProviderHealthLog
