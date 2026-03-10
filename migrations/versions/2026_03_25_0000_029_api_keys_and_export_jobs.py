"""Add api_keys and export_jobs tables for DB persistence.

Moves API key management from in-memory to database with AES-256-GCM
encrypted scopes and HMAC-SHA256 key hashing.  Also persists data export
jobs to survive process restarts.

Revision ID: 029_api_keys_export_jobs
Revises: 028_composite_indexes
Create Date: 2026-03-25 00:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers
revision = "029_api_keys_export_jobs"
down_revision = "028_composite_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── user_api_keys ────────────────────────────────────────────────
    op.create_table(
        "user_api_keys",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "key_id",
            sa.String(64),
            unique=True,
            nullable=False,
            comment="Public key identifier (kid_xxx)",
        ),
        sa.Column(
            "key_hash",
            sa.String(128),
            unique=True,
            nullable=False,
            comment="HMAC-SHA256 hash for lookup",
        ),
        sa.Column(
            "key_prefix",
            sa.String(12),
            nullable=False,
            comment="First 8 chars of raw key for display",
        ),
        sa.Column("name", sa.String(100), nullable=False, comment="Human-readable label"),
        sa.Column(
            "encrypted_scopes",
            sa.Text(),
            nullable=False,
            comment="AES-256-GCM encrypted scope list",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_ip", sa.String(45), nullable=True),
        sa.Column("usage_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "rate_limit", sa.Integer(), nullable=True, comment="Per-minute rate limit override"
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_api_keys_user_id", "user_api_keys", ["user_id"])
    op.create_index("ix_api_keys_key_hash", "user_api_keys", ["key_hash"], unique=True)
    op.create_index("ix_api_keys_active", "user_api_keys", ["user_id", "is_active"])

    # ── data_export_jobs ─────────────────────────────────────────────
    op.create_table(
        "data_export_jobs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "job_id", sa.String(36), unique=True, nullable=False, comment="UUID job identifier"
        ),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("format", sa.String(10), nullable=False, comment="json, csv, or excel"),
        sa.Column(
            "scope",
            sa.String(20),
            nullable=False,
            comment="full, portfolios, trades, settings, activity",
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'pending'"),
            comment="pending, processing, completed, failed",
        ),
        sa.Column(
            "file_path", sa.String(500), nullable=True, comment="Local path to generated file"
        ),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_export_jobs_user_id", "data_export_jobs", ["user_id"])
    op.create_index("ix_export_jobs_job_id", "data_export_jobs", ["job_id"], unique=True)
    op.create_index("ix_export_jobs_status", "data_export_jobs", ["user_id", "status"])


def downgrade() -> None:
    op.drop_table("data_export_jobs")
    op.drop_table("user_api_keys")
