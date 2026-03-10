"""Add fundamental analysis cache tables

Revision ID: 002_fundamental_cache
Revises: 001_initial_initial
Create Date: 2026-01-30

This migration adds tables for caching fundamental analysis results
and tracking earnings calendar to reduce API calls.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "002_fundamental_cache"
down_revision = "001_initial"
branch_labels = None
depends_on = None


def upgrade():
    # Create fundamental_analysis_cache table
    op.create_table(
        "fundamental_analysis_cache",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(length=10), nullable=False),
        # Company info
        sa.Column("company_name", sa.String(length=200), nullable=True),
        sa.Column("sector", sa.String(length=100), nullable=True),
        sa.Column("industry", sa.String(length=100), nullable=True),
        # Current price (updated more frequently)
        sa.Column("current_price", sa.Float(), nullable=True),
        sa.Column("price_updated_at", sa.DateTime(), nullable=True),
        # Intrinsic valuations
        sa.Column("intrinsic_value", sa.Float(), nullable=True),
        sa.Column("dcf_value", sa.Float(), nullable=True),
        sa.Column("fmp_dcf_value", sa.Float(), nullable=True),
        sa.Column("ddm_value", sa.Float(), nullable=True),
        sa.Column("comparable_value", sa.Float(), nullable=True),
        sa.Column("residual_income_value", sa.Float(), nullable=True),
        # Analyst data
        sa.Column("company_rating", sa.String(length=10), nullable=True),
        sa.Column("rating_recommendation", sa.String(length=50), nullable=True),
        sa.Column("analyst_target", sa.Float(), nullable=True),
        sa.Column("analyst_count", sa.Integer(), nullable=True),
        # Key ratios
        sa.Column("pe_ratio", sa.Float(), nullable=True),
        sa.Column("pb_ratio", sa.Float(), nullable=True),
        sa.Column("ps_ratio", sa.Float(), nullable=True),
        sa.Column("peg_ratio", sa.Float(), nullable=True),
        sa.Column("ev_ebitda", sa.Float(), nullable=True),
        sa.Column("roe", sa.Float(), nullable=True),
        sa.Column("roa", sa.Float(), nullable=True),
        sa.Column("roic", sa.Float(), nullable=True),
        sa.Column("gross_margin", sa.Float(), nullable=True),
        sa.Column("operating_margin", sa.Float(), nullable=True),
        sa.Column("net_margin", sa.Float(), nullable=True),
        sa.Column("current_ratio", sa.Float(), nullable=True),
        sa.Column("quick_ratio", sa.Float(), nullable=True),
        sa.Column("debt_to_equity", sa.Float(), nullable=True),
        sa.Column("dividend_yield", sa.Float(), nullable=True),
        sa.Column("payout_ratio", sa.Float(), nullable=True),
        # Full ratios as JSON
        sa.Column("ratios_json", sa.JSON(), nullable=True),
        # Analysis results
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("verdict", sa.String(length=50), nullable=True),
        sa.Column("undervalued", sa.Boolean(), nullable=True),
        sa.Column("upside_potential", sa.Float(), nullable=True),
        # Financial statement tracking
        sa.Column("last_fiscal_year", sa.Integer(), nullable=True),
        sa.Column("last_fiscal_quarter", sa.String(length=10), nullable=True),
        sa.Column("last_fiscal_period_end", sa.DateTime(), nullable=True),
        sa.Column("last_statement_filing_date", sa.DateTime(), nullable=True),
        # Tracking fields
        sa.Column("analysis_data_json", sa.JSON(), nullable=True),
        sa.Column("errors_json", sa.JSON(), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("last_full_analysis_at", sa.DateTime(), nullable=True),
        sa.Column("next_check_at", sa.DateTime(), nullable=True),
        # Status
        sa.Column("is_stale", sa.Boolean(), default=False, nullable=True),
        sa.Column("needs_refresh", sa.Boolean(), default=False, nullable=True),
        # Constraints
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticker", name="uq_fundamental_cache_ticker"),
    )

    # Create indexes
    op.create_index("ix_fundamental_cache_ticker", "fundamental_analysis_cache", ["ticker"])
    op.create_index(
        "ix_fundamental_cache_needs_refresh", "fundamental_analysis_cache", ["needs_refresh"]
    )
    op.create_index(
        "ix_fundamental_cache_next_check", "fundamental_analysis_cache", ["next_check_at"]
    )
    op.create_index("ix_fundamental_cache_updated", "fundamental_analysis_cache", ["updated_at"])

    # Create earnings_calendar_cache table
    op.create_table(
        "earnings_calendar_cache",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(length=10), nullable=False),
        # Earnings info
        sa.Column("earnings_date", sa.DateTime(), nullable=False),
        sa.Column("fiscal_year", sa.Integer(), nullable=True),
        sa.Column("fiscal_quarter", sa.String(length=10), nullable=True),
        # Estimates vs actuals
        sa.Column("eps_estimated", sa.Float(), nullable=True),
        sa.Column("eps_actual", sa.Float(), nullable=True),
        sa.Column("revenue_estimated", sa.Float(), nullable=True),
        sa.Column("revenue_actual", sa.Float(), nullable=True),
        # Status
        sa.Column("is_confirmed", sa.Boolean(), default=False, nullable=True),
        sa.Column("has_reported", sa.Boolean(), default=False, nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        # Constraints
        sa.PrimaryKeyConstraint("id"),
    )

    # Create indexes
    op.create_index("ix_earnings_ticker", "earnings_calendar_cache", ["ticker"])
    op.create_index("ix_earnings_date", "earnings_calendar_cache", ["earnings_date"])
    op.create_index(
        "ix_earnings_ticker_date", "earnings_calendar_cache", ["ticker", "earnings_date"]
    )


def downgrade():
    # Drop earnings_calendar_cache
    op.drop_index("ix_earnings_ticker_date", table_name="earnings_calendar_cache")
    op.drop_index("ix_earnings_date", table_name="earnings_calendar_cache")
    op.drop_index("ix_earnings_ticker", table_name="earnings_calendar_cache")
    op.drop_table("earnings_calendar_cache")

    # Drop fundamental_analysis_cache
    op.drop_index("ix_fundamental_cache_updated", table_name="fundamental_analysis_cache")
    op.drop_index("ix_fundamental_cache_next_check", table_name="fundamental_analysis_cache")
    op.drop_index("ix_fundamental_cache_needs_refresh", table_name="fundamental_analysis_cache")
    op.drop_index("ix_fundamental_cache_ticker", table_name="fundamental_analysis_cache")
    op.drop_table("fundamental_analysis_cache")
