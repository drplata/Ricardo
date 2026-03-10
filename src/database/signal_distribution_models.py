"""
Signal Distribution Models (BF-3 / §15.7.3)

Provides the three tables required for WhatsApp signal distribution:
- SignalDistributionList   — owner-managed lists of recipients
- SignalDistributionMember — individual WhatsApp / email recipients
- SignalSend               — audit record of every message sent

UUIDs are used as primary keys (matching broker_models.py pattern) so
IDs are safe to expose in URLs without enumeration risk.
"""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from src.database.connection import Base


def utc_now() -> datetime:
    """Return current UTC time (timezone-aware)."""
    return datetime.now(UTC)


class SignalDistributionList(Base):
    """
    A named list of recipients for signal delivery.

    Each list is owned by a single user and can be activated/deactivated
    independently. Members are managed via SignalDistributionMember.
    """

    __tablename__ = "signal_distribution_lists"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        comment="UUID primary key — safe for URL exposure",
    )
    owner_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)

    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    # Relationships
    members = relationship(
        "SignalDistributionMember",
        back_populates="distribution_list",
        cascade="all, delete-orphan",
        lazy="select",
    )
    sends = relationship(
        "SignalSend",
        back_populates="distribution_list",
        cascade="all, delete-orphan",
        lazy="select",
    )

    __table_args__ = (
        # Single-column index created via index=True on owner_user_id Column
        {"extend_existing": True},
    )

    def __repr__(self) -> str:
        return f"<SignalDistributionList(id={self.id!s}, name='{self.name}')>"


class SignalDistributionMember(Base):
    """
    An individual recipient belonging to one distribution list.

    whatsapp_number must be in E.164 format (e.g. +14155552671).
    snaptrade_connected tracks whether the member can confirm orders
    via WhatsApp reply.
    """

    __tablename__ = "signal_distribution_members"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    list_id = Column(
        UUID(as_uuid=True),
        ForeignKey("signal_distribution_lists.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(100), nullable=False)
    whatsapp_number = Column(
        String(20),
        nullable=False,
        comment="E.164 format, e.g. +14155552671",
    )
    email = Column(String(255), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    snaptrade_connected = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="True when member has linked a brokerage via SnapTrade",
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    # Relationships
    distribution_list = relationship("SignalDistributionList", back_populates="members")
    sends = relationship(
        "SignalSend",
        back_populates="member",
        cascade="all, delete-orphan",
        lazy="select",
    )

    __table_args__ = (
        # Single-column index created via index=True on list_id Column
        {"extend_existing": True},
    )

    def __repr__(self) -> str:
        return (
            f"<SignalDistributionMember(id={self.id!s}, "
            f"name='{self.name}', number='{self.whatsapp_number}')>"
        )


class SignalSend(Base):
    """
    Audit record for every signal delivery attempt.

    One row per (signal, member, channel) combination. Captures whether
    the message was delivered and any reply received. order_placed=True
    indicates the member confirmed a trade via WhatsApp reply.
    """

    __tablename__ = "signal_sends"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    # Signal reference — FK to community_signals if that table exists
    signal_id = Column(
        Integer,
        ForeignKey("community_signals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    list_id = Column(
        UUID(as_uuid=True),
        ForeignKey("signal_distribution_lists.id", ondelete="SET NULL"),
        nullable=True,
    )
    member_id = Column(
        UUID(as_uuid=True),
        ForeignKey("signal_distribution_members.id", ondelete="SET NULL"),
        nullable=True,
    )

    channel = Column(
        String(20),
        nullable=False,
        comment="whatsapp | email | in_app",
    )
    sent_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    delivered = Column(Boolean, nullable=True, comment="NULL = unknown, True = confirmed delivery")
    reply_received = Column(Text, nullable=True, comment="Raw reply text from recipient")

    # Trade execution tracking
    order_placed = Column(Boolean, nullable=False, default=False)
    order_id = Column(String(100), nullable=True, comment="SnapTrade order ID if placed")

    # Relationships
    distribution_list = relationship("SignalDistributionList", back_populates="sends")
    member = relationship("SignalDistributionMember", back_populates="sends")

    __table_args__ = (
        # Single-column indexes created via index=True on signal_id Column;
        # member_id intentionally left without index (low-cardinality lookups go via signal_id)
        {"extend_existing": True},
    )

    def __repr__(self) -> str:
        return f"<SignalSend(id={self.id!s}, signal_id={self.signal_id}, channel='{self.channel}')>"
