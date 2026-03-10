"""Tests for src/services/finbert_service — FinBERT via HuggingFace Inference API."""

import time
from unittest.mock import MagicMock, patch

import pytest

from src.services.finbert_service import (
    _MAX_TEXT_LENGTH,
    FinBertResult,
    FinBertService,
)

# ── FinBertResult ───────────────────────────────────────────


class TestFinBertResult:
    def test_creation(self):
        r = FinBertResult(
            label="positive",
            score=0.85,
            confidence=0.92,
            raw_scores={"positive": 0.92, "negative": 0.03, "neutral": 0.05},
        )
        assert r.label == "positive"
        assert r.score == 0.85
        assert r.confidence == 0.92
        assert r.raw_scores["positive"] == 0.92

    def test_negative_score(self):
        r = FinBertResult(
            label="negative",
            score=-0.78,
            confidence=0.88,
            raw_scores={"positive": 0.05, "negative": 0.88, "neutral": 0.07},
        )
        assert r.score < 0
        assert r.label == "negative"


# ── FinBertService init ─────────────────────────────────────


class TestFinBertServiceInit:
    @patch("src.services.finbert_service.config")
    def test_uses_config_token(self, mock_config):
        mock_config.HF_TOKEN = "hf_test123"
        svc = FinBertService()
        assert svc.is_configured is True

    def test_explicit_token(self):
        svc = FinBertService(api_token="hf_explicit")
        assert svc.is_configured is True

    @patch("src.services.finbert_service.config")
    def test_no_token(self, mock_config):
        mock_config.HF_TOKEN = ""
        svc = FinBertService(api_token="")
        assert svc.is_configured is False

    def test_custom_timeout(self):
        svc = FinBertService(api_token="hf_x", timeout=30.0)
        assert svc._timeout == 30.0


# ── Circuit breaker ─────────────────────────────────────────


class TestCircuitBreaker:
    def test_no_skip_initially(self):
        svc = FinBertService(api_token="hf_x")
        assert svc._should_skip() is False

    def test_skip_after_failure(self):
        svc = FinBertService(api_token="hf_x")
        svc._record_failure()
        assert svc._should_skip() is True
        assert svc._available is False

    def test_reset_after_success(self):
        svc = FinBertService(api_token="hf_x")
        svc._record_failure()
        svc._record_success()
        assert svc._should_skip() is False
        assert svc._available is True

    def test_cooldown_expires(self):
        svc = FinBertService(api_token="hf_x")
        svc._cooldown_seconds = 0.01  # Very short for testing
        svc._record_failure()
        time.sleep(0.02)
        assert svc._should_skip() is False


# ── analyze_text ────────────────────────────────────────────


class TestAnalyzeText:
    @patch("src.services.finbert_service.config")
    def test_returns_none_when_not_configured(self, mock_config):
        mock_config.HF_TOKEN = ""
        svc = FinBertService(api_token="")
        assert svc.analyze_text("some text") is None

    def test_returns_none_for_empty_text(self):
        svc = FinBertService(api_token="hf_x")
        assert svc.analyze_text("") is None
        assert svc.analyze_text("   ") is None

    def test_returns_none_when_circuit_open(self):
        svc = FinBertService(api_token="hf_x")
        svc._record_failure()
        assert svc.analyze_text("some text") is None

    @patch("src.services.finbert_service.httpx.post")
    def test_successful_classification(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            [
                {"label": "positive", "score": 0.92},
                {"label": "negative", "score": 0.03},
                {"label": "neutral", "score": 0.05},
            ]
        ]
        mock_post.return_value = mock_resp

        svc = FinBertService(api_token="hf_test")
        result = svc.analyze_text("Revenue grew 20% year over year")

        assert result is not None
        assert result.label == "positive"
        assert result.score > 0
        assert result.confidence == 0.92
        assert svc._available is True

    @patch("src.services.finbert_service.httpx.post")
    def test_negative_classification(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            [
                {"label": "positive", "score": 0.05},
                {"label": "negative", "score": 0.88},
                {"label": "neutral", "score": 0.07},
            ]
        ]
        mock_post.return_value = mock_resp

        svc = FinBertService(api_token="hf_test")
        result = svc.analyze_text("Company reported massive losses")

        assert result is not None
        assert result.label == "negative"
        assert result.score < 0

    @patch("src.services.finbert_service.httpx.post")
    def test_rate_limited_returns_none(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_post.return_value = mock_resp

        svc = FinBertService(api_token="hf_test")
        result = svc.analyze_text("some text")

        assert result is None
        assert svc._available is False

    @patch("src.services.finbert_service.httpx.post")
    def test_server_error_records_failure(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        mock_resp.text = "Internal Server Error"
        mock_post.return_value = mock_resp

        svc = FinBertService(api_token="hf_test")
        result = svc.analyze_text("some text")

        assert result is None
        assert svc._should_skip() is True

    @patch("src.services.finbert_service.httpx.post")
    def test_truncates_long_text(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            [
                {"label": "neutral", "score": 0.9},
                {"label": "positive", "score": 0.05},
                {"label": "negative", "score": 0.05},
            ]
        ]
        mock_post.return_value = mock_resp

        svc = FinBertService(api_token="hf_test")
        long_text = "x" * 5000
        svc.analyze_text(long_text)

        # Verify the sent text was truncated
        call_args = mock_post.call_args
        sent_text = call_args.kwargs.get("json", call_args[1].get("json", {}))["inputs"]
        assert len(sent_text) == _MAX_TEXT_LENGTH

    @patch("src.services.finbert_service.httpx.post")
    def test_timeout_retries(self, mock_post):
        import httpx

        mock_post.side_effect = httpx.TimeoutException("timeout")

        svc = FinBertService(api_token="hf_test", timeout=1.0)
        result = svc.analyze_text("text")

        assert result is None
        # Should have retried (_MAX_RETRIES + 1 times)
        assert mock_post.call_count == 3  # 2 retries + 1 initial


# ── analyze_batch ───────────────────────────────────────────


class TestAnalyzeBatch:
    @patch("src.services.finbert_service.config")
    def test_returns_nones_when_not_configured(self, mock_config):
        mock_config.HF_TOKEN = ""
        svc = FinBertService(api_token="")
        results = svc.analyze_batch(["text1", "text2"])
        assert results == [None, None]

    def test_empty_list(self):
        svc = FinBertService(api_token="hf_x")
        assert svc.analyze_batch([]) == []

    @patch("src.services.finbert_service.httpx.post")
    def test_successful_batch(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            [
                {"label": "positive", "score": 0.9},
                {"label": "negative", "score": 0.05},
                {"label": "neutral", "score": 0.05},
            ],
            [
                {"label": "negative", "score": 0.8},
                {"label": "positive", "score": 0.1},
                {"label": "neutral", "score": 0.1},
            ],
        ]
        mock_post.return_value = mock_resp

        svc = FinBertService(api_token="hf_test")
        results = svc.analyze_batch(["good news", "bad news"])

        assert len(results) == 2
        assert results[0].label == "positive"
        assert results[1].label == "negative"

    @patch("src.services.finbert_service.httpx.post")
    def test_batch_error_returns_nones(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        mock_post.return_value = mock_resp

        svc = FinBertService(api_token="hf_test")
        results = svc.analyze_batch(["a", "b", "c"])
        assert results == [None, None, None]


# ── _parse_response ─────────────────────────────────────────


class TestParseResponse:
    def test_nested_list(self):
        data = [
            [
                {"label": "positive", "score": 0.85},
                {"label": "negative", "score": 0.10},
                {"label": "neutral", "score": 0.05},
            ]
        ]
        result = FinBertService._parse_response(data)
        assert result is not None
        assert result.label == "positive"
        assert result.score == pytest.approx(0.75, abs=0.01)  # 0.85 - 0.10

    def test_flat_list(self):
        data = [
            {"label": "negative", "score": 0.90},
            {"label": "positive", "score": 0.05},
            {"label": "neutral", "score": 0.05},
        ]
        result = FinBertService._parse_response(data)
        assert result is not None
        assert result.label == "negative"
        assert result.score < 0

    def test_empty_data(self):
        assert FinBertService._parse_response([]) is None
        assert FinBertService._parse_response([[]]) is None

    def test_malformed_data(self):
        assert FinBertService._parse_response([{"bad": "data"}]) is None

    def test_polarity_range(self):
        # Pure positive
        r = FinBertService._parse_response(
            [
                [
                    {"label": "positive", "score": 1.0},
                    {"label": "negative", "score": 0.0},
                    {"label": "neutral", "score": 0.0},
                ]
            ]
        )
        assert r.score == 1.0

        # Pure negative
        r = FinBertService._parse_response(
            [
                [
                    {"label": "positive", "score": 0.0},
                    {"label": "negative", "score": 1.0},
                    {"label": "neutral", "score": 0.0},
                ]
            ]
        )
        assert r.score == -1.0
