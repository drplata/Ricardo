"""006 admin panel tables

Create system_alerts, platform_config, and announcement_banners tables
for the §7 Admin Panel.

Revision ID: 006_admin_panel
Revises: 005_data_provider_mappings
Create Date: 2026-02-10

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "006_admin_panel"
down_revision = "005_data_provider_mappings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ----- system_alerts -----
    op.create_table(
        "system_alerts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(20), server_default="info", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("target_users", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_system_alerts_active_severity",
        "system_alerts",
        ["is_active", "severity"],
    )
    op.create_index(
        "ix_system_alerts_created_at",
        "system_alerts",
        ["created_at"],
    )

    # ----- platform_config -----
    op.create_table(
        "platform_config",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("key", sa.String(100), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("category", sa.String(50), server_default="system", nullable=False),
        sa.Column("description", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key"),
    )
    op.create_index("ix_platform_config_key", "platform_config", ["key"])
    op.create_index("ix_platform_config_category", "platform_config", ["category"])

    # ----- announcement_banners -----
    op.create_table(
        "announcement_banners",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("banner_type", sa.String(20), server_default="info", nullable=False),
        sa.Column("link_url", sa.String(500), nullable=True),
        sa.Column("link_text", sa.String(100), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_banners_active", "announcement_banners", ["is_active"])


def downgrade() -> None:
    op.drop_table("announcement_banners")
    op.drop_table("platform_config")
    op.drop_table("system_alerts")
