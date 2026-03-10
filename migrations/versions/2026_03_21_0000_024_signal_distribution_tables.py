"""024 — Signal distribution tables for WhatsApp integration

Creates three tables for WhatsApp signal distribution:
- signal_distribution_lists: owner-managed recipient lists
- signal_distribution_members: individual WhatsApp/email recipients
- signal_sends: audit record of every message sent

Revision ID: 024_signal_distribution_tables
Revises: 023_origin_paragraph
Create Date: 2026-02-20
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "024_signal_distribution_tables"
down_revision = "023_origin_paragraph"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- signal_distribution_lists ---
    op.create_table(
        "signal_distribution_lists",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_sdl_owner_user_id", "signal_distribution_lists", ["owner_user_id"])

    # --- signal_distribution_members ---
    op.create_table(
        "signal_distribution_members",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "list_id",
            UUID(as_uuid=True),
            sa.ForeignKey("signal_distribution_lists.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column(
            "whatsapp_number",
            sa.String(20),
            nullable=False,
            comment="E.164 format, e.g. +14155552671",
        ),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "snaptrade_connected",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_sdm_list_id", "signal_distribution_members", ["list_id"])

    # --- signal_sends ---
    op.create_table(
        "signal_sends",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "signal_id",
            sa.Integer(),
            sa.ForeignKey("community_signals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "list_id",
            UUID(as_uuid=True),
            sa.ForeignKey("signal_distribution_lists.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "member_id",
            UUID(as_uuid=True),
            sa.ForeignKey("signal_distribution_members.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "channel",
            sa.String(20),
            nullable=False,
            comment="whatsapp | email | in_app",
        ),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("delivered", sa.Boolean(), nullable=True),
        sa.Column("reply_received", sa.Text(), nullable=True),
        sa.Column("order_placed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("order_id", sa.String(100), nullable=True),
    )
    op.create_index("ix_signal_sends_signal_id", "signal_sends", ["signal_id"])
    op.create_index("ix_signal_sends_member_id", "signal_sends", ["member_id"])


def downgrade() -> None:
    op.drop_table("signal_sends")
    op.drop_table("signal_distribution_members")
    op.drop_table("signal_distribution_lists")
