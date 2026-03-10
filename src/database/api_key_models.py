"""
ORM Models for API Key Management & Data Export Jobs

Tables:
- user_api_keys: Persistent API key storage with encrypted scopes
- data_export_jobs: Track data export job lifecycle
"""

from datetime import UTC, datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from src.database.connection import Base


class UserApiKey(Base):
    """Persistent API key with AES-256-GCM encrypted scopes."""

    __tablename__ = "user_api_keys"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    key_id = Column(
        String(64), unique=True, nullable=False, comment="Public key identifier (kid_xxx)"
    )
    key_hash = Column(String(128), unique=True, nullable=False, comment="HMAC-SHA256 for lookup")
    key_prefix = Column(String(12), nullable=False, comment="First 8 chars for display")
    name = Column(String(100), nullable=False, comment="Human-readable label")
    encrypted_scopes = Column(Text, nullable=False, comment="AES-256-GCM encrypted scope list")
    is_active = Column(Boolean, nullable=False, default=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    last_used_ip = Column(String(45), nullable=True)
    usage_count = Column(Integer, nullable=False, default=0)
    rate_limit = Column(Integer, nullable=True, comment="Per-minute rate limit override")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", backref="api_keys", lazy="select")

    def __repr__(self) -> str:
        return f"<UserApiKey key_id={self.key_id!r} user_id={self.user_id} active={self.is_active}>"


class DataExportJob(Base):
    """Track data export job lifecycle (pending → processing → completed/failed)."""

    __tablename__ = "data_export_jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(String(36), unique=True, nullable=False, comment="UUID job identifier")
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    format = Column(String(10), nullable=False, comment="json, csv, or excel")
    scope = Column(
        String(20), nullable=False, comment="full, portfolios, trades, settings, activity"
    )
    status = Column(String(20), nullable=False, default="pending")
    file_path = Column(String(500), nullable=True, comment="Local path to generated file")
    file_size = Column(Integer, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    completed_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", backref="export_jobs", lazy="select")

    def __repr__(self) -> str:
        return f"<DataExportJob job_id={self.job_id!r} status={self.status!r}>"
