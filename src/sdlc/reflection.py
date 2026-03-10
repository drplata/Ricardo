"""
Reflection Module

Post-pipeline reflection orchestrated by Opus 4.6.

Responsibilities:
1. Extract structured learnings from the completed pipeline run into sdlc_memories
2. Run pattern detection (via memory_store.save_memory)
3. Check if the weekly agent improvement threshold has been met and trigger it
4. Compose the final audit log entry in sdlc_task_runs

Called by SDLCOrchestrator at the end of every pipeline run (Phase 11).
Also called on a weekly schedule for agent improvement only.
"""

import os
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from src.database.sdlc_models import (
    SDLCAgentConfig,
    SDLCMemoryType,
    SDLCTaskRun,
)
from src.sdlc.memory.memory_store import save_memory
from src.sdlc.sdlc_ai_service import SDLCAIService
from src.utils.logger import get_logger

logger = get_logger(__name__)

_IMPROVEMENT_LOOKBACK_DAYS = 30
_IMPROVEMENT_MIN_RUNS = 5  # Minimum agent runs needed for meaningful stats
_MIN_QUALITY_SCORE = int(os.environ.get("SDLC_AGENT_MIN_QUALITY_SCORE", "7"))

_EXTRACT_MEMORIES_PROMPT = """You just oversaw a full SDLC pipeline run. Here is the summary:

Task: {task_description}
Trigger: {trigger_source}
Deploy decision: {deploy_decision}
Agents run: {agents_summary}
Compliance findings: {compliance_summary}
Security findings: {security_findings}
Review quality score: {review_score}

Extract 1-5 structured learnings from this run that should be stored as persistent memories.

For each learning output a JSON object in this exact format:
{{"memory_type": "architectural_decision|bug_fix|code_review|deployment_outcome|security_finding|compliance_finding|performance_improvement",
  "title": "short title (< 80 chars)",
  "content": "detailed description of the learning",
  "tags": ["tag1", "tag2"],
  "keywords_raw": "space separated keywords for FTS"}}

Wrap all learnings in a JSON array inside <memories> tags:
<memories>[...]</memories>

Only extract learnings that are genuinely useful for future runs. Do not invent findings."""

_AGENT_IMPROVEMENT_PROMPT = """You are reviewing agent performance data to improve the lowest-performing agents.

Agent performance over the last {lookback_days} days:
{agent_stats}

For each underperforming agent (avg quality_score < {min_score}), generate an improved system prompt that:
1. Addresses the most common self-reported improvements
2. Adds targeted anti-pattern rules for the most common mistakes
3. Incorporates the most successful patterns from high-quality runs

Return a JSON object wrapped in <improvements> tags:
<improvements>{{
  "agent_name_1": {{
    "new_system_prompt": "...",
    "rationale": "why these changes were made",
    "avg_quality_before": 6.2
  }}
}}</improvements>

Only include agents with avg quality < {min_score} and at least {min_runs} runs.
If no agents qualify, return <improvements>{{}}</improvements>."""


class ReflectionEngine:
    """
    Post-pipeline reflection and agent self-improvement.

    Usage:
        engine = ReflectionEngine(ai_service, db)
        await engine.reflect(task_run_id=123, pipeline_context={...})
    """

    def __init__(self, ai_service: SDLCAIService, db: Session) -> None:
        self._svc = ai_service
        self._db = db

    # ------------------------------------------------------------------
    # Main reflection entry point
    # ------------------------------------------------------------------

    async def reflect(
        self,
        task_run: SDLCTaskRun,
        pipeline_context: dict[str, Any],
        claude_md: str = "",
    ) -> dict[str, Any]:
        """
        Run post-pipeline reflection:
        1. Extract memories via Opus
        2. Finalise sdlc_task_runs record
        3. Return summary

        Args:
            task_run: The SDLCTaskRun ORM object (in-session).
            pipeline_context: Dict with agents' outputs, deploy decision, etc.
            claude_md: CLAUDE.md content (injected into Opus context).

        Returns:
            Dict with: memories_saved (int), memories_ids (list[int]).
        """
        logger.info("ReflectionEngine: starting reflection for run %s", task_run.run_id)
        memories_saved = 0
        memory_ids = []

        try:
            learnings = await self._extract_learnings(task_run, pipeline_context, claude_md)
            for learning in learnings:
                try:
                    mem = save_memory(
                        db=self._db,
                        memory_type=SDLCMemoryType(learning.get("memory_type", "code_review")),
                        title=learning.get("title", "Unnamed learning")[:255],
                        content=learning.get("content", ""),
                        tags=learning.get("tags", []),
                        keywords_raw=learning.get("keywords_raw", ""),
                        source_agent="orchestrator",
                        source_run_id=task_run.run_id,
                    )
                    memory_ids.append(mem.id)
                    memories_saved += 1
                except Exception as exc:
                    logger.warning("Failed to save memory: %s", exc)

        except Exception as exc:
            logger.error("Reflection learning extraction failed: %s", exc, exc_info=True)

        # Update sdlc_task_runs with completion time and final outcome
        task_run.completed_at = datetime.now(UTC)
        task_run.final_outcome = {
            "memories_saved": memories_saved,
            "memory_ids": memory_ids,
            "reflected_at": datetime.now(UTC).isoformat(),
        }
        self._db.commit()

        logger.info(
            "ReflectionEngine: saved %d memories for run %s", memories_saved, task_run.run_id
        )
        return {"memories_saved": memories_saved, "memory_ids": memory_ids}

    # ------------------------------------------------------------------
    # Weekly agent improvement
    # ------------------------------------------------------------------

    async def run_agent_improvement(self, triggered_by_run_id: str = "") -> dict[str, Any]:
        """
        Opus-driven weekly improvement of underperforming agent system prompts.

        Reads last 30 days of sdlc_agent_runs, identifies agents with
        avg quality_score < MIN_QUALITY_SCORE, generates improved prompts.

        Returns:
            Dict with: agents_updated (list[str]), skipped_reason (str).
        """
        lookback = datetime.now(UTC) - timedelta(days=_IMPROVEMENT_LOOKBACK_DAYS)

        # Aggregate quality scores per agent
        from sqlalchemy import text

        rows = self._db.execute(
            text("""
                SELECT
                    agent_name,
                    count(*) as run_count,
                    avg((self_assessment->>'quality_score')::float) as avg_quality,
                    array_agg(self_assessment->>'improvements') as all_improvements
                FROM sdlc_agent_runs
                WHERE started_at >= :cutoff
                  AND self_assessment IS NOT NULL
                  AND success = true
                GROUP BY agent_name
                ORDER BY avg_quality ASC
            """),
            {"cutoff": lookback},
        ).fetchall()

        if not rows:
            return {"agents_updated": [], "skipped_reason": "No agent run data in lookback window"}

        agent_stats_text = "\n".join(
            f"- {r.agent_name}: avg_quality={r.avg_quality:.1f} runs={r.run_count}" for r in rows
        )

        qualifying = [
            r
            for r in rows
            if r.avg_quality < _MIN_QUALITY_SCORE and r.run_count >= _IMPROVEMENT_MIN_RUNS
        ]
        if not qualifying:
            return {
                "agents_updated": [],
                "skipped_reason": f"All agents have avg quality >= {_MIN_QUALITY_SCORE} or insufficient data",
            }

        prompt = _AGENT_IMPROVEMENT_PROMPT.format(
            lookback_days=_IMPROVEMENT_LOOKBACK_DAYS,
            agent_stats=agent_stats_text,
            min_score=_MIN_QUALITY_SCORE,
            min_runs=_IMPROVEMENT_MIN_RUNS,
        )

        resp = await self._svc.opus_call(
            system=(
                "You are the SDLC meta-orchestrator. Your goal is to improve the weakest agents "
                "by generating better system prompts based on their self-assessment data."
            ),
            messages=[{"role": "user", "content": prompt}],
            max_tokens=4096,
        )

        import json
        import re

        text_out = resp.get("content", "")
        match = re.search(r"<improvements>(.*?)</improvements>", text_out, re.DOTALL)
        if not match:
            return {"agents_updated": [], "skipped_reason": "Opus did not return improvements JSON"}

        try:
            improvements = json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            return {
                "agents_updated": [],
                "skipped_reason": "Could not parse Opus improvements JSON",
            }

        # Batch-query existing configs upfront (avoids N+1)
        agent_names = list(improvements.keys())
        existing_configs = (
            self._db.query(SDLCAgentConfig)
            .filter(SDLCAgentConfig.agent_name.in_(agent_names))
            .all()
        )
        configs_by_name = {c.agent_name: c for c in existing_configs}

        agents_updated = []
        for agent_name, data in improvements.items():
            new_prompt = data.get("new_system_prompt", "")
            if not new_prompt:
                continue

            existing = configs_by_name.get(agent_name)
            if existing:
                existing.system_prompt = new_prompt
                existing.version += 1
                existing.improvement_rationale = data.get("rationale", "")
                existing.avg_quality_score_before = data.get("avg_quality_before")
                existing.updated_by_run_id = triggered_by_run_id
                existing.updated_at = datetime.now(UTC)
            else:
                config = SDLCAgentConfig(
                    agent_name=agent_name,
                    system_prompt=new_prompt,
                    version=1,
                    improvement_rationale=data.get("rationale", ""),
                    avg_quality_score_before=data.get("avg_quality_before"),
                    updated_by_run_id=triggered_by_run_id,
                )
                self._db.add(config)

            agents_updated.append(agent_name)
            logger.info("Agent improvement: updated system prompt for '%s'", agent_name)

        self._db.commit()
        return {"agents_updated": agents_updated, "skipped_reason": ""}

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _extract_learnings(
        self,
        task_run: SDLCTaskRun,
        pipeline_context: dict[str, Any],
        claude_md: str,
    ) -> list[dict[str, Any]]:
        """Call Opus to extract structured learnings from the pipeline run."""
        import json
        import re

        # Build summary of agent outputs for the prompt
        agents_summary = []
        for agent_name, output in pipeline_context.get("agent_outputs", {}).items():
            summary = str(output)[:200]
            agents_summary.append(f"- {agent_name}: {summary}")

        compliance = pipeline_context.get("compliance_report", [])
        compliance_summary = (
            "; ".join(
                f"{c.get('regulation')}: compliant={c.get('compliant')}" for c in compliance[:5]
            )
            or "no compliance issues"
        )

        security = pipeline_context.get("security_output", {})
        security_findings = f"{len(security.get('findings', []))} findings, severity={security.get('overall_severity', 'unknown')}"

        review_score = pipeline_context.get("review_output", {}).get("quality_score", "?")

        prompt = _EXTRACT_MEMORIES_PROMPT.format(
            task_description=task_run.task_description or "N/A",
            trigger_source=task_run.trigger_source or "unknown",
            deploy_decision=str(task_run.deploy_decision or "N/A"),
            agents_summary="\n".join(agents_summary) or "N/A",
            compliance_summary=compliance_summary,
            security_findings=security_findings,
            review_score=review_score,
        )

        system = (
            "You are the SDLC meta-orchestrator extracting persistent learnings from a pipeline run.\n\n"
            f"CLAUDE.md context:\n{claude_md[:10_000]}"
        )

        resp = await self._svc.opus_call(
            system=system,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2048,
        )

        text_out = resp.get("content", "")
        match = re.search(r"<memories>(.*?)</memories>", text_out, re.DOTALL)
        if not match:
            logger.warning("Opus did not return memories in expected format")
            return []

        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError as exc:
            logger.warning("Could not parse memories JSON: %s", exc)
            return []
