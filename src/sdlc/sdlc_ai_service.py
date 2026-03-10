"""
SDLC AI Service

Dedicated Anthropic client for the SDLC system, isolated from the main
UnifiedAIService used by the investment analysis agents.

Responsibilities:
- Opus 4.6 calls: full 1M-token context, no budget constraint
- Sonnet 4.6 calls: pre-call token counting via count_tokens(), hard 120K limit
- Circuit breaker: CLOSED/OPEN/HALF_OPEN (uses canonical src.utils.resilience.CircuitBreaker)
- Cost tracking: accumulates per-call cost, raises BudgetExceededError on cap
- Tool dispatch: passes tool_use definitions to Claude API per-agent

The ANTHROPIC_API_KEY used here is SDLC_ANTHROPIC_API_KEY — separate from
the main ANTHROPIC_API_KEY so billing and rate limits are isolated.
"""

import threading
from typing import Any

import anthropic

from src.sdlc.exceptions import BudgetExceededError, ContextBudgetError
from src.utils.logger import get_logger
from src.utils.resilience import CircuitBreaker

logger = get_logger(__name__)

# Pricing per million tokens (Anthropic pricing as of 2026-02)
_OPUS_INPUT_PRICE_PER_M = 15.0
_OPUS_OUTPUT_PRICE_PER_M = 75.0
_SONNET_INPUT_PRICE_PER_M = 3.0
_SONNET_OUTPUT_PRICE_PER_M = 15.0


# =============================================================================
# SDLC AI SERVICE
# =============================================================================


class SDLCAIService:
    """
    Dedicated Anthropic client for the SDLC orchestrator and agents.

    Usage:
        service = SDLCAIService(api_key="sk-ant-...", max_cost_per_run_usd=10.0)

        # Opus call (orchestrator — no token budget)
        response = await service.opus_call(
            system="You are the SDLC orchestrator...",
            messages=[{"role": "user", "content": "..."}],
        )

        # Sonnet call (agent — 120K token budget enforced)
        response = await service.sonnet_call(
            agent_name="requirements_agent",
            system="You are the RequirementsAgent...",
            messages=[{"role": "user", "content": "..."}],
            tools=[...],  # tool_use definitions
        )
    """

    SONNET_TOKEN_BUDGET = 120_000  # 60% of Sonnet's 200K context window

    def __init__(
        self,
        api_key: str,
        opus_model: str = "claude-opus-4-6",
        sonnet_model: str = "claude-sonnet-4-6",
        max_cost_per_run_usd: float = 10.0,
    ) -> None:
        self._client = anthropic.Anthropic(api_key=api_key)
        self._async_client = anthropic.AsyncAnthropic(api_key=api_key)
        self.opus_model = opus_model
        self.sonnet_model = sonnet_model
        self.max_cost_per_run_usd = max_cost_per_run_usd

        self._run_cost_usd: float = 0.0
        self._cost_lock = threading.Lock()

        self._circuit = CircuitBreaker(name="anthropic_sdlc", failure_threshold=5, reset_timeout=60)

    # ------------------------------------------------------------------
    # Cost tracking
    # ------------------------------------------------------------------

    def reset_run_cost(self) -> None:
        with self._cost_lock:
            self._run_cost_usd = 0.0

    def get_run_cost(self) -> float:
        with self._cost_lock:
            return self._run_cost_usd

    def _add_cost(self, input_tokens: int, output_tokens: int, is_opus: bool) -> float:
        """Calculate and accumulate cost; raise BudgetExceededError if cap hit."""
        if is_opus:
            cost = (
                input_tokens * _OPUS_INPUT_PRICE_PER_M / 1_000_000
                + output_tokens * _OPUS_OUTPUT_PRICE_PER_M / 1_000_000
            )
        else:
            cost = (
                input_tokens * _SONNET_INPUT_PRICE_PER_M / 1_000_000
                + output_tokens * _SONNET_OUTPUT_PRICE_PER_M / 1_000_000
            )

        with self._cost_lock:
            self._run_cost_usd += cost
            total = self._run_cost_usd

        if total > self.max_cost_per_run_usd:
            raise BudgetExceededError(current_cost_usd=total, limit_usd=self.max_cost_per_run_usd)
        return cost

    # ------------------------------------------------------------------
    # Token counting (synchronous — used before each Sonnet call)
    # ------------------------------------------------------------------

    def count_tokens(
        self,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> int:
        """
        Call Anthropic count_tokens API to get exact token count for a prompt.
        Used by ContextManager to enforce the 120K Sonnet budget before sending.
        """
        kwargs: dict[str, Any] = {
            "model": model,
            "system": system,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
        response = self._client.messages.count_tokens(**kwargs)
        return response.input_tokens

    # ------------------------------------------------------------------
    # Opus call (orchestrator — no token budget constraint)
    # ------------------------------------------------------------------

    async def opus_call(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 8192,
    ) -> dict[str, Any]:
        """
        Make a Claude Opus 4.6 API call for the orchestrator.

        Returns a dict with keys: content (str), input_tokens (int),
        output_tokens (int), cost_usd (float), stop_reason (str).
        """
        can_exec, reason = self._circuit.can_execute()
        if not can_exec:
            raise RuntimeError(f"SDLC Anthropic circuit is open: {reason}")

        kwargs: dict[str, Any] = {
            "model": self.opus_model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools

        try:
            response = await self._async_client.messages.create(**kwargs)
            self._circuit.record_success()

            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens
            cost = self._add_cost(input_tokens, output_tokens, is_opus=True)

            content = _extract_text(response)
            tool_calls = _extract_tool_calls(response)

            logger.info(
                "Opus call: in=%d out=%d cost=$%.4f stop=%s",
                input_tokens,
                output_tokens,
                cost,
                response.stop_reason,
            )
            return {
                "content": content,
                "tool_calls": tool_calls,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": cost,
                "stop_reason": response.stop_reason,
                "model": self.opus_model,
            }

        except BudgetExceededError:
            raise
        except Exception as exc:
            self._circuit.record_failure(str(exc))
            logger.error("Opus API call failed: %s", exc, exc_info=True)
            raise

    # ------------------------------------------------------------------
    # Sonnet call (agents — 120K token budget enforced)
    # ------------------------------------------------------------------

    async def sonnet_call(
        self,
        agent_name: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 8192,
    ) -> dict[str, Any]:
        """
        Make a Claude Sonnet 4.6 API call for a specialist agent.

        Counts tokens before the call; raises ContextBudgetError if the
        prompt exceeds 120K tokens even after memory pruning (caller must
        invoke ContextManager.prune() first and pass the pruned messages).

        Returns a dict with keys: content (str), tool_calls (list),
        input_tokens (int), output_tokens (int), cost_usd (float),
        stop_reason (str).
        """
        token_count = self.count_tokens(
            model=self.sonnet_model,
            system=system,
            messages=messages,
            tools=tools,
        )
        if token_count > self.SONNET_TOKEN_BUDGET:
            raise ContextBudgetError(
                agent_name=agent_name,
                token_count=token_count,
                budget=self.SONNET_TOKEN_BUDGET,
            )

        can_exec, reason = self._circuit.can_execute()
        if not can_exec:
            raise RuntimeError(f"SDLC Anthropic circuit is open: {reason}")

        kwargs: dict[str, Any] = {
            "model": self.sonnet_model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools

        try:
            response = await self._async_client.messages.create(**kwargs)
            self._circuit.record_success()

            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens
            cost = self._add_cost(input_tokens, output_tokens, is_opus=False)

            content = _extract_text(response)
            tool_calls = _extract_tool_calls(response)

            logger.info(
                "Sonnet call [%s]: in=%d/%d out=%d cost=$%.4f stop=%s",
                agent_name,
                input_tokens,
                self.SONNET_TOKEN_BUDGET,
                output_tokens,
                cost,
                response.stop_reason,
            )
            return {
                "content": content,
                "tool_calls": tool_calls,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": cost,
                "stop_reason": response.stop_reason,
                "model": self.sonnet_model,
            }

        except (BudgetExceededError, ContextBudgetError):
            raise
        except Exception as exc:
            self._circuit.record_failure(str(exc))
            logger.error("Sonnet API call [%s] failed: %s", agent_name, exc, exc_info=True)
            raise

    # ------------------------------------------------------------------
    # Agentic loop helper — handles tool_use stop_reason
    # ------------------------------------------------------------------

    async def run_agent_loop(
        self,
        agent_name: str,
        system: str,
        initial_messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        tool_executor: Any,  # callable(tool_name, tool_input) -> Any
        is_opus: bool = False,
        max_iterations: int = 20,
    ) -> dict[str, Any]:
        """
        Agentic loop: call Claude, execute tool calls, re-submit results,
        repeat until stop_reason == "end_turn" or max_iterations reached.

        tool_executor must be an awaitable callable:
            async def executor(tool_name: str, tool_input: dict) -> Any: ...

        Returns the final response dict (same shape as sonnet_call/opus_call).
        """
        messages = list(initial_messages)
        last_response: dict[str, Any] = {}
        total_input_tokens = 0
        total_output_tokens = 0
        total_cost = 0.0
        consecutive_errors = 0
        _MAX_CONSECUTIVE_ERRORS = 3

        for iteration in range(max_iterations):
            if is_opus:
                resp = await self.opus_call(system=system, messages=messages, tools=tools)
            else:
                resp = await self.sonnet_call(
                    agent_name=agent_name, system=system, messages=messages, tools=tools
                )

            total_input_tokens += resp["input_tokens"]
            total_output_tokens += resp["output_tokens"]
            total_cost += resp["cost_usd"]
            last_response = resp

            if resp["stop_reason"] != "tool_use" or not resp["tool_calls"]:
                break

            # Execute all tool calls in this turn
            tool_results = []
            turn_has_error = False
            for tc in resp["tool_calls"]:
                tool_name = tc["name"]
                tool_input = tc["input"]
                tool_use_id = tc["id"]
                try:
                    result = await tool_executor(tool_name, tool_input)
                    result_str = str(result)
                    # Detect pytest "no tests collected" (exit=4) or similar failures
                    if "exit=4" in result_str or "tests=0 failures=0" in result_str:
                        turn_has_error = True
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": tool_use_id,
                            "content": result_str,
                        }
                    )
                except Exception as exc:
                    logger.error("Tool '%s' failed in agent '%s': %s", tool_name, agent_name, exc)
                    turn_has_error = True
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": tool_use_id,
                            "content": f"ERROR: {exc}",
                            "is_error": True,
                        }
                    )

            consecutive_errors = consecutive_errors + 1 if turn_has_error else 0
            if consecutive_errors >= _MAX_CONSECUTIVE_ERRORS:
                logger.warning(
                    "Agent loop [%s] aborting: %d consecutive tool failures",
                    agent_name,
                    consecutive_errors,
                )
                # Inject a final message telling the agent to wrap up
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tool_results[-1]["tool_use_id"],
                        "content": (
                            "SYSTEM: Tool has failed 3 times consecutively. "
                            "Stop retrying and produce your final <output> now."
                        ),
                    }
                )

            # Append assistant turn + tool results to messages
            assistant_blocks = _build_assistant_content(resp)
            messages.append({"role": "assistant", "content": assistant_blocks})
            messages.append({"role": "user", "content": tool_results})

            logger.debug(
                "Agent loop [%s] iteration %d: %d tool calls processed",
                agent_name,
                iteration + 1,
                len(resp["tool_calls"]),
            )

        last_response["input_tokens"] = total_input_tokens
        last_response["output_tokens"] = total_output_tokens
        last_response["cost_usd"] = total_cost
        return last_response


# =============================================================================
# HELPERS
# =============================================================================


def _extract_text(response: anthropic.types.Message) -> str:
    """Concatenate all text blocks from a message response."""
    parts = []
    for block in response.content:
        if hasattr(block, "text"):
            parts.append(block.text)
    return "\n".join(parts)


def _extract_tool_calls(response: anthropic.types.Message) -> list[dict[str, Any]]:
    """Extract tool_use blocks from a message response."""
    calls = []
    for block in response.content:
        if block.type == "tool_use":
            calls.append({"id": block.id, "name": block.name, "input": block.input})
    return calls


def _build_assistant_content(resp: dict[str, Any]) -> list[dict[str, Any]]:
    """Rebuild assistant content blocks for the next message in the loop."""
    blocks: list[dict[str, Any]] = []
    if resp.get("content"):
        blocks.append({"type": "text", "text": resp["content"]})
    for tc in resp.get("tool_calls", []):
        blocks.append(
            {"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc["input"]}
        )
    return blocks
