"""Tests for src/models/model_bridge.py"""

from src.models.model_bridge import (
    EnhancedFundamentalAnalysis,
    EnhancedFundamentalAnalyst,
)


class TestEnhancedFundamentalAnalysis:
    def test_to_dict(self):
        a = EnhancedFundamentalAnalysis(
            ticker="AAPL",
            current_price=175.0,
            composite_value=200.0,
            dcf_value=210.0,
            ddm_value=190.0,
            confidence=0.75,
            undervalued=True,
            upside_potential=0.14,
            verdict="BUY",
        )
        d = a.to_dict()
        assert d["ticker"] == "AAPL"
        assert d["composite_value"] == 200.0
        assert d["dcf_value"] == 210.0
        assert d["undervalued"] is True

    def test_to_dict_none_values(self):
        a = EnhancedFundamentalAnalysis(
            ticker="AAPL",
            current_price=175.0,
            composite_value=0.0,
        )
        d = a.to_dict()
        assert d["dcf_value"] is None
        assert d["ddm_value"] is None

    def test_defaults(self):
        a = EnhancedFundamentalAnalysis(
            ticker="AAPL",
            current_price=100.0,
            composite_value=100.0,
        )
        assert a.confidence == 0.0
        assert a.verdict == "HOLD"
        assert a.errors == []


class TestDetermineVerdict:
    def setup_method(self):
        self.analyst = EnhancedFundamentalAnalyst.__new__(EnhancedFundamentalAnalyst)

    def test_strong_buy(self):
        assert self.analyst._determine_verdict(0.35, 0.7) == "STRONG_BUY"

    def test_buy(self):
        assert self.analyst._determine_verdict(0.20, 0.5) == "BUY"

    def test_hold(self):
        assert self.analyst._determine_verdict(0.05, 0.5) == "HOLD"

    def test_sell(self):
        assert self.analyst._determine_verdict(-0.20, 0.5) == "SELL"

    def test_strong_sell(self):
        assert self.analyst._determine_verdict(-0.35, 0.7) == "STRONG_SELL"

    def test_low_confidence(self):
        assert self.analyst._determine_verdict(0.50, 0.2) == "LOW_CONFIDENCE"
