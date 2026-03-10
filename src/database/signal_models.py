"""
Community Signal Models (Phase N.2)

Tables for community trading via messaging:
- community_signals: Trade signals created by leaders
- signal_follows: Records of users following signals
"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from src.database.connection import Base


class CommunitySignal(Base):
    """A trade signal shared by a community leader."""

    __tablename__ = "community_signals"
    __table_args__ = ({"extend_existing": True},)

    id = Column(Integer, primary_key=True, autoincrement=True)
    leader_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ticker = Column(String(20), nullable=False, index=True)
    action = Column(String(10), nullable=False)  # buy, sell, hold
    allocation_pct = Column(Float, nullable=True)
    rationale = Column(Text, nullable=True)
    strategy_id = Column(Integer, ForeignKey("investment_strategies.id"), nullable=True)
    deep_link_token = Column(String(64), unique=True, nullable=False, index=True)
    created_at = Column(DateTime, server_default=func.now())
    expires_at = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=True)

    # relationships
    leader = relationship("User", backref="signals_created")
    follows = relationship("SignalFollow", back_populates="signal")


class SignalFollow(Base):
    """Record of a user following (acting on) a community signal."""

    __tablename__ = "signal_follows"
    __table_args__ = ({"extend_existing": True},)

    id = Column(Integer, primary_key=True, autoincrement=True)
    signal_id = Column(Integer, ForeignKey("community_signals.id"), nullable=False, index=True)
    follower_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shares_traded = Column(Float, nullable=True)
    execution_price = Column(Numeric(14, 4), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    signal = relationship("CommunitySignal", back_populates="follows")
    follower = relationship("User", backref="signals_followed")
