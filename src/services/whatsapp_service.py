"""
WhatsApp Business API Service

Integrates with Meta Cloud API (WhatsApp Business) via httpx REST calls
to send trade signals to distribution list members and process replies.

Configuration:
    WHATSAPP_API_TOKEN:           Meta Cloud API bearer token
    WHATSAPP_PHONE_NUMBER_ID:     Business phone number ID
    WHATSAPP_WEBHOOK_VERIFY_TOKEN: Webhook verification token
    WHATSAPP_WEBHOOK_SECRET:       HMAC-SHA256 secret for payload verification
"""

import hashlib
import hmac
import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)

WHATSAPP_API_BASE = "https://graph.facebook.com/v21.0"


class WhatsAppService:
    """Sends messages and verifies webhooks via the Meta Cloud API."""

    def __init__(self) -> None:
        self.api_token = os.getenv("WHATSAPP_API_TOKEN", "")
        self.phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
        self.verify_token = os.getenv("WHATSAPP_WEBHOOK_VERIFY_TOKEN", "")
        self.webhook_secret = os.getenv("WHATSAPP_WEBHOOK_SECRET", "")

    @property
    def is_configured(self) -> bool:
        """Check if WhatsApp API credentials are set."""
        return bool(self.api_token and self.phone_number_id)

    # ── Message Sending ──────────────────────────────────────────

    async def send_signal_message(
        self,
        to_number: str,
        signal_data: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Send a trade signal notification to a WhatsApp number.

        Args:
            to_number: E.164 formatted phone number (e.g. +14155552671)
            signal_data: Dict with keys: action, ticker, strategy_name,
                         allocation_pct, rationale, signal_id

        Returns:
            Meta API response dict with message_id on success.
        """
        action = signal_data.get("action", "BUY")
        ticker = signal_data.get("ticker", "???")
        strategy = signal_data.get("strategy_name", "Strategy")
        allocation = signal_data.get("allocation_pct", 0)
        rationale = signal_data.get("rationale", "")[:200]

        body_text = (
            f"📊 Trade Signal: {action} {ticker}\n"
            f"Strategy: {strategy}\n"
            f"Allocation: {allocation}% of portfolio\n"
            f"Rationale: {rationale}\n\n"
            f"Reply with:\n"
            f'• Amount (e.g. "500") to trade ${ticker}\n'
            f"• SKIP to pass\n"
            f"• INFO for more details"
        )

        return await self._send_text(to_number, body_text)

    async def send_confirmation_request(
        self,
        to_number: str,
        signal_data: dict[str, Any],
        amount: float,
    ) -> dict[str, Any]:
        """Send order confirmation prompt after user replies with an amount."""
        action = signal_data.get("action", "BUY")
        ticker = signal_data.get("ticker", "???")

        body_text = (
            f"✅ Confirm {action} ${amount:.2f} of {ticker}?\n\n"
            f"Reply CONFIRM to execute or CANCEL to abort."
        )

        return await self._send_text(to_number, body_text)

    async def send_order_status(
        self,
        to_number: str,
        order_result: dict[str, Any],
    ) -> dict[str, Any]:
        """Send order execution result to the member."""
        success = order_result.get("success", False)
        ticker = order_result.get("ticker", "???")
        order_id = order_result.get("order_id", "N/A")

        if success:
            body_text = (
                f"🎉 Order Executed!\nTicker: {ticker}\nOrder ID: {order_id}\nStatus: Filled"
            )
        else:
            error = order_result.get("error", "Unknown error")
            body_text = (
                f"❌ Order Failed\n"
                f"Ticker: {ticker}\n"
                f"Error: {error}\n"
                f"Please try again or contact support."
            )

        return await self._send_text(to_number, body_text)

    async def send_info(
        self,
        to_number: str,
        signal_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Send extended signal details when user replies INFO."""
        ticker = signal_data.get("ticker", "???")
        action = signal_data.get("action", "BUY")
        rationale = signal_data.get("rationale", "No additional details available.")
        strategy = signal_data.get("strategy_name", "Strategy")
        performance = signal_data.get("performance_summary", "")

        body_text = (
            f"ℹ️ Signal Details: {action} {ticker}\n\n"
            f"Strategy: {strategy}\n"
            f"Full Rationale: {rationale}\n"
        )
        if performance:
            body_text += f"\nRecent Performance: {performance}"

        body_text += "\n\nReply with an amount to trade, or SKIP to pass."

        return await self._send_text(to_number, body_text)

    # ── Webhook Verification ─────────────────────────────────────

    def verify_webhook_signature(
        self,
        payload: bytes,
        signature: str,
    ) -> bool:
        """
        Verify the HMAC-SHA256 signature of an incoming webhook payload.

        Args:
            payload: Raw request body bytes
            signature: X-Hub-Signature-256 header value (sha256=...)

        Returns:
            True if signature is valid
        """
        if not self.webhook_secret:
            logger.warning("WHATSAPP_WEBHOOK_SECRET not configured — cannot verify webhook")
            return False

        expected = hmac.new(
            self.webhook_secret.encode(),
            payload,
            hashlib.sha256,
        ).hexdigest()

        provided = signature.replace("sha256=", "")
        return hmac.compare_digest(expected, provided)

    def verify_challenge(self, mode: str, token: str, challenge: str) -> str | None:
        """
        Handle Meta webhook verification (GET request).

        Returns the challenge string if verification succeeds, None otherwise.
        """
        if mode == "subscribe" and token == self.verify_token:
            return challenge
        return None

    # ── Internal ─────────────────────────────────────────────────

    async def _send_text(self, to_number: str, body: str) -> dict[str, Any]:
        """Send a plain text message via Meta Cloud API."""
        if not self.is_configured:
            logger.warning("WhatsApp not configured — message not sent")
            return {"error": "WhatsApp not configured", "sent": False}

        # Strip leading + from E.164 for Meta API
        phone = to_number.lstrip("+")

        url = f"{WHATSAPP_API_BASE}/{self.phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "text",
            "text": {"body": body},
        }

        try:
            from src.core.http_client import get_http_client

            client = get_http_client()
            # Use a shorter timeout than the shared pool default (30s) because
            # WhatsApp API responses are fast and we want to fail quickly.
            resp = await client.post(url, json=payload, headers=headers, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            message_id = data.get("messages", [{}])[0].get("id", "")
            logger.info(f"WhatsApp message sent to {phone}: {message_id}")
            return {"sent": True, "message_id": message_id}
        except httpx.HTTPStatusError as e:
            logger.error(f"WhatsApp API error: {e.response.status_code} — {e.response.text}")
            return {"sent": False, "error": str(e)}
        except Exception as e:
            logger.error(f"WhatsApp send failed: {e}")
            return {"sent": False, "error": str(e)}
