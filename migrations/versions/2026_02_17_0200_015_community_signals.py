"""Phase N.2: Community Trading via Messaging

- Create community_signals table
- Create signal_follows table

Revision ID: 015
Revises: 014
"""

import sqlalchemy as sa
from alembic import op

revision = "015"
down_revision = "014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── community_signals ─────────────────────────────────────────────────
    op.create_table(
        "community_signals",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "leader_user_id",
            sa.Integer,
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("action", sa.String(10), nullable=False),
        sa.Column("allocation_pct", sa.Float, nullable=True),
        sa.Column("rationale", sa.Text, nullable=True),
        sa.Column(
            "strategy_id",
            sa.Integer,
            sa.ForeignKey("investment_strategies.id"),
            nullable=True,
        ),
        sa.Column("deep_link_token", sa.String(64), unique=True, nullable=False),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime, nullable=False),
        sa.Column("is_active", sa.Boolean, server_default="true"),
    )
    op.create_index("ix_community_signals_leader_user_id", "community_signals", ["leader_user_id"])
    op.create_index("ix_community_signals_ticker", "community_signals", ["ticker"])
    op.create_index(
        "ix_community_signals_deep_link_token", "community_signals", ["deep_link_token"]
    )

    # ── signal_follows ────────────────────────────────────────────────────
    op.create_table(
        "signal_follows",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "signal_id",
            sa.Integer,
            sa.ForeignKey("community_signals.id"),
            nullable=False,
        ),
        sa.Column(
            "follower_user_id",
            sa.Integer,
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("shares_traded", sa.Float, nullable=True),
        sa.Column("execution_price", sa.Float, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("ix_signal_follows_signal_id", "signal_follows", ["signal_id"])
    op.create_index("ix_signal_follows_follower_user_id", "signal_follows", ["follower_user_id"])


def downgrade() -> None:
    op.drop_table("signal_follows")
    op.drop_table("community_signals")
