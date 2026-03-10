"""032: create login_attempts table (was only created by metadata.create_all)

Revision ID: 032_login_attempts
Revises: 031_risk_profile
Create Date: 2026-03-26

Ensures the login_attempts table is tracked by Alembic so that fresh
installs via ``alembic upgrade head`` create it properly.  Uses
IF NOT EXISTS for safety in production where the table already exists.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "032_login_attempts"
down_revision: str | None = "031_risk_profile"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    conn = op.get_bind()
    # Skip if table already exists (production: created by metadata.create_all)
    if not conn.dialect.has_table(conn, "login_attempts"):
        op.create_table(
            "login_attempts",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("username", sa.String(50), nullable=False, index=True),
            sa.Column("ip_address", sa.String(45), nullable=True, index=True),
            sa.Column("user_agent", sa.String(500), nullable=True),
            sa.Column("success", sa.Boolean(), nullable=False, index=True),
            sa.Column("failure_reason", sa.String(100), nullable=True),
            sa.Column(
                "attempted_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
                index=True,
            ),
        )
        op.create_index("idx_login_ip_time", "login_attempts", ["ip_address", "attempted_at"])
        op.create_index("idx_login_user_time", "login_attempts", ["username", "attempted_at"])
        op.create_index("idx_login_success_time", "login_attempts", ["success", "attempted_at"])


def downgrade() -> None:
    op.drop_table("login_attempts")
