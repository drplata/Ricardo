"""Tests for src/services/analysis_service – DeepAnalysisResult, sanitize_for_json, AnalysisService."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from src.services.analysis_service import (
    ANALYSIS_CACHE_HOURS,
    AnalysisService,
    DeepAnalysisResult,
    sanitize_for_json,
)

# ── sanitize_for_json ───────────────────────────────────────


class TestSanitizeForJson:
    def test_passes_normal_float(self):
        assert sanitize_for_json(3.14) == 3.14

    def test_replaces_nan(self):
        assert sanitize_for_json(float("nan")) is None

    def test_replaces_inf(self):
        assert sanitize_for_json(float("inf")) is None

    def test_replaces_neg_inf(self):
        assert sanitize_for_json(float("-inf")) is None

    def test_nested_dict(self):
        d = {"a": float("nan"), "b": {"c": float("inf"), "d": 1.0}}
        result = sanitize_for_json(d)
        assert result == {"a": None, "b": {"c": None, "d": 1.0}}

    def test_nested_list(self):
        lst = [1.0, float("nan"), [float("inf"), 2.0]]
        result = sanitize_for_json(lst)
        assert result == [1.0, None, [None, 2.0]]

    def test_string_passthrough(self):
        assert sanitize_for_json("hello") == "hello"

    def test_none_passthrough(self):
        assert sanitize_for_json(None) is None

    def test_int_passthrough(self):
        assert sanitize_for_json(42) == 42

    def test_empty_dict(self):
        assert sanitize_for_json({}) == {}

    def test_empty_list(self):
        assert sanitize_for_json([]) == []


# ── DeepAnalysisResult ───────────────────────────────────────


class TestDeepAnalysisResult:
    def test_defaults(self):
        r = DeepAnalysisResult(ticker="AAPL")
        assert r.ticker == "AAPL"
        assert r.overall_score == 0.0
        assert r.overall_verdict == "HOLD"
        assert r.from_cache is False
        assert r.fundamental is None
        assert r.technical is None
        assert r.sentiment is None

    def test_to_dict_basic(self):
        r = DeepAnalysisResult(ticker="MSFT", overall_score=75.0, action="BUY")
        d = r.to_dict()
        assert d["ticker"] == "MSFT"
        assert d["overall_score"] == 75.0
        assert d["action"] == "BUY"
        assert d["fundamental"] is None

    def test_to_dict_with_analyzed_at(self):
        now = datetime.now(UTC)
        r = DeepAnalysisResult(ticker="X", analyzed_at=now)
        d = r.to_dict()
        assert d["analyzed_at"] == now.isoformat()

    def test_to_dict_sanitizes_nan(self):
        r = DeepAnalysisResult(ticker="X", overall_score=float("nan"))
        d = r.to_dict()
        assert d["overall_score"] is None

    def test_to_dict_with_mock_fundamental(self):
        fund = MagicMock()
        fund.to_dict.return_value = {"pe_ratio": 25.0, "value": float("inf")}
        r = DeepAnalysisResult(ticker="X", fundamental=fund)
        d = r.to_dict()
        assert d["fundamental"]["pe_ratio"] == 25.0
        assert d["fundamental"]["value"] is None  # inf → None


# ── AnalysisService ──────────────────────────────────────────


class TestAnalysisServiceInit:
    @patch("src.services.analysis_service.FundamentalAnalyst")
    @patch("src.services.analysis_service.TechnicalAnalyst")
    @patch("src.services.analysis_service.SentimentScout")
    def test_default_cache_hours(self, mock_ss, mock_ta, mock_fa):
        svc = AnalysisService()
        assert svc.cache_hours == ANALYSIS_CACHE_HOURS

    @patch("src.services.analysis_service.FundamentalAnalyst")
    @patch("src.services.analysis_service.TechnicalAnalyst")
    @patch("src.services.analysis_service.SentimentScout")
    def test_custom_cache_hours(self, mock_ss, mock_ta, mock_fa):
        svc = AnalysisService(cache_hours=12)
        assert svc.cache_hours == 12


class TestAnalysisServiceComposite:
    """Test _calculate_composite and _determine_action (pure logic)."""

    @patch("src.services.analysis_service.FundamentalAnalyst")
    @patch("src.services.analysis_service.TechnicalAnalyst")
    @patch("src.services.analysis_service.SentimentScout")
    def setup_method(self, method, mock_ss=None, mock_ta=None, mock_fa=None):
        with (
            patch("src.services.analysis_service.FundamentalAnalyst"),
            patch("src.services.analysis_service.TechnicalAnalyst"),
            patch("src.services.analysis_service.SentimentScout"),
        ):
            self.svc = AnalysisService()

    def _make_fundamental(self, upside=0.5, confidence=80.0):
        f = MagicMock()
        f.upside_potential = upside
        f.confidence = confidence
        return f

    def _make_technical(self, signal=0.5, strength=0.8):
        t = MagicMock()
        t.composite_signal = signal
        t.trend_strength = strength
        return t

    def _make_sentiment(self, score=0.5, confidence=80.0):
        s = MagicMock()
        s.sentiment_score = score
        s.confidence = confidence
        return s

    def test_all_none(self):
        score, verdict, conf = self.svc._calculate_composite(None, None, None)
        assert score == 0.0
        assert verdict == "HOLD"
        assert conf == 0.0

    def test_buy_signal(self):
        f = self._make_fundamental(upside=0.8, confidence=90)
        t = self._make_technical(signal=0.7, strength=0.9)
        s = self._make_sentiment(score=0.6, confidence=85)
        score, verdict, conf = self.svc._calculate_composite(f, t, s)
        assert verdict == "BUY"
        assert score > 0

    def test_sell_signal(self):
        f = self._make_fundamental(upside=-0.8, confidence=90)
        t = self._make_technical(signal=-0.7, strength=0.9)
        s = self._make_sentiment(score=-0.6, confidence=85)
        score, verdict, conf = self.svc._calculate_composite(f, t, s)
        assert verdict == "SELL"
        assert score < 0

    def test_hold_signal(self):
        f = self._make_fundamental(upside=0.1, confidence=50)
        t = self._make_technical(signal=-0.05, strength=0.3)
        s = self._make_sentiment(score=0.05, confidence=50)
        score, verdict, conf = self.svc._calculate_composite(f, t, s)
        assert verdict == "HOLD"

    def test_fundamental_only(self):
        f = self._make_fundamental(upside=0.5, confidence=70)
        score, verdict, conf = self.svc._calculate_composite(f, None, None)
        assert score != 0
        assert conf > 0

    def test_determine_action_low_confidence(self):
        action = self.svc._determine_action("BUY", 30)
        assert action == "HOLD"

    def test_determine_action_buy(self):
        action = self.svc._determine_action("BUY", 55)
        assert action == "BUY"

    def test_determine_action_strong_buy(self):
        action = self.svc._determine_action("BUY", 80)
        assert action == "STRONG_BUY"

    def test_determine_action_sell(self):
        action = self.svc._determine_action("SELL", 55)
        assert action == "SELL"

    def test_determine_action_strong_sell(self):
        action = self.svc._determine_action("SELL", 80)
        assert action == "STRONG_SELL"

    def test_determine_action_hold(self):
        action = self.svc._determine_action("HOLD", 80)
        assert action == "HOLD"


class TestAnalysisServiceRunFundamental:
    """Test _run_fundamental fallback logic."""

    @patch("src.services.analysis_service.FundamentalAnalyst")
    @patch("src.services.analysis_service.TechnicalAnalyst")
    @patch("src.services.analysis_service.SentimentScout")
    def test_fallback_on_error(self, mock_ss, mock_ta, mock_fa):
        mock_fa_instance = MagicMock()
        mock_fa_instance.analyze.side_effect = RuntimeError("API down")
        mock_fa.return_value = mock_fa_instance

        svc = AnalysisService()
        result = svc._run_fundamental("AAPL")
        assert result is not None
        assert result.ticker == "AAPL"
        assert result.current_price == 185.0
        assert "fallback" in result.errors[0].lower()

    @patch("src.services.analysis_service.FundamentalAnalyst")
    @patch("src.services.analysis_service.TechnicalAnalyst")
    @patch("src.services.analysis_service.SentimentScout")
    def test_fallback_unknown_ticker(self, mock_ss, mock_ta, mock_fa):
        mock_fa_instance = MagicMock()
        mock_fa_instance.analyze.side_effect = RuntimeError("fail")
        mock_fa.return_value = mock_fa_instance

        svc = AnalysisService()
        result = svc._run_fundamental("UNKNOWN")
        assert result.current_price == 100.0  # default

    @patch("src.services.analysis_service.FundamentalAnalyst")
    @patch("src.services.analysis_service.TechnicalAnalyst")
    @patch("src.services.analysis_service.SentimentScout")
    def test_run_technical_error_returns_none(self, mock_ss, mock_ta, mock_fa):
        mock_ta_instance = MagicMock()
        mock_ta_instance.analyze.side_effect = RuntimeError("fail")
        mock_ta.return_value = mock_ta_instance

        svc = AnalysisService()
        assert svc._run_technical("AAPL") is None

    @patch("src.services.analysis_service.FundamentalAnalyst")
    @patch("src.services.analysis_service.TechnicalAnalyst")
    @patch("src.services.analysis_service.SentimentScout")
    def test_run_sentiment_error_returns_none(self, mock_ss, mock_ta, mock_fa):
        mock_ss_instance = MagicMock()
        mock_ss_instance.analyze.side_effect = RuntimeError("fail")
        mock_ss.return_value = mock_ss_instance

        svc = AnalysisService()
        assert svc._run_sentiment("AAPL") is None


class TestAnalysisWeights:
    def test_weights_sum_to_one(self):
        total = sum(AnalysisService.ANALYSIS_WEIGHTS.values())
        assert abs(total - 1.0) < 0.001

    def test_has_required_keys(self):
        assert set(AnalysisService.ANALYSIS_WEIGHTS.keys()) == {
            "fundamental",
            "technical",
            "sentiment",
        }
