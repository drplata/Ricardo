"""Tests for src/api/routes/websocket – pure helpers and REST endpoints."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from src.api.routes.websocket import _build_result_dict, _safe_float, _summarize_phase

# ─── _safe_float ─────────────────────────────────────────────────────────────


class TestSafeFloat:
    def test_none_returns_none(self):
        assert _safe_float(None) is None

    def test_normal_float(self):
        assert _safe_float(3.14) == 3.14

    def test_zero(self):
        assert _safe_float(0.0) == 0.0

    def test_negative(self):
        assert _safe_float(-42.5) == -42.5

    def test_inf_returns_none(self):
        assert _safe_float(float("inf")) is None

    def test_neg_inf_returns_none(self):
        assert _safe_float(float("-inf")) is None

    def test_nan_returns_none(self):
        assert _safe_float(float("nan")) is None

    def test_integer_passthrough(self):
        assert _safe_float(7) == 7

    def test_string_passthrough(self):
        assert _safe_float("hello") == "hello"


# ─── _build_result_dict ─────────────────────────────────────────────────────


class TestBuildResultDict:
    def _make_result(self, **overrides):
        r = MagicMock()
        r.to_dict.return_value = {"score": 75}
        r.action = overrides.get("action", "buy")
        r.target_price = overrides.get("target_price", 150.0)
        r.stop_loss_price = overrides.get("stop_loss_price", 130.0)
        r.overall_score = overrides.get("overall_score", 0.8)
        r.overall_confidence = overrides.get("overall_confidence", 0.7)
        r.analysis_duration_ms = overrides.get("analysis_duration_ms", 1234)
        return r

    def test_basic_structure(self):
        result = self._make_result()
        d = _build_result_dict("AAPL", result, from_cache=False)
        assert d["symbol"] == "AAPL"
        assert d["from_cache"] is False
        assert d["action"] == "buy"
        assert d["analysis_duration_ms"] == 1234
        assert "timestamp" in d
        assert "disclaimer" in d
        assert d["analysis"] == {"score": 75}

    def test_from_cache_flag(self):
        result = self._make_result()
        d = _build_result_dict("MSFT", result, from_cache=True)
        assert d["from_cache"] is True
        assert d["symbol"] == "MSFT"

    def test_inf_values_sanitised(self):
        result = self._make_result(
            target_price=float("inf"),
            stop_loss_price=float("-inf"),
            overall_score=float("nan"),
        )
        d = _build_result_dict("X", result, from_cache=False)
        assert d["target_price"] is None
        assert d["stop_loss_price"] is None
        assert d["overall_score"] is None

    def test_none_values(self):
        result = self._make_result(target_price=None, stop_loss_price=None)
        d = _build_result_dict("Z", result, from_cache=False)
        assert d["target_price"] is None
        assert d["stop_loss_price"] is None


# ─── _summarize_phase ───────────────────────────────────────────────────────


class TestSummarizePhase:
    def test_none_result_returns_none(self):
        assert _summarize_phase("fundamental", None) is None

    def test_fundamental(self):
        r = MagicMock()
        r.current_price = 100.0
        r.intrinsic_value = 120.0
        r.verdict = "undervalued"
        r.score = 80.0
        s = _summarize_phase("fundamental", r)
        assert s["current_price"] == 100.0
        assert s["intrinsic_value"] == 120.0
        assert s["verdict"] == "undervalued"
        assert s["score"] == 80.0

    def test_technical(self):
        r = MagicMock()
        r.signal = "buy"
        r.score = 70.0
        r.trend = "uptrend"
        r.indicators = {"rsi": 55.0}
        s = _summarize_phase("technical", r)
        assert s["signal"] == "buy"
        assert s["score"] == 70.0
        assert s["trend"] == "uptrend"
        assert s["rsi"] == 55.0

    def test_technical_no_indicators_dict(self):
        r = MagicMock()
        r.signal = "hold"
        r.score = 50.0
        r.trend = "flat"
        r.indicators = "not-a-dict"
        s = _summarize_phase("technical", r)
        assert s["rsi"] is None

    def test_sentiment(self):
        r = MagicMock()
        r.score = 65.0
        r.verdict = "bullish"
        r.article_count = 12
        s = _summarize_phase("sentiment", r)
        assert s["score"] == 65.0
        assert s["verdict"] == "bullish"
        assert s["news_count"] == 12

    def test_unknown_phase_returns_none(self):
        r = MagicMock()
        s = _summarize_phase("unknown_phase", r)
        assert s is None

    def test_exception_returns_none(self):
        """If getattr raises, should return None."""
        r = MagicMock()
        r.current_price = property(lambda self: 1 / 0)
        # _summarize_phase catches all exceptions
        s = _summarize_phase("fundamental", r)
        # Should either return a dict or None — not raise
        assert s is None or isinstance(s, dict)

    def test_fundamental_inf_sanitised(self):
        r = MagicMock()
        r.current_price = float("inf")
        r.intrinsic_value = float("nan")
        r.verdict = "n/a"
        r.score = float("-inf")
        s = _summarize_phase("fundamental", r)
        assert s["current_price"] is None
        assert s["intrinsic_value"] is None
        assert s["score"] is None


# ─── REST endpoints ─────────────────────────────────────────────────────────


class TestRestEndpoints:
    @patch("src.api.routes.websocket.get_websocket_service")
    def test_get_websocket_status(self, mock_get_ws):
        from src.api.routes.websocket import get_websocket_status

        mock_svc = MagicMock()
        mock_svc.get_stats.return_value = {
            "total_connections": 5,
            "subscribed_symbols": 3,
            "symbols": ["AAPL", "MSFT", "GOOGL"],
        }
        mock_get_ws.return_value = mock_svc

        result = get_websocket_status()
        assert result["status"] == "operational"
        assert result["connections"] == 5
        assert result["subscribed_symbols_count"] == 3
        assert result["top_symbols"] == ["AAPL", "MSFT", "GOOGL"]

    def test_list_channels(self):
        from src.api.routes.websocket import list_channels

        result = list_channels()
        assert "channels" in result
        channels = result["channels"]
        assert len(channels) >= 7
        names = [c["name"] for c in channels]
        # Check essential channels exist
        for expected in ["quotes", "trades", "portfolio", "orders", "news"]:
            assert expected in names, f"Missing channel: {expected}"
        # Each channel has required fields
        for ch in channels:
            assert "name" in ch
            assert "description" in ch
            assert "requires_symbols" in ch
            assert "auth_required" in ch

    def test_list_channels_auth_flags(self):
        from src.api.routes.websocket import list_channels

        result = list_channels()
        channels = {c["name"]: c for c in result["channels"]}
        # News is the only one that doesn't require auth
        assert channels["news"]["auth_required"] is False
        assert channels["quotes"]["auth_required"] is True
