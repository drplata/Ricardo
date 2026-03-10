"""
i18n Database Models

Stores translation overrides in the database, allowing dynamic updates
through the admin panel without redeploying the frontend.

Architecture:
  Static JSON (en.json, es.json, …) → base/fallback translations
  translations table (this model)   → overrides that take priority
  API /i18n/{locale}                → merges DB on top of JSON defaults

The seed script populates from the JSON files. Admins can edit via
PATCH /admin/i18n/{locale}. AI-generated translations are stored with
is_reviewed=False for admin approval.
"""

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.database.connection import Base


class Translation(Base):
    """
    A single translation key-value pair for a specific locale.

    The (locale, key) pair is unique. `value` holds the translated text.
    `is_reviewed` flags whether a human has approved the translation
    (AI-generated entries start as False).
    """

    __tablename__ = "translations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    locale: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    is_reviewed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("locale", "key", name="uq_translation_locale_key"),
        Index("ix_translations_locale_key", "locale", "key"),
    )

    def __repr__(self) -> str:
        return f"<Translation {self.locale}:{self.key}>"
