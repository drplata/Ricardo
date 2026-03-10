"""Tests for src/services/whatsapp_service — WhatsApp Business API integration."""

import hashlib
import hmac
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.whatsapp_service import WhatsAppService


class TestWhatsAppServiceConfig:
    """Configuration and availability tests."""

    def test_not_configured_without_env(self):
        """Service reports not configured when env vars missing."""
        with patch.dict("os.environ", {}, clear=True):
            svc = WhatsAppService()
            assert not svc.is_configured

    def test_configured_with_env(self):
        """Service reports configured when both env vars set."""
        with patch.dict(
            "os.environ",
            {"WHATSAPP_API_TOKEN": "test_token", "WHATSAPP_PHONE_NUMBER_ID": "12345"},
        ):
            svc = WhatsAppService()
            assert svc.is_configured


class TestWebhookVerification:
    """Tests for webhook signature verification and challenge handling."""

    def test_verify_challenge_success(self):
        """Valid token returns challenge string."""
        with patch.dict(
            "os.environ",
            {"WHATSAPP_WEBHOOK_VERIFY_TOKEN": "my_verify_token"},
        ):
            svc = WhatsAppService()
            result = svc.verify_challenge("subscribe", "my_verify_token", "challenge123")
            assert result == "challenge123"

    def test_verify_challenge_wrong_token(self):
        """Wrong token returns None."""
        with patch.dict(
            "os.environ",
            {"WHATSAPP_WEBHOOK_VERIFY_TOKEN": "my_verify_token"},
        ):
            svc = WhatsAppService()
            result = svc.verify_challenge("subscribe", "wrong_token", "challenge123")
            assert result is None

    def test_verify_challenge_wrong_mode(self):
        """Non-subscribe mode returns None."""
        with patch.dict(
            "os.environ",
            {"WHATSAPP_WEBHOOK_VERIFY_TOKEN": "my_verify_token"},
        ):
            svc = WhatsAppService()
            result = svc.verify_challenge("unsubscribe", "my_verify_token", "challenge123")
            assert result is None

    def test_verify_webhook_signature_valid(self):
        """Valid HMAC signature passes verification."""
        secret = "test_secret_key"
        payload = b'{"test": "data"}'
        expected_sig = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()

        with patch.dict("os.environ", {"WHATSAPP_WEBHOOK_SECRET": secret}):
            svc = WhatsAppService()
            assert svc.verify_webhook_signature(payload, f"sha256={expected_sig}")

    def test_verify_webhook_signature_invalid(self):
        """Invalid HMAC signature fails verification."""
        with patch.dict("os.environ", {"WHATSAPP_WEBHOOK_SECRET": "test_secret"}):
            svc = WhatsAppService()
            assert not svc.verify_webhook_signature(b"data", "sha256=invalid")

    def test_verify_webhook_no_secret(self):
        """Missing secret returns False."""
        with patch.dict("os.environ", {}, clear=True):
            svc = WhatsAppService()
            assert not svc.verify_webhook_signature(b"data", "sha256=anything")


class TestMessageSending:
    """Tests for message sending methods."""

    @pytest.mark.asyncio
    async def test_send_signal_not_configured(self):
        """Returns error when not configured."""
        with patch.dict("os.environ", {}, clear=True):
            svc = WhatsAppService()
            result = await svc.send_signal_message(
                "+14155552671",
                {"action": "BUY", "ticker": "AAPL"},
            )
            assert result["sent"] is False
            assert "not configured" in result["error"]

    @pytest.mark.asyncio
    async def test_send_signal_success(self):
        """Successful API call returns sent=True and message_id."""
        with patch.dict(
            "os.environ",
            {
                "WHATSAPP_API_TOKEN": "test_token",
                "WHATSAPP_PHONE_NUMBER_ID": "12345",
            },
        ):
            svc = WhatsAppService()

            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"messages": [{"id": "wamid.abc123"}]}
            mock_response.raise_for_status = MagicMock()

            with patch("src.services.whatsapp_service.httpx.AsyncClient") as mock_client:
                mock_instance = AsyncMock()
                mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
                mock_instance.__aexit__ = AsyncMock(return_value=False)
                mock_instance.post = AsyncMock(return_value=mock_response)
                mock_client.return_value = mock_instance

                result = await svc.send_signal_message(
                    "+14155552671",
                    {
                        "action": "BUY",
                        "ticker": "AAPL",
                        "strategy_name": "Growth",
                        "allocation_pct": 5,
                        "rationale": "Strong earnings",
                    },
                )

                assert result["sent"] is True
                assert result["message_id"] == "wamid.abc123"

    @pytest.mark.asyncio
    async def test_send_confirmation_request(self):
        """Confirmation request formats amount correctly."""
        with patch.dict(
            "os.environ",
            {
                "WHATSAPP_API_TOKEN": "tok",
                "WHATSAPP_PHONE_NUMBER_ID": "123",
            },
        ):
            svc = WhatsAppService()

            mock_response = MagicMock()
            mock_response.json.return_value = {"messages": [{"id": "msg1"}]}
            mock_response.raise_for_status = MagicMock()

            with patch("src.services.whatsapp_service.httpx.AsyncClient") as mock_client:
                mock_instance = AsyncMock()
                mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
                mock_instance.__aexit__ = AsyncMock(return_value=False)
                mock_instance.post = AsyncMock(return_value=mock_response)
                mock_client.return_value = mock_instance

                result = await svc.send_confirmation_request(
                    "+14155552671",
                    {"action": "BUY", "ticker": "AAPL"},
                    amount=500.0,
                )

                assert result["sent"] is True
                # Verify the message body contains the amount
                call_args = mock_instance.post.call_args
                body = call_args.kwargs.get("json", call_args[1].get("json", {}))
                text_body = body.get("text", {}).get("body", "")
                assert "$500.00" in text_body

    @pytest.mark.asyncio
    async def test_send_order_status_success(self):
        """Order status message for successful order."""
        with patch.dict(
            "os.environ",
            {
                "WHATSAPP_API_TOKEN": "tok",
                "WHATSAPP_PHONE_NUMBER_ID": "123",
            },
        ):
            svc = WhatsAppService()

            mock_response = MagicMock()
            mock_response.json.return_value = {"messages": [{"id": "msg1"}]}
            mock_response.raise_for_status = MagicMock()

            with patch("src.services.whatsapp_service.httpx.AsyncClient") as mock_client:
                mock_instance = AsyncMock()
                mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
                mock_instance.__aexit__ = AsyncMock(return_value=False)
                mock_instance.post = AsyncMock(return_value=mock_response)
                mock_client.return_value = mock_instance

                result = await svc.send_order_status(
                    "+14155552671",
                    {"success": True, "ticker": "AAPL", "order_id": "ORD-123"},
                )
                assert result["sent"] is True

    @pytest.mark.asyncio
    async def test_send_order_status_failure(self):
        """Order status message for failed order."""
        with patch.dict(
            "os.environ",
            {"WHATSAPP_API_TOKEN": "tok", "WHATSAPP_PHONE_NUMBER_ID": "123"},
        ):
            svc = WhatsAppService()
            mock_response = MagicMock()
            mock_response.json.return_value = {"messages": [{"id": "msg1"}]}
            mock_response.raise_for_status = MagicMock()

            with patch("src.services.whatsapp_service.httpx.AsyncClient") as mock_client:
                mock_instance = AsyncMock()
                mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
                mock_instance.__aexit__ = AsyncMock(return_value=False)
                mock_instance.post = AsyncMock(return_value=mock_response)
                mock_client.return_value = mock_instance

                result = await svc.send_order_status(
                    "+14155552671",
                    {"success": False, "ticker": "AAPL", "error": "Insufficient funds"},
                )
                assert result["sent"] is True
                body = mock_instance.post.call_args.kwargs.get(
                    "json", mock_instance.post.call_args[1].get("json", {})
                )
                assert "Failed" in body.get("text", {}).get("body", "")

    @pytest.mark.asyncio
    async def test_send_info(self):
        """Info message includes signal details."""
        with patch.dict(
            "os.environ",
            {"WHATSAPP_API_TOKEN": "tok", "WHATSAPP_PHONE_NUMBER_ID": "123"},
        ):
            svc = WhatsAppService()
            mock_response = MagicMock()
            mock_response.json.return_value = {"messages": [{"id": "msg1"}]}
            mock_response.raise_for_status = MagicMock()

            with patch("src.services.whatsapp_service.httpx.AsyncClient") as mock_client:
                mock_instance = AsyncMock()
                mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
                mock_instance.__aexit__ = AsyncMock(return_value=False)
                mock_instance.post = AsyncMock(return_value=mock_response)
                mock_client.return_value = mock_instance

                result = await svc.send_info(
                    "+14155552671",
                    {
                        "action": "BUY",
                        "ticker": "AAPL",
                        "rationale": "Strong earnings report",
                        "strategy_name": "Growth",
                        "performance_summary": "12% return YTD",
                    },
                )
                assert result["sent"] is True

    @pytest.mark.asyncio
    async def test_send_text_http_error(self):
        """HTTP error returns sent=False with error message."""
        import httpx

        with patch.dict(
            "os.environ",
            {"WHATSAPP_API_TOKEN": "tok", "WHATSAPP_PHONE_NUMBER_ID": "123"},
        ):
            svc = WhatsAppService()

            mock_response = MagicMock()
            mock_response.status_code = 401
            mock_response.text = "Unauthorized"
            mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
                "401", request=MagicMock(), response=mock_response
            )

            with patch("src.services.whatsapp_service.httpx.AsyncClient") as mock_client:
                mock_instance = AsyncMock()
                mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
                mock_instance.__aexit__ = AsyncMock(return_value=False)
                mock_instance.post = AsyncMock(return_value=mock_response)
                mock_client.return_value = mock_instance

                result = await svc.send_signal_message(
                    "+14155552671", {"action": "BUY", "ticker": "AAPL"}
                )
                assert result["sent"] is False
                assert "error" in result

    @pytest.mark.asyncio
    async def test_send_text_generic_error(self):
        """Generic exception returns sent=False."""
        with patch.dict(
            "os.environ",
            {"WHATSAPP_API_TOKEN": "tok", "WHATSAPP_PHONE_NUMBER_ID": "123"},
        ):
            svc = WhatsAppService()

            with patch("src.services.whatsapp_service.httpx.AsyncClient") as mock_client:
                mock_instance = AsyncMock()
                mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
                mock_instance.__aexit__ = AsyncMock(return_value=False)
                mock_instance.post = AsyncMock(side_effect=ConnectionError("Network error"))
                mock_client.return_value = mock_instance

                result = await svc.send_signal_message(
                    "+14155552671", {"action": "BUY", "ticker": "AAPL"}
                )
                assert result["sent"] is False
                assert "error" in result
