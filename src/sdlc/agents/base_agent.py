"""
Base Agent

Abstract base class for all 11 SDLC specialist agents.

Each concrete agent:
1. Loads its system prompt from sdlc_agent_configs (fallback to hardcoded default)
2. Retrieves relevant memories via MemoryRetriever
3. Builds a pruned message list via ContextManager (120K default budget, configurable per-agent)
4. Calls SDLCAIService.run_agent_loop() with its tool set
5. Performs a mini self-assessment (second API call)
6. Persists the SDLCAgentRun record with full_prompt, full_output, self_assessment

Self-assessment quality_score < SDLC_AGENT_MIN_QUALITY_SCORE (default 7)
triggers re-invocation by the orchestrator (max 2 retries per agent).
"""

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from src.database.sdlc_models import SDLCAgentConfig, SDLCAgentRun
from src.sdlc.context.context_manager import ContextManager
from src.sdlc.memory.memory_retriever import retrieve_memories
from src.sdlc.sdlc_ai_service import SDLCAIService
from src.utils.logger import get_logger

logger = get_logger(__name__)

_MIN_QUALITY_SCORE = int(os.environ.get("SDLC_AGENT_MIN_QUALITY_SCORE", "7"))

_SELF_ASSESSMENT_PROMPT = """You just completed the following task: {goal}

Your output summary: {output_summary}

Tokens used: {tokens_used} / 120,000 budget

Assess yourself honestly:
1. Did you fully achieve the goal? (yes/partial/no)
2. What anti-patterns or suboptimal choices did you make, if any?
3. What would you do differently with a second attempt?
4. Were there edge cases you missed?

Respond with ONLY a JSON object (no markdown, no explanation):
{{"goal_achieved": true/false, "quality_score": 1-10, "improvements": ["..."], "missed_edge_cases": ["..."]}}"""


@dataclass
class AgentResult:
    """Structured result returned by every agent invocation."""

    agent_name: str
    success: bool
    output: dict[str, Any]  # Agent-specific structured output
    raw_text: str  # Full text response from Claude
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    memories_injected: list[int] = field(default_factory=list)
    tools_called: list[str] = field(default_factory=list)
    self_assessment: dict[str, Any] = field(default_factory=dict)
    error_message: str = ""


class BaseAgent(ABC):
    """
    Abstract base for all SDLC specialist agents.

    Subclasses must implement:
        name: str class attribute
        default_system_prompt: str class attribute
        tool_definitions: list[dict] class attribute (Claude tool_use defs)
        parse_output(raw_text: str, tool_calls: list) -> dict

    Optionally override:
        memory_query(task: str) -> str  (default: returns task)
        memory_tags(task: str) -> list[str]  (default: empty)
    """

    name: str = ""  # e.g. "requirements_agent"
    default_system_prompt: str = ""
    tool_definitions: list[dict[str, Any]] = []

    def __init__(
        self,
        ai_service: SDLCAIService,
        db: Session,
        context_manager: ContextManager,
    ) -> None:
        self._svc = ai_service
        self._db = db
        self._cm = context_manager

    async def run(
        self,
        task: str,
        task_run_id: int,
        invocation_number: int = 1,
        feedback: str = "",  # Opus feedback on previous failed attempt
    ) -> AgentResult:
        """
        Execute the agent for a given task.

        Args:
            task: Task description / instructions for this agent.
            task_run_id: DB id of the parent SDLCTaskRun.
            invocation_number: 1 = first attempt, 2/3 = re-invocations.
            feedback: Opus's feedback if this is a re-invocation.

        Returns:
            AgentResult with structured output and self-assessment.
        """
        started_at = datetime.now(UTC)
        logger.info("[%s] Starting invocation #%d", self.name, invocation_number)

        system_prompt, token_budget_override = self._load_agent_config()
        memories = retrieve_memories(
            db=self._db,
            query_text=self.memory_query(task),
            tags=self.memory_tags(task),
            top_k=20,
        )
        memory_ids = [m["id"] for m in memories]

        task_message = task
        if feedback:
            task_message = (
                f"ORCHESTRATOR FEEDBACK (previous attempt was rejected):\n{feedback}\n\n"
                f"Please address the feedback above and retry:\n{task}"
            )

        try:
            messages, used_memories = await self._cm.prepare(
                agent_name=self.name,
                system_prompt=system_prompt,
                task_message=task_message,
                memories=memories,
                tools=self.tool_definitions,
                token_budget_override=token_budget_override,
            )
            injected_ids = [m["id"] for m in used_memories]
        except Exception as exc:
            logger.error("[%s] Context preparation failed: %s", self.name, exc)
            return self._failure_result(str(exc), task_run_id, invocation_number, memory_ids)

        # Build tool executor
        tool_dispatch = self._build_tool_dispatch()

        async def tool_executor(tool_name: str, tool_input: dict) -> Any:
            fn = tool_dispatch.get(tool_name)
            if fn is None:
                raise ValueError(f"Unknown tool '{tool_name}' for agent '{self.name}'")
            return fn(**tool_input)

        try:
            resp = await self._svc.run_agent_loop(
                agent_name=self.name,
                system=system_prompt,
                initial_messages=messages,
                tools=self.tool_definitions,
                tool_executor=tool_executor,
                is_opus=False,
                max_iterations=20,
            )
        except Exception as exc:
            logger.error("[%s] Agent loop failed: %s", self.name, exc, exc_info=True)
            return self._failure_result(str(exc), task_run_id, invocation_number, injected_ids)

        tools_called = [tc["name"] for tc in resp.get("tool_calls", [])]
        raw_text = resp.get("content", "")
        output = {}
        parse_failed = False
        try:
            output = self.parse_output(raw_text, resp.get("tool_calls", []))
        except Exception as exc:
            logger.warning("[%s] parse_output failed: %s", self.name, exc)
            parse_failed = True
            output = {"_parse_error": str(exc), "_raw_text_preview": raw_text[:500]}

        # Self-assessment (second API call)
        self_assessment = await self._self_assess(
            goal=task,
            output_summary=raw_text[:2000],
            tokens_used=resp["input_tokens"],
        )

        # Persist to DB
        completed_at = datetime.now(UTC)
        full_prompt = task_message[:50_000]
        full_output = raw_text[:50_000]

        agent_run = SDLCAgentRun(
            task_run_id=task_run_id,
            agent_name=self.name,
            model_used=self._svc.sonnet_model,
            invocation_number=invocation_number,
            input_tokens=resp["input_tokens"],
            output_tokens=resp["output_tokens"],
            cost_usd=resp["cost_usd"],
            memories_injected=injected_ids,
            self_assessment=self_assessment,
            tools_called=tools_called,
            full_prompt=full_prompt,
            full_output=full_output,
            success=not parse_failed,
            error_message=output.get("_parse_error", "") if parse_failed else "",
            started_at=started_at,
            completed_at=completed_at,
        )
        self._db.add(agent_run)
        self._db.commit()

        quality_score = self_assessment.get("quality_score", 3)
        logger.info(
            "[%s] Done — quality_score=%s tokens=%d cost=$%.4f parse_ok=%s",
            self.name,
            quality_score,
            resp["input_tokens"],
            resp["cost_usd"],
            not parse_failed,
        )

        return AgentResult(
            agent_name=self.name,
            success=not parse_failed,
            output=output,
            raw_text=raw_text,
            input_tokens=resp["input_tokens"],
            output_tokens=resp["output_tokens"],
            cost_usd=resp["cost_usd"],
            memories_injected=injected_ids,
            tools_called=tools_called,
            self_assessment=self_assessment,
        )

    # ------------------------------------------------------------------
    # Abstract methods
    # ------------------------------------------------------------------

    @abstractmethod
    def parse_output(self, raw_text: str, tool_calls: list[dict[str, Any]]) -> dict[str, Any]:
        """Parse Claude's raw text response into a structured output dict."""

    # ------------------------------------------------------------------
    # Overridable methods
    # ------------------------------------------------------------------

    def memory_query(self, task: str) -> str:
        """Return a query string for memory retrieval. Default: the task itself."""
        return task

    def memory_tags(self, task: str) -> list[str]:
        """Return tags for memory retrieval overlap scoring."""
        return []

    def _build_tool_dispatch(self) -> dict[str, Any]:
        """
        Return a tool_name → callable mapping.
        Subclasses override to register their tools.
        """
        return {}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _load_agent_config(self) -> tuple[str, int | None]:
        """Load evolved system prompt and token budget from DB; fallback to defaults.

        Returns:
            (system_prompt, token_budget_override)
            token_budget_override is None when using global default.
        """
        config = (
            self._db.query(SDLCAgentConfig).filter(SDLCAgentConfig.agent_name == self.name).first()
        )
        if config:
            logger.debug("[%s] Using evolved system prompt v%d", self.name, config.version)
            budget = int(config.token_budget) if config.token_budget else None
            return config.system_prompt, budget
        return self.default_system_prompt, None

    async def _self_assess(
        self, goal: str, output_summary: str, tokens_used: int
    ) -> dict[str, Any]:
        """
        Perform mini self-assessment via a second Sonnet API call.
        Returns the self-assessment JSON dict.
        """
        import json

        prompt = _SELF_ASSESSMENT_PROMPT.format(
            goal=goal[:300],
            output_summary=output_summary,
            tokens_used=tokens_used,
        )
        try:
            resp = await self._svc.sonnet_call(
                agent_name=f"{self.name}_self_assess",
                system=(
                    "You are a self-critical AI agent. "
                    "Respond ONLY with valid JSON. No markdown, no explanation."
                ),
                messages=[{"role": "user", "content": prompt}],
                max_tokens=512,
            )
            text = resp.get("content", "").strip()
            # Strip possible markdown code fences
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            return json.loads(text)
        except Exception as exc:
            logger.warning("[%s] Self-assessment failed: %s", self.name, exc)
            # Default to LOW score so orchestrator retries — never mask a failure
            return {
                "goal_achieved": False,
                "quality_score": 3,
                "improvements": [f"Self-assessment JSON parse failed: {exc}"],
                "missed_edge_cases": [],
                "_fallback": True,
            }

    def _failure_result(
        self,
        error: str,
        task_run_id: int,
        invocation_number: int,
        memory_ids: list[int],
    ) -> AgentResult:
        """Persist a failed SDLCAgentRun and return a failure AgentResult."""
        agent_run = SDLCAgentRun(
            task_run_id=task_run_id,
            agent_name=self.name,
            model_used=self._svc.sonnet_model,
            invocation_number=invocation_number,
            memories_injected=memory_ids,
            success=False,
            error_message=error[:1000],
            started_at=datetime.now(UTC),
            completed_at=datetime.now(UTC),
        )
        self._db.add(agent_run)
        self._db.commit()

        return AgentResult(
            agent_name=self.name,
            success=False,
            output={},
            raw_text="",
            error_message=error,
        )
