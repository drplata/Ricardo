"""Add jurisdiction, compliance, and v5.0 user fields

Revision ID: 003_user_jurisdiction
Revises: 2026_01_30_0000_002_fundamental_cache
Create Date: 2026-02-02

New fields:
- country_code, jurisdiction, tax_residency (compliance)
- investment_goal, target_retirement_date, esg_preference (goal planning)
- dividend_preference, trading_mode (trading enhancements)
- kyc_status, accepted_terms_version (legal/compliance)
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = "003_user_jurisdiction"
down_revision = "002_fundamental_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add v5.0 user fields for jurisdiction and enhanced preferences."""

    # Create enum types for PostgreSQL
    jurisdiction_enum = sa.Enum(
        "us", "uk", "eu", "ca", "au", "ch", "sg", "hk", "other", name="jurisdiction"
    )
    goal_type_enum = sa.Enum(
        "wealth_building",
        "retirement",
        "fire",
        "income",
        "education",
        "home_purchase",
        "emergency_fund",
        "custom",
        name="investment_goal_type",
    )
    dividend_pref_enum = sa.Enum("reinvest", "cash", "hybrid", name="dividend_preference")

    # Create enums (PostgreSQL)
    jurisdiction_enum.create(op.get_bind(), checkfirst=True)
    goal_type_enum.create(op.get_bind(), checkfirst=True)
    dividend_pref_enum.create(op.get_bind(), checkfirst=True)

    # Add new columns to users table
    with op.batch_alter_table("users", schema=None) as batch_op:
        # Jurisdiction & Compliance
        batch_op.add_column(sa.Column("country_code", sa.String(2), nullable=True))
        batch_op.add_column(
            sa.Column("jurisdiction", jurisdiction_enum, server_default="us", nullable=True)
        )
        batch_op.add_column(sa.Column("tax_residency", sa.String(2), nullable=True))
        batch_op.add_column(sa.Column("accepted_terms_version", sa.String(20), nullable=True))
        batch_op.add_column(sa.Column("accepted_terms_at", sa.DateTime(), nullable=True))
        batch_op.add_column(
            sa.Column("kyc_status", sa.String(20), server_default="pending", nullable=True)
        )
        batch_op.add_column(sa.Column("kyc_verified_at", sa.DateTime(), nullable=True))

        # Investment Preferences (Enhanced)
        batch_op.add_column(
            sa.Column(
                "investment_goal", goal_type_enum, server_default="wealth_building", nullable=True
            )
        )
        batch_op.add_column(sa.Column("target_retirement_date", sa.Date(), nullable=True))
        batch_op.add_column(
            sa.Column("esg_preference", sa.Boolean(), server_default="false", nullable=True)
        )
        batch_op.add_column(sa.Column("esg_excluded_sectors", sa.JSON(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "dividend_preference", dividend_pref_enum, server_default="reinvest", nullable=True
            )
        )

        # Trading Mode
        batch_op.add_column(
            sa.Column("trading_mode", sa.String(10), server_default="paper", nullable=True)
        )
        batch_op.add_column(sa.Column("trading_mode_confirmed_at", sa.DateTime(), nullable=True))

        # Create indexes for frequently queried fields
        batch_op.create_index("ix_users_country_code", ["country_code"])
        batch_op.create_index("ix_users_jurisdiction", ["jurisdiction"])


def downgrade() -> None:
    """Remove v5.0 user fields."""

    with op.batch_alter_table("users", schema=None) as batch_op:
        # Drop indexes
        batch_op.drop_index("ix_users_country_code")
        batch_op.drop_index("ix_users_jurisdiction")

        # Drop columns
        batch_op.drop_column("trading_mode_confirmed_at")
        batch_op.drop_column("trading_mode")
        batch_op.drop_column("dividend_preference")
        batch_op.drop_column("esg_excluded_sectors")
        batch_op.drop_column("esg_preference")
        batch_op.drop_column("target_retirement_date")
        batch_op.drop_column("investment_goal")
        batch_op.drop_column("kyc_verified_at")
        batch_op.drop_column("kyc_status")
        batch_op.drop_column("accepted_terms_at")
        batch_op.drop_column("accepted_terms_version")
        batch_op.drop_column("tax_residency")
        batch_op.drop_column("jurisdiction")
        batch_op.drop_column("country_code")

    # Drop enum types (PostgreSQL)
    op.execute("DROP TYPE IF EXISTS dividend_preference")
    op.execute("DROP TYPE IF EXISTS investment_goal_type")
    op.execute("DROP TYPE IF EXISTS jurisdiction")
