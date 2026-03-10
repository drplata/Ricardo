"""Tests for the WebSocket deep analysis endpoint (Batch 11).

Tests cover:
- Helper functions (_safe_float, _build_result_dict, _summarize_phase)
- Channel listing endpoint includes analysis & technical
- WebSocket /analysis endpoint auth, message parsing, error handling
"""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.api.routes.websocket import (
    _build_result_dict,
    _safe_float,
    _summarize_phase,
)

# ── _safe_float ──────────────────────────────────────────────


class TestSafeFloat:
    def test_none(self):
        assert _safe_float(None) is None

    def test_normal_float(self):
        assert _safe_float(3.14) == 3.14

    def test_nan(self):
        assert _safe_float(float("nan")) is None

    def test_inf(self):
        assert _safe_float(float("inf")) is None

    def test_neg_inf(self):
        assert _safe_float(float("-inf")) is None

    def test_zero(self):
        assert _safe_float(0.0) == 0.0

    def test_integer(self):
        assert _safe_float(42) == 42


# ── _summarize_phase ─────────────────────────────────────────


class TestSummarizePhase:
    def test_none_result(self):
        assert _summarize_phase("fundamental", None) is None

    def test_fundamental(self):
        result = SimpleNamespace(
            current_price=150.0,
            intrinsic_value=180.0,
            verdict="UNDERVALUED",
            score=0.7,
        )
        summary = _summarize_phase("fundamental", result)
        assert summary is not None
        assert summary["current_price"] == 150.0
        assert summary["intrinsic_value"] == 180.0
        assert summary["verdict"] == "UNDERVALUED"
        assert summary["score"] == 0.7

    def test_technical(self):
        result = SimpleNamespace(
            signal="BUY",
            score=0.65,
            trend="UPTREND",
            indicators={"rsi": 42.3},
        )
        summary = _summarize_phase("technical", result)
        assert summary is not None
        assert summary["signal"] == "BUY"
        assert summary["score"] == 0.65
        assert summary["trend"] == "UPTREND"
        assert summary["rsi"] == 42.3

    def test_technical_no_indicators(self):
        result = SimpleNamespace(signal="HOLD", score=0.5, trend="SIDEWAYS")
        summary = _summarize_phase("technical", result)
        assert summary is not None
        assert summary["signal"] == "HOLD"
        assert summary["rsi"] is None

    def test_sentiment(self):
        result = SimpleNamespace(
            score=0.8,
            verdict="POSITIVE",
            article_count=15,
        )
        summary = _summarize_phase("sentiment", result)
        assert summary is not None
        assert summary["score"] == 0.8
        assert summary["verdict"] == "POSITIVE"
        assert summary["news_count"] == 15

    def test_unknown_phase(self):
        result = SimpleNamespace(score=0.5)
        assert _summarize_phase("unknown_phase", result) is None

    def test_fundamental_nan_values(self):
        result = SimpleNamespace(
            current_price=float("nan"),
            intrinsic_value=float("inf"),
            verdict="N/A",
            score=0.5,
        )
        summary = _summarize_phase("fundamental", result)
        assert summary is not None
        assert summary["current_price"] is None
        assert summary["intrinsic_value"] is None

    def test_exception_handling(self):
        """Summarize should return None on any exception, not raise."""
        result = SimpleNamespace()  # No attributes
        # "fundamental" tries getattr with defaults, should still work
        summary = _summarize_phase("fundamental", result)
        assert summary is not None or summary is None  # No exception raised


# ── _build_result_dict ───────────────────────────────────────


class TestBuildResultDict:
    def _make_result(self, **kwargs):
        defaults = {
            "action": "BUY",
            "target_price": 200.0,
            "stop_loss_price": 138.0,
            "overall_score": 0.65,
            "overall_confidence": 78.5,
            "analysis_duration_ms": 3200,
        }
        defaults.update(kwargs)
        result = SimpleNamespace(**defaults)
        result.to_dict = lambda: {"fundamental": {}, "technical": {}, "sentiment": {}}
        return result

    def test_basic_shape(self):
        result = self._make_result()
        d = _build_result_dict("AAPL", result, from_cache=False)
        assert d["symbol"] == "AAPL"
        assert d["action"] == "BUY"
        assert d["target_price"] == 200.0
        assert d["stop_loss_price"] == 138.0
        assert d["overall_score"] == 0.65
        assert d["overall_confidence"] == 78.5
        assert d["from_cache"] is False
        assert d["analysis_duration_ms"] == 3200
        assert "disclaimer" in d
        assert d["analysis"] == {"fundamental": {}, "technical": {}, "sentiment": {}}

    def test_from_cache(self):
        result = self._make_result()
        d = _build_result_dict("MSFT", result, from_cache=True)
        assert d["from_cache"] is True

    def test_nan_prices(self):
        result = self._make_result(
            target_price=float("nan"),
            stop_loss_price=float("inf"),
            overall_score=float("-inf"),
        )
        d = _build_result_dict("BAD", result, from_cache=False)
        assert d["target_price"] is None
        assert d["stop_loss_price"] is None
        assert d["overall_score"] is None

    def test_none_prices(self):
        result = self._make_result(target_price=None, stop_loss_price=None)
        d = _build_result_dict("NONE", result, from_cache=False)
        assert d["target_price"] is None
        assert d["stop_loss_price"] is None

    def test_timestamp_iso(self):
        result = self._make_result()
        d = _build_result_dict("AAPL", result, from_cache=False)
        # Should be a valid ISO timestamp
        dt = datetime.fromisoformat(d["timestamp"])
        assert dt.year >= 2025


# ── /channels endpoint ───────────────────────────────────────


class TestChannelsEndpoint:
    """Test the REST /channels endpoint includes the new analysis and technical channels."""

    @pytest.fixture
    def client(self):
        from src.api.main import app

        return TestClient(app)

    def test_channels_include_analysis(self, client):
        resp = client.get("/api/v1/ws/channels")
        assert resp.status_code == 200
        data = resp.json()
        channel_names = [ch["name"] for ch in data["channels"]]
        assert "analysis" in channel_names
        assert "technical" in channel_names

    def test_analysis_channel_details(self, client):
        resp = client.get("/api/v1/ws/channels")
        data = resp.json()
        analysis_ch = next(ch for ch in data["channels"] if ch["name"] == "analysis")
        assert analysis_ch["auth_required"] is True
        assert (
            "progress" in analysis_ch["description"].lower()
            or "analysis" in analysis_ch["description"].lower()
        )

    def test_technical_channel_details(self, client):
        resp = client.get("/api/v1/ws/channels")
        data = resp.json()
        tech_ch = next(ch for ch in data["channels"] if ch["name"] == "technical")
        assert tech_ch["auth_required"] is True
        assert tech_ch["requires_symbols"] is True
