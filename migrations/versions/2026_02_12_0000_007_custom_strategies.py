"""007 custom strategy & kpi tables

Create kpi_definitions, custom_strategies, strategy_kpi_selections,
and strategy_book_recommendations tables for §1 Custom Strategy Creator
and §2 Strategy Detail & Affiliate Links.

Revision ID: 007_custom_strategies
Revises: 006_admin_panel
Create Date: 2026-02-12

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "007_custom_strategies"
down_revision = "006_admin_panel"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── KPI Definitions ──────────────────────────────────────────────────
    op.create_table(
        "kpi_definitions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("key", sa.String(50), nullable=False),
        sa.Column(
            "category",
            sa.Enum(
                "fundamental",
                "technical",
                "risk",
                "sentiment",
                "growth",
                "valuation",
                name="kpicategory",
            ),
            nullable=False,
        ),
        sa.Column("description", sa.Text()),
        sa.Column("unit", sa.String(30)),
        sa.Column("default_operator", sa.String(10), server_default="<"),
        sa.Column("default_threshold", sa.Float()),
        sa.Column("min_value", sa.Float(), nullable=True),
        sa.Column("max_value", sa.Float(), nullable=True),
        sa.Column("data_source", sa.String(30), server_default="fmp"),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_kpi_definitions_key", "kpi_definitions", ["key"], unique=True)
    op.create_index("ix_kpi_definitions_category", "kpi_definitions", ["category"])
    op.create_index("ix_kpi_definitions_is_active", "kpi_definitions", ["is_active"])

    # ── Custom Strategies ────────────────────────────────────────────────
    op.create_table(
        "custom_strategies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("description", sa.String(500)),
        sa.Column("risk_level", sa.Integer(), nullable=False),
        sa.Column("time_horizon", sa.String(20), nullable=False),
        sa.Column("investment_category", sa.String(30), nullable=False),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("is_approved", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("used_count", sa.Integer(), server_default="0"),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "name", name="uq_custom_strategy_user_name"),
        sa.CheckConstraint("risk_level >= 1 AND risk_level <= 10", name="ck_risk_level_range"),
    )
    op.create_index("ix_custom_strategies_user_id", "custom_strategies", ["user_id"])
    op.create_index("ix_custom_strategies_slug", "custom_strategies", ["slug"])
    op.create_index(
        "idx_custom_strategy_published",
        "custom_strategies",
        ["is_published", "is_approved", "is_deleted"],
    )

    # ── Strategy KPI Selections ──────────────────────────────────────────
    op.create_table(
        "strategy_kpi_selections",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "strategy_id",
            sa.Integer(),
            sa.ForeignKey("custom_strategies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kpi_id", sa.Integer(), sa.ForeignKey("kpi_definitions.id"), nullable=False),
        sa.Column("operator", sa.String(10), nullable=False),
        sa.Column("threshold_value", sa.Float(), nullable=False),
        sa.Column("threshold_value_upper", sa.Float(), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.UniqueConstraint("strategy_id", "kpi_id", name="uq_strategy_kpi"),
        sa.CheckConstraint("priority >= 1 AND priority <= 4", name="ck_priority_range"),
    )

    # ── Strategy Book Recommendations ────────────────────────────────────
    op.create_table(
        "strategy_book_recommendations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("strategy_id", sa.Integer(), nullable=False),
        sa.Column("strategy_type", sa.String(10), nullable=False, server_default="system"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("author", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500)),
        sa.Column("cover_image_url", sa.String(500), nullable=True),
        sa.Column("amazon_affiliate_url", sa.String(500), nullable=False),
        sa.Column("amazon_asin", sa.String(20), nullable=True),
        sa.Column("display_order", sa.Integer(), server_default="1"),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("click_count", sa.Integer(), server_default="0"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint(
            "strategy_id", "strategy_type", "display_order", name="uq_book_strategy_order"
        ),
    )
    op.create_index("ix_book_recs_strategy_id", "strategy_book_recommendations", ["strategy_id"])


def downgrade() -> None:
    op.drop_table("strategy_book_recommendations")
    op.drop_table("strategy_kpi_selections")
    op.drop_table("custom_strategies")
    op.drop_table("kpi_definitions")
    op.execute("DROP TYPE IF EXISTS kpicategory")
