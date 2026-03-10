"""022 — User alerts tables

Adds two new tables for user-defined price/news alerts:
    - user_alerts        : alert definitions (per-user, per-ticker)
    - alert_trigger_logs : immutable fire-event log

Three new PostgreSQL ENUMs:
    - alerttype     : price_above | price_below | pct_change | news_keyword | volume_spike
    - alertstatus   : active | triggered | paused | expired
    - alertdelivery : in_app | email | both

Revision ID: 022_user_alerts
Revises: 021_sdlc_tables
Create Date: 2026-03-10 00:00:00.000000
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "022_user_alerts"
down_revision = "021_sdlc_tables"
branch_labels = None
depends_on = None


# =============================================================================
# ENUM HELPERS
# =============================================================================

_ENUMS = [
    ("alerttype", ["price_above", "price_below", "pct_change", "news_keyword", "volume_spike"]),
    ("alertstatus", ["active", "triggered", "paused", "expired"]),
    ("alertdelivery", ["in_app", "email", "both"]),
]


def _create_enums() -> None:
    conn = op.get_bind()
    for name, values in _ENUMS:
        exists = conn.execute(
            sa.text("SELECT 1 FROM pg_type WHERE typname = :n"), {"n": name}
        ).scalar()
        if not exists:
            quoted = ", ".join(f"'{v}'" for v in values)
            conn.execute(sa.text(f"CREATE TYPE {name} AS ENUM ({quoted})"))


def _drop_enums() -> None:
    conn = op.get_bind()
    for name, _ in reversed(_ENUMS):
        conn.execute(sa.text(f"DROP TYPE IF EXISTS {name}"))


# =============================================================================
# UPGRADE
# =============================================================================


def upgrade() -> None:
    _create_enums()

    # ------------------------------------------------------------------
    # user_alerts
    # ------------------------------------------------------------------
    op.create_table(
        "user_alerts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column(
            "alert_type",
            postgresql.ENUM(name="alerttype", create_type=False),
            nullable=False,
        ),
        sa.Column("threshold", sa.Numeric(18, 6), nullable=True),
        sa.Column("keyword", sa.String(255), nullable=True),
        sa.Column(
            "delivery",
            postgresql.ENUM(name="alertdelivery", create_type=False),
            nullable=False,
            server_default="in_app",
        ),
        sa.Column(
            "status",
            postgresql.ENUM(name="alertstatus", create_type=False),
            nullable=False,
            server_default="active",
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("triggered_value", sa.Numeric(18, 6), nullable=True),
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
    op.create_index("ix_user_alerts_user_id", "user_alerts", ["user_id"])
    op.create_index("ix_user_alerts_ticker", "user_alerts", ["ticker"])
    op.create_index("ix_user_alerts_status", "user_alerts", ["status"])
    op.create_index("ix_user_alerts_user_status", "user_alerts", ["user_id", "status"])
    op.create_index("ix_user_alerts_ticker_status", "user_alerts", ["ticker", "status"])

    # ------------------------------------------------------------------
    # alert_trigger_logs
    # ------------------------------------------------------------------
    op.create_table(
        "alert_trigger_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "alert_id",
            sa.Integer(),
            sa.ForeignKey("user_alerts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("trigger_value", sa.Numeric(18, 6), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
        sa.Column(
            "delivered",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_alert_trigger_logs_alert_id", "alert_trigger_logs", ["alert_id"])
    op.create_index("ix_alert_trigger_logs_user_id", "alert_trigger_logs", ["user_id"])
    op.create_index("ix_alert_trigger_logs_created_at", "alert_trigger_logs", ["created_at"])


# =============================================================================
# DOWNGRADE
# =============================================================================


def downgrade() -> None:
    op.drop_table("alert_trigger_logs")
    op.drop_table("user_alerts")
    _drop_enums()
