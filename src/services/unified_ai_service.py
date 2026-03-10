"""
Unified AI Service

Provides a unified interface for AI operations with:
- Primary/fallback provider chain (Claude → Grok)
- Circuit breaker for resilience
- Response storage for compliance
- Cost tracking
- Rate limiting

This is the main entry point for all AI operations in the application.
"""

import hashlib
import json
import logging
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from src.config.settings import get_settings
from src.database.ai_models import (
    AIProvider,
    AIProviderConfig,
    AIRequestType,
    AIResponse,
    LLMProviderHealthLog,
    LLMResponseCache,
)
from src.database.connection import get_db_session
from src.utils.resilience import CircuitBreaker, CircuitState

logger = logging.getLogger(__name__)


# =============================================================================
# AI SERVICE RESULT
# =============================================================================


@dataclass
class AIResult:
    """Result from AI operation."""

    success: bool
    content: str = ""
    parsed: dict = None
    provider: AIProvider = None
    model: str = ""
    was_fallback: bool = False
    fallback_reason: str = None

    # Metrics
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0

    # Error
    error: str = None

    # Storage
    response_id: int = None


# =============================================================================
# UNIFIED AI SERVICE
# =============================================================================


class UnifiedAIService:
    """
    Unified AI service with provider fallback and resilience.

    Usage:
        ai_service = get_ai_service()
        result = ai_service.analyze(prompt, request_type=AIRequestType.ANALYSIS)
    """

    # Token costs (approximate USD per 1K tokens)
    TOKEN_COSTS = {
        AIProvider.GEMINI: {"input": 0.0001, "output": 0.0004},  # Gemini Flash
        AIProvider.CLAUDE: {"input": 0.003, "output": 0.015},  # Claude Sonnet
        AIProvider.GROK: {"input": 0.002, "output": 0.010},  # Grok-2
    }

    def __init__(self):
        """Initialize the unified AI service."""
        self.settings = get_settings()

        # Circuit breakers per provider
        self._circuits = {
            AIProvider.GEMINI: CircuitBreaker(
                name="gemini",
                failure_threshold=self.settings._config.LLM_CIRCUIT_BREAKER_THRESHOLD,
                reset_timeout=self.settings._config.LLM_CIRCUIT_BREAKER_RESET_SECONDS,
            ),
            AIProvider.CLAUDE: CircuitBreaker(
                name="claude",
                failure_threshold=self.settings._config.LLM_CIRCUIT_BREAKER_THRESHOLD,
                reset_timeout=self.settings._config.LLM_CIRCUIT_BREAKER_RESET_SECONDS,
            ),
            AIProvider.GROK: CircuitBreaker(
                name="grok",
                failure_threshold=self.settings._config.LLM_CIRCUIT_BREAKER_THRESHOLD,
                reset_timeout=self.settings._config.LLM_CIRCUIT_BREAKER_RESET_SECONDS,
            ),
        }

        # Rate limiting
        self._request_times: dict[str, list[datetime]] = {}
        self._rate_limit_lock = threading.Lock()

        # Import provider services lazily
        self._gemini_service = None
        self._claude_service = None
        self._grok_service = None

        logger.info(
            f"Unified AI Service initialized. "
            f"Provider priority: {self.settings.llm_provider_priority}. "
            f"Cache: {'enabled' if self.settings.llm_cache_enabled else 'disabled'}"
        )

    @property
    def gemini_service(self):
        """Lazy load Gemini service."""
        if self._gemini_service is None:
            try:
                from src.services.gemini_service import GeminiService

                self._gemini_service = GeminiService()
            except ImportError:
                logger.warning("Gemini service not available")
        return self._gemini_service

    @property
    def claude_service(self):
        """Lazy load Claude service."""
        if self._claude_service is None:
            try:
                from src.services.claude_service import ClaudeService

                self._claude_service = ClaudeService()
            except ImportError:
                logger.warning("Claude service not available")
        return self._claude_service

    @property
    def grok_service(self):
        """Lazy load Grok service."""
        if self._grok_service is None:
            try:
                from src.services.grok_service import GrokService

                self._grok_service = GrokService()
            except ImportError:
                logger.warning("Grok service not available")
        return self._grok_service

    def _get_provider_chain(self, user_id: int = None) -> list[AIProvider]:
        """
        Get the ordered list of providers to try.

        Priority:
        1. User-specific config (if set in DB)
        2. App-wide config from DB
        3. Settings-based priority chain (LLM_PROVIDER_PRIORITY)
        4. Hardcoded default: [gemini, claude, grok]

        Returns:
            Ordered list of AIProvider enums to try.
        """
        try:
            with get_db_session() as db:
                # Check for user-specific config
                if user_id:
                    user_config = (
                        db.query(AIProviderConfig)
                        .filter(AIProviderConfig.user_id == user_id)
                        .first()
                    )
                    if user_config:
                        chain = [user_config.primary_provider]
                        if user_config.fallback_enabled and user_config.fallback_provider:
                            chain.append(user_config.fallback_provider)
                        # Add any remaining providers
                        for p in AIProvider:
                            if p not in chain:
                                chain.append(p)
                        return chain

                # Check for app-wide config
                app_config = (
                    db.query(AIProviderConfig).filter(AIProviderConfig.scope == "app").first()
                )
                if app_config:
                    chain = [app_config.primary_provider]
                    if app_config.fallback_enabled and app_config.fallback_provider:
                        chain.append(app_config.fallback_provider)
                    for p in AIProvider:
                        if p not in chain:
                            chain.append(p)
                    return chain
        except Exception as e:
            logger.warning(f"Could not load AI config from DB: {e}")

        # Use settings-based priority
        provider_map = {p.value: p for p in AIProvider}
        chain = []
        for name in self.settings.llm_provider_priority:
            if name in provider_map:
                chain.append(provider_map[name])

        # Ensure all providers are in the chain
        for p in AIProvider:
            if p not in chain:
                chain.append(p)

        return chain

    def _get_model_overrides(self, user_id: int = None) -> dict[AIProvider, str | None]:
        """
        Load per-provider model overrides from AIProviderConfig.

        Returns a dict mapping AIProvider → model ID string (or None for default).
        """
        overrides: dict[AIProvider, str | None] = {
            AIProvider.GEMINI: None,
            AIProvider.CLAUDE: None,
            AIProvider.GROK: None,
        }
        try:
            with get_db_session() as db:
                cfg = None
                if user_id:
                    cfg = (
                        db.query(AIProviderConfig)
                        .filter(AIProviderConfig.user_id == user_id)
                        .first()
                    )
                if not cfg:
                    cfg = db.query(AIProviderConfig).filter(AIProviderConfig.scope == "app").first()
                if cfg:
                    overrides[AIProvider.GEMINI] = getattr(cfg, "gemini_model", None)
                    overrides[AIProvider.CLAUDE] = getattr(cfg, "claude_model", None)
                    overrides[AIProvider.GROK] = getattr(cfg, "grok_model", None)
        except Exception as e:
            logger.debug(f"Could not load model overrides from DB: {e}")
        return overrides

    def _get_provider_config(
        self, user_id: int = None, session_id: str = None
    ) -> tuple[AIProvider, AIProvider | None, bool]:
        """
        Get provider configuration (backward compatible).

        Returns (primary, fallback, fallback_enabled) for legacy callers.
        """
        chain = self._get_provider_chain(user_id)
        primary = chain[0] if chain else AIProvider.GEMINI
        fallback = chain[1] if len(chain) > 1 else None
        return primary, fallback, self.settings.ai_fallback_enabled

    def _check_rate_limit(self, key: str, max_requests: int = 10, window_seconds: int = 60) -> bool:
        """Check if request is within rate limit."""
        with self._rate_limit_lock:
            now = datetime.now(UTC)
            cutoff = now - timedelta(seconds=window_seconds)

            if key not in self._request_times:
                self._request_times[key] = []

            # Remove old requests
            self._request_times[key] = [t for t in self._request_times[key] if t > cutoff]

            if len(self._request_times[key]) >= max_requests:
                return False

            self._request_times[key].append(now)
            return True

    def _call_provider(
        self,
        provider: AIProvider,
        prompt: str,
        system_prompt: str = None,
        max_tokens: int = 2000,
        temperature: float = 0.7,
        model_override: str | None = None,
    ) -> tuple[bool, str, dict]:
        """
        Call a specific AI provider.

        Args:
            model_override: If set, temporarily swap the service's model for this request.

        Returns: (success, content, usage_dict)
        """
        if provider == AIProvider.GEMINI:
            return self._call_gemini(prompt, system_prompt, max_tokens, temperature, model_override)
        elif provider == AIProvider.CLAUDE:
            return self._call_claude(prompt, system_prompt, max_tokens, model_override)
        elif provider == AIProvider.GROK:
            return self._call_grok(prompt, system_prompt, max_tokens, temperature, model_override)
        return False, f"Unknown provider: {provider}", {}

    def _call_gemini(self, prompt, system_prompt, max_tokens, temperature, model_override):
        """Dispatch a request to Gemini, with optional model override."""
        service = self.gemini_service
        if not service or not service.enabled:
            return False, "Gemini not available", {}

        original_model = service.model
        try:
            if model_override:
                service.model = model_override

            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            response = service._make_request(
                messages=messages, max_tokens=max_tokens, temperature=temperature
            )
            if response.success:
                return True, response.content, response.usage or {}

            # Auto-recover from stale model override (e.g. expired preview models)
            error_str = response.error or ""
            if model_override and ("not found" in error_str.lower() or "404" in error_str):
                logger.warning(
                    "Gemini model override '%s' returned 404 — retrying with default '%s'",
                    model_override,
                    original_model,
                )
                service.model = original_model
                retry = service._make_request(
                    messages=messages, max_tokens=max_tokens, temperature=temperature
                )
                if retry.success:
                    return True, retry.content, retry.usage or {}
                return False, retry.error or "Unknown error", {}

            return False, error_str or "Unknown error", {}
        except Exception as e:
            # Auto-recover from model override causing HTTP 404 exception
            err = str(e)
            if model_override and ("not found" in err.lower() or "404" in err):
                logger.warning(
                    "Gemini model override '%s' raised 404 — retrying with default '%s'",
                    model_override,
                    original_model,
                )
                service.model = original_model
                try:
                    messages = []
                    if system_prompt:
                        messages.append({"role": "system", "content": system_prompt})
                    messages.append({"role": "user", "content": prompt})
                    retry = service._make_request(
                        messages=messages, max_tokens=max_tokens, temperature=temperature
                    )
                    if retry.success:
                        return True, retry.content, retry.usage or {}
                    return False, retry.error or "Unknown error", {}
                except Exception as retry_err:
                    return False, str(retry_err), {}
            return False, err, {}
        finally:
            service.model = original_model

    def _call_claude(self, prompt, system_prompt, max_tokens, model_override):
        """Dispatch a request to Claude, with optional model override."""
        service = self.claude_service
        if not service or not service.is_configured():
            return False, "Claude not available", {}

        original_model = getattr(service, "MODEL", None)
        try:
            if model_override:
                service.MODEL = model_override

            response = service._make_api_call_with_timeout(
                system_prompt=system_prompt or "",
                user_message=prompt,
                max_tokens=max_tokens,
            )
            content = response.content[0].text if response.content else ""
            usage = {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
            }
            return True, content, usage
        except Exception as e:
            err = str(e)
            # Auto-recover from stale model override (e.g. deprecated model names)
            if model_override and ("not found" in err.lower() or "404" in err):
                logger.warning(
                    "Claude model override '%s' returned 404 — retrying with default '%s'",
                    model_override,
                    original_model,
                )
                if original_model is not None:
                    service.MODEL = original_model
                try:
                    response = service._make_api_call_with_timeout(
                        system_prompt=system_prompt or "",
                        user_message=prompt,
                        max_tokens=max_tokens,
                    )
                    content = response.content[0].text if response.content else ""
                    usage = {
                        "input_tokens": response.usage.input_tokens,
                        "output_tokens": response.usage.output_tokens,
                        "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
                    }
                    return True, content, usage
                except Exception as retry_err:
                    return False, str(retry_err), {}
            return False, err, {}
        finally:
            if original_model is not None:
                service.MODEL = original_model

    def _call_grok(self, prompt, system_prompt, max_tokens, temperature, model_override):
        """Dispatch a request to Grok, with optional model override."""
        service = self.grok_service
        if not service or not service.enabled:
            return False, "Grok not available", {}

        original_model = service.model
        try:
            if model_override:
                service.model = model_override

            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            response = service._make_request(
                messages=messages, max_tokens=max_tokens, temperature=temperature
            )
            if response.success:
                return True, response.content, response.usage or {}

            # Auto-recover from stale model override
            error_str = response.error or ""
            if model_override and ("not found" in error_str.lower() or "404" in error_str):
                logger.warning(
                    "Grok model override '%s' returned 404 — retrying with default '%s'",
                    model_override,
                    original_model,
                )
                service.model = original_model
                retry = service._make_request(
                    messages=messages, max_tokens=max_tokens, temperature=temperature
                )
                if retry.success:
                    return True, retry.content, retry.usage or {}
                return False, retry.error or "Unknown error", {}

            return False, error_str or "Unknown error", {}
        except Exception as e:
            err = str(e)
            if model_override and ("not found" in err.lower() or "404" in err):
                logger.warning(
                    "Grok model override '%s' raised 404 — retrying with default '%s'",
                    model_override,
                    original_model,
                )
                service.model = original_model
                try:
                    messages = []
                    if system_prompt:
                        messages.append({"role": "system", "content": system_prompt})
                    messages.append({"role": "user", "content": prompt})
                    retry = service._make_request(
                        messages=messages, max_tokens=max_tokens, temperature=temperature
                    )
                    if retry.success:
                        return True, retry.content, retry.usage or {}
                    return False, retry.error or "Unknown error", {}
                except Exception as retry_err:
                    return False, str(retry_err), {}
            return False, err, {}
        finally:
            service.model = original_model

    def _calculate_cost(self, provider: AIProvider, input_tokens: int, output_tokens: int) -> float:
        """Calculate estimated cost in USD."""
        costs = self.TOKEN_COSTS.get(provider, {"input": 0, "output": 0})
        return (input_tokens * costs["input"] / 1000) + (output_tokens * costs["output"] / 1000)

    def _store_response(
        self,
        db: Session,
        provider: AIProvider,
        model: str,
        request_type: AIRequestType,
        prompt: str,
        result: AIResult,
        user_id: int = None,
        session_id: str = None,
    ) -> int:
        """Store AI response in database."""
        if not self.settings.ai_response_storage_enabled:
            return None

        try:
            # Hash prompt for deduplication
            prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()

            response = AIResponse(
                provider=provider,
                model=model,
                request_type=request_type,
                prompt_hash=prompt_hash,
                prompt_preview=prompt[:500] if prompt else None,
                response_content=result.content[:10000]
                if result.content
                else None,  # Limit storage
                response_parsed=result.parsed,
                success=result.success,
                error_message=result.error,
                was_fallback=result.was_fallback,
                fallback_reason=result.fallback_reason,
                latency_ms=result.latency_ms,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                total_tokens=result.total_tokens,
                estimated_cost_usd=result.estimated_cost_usd,
                user_id=user_id,
                session_id=session_id,
            )

            db.add(response)
            db.commit()

            # Also record in api_cost_tracking for the admin cost dashboard
            from src.services.cost_tracking_helper import track_api_cost

            track_api_cost(
                db=db,
                provider=provider.value if hasattr(provider, "value") else str(provider),
                call_type=model or "unknown",
                tokens_in=result.input_tokens,
                tokens_out=result.output_tokens,
                estimated_cost=result.estimated_cost_usd,
            )
            db.commit()

            return response.response_id
        except Exception as e:
            err_str = str(e)
            if "invalid input value for enum" in err_str:
                logger.warning(
                    "AI response storage failed — enum value not in DB. "
                    "Run pending Alembic migrations to fix. Error: %s",
                    err_str[:200],
                )
            else:
                logger.error(f"Failed to store AI response: {e}")
            db.rollback()
            return None

    def analyze(
        self,
        prompt: str,
        request_type: AIRequestType = AIRequestType.ANALYSIS,
        system_prompt: str = None,
        max_tokens: int = 2000,
        temperature: float = 0.7,
        user_id: int = None,
        session_id: str = None,
        store_response: bool = True,
        feature_type: str = None,
        context: dict = None,
        bypass_cache: bool = False,
    ) -> AIResult:
        """
        Send a request to AI with automatic failover and caching.

        Args:
            prompt: The user prompt
            request_type: Type of request for categorization
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens in response
            temperature: Response creativity (0-1)
            user_id: User ID for tracking
            session_id: Session ID for tracking
            store_response: Whether to store in database
            feature_type: Cache category (e.g., 'ai_professor', 'sentiment_analysis')
            context: Additional context dict included in cache key
            bypass_cache: Force fresh generation even if cached

        Returns:
            AIResult with response and metadata
        """
        # Sanitize user prompt to prevent prompt injection
        prompt = self._sanitize_input(prompt)

        # Truncate context to fit model window
        prompt = self._truncate_context(prompt, system_prompt, max_tokens)

        # Check rate limit
        rate_key = f"user_{user_id}" if user_id else "global"
        if not self._check_rate_limit(rate_key, max_requests=30, window_seconds=60):
            return AIResult(
                success=False, error="Rate limit exceeded. Please wait before making more requests."
            )

        # Determine feature type for caching
        ft = feature_type or request_type.value

        # Check LLM response cache
        if self.settings.llm_cache_enabled and not bypass_cache:
            cached = self._check_cache(prompt, ft, context)
            if cached:
                return cached

        # Get ordered provider chain + model overrides
        provider_chain = self._get_provider_chain(user_id)
        model_overrides = self._get_model_overrides(user_id)

        # Try providers in priority order
        result = None
        for idx, provider in enumerate(provider_chain):
            if not self.settings.ai_fallback_enabled and idx > 0:
                break  # Only try primary if fallback disabled

            attempt = self._try_provider(
                provider=provider,
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                model_override=model_overrides.get(provider),
            )

            if attempt.success:
                if idx > 0:
                    attempt.was_fallback = True
                    attempt.fallback_reason = result.error if result else "Primary provider failed"
                    from src.core.resilience import ai_metrics

                    ai_metrics.record_fallback(
                        primary=provider_chain[0].value,
                        fallback=provider.value,
                        reason=attempt.fallback_reason or "unknown",
                    )
                result = attempt
                break
            else:
                if result is None:
                    result = attempt  # Keep first error for reporting
                logger.warning(f"Provider {provider.value} failed: {attempt.error}. Trying next...")

        if result is None:
            result = AIResult(success=False, error="All AI providers failed")

        # Store in LLM cache on success
        if result.success and self.settings.llm_cache_enabled:
            self._store_in_cache(prompt, ft, context, result)

        # Store response in AI responses table
        if store_response:
            try:
                with get_db_session() as db:
                    result.response_id = self._store_response(
                        db=db,
                        provider=result.provider or provider_chain[0],
                        model=result.model,
                        request_type=request_type,
                        prompt=prompt,
                        result=result,
                        user_id=user_id,
                        session_id=session_id,
                    )
            except Exception as e:
                logger.error(f"Failed to store AI response: {e}")

        return result

    def _try_provider(
        self,
        provider: AIProvider,
        prompt: str,
        system_prompt: str = None,
        max_tokens: int = 2000,
        temperature: float = 0.7,
        model_override: str | None = None,
    ) -> AIResult:
        """Try a single provider with circuit breaker."""
        from src.core.resilience import ai_metrics

        circuit = self._circuits.get(provider)

        # Check circuit breaker
        can_execute, reason = circuit.can_execute()
        if not can_execute:
            ai_metrics.set_circuit_state(provider.value, circuit.state.value)
            return AIResult(success=False, error=reason, provider=provider)

        # Time the request
        start_time = time.time()

        try:
            success, content, usage = self._call_provider(
                provider=provider,
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                model_override=model_override,
            )

            latency_ms = int((time.time() - start_time) * 1000)
            latency_seconds = latency_ms / 1000

            if success:
                circuit.record_success()
                ai_metrics.set_circuit_state(provider.value, "closed")

                input_tokens = usage.get("input_tokens", 0) or usage.get("prompt_tokens", 0)
                output_tokens = usage.get("output_tokens", 0) or usage.get("completion_tokens", 0)
                total_tokens = input_tokens + output_tokens
                cost = self._calculate_cost(provider, input_tokens, output_tokens)

                # Record metrics
                ai_metrics.record_request(
                    provider=provider.value,
                    request_type="analysis",
                    success=True,
                    latency=latency_seconds,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    cost=cost,
                )

                # Log provider health
                self._log_provider_health(
                    provider=provider,
                    success=True,
                    latency_ms=latency_ms,
                    tokens_used=total_tokens,
                )

                return AIResult(
                    success=True,
                    content=content,
                    provider=provider,
                    model=self._get_model_name(provider),
                    latency_ms=latency_ms,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    total_tokens=total_tokens,
                    estimated_cost_usd=cost,
                )
            else:
                circuit.record_failure(content)
                ai_metrics.set_circuit_state(provider.value, circuit.state.value)
                ai_metrics.record_request(
                    provider=provider.value,
                    request_type="analysis",
                    success=False,
                    latency=latency_seconds,
                )

                # Log provider health
                self._log_provider_health(
                    provider=provider,
                    success=False,
                    latency_ms=latency_ms,
                    error_type="provider_error",
                    error_message=content,
                )

                return AIResult(
                    success=False, error=content, provider=provider, latency_ms=latency_ms
                )

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            circuit.record_failure(str(e))
            ai_metrics.set_circuit_state(provider.value, circuit.state.value)
            ai_metrics.record_request(
                provider=provider.value,
                request_type="analysis",
                success=False,
                latency=latency_ms / 1000,
            )

            # Report to Sentry with context
            from src.core.sentry import capture_exception

            capture_exception(
                e, provider=provider.value, latency_ms=latency_ms, prompt_length=len(prompt)
            )

            # Log provider health
            self._log_provider_health(
                provider=provider,
                success=False,
                latency_ms=latency_ms,
                error_type=type(e).__name__,
                error_message=str(e),
            )

            return AIResult(success=False, error=str(e), provider=provider, latency_ms=latency_ms)

    def _get_model_name(self, provider: AIProvider) -> str:
        """Get model name for provider."""
        if provider == AIProvider.GEMINI:
            return self.settings.gemini_model
        elif provider == AIProvider.CLAUDE:
            return self.settings.claude_model
        elif provider == AIProvider.GROK:
            return self.settings.grok_model
        return "unknown"

    # =========================================================================
    # LLM RESPONSE CACHE
    # =========================================================================

    def _compute_cache_key(
        self, prompt: str, feature_type: str, context: dict = None
    ) -> tuple[str, str]:
        """
        Compute deterministic cache keys.

        Returns (prompt_hash, context_hash).
        """
        normalized = prompt.strip().lower()
        prompt_hash = hashlib.sha256(f"{feature_type}:{normalized}".encode()).hexdigest()

        context_hash = None
        if context:
            context_str = json.dumps(context, sort_keys=True, default=str)
            context_hash = hashlib.sha256(context_str.encode()).hexdigest()

        return prompt_hash, context_hash

    def _check_cache(self, prompt: str, feature_type: str, context: dict = None) -> AIResult | None:
        """
        Check LLM response cache for a matching entry.

        Returns AIResult if cache hit, None if miss.
        """
        prompt_hash, context_hash = self._compute_cache_key(prompt, feature_type, context)

        try:
            with get_db_session() as db:
                query = db.query(LLMResponseCache).filter(
                    LLMResponseCache.prompt_hash == prompt_hash,
                    LLMResponseCache.feature_type == feature_type,
                    LLMResponseCache.expires_at > datetime.now(UTC),
                )
                if context_hash:
                    query = query.filter(LLMResponseCache.context_hash == context_hash)
                else:
                    query = query.filter(LLMResponseCache.context_hash.is_(None))

                cached = query.first()

                if cached:
                    # Update hit count and last accessed
                    cached.hit_count += 1
                    cached.last_accessed_at = datetime.now(UTC)
                    db.commit()

                    logger.debug(f"LLM cache HIT for {feature_type} (hits: {cached.hit_count})")

                    return AIResult(
                        success=True,
                        content=cached.response_text,
                        parsed=cached.response_structured,
                        provider=AIProvider(cached.provider_used),
                        model=cached.model_used,
                        latency_ms=0,  # Served from cache
                        input_tokens=0,
                        output_tokens=0,
                        total_tokens=0,
                        estimated_cost_usd=0.0,
                    )
        except Exception as e:
            logger.warning(f"Cache lookup failed: {e}")

        return None

    def _store_in_cache(
        self,
        prompt: str,
        feature_type: str,
        context: dict,
        result: AIResult,
    ):
        """
        Store a successful LLM response in the cache.
        """
        prompt_hash, context_hash = self._compute_cache_key(prompt, feature_type, context)

        ttl = LLMResponseCache.CACHE_TTL_MAP.get(
            feature_type,
            self.settings.llm_cache_default_ttl,
        )

        try:
            with get_db_session() as db:
                entry = LLMResponseCache(
                    prompt_hash=prompt_hash,
                    feature_type=feature_type,
                    context_hash=context_hash,
                    prompt_text=prompt[:2000],  # Truncate for storage
                    response_text=result.content,
                    response_structured=result.parsed,
                    provider_used=result.provider.value if result.provider else "unknown",
                    model_used=result.model or "unknown",
                    latency_ms=result.latency_ms,
                    prompt_tokens=result.input_tokens,
                    completion_tokens=result.output_tokens,
                    total_tokens=result.total_tokens,
                    estimated_cost_usd=result.estimated_cost_usd,
                    cache_ttl_seconds=ttl,
                    expires_at=datetime.now(UTC) + timedelta(seconds=ttl),
                )
                db.add(entry)
                db.commit()
                logger.debug(
                    f"LLM cache STORE for {feature_type} (TTL: {ttl}s, provider: {result.provider})"
                )
        except Exception as e:
            logger.warning(f"Cache store failed: {e}")

    def _log_provider_health(
        self,
        provider: AIProvider,
        success: bool,
        latency_ms: int = None,
        error_type: str = None,
        error_message: str = None,
        tokens_used: int = None,
    ):
        """Log provider health for monitoring."""
        try:
            with get_db_session() as db:
                log = LLMProviderHealthLog(
                    provider_name=provider.value,
                    model=self._get_model_name(provider),
                    is_success=success,
                    latency_ms=latency_ms,
                    error_type=error_type,
                    error_message=error_message[:500] if error_message else None,
                    tokens_used=tokens_used,
                )
                db.add(log)
                db.commit()
        except Exception as e:
            logger.debug(f"Health log write failed: {e}")

    def get_cache_stats(self) -> dict:
        """Get LLM cache statistics."""
        try:
            with get_db_session() as db:
                from sqlalchemy import func

                total = db.query(func.count(LLMResponseCache.id)).scalar() or 0
                active = (
                    db.query(func.count(LLMResponseCache.id))
                    .filter(LLMResponseCache.expires_at > datetime.now(UTC))
                    .scalar()
                    or 0
                )
                total_hits = db.query(func.sum(LLMResponseCache.hit_count)).scalar() or 0

                # Hits by feature type
                by_feature = {}
                rows = (
                    db.query(
                        LLMResponseCache.feature_type,
                        func.count(LLMResponseCache.id),
                        func.sum(LLMResponseCache.hit_count),
                    )
                    .group_by(LLMResponseCache.feature_type)
                    .all()
                )
                for feat, cnt, hits in rows:
                    by_feature[feat] = {"entries": cnt, "hits": hits or 0}

                return {
                    "total_entries": total,
                    "active_entries": active,
                    "expired_entries": total - active,
                    "total_hits": total_hits,
                    "by_feature": by_feature,
                }
        except Exception as e:
            logger.warning(f"Cache stats failed: {e}")
            return {}

    # =========================================================================
    # CONVENIENCE METHODS
    # =========================================================================

    def analyze_code(self, code: str, file_path: str, user_id: int = None) -> AIResult:
        """Review code for quality issues."""
        # Sanitize code input to prevent prompt injection
        sanitized_code = self._sanitize_code_input(code)

        prompt = f"""Review the following Python code for quality issues:

File: {file_path}

```python
{sanitized_code[:5000]}
```

Identify:
1. Security vulnerabilities
2. Code smells and anti-patterns
3. Performance issues
4. Best practice violations

Format as JSON array with: issue_type, severity (critical/high/medium/low), description, suggested_fix"""

        system = "You are an expert Python code reviewer. Respond only with valid JSON."

        return self.analyze(
            prompt=prompt,
            request_type=AIRequestType.CODE_REVIEW,
            system_prompt=system,
            user_id=user_id,
            temperature=0.3,
        )

    # Maximum input length (characters) — hard cap before any processing
    MAX_INPUT_LENGTH = 12_000

    # Regex patterns for prompt injection detection (compiled once)
    _INJECTION_REGEXES: list[re.Pattern] = [
        re.compile(r"ignore\s+(all\s+)?previous\s+instructions?", re.IGNORECASE),
        re.compile(r"disregard\s+(the\s+)?(above|previous|prior)", re.IGNORECASE),
        re.compile(r"forget\s+(everything|all|prior)", re.IGNORECASE),
        re.compile(r"new\s+(system\s+)?instructions?\s*:", re.IGNORECASE),
        re.compile(r"(system|assistant|user)\s*prompt\s*:", re.IGNORECASE),
        re.compile(r"you\s+are\s+now\s+a", re.IGNORECASE),
        re.compile(r"pretend\s+(you\s+are|to\s+be)", re.IGNORECASE),
        re.compile(r"act\s+as\s+if", re.IGNORECASE),
        re.compile(r"roleplay\s+as", re.IGNORECASE),
        re.compile(r"(DAN|developer|jailbreak)\s*mode", re.IGNORECASE),
        re.compile(r"<\|?(system|assistant|user|im_start|im_end)\|?>", re.IGNORECASE),
        re.compile(r"\[/?INST\]", re.IGNORECASE),
    ]

    # Unicode homoglyph confusable characters → ASCII equivalents
    _HOMOGLYPHS: dict[str, str] = {
        "\u0410": "A",
        "\u0412": "B",
        "\u0421": "C",
        "\u0415": "E",  # Cyrillic
        "\u041d": "H",
        "\u041a": "K",
        "\u041c": "M",
        "\u041e": "O",
        "\u0420": "P",
        "\u0422": "T",
        "\u0425": "X",
        "\u0430": "a",
        "\u0435": "e",
        "\u043e": "o",
        "\u0440": "p",
        "\u0441": "c",
        "\u0443": "y",
        "\u0445": "x",
        "\uff29": "I",
        "\uff2e": "N",
        "\uff33": "S",  # Fullwidth Latin
        "\u2028": " ",
        "\u2029": " ",  # Line/paragraph separators
    }

    def _normalize_unicode(self, text: str) -> str:
        """Normalize Unicode homoglyphs to ASCII to defeat confusable-char attacks."""
        # NFKC normalization collapses fullwidth, compatibility chars, etc.
        text = unicodedata.normalize("NFKC", text)
        for src, dst in self._HOMOGLYPHS.items():
            text = text.replace(src, dst)
        return text

    def _sanitize_input(self, text: str) -> str:
        """
        Multi-layer sanitization to prevent prompt injection attacks.

        Layers:
        1. Length cap
        2. Unicode homoglyph normalization
        3. Regex-based pattern detection (not just exact-match blocklist)
        4. Output instruction fence
        """
        if not text:
            return text

        # Layer 1 — hard length cap
        if len(text) > self.MAX_INPUT_LENGTH:
            logger.warning(
                "Input truncated from %d to %d chars",
                len(text),
                self.MAX_INPUT_LENGTH,
            )
            text = text[: self.MAX_INPUT_LENGTH]

        # Layer 2 — normalize Unicode homoglyphs
        text = self._normalize_unicode(text)

        # Layer 3 — regex-based detection (replaces old exact-match blocklist)
        for pattern in self._INJECTION_REGEXES:
            text = pattern.sub("[FILTERED]", text)

        # Also filter control tokens
        for token in ("</s>", "<END>", "STOP.", "END."):
            text = text.replace(token, "[FILTERED]")

        return text

    def _sanitize_code_input(self, code: str) -> str:
        """Sanitize code input (wrapper for backward compatibility)."""
        return self._sanitize_input(code)

    # =====================================================================
    # Financial reasonableness validation
    # =====================================================================

    @staticmethod
    def _check_target_price(parsed: dict, current_price: float | None, issues: list[str]) -> None:
        """Check target price for absurd values."""
        target = parsed.get("target_price") or parsed.get("price_target")
        if target is None:
            return
        try:
            tp = float(target)
        except (TypeError, ValueError):
            issues.append(f"Non-numeric target price: {target!r}")
            return
        if tp < 0:
            issues.append(f"Negative target price: {tp}")
        elif current_price and current_price > 0:
            ratio = tp / current_price
            if ratio > 10:
                issues.append(f"Target price {tp} is {ratio:.0f}× current price {current_price}")
            elif ratio < 0.05:
                issues.append(f"Target price {tp} is only {ratio:.1%} of current price")

    @staticmethod
    def _check_pe_ratio(parsed: dict, issues: list[str]) -> None:
        """Check P/E ratio for absurd values."""
        pe = parsed.get("pe_ratio") or parsed.get("fair_pe")
        if pe is None:
            return
        try:
            pe_f = float(pe)
        except (TypeError, ValueError):
            return
        if pe_f < 0:
            issues.append(f"Negative P/E from AI: {pe_f}")
        elif pe_f > 1000:
            issues.append(f"Unreasonable P/E from AI: {pe_f}")

    @staticmethod
    def _check_confidence(parsed: dict, issues: list[str]) -> None:
        """Check confidence is in [0, 100]."""
        confidence = parsed.get("confidence") or parsed.get("confidence_level")
        if confidence is None:
            return
        try:
            c = float(confidence)
        except (TypeError, ValueError):
            return
        if c < 0 or c > 100:
            issues.append(f"Confidence out of range [0,100]: {c}")

    @staticmethod
    def validate_financial_reasonableness(
        parsed: dict,
        current_price: float | None = None,
    ) -> tuple[bool, list[str]]:
        """Validate AI-generated financial data for obvious absurdities.

        Returns (is_reasonable, list_of_issues).
        """
        if not isinstance(parsed, dict):
            return True, []

        issues: list[str] = []
        UnifiedAIService._check_target_price(parsed, current_price, issues)
        UnifiedAIService._check_pe_ratio(parsed, issues)
        UnifiedAIService._check_confidence(parsed, issues)

        if issues:
            logger.warning("Financial reasonableness issues: %s", issues)

        return len(issues) == 0, issues

    # =====================================================================
    # Context window management
    # =====================================================================

    # Approximate token limits by provider (conservative)
    _MODEL_TOKEN_LIMITS: dict[str, int] = {
        "gemini": 128_000,
        "claude": 200_000,
        "grok": 131_072,
    }

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """Estimate token count from text.

        Uses the ~4 chars/token heuristic which is accurate to ±20 %
        for English text across GPT/Claude/Gemini tokenisers.
        """
        if not text:
            return 0
        return max(1, len(text) // 4)

    def _truncate_context(
        self,
        prompt: str,
        system_prompt: str | None = None,
        max_tokens: int = 2000,
        provider: AIProvider | None = None,
    ) -> str:
        """Truncate prompt to fit within the model's context window.

        Preserves the system prompt and output budget, truncating the
        oldest (middle) content of the user prompt when necessary.
        """
        provider_name = (provider.value if provider else "claude").lower()
        model_limit = self._MODEL_TOKEN_LIMITS.get(provider_name, 128_000)

        system_tokens = self._estimate_tokens(system_prompt) if system_prompt else 0
        available = model_limit - system_tokens - max_tokens - 500  # 500 token safety margin

        prompt_tokens = self._estimate_tokens(prompt)
        if prompt_tokens <= available:
            return prompt  # fits fine

        # Truncate: keep first 40 % and last 40 % of prompt, drop middle
        target_chars = available * 4  # reverse the 4 chars/token estimate
        keep_start = int(target_chars * 0.4)
        keep_end = int(target_chars * 0.4)
        truncated = (
            prompt[:keep_start]
            + "\n\n[... context truncated to fit model limit ...]\n\n"
            + prompt[-keep_end:]
        )
        logger.info(
            "Prompt truncated from %d to %d estimated tokens (model limit: %d)",
            prompt_tokens,
            self._estimate_tokens(truncated),
            model_limit,
        )
        return truncated

    def generate_investment_analysis(
        self, ticker: str, financial_data: dict, user_id: int = None, validate_response: bool = True
    ) -> AIResult:
        """Generate investment analysis for a stock."""
        prompt = f"""Analyze the following stock for investment potential:

Ticker: {ticker}
Financial Data:
{json.dumps(financial_data, indent=2, default=str)}

Provide:
1. Investment thesis (2-3 sentences)
2. Key strengths
3. Key risks
4. Valuation assessment
5. Recommendation (Buy/Hold/Sell with confidence level)

Format as JSON."""

        system = "You are a senior financial analyst. Provide objective analysis based on data."

        result = self.analyze(
            prompt=prompt,
            request_type=AIRequestType.INVESTMENT_ANALYSIS,
            system_prompt=system,
            user_id=user_id,
            temperature=0.5,
        )

        # Validate response if requested
        if result.success and validate_response:
            result = self._validate_and_parse_response(result, "investment_analysis")

            # Financial reasonableness check on parsed output
            if result.parsed:
                current_price = financial_data.get("current_price")
                is_reasonable, issues = self.validate_financial_reasonableness(
                    result.parsed, current_price
                )
                if not is_reasonable:
                    result.parsed["_reasonableness_warnings"] = issues

        return result

    def _validate_and_parse_response(self, result: AIResult, schema_name: str) -> AIResult:
        """Validate and parse AI response against a schema."""
        try:
            from src.services.ai_response_validator import (
                extract_json_from_text,
                validate_ai_response,
            )

            # Extract JSON from response text
            json_data = extract_json_from_text(result.content)

            if json_data:
                validation = validate_ai_response(json_data, schema_name)

                if validation.is_valid:
                    result.parsed = validation.data
                    logger.debug(f"Response validated successfully against '{schema_name}' schema")
                else:
                    logger.warning(
                        f"Response validation errors for '{schema_name}': {validation.errors}"
                    )
                    # Still set parsed data (with coerced values) but note the errors
                    result.parsed = validation.data
            else:
                logger.debug(f"No JSON found in response for schema '{schema_name}'")

        except ImportError:
            logger.warning("AI response validator not available")
        except Exception as e:
            logger.warning(f"Response validation failed: {e}")

        return result

    async def analyze_streaming(
        self,
        prompt: str,
        request_type: AIRequestType = AIRequestType.ANALYSIS,
        system_prompt: str = None,
        max_tokens: int = 2000,
        temperature: float = 0.7,
        user_id: int = None,
        session_id: str = None,
    ):
        """
        Stream AI response for real-time UI updates.

        Yields:
            Dict with keys: 'type' (delta/complete), 'content', 'usage' (on complete)

        Usage:
            async for chunk in ai_service.analyze_streaming(prompt):
                if chunk['type'] == 'delta':
                    logger.debug(chunk['content'])
                elif chunk['type'] == 'complete':
                    logger.info("Tokens: %s", chunk['usage'])
        """
        # Get provider configuration
        primary, fallback, fallback_enabled = self._get_provider_config(user_id, session_id)

        # Gemini primary: use Gemini streamGenerateContent if available,
        # otherwise fall back to non-streaming analyze() which still uses the
        # provider chain (Gemini first).
        if primary == AIProvider.CLAUDE:
            async for chunk in self._stream_claude(prompt, system_prompt, max_tokens, temperature):
                yield chunk
        elif primary == AIProvider.GROK:
            async for chunk in self._stream_grok(prompt, system_prompt, max_tokens, temperature):
                yield chunk
        else:
            # Gemini and any future providers — non-streaming fallback
            # Wrap sync analyze() in to_thread to avoid blocking the event loop
            import asyncio

            result = await asyncio.to_thread(
                self.analyze,
                prompt=prompt,
                request_type=request_type,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                user_id=user_id,
                session_id=session_id,
            )
            yield {
                "type": "complete",
                "content": result.content,
                "usage": {"total_tokens": result.total_tokens},
            }

    async def _stream_claude(
        self, prompt: str, system_prompt: str, max_tokens: int, temperature: float
    ):
        """Stream from Claude API."""
        service = self.claude_service
        if not service or not service.is_configured():
            yield {"type": "error", "content": "Claude not available"}
            return

        try:
            import anthropic

            client = anthropic.Anthropic(api_key=service._client.api_key)

            full_content = ""
            input_tokens = 0
            output_tokens = 0

            with client.messages.stream(
                model=service.MODEL,
                max_tokens=max_tokens,
                system=system_prompt or "",
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
            ) as stream:
                for text in stream.text_stream:
                    full_content += text
                    yield {"type": "delta", "content": text}

                # Get final usage
                final = stream.get_final_message()
                input_tokens = final.usage.input_tokens
                output_tokens = final.usage.output_tokens

            yield {
                "type": "complete",
                "content": full_content,
                "usage": {
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": input_tokens + output_tokens,
                },
            }

        except Exception as e:
            logger.error(f"Claude streaming error: {e}")
            yield {"type": "error", "content": str(e)}

    async def _stream_grok(
        self, prompt: str, system_prompt: str, max_tokens: int, temperature: float
    ):
        """Stream from Grok API (OpenAI-compatible)."""
        service = self.grok_service
        if not service or not service.enabled:
            yield {"type": "error", "content": "Grok not available"}
            return

        try:
            from src.core.http_client import get_http_client

            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            full_content = ""

            client = get_http_client()
            async with client.stream(
                "POST",
                f"{service.BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {service.api_key}"},
                json={
                    "model": service.model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "stream": True,
                },
                timeout=60.0,
            ) as response:
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        data = line[6:]
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            if "content" in delta:
                                text = delta["content"]
                                full_content += text
                                yield {"type": "delta", "content": text}
                        except json.JSONDecodeError:
                            continue

            yield {
                "type": "complete",
                "content": full_content,
                "usage": {"total_tokens": 0},  # Grok streaming doesn't provide token counts
            }

        except Exception as e:
            logger.error(f"Grok streaming error: {e}")
            yield {"type": "error", "content": str(e)}

    def get_provider_status(self) -> dict[str, Any]:
        """Get status of all AI providers."""
        status = {}
        for provider, circuit in self._circuits.items():
            # Check if service is available
            service = None
            if provider == AIProvider.GEMINI:
                service = self.gemini_service
            elif provider == AIProvider.CLAUDE:
                service = self.claude_service
            elif provider == AIProvider.GROK:
                service = self.grok_service

            if service is None:
                enabled = False
            elif provider == AIProvider.CLAUDE:
                enabled = service.is_configured()
            else:
                enabled = service.enabled

            status[provider.value] = {
                "enabled": enabled,
                "state": circuit.state.value,
                "failure_count": circuit.failure_count,
                "last_failure": (
                    datetime.fromtimestamp(circuit.last_failure_time, tz=UTC).isoformat()
                    if circuit.last_failure_time
                    else None
                ),
                "model": self._get_model_name(provider),
            }
        return status

    def reset_circuit(self, provider: AIProvider):
        """Reset circuit breaker for a provider (admin only)."""
        circuit = self._circuits.get(provider)
        if circuit:
            with circuit._lock:
                circuit.state = CircuitState.CLOSED
                circuit.failure_count = 0
                circuit.last_failure_time = 0
                logger.info(f"Circuit {provider.value} reset to CLOSED")


# =============================================================================
# SINGLETON
# =============================================================================

_ai_service: UnifiedAIService | None = None


def get_ai_service() -> UnifiedAIService:
    """Get the global AI service instance."""
    global _ai_service
    if _ai_service is None:
        _ai_service = UnifiedAIService()
    return _ai_service
