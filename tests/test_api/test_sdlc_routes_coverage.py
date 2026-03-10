"""Coverage tests for src/api/routes/sdlc.py — schemas + helpers."""

import os
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from src.api.routes.sdlc import _check_sdlc_enabled
from src.api.schemas.misc_schemas import (
    SDLCAgentImproveResponse as AgentImproveResponse,
)
from src.api.schemas.misc_schemas import (
    SDLCRunRequest as RunRequest,
)
from src.api.schemas.misc_schemas import (
    SDLCRunResponse as RunResponse,
)

# ============================================================================
# Schemas
# ============================================================================


class TestRunRequest:
    def test_valid_minimal(self):
        r = RunRequest(task="Fix the bug in auth module")
        assert r.dry_run is False
        assert r.agent is None

    def test_valid_full(self):
        r = RunRequest(task="Deploy new feature", dry_run=True, agent="code_reviewer")
        assert r.dry_run is True
        assert r.agent == "code_reviewer"

    def test_task_too_short(self):
        with pytest.raises(ValidationError):
            RunRequest(task="ab")

    def test_task_max_length(self):
        r = RunRequest(task="x" * 10_000)
        assert len(r.task) == 10_000

    def test_task_over_max_length(self):
        with pytest.raises(ValidationError):
            RunRequest(task="x" * 10_001)


class TestRunResponse:
    def test_valid(self):
        r = RunResponse(run_id="abc-123", status="queued", message="Pipeline queued")
        assert r.run_id == "abc-123"
        assert r.status == "queued"


class TestAgentImproveResponse:
    def test_valid_empty(self):
        r = AgentImproveResponse(agents_updated=[], skipped_reason="Task queued")
        assert r.agents_updated == []

    def test_valid_with_agents(self):
        r = AgentImproveResponse(
            agents_updated=["code_reviewer", "security_scanner"],
            skipped_reason="",
        )
        assert len(r.agents_updated) == 2


# ============================================================================
# _check_sdlc_enabled
# ============================================================================


class TestCheckSdlcEnabled:
    @patch.dict(os.environ, {"SDLC_ENABLED": "true"})
    def test_enabled(self):
        # Should not raise
        _check_sdlc_enabled()

    @patch.dict(os.environ, {"SDLC_ENABLED": "false"})
    def test_disabled(self):
        with pytest.raises(HTTPException) as exc_info:
            _check_sdlc_enabled()
        assert exc_info.value.status_code == 503
        assert "not enabled" in exc_info.value.detail

    @patch.dict(os.environ, {}, clear=True)
    def test_not_set(self):
        os.environ.pop("SDLC_ENABLED", None)
        with pytest.raises(HTTPException) as exc_info:
            _check_sdlc_enabled()
        assert exc_info.value.status_code == 503

    @patch.dict(os.environ, {"SDLC_ENABLED": "TRUE"})
    def test_case_insensitive(self):
        # Should not raise — .lower() handles case
        _check_sdlc_enabled()
