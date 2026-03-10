"""030: translations table for i18n DB storage

Revision ID: 030_translations
Revises: 029_api_keys_export_jobs
Create Date: 2026-03-25

Stores translation key-value pairs per locale. The seed_translations.py
script populates initial data from the static JSON files.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "030_translations"
down_revision: str | None = "029_api_keys_export_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "translations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("locale", sa.String(10), nullable=False),
        sa.Column("key", sa.String(255), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("is_reviewed", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("locale", "key", name="uq_translation_locale_key"),
    )
    op.create_index("ix_translations_locale", "translations", ["locale"])
    op.create_index("ix_translations_key", "translations", ["key"])
    op.create_index("ix_translations_locale_key", "translations", ["locale", "key"])


def downgrade() -> None:
    op.drop_index("ix_translations_locale_key", table_name="translations")
    op.drop_index("ix_translations_key", table_name="translations")
    op.drop_index("ix_translations_locale", table_name="translations")
    op.drop_table("translations")
