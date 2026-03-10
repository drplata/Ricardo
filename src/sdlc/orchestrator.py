"""
SDLC Orchestrator

Claude Opus 4.6-powered master controller for the full SDLC pipeline.

The orchestrator:
1. Reads CLAUDE.md at startup
2. Plans the task (Opus with full context)
3. Runs agents in dependency order with asyncio.gather() for parallel phases
4. Reviews all outputs (Opus review gate)
5. Makes deploy/hold/abort decision
6. Invokes DeploymentAgent and MonitoringAgent
7. Triggers ReflectionEngine post-pipeline

Context budget: Opus has unlimited context (1M tokens). Sonnet agents
are capped at 120K tokens by ContextManager (configurable per-agent).

Re-invocation: Any agent with quality_score < MIN_QUALITY_SCORE or
a compliance/security block is re-invoked up to 2 times with specific
Opus feedback before aborting.
"""

import asyncio
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from src.core.blackboard import Blackboard
from src.database.sdlc_models import SDLCDeployDecision, SDLCTaskRun, SDLCTriggerSource
from src.sdlc.agents.backend_agent import BackendAgent
from src.sdlc.agents.base_agent import AgentResult, BaseAgent
from src.sdlc.agents.compliance_agent import ComplianceAgent
from src.sdlc.agents.data_agent import DataAgent
from src.sdlc.agents.deployment_agent import DeploymentAgent
from src.sdlc.agents.design_agent import DesignAgent
from src.sdlc.agents.documentation_agent import DocumentationAgent
from src.sdlc.agents.e2e_agent import E2EAgent
from src.sdlc.agents.finance_agent import FinanceAgent
from src.sdlc.agents.frontend_agent import FrontendAgent
from src.sdlc.agents.implementation_agent import ImplementationAgent
from src.sdlc.agents.monitoring_agent import MonitoringAgent
from src.sdlc.agents.requirements_agent import RequirementsAgent
from src.sdlc.agents.review_agent import ReviewAgent
from src.sdlc.agents.security_agent import SecurityAgent
from src.sdlc.agents.test_agent import TestAgent
from src.sdlc.context.context_manager import ContextManager
from src.sdlc.exceptions import (
    BudgetExceededError,
    ComplianceBlockError,
    SDLCDisabledError,
    SecurityBlockError,
)
from src.sdlc.reflection import ReflectionEngine
from src.sdlc.sdlc_ai_service import SDLCAIService
from src.sdlc.sdlc_blackboard import SDLCBlackboard
from src.utils.logger import get_logger

logger = get_logger(__name__)

_MAX_AGENT_RETRIES = 2
_MIN_REVIEW_SCORE = 80  # Opus re-invokes agents below this
_MIN_AGENT_QUALITY = int(os.environ.get("SDLC_AGENT_MIN_QUALITY_SCORE", "7"))

_OPUS_PLAN_PROMPT = """You are the SDLC orchestrator for Strategy Investor.

CLAUDE.md (codebase conventions):
{claude_md}

Relevant memories from previous runs:
{memories_summary}

Task to execute:
{task}

Trigger source: {trigger_source}

Create a TaskPlan. Analyse the task and output a JSON object wrapped in <plan> tags:
<plan>{{
  "sub_tasks": [
    {{"phase": "requirements", "description": "..."}},
    {{"phase": "design", "description": "..."}},
    {{"phase": "implementation", "description": "...", "sub_agents": ["backend", "frontend", "data", "finance"]}},
    {{"phase": "test", "description": "..."}},
    {{"phase": "e2e", "description": "..."}},
    {{"phase": "security", "description": "..."}},
    {{"phase": "compliance", "description": "..."}},
    {{"phase": "review", "description": "..."}},
    {{"phase": "documentation", "description": "..."}},
    {{"phase": "deploy", "description": "..."}}
  ],
  "complexity": "low|medium|high",
  "compliance_flags": ["FINRA", "GDPR"],
  "estimated_files_changed": 3,
  "risk_notes": "...",
  "dry_run_only": false
}}</plan>

The implementation phase uses specialised sub-agents that run in parallel:
- backend: Python API routes, services, config, utils, core (src/api/, src/services/, etc.)
- data: ORM models, Alembic migrations, CRUD (src/database/, migrations/)
- finance: Valuation models, risk models, investment agents (src/models/, src/agents/)
- frontend: TypeScript/React/Next.js (frontend/src/)

In the implementation phase description, list which sub_agents are needed and what each should do.
If a task only touches the backend, only list ["backend"]. If it's full-stack, list all relevant agents.

Be specific in each phase description — agents will receive this as their task instruction."""

_OPUS_REVIEW_PROMPT = """You are reviewing a completed SDLC pipeline run before the deploy decision.

CLAUDE.md:
{claude_md}

Task: {task}

REQUIREMENTS AGENT OUTPUT:
{requirements_output}

DESIGN AGENT OUTPUT:
{design_output}

IMPLEMENTATION AGENT OUTPUT:
{implementation_output}

TEST AGENT OUTPUT:
{test_output}

E2E AGENT OUTPUT:
{e2e_output}

SECURITY AGENT OUTPUT:
{security_output}

COMPLIANCE AGENT OUTPUT:
{compliance_output}

REVIEW AGENT OUTPUT:
{review_output}

DOCUMENTATION AGENT OUTPUT:
{doc_output}

Make the deploy decision. Output a JSON object wrapped in <decision> tags:
<decision>{{
  "decision": "approved|hold|aborted",
  "reason": "...",
  "agents_to_retry": [
    {{"agent": "review_agent", "feedback": "..."}}
  ],
  "blocking_issue": ""
}}</decision>

Rules:
- If compliance_output.any_critical_block=true → decision=aborted, blocking_issue=regulation name
- If security_output.has_critical=true → decision=aborted, blocking_issue=finding
- If review_output.quality_score < 80 → retry ReviewAgent with specific feedback
- If test_output.pytest_passed=false → retry TestAgent with failure details
- Only approve when: all tests pass, no critical security/compliance, review >= 80
- Implementation may have been split across sub-agents (backend, data, finance, frontend) — review their merged output"""


class SDLCOrchestrator:
    """
    Main SDLC pipeline controller.

    Usage:
        orchestrator = SDLCOrchestrator.from_env()
        result = await orchestrator.run(
            task="Fix the rate limiting bug",
            trigger_source="cli",
            trigger_payload={"args": "..."},
            dry_run=False,
        )
    """

    def __init__(
        self,
        ai_service: SDLCAIService,
        db: Session,
        blackboard: Blackboard,
        claude_md_path: str = "",
    ) -> None:
        self._svc = ai_service
        self._db = db
        self._bb = SDLCBlackboard(blackboard)
        self._ctx = ContextManager(ai_service)
        self._reflection = ReflectionEngine(ai_service, db)
        self._claude_md = self._load_claude_md(claude_md_path)

    @classmethod
    def from_env(cls, db: Session, blackboard: Blackboard) -> "SDLCOrchestrator":
        """Create orchestrator from environment variables."""
        if not os.environ.get("SDLC_ENABLED", "true").lower() == "true":
            raise SDLCDisabledError()

        api_key = os.environ.get("SDLC_ANTHROPIC_API_KEY") or os.environ.get(
            "ANTHROPIC_API_KEY", ""
        )
        opus_model = os.environ.get("SDLC_OPUS_MODEL", "claude-opus-4-6")
        sonnet_model = os.environ.get("SDLC_SONNET_MODEL", "claude-sonnet-4-6")
        max_cost = float(os.environ.get("SDLC_MAX_COST_PER_RUN_USD", "10.0"))
        repo_path = os.environ.get("SDLC_GIT_REPO_PATH", "")

        ai_service = SDLCAIService(
            api_key=api_key,
            opus_model=opus_model,
            sonnet_model=sonnet_model,
            max_cost_per_run_usd=max_cost,
        )
        claude_md_path = str(Path(repo_path) / "CLAUDE.md") if repo_path else ""
        return cls(
            ai_service=ai_service, db=db, blackboard=blackboard, claude_md_path=claude_md_path
        )

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def run(
        self,
        task: str,
        trigger_source: str,
        trigger_payload: dict[str, Any] | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """
        Execute the full SDLC pipeline for a task.

        Args:
            task: Human-readable task description.
            trigger_source: "github" | "sentry" | "cli" | "scheduled".
            trigger_payload: Raw trigger data (webhook payload, CLI args, etc.).
            dry_run: If True, stop after planning without executing agents.

        Returns:
            Pipeline result dict with run_id, deploy_decision, costs, etc.
        """
        run_id = str(uuid.uuid4())
        self._svc.reset_run_cost()
        self._bb.clear_run()
        self._bb.set_run_id(run_id)
        self._bb.set_trigger(trigger_source, trigger_payload or {})

        # Create task run DB record
        task_run = SDLCTaskRun(
            run_id=run_id,
            trigger_source=SDLCTriggerSource(trigger_source),
            trigger_payload=trigger_payload or {},
            task_description=task,
            started_at=datetime.now(UTC),
        )
        if dry_run:
            task_run.deploy_decision = SDLCDeployDecision.DRY_RUN
        self._db.add(task_run)
        self._db.commit()

        logger.info(
            "SDLC run %s started: task=%r trigger=%s dry_run=%s",
            run_id,
            task[:80],
            trigger_source,
            dry_run,
        )

        try:
            result = await self._execute_pipeline(task, task_run, dry_run)
        except BudgetExceededError as exc:
            logger.error("Run %s: budget exceeded: %s", run_id, exc)
            task_run.error_message = str(exc)
            task_run.deploy_decision = SDLCDeployDecision.ABORTED
            task_run.completed_at = datetime.now(UTC)
            task_run.total_cost_usd = self._svc.get_run_cost()
            self._db.commit()
            return {"run_id": run_id, "deploy_decision": "aborted", "error": str(exc)}
        except (ComplianceBlockError, SecurityBlockError) as exc:
            logger.error("Run %s: blocked: %s", run_id, exc)
            task_run.error_message = str(exc)
            task_run.deploy_decision = SDLCDeployDecision.ABORTED
            task_run.completed_at = datetime.now(UTC)
            task_run.total_cost_usd = self._svc.get_run_cost()
            self._db.commit()
            return {"run_id": run_id, "deploy_decision": "aborted", "error": str(exc)}
        except Exception as exc:
            logger.error("Run %s: unexpected error: %s", run_id, exc, exc_info=True)
            task_run.error_message = str(exc)[:1000]
            task_run.deploy_decision = SDLCDeployDecision.ABORTED
            task_run.completed_at = datetime.now(UTC)
            task_run.total_cost_usd = self._svc.get_run_cost()
            self._db.commit()
            return {"run_id": run_id, "deploy_decision": "aborted", "error": str(exc)}

        task_run.total_cost_usd = self._svc.get_run_cost()
        self._db.commit()
        return result

    # ------------------------------------------------------------------
    # Pipeline execution
    # ------------------------------------------------------------------

    async def _execute_pipeline(
        self,
        task: str,
        task_run: SDLCTaskRun,
        dry_run: bool,
    ) -> dict[str, Any]:
        run_id = task_run.run_id
        task_run_id = task_run.id

        # ── Phase 1: PLANNING ──────────────────────────────────────────
        plan = await self._opus_plan(task, "unknown")
        task_run.opus_plan = plan
        self._db.commit()

        if dry_run:
            logger.info("Run %s: dry_run=true — stopping after planning", run_id)
            task_run.deploy_decision = SDLCDeployDecision.DRY_RUN
            task_run.completed_at = datetime.now(UTC)
            self._db.commit()
            return {"run_id": run_id, "deploy_decision": "dry_run", "plan": plan}

        # ── Phases 2-4: SEQUENTIAL ────────────────────────────────────
        req_agent = RequirementsAgent(self._svc, self._db, self._ctx)
        req_result = await self._run_with_retry(req_agent, task, task_run_id)
        self._bb.set_agent_output("requirements_agent", req_result.output)

        req_task = req_result.raw_text
        design_agent = DesignAgent(self._svc, self._db, self._ctx)
        design_result = await self._run_with_retry(design_agent, req_task, task_run_id)
        self._bb.set_agent_output("design_agent", design_result.output)

        impl_task = (
            f"REQUIREMENTS:\n{req_result.raw_text}\n\n"
            f"DESIGN:\n{design_result.raw_text}\n\nImplement this."
        )
        impl_result = await self._run_implementation_phase(
            plan=plan,
            impl_task=impl_task,
            task_run_id=task_run_id,
        )
        self._bb.set_agent_output("implementation_agent", impl_result.output)

        # ── Phase 5: PARALLEL VERIFICATION ────────────────────────────
        impl_task_ctx = f"Implementation output:\n{impl_result.raw_text}\n\nTask: {task}"
        test_agent = TestAgent(self._svc, self._db, self._ctx)
        sec_agent = SecurityAgent(self._svc, self._db, self._ctx)
        comp_agent = ComplianceAgent(self._svc, self._db, self._ctx)

        test_result, sec_result, comp_result = await asyncio.gather(
            self._run_with_retry(test_agent, impl_task_ctx, task_run_id),
            self._run_with_retry(sec_agent, impl_task_ctx, task_run_id),
            self._run_with_retry(comp_agent, impl_task_ctx, task_run_id),
        )
        for name, result in [
            ("test_agent", test_result),
            ("security_agent", sec_result),
            ("compliance_agent", comp_result),
        ]:
            self._bb.set_agent_output(name, result.output)

        # Check compliance critical block
        if comp_result.output.get("any_critical_block"):
            raise ComplianceBlockError(
                regulation="see compliance report",
                reason=comp_result.output.get("summary", "Critical compliance finding"),
            )

        # Check security critical block
        if sec_result.output.get("has_critical") or sec_result.output.get("secrets_found"):
            raise SecurityBlockError(
                finding=sec_result.output.get("summary", "Critical security finding")
            )

        # E2E runs after test passes
        e2e_result: AgentResult | None = None
        if test_result.output.get("pytest_passed", False):
            e2e_agent = E2EAgent(self._svc, self._db, self._ctx)
            e2e_result = await self._run_with_retry(e2e_agent, impl_task_ctx, task_run_id)
            self._bb.set_agent_output("e2e_agent", e2e_result.output)

        # ── Phase 6: REVIEW ────────────────────────────────────────────
        review_task = f"Task: {task}\nAll agent outputs:\n{self._bb.get_all_sdlc()}"
        review_agent = ReviewAgent(self._svc, self._db, self._ctx)
        review_result = await self._run_with_retry(review_agent, review_task, task_run_id)
        self._bb.set_agent_output("review_agent", review_result.output)

        # ── Phase 7: DOCUMENTATION ─────────────────────────────────────
        doc_agent = DocumentationAgent(self._svc, self._db, self._ctx)
        doc_result = await self._run_with_retry(doc_agent, task, task_run_id)
        self._bb.set_agent_output("documentation_agent", doc_result.output)

        # ── Phase 8: OPUS REVIEW GATE ──────────────────────────────────
        decision = await self._opus_review(
            task,
            {
                "requirements_output": req_result.raw_text,
                "design_output": design_result.raw_text,
                "implementation_output": impl_result.raw_text,
                "test_output": str(test_result.output),
                "e2e_output": str(e2e_result.output if e2e_result else "not run"),
                "security_output": str(sec_result.output),
                "compliance_output": str(comp_result.output),
                "review_output": str(review_result.output),
                "doc_output": str(doc_result.output),
            },
        )

        deploy_decision_str = decision.get("decision", "hold")
        task_run.deploy_decision = SDLCDeployDecision(deploy_decision_str)
        self._db.commit()

        # ── Phase 9: DEPLOY ────────────────────────────────────────────
        deploy_result: AgentResult | None = None
        monitoring_result: AgentResult | None = None

        if deploy_decision_str == "approved":
            deploy_task = f"Deploy run {run_id}. Commit and push all changes. Run_id branch: sdlc/{run_id[:8]}"
            deploy_agent = DeploymentAgent(self._svc, self._db, self._ctx)
            deploy_result = await self._run_with_retry(deploy_agent, deploy_task, task_run_id)
            self._bb.set_agent_output("deployment_agent", deploy_result.output)

            task_run.git_branch = deploy_result.output.get("git_branch", "")
            task_run.git_commit_sha = deploy_result.output.get("git_commit_sha", "")
            self._db.commit()

            # ── Phase 10: MONITORING ───────────────────────────────────
            if deploy_result.output.get("deployed"):
                monitor_agent = MonitoringAgent(self._svc, self._db, self._ctx)
                monitoring_result = await self._run_with_retry(
                    monitor_agent, f"Monitor run {run_id}", task_run_id
                )
                self._bb.set_agent_output("monitoring_agent", monitoring_result.output)

                if monitoring_result.output.get("rollback_triggered"):
                    logger.warning("Run %s: rollback triggered by MonitoringAgent", run_id)
                    task_run.deploy_decision = SDLCDeployDecision.ROLLED_BACK
                    self._db.commit()

        # ── Phase 11: REFLECTION ───────────────────────────────────────
        pipeline_context = {
            "agent_outputs": self._bb.get_all_sdlc(),
            "compliance_report": comp_result.output.get("compliance_report", []),
            "security_output": sec_result.output,
            "review_output": review_result.output,
        }
        await self._reflection.reflect(task_run, pipeline_context, self._claude_md)

        final_decision = str(task_run.deploy_decision or "hold")
        logger.info(
            "SDLC run %s complete: decision=%s cost=$%.4f",
            run_id,
            final_decision,
            self._svc.get_run_cost(),
        )
        return {
            "run_id": run_id,
            "deploy_decision": final_decision,
            "total_cost_usd": float(self._svc.get_run_cost()),
            "git_branch": task_run.git_branch,
            "git_commit_sha": task_run.git_commit_sha,
        }

    # ------------------------------------------------------------------
    # Opus calls
    # ------------------------------------------------------------------

    async def _opus_plan(self, task: str, trigger_source: str) -> dict[str, Any]:
        """Phase 1: Opus generates the TaskPlan."""
        import json
        import re

        from src.sdlc.memory.memory_retriever import retrieve_memories

        memories = retrieve_memories(self._db, query_text=task, top_k=10)
        memories_summary = "\n".join(
            f"- [{m['memory_type']}] {m['title']}: {m['content'][:100]}" for m in memories
        )

        prompt = _OPUS_PLAN_PROMPT.format(
            claude_md=self._claude_md[:30_000],
            memories_summary=memories_summary or "No relevant memories yet.",
            task=task,
            trigger_source=trigger_source,
        )

        resp = await self._svc.opus_call(
            system="You are the SDLC orchestrator for Strategy Investor. Plan carefully.",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2048,
        )

        text = resp.get("content", "")
        match = re.search(r"<plan>(.*?)</plan>", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        return {
            "sub_tasks": [],
            "complexity": "medium",
            "compliance_flags": [],
            "dry_run_only": False,
        }

    async def _opus_review(self, task: str, agent_outputs: dict[str, str]) -> dict[str, Any]:
        """Phase 8: Opus reviews all outputs and makes the deploy decision."""
        import json
        import re

        prompt = _OPUS_REVIEW_PROMPT.format(
            claude_md=self._claude_md[:20_000],
            task=task,
            **agent_outputs,
        )

        resp = await self._svc.opus_call(
            system="You are the SDLC review orchestrator. Make the deploy decision.",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1024,
        )

        text = resp.get("content", "")
        match = re.search(r"<decision>(.*?)</decision>", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        return {
            "decision": "hold",
            "reason": "Failed to parse Opus decision",
            "agents_to_retry": [],
        }

    # ------------------------------------------------------------------
    # Sub-agent map for implementation phase
    # ------------------------------------------------------------------

    _SUB_AGENT_MAP: dict[str, type[BaseAgent]] = {
        "backend": BackendAgent,
        "data": DataAgent,
        "finance": FinanceAgent,
        "frontend": FrontendAgent,
    }

    # ------------------------------------------------------------------
    # Implementation phase — routes to specialised sub-agents
    # ------------------------------------------------------------------

    async def _run_implementation_phase(
        self,
        plan: dict[str, Any],
        impl_task: str,
        task_run_id: int,
    ) -> AgentResult:
        """
        Route the implementation phase to specialised sub-agents and run
        them in parallel.  Falls back to the monolithic ImplementationAgent
        if the plan doesn't specify sub_agents.
        """
        sub_agent_names = self._get_impl_sub_agents(plan)
        if not sub_agent_names:
            # Fallback: use the monolithic ImplementationAgent
            impl_agent = ImplementationAgent(self._svc, self._db, self._ctx)
            return await self._run_with_retry(impl_agent, impl_task, task_run_id)

        # Build and run sub-agents in parallel
        agents: list[BaseAgent] = []
        for name in sub_agent_names:
            agent_cls = self._SUB_AGENT_MAP.get(name)
            if agent_cls:
                agents.append(agent_cls(self._svc, self._db, self._ctx))
            else:
                logger.warning("Unknown sub-agent '%s' in plan — skipping", name)

        if not agents:
            impl_agent = ImplementationAgent(self._svc, self._db, self._ctx)
            return await self._run_with_retry(impl_agent, impl_task, task_run_id)

        logger.info(
            "Implementation phase: running %d sub-agents in parallel: %s",
            len(agents),
            [a.name for a in agents],
        )
        results = await asyncio.gather(
            *(self._run_with_retry(agent, impl_task, task_run_id) for agent in agents)
        )
        return self._merge_impl_results(results)

    @staticmethod
    def _get_impl_sub_agents(plan: dict[str, Any]) -> list[str]:
        """Extract sub_agents list from the implementation phase in the plan."""
        for sub_task in plan.get("sub_tasks", []):
            if sub_task.get("phase") == "implementation":
                agents = sub_task.get("sub_agents", [])
                if isinstance(agents, list) and agents:
                    return agents
        return []

    @staticmethod
    def _merge_impl_results(results: list[AgentResult]) -> AgentResult:
        """
        Merge multiple sub-agent AgentResults into a single combined result
        that downstream agents (test, security, review) can consume uniformly.
        """
        if len(results) == 1:
            return results[0]

        merged_output: dict[str, Any] = {
            "files_created": [],
            "files_modified": [],
            "ruff_passed": True,
            "sub_agent_summaries": [],
        }
        merged_raw_parts: list[str] = []
        total_input = 0
        total_output = 0
        total_cost = 0.0
        all_tools: list[str] = []
        all_memories: list[int] = []
        all_success = True

        for r in results:
            total_input += r.input_tokens
            total_output += r.output_tokens
            total_cost += r.cost_usd
            all_tools.extend(r.tools_called)
            all_memories.extend(r.memories_injected)
            if not r.success:
                all_success = False

            # Merge output dicts
            merged_output["files_created"].extend(r.output.get("files_created", []))
            merged_output["files_modified"].extend(r.output.get("files_modified", []))
            if not r.output.get("ruff_passed", True):
                merged_output["ruff_passed"] = False
            merged_output["sub_agent_summaries"].append(
                {
                    "agent": r.agent_name,
                    "success": r.success,
                    "summary": r.output.get("summary", r.raw_text[:300]),
                }
            )
            merged_raw_parts.append(f"=== {r.agent_name} ===\n{r.raw_text}")

        # Deduplicate file lists
        merged_output["files_created"] = list(set(merged_output["files_created"]))
        merged_output["files_modified"] = list(set(merged_output["files_modified"]))

        return AgentResult(
            agent_name="implementation_agent (merged)",
            success=all_success,
            output=merged_output,
            raw_text="\n\n".join(merged_raw_parts),
            input_tokens=total_input,
            output_tokens=total_output,
            cost_usd=total_cost,
            memories_injected=list(set(all_memories)),
            tools_called=all_tools,
            self_assessment={
                "quality_score": min(
                    (r.self_assessment.get("quality_score", 10) for r in results),
                    default=5,
                ),
                "goal_achieved": all_success,
                "improvements": [],
            },
        )

    # ------------------------------------------------------------------
    # Agent retry wrapper
    # ------------------------------------------------------------------

    async def _run_with_retry(
        self,
        agent: Any,
        task: str,
        task_run_id: int,
        feedback: str = "",
    ) -> AgentResult:
        """
        Run an agent with up to _MAX_AGENT_RETRIES re-invocations.
        Re-invokes if quality_score < _MIN_AGENT_QUALITY.
        """
        for attempt in range(1, _MAX_AGENT_RETRIES + 2):
            result = await agent.run(
                task=task,
                task_run_id=task_run_id,
                invocation_number=attempt,
                feedback=feedback,
            )
            quality = result.self_assessment.get("quality_score", 10) if result.success else 0
            if not result.success or quality < _MIN_AGENT_QUALITY:
                if attempt <= _MAX_AGENT_RETRIES:
                    improvements = result.self_assessment.get("improvements", [])
                    feedback = (
                        f"Your previous attempt scored {quality}/10. "
                        f"Self-reported improvements to address: {improvements}. "
                        f"Error: {result.error_message}"
                    )
                    logger.info(
                        "Retrying %s (attempt %d/%d): score=%s",
                        agent.name,
                        attempt + 1,
                        _MAX_AGENT_RETRIES + 1,
                        quality,
                    )
                    continue
            return result
        return result  # Return last result even if quality is low

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _load_claude_md(path: str) -> str:
        if not path:
            # Try default locations
            candidates = [
                Path("CLAUDE.md"),
                Path("robo-advisor/CLAUDE.md"),
                Path(os.environ.get("SDLC_GIT_REPO_PATH", "")) / "CLAUDE.md",
            ]
            for c in candidates:
                if c.exists():
                    return c.read_text(encoding="utf-8", errors="replace")
            return ""
        p = Path(path)
        if p.exists():
            return p.read_text(encoding="utf-8", errors="replace")
        return ""
