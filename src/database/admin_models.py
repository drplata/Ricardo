"""
Admin Panel Database Models

Stores platform configuration, system alerts, announcement banners,
and feature flags for the admin dashboard.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Index,
    Integer,
    String,
    Text,
)

from src.database.connection import JSONB as JSON
from src.database.connection import Base


def utc_now():
    return datetime.now(UTC)


class SystemAlertModel(Base):
    """
    System-wide alerts created by admins.

    Displayed on admin dashboard and optionally to targeted users.
    """

    __tablename__ = "system_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    severity = Column(String(20), default="info", nullable=False)  # info, warning, error, critical
    is_active = Column(Boolean, default=True, nullable=False)
    created_by = Column(String(100), nullable=False)
    target_users = Column(JSON, nullable=True)  # List of user IDs or null for all

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = (
        Index("ix_system_alerts_active_severity", "is_active", "severity"),
        {"extend_existing": True},
    )


class PlatformConfig(Base):
    """
    Key-value configuration store for platform settings and feature flags.

    Categories: 'feature_flag', 'system', 'ui', 'integration'
    """

    __tablename__ = "platform_config"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(100), unique=True, nullable=False, index=True)
    value = Column(Text, nullable=False)
    category = Column(String(50), default="system", nullable=False, index=True)
    description = Column(String(300), nullable=True)

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    __table_args__ = ({"extend_existing": True},)


class AnnouncementBanner(Base):
    """
    Announcement banners displayed at the top of the app for all users.
    """

    __tablename__ = "announcement_banners"

    id = Column(Integer, primary_key=True, autoincrement=True)
    message = Column(String(500), nullable=False)
    banner_type = Column(
        String(20), default="info", nullable=False
    )  # info, warning, success, maintenance
    link_url = Column(String(500), nullable=True)
    link_text = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_by = Column(String(100), nullable=False)

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        Index("ix_banners_active", "is_active"),
        {"extend_existing": True},
    )
