"""Create rl_models table for RL portfolio optimization model persistence.

Adds the `rlmodelstatus` PostgreSQL enum and `rl_models` table with:
  - Model configuration (symbols, reward config, training params as JSON)
  - Training progress tracking (status, progress_pct, celery_task_id)
  - Evaluation metrics per split (train/val/test as JSON)
  - Deployment linkage to user_portfolios
  - Soft delete and timestamps

Revision ID: 041_rl_models
Revises: 040_unified_positions
Create Date: 2026-03-02
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers
revision = "041_rl_models"
down_revision = "040_unified_positions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Create enum ──────────────────────────────────────────────────────
    # ALTER TYPE / CREATE TYPE cannot run inside a transaction in PostgreSQL.
    op.execute("COMMIT")
    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE rlmodelstatus AS ENUM "
        "('pending', 'training', 'validating', 'ready', 'deployed', 'failed', 'archived'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; "
        "END $$;"
    )
    op.execute("BEGIN")

    # ── Create table ─────────────────────────────────────────────────────
    # NOTE: Use sa.Text() for the status column initially to avoid
    # SQLAlchemy's _on_table_create DDL event trying to CREATE TYPE again
    # (sa.Enum(create_type=False) doesn't reliably prevent this).
    # We ALTER the column type to the enum afterward.
    op.create_table(
        "rl_models",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        # Configuration
        sa.Column("symbols", sa.JSON(), nullable=False),
        sa.Column("reward_config", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("training_params", sa.JSON(), nullable=False, server_default="{}"),
        # Results
        sa.Column("train_metrics", sa.JSON(), nullable=True),
        sa.Column("val_metrics", sa.JSON(), nullable=True),
        sa.Column("test_metrics", sa.JSON(), nullable=True),
        sa.Column("model_path", sa.String(500), nullable=True),
        # Deployment
        sa.Column(
            "deployed_portfolio_id",
            sa.Integer(),
            sa.ForeignKey("user_portfolios.id", ondelete="SET NULL"),
            nullable=True,
        ),
        # Training progress
        sa.Column("celery_task_id", sa.String(255), nullable=True),
        sa.Column("progress_pct", sa.Integer(), server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        # Timestamps
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("trained_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deployed_at", sa.DateTime(timezone=True), nullable=True),
        # Soft delete
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    # ── Cast status column to the PostgreSQL enum type ────────────────
    # Must drop the text default before ALTER TYPE, then re-add as enum default.
    op.execute("ALTER TABLE rl_models ALTER COLUMN status DROP DEFAULT")
    op.execute(
        "ALTER TABLE rl_models ALTER COLUMN status TYPE rlmodelstatus USING status::rlmodelstatus"
    )
    op.execute("ALTER TABLE rl_models ALTER COLUMN status SET DEFAULT 'pending'")

    # ── Indexes ──────────────────────────────────────────────────────────
    op.create_index("ix_rl_models_user_id", "rl_models", ["user_id"])
    op.create_index("ix_rl_models_status", "rl_models", ["status"])
    op.create_index("ix_rl_models_created_at", "rl_models", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_rl_models_created_at", table_name="rl_models")
    op.drop_index("ix_rl_models_status", table_name="rl_models")
    op.drop_index("ix_rl_models_user_id", table_name="rl_models")
    op.drop_table("rl_models")
    # Note: PostgreSQL enum type 'rlmodelstatus' is intentionally NOT dropped
    # to avoid issues with any remaining references.
