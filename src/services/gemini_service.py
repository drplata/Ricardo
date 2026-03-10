"""
Google Gemini AI Integration Service

Uses Google's Gemini API as the primary AI provider.
Supports Gemini 2.0 Flash (fast/cheap) and Gemini 2.0 Pro (complex tasks).

Features:
- Text generation with system prompts
- Structured JSON output
- Streaming support
- Health check endpoint
"""

import logging
from dataclasses import dataclass

import httpx

from src.config.settings import config

logger = logging.getLogger(__name__)


@dataclass
class GeminiResponse:
    """Response from Gemini API."""

    success: bool
    content: str = ""
    usage: dict = None
    error: str = None


class GeminiService:
    """
    Google Gemini AI service.

    Uses the Gemini REST API via httpx for consistency with Grok service.
    Supports both gemini-2.0-flash (fast, cost-effective) and gemini-2.0-pro.
    """

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, api_key: str = None):
        """Initialize Gemini service."""
        self.api_key = api_key or getattr(config, "GEMINI_API_KEY", "")
        self.model = getattr(config, "GEMINI_MODEL", "gemini-2.0-flash")
        self.timeout = getattr(config, "GEMINI_TIMEOUT", 120)
        self.enabled = bool(self.api_key)

        if self.enabled:
            logger.info(f"Gemini service initialized with model: {self.model}")
        else:
            logger.warning("Gemini API key not configured")

    def _make_request(
        self,
        messages: list[dict],
        max_tokens: int = 4096,
        temperature: float = 0.1,
        system_prompt: str = None,
    ) -> GeminiResponse:
        """
        Make request to Gemini API.

        Converts the standard messages format (OpenAI-style) to Gemini's
        format internally.

        Args:
            messages: List of message dicts with 'role' and 'content' keys.
                      Supports 'system', 'user', and 'assistant' roles.
            max_tokens: Maximum output tokens.
            temperature: Creativity (0.0 - 2.0).
            system_prompt: Optional system instruction (overrides system message in messages).

        Returns:
            GeminiResponse with success status and content.
        """
        if not self.enabled:
            return GeminiResponse(success=False, error="Gemini not configured")

        try:
            # Extract system instruction from messages or parameter
            system_instruction = system_prompt
            gemini_contents = []

            for msg in messages:
                role = msg.get("role", "user")
                content = msg.get("content", "")

                if role == "system":
                    if not system_instruction:
                        system_instruction = content
                    continue
                elif role == "assistant":
                    gemini_contents.append({"role": "model", "parts": [{"text": content}]})
                else:  # user
                    gemini_contents.append({"role": "user", "parts": [{"text": content}]})

            # Build request payload
            payload = {
                "contents": gemini_contents,
                "generationConfig": {
                    "maxOutputTokens": max_tokens,
                    "temperature": temperature,
                },
            }

            # Add system instruction if provided
            if system_instruction:
                payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

            url = f"{self.BASE_URL}/models/{self.model}:generateContent"

            # NOTE: Intentionally uses sync httpx.Client (not the shared async pool
            # from src.core.http_client) because _make_request is synchronous.
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    url,
                    json=payload,
                    headers={"x-goog-api-key": self.api_key},
                )
                response.raise_for_status()

                data = response.json()

                # Extract content from Gemini response
                candidates = data.get("candidates", [])
                if not candidates:
                    error_msg = data.get("error", {}).get("message", "No candidates returned")
                    # Check for blocked content
                    block_reason = data.get("promptFeedback", {}).get("blockReason")
                    if block_reason:
                        error_msg = f"Content blocked: {block_reason}"
                    return GeminiResponse(success=False, error=error_msg)

                content_parts = candidates[0].get("content", {}).get("parts", [])
                content = "".join(part.get("text", "") for part in content_parts)

                # Extract usage metadata
                usage_metadata = data.get("usageMetadata", {})
                usage = {
                    "input_tokens": usage_metadata.get("promptTokenCount", 0),
                    "output_tokens": usage_metadata.get("candidatesTokenCount", 0),
                    "total_tokens": usage_metadata.get("totalTokenCount", 0),
                }

                return GeminiResponse(success=True, content=content, usage=usage)

        except httpx.HTTPStatusError as e:
            error_body = ""
            try:
                error_body = e.response.json().get("error", {}).get("message", "")
            except Exception:
                error_body = e.response.text[:200]
            logger.error(f"Gemini API HTTP error: {e.response.status_code} - {error_body}")
            return GeminiResponse(
                success=False, error=f"HTTP {e.response.status_code}: {error_body}"
            )
        except httpx.TimeoutException:
            logger.error(f"Gemini API timeout after {self.timeout}s")
            return GeminiResponse(success=False, error=f"Timeout after {self.timeout}s")
        except Exception as e:
            logger.error(f"Gemini API error: {e}")
            return GeminiResponse(success=False, error=str(e))

    def health_check(self) -> bool:
        """
        Quick health check - send a minimal request to verify connectivity.

        Returns:
            True if Gemini API is reachable and responding.
        """
        if not self.enabled:
            return False

        try:
            result = self._make_request(
                messages=[{"role": "user", "content": "Reply with OK"}],
                max_tokens=10,
                temperature=0.0,
            )
            return result.success
        except Exception:
            return False


# Singleton instance
_gemini_service: GeminiService | None = None


def get_gemini_service() -> GeminiService:
    """Get the global Gemini service instance."""
    global _gemini_service
    if _gemini_service is None:
        _gemini_service = GeminiService()
    return _gemini_service
