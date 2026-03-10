"""
Context Manager

Enforces token budgets for Sonnet agents by pruning injected memories
until the prompt fits within the limit.

Algorithm:
    1. Start with top-N memories sorted by composite relevance score
    2. Build the full message list: system context + task + memories + instructions
    3. Call SDLCAIService.count_tokens() (synchronous Anthropic API call)
    4. If token count <= budget: proceed
    5. Else: pop the least-relevant memory and re-count (repeat)
    6. If count still exceeds budget with zero memories: raise ContextBudgetError

The ContextManager is stateless; instantiate once and call prepare() per agent run.
"""

from typing import Any

from src.sdlc.exceptions import ContextBudgetError
from src.sdlc.sdlc_ai_service import SDLCAIService
from src.utils.logger import get_logger

logger = get_logger(__name__)

TOKEN_BUDGET = 120_000  # 60% of Sonnet's 200K context window


class ContextManager:
    """
    Builds and prunes Sonnet agent message lists to stay within the token budget.

    Usage:
        cm = ContextManager(ai_service)
        pruned_messages, memories_used = await cm.prepare(
            agent_name="requirements_agent",
            system_prompt="...",
            task_message="...",
            memories=[...],   # List of memory dicts, pre-sorted by relevance
            tools=[...],      # Tool definitions for token counting
        )
    """

    def __init__(self, ai_service: SDLCAIService) -> None:
        self._svc = ai_service

    async def prepare(
        self,
        agent_name: str,
        system_prompt: str,
        task_message: str,
        memories: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        token_budget_override: int | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Build a pruned message list that fits within the Sonnet token budget.

        Args:
            agent_name: Name used in error messages and logs.
            system_prompt: The agent's full system prompt (already assembled).
            task_message: The user-turn task description.
            memories: Memory dicts sorted descending by relevance (best first).
                      Each dict must have at least: {id, title, content, tags}.
            tools: Tool definitions to include in token counting.
            token_budget_override: Per-agent budget from SDLCAgentConfig.token_budget.
                                   If None, uses the global TOKEN_BUDGET default.

        Returns:
            (messages, memories_used)
            messages: The final message list to pass to sonnet_call().
            memories_used: The subset of memories actually included.
        """
        budget = token_budget_override if token_budget_override else TOKEN_BUDGET
        working_memories = list(memories)  # copy so we don't mutate caller's list
        iterations = 0

        while True:
            messages = self._build_messages(task_message, working_memories)
            token_count = self._svc.count_tokens(
                model=self._svc.sonnet_model,
                system=system_prompt,
                messages=messages,
                tools=tools,
            )
            iterations += 1

            if token_count <= budget:
                logger.info(
                    "Context ready [%s]: %d/%d tokens, %d memories injected (%d prune iterations)",
                    agent_name,
                    token_count,
                    budget,
                    len(working_memories),
                    iterations,
                )
                return messages, working_memories

            if not working_memories:
                raise ContextBudgetError(
                    agent_name=agent_name,
                    token_count=token_count,
                    budget=budget,
                )

            # Batch removal: estimate how many memories to drop based on overshoot
            overshoot = token_count - budget
            # Heuristic: ~4 chars per token, estimate memory cost from content length
            avg_mem_tokens = max(
                sum(len(m.get("content", "")) for m in working_memories)
                // (4 * len(working_memories)),
                200,  # minimum estimate per memory
            )
            batch_drop = max(1, overshoot // avg_mem_tokens)
            batch_drop = min(batch_drop, len(working_memories))

            for _ in range(batch_drop):
                dropped = working_memories.pop()
                logger.debug(
                    "Context pruning [%s]: dropped memory '%s' (batch=%d)",
                    agent_name,
                    dropped.get("title", dropped.get("id", "?")),
                    batch_drop,
                )

    @staticmethod
    def _build_messages(
        task_message: str,
        memories: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """
        Construct the message list: optional memory context block + task.
        Memories are injected as a single structured user block before the task.
        """
        if not memories:
            return [{"role": "user", "content": task_message}]

        memory_block = _format_memories(memories)
        return [
            {
                "role": "user",
                "content": (
                    f"<relevant_memories>\n{memory_block}\n</relevant_memories>\n\n{task_message}"
                ),
            }
        ]


def _format_memories(memories: list[dict[str, Any]]) -> str:
    """Format memory dicts into a readable XML-like block for injection."""
    parts = []
    for i, mem in enumerate(memories, start=1):
        tags_str = ", ".join(mem.get("tags", []))
        parts.append(
            f'<memory id="{mem.get("id", i)}" type="{mem.get("memory_type", "")}" '
            f'tags="{tags_str}">\n'
            f"  <title>{mem.get('title', '')}</title>\n"
            f"  <content>{mem.get('content', '')}</content>\n"
            f"</memory>"
        )
    return "\n".join(parts)
