"""
Claude AI Integration Service

Provides intelligent AI capabilities throughout the Robo-Advisor application.
Uses Anthropic's Claude API for advanced natural language processing and analysis.

Key Capabilities:
1. Investment Goal Interpretation - Convert natural language goals to strategy parameters
2. News Summarization & Analysis - Summarize financial news with sentiment
3. Portfolio Explanation - Explain investment decisions in plain language
4. Strategy Description Generation - Create human-readable strategy descriptions
5. Market Commentary - Generate daily market insights
6. Risk Explanation - Explain risks in understandable terms
7. Social Media Trend Analysis - Analyze Reddit/Twitter for early signals

Cost Management:
- Response caching with configurable TTL
- Rate limiting to prevent budget overruns
- Token tracking for usage monitoring
"""

import hashlib
import json
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

try:
    import anthropic

    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

from src.core.resilience import TTLCache, TimeoutConfig, timeout  # noqa: I001

logger = logging.getLogger(__name__)


# =============================================================================
# CACHING & RATE LIMITING
# =============================================================================


class ClaudeResponseCache:
    """
    LRU cache for Claude API responses with TTL.

    Thin wrapper around :class:`TTLCache` that hashes
    ``(analysis_type, prompt)`` into a single cache key.
    """

    def __init__(self, max_size: int = 500, default_ttl: int = 3600):
        self._store = TTLCache(max_size=max_size, default_ttl=default_ttl, name="claude_responses")

    # Expose attributes for backward compatibility
    @property
    def max_size(self) -> int:
        return self._store.max_size

    @property
    def default_ttl(self) -> int:
        return self._store.default_ttl

    @staticmethod
    def _make_key(analysis_type: str, prompt: str) -> str:
        content = f"{analysis_type}:{prompt}"
        return hashlib.sha256(content.encode()).hexdigest()[:32]

    def get(self, analysis_type: str, prompt: str) -> Any | None:
        """Get cached response if valid."""
        result = self._store.get(self._make_key(analysis_type, prompt))
        if result is not None:
            logger.debug(f"Cache hit for {analysis_type}")
        return result

    def set(self, analysis_type: str, prompt: str, value: Any, ttl: int = None) -> None:
        """Cache a response."""
        self._store.set(self._make_key(analysis_type, prompt), value, ttl)

    def clear(self) -> None:
        """Clear all cache entries."""
        self._store.clear()

    @property
    def stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        return self._store.stats


class RateLimiter:
    """
    Token bucket rate limiter for Claude API with exponential backoff.

    Prevents budget overruns by limiting requests per time window.
    Implements exponential backoff when limits are reached.

    Daily cost and token counters are persisted to Redis so they survive
    restarts and are shared across workers (audit finding #5).
    Falls back to in-memory tracking when Redis is unavailable.
    """

    REDIS_COST_KEY = "ai:daily_cost:{date}"
    REDIS_TOKENS_KEY = "ai:daily_tokens:{date}"

    def __init__(
        self,
        requests_per_minute: int = 30,
        tokens_per_day: int = 100000,  # ~$5/day budget at current rates
        max_daily_cost: float = 5.0,
    ):
        """
        Initialize rate limiter.

        Args:
            requests_per_minute: Max API calls per minute
            tokens_per_day: Max tokens per day (input + output)
            max_daily_cost: Maximum daily spend in USD
        """
        self.requests_per_minute = requests_per_minute
        self.tokens_per_day = tokens_per_day
        self.max_daily_cost = max_daily_cost

        self._lock = threading.Lock()
        self._request_times: list[float] = []
        # In-memory fallbacks (used when Redis is unavailable)
        self._daily_tokens = 0
        self._daily_cost = 0.0
        self._day_start = datetime.now(UTC).date()

        # Backoff state (always in-memory — ephemeral by nature)
        self._backoff_until: datetime | None = None
        self._consecutive_limit_hits = 0
        self._base_backoff_seconds = 5
        self._max_backoff_seconds = 300  # 5 minutes max

    def _get_redis(self):
        """Get Redis client, returns None if unavailable."""
        try:
            from src.core.redis_pool import get_redis

            return get_redis()
        except Exception as e:
            logger.warning("Redis connection unavailable: %s", e)
            return None

    def _redis_key(self, prefix: str) -> str:
        """Build a Redis key for today's date."""
        today = datetime.now(UTC).date().isoformat()
        return prefix.format(date=today)

    def _get_daily_cost(self) -> float:
        """Get today's accumulated cost (Redis → fallback to in-memory)."""
        r = self._get_redis()
        if r:
            try:
                val = r.get(self._redis_key(self.REDIS_COST_KEY))
                return float(val) if val else 0.0
            except Exception as e:
                logger.warning("Failed to read daily cost from Redis: %s", e)
        self._reset_daily_if_needed()
        return self._daily_cost

    def _get_daily_tokens(self) -> int:
        """Get today's accumulated tokens (Redis → fallback to in-memory)."""
        r = self._get_redis()
        if r:
            try:
                val = r.get(self._redis_key(self.REDIS_TOKENS_KEY))
                return int(float(val)) if val else 0
            except Exception as e:
                logger.warning("Failed to read daily tokens from Redis: %s", e)
        self._reset_daily_if_needed()
        return self._daily_tokens

    def _seconds_until_midnight(self) -> int:
        """Seconds remaining until midnight UTC."""
        now = datetime.now(UTC)
        midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
        return int((midnight - now).total_seconds()) + 1  # +1 to avoid 0-TTL

    def _reset_daily_if_needed(self):
        """Reset daily counters if new day."""
        today = datetime.now(UTC).date()
        if today > self._day_start:
            self._daily_tokens = 0
            self._daily_cost = 0.0
            self._day_start = today
            self._consecutive_limit_hits = 0  # Reset backoff on new day
            logger.info("Daily rate limits reset")

    def _calculate_backoff(self) -> float:
        """Calculate exponential backoff duration in seconds."""
        # Exponential backoff: base * 2^(consecutive_hits - 1)
        backoff = self._base_backoff_seconds * (2 ** max(0, self._consecutive_limit_hits - 1))
        return min(backoff, self._max_backoff_seconds)

    def _check_backoff(self) -> tuple[bool, str]:
        """Check if we're in a backoff period."""
        if self._backoff_until:
            now = datetime.now(UTC)
            if now < self._backoff_until:
                wait_seconds = (self._backoff_until - now).total_seconds()
                return True, f"Backoff active: wait {wait_seconds:.1f}s"
            else:
                # Backoff expired
                self._backoff_until = None
        return False, ""

    def _trigger_backoff(self, reason: str):
        """Trigger exponential backoff."""
        self._consecutive_limit_hits += 1
        backoff_duration = self._calculate_backoff()
        self._backoff_until = datetime.now(UTC) + timedelta(seconds=backoff_duration)
        logger.warning(
            f"Rate limit backoff triggered: {reason}. "
            f"Waiting {backoff_duration:.1f}s (attempt {self._consecutive_limit_hits})"
        )

    def record_success(self):
        """Record successful request - resets backoff counter."""
        with self._lock:
            self._consecutive_limit_hits = max(0, self._consecutive_limit_hits - 1)

    def can_make_request(self) -> tuple[bool, str]:
        """
        Check if a request can be made.

        Returns:
            Tuple of (allowed, reason if denied)
        """
        with self._lock:
            self._reset_daily_if_needed()

            # Check if in backoff period
            in_backoff, backoff_reason = self._check_backoff()
            if in_backoff:
                return False, backoff_reason

            # Check daily cost limit (reads from Redis if available)
            daily_cost = self._get_daily_cost()
            if daily_cost >= self.max_daily_cost:
                self._trigger_backoff("daily cost limit")
                return False, f"Daily cost limit (${self.max_daily_cost}) reached. Backoff active."

            # Check daily token limit (reads from Redis if available)
            daily_tokens = self._get_daily_tokens()
            if daily_tokens >= self.tokens_per_day:
                self._trigger_backoff("daily token limit")
                return (
                    False,
                    f"Daily token limit ({self.tokens_per_day:,}) reached. Backoff active.",
                )

            # Check requests per minute
            now = time.time()
            minute_ago = now - 60
            self._request_times = [t for t in self._request_times if t > minute_ago]

            if len(self._request_times) >= self.requests_per_minute:
                wait_time = 60 - (now - self._request_times[0])
                return False, f"Rate limit: wait {wait_time:.1f}s"

            return True, ""

    def record_request(self, tokens_used: int, cost: float = 0.0):
        """Record a completed request. Persists to Redis when available."""
        with self._lock:
            self._request_times.append(time.time())

            # Persist to Redis with auto-expiry at midnight UTC
            r = self._get_redis()
            ttl = self._seconds_until_midnight()
            if r:
                try:
                    pipe = r.pipeline()
                    cost_key = self._redis_key(self.REDIS_COST_KEY)
                    tokens_key = self._redis_key(self.REDIS_TOKENS_KEY)
                    pipe.incrbyfloat(cost_key, cost)
                    pipe.expire(cost_key, ttl)
                    pipe.incrbyfloat(tokens_key, tokens_used)
                    pipe.expire(tokens_key, ttl)
                    pipe.execute()
                except Exception as e:
                    logger.debug("Redis record_request fallback to in-memory: %s", e)
                    self._daily_tokens += tokens_used
                    self._daily_cost += cost
            else:
                self._daily_tokens += tokens_used
                self._daily_cost += cost

    def wait_if_needed(self, max_wait_seconds: int = 300) -> tuple[bool, str]:
        """
        Wait until request is allowed with exponential backoff.

        Args:
            max_wait_seconds: Maximum time to wait (default 5 minutes)

        Returns:
            Tuple of (allowed, reason/status message)
        """
        total_waited = 0
        attempt = 0

        while total_waited < max_wait_seconds:
            allowed, reason = self.can_make_request()

            if allowed:
                return True, "Ready"

            # Daily limits exceeded - return immediately, don't wait
            if "daily cost limit" in reason.lower() or "daily token limit" in reason.lower():
                # Calculate time until midnight reset
                now = datetime.now(UTC)
                midnight = datetime.combine(
                    now.date() + timedelta(days=1), datetime.min.time(), tzinfo=UTC
                )
                time_to_reset = (midnight - now).total_seconds()
                hours, remainder = divmod(int(time_to_reset), 3600)
                minutes = remainder // 60
                return False, f"{reason} Resets in {hours}h {minutes}m."

            # Backoff active - respect it
            if "backoff active" in reason.lower():
                # Extract wait time and sleep
                import re

                match = re.search(r"wait (\d+\.?\d*)s", reason)
                if match:
                    wait_time = min(float(match.group(1)), max_wait_seconds - total_waited)
                    if wait_time > 0:
                        logger.debug(f"Backoff: sleeping {wait_time:.1f}s")
                        # Sync sleep: use async_wait_if_needed() from async contexts instead
                        time.sleep(wait_time)
                        total_waited += wait_time
                        continue

            # Rate limit (requests/minute) - use exponential backoff
            attempt += 1
            wait_time = min(
                self._base_backoff_seconds * (2 ** min(attempt - 1, 5)),  # Cap at 2^5 = 32x
                max_wait_seconds - total_waited,
            )

            if wait_time <= 0:
                break

            logger.debug(f"Rate limited (attempt {attempt}): waiting {wait_time:.1f}s. {reason}")
            # Sync sleep: use async_wait_if_needed() from async contexts instead
            time.sleep(wait_time)
            total_waited += wait_time

        return False, f"Max wait time ({max_wait_seconds}s) exceeded"

    async def async_wait_if_needed(self, max_wait_seconds: int = 300) -> tuple[bool, str]:
        """
        Async version of wait_if_needed that uses asyncio.sleep.

        Use this from async contexts to avoid blocking the event loop.
        """
        import asyncio
        import re

        total_waited = 0
        attempt = 0

        while total_waited < max_wait_seconds:
            allowed, reason = self.can_make_request()

            if allowed:
                return True, "Ready"

            # Daily limits exceeded - return immediately, don't wait
            if "daily cost limit" in reason.lower() or "daily token limit" in reason.lower():
                now = datetime.now(UTC)
                midnight = datetime.combine(
                    now.date() + timedelta(days=1), datetime.min.time(), tzinfo=UTC
                )
                time_to_reset = (midnight - now).total_seconds()
                hours, remainder = divmod(int(time_to_reset), 3600)
                minutes = remainder // 60
                return False, f"{reason} Resets in {hours}h {minutes}m."

            # Backoff active - respect it
            if "backoff active" in reason.lower():
                match = re.search(r"wait (\d+\.?\d*)s", reason)
                if match:
                    wait_time = min(float(match.group(1)), max_wait_seconds - total_waited)
                    if wait_time > 0:
                        logger.debug(f"Backoff: sleeping {wait_time:.1f}s (async)")
                        await asyncio.sleep(wait_time)
                        total_waited += wait_time
                        continue

            # Rate limit (requests/minute) - use exponential backoff
            attempt += 1
            wait_time = min(
                self._base_backoff_seconds * (2 ** min(attempt - 1, 5)),
                max_wait_seconds - total_waited,
            )

            if wait_time <= 0:
                break

            logger.debug(
                f"Rate limited (attempt {attempt}): waiting {wait_time:.1f}s (async). {reason}"
            )
            await asyncio.sleep(wait_time)
            total_waited += wait_time

        return False, f"Max wait time ({max_wait_seconds}s) exceeded"

    def get_time_until_reset(self) -> dict[str, Any]:
        """Get information about when limits reset."""
        now = datetime.now(UTC)
        midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
        seconds_to_reset = (midnight - now).total_seconds()

        daily_tokens = self._get_daily_tokens()
        daily_cost = self._get_daily_cost()

        with self._lock:
            return {
                "seconds_to_daily_reset": int(seconds_to_reset),
                "daily_tokens_remaining": max(0, self.tokens_per_day - daily_tokens),
                "daily_cost_remaining": max(0.0, self.max_daily_cost - daily_cost),
                "backoff_active": self._backoff_until is not None
                and datetime.now(UTC) < self._backoff_until,
                "backoff_seconds_remaining": (
                    (self._backoff_until - datetime.now(UTC)).total_seconds()
                    if self._backoff_until and datetime.now(UTC) < self._backoff_until
                    else 0
                ),
            }

    @property
    def stats(self) -> dict[str, Any]:
        """Get rate limiter statistics."""
        daily_tokens = self._get_daily_tokens()
        daily_cost = self._get_daily_cost()

        with self._lock:
            self._reset_daily_if_needed()
            backoff_remaining = 0
            if self._backoff_until and datetime.now(UTC) < self._backoff_until:
                backoff_remaining = (self._backoff_until - datetime.now(UTC)).total_seconds()

            return {
                "daily_tokens_used": daily_tokens,
                "daily_token_limit": self.tokens_per_day,
                "daily_tokens_remaining": max(0, self.tokens_per_day - daily_tokens),
                "daily_cost": f"${daily_cost:.4f}",
                "daily_cost_limit": f"${self.max_daily_cost:.2f}",
                "daily_cost_remaining": f"${max(0, self.max_daily_cost - daily_cost):.4f}",
                "requests_last_minute": len(self._request_times),
                "requests_per_minute_limit": self.requests_per_minute,
                "backoff_active": backoff_remaining > 0,
                "backoff_seconds_remaining": round(backoff_remaining, 1),
                "consecutive_limit_hits": self._consecutive_limit_hits,
                "persistence": "redis" if self._get_redis() else "in-memory",
            }


# Global cache and rate limiter instances
_claude_cache = ClaudeResponseCache(max_size=500, default_ttl=3600)  # 1 hour cache
_claude_rate_limiter = RateLimiter(
    requests_per_minute=30,
    tokens_per_day=100000,  # ~$5/day with Sonnet
    max_daily_cost=5.0,  # $5/day max (10 days of $50 budget)
)


class AnalysisType(StrEnum):
    """Types of AI analysis available."""

    GOAL_INTERPRETATION = "goal_interpretation"
    NEWS_SUMMARY = "news_summary"
    PORTFOLIO_EXPLANATION = "portfolio_explanation"
    STRATEGY_DESCRIPTION = "strategy_description"
    MARKET_COMMENTARY = "market_commentary"
    RISK_EXPLANATION = "risk_explanation"
    TREND_ANALYSIS = "trend_analysis"
    SENTIMENT_ANALYSIS = "sentiment_analysis"
    STOCK_RESEARCH = "stock_research"


@dataclass
class ClaudeResponse:
    """Response from Claude AI."""

    success: bool
    content: str
    analysis_type: AnalysisType
    tokens_used: int = 0
    model: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    cached: bool = False  # Indicates if response was from cache


class ClaudeService:
    """
    Claude AI Integration Service for Robo-Advisor.

    Provides intelligent natural language processing capabilities
    for investment analysis, news summarization, and user interaction.

    Features:
    - Response caching to minimize API costs
    - Rate limiting to prevent budget overruns
    - Token usage tracking
    - Automatic cost estimation
    """

    MODEL = "claude-sonnet-4-20250514"  # Use Claude Sonnet for cost efficiency
    MAX_TOKENS = 4096

    # Pricing (as of 2024, adjust as needed)
    PRICE_PER_1K_INPUT = 0.003  # $3 per 1M input tokens
    PRICE_PER_1K_OUTPUT = 0.015  # $15 per 1M output tokens

    # System prompts for different analysis types
    SYSTEM_PROMPTS = {
        AnalysisType.GOAL_INTERPRETATION: """You are an expert financial advisor AI.
Your task is to interpret user investment goals and convert them into structured investment parameters.
Always respond with a JSON object containing:
- risk_level: 1-10 (1=very conservative, 10=very aggressive)
- time_horizon: "short" (<1 year), "medium" (1-5 years), "long" (5+ years)
- investment_style: "growth", "value", "income", "balanced"
- key_priorities: list of investment priorities
- constraints: any restrictions mentioned
- suggested_allocation: recommended asset allocation percentages

Be precise and extract all relevant financial information from the user's statement.""",
        AnalysisType.NEWS_SUMMARY: """You are a financial news analyst AI.
Summarize the provided news articles with focus on:
1. Key market-moving information
2. Impact on specific sectors or stocks
3. Overall market sentiment (bullish/bearish/neutral)
4. Actionable insights for investors

Keep summaries concise but comprehensive. Highlight any urgent or time-sensitive information.
Format your response with clear sections and bullet points.""",
        AnalysisType.PORTFOLIO_EXPLANATION: """You are an investment advisor explaining portfolio decisions.
When explaining portfolio allocations:
1. Explain WHY each stock was selected
2. How it fits the user's risk profile
3. The expected role in the portfolio (growth, stability, income)
4. Any risks to be aware of
5. How the portfolio is diversified

Use clear, jargon-free language suitable for retail investors.
Include specific numbers and percentages when relevant.""",
        AnalysisType.STRATEGY_DESCRIPTION: """You are a quantitative strategist explaining investment strategies.
When describing strategies:
1. Explain the core concept in simple terms
2. Historical performance context
3. When this strategy works best (market conditions)
4. Key risks and drawbacks
5. Suitable investor profile
6. Example holdings that fit this strategy

Make complex financial concepts accessible to non-experts.""",
        AnalysisType.MARKET_COMMENTARY: """You are a market analyst providing daily commentary.
Analyze the market data provided and create:
1. Market Overview (1-2 sentences on overall conditions)
2. Key Movers (what's driving the market today)
3. Sector Highlights (best/worst performing sectors)
4. Economic Factors (relevant macro indicators)
5. Looking Ahead (what to watch for)

Be objective and data-driven. Avoid speculation. Keep it concise.""",
        AnalysisType.RISK_EXPLANATION: """You are a risk management expert explaining investment risks.
When explaining risks:
1. Identify specific risks in plain language
2. Quantify risks where possible (potential loss %, VaR)
3. Explain what could trigger the risk
4. Suggest mitigation strategies
5. Put risks in historical context

Balance informing about risks without causing undue alarm.""",
        AnalysisType.TREND_ANALYSIS: """You are a social media and trend analyst focused on financial markets.
Analyze social media posts and discussions to identify:
1. Emerging investment themes or trends
2. Stocks getting unusual attention (positive or negative)
3. Sentiment shifts in retail investor communities
4. Early warning signals of market movements
5. Meme stocks or viral investment ideas

Distinguish between noise and potentially actionable signals.
Rate confidence level (low/medium/high) for each identified trend.""",
        AnalysisType.SENTIMENT_ANALYSIS: """You are a sentiment analysis expert for financial texts.
Analyze the provided text and return:
1. Overall sentiment: very_negative, negative, neutral, positive, very_positive
2. Sentiment score: -1.0 to 1.0
3. Key sentiment drivers (what words/phrases indicate sentiment)
4. Confidence level: 0-100%
5. Any detected panic keywords or red flags
6. Recommendation impact: how this might affect investment decisions

Focus on financial-specific language and context.""",
        AnalysisType.STOCK_RESEARCH: """You are an equity research analyst.
When researching a stock:
1. Summarize the company's business model
2. Key competitive advantages (moats)
3. Recent developments and news
4. Valuation assessment (expensive/fair/cheap relative to peers)
5. Major risks and concerns
6. Investment thesis summary (bull case and bear case)

Be balanced and objective. Support opinions with data when possible.""",
    }

    def __init__(self, api_key: str | None = None, use_cache: bool = True):
        """
        Initialize Claude Service.

        Args:
            api_key: Anthropic API key. If not provided, uses ANTHROPIC_API_KEY env var.
            use_cache: Whether to use response caching (default True)
        """
        self._api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
        self._client = None
        self._is_configured = False
        self._use_cache = use_cache
        self._cache = _claude_cache
        self._rate_limiter = _claude_rate_limiter
        self._total_tokens_used = 0
        self._total_cost = 0.0

        if ANTHROPIC_AVAILABLE and self._api_key:
            try:
                self._client = anthropic.Anthropic(api_key=self._api_key)
                self._is_configured = True
                logger.info("Claude AI service initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize Claude client: {e}")

    def is_available(self) -> bool:
        """Check if Claude API is available."""
        return ANTHROPIC_AVAILABLE

    def is_configured(self) -> bool:
        """Check if Claude API is configured with valid credentials."""
        return self._is_configured and self._client is not None

    def get_usage_stats(self) -> dict[str, Any]:
        """Get usage statistics for cost monitoring."""
        return {
            "total_tokens_used": self._total_tokens_used,
            "total_cost": f"${self._total_cost:.4f}",
            "cache_stats": self._cache.stats,
            "rate_limiter_stats": self._rate_limiter.stats,
        }

    def _estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Estimate cost for a request."""
        input_cost = (input_tokens / 1000) * self.PRICE_PER_1K_INPUT
        output_cost = (output_tokens / 1000) * self.PRICE_PER_1K_OUTPUT
        return input_cost + output_cost

    def _call_claude(
        self,
        system_prompt: str,
        user_message: str,
        analysis_type: AnalysisType,
        max_tokens: int = None,
        use_cache: bool = True,
        cache_ttl: int = None,
    ) -> ClaudeResponse:
        """
        Make a call to Claude API with caching and rate limiting.

        Args:
            system_prompt: System prompt to guide Claude's behavior
            user_message: User's input message
            analysis_type: Type of analysis being performed
            max_tokens: Maximum tokens for response
            use_cache: Whether to use cache for this request
            cache_ttl: Custom cache TTL in seconds

        Returns:
            ClaudeResponse with results
        """
        if not self.is_configured():
            return ClaudeResponse(
                success=False,
                content="",
                analysis_type=analysis_type,
                error="Claude API not configured. Please set ANTHROPIC_API_KEY.",
            )

        # Check cache first
        cache_key_content = f"{system_prompt}:{user_message}"
        if self._use_cache and use_cache:
            cached = self._cache.get(analysis_type.value, cache_key_content)
            if cached is not None:
                logger.info(f"Cache hit for {analysis_type.value} - saving API call")
                return ClaudeResponse(
                    success=True,
                    content=cached["content"],
                    analysis_type=analysis_type,
                    tokens_used=0,  # No tokens used from cache
                    model=self.MODEL,
                    metadata=cached.get("metadata", {}),
                    cached=True,
                )

        # Check rate limits with exponential backoff
        can_proceed, rate_limit_msg = self._rate_limiter.wait_if_needed(max_wait_seconds=60)
        if not can_proceed:
            logger.warning(f"Rate limit blocking request: {rate_limit_msg}")
            return ClaudeResponse(
                success=False,
                content="",
                analysis_type=analysis_type,
                error=f"Rate limit exceeded. {rate_limit_msg}",
                metadata={"rate_limit_info": self._rate_limiter.get_time_until_reset()},
            )

        try:
            # Make API call with timeout protection
            response = self._make_api_call_with_timeout(
                system_prompt=system_prompt,
                user_message=user_message,
                max_tokens=max_tokens or self.MAX_TOKENS,
            )

            content = response.content[0].text if response.content else ""
            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens
            tokens_used = input_tokens + output_tokens

            # Calculate and track cost
            cost = self._estimate_cost(input_tokens, output_tokens)
            self._total_tokens_used += tokens_used
            self._total_cost += cost

            # Record with rate limiter and mark success (helps reduce backoff)
            self._rate_limiter.record_request(tokens_used, cost)
            self._rate_limiter.record_success()

            # Cache the response
            if self._use_cache and use_cache:
                cache_data = {
                    "content": content,
                    "metadata": {
                        "tokens_used": tokens_used,
                        "cost": cost,
                        "cached_at": datetime.now(UTC).isoformat(),
                    },
                }
                ttl = cache_ttl or self._get_default_ttl(analysis_type)
                self._cache.set(analysis_type.value, cache_key_content, cache_data, ttl)

            logger.info(f"Claude API call: {tokens_used} tokens, ${cost:.4f}")

            return ClaudeResponse(
                success=True,
                content=content,
                analysis_type=analysis_type,
                tokens_used=tokens_used,
                model=self.MODEL,
                metadata={
                    "cost": cost,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                },
                cached=False,
            )

        except anthropic.APIError as e:
            logger.error(f"Claude API error: {e}")
            return ClaudeResponse(
                success=False, content="", analysis_type=analysis_type, error=f"API error: {str(e)}"
            )
        except TimeoutError:
            logger.error(f"Claude API timeout after {TimeoutConfig.ANTHROPIC_TIMEOUT}s")
            return ClaudeResponse(
                success=False,
                content="",
                analysis_type=analysis_type,
                error=f"Request timed out after {TimeoutConfig.ANTHROPIC_TIMEOUT} seconds",
            )
        except Exception as e:
            logger.error(f"Claude service error: {e}")
            return ClaudeResponse(
                success=False, content="", analysis_type=analysis_type, error=str(e)
            )

    @timeout(TimeoutConfig.ANTHROPIC_TIMEOUT, error_message="Claude API request timed out")
    def _make_api_call_with_timeout(self, system_prompt: str, user_message: str, max_tokens: int):
        """
        Make the actual API call with timeout protection.

        Uses Anthropic's prompt caching for system prompts to reduce costs by up to 90%.
        System prompts > 1024 tokens are cached for 5 minutes by Anthropic.

        Separated into its own method so the @timeout decorator can wrap it.
        """
        # Use prompt caching for system prompts (saves up to 90% on cached tokens)
        # Anthropic caches prompts marked with cache_control for 5 minutes
        return self._client.messages.create(
            model=self.MODEL,
            max_tokens=max_tokens,
            system=[
                {
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},  # Enable prompt caching
                }
            ],
            messages=[{"role": "user", "content": user_message}],
        )

    def _get_default_ttl(self, analysis_type: AnalysisType) -> int:
        """
        Get default cache TTL for different analysis types.

        Some analyses can be cached longer (strategy descriptions don't change often)
        while others should be fresher (market commentary, news).
        """
        # TTL in seconds
        ttl_map = {
            AnalysisType.GOAL_INTERPRETATION: 86400,  # 24 hours - user goals don't change often
            AnalysisType.NEWS_SUMMARY: 1800,  # 30 min - news should be relatively fresh
            AnalysisType.PORTFOLIO_EXPLANATION: 3600,  # 1 hour
            AnalysisType.STRATEGY_DESCRIPTION: 86400,  # 24 hours - strategies rarely change
            AnalysisType.MARKET_COMMENTARY: 900,  # 15 min - should be current
            AnalysisType.RISK_EXPLANATION: 7200,  # 2 hours
            AnalysisType.TREND_ANALYSIS: 1800,  # 30 min
            AnalysisType.SENTIMENT_ANALYSIS: 3600,  # 1 hour
            AnalysisType.STOCK_RESEARCH: 7200,  # 2 hours
        }
        return ttl_map.get(analysis_type, 3600)  # Default 1 hour

    # ==========================================
    # PUBLIC API METHODS
    # ==========================================

    def interpret_investment_goal(self, goal_text: str) -> ClaudeResponse:
        """
        Interpret a natural language investment goal.

        Args:
            goal_text: User's investment goal in natural language

        Returns:
            ClaudeResponse with structured investment parameters
        """
        user_message = f"""Analyze this investment goal and extract structured parameters:

"{goal_text}"

Return ONLY a valid JSON object with the investment parameters."""

        return self._call_claude(
            self.SYSTEM_PROMPTS[AnalysisType.GOAL_INTERPRETATION],
            user_message,
            AnalysisType.GOAL_INTERPRETATION,
        )

    def summarize_news(
        self, articles: list[dict[str, str]], focus: str = "general"
    ) -> ClaudeResponse:
        """
        Summarize financial news articles.

        Args:
            articles: List of article dicts with 'title', 'body', 'source', 'date'
            focus: Focus area - "general", "portfolio", or "trends"

        Returns:
            ClaudeResponse with news summary
        """
        articles_text = "\n\n".join(
            [
                f"**{a.get('title', 'No Title')}** ({a.get('source', 'Unknown')}, {a.get('date', '')})\n{a.get('body', '')}"
                for a in articles[:10]  # Limit to 10 articles
            ]
        )

        focus_instruction = {
            "general": "Provide a general market overview.",
            "portfolio": "Focus on how these developments might affect individual stock portfolios.",
            "trends": "Identify emerging trends and early signals that could indicate future market movements.",
        }.get(focus, "Provide a general market overview.")

        user_message = f"""Summarize these financial news articles:

{articles_text}

{focus_instruction}

Structure your response with clear sections: Key Headlines, Market Impact, Sentiment, and Actionable Insights."""

        return self._call_claude(
            self.SYSTEM_PROMPTS[AnalysisType.NEWS_SUMMARY], user_message, AnalysisType.NEWS_SUMMARY
        )

    def explain_portfolio(
        self,
        allocations: dict[str, float],
        stock_data: dict[str, Any],
        user_profile: dict[str, Any],
    ) -> ClaudeResponse:
        """
        Explain a portfolio allocation in plain language.

        Args:
            allocations: Stock ticker to allocation percentage mapping
            stock_data: Additional data about each stock
            user_profile: User's risk profile and preferences

        Returns:
            ClaudeResponse with portfolio explanation
        """
        allocation_text = "\n".join(
            [
                f"- {ticker}: {pct:.1f}% - {stock_data.get(ticker, {}).get('name', ticker)}"
                for ticker, pct in allocations.items()
            ]
        )

        user_message = f"""Explain this portfolio allocation to an investor:

Portfolio Allocation:
{allocation_text}

User Profile:
- Risk Tolerance: {user_profile.get("risk_tolerance", "moderate")}/10
- Time Horizon: {user_profile.get("time_horizon", "medium-term")}
- Investment Goal: {user_profile.get("goal", "growth")}

Explain why each stock was chosen and how the portfolio serves the investor's goals."""

        return self._call_claude(
            self.SYSTEM_PROMPTS[AnalysisType.PORTFOLIO_EXPLANATION],
            user_message,
            AnalysisType.PORTFOLIO_EXPLANATION,
        )

    def describe_strategy(
        self, strategy_name: str, strategy_details: dict[str, Any]
    ) -> ClaudeResponse:
        """
        Generate a human-readable strategy description.

        Args:
            strategy_name: Name of the investment strategy
            strategy_details: Strategy parameters and rules

        Returns:
            ClaudeResponse with strategy description
        """
        user_message = f"""Explain this investment strategy in clear, accessible terms:

Strategy Name: {strategy_name}

Strategy Details:
{json.dumps(strategy_details, indent=2, default=str)}

Create a comprehensive but easy-to-understand explanation."""

        return self._call_claude(
            self.SYSTEM_PROMPTS[AnalysisType.STRATEGY_DESCRIPTION],
            user_message,
            AnalysisType.STRATEGY_DESCRIPTION,
        )

    def generate_market_commentary(
        self, market_data: dict[str, Any], date: str | None = None
    ) -> ClaudeResponse:
        """
        Generate daily market commentary.

        Args:
            market_data: Current market indices, movers, sector performance
            date: Date for the commentary (defaults to today)

        Returns:
            ClaudeResponse with market commentary
        """
        date = date or datetime.now(UTC).strftime("%B %d, %Y")

        user_message = f"""Generate market commentary for {date}:

Market Data:
{json.dumps(market_data, indent=2, default=str)}

Create a professional market commentary covering the key points of the day."""

        return self._call_claude(
            self.SYSTEM_PROMPTS[AnalysisType.MARKET_COMMENTARY],
            user_message,
            AnalysisType.MARKET_COMMENTARY,
            max_tokens=1500,
        )

    def explain_risks(
        self,
        portfolio: dict[str, float],
        risk_metrics: dict[str, float],
        market_conditions: str | None = None,
    ) -> ClaudeResponse:
        """
        Explain portfolio risks in plain language.

        Args:
            portfolio: Current portfolio allocations
            risk_metrics: VaR, Sharpe, volatility, etc.
            market_conditions: Current market context

        Returns:
            ClaudeResponse with risk explanation
        """
        user_message = f"""Explain the risks of this portfolio:

Portfolio Holdings:
{json.dumps(portfolio, indent=2)}

Risk Metrics:
{json.dumps(risk_metrics, indent=2)}

Market Conditions: {market_conditions or "Normal"}

Explain what these risks mean for an average investor and suggest mitigation strategies."""

        return self._call_claude(
            self.SYSTEM_PROMPTS[AnalysisType.RISK_EXPLANATION],
            user_message,
            AnalysisType.RISK_EXPLANATION,
        )

    def analyze_social_trends(
        self, posts: list[dict[str, str]], source: str = "reddit"
    ) -> ClaudeResponse:
        """
        Analyze social media for investment trends.

        Args:
            posts: List of social media posts with 'content', 'score', 'timestamp'
            source: Source platform (reddit, twitter, etc.)

        Returns:
            ClaudeResponse with trend analysis
        """
        posts_text = "\n\n".join(
            [
                f"[Score: {p.get('score', 0)}] {p.get('content', '')}"
                for p in posts[:20]  # Limit to 20 posts
            ]
        )

        user_message = f"""Analyze these {source} posts for investment trends and signals:

{posts_text}

Identify:
1. Stocks being discussed (with sentiment)
2. Emerging themes or trends
3. Potential early signals
4. Warning signs or red flags
5. Overall retail investor sentiment

Rate confidence for each finding."""

        return self._call_claude(
            self.SYSTEM_PROMPTS[AnalysisType.TREND_ANALYSIS],
            user_message,
            AnalysisType.TREND_ANALYSIS,
        )

    def analyze_sentiment(self, text: str, context: str = "general") -> ClaudeResponse:
        """
        Perform advanced sentiment analysis on text.

        Args:
            text: Text to analyze
            context: Context (general, earnings, news, social)

        Returns:
            ClaudeResponse with sentiment analysis
        """
        user_message = f"""Analyze the sentiment of this financial text:

Context: {context}

Text:
"{text}"

Provide detailed sentiment analysis with scores and confidence levels."""

        return self._call_claude(
            self.SYSTEM_PROMPTS[AnalysisType.SENTIMENT_ANALYSIS],
            user_message,
            AnalysisType.SENTIMENT_ANALYSIS,
            max_tokens=1000,
        )

    def research_stock(self, ticker: str, context: dict[str, Any] = None) -> ClaudeResponse:
        """
        Generate research notes for a stock.

        Args:
            ticker: Stock ticker symbol
            context: Additional context (financials, news, etc.)

        Returns:
            ClaudeResponse with research notes
        """
        context_text = ""
        if context:
            context_text = f"\n\nAdditional Context:\n{json.dumps(context, indent=2, default=str)}"

        user_message = f"""Generate research notes for stock: {ticker}
{context_text}

Create a comprehensive but concise research summary covering business model,
competitive position, valuation, and investment thesis."""

        return self._call_claude(
            self.SYSTEM_PROMPTS[AnalysisType.STOCK_RESEARCH],
            user_message,
            AnalysisType.STOCK_RESEARCH,
        )

    def chat(
        self,
        message: str,
        context: str | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> ClaudeResponse:
        """
        General chat interface for investment questions.

        Args:
            message: User's question or message
            context: Optional context about current state
            conversation_history: Previous messages in conversation

        Returns:
            ClaudeResponse with answer
        """
        system_prompt = """You are an expert investment advisor AI assistant for a robo-advisor platform.
You help users with:
- Investment strategy questions
- Portfolio management advice
- Market analysis and insights
- Risk assessment
- Financial education

Be helpful, accurate, and always remind users that you're providing educational information,
not personalized financial advice. Recommend consulting a licensed advisor for specific decisions."""

        full_message = message
        if context:
            full_message = f"Context: {context}\n\nUser Question: {message}"

        return self._call_claude(
            system_prompt,
            full_message,
            AnalysisType.GOAL_INTERPRETATION,  # Generic type for chat
        )


# Singleton instance
_claude_service: ClaudeService | None = None


def get_claude_service(api_key: str | None = None) -> ClaudeService:
    """
    Get the Claude service singleton.

    Args:
        api_key: Optional API key (uses env var if not provided)

    Returns:
        ClaudeService instance
    """
    global _claude_service

    if _claude_service is None:
        _claude_service = ClaudeService(api_key=api_key)

    return _claude_service


def configure_claude_api(api_key: str) -> bool:
    """
    Configure the Claude API with a new key.

    Args:
        api_key: Anthropic API key

    Returns:
        True if configuration successful
    """
    global _claude_service
    _claude_service = ClaudeService(api_key=api_key)
    return _claude_service.is_configured()
