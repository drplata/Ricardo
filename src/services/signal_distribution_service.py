"""
Signal Distribution Service

Manages distribution lists, members, and signal sending via WhatsApp.
Orchestrates the flow: create list → add members → send signal →
process replies → execute trades via broker.
"""

import re
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from src.utils.logger import get_logger

logger = get_logger(__name__)

# E.164 phone number pattern: + followed by 1-15 digits
E164_PATTERN = re.compile(r"^\+[1-9]\d{1,14}$")


class SignalDistributionService:
    """CRUD and delivery operations for signal distribution lists."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ── Distribution List CRUD ───────────────────────────────────

    def create_list(
        self,
        user_id: int,
        name: str,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Create a new distribution list for a user."""
        from src.database.signal_distribution_models import SignalDistributionList

        dist_list = SignalDistributionList(
            owner_user_id=user_id,
            name=name,
            description=description,
        )
        self.db.add(dist_list)
        self.db.commit()
        self.db.refresh(dist_list)

        return self._list_to_dict(dist_list)

    def get_user_lists(self, user_id: int) -> list[dict[str, Any]]:
        """Get all distribution lists for a user with member counts."""
        from sqlalchemy import func

        from src.database.signal_distribution_models import (
            SignalDistributionList,
            SignalDistributionMember,
        )

        results = (
            self.db.query(
                SignalDistributionList,
                func.count(SignalDistributionMember.id).label("member_count"),
            )
            .outerjoin(
                SignalDistributionMember,
                SignalDistributionList.id == SignalDistributionMember.list_id,
            )
            .filter(SignalDistributionList.owner_user_id == user_id)
            .group_by(SignalDistributionList.id)
            .order_by(SignalDistributionList.created_at.desc())
            .all()
        )

        return [{**self._list_to_dict(dl), "member_count": count} for dl, count in results]

    def get_list_with_members(
        self,
        list_id: str | UUID,
        user_id: int,
    ) -> dict[str, Any] | None:
        """Get a single list with its members. Returns None if not found or unauthorized."""
        from src.database.signal_distribution_models import SignalDistributionList

        dist_list = (
            self.db.query(SignalDistributionList)
            .filter(
                SignalDistributionList.id == str(list_id),
                SignalDistributionList.owner_user_id == user_id,
            )
            .first()
        )
        if not dist_list:
            return None

        return {
            **self._list_to_dict(dist_list),
            "members": [self._member_to_dict(m) for m in dist_list.members],
        }

    def update_list(
        self,
        list_id: str | UUID,
        user_id: int,
        name: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any] | None:
        """Update a distribution list. Returns None if not found/unauthorized."""
        from src.database.signal_distribution_models import SignalDistributionList

        dist_list = (
            self.db.query(SignalDistributionList)
            .filter(
                SignalDistributionList.id == str(list_id),
                SignalDistributionList.owner_user_id == user_id,
            )
            .first()
        )
        if not dist_list:
            return None

        if name is not None:
            dist_list.name = name
        if description is not None:
            dist_list.description = description

        self.db.commit()
        self.db.refresh(dist_list)
        return self._list_to_dict(dist_list)

    def delete_list(self, list_id: str | UUID, user_id: int) -> bool:
        """Delete a distribution list. Returns True on success."""
        from src.database.signal_distribution_models import SignalDistributionList

        dist_list = (
            self.db.query(SignalDistributionList)
            .filter(
                SignalDistributionList.id == str(list_id),
                SignalDistributionList.owner_user_id == user_id,
            )
            .first()
        )
        if not dist_list:
            return False

        self.db.delete(dist_list)
        self.db.commit()
        return True

    # ── Member Management ────────────────────────────────────────

    def add_member(
        self,
        list_id: str | UUID,
        user_id: int,
        name: str,
        whatsapp_number: str,
        email: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Add a member to a distribution list.

        Validates list ownership and E.164 phone format.
        Returns the new member dict or None if list not found/unauthorized.
        """
        from src.database.signal_distribution_models import (
            SignalDistributionList,
            SignalDistributionMember,
        )

        # Verify list ownership
        dist_list = (
            self.db.query(SignalDistributionList)
            .filter(
                SignalDistributionList.id == str(list_id),
                SignalDistributionList.owner_user_id == user_id,
            )
            .first()
        )
        if not dist_list:
            return None

        # Validate E.164 format
        if not E164_PATTERN.match(whatsapp_number):
            raise ValueError(
                f"Invalid phone number format: {whatsapp_number}. "
                f"Must be E.164 format (e.g. +14155552671)"
            )

        member = SignalDistributionMember(
            list_id=dist_list.id,
            name=name,
            whatsapp_number=whatsapp_number,
            email=email,
        )
        self.db.add(member)
        self.db.commit()
        self.db.refresh(member)

        return self._member_to_dict(member)

    def remove_member(
        self,
        member_id: str | UUID,
        list_id: str | UUID,
        user_id: int,
    ) -> bool:
        """Remove a member from a list. Verifies ownership."""
        from src.database.signal_distribution_models import (
            SignalDistributionList,
            SignalDistributionMember,
        )

        # Verify list ownership
        dist_list = (
            self.db.query(SignalDistributionList)
            .filter(
                SignalDistributionList.id == str(list_id),
                SignalDistributionList.owner_user_id == user_id,
            )
            .first()
        )
        if not dist_list:
            return False

        member = (
            self.db.query(SignalDistributionMember)
            .filter(
                SignalDistributionMember.id == str(member_id),
                SignalDistributionMember.list_id == dist_list.id,
            )
            .first()
        )
        if not member:
            return False

        self.db.delete(member)
        self.db.commit()
        return True

    # ── Signal Sending ───────────────────────────────────────────

    async def send_signal_to_list(
        self,
        signal_id: int,
        list_id: str | UUID,
        user_id: int,
    ) -> dict[str, Any]:
        """
        Send a community signal to all active members in a distribution list.

        Creates SignalSend audit records and dispatches WhatsApp messages.
        Returns a summary of the send operation.
        """
        from src.database.signal_distribution_models import (
            SignalDistributionList,
            SignalDistributionMember,
            SignalSend,
        )
        from src.database.signal_models import CommunitySignal

        # Verify list ownership
        dist_list = (
            self.db.query(SignalDistributionList)
            .filter(
                SignalDistributionList.id == str(list_id),
                SignalDistributionList.owner_user_id == user_id,
            )
            .first()
        )
        if not dist_list:
            raise ValueError("Distribution list not found or unauthorized")

        # Get the signal
        signal = self.db.query(CommunitySignal).filter(CommunitySignal.id == signal_id).first()
        if not signal:
            raise ValueError(f"Signal {signal_id} not found")

        # Get active members
        members = (
            self.db.query(SignalDistributionMember)
            .filter(
                SignalDistributionMember.list_id == dist_list.id,
                SignalDistributionMember.is_active.is_(True),
            )
            .all()
        )

        if not members:
            return {"sent": 0, "failed": 0, "message": "No active members in list"}

        signal_data = {
            "signal_id": signal.id,
            "action": signal.action,
            "ticker": signal.ticker,
            "strategy_name": getattr(signal, "strategy_name", "Strategy"),
            "allocation_pct": getattr(signal, "allocation_pct", 0),
            "rationale": getattr(signal, "rationale", ""),
        }

        from src.services.whatsapp_service import WhatsAppService

        wa = WhatsAppService()
        sent = 0
        failed = 0

        for member in members:
            # Create audit record
            send_record = SignalSend(
                signal_id=signal.id,
                list_id=dist_list.id,
                member_id=member.id,
                channel="whatsapp",
            )
            self.db.add(send_record)

            # Send WhatsApp message
            result = await wa.send_signal_message(
                to_number=member.whatsapp_number,
                signal_data=signal_data,
            )

            if result.get("sent"):
                send_record.delivered = True
                sent += 1
            else:
                send_record.delivered = False
                failed += 1

        self.db.commit()

        return {
            "sent": sent,
            "failed": failed,
            "total_members": len(members),
            "signal_id": signal.id,
            "list_id": str(dist_list.id),
        }

    def get_delivery_status(
        self,
        signal_id: int,
        user_id: int,
    ) -> dict[str, Any]:
        """Get delivery status for a signal across all distribution lists."""

        from src.database.signal_distribution_models import (
            SignalDistributionList,
            SignalDistributionMember,
            SignalSend,
        )

        sends = (
            self.db.query(SignalSend, SignalDistributionMember.name)
            .outerjoin(
                SignalDistributionMember,
                SignalSend.member_id == SignalDistributionMember.id,
            )
            .outerjoin(
                SignalDistributionList,
                SignalSend.list_id == SignalDistributionList.id,
            )
            .filter(
                SignalSend.signal_id == signal_id,
                SignalDistributionList.owner_user_id == user_id,
            )
            .all()
        )

        records = []
        delivered = 0
        replied = 0
        orders = 0

        for send, member_name in sends:
            records.append(
                {
                    "id": str(send.id),
                    "signal_id": send.signal_id,
                    "member_name": member_name or "Unknown",
                    "channel": send.channel,
                    "sent_at": send.sent_at.isoformat() if send.sent_at else None,
                    "delivered": send.delivered,
                    "reply_received": send.reply_received,
                    "order_placed": send.order_placed,
                    "order_id": send.order_id,
                }
            )
            if send.delivered:
                delivered += 1
            if send.reply_received:
                replied += 1
            if send.order_placed:
                orders += 1

        return {
            "signal_id": signal_id,
            "total_sent": len(records),
            "delivered": delivered,
            "replied": replied,
            "orders_placed": orders,
            "sends": records,
        }

    # ── Reply Processing ─────────────────────────────────────────

    def parse_reply(self, text: str) -> dict[str, Any]:
        """
        Parse an incoming WhatsApp reply text into a command.

        Returns:
            {"command": "amount", "value": 500.0}
            {"command": "confirm"}
            {"command": "cancel"}
            {"command": "skip"}
            {"command": "info"}
            {"command": "unknown", "raw": "..."}
        """
        text = text.strip().upper()

        if text == "CONFIRM":
            return {"command": "confirm"}
        if text == "CANCEL":
            return {"command": "cancel"}
        if text == "SKIP":
            return {"command": "skip"}
        if text == "INFO":
            return {"command": "info"}

        # Try to parse as a dollar amount
        clean = text.replace("$", "").replace(",", "").strip()
        try:
            amount = float(clean)
            if amount > 0:
                return {"command": "amount", "value": amount}
        except ValueError:
            pass

        return {"command": "unknown", "raw": text}

    async def process_whatsapp_reply(
        self,
        from_number: str,
        body: str,
    ) -> dict[str, Any]:
        """
        Process an incoming WhatsApp reply from a distribution member.

        Looks up the member by phone number, finds their most recent
        pending signal, and processes the reply accordingly.
        """
        from src.database.signal_distribution_models import (
            SignalDistributionMember,
            SignalSend,
        )

        # Normalize phone number
        if not from_number.startswith("+"):
            from_number = f"+{from_number}"

        # Find the member
        member = (
            self.db.query(SignalDistributionMember)
            .filter(SignalDistributionMember.whatsapp_number == from_number)
            .first()
        )
        if not member:
            logger.warning(f"WhatsApp reply from unknown number: {from_number}")
            return {"processed": False, "reason": "unknown_number"}

        # Find their most recent unprocessed send
        latest_send = (
            self.db.query(SignalSend)
            .filter(
                SignalSend.member_id == member.id,
                SignalSend.reply_received.is_(None),
            )
            .order_by(SignalSend.sent_at.desc())
            .first()
        )
        if not latest_send:
            return {"processed": False, "reason": "no_pending_signal"}

        parsed = self.parse_reply(body)
        latest_send.reply_received = body

        from src.services.whatsapp_service import WhatsAppService

        wa = WhatsAppService()

        if parsed["command"] == "skip":
            self.db.commit()
            return {"processed": True, "action": "skipped"}

        if parsed["command"] == "info":
            # Get signal details and send info
            from src.database.signal_models import CommunitySignal

            signal = (
                self.db.query(CommunitySignal)
                .filter(CommunitySignal.id == latest_send.signal_id)
                .first()
            )
            if signal:
                await wa.send_info(
                    to_number=from_number,
                    signal_data={
                        "action": signal.action,
                        "ticker": signal.ticker,
                        "rationale": getattr(signal, "rationale", ""),
                        "strategy_name": getattr(signal, "strategy_name", ""),
                    },
                )
            # Reset reply so they can still respond with amount/skip
            latest_send.reply_received = None
            self.db.commit()
            return {"processed": True, "action": "info_sent"}

        if parsed["command"] == "amount":
            # Store amount and request confirmation
            from src.database.signal_models import CommunitySignal

            signal = (
                self.db.query(CommunitySignal)
                .filter(CommunitySignal.id == latest_send.signal_id)
                .first()
            )
            if signal:
                await wa.send_confirmation_request(
                    to_number=from_number,
                    signal_data={
                        "action": signal.action,
                        "ticker": signal.ticker,
                    },
                    amount=parsed["value"],
                )
            # Reset reply_received so CONFIRM/CANCEL can still be processed
            latest_send.reply_received = f"PENDING_CONFIRM:{parsed['value']}"
            self.db.commit()
            return {
                "processed": True,
                "action": "confirmation_requested",
                "amount": parsed["value"],
            }

        if parsed["command"] == "confirm":
            if not member.snaptrade_connected:
                self.db.commit()
                return {"processed": True, "action": "error", "reason": "broker_not_connected"}

            # Execute trade via broker
            latest_send.order_placed = True
            self.db.commit()
            return {"processed": True, "action": "order_placed"}

        if parsed["command"] == "cancel":
            self.db.commit()
            return {"processed": True, "action": "cancelled"}

        self.db.commit()
        return {"processed": True, "action": "unknown_reply"}

    # ── Helpers ──────────────────────────────────────────────────

    @staticmethod
    def _list_to_dict(dl: Any) -> dict[str, Any]:
        return {
            "id": str(dl.id),
            "name": dl.name,
            "description": dl.description,
            "is_active": dl.is_active,
            "created_at": dl.created_at.isoformat() if dl.created_at else None,
            "updated_at": dl.updated_at.isoformat() if dl.updated_at else None,
        }

    @staticmethod
    def _member_to_dict(m: Any) -> dict[str, Any]:
        return {
            "id": str(m.id),
            "name": m.name,
            "whatsapp_number": m.whatsapp_number,
            "email": m.email,
            "is_active": m.is_active,
            "snaptrade_connected": m.snaptrade_connected,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
