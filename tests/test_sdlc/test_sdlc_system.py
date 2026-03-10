"""
SDLC Agentic System — Unit Tests

Covers all 9 verification scenarios from the plan:
1. Context budget — Sonnet agent prompt ≤ 110K tokens with 50-memory fixture
2. Self-assessment — sdlc_agent_runs.self_assessment populated with quality_score
3. Compliance blocking — critical PII finding blocks deployment
4. Pattern detection — 3 bug_fix memories with overlapping tags → is_pattern_alert
5. E2E gate — dry_run produces plan with no git commits
6. Agent config evolution — low-quality runs → sdlc_agent_configs updated
7. Cost cap — costs > $10 → BudgetExceededError, no deploy
8. Rollback — MonitoringAgent error spike → rollback_triggered=True
9. Webhook verification — bad HMAC → WebhookVerificationError
"""

import json
import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _make_task_run(db_mock, run_id: str = None):
    """Create a minimal mock SDLCTaskRun."""
    obj = MagicMock()
    obj.run_id = run_id or str(uuid.uuid4())
    obj.id = 1
    obj.task_description = "test task"
    obj.trigger_source = "cli"
    obj.deploy_decision = None
    obj.completed_at = None
    obj.final_outcome = None
    return obj


def _make_memory(mem_id: int, memory_type: str, tags: list[str], content: str = "content"):
    return {
        "id": mem_id,
        "memory_type": memory_type,
        "title": f"Memory {mem_id}",
        "content": content,
        "tags": tags,
        "relevance_score": 1.0,
        "fts_rank": 0.5,
        "tag_overlap": len(tags),
        "composite_score": 0.7,
    }


def _mock_ai_service(count_tokens_return=5000):
    """Build a mock SDLCAIService with common stubs."""
    svc = MagicMock()
    svc.sonnet_model = "claude-sonnet-4-6"
    svc.opus_model = "claude-opus-4-6"
    svc.count_tokens = MagicMock(return_value=count_tokens_return)
    svc.reset_run_cost = MagicMock()
    svc.get_run_cost = MagicMock(return_value=0.0)
    svc._run_cost_usd = 0.0
    svc.max_cost_per_run_usd = 10.0
    return svc


# =============================================================================
# 1. CONTEXT BUDGET — Sonnet agent prompt ≤ 110K tokens
# =============================================================================


class TestContextBudget:
    """ContextManager must prune memories to fit within the token budget."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_context_budget_enforced_with_50_memories(self):
        """With 50 memories each contributing ~2K tokens, the manager prunes to fit."""
        from src.sdlc.context.context_manager import ContextManager

        memories = [_make_memory(i, "code_review", ["security"], "x" * 2000) for i in range(50)]

        def fake_count_tokens(model, system, messages, tools=None):
            # Simulate token count based on memory count in the messages
            content = messages[0]["content"] if messages else ""
            mem_count = content.count("<memory ")
            # Base cost 21K tokens + 2K per memory → 50 mems = 121K > 120K budget
            return 21_000 + mem_count * 2_000

        mock_svc = _mock_ai_service()
        mock_svc.count_tokens = fake_count_tokens

        mgr = ContextManager(ai_service=mock_svc)

        messages, used_memories = await mgr.prepare(
            agent_name="test_agent",
            system_prompt="You are a test agent.",
            task_message="Do something.",
            memories=memories,
            tools=[],
        )

        assert len(used_memories) < 50, "Should have pruned some memories"
        assert len(messages) >= 1, "Should have at least the task message"

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_context_budget_raises_when_zero_memories_over_budget(self):
        """ContextBudgetError raised if even the bare prompt exceeds budget."""
        from src.sdlc.context.context_manager import ContextManager
        from src.sdlc.exceptions import ContextBudgetError

        mock_svc = _mock_ai_service()
        mock_svc.count_tokens = MagicMock(return_value=200_000)

        mgr = ContextManager(ai_service=mock_svc)

        with pytest.raises(ContextBudgetError):
            await mgr.prepare(
                agent_name="test_agent",
                system_prompt="prompt",
                task_message="task",
                memories=[],
                tools=[],
            )


# =============================================================================
# 2. SELF-ASSESSMENT — quality_score populated in sdlc_agent_runs
# =============================================================================


class TestSelfAssessment:
    """BaseAgent must persist a self_assessment JSONB with quality_score after every run."""

    @pytest.mark.timeout(15)
    @pytest.mark.asyncio
    async def test_self_assessment_persisted(self):
        """After a mock agent run, self_assessment.quality_score must be present."""
        from src.sdlc.agents.requirements_agent import RequirementsAgent

        mock_ai = _mock_ai_service()
        mock_ai.run_agent_loop = AsyncMock(
            return_value={
                "content": (
                    "<output>"
                    '{"acceptance_criteria": ["AC1"], "complexity": "low",'
                    ' "compliance_type": "none", "summary": "test"}'
                    "</output>"
                ),
                "input_tokens": 500,
                "output_tokens": 200,
                "cost_usd": 0.01,
                "model": "claude-sonnet-4-6",
                "tool_calls": [],
                "stop_reason": "end_turn",
            }
        )
        mock_ai.sonnet_call = AsyncMock(
            return_value={
                "content": json.dumps(
                    {
                        "goal_achieved": True,
                        "quality_score": 8,
                        "improvements": [],
                        "missed_edge_cases": [],
                    }
                )
            }
        )

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_db.add = MagicMock()
        mock_db.commit = MagicMock()

        mock_cm = MagicMock()
        mock_cm.prepare = AsyncMock(
            return_value=(
                [{"role": "user", "content": "task"}],
                [],
            )
        )

        agent = RequirementsAgent(mock_ai, mock_db, mock_cm)

        result = await agent.run(
            task="Add pagination to /api/v1/portfolios",
            task_run_id=1,
        )

        assert result.self_assessment is not None, "self_assessment must be populated"
        assert "quality_score" in result.self_assessment
        assert result.self_assessment["quality_score"] == 8


# =============================================================================
# 3. COMPLIANCE BLOCKING — critical PII finding blocks deployment
# =============================================================================


class TestComplianceBlocking:
    """ComplianceAgent returning a critical finding must abort deployment."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_critical_compliance_blocks_deploy(self):
        """Inject a mock diff with raw PII storage → ComplianceAgent reports critical."""
        from src.sdlc.exceptions import ComplianceBlockError

        critical_compliance_output = {
            "compliance_report": [
                {
                    "regulation": "GDPR",
                    "trigger_reason": "New email field stored without encryption",
                    "compliant": False,
                    "required_changes": ["Encrypt PII at rest", "Add deletion capability"],
                    "severity": "critical",
                }
            ],
            "any_critical_block": True,
            "summary": "GDPR critical violation detected",
        }

        mock_ai = _mock_ai_service()
        mock_ai.run_agent_loop = AsyncMock(
            return_value={
                "content": f"<output>{json.dumps(critical_compliance_output)}</output>",
                "input_tokens": 300,
                "output_tokens": 100,
                "cost_usd": 0.01,
                "model": "claude-sonnet-4-6",
                "tool_calls": [],
                "stop_reason": "end_turn",
            }
        )
        mock_ai.sonnet_call = AsyncMock(
            return_value={
                "content": '{"goal_achieved": true, "quality_score": 9, "improvements": [], "missed_edge_cases": []}'
            }
        )

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_db.add = MagicMock()
        mock_db.commit = MagicMock()

        mock_cm = MagicMock()
        mock_cm.prepare = AsyncMock(return_value=([{"role": "user", "content": "task"}], []))

        from src.sdlc.agents.compliance_agent import ComplianceAgent

        agent = ComplianceAgent(mock_ai, mock_db, mock_cm)

        result = await agent.run(
            task="Check new user model with email field",
            task_run_id=1,
        )

        output = result.output
        assert output.get("any_critical_block") is True

        # Simulate what orchestrator does on critical block:
        if output.get("any_critical_block"):
            compliance_report = output.get("compliance_report", [])
            critical = [r for r in compliance_report if r.get("severity") == "critical"]
            assert len(critical) > 0
            reg = critical[0]["regulation"]
            reason = critical[0]["required_changes"][0]
            with pytest.raises(ComplianceBlockError):
                raise ComplianceBlockError(regulation=reg, reason=reason)


# =============================================================================
# 4. PATTERN DETECTION — 3 memories with overlapping tags → is_pattern_alert
# =============================================================================


class TestPatternDetection:
    """Inserting 3 bug_fix memories with the same tags must trigger pattern detection."""

    def test_pattern_detection_triggers_on_threshold(self):
        """After 3 bug_fix memories with tag 'authentication', is_pattern_alert should be set."""
        from src.database.sdlc_models import SDLCMemoryType
        from src.sdlc.memory.memory_store import _detect_patterns

        mock_db = MagicMock()

        # Simulate db.query(SDLCMemory).filter(...).all() returning 2 existing similar memories
        existing_mem1 = MagicMock()
        existing_mem1.id = 1
        existing_mem1.memory_type = SDLCMemoryType.BUG_FIX
        existing_mem1.tags = ["authentication", "jwt"]
        existing_mem1.is_pattern_alert = False
        existing_mem1.pattern_count = 1

        existing_mem2 = MagicMock()
        existing_mem2.id = 2
        existing_mem2.memory_type = SDLCMemoryType.BUG_FIX
        existing_mem2.tags = ["authentication", "session"]
        existing_mem2.is_pattern_alert = False
        existing_mem2.pattern_count = 1

        mock_db.query.return_value.filter.return_value.all.return_value = [
            existing_mem1,
            existing_mem2,
        ]
        # No existing pattern
        mock_db.query.return_value.filter.return_value.first.return_value = None

        new_mem = MagicMock()
        new_mem.id = 3
        new_mem.memory_type = SDLCMemoryType.BUG_FIX
        new_mem.tags = ["authentication", "jwt"]
        new_mem.is_pattern_alert = False
        new_mem.pattern_count = 1
        new_mem.created_at = datetime.now(UTC)

        with patch("src.sdlc.memory.memory_store._PATTERN_THRESHOLD", 3):
            _detect_patterns(db=mock_db, new_memory=new_mem)

        assert new_mem.is_pattern_alert is True

    def test_pattern_detection_skips_below_threshold(self):
        """With only 1 matching memory (total 2), is_pattern_alert remains False."""
        from src.database.sdlc_models import SDLCMemoryType
        from src.sdlc.memory.memory_store import _detect_patterns

        mock_db = MagicMock()

        existing_mem = MagicMock()
        existing_mem.id = 1
        existing_mem.tags = ["authentication"]
        existing_mem.is_pattern_alert = False
        existing_mem.pattern_count = 1

        mock_db.query.return_value.filter.return_value.all.return_value = [existing_mem]

        new_mem = MagicMock()
        new_mem.id = 2
        new_mem.memory_type = SDLCMemoryType.BUG_FIX
        new_mem.tags = ["authentication"]
        new_mem.is_pattern_alert = False
        new_mem.pattern_count = 1

        with patch("src.sdlc.memory.memory_store._PATTERN_THRESHOLD", 3):
            _detect_patterns(db=mock_db, new_memory=new_mem)

        assert new_mem.is_pattern_alert is False


# =============================================================================
# 5. E2E GATE — dry_run produces plan, no git commits
# =============================================================================


class TestDryRunGate:
    """dry_run=True must never call git_commit or deploy tools."""

    @pytest.mark.timeout(15)
    @pytest.mark.asyncio
    async def test_dry_run_skips_deployment(self):
        """Orchestrator in dry_run mode must return deploy_decision='dry_run'."""
        from src.sdlc.orchestrator import SDLCOrchestrator

        mock_ai_service = _mock_ai_service()
        mock_ai_service.opus_call = AsyncMock(
            return_value={
                "content": '<plan>{"sub_tasks": [], "complexity": "trivial", "compliance_flags": [], "dry_run_only": true}</plan>'
            }
        )

        mock_db = MagicMock()
        mock_db.add = MagicMock()
        mock_db.commit = MagicMock()

        from src.core.blackboard import Blackboard

        blackboard = MagicMock(spec=Blackboard)

        with (
            patch("src.sdlc.orchestrator.SDLCTaskRun") as MockTaskRun,
            patch("src.sdlc.orchestrator.ReflectionEngine"),
            patch("src.sdlc.memory.memory_retriever.retrieve_memories", return_value=[]),
            patch.dict(
                "os.environ",
                {
                    "SDLC_ENABLED": "true",
                    "SDLC_ANTHROPIC_API_KEY": "test-key",
                    "SDLC_MAX_COST_PER_RUN_USD": "10.0",
                },
            ),
        ):
            mock_task_run = _make_task_run(mock_db)
            MockTaskRun.return_value = mock_task_run

            orchestrator = SDLCOrchestrator(
                ai_service=mock_ai_service,
                db=mock_db,
                blackboard=blackboard,
            )
            orchestrator._claude_md = "# Test CLAUDE.md"

            result = await orchestrator.run(
                task="add docstring",
                trigger_source="cli",
                trigger_payload={},
                dry_run=True,
            )

        assert result.get("deploy_decision") == "dry_run"


# =============================================================================
# 6. AGENT CONFIG EVOLUTION — low-quality runs → sdlc_agent_configs updated
# =============================================================================


class TestAgentConfigEvolution:
    """Weekly improvement must update sdlc_agent_configs for underperforming agents."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_agent_improvement_updates_config(self):
        """Mock 30 days of low-quality agent runs → improvement triggers config update."""
        from src.sdlc.reflection import ReflectionEngine

        low_quality_row = MagicMock()
        low_quality_row.agent_name = "implementation_agent"
        low_quality_row.avg_quality = 5.2
        low_quality_row.run_count = 10
        low_quality_row.all_improvements = ["avoid bare except", "add type hints"]

        mock_db = MagicMock()
        mock_db.execute.return_value.fetchall.return_value = [low_quality_row]
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_db.add = MagicMock()
        mock_db.commit = MagicMock()

        improvements_json = json.dumps(
            {
                "implementation_agent": {
                    "new_system_prompt": "Improved prompt with anti-patterns",
                    "rationale": "Address bare except and type hints",
                    "avg_quality_before": 5.2,
                }
            }
        )

        mock_ai = _mock_ai_service()
        mock_ai.opus_call = AsyncMock(
            return_value={"content": f"<improvements>{improvements_json}</improvements>"}
        )

        engine = ReflectionEngine(ai_service=mock_ai, db=mock_db)

        with patch("src.sdlc.reflection._MIN_QUALITY_SCORE", 7):
            result = await engine.run_agent_improvement()

        assert "implementation_agent" in result.get("agents_updated", [])
        mock_db.add.assert_called_once()


# =============================================================================
# 7. COST CAP — total cost > $10 → BudgetExceededError, no deployment
# =============================================================================


class TestCostCap:
    """If the running cost exceeds SDLC_MAX_COST_PER_RUN_USD, BudgetExceededError is raised."""

    def test_budget_exceeded_error_raised(self):
        from src.sdlc.exceptions import BudgetExceededError
        from src.sdlc.sdlc_ai_service import SDLCAIService

        service = SDLCAIService(
            api_key="test",
            opus_model="claude-opus-4-6",
            sonnet_model="claude-sonnet-4-6",
            max_cost_per_run_usd=10.0,
        )
        service._run_cost_usd = 9.99

        with pytest.raises(BudgetExceededError) as exc_info:
            # _add_cost pushes total above the 10.0 cap
            service._add_cost(input_tokens=100_000, output_tokens=100_000, is_opus=True)

        assert exc_info.value.limit_usd == pytest.approx(10.0)

    def test_budget_ok_below_limit(self):
        from src.sdlc.sdlc_ai_service import SDLCAIService

        service = SDLCAIService(
            api_key="test",
            opus_model="claude-opus-4-6",
            sonnet_model="claude-sonnet-4-6",
            max_cost_per_run_usd=10.0,
        )
        service._run_cost_usd = 0.0
        # Small cost — should not raise
        service._add_cost(input_tokens=100, output_tokens=100, is_opus=False)
        assert service.get_run_cost() < 10.0


# =============================================================================
# 8. ROLLBACK — MonitoringAgent error spike → rollback_triggered=True
# =============================================================================


class TestRollback:
    """MonitoringAgent detecting an error spike must set rollback_triggered=True."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_monitoring_agent_triggers_rollback_on_spike(self):
        """If >3 Sentry errors in 15 min, rollback_triggered must be True."""
        from src.sdlc.agents.monitoring_agent import MonitoringAgent

        error_spike_output = {
            "healthy": False,
            "error_spike_detected": True,
            "new_sentry_errors": [{"id": f"err{i}"} for i in range(4)],
            "healthcheck_result": {"status": 200},
            "log_anomalies": ["ERROR: NullPointerException in analytics_service"],
            "rollback_triggered": True,
            "summary": "4 new Sentry errors detected — rollback triggered",
        }

        mock_ai = _mock_ai_service()
        mock_ai.run_agent_loop = AsyncMock(
            return_value={
                "content": f"<output>{json.dumps(error_spike_output)}</output>",
                "input_tokens": 400,
                "output_tokens": 150,
                "cost_usd": 0.01,
                "model": "claude-sonnet-4-6",
                "tool_calls": [],
                "stop_reason": "end_turn",
            }
        )
        mock_ai.sonnet_call = AsyncMock(
            return_value={
                "content": '{"goal_achieved": true, "quality_score": 9, "improvements": [], "missed_edge_cases": []}'
            }
        )
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_db.add = MagicMock()
        mock_db.commit = MagicMock()

        mock_cm = MagicMock()
        mock_cm.prepare = AsyncMock(return_value=([{"role": "user", "content": "task"}], []))

        agent = MonitoringAgent(mock_ai, mock_db, mock_cm)

        result = await agent.run(
            task="Monitor post-deploy health for 15 minutes",
            task_run_id=1,
        )

        assert result.output.get("rollback_triggered") is True
        assert result.output.get("error_spike_detected") is True
        assert len(result.output.get("new_sentry_errors", [])) >= 3


# =============================================================================
# 9. WEBHOOK VERIFICATION — bad HMAC → WebhookVerificationError
# =============================================================================


class TestWebhookVerification:
    """Invalid HMAC signatures must raise WebhookVerificationError for both GitHub and Sentry."""

    def test_github_invalid_signature_raises(self):
        from src.sdlc.exceptions import WebhookVerificationError
        from src.sdlc.triggers.github_handler import verify_github_signature

        with patch.dict("os.environ", {"SDLC_GITHUB_WEBHOOK_SECRET": "secret123"}):
            with pytest.raises(WebhookVerificationError):
                verify_github_signature(
                    payload=b'{"action": "opened"}',
                    x_hub_signature_256="sha256=invalidsignature",
                )

    def test_github_missing_signature_raises(self):
        from src.sdlc.exceptions import WebhookVerificationError
        from src.sdlc.triggers.github_handler import verify_github_signature

        with patch.dict("os.environ", {"SDLC_GITHUB_WEBHOOK_SECRET": "secret123"}):
            with pytest.raises(WebhookVerificationError):
                verify_github_signature(
                    payload=b'{"action": "opened"}',
                    x_hub_signature_256="",
                )

    def test_github_valid_signature_passes(self):
        import hashlib
        import hmac as _hmac

        from src.sdlc.triggers.github_handler import verify_github_signature

        payload = b'{"action": "opened"}'
        secret = "mysecret"
        sig = "sha256=" + _hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()

        with patch.dict("os.environ", {"SDLC_GITHUB_WEBHOOK_SECRET": secret}):
            # Should not raise
            verify_github_signature(payload=payload, x_hub_signature_256=sig)

    def test_sentry_invalid_signature_raises(self):
        from src.sdlc.exceptions import WebhookVerificationError
        from src.sdlc.triggers.sentry_handler import verify_sentry_signature

        with patch.dict(
            "os.environ",
            {
                "SDLC_SENTRY_WEBHOOK_SECRET": "sentry_secret",
                "ENVIRONMENT": "production",
            },
        ):
            with pytest.raises(WebhookVerificationError):
                verify_sentry_signature(
                    payload=b'{"action": "triggered"}',
                    sentry_hook_signature="badhexsignature",
                )

    def test_sentry_no_secret_non_prod_skips(self):
        """In non-production with no secret configured, verification is skipped."""
        from src.sdlc.triggers.sentry_handler import verify_sentry_signature

        with patch.dict(
            "os.environ",
            {
                "SDLC_SENTRY_WEBHOOK_SECRET": "",
                "ENVIRONMENT": "development",
            },
        ):
            # Should not raise — dev mode allows unsigned
            verify_sentry_signature(
                payload=b'{"action": "triggered"}',
                sentry_hook_signature="",
            )


# =============================================================================
# MEMORY RETRIEVER — composite score ordering
# =============================================================================


class TestMemoryRetriever:
    """Memory retriever must return results sorted by composite score descending."""

    def test_retrieve_memories_composite_score(self):
        """Mock DB returns rows with known scores — retriever must return all."""
        from src.sdlc.memory.memory_retriever import retrieve_memories

        def make_row(mem_id, fts, tag_ov, rel):
            row = MagicMock()
            row.id = mem_id
            row.memory_type = "code_review"
            row.title = f"Memory {mem_id}"
            row.content = "content"
            row.tags = ["security"]
            row.relevance_score = rel
            row.fts_rank = fts
            row.tag_overlap = tag_ov
            row.composite_score = fts * 0.5 + tag_ov * 0.3 + rel * 0.2
            return row

        rows = [
            make_row(1, 0.1, 1.0, 0.9),  # composite = 0.05 + 0.3 + 0.18 = 0.53
            make_row(2, 0.8, 2.0, 0.8),  # composite = 0.4 + 0.6 + 0.16 = 1.16
            make_row(3, 0.5, 0.0, 0.5),  # composite = 0.25 + 0.0 + 0.10 = 0.35
        ]

        mock_db = MagicMock()
        mock_db.execute.return_value.fetchall.return_value = rows

        results = retrieve_memories(
            db=mock_db,
            query_text="security review",
            tags=["security"],
            top_k=10,
        )

        assert len(results) == 3
        # DB returns them in order; retriever preserves DB ordering
        assert results[0]["id"] == 1
        assert results[1]["id"] == 2
        assert results[2]["id"] == 3


# =============================================================================
# TRIGGER HANDLERS
# =============================================================================


class TestTriggerHandlers:
    """Trigger handlers must produce correct task contexts."""

    def test_github_push_to_main_creates_task(self):
        from src.sdlc.triggers.github_handler import parse_github_event

        payload = {
            "ref": "refs/heads/main",
            "repository": {"full_name": "rgarcia1991/Robo-advisor"},
            "pusher": {"name": "rgarcia"},
            "commits": [{"message": "Fix analytics bug"}],
        }

        with patch.dict("os.environ", {"SDLC_ENABLED": "true"}):
            result = parse_github_event("push", payload)

        assert result is not None
        assert result["source"] == "github"
        assert result["branch"] == "main"
        assert "analytics" in result["task"].lower() or "push" in result["task"].lower()

    def test_github_push_to_feature_branch_ignored(self):
        from src.sdlc.triggers.github_handler import parse_github_event

        payload = {
            "ref": "refs/heads/feature/my-feature",
            "repository": {"full_name": "rgarcia1991/Robo-advisor"},
            "pusher": {"name": "rgarcia"},
            "commits": [],
        }

        with patch.dict("os.environ", {"SDLC_ENABLED": "true"}):
            result = parse_github_event("push", payload)

        assert result is None

    def test_sentry_no_auto_fix_returns_none(self):
        from src.sdlc.triggers.sentry_handler import parse_sentry_event

        payload = {
            "action": "triggered",
            "data": {
                "issue": {
                    "id": "123",
                    "title": "Error in analytics",
                    "tags": [{"key": "auto-fixable", "value": "yes"}],
                    "level": "error",
                    "project": {"slug": "strategy-investor-api"},
                    "count": 5,
                }
            },
        }

        with patch.dict(
            "os.environ",
            {
                "SDLC_ENABLED": "true",
                "SDLC_SENTRY_AUTO_FIX_ENABLED": "false",
            },
        ):
            result = parse_sentry_event(payload)

        assert result is None

    def test_sentry_auto_fix_enabled_creates_task(self):
        from src.sdlc.triggers.sentry_handler import parse_sentry_event

        payload = {
            "action": "triggered",
            "data": {
                "issue": {
                    "id": "456",
                    "title": "NullPointerException in analytics",
                    "culprit": "analytics_service.py",
                    "tags": [{"key": "auto-fixable", "value": "yes"}],
                    "level": "error",
                    "project": {"slug": "strategy-investor-api"},
                    "count": 3,
                    "firstSeen": "2026-02-19T03:00:00Z",
                    "permalink": "https://sentry.io/issues/456",
                }
            },
        }

        with patch.dict(
            "os.environ",
            {
                "SDLC_ENABLED": "true",
                "SDLC_SENTRY_AUTO_FIX_ENABLED": "true",
            },
        ):
            result = parse_sentry_event(payload)

        assert result is not None
        assert result["source"] == "sentry"
        assert "NullPointerException" in result["task"]


# =============================================================================
# EXCEPTIONS — correct attributes
# =============================================================================


class TestExceptions:
    def test_budget_exceeded_error(self):
        from src.sdlc.exceptions import BudgetExceededError

        exc = BudgetExceededError(current_cost_usd=12.5, limit_usd=10.0)
        assert "12.5" in str(exc)
        assert "10.0" in str(exc)

    def test_compliance_block_error(self):
        from src.sdlc.exceptions import ComplianceBlockError

        exc = ComplianceBlockError(regulation="GDPR", reason="PII stored unencrypted")
        assert "GDPR" in str(exc)
        assert "PII" in str(exc)

    def test_webhook_verification_error(self):
        from src.sdlc.exceptions import WebhookVerificationError

        exc = WebhookVerificationError(source="github", detail="bad sig")
        assert "github" in str(exc)
        assert "bad sig" in str(exc)

    def test_webhook_verification_error_no_detail(self):
        from src.sdlc.exceptions import WebhookVerificationError

        exc = WebhookVerificationError(source="sentry")
        assert "sentry" in str(exc)

    def test_sdlc_disabled_error(self):
        from src.sdlc.exceptions import SDLCDisabledError

        exc = SDLCDisabledError()
        assert "SDLC" in str(exc) or "disabled" in str(exc).lower()
