"""Tests for src/tasks/sdlc_tasks.py — all 5 SDLC Celery tasks.

Each task uses deferred imports, so we patch at source module paths.
All tasks use bind=True with a MockTask self arg (celery_task fallback).
"""

from unittest.mock import MagicMock, patch

# ============================================================================
# sdlc_pipeline_task
# ============================================================================


class TestSDLCPipelineTask:
    @patch("src.tasks.sdlc_tasks.asyncio.new_event_loop")
    @patch("src.sdlc.orchestrator.SDLCOrchestrator", create=True)
    @patch("src.core.blackboard.Blackboard", create=True)
    @patch("src.database.connection.SessionLocal")
    def test_success(self, MockSession, MockBB, MockOrch, mock_loop):
        from src.tasks.sdlc_tasks import sdlc_pipeline_task

        mock_db = MagicMock()
        MockSession.return_value = mock_db
        MockBB.return_value = MagicMock()

        orch = MagicMock()
        MockOrch.from_env.return_value = orch
        mock_loop.return_value.run_until_complete.return_value = {
            "run_id": "r1",
            "deploy_decision": "skip",
        }

        result = sdlc_pipeline_task(task="fix bug", trigger_source="cli")
        assert result["run_id"] == "r1"
        mock_db.close.assert_called_once()

    @patch("src.database.connection.SessionLocal")
    def test_sdlc_disabled_error(self, MockSession):
        from src.tasks.sdlc_tasks import sdlc_pipeline_task

        MockSession.return_value = MagicMock()

        with patch(
            "src.sdlc.orchestrator.SDLCOrchestrator.from_env",
            side_effect=type("SDLCDisabledError", (Exception,), {}),
            create=True,
        ):
            # Patch the deferred import of SDLCDisabledError
            with patch.dict(
                "sys.modules",
                {
                    "src.sdlc.exceptions": MagicMock(SDLCDisabledError=Exception),
                },
            ):
                result = sdlc_pipeline_task(task="test")
                assert "error" in result or "run_id" in result

    @patch("src.tasks.sdlc_tasks.asyncio.new_event_loop")
    @patch("src.sdlc.orchestrator.SDLCOrchestrator", create=True)
    @patch("src.core.blackboard.Blackboard", create=True)
    @patch("src.database.connection.SessionLocal")
    def test_generic_exception(self, MockSession, MockBB, MockOrch, mock_loop):
        from src.tasks.sdlc_tasks import sdlc_pipeline_task

        MockSession.return_value = MagicMock()
        MockBB.return_value = MagicMock()
        MockOrch.from_env.side_effect = RuntimeError("boom")

        result = sdlc_pipeline_task(task="test")
        assert "error" in result
        assert "boom" in result["error"]


# ============================================================================
# sdlc_daily_health_task
# ============================================================================


class TestSDLCDailyHealthTask:
    @patch("src.tasks.sdlc_tasks.asyncio.new_event_loop")
    @patch("src.sdlc.triggers.scheduled_handler.build_daily_health_trigger", create=True)
    @patch("src.sdlc.orchestrator.SDLCOrchestrator", create=True)
    @patch("src.core.blackboard.Blackboard", create=True)
    @patch("src.database.connection.SessionLocal")
    def test_success(self, MockSession, MockBB, MockOrch, mock_trigger, mock_loop):
        from src.tasks.sdlc_tasks import sdlc_daily_health_task

        MockSession.return_value = MagicMock()
        MockBB.return_value = MagicMock()
        mock_trigger.return_value = {"task": "daily health check"}
        MockOrch.from_env.return_value = MagicMock()
        mock_loop.return_value.run_until_complete.return_value = {"deploy_decision": "skip"}

        result = sdlc_daily_health_task()
        assert result.get("deploy_decision") == "skip"

    @patch("src.sdlc.orchestrator.SDLCOrchestrator", create=True)
    @patch("src.core.blackboard.Blackboard", create=True)
    @patch("src.database.connection.SessionLocal")
    def test_exception(self, MockSession, MockBB, MockOrch):
        from src.tasks.sdlc_tasks import sdlc_daily_health_task

        MockSession.return_value = MagicMock()
        MockBB.return_value = MagicMock()
        MockOrch.from_env.side_effect = RuntimeError("fail")

        # Need to patch the trigger import too
        with patch(
            "src.sdlc.triggers.scheduled_handler.build_daily_health_trigger",
            return_value={"task": "check"},
            create=True,
        ):
            result = sdlc_daily_health_task()
            assert "error" in result


# ============================================================================
# sdlc_pattern_decay_task
# ============================================================================


class TestSDLCPatternDecayTask:
    @patch.dict("os.environ", {"SDLC_ENABLED": "false"})
    def test_skipped_when_disabled(self):
        from src.tasks.sdlc_tasks import sdlc_pattern_decay_task

        result = sdlc_pattern_decay_task()
        assert result["skipped"] is True

    @patch(
        "src.sdlc.memory.memory_store.run_relevance_decay",
        create=True,
        return_value={"decayed": 5, "soft_deleted": 2},
    )
    @patch("src.database.connection.SessionLocal")
    @patch.dict("os.environ", {"SDLC_ENABLED": "true"})
    def test_success(self, MockSession, mock_decay):
        from src.tasks.sdlc_tasks import sdlc_pattern_decay_task

        MockSession.return_value = MagicMock()
        result = sdlc_pattern_decay_task()
        assert result["decayed"] == 5
        assert result["soft_deleted"] == 2

    @patch(
        "src.sdlc.memory.memory_store.run_relevance_decay",
        create=True,
        side_effect=RuntimeError("db error"),
    )
    @patch("src.database.connection.SessionLocal")
    @patch.dict("os.environ", {"SDLC_ENABLED": "true"})
    def test_exception(self, MockSession, mock_decay):
        from src.tasks.sdlc_tasks import sdlc_pattern_decay_task

        MockSession.return_value = MagicMock()
        result = sdlc_pattern_decay_task()
        assert "error" in result


# ============================================================================
# sdlc_agent_improve_task
# ============================================================================


class TestSDLCAgentImproveTask:
    @patch.dict("os.environ", {"SDLC_ENABLED": "false"})
    def test_skipped_when_disabled(self):
        from src.tasks.sdlc_tasks import sdlc_agent_improve_task

        result = sdlc_agent_improve_task()
        assert result["skipped"] is True

    @patch("src.tasks.sdlc_tasks.asyncio.new_event_loop")
    @patch("src.sdlc.reflection.ReflectionEngine", create=True)
    @patch("src.sdlc.sdlc_ai_service.SDLCAIService", create=True)
    @patch("src.database.connection.SessionLocal")
    @patch.dict("os.environ", {"SDLC_ENABLED": "true"})
    def test_success(self, MockSession, MockAI, MockEngine, mock_loop):
        from src.tasks.sdlc_tasks import sdlc_agent_improve_task

        MockSession.return_value = MagicMock()
        MockAI.from_env.return_value = MagicMock()
        mock_loop.return_value.run_until_complete.return_value = {"agents_updated": 2}

        result = sdlc_agent_improve_task()
        assert result["agents_updated"] == 2

    @patch("src.sdlc.sdlc_ai_service.SDLCAIService", create=True)
    @patch("src.database.connection.SessionLocal")
    @patch.dict("os.environ", {"SDLC_ENABLED": "true"})
    def test_exception(self, MockSession, MockAI):
        from src.tasks.sdlc_tasks import sdlc_agent_improve_task

        MockSession.return_value = MagicMock()
        MockAI.from_env.side_effect = RuntimeError("fail")

        result = sdlc_agent_improve_task()
        assert "error" in result


# ============================================================================
# sdlc_weekly_code_review
# ============================================================================


class TestSDLCWeeklyCodeReview:
    @patch("src.tasks.sdlc_tasks.asyncio.new_event_loop")
    @patch("src.sdlc.triggers.scheduled_handler.build_weekly_code_review_trigger", create=True)
    @patch("src.sdlc.orchestrator.SDLCOrchestrator", create=True)
    @patch("src.core.blackboard.Blackboard", create=True)
    @patch("src.database.connection.SessionLocal")
    def test_success(self, MockSession, MockBB, MockOrch, mock_trigger, mock_loop):
        from src.tasks.sdlc_tasks import sdlc_weekly_code_review

        MockSession.return_value = MagicMock()
        MockBB.return_value = MagicMock()
        mock_trigger.return_value = {"task": "code review"}
        MockOrch.from_env.return_value = MagicMock()
        mock_loop.return_value.run_until_complete.return_value = {"findings": 3}

        result = sdlc_weekly_code_review()
        assert result["findings"] == 3

    @patch("src.sdlc.orchestrator.SDLCOrchestrator", create=True)
    @patch("src.core.blackboard.Blackboard", create=True)
    @patch("src.database.connection.SessionLocal")
    def test_exception(self, MockSession, MockBB, MockOrch):
        from src.tasks.sdlc_tasks import sdlc_weekly_code_review

        MockSession.return_value = MagicMock()
        MockBB.return_value = MagicMock()
        MockOrch.from_env.side_effect = RuntimeError("fail")

        with patch(
            "src.sdlc.triggers.scheduled_handler.build_weekly_code_review_trigger",
            return_value={"task": "review"},
            create=True,
        ):
            result = sdlc_weekly_code_review()
            assert "error" in result
