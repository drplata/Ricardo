"""Add strategy parameters column and parameter_presets table.

Phase J.1 – Parametrised Strategy Profiles.

Revision ID: 012_strategy_parameters
Revises: 011_fk_ondelete_constraints
Create Date: 2026-02-27

"""

import sqlalchemy as sa
from alembic import op

revision = "012_strategy_parameters"
down_revision = "011_fk_ondelete_constraints"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- 1. Add parameters JSON column to investment_strategies ---
    op.add_column(
        "investment_strategies",
        sa.Column("parameters", sa.JSON(), nullable=True),
    )

    # --- 2. Create strategy_parameter_presets table ---
    op.create_table(
        "strategy_parameter_presets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "strategy_id",
            sa.Integer(),
            sa.ForeignKey("investment_strategies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("parameter_values", sa.JSON(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "created_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("now()"),
        ),
    )

    op.create_index(
        "idx_preset_strategy_id",
        "strategy_parameter_presets",
        ["strategy_id"],
    )
    op.create_index(
        "idx_preset_strategy_default",
        "strategy_parameter_presets",
        ["strategy_id", "is_default"],
    )


def downgrade() -> None:
    op.drop_index("idx_preset_strategy_default", table_name="strategy_parameter_presets")
    op.drop_index("idx_preset_strategy_id", table_name="strategy_parameter_presets")
    op.drop_table("strategy_parameter_presets")
    op.drop_column("investment_strategies", "parameters")
