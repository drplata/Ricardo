"""
Tests for Director Agent

Tests the Director orchestrator agent functionality.
"""

import os
import sys
from unittest.mock import MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from src.agents.director import AnalysisState, Director


class TestDirectorInitialization:
    """Tests for Director initialization."""

    def test_director_default_initialization(self):
        """Test Director initializes with defaults."""
        director = Director()
        assert director is not None

    def test_director_custom_initialization(self):
        """Test Director initializes with custom values."""
        director = Director(initial_capital=50000, risk_tolerance=8)
        assert director.blackboard.get("initial_capital") == 50000
        assert director.blackboard.get("risk_tolerance") == 8

    def test_director_has_blackboard(self):
        """Test Director has blackboard."""
        director = Director()
        assert hasattr(director, "blackboard")
        assert director.blackboard is not None

    def test_director_has_agents(self):
        """Test Director has required agents."""
        director = Director()
        assert hasattr(director, "asset_finder")
        assert hasattr(director, "fundamental_analyst")
        assert hasattr(director, "risk_manager")


class TestDirectorState:
    """Tests for Director state management."""

    def test_initial_state(self):
        """Test Director starts in IDLE state."""
        director = Director()
        assert director.state == AnalysisState.IDLE

    def test_state_is_analysis_state(self):
        """Test state is AnalysisState enum."""
        director = Director()
        assert isinstance(director.state, AnalysisState)


class TestDirectorCallbacks:
    """Tests for status callback functionality."""

    def test_on_status_update(self):
        """Test registering status callback."""
        director = Director()
        callback = MagicMock()

        director.on_status_update(callback)

        assert callback in director._status_callbacks

    def test_emit_status(self):
        """Test emitting status to callbacks."""
        director = Director()
        callback = MagicMock()
        director.on_status_update(callback)

        director._emit_status("Test message", "test_agent")

        callback.assert_called_once_with("test_agent", "Test message")


class TestDirectorAnalysis:
    """Tests for Director analysis methods."""

    def test_run_analysis_method_exists(self):
        """Test run_analysis method exists."""
        director = Director()
        assert hasattr(director, "run_analysis")
        assert callable(director.run_analysis)

    def test_run_analysis_returns_valid_type(self, mock_yfinance):
        """Test run_analysis returns expected type."""
        director = Director()

        # Mock the universe to be empty
        director.asset_finder._universe = []
        result = director.run_analysis()

        # Should return None or list
        assert result is None or isinstance(result, list)
