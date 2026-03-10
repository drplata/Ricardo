"""Tests for gemini_service and grok_service."""

from unittest.mock import MagicMock, patch

from src.services.gemini_service import GeminiResponse, GeminiService, get_gemini_service
from src.services.grok_service import GrokResponse, GrokService, get_grok_service

# ---------------------------------------------------------------------------
# GeminiResponse
# ---------------------------------------------------------------------------


class TestGeminiResponse:
    def test_success(self):
        r = GeminiResponse(success=True, content="OK", usage={"total_tokens": 10})
        assert r.success
        assert r.content == "OK"

    def test_failure(self):
        r = GeminiResponse(success=False, error="timeout")
        assert not r.success
        assert r.error == "timeout"


# ---------------------------------------------------------------------------
# GeminiService
# ---------------------------------------------------------------------------


class TestGeminiService:
    def test_not_enabled_without_key(self):
        with patch("src.services.gemini_service.config") as mock_config:
            mock_config.GEMINI_API_KEY = ""
            svc = GeminiService(api_key="")
        assert not svc.enabled

    def test_enabled_with_key(self):
        svc = GeminiService(api_key="test-key")
        assert svc.enabled

    def test_make_request_not_enabled(self):
        with patch("src.services.gemini_service.config") as mock_config:
            mock_config.GEMINI_API_KEY = ""
            svc = GeminiService(api_key="")
        result = svc._make_request([{"role": "user", "content": "hi"}])
        assert not result.success
        assert "not configured" in result.error

    def test_health_check_not_enabled(self):
        with patch("src.services.gemini_service.config") as mock_config:
            mock_config.GEMINI_API_KEY = ""
            svc = GeminiService(api_key="")
        assert svc.health_check() is False

    @patch("httpx.Client")
    def test_make_request_success(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "Hello!"}]}}],
            "usageMetadata": {
                "promptTokenCount": 5,
                "candidatesTokenCount": 3,
                "totalTokenCount": 8,
            },
        }
        mock_resp.raise_for_status = MagicMock()
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        svc = GeminiService(api_key="test-key")
        result = svc._make_request([{"role": "user", "content": "Hello"}])
        assert result.success
        assert result.content == "Hello!"
        assert result.usage["total_tokens"] == 8

    @patch("httpx.Client")
    def test_make_request_no_candidates(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"candidates": []}
        mock_resp.raise_for_status = MagicMock()
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        svc = GeminiService(api_key="test-key")
        result = svc._make_request([{"role": "user", "content": "Hello"}])
        assert not result.success

    @patch("httpx.Client")
    def test_make_request_blocked(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "candidates": [],
            "promptFeedback": {"blockReason": "SAFETY"},
        }
        mock_resp.raise_for_status = MagicMock()
        mock_client = MagicMock()
        mock_client.__enter__ = MagicMock(return_value=mock_client)
        mock_client.__exit__ = MagicMock(return_value=False)
        mock_client.post.return_value = mock_resp
        mock_client_cls.return_value = mock_client

        svc = GeminiService(api_key="test-key")
        result = svc._make_request([{"role": "user", "content": "Hello"}])
        assert not result.success
        assert "blocked" in result.error.lower()

    def test_system_prompt_handling(self):
        """System messages should be converted to systemInstruction."""
        svc = GeminiService(api_key="test-key")
        # We just test the method doesn't crash with system messages
        # (actual API call mocked away)
        with patch("httpx.Client") as mock_cls:
            mock_resp = MagicMock()
            mock_resp.json.return_value = {
                "candidates": [{"content": {"parts": [{"text": "OK"}]}}],
                "usageMetadata": {},
            }
            mock_resp.raise_for_status = MagicMock()
            mc = MagicMock()
            mc.__enter__ = MagicMock(return_value=mc)
            mc.__exit__ = MagicMock(return_value=False)
            mc.post.return_value = mock_resp
            mock_cls.return_value = mc

            result = svc._make_request(
                [
                    {"role": "system", "content": "Be helpful"},
                    {"role": "user", "content": "Hi"},
                ]
            )
            assert result.success


# ---------------------------------------------------------------------------
# GrokResponse
# ---------------------------------------------------------------------------


class TestGrokResponse:
    def test_success(self):
        r = GrokResponse(success=True, content="Analysis done")
        assert r.success

    def test_failure(self):
        r = GrokResponse(success=False, error="rate limit")
        assert not r.success


# ---------------------------------------------------------------------------
# GrokService
# ---------------------------------------------------------------------------


class TestGrokService:
    def test_not_enabled_without_key(self):
        with patch("src.services.grok_service.config") as mock_config:
            mock_config.GROK_API_KEY = ""
            mock_config.GROK_MODEL = "grok-2-latest"
            svc = GrokService(api_key="")
        assert not svc.enabled

    def test_make_request_not_enabled(self):
        svc = GrokService(api_key="")
        svc.enabled = False
        result = svc._make_request([{"role": "user", "content": "hi"}])
        assert not result.success

    @patch("httpx.Client")
    def test_make_request_success(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "Analysis result"}}],
            "usage": {"total_tokens": 50},
        }
        mock_resp.raise_for_status = MagicMock()
        mc = MagicMock()
        mc.__enter__ = MagicMock(return_value=mc)
        mc.__exit__ = MagicMock(return_value=False)
        mc.post.return_value = mock_resp
        mock_client_cls.return_value = mc

        svc = GrokService(api_key="test-key")
        svc.enabled = True
        result = svc._make_request([{"role": "user", "content": "Hello"}])
        assert result.success
        assert result.content == "Analysis result"

    @patch("httpx.Client")
    def test_analyze_system_health(self, mock_client_cls):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": '{"summary": "OK"}'}}],
            "usage": {},
        }
        mock_resp.raise_for_status = MagicMock()
        mc = MagicMock()
        mc.__enter__ = MagicMock(return_value=mc)
        mc.__exit__ = MagicMock(return_value=False)
        mc.post.return_value = mock_resp
        mock_client_cls.return_value = mc

        svc = GrokService(api_key="test-key")
        svc.enabled = True
        result = svc.analyze_system_health({"health": 90})
        assert result.success


# ---------------------------------------------------------------------------
# Singletons
# ---------------------------------------------------------------------------


class TestSingletons:
    def test_get_gemini_service(self):
        svc = get_gemini_service()
        assert isinstance(svc, GeminiService)

    def test_get_grok_service(self):
        svc = get_grok_service()
        assert isinstance(svc, GrokService)
