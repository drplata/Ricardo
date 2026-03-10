"""031: add risk_score and risk_profile_completed_at to users

Revision ID: 031_risk_profile
Revises: 030_translations
Create Date: 2026-03-25

Adds a numeric risk score (computed from the risk questionnaire) and a
timestamp marking when the user last completed the risk assessment.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers
revision: str = "031_risk_profile"
down_revision: str | None = "030_translations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("risk_score", sa.Integer(), nullable=True, comment="Computed risk score 5-21"),
    )
    op.add_column(
        "users",
        sa.Column(
            "risk_profile_completed_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the user last completed the risk questionnaire",
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "risk_profile_completed_at")
    op.drop_column("users", "risk_score")
