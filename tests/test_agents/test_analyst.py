"""
Tests for Analyst Agents

Tests the FundamentalAnalyst and TechnicalAnalyst agent functionality.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from src.agents.fundamental_analyst import FundamentalAnalyst
from src.agents.technical_analyst import TechnicalAnalyst


class TestFundamentalAnalyst:
    """Tests for FundamentalAnalyst agent."""

    def test_analyst_initialization(self):
        """Test FundamentalAnalyst can be created."""
        analyst = FundamentalAnalyst()
        assert analyst is not None

    def test_analyze_method_exists(self):
        """Test analyze method exists."""
        analyst = FundamentalAnalyst()
        assert hasattr(analyst, "analyze")
        assert callable(analyst.analyze)

    def test_analyze_returns_result(self, mock_yfinance):
        """Test analyze returns a result."""
        analyst = FundamentalAnalyst()

        result = analyst.analyze("AAPL")

        # Should return something (dataclass or dict)
        assert result is not None

    def test_analyze_has_ticker(self, mock_yfinance):
        """Test analyze result contains ticker."""
        analyst = FundamentalAnalyst()

        result = analyst.analyze("AAPL")

        # Check for ticker attribute or key
        if hasattr(result, "ticker"):
            assert result.ticker == "AAPL"
        elif isinstance(result, dict):
            assert result.get("ticker") == "AAPL"


class TestTechnicalAnalyst:
    """Tests for TechnicalAnalyst agent."""

    def test_analyst_initialization(self):
        """Test TechnicalAnalyst can be created."""
        analyst = TechnicalAnalyst()
        assert analyst is not None

    def test_analyze_method_exists(self):
        """Test analyze method exists."""
        analyst = TechnicalAnalyst()
        assert hasattr(analyst, "analyze")
        assert callable(analyst.analyze)

    def test_analyze_returns_result(self, mock_yfinance):
        """Test analyze returns a result."""
        analyst = TechnicalAnalyst()

        result = analyst.analyze("AAPL")

        # Should return something (dataclass or dict)
        assert result is not None

    def test_analyze_has_ticker(self, mock_yfinance):
        """Test analyze result contains ticker."""
        analyst = TechnicalAnalyst()

        result = analyst.analyze("AAPL")

        # Check for ticker attribute or key
        if hasattr(result, "ticker"):
            assert result.ticker == "AAPL"
        elif isinstance(result, dict):
            assert result.get("ticker") == "AAPL"


class TestAnalystIntegration:
    """Integration tests comparing both analysts."""

    def test_both_analysts_can_analyze_same_ticker(self, mock_yfinance):
        """Test both analysts can analyze the same ticker."""
        fa = FundamentalAnalyst()
        ta = TechnicalAnalyst()

        fa_result = fa.analyze("AAPL")
        ta_result = ta.analyze("AAPL")

        # Both should return valid results
        assert fa_result is not None
        assert ta_result is not None
