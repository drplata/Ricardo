"""Tests for src/agents/director – AnalysisState, AgentStatus, AnalysisResult, Director init."""

from __future__ import annotations

from datetime import datetime

from src.agents.director import (
    AgentStatus,
    AnalysisResult,
    AnalysisState,
    Director,
)

# ── AnalysisState ────────────────────────────────────────────


class TestAnalysisState:
    def test_members(self):
        assert AnalysisState.IDLE.value == "idle"
        assert AnalysisState.PLANNING.value == "planning"
        assert AnalysisState.SCREENING.value == "screening"
        assert AnalysisState.ANALYZING.value == "analyzing"
        assert AnalysisState.RISK_ASSESSMENT.value == "risk_assessment"
        assert AnalysisState.OPTIMIZING.value == "optimizing"
        assert AnalysisState.COMPLETE.value == "complete"
        assert AnalysisState.FAILED.value == "failed"
        assert AnalysisState.TIMEOUT.value == "timeout"

    def test_count(self):
        assert len(AnalysisState) == 9


# ── AgentStatus ──────────────────────────────────────────────


class TestAgentStatus:
    def test_defaults(self):
        s = AgentStatus(name="fundamental", state="idle")
        assert s.name == "fundamental"
        assert s.progress == 0.0
        assert s.message == ""
        assert s.started_at is None
        assert s.completed_at is None

    def test_with_progress(self):
        now = datetime.now()
        s = AgentStatus(
            name="risk_manager",
            state="running",
            progress=0.75,
            message="Assessing risk...",
            started_at=now,
        )
        assert s.progress == 0.75
        assert s.started_at == now


# ── AnalysisResult ───────────────────────────────────────────


class TestAnalysisResult:
    def test_success_defaults(self):
        r = AnalysisResult(success=True)
        assert r.candidates == []
        assert r.portfolio_allocation == {}
        assert r.risk_assessment == {}
        assert r.total_analysis_time == 0.0
        assert r.errors == []

    def test_failure_with_errors(self):
        r = AnalysisResult(
            success=False,
            errors=["timeout", "no data"],
            total_analysis_time=60.0,
        )
        assert r.success is False
        assert len(r.errors) == 2

    def test_to_dict(self):
        r = AnalysisResult(
            success=True,
            candidates=[{"ticker": "AAPL", "verdict": "BUY"}],
            portfolio_allocation={"AAPL": 0.5, "MSFT": 0.5},
            risk_assessment={"overall_risk": "moderate"},
            total_analysis_time=15.3,
            errors=["minor warning"],
        )
        d = r.to_dict()
        assert d["success"] is True
        assert len(d["candidates"]) == 1
        assert d["portfolio_allocation"]["AAPL"] == 0.5
        assert d["total_analysis_time"] == 15.3
        assert d["errors"] == ["minor warning"]

    def test_to_dict_keys(self):
        r = AnalysisResult(success=True)
        d = r.to_dict()
        expected = {
            "success",
            "candidates",
            "portfolio_allocation",
            "risk_assessment",
            "total_analysis_time",
            "errors",
        }
        assert set(d.keys()) == expected

    def test_list_fields_independent(self):
        r1 = AnalysisResult(success=True)
        r2 = AnalysisResult(success=True)
        r1.errors.append("err")
        assert r2.errors == []

    def test_with_candidates(self):
        candidates = [
            {"ticker": "AAPL", "confidence": 85, "verdict": "BUY"},
            {"ticker": "MSFT", "confidence": 70, "verdict": "HOLD"},
            {"ticker": "GOOG", "confidence": 60, "verdict": "HOLD"},
        ]
        r = AnalysisResult(success=True, candidates=candidates)
        d = r.to_dict()
        assert len(d["candidates"]) == 3


# ── Director class ───────────────────────────────────────────


class TestDirectorInit:
    def test_default(self):
        d = Director()
        assert d.state == AnalysisState.IDLE
        assert d.blackboard is not None

    def test_with_params(self):
        d = Director(initial_capital=50000, risk_tolerance=7, universe="sp500")
        assert d.state == AnalysisState.IDLE

    def test_timeouts(self):
        assert Director.AGENT_TIMEOUT == 60
        assert Director.TOTAL_TIMEOUT == 300

    def test_retry_config(self):
        assert Director.MAX_RETRIES == 3
        assert Director.RETRY_DELAY == 2
