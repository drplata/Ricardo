"""Add region to strategies, strategy_regional_thresholds table, dashboard_layout to users

Revision ID: 040_region_thresholds_dashboard
Revises: 039_sdlc_audit_reports
Create Date: 2026-03-29

Schema changes:
- investment_strategies: add ``region`` column (MarketRegion enum, default 'us')
- New table ``strategy_regional_thresholds`` for per-region screening overrides
- users: add ``dashboard_layout`` JSON column for widget/panel preferences
"""

from alembic import op

# revision identifiers
revision = "040_region_thresholds_dashboard"
down_revision = "039_sdlc_audit_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -- 1. Add region column to investment_strategies ---------------------
    # MarketRegion enum already exists in DB with UPPERCASE values (US, EUROPE, ASIA, EMERGING, GLOBAL).
    # Create only if missing (safety net).
    op.execute("COMMIT")
    op.execute(
        "DO $$ BEGIN "
        "  CREATE TYPE marketregion AS ENUM ('US','EUROPE','ASIA','EMERGING','GLOBAL'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; "
        "END $$"
    )
    op.execute("BEGIN")

    # Add region column only if it doesn't already exist (idempotent)
    op.execute(
        "DO $$ BEGIN "
        "  ALTER TABLE investment_strategies ADD COLUMN region marketregion NOT NULL DEFAULT 'US'; "
        "EXCEPTION WHEN duplicate_column THEN NULL; "
        "END $$"
    )
    # Create index only if it doesn't already exist
    op.execute("CREATE INDEX IF NOT EXISTS idx_strategy_region ON investment_strategies (region)")

    # -- 2. Create strategy_regional_thresholds table ---------------------
    # Table may already exist from a partial migration or create_all — use IF NOT EXISTS via raw SQL
    op.execute("""
        CREATE TABLE IF NOT EXISTS strategy_regional_thresholds (
            id SERIAL PRIMARY KEY,
            strategy_id INTEGER NOT NULL REFERENCES investment_strategies(id) ON DELETE CASCADE,
            region marketregion NOT NULL,
            pe_ratio_max FLOAT,
            pe_ratio_min FLOAT,
            pb_ratio_max FLOAT,
            pb_ratio_min FLOAT,
            dividend_yield_min FLOAT,
            roe_min FLOAT,
            debt_equity_max FLOAT,
            current_ratio_min FLOAT,
            market_cap_min NUMERIC(16, 2),
            revenue_growth_min FLOAT,
            operating_margin_min FLOAT,
            extra_criteria JSONB,
            created_at TIMESTAMP DEFAULT now(),
            updated_at TIMESTAMP DEFAULT now(),
            CONSTRAINT uq_strategy_region UNIQUE (strategy_id, region)
        )
    """)
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_strategy_regional_thresholds_strategy_id "
        "ON strategy_regional_thresholds (strategy_id)"
    )

    # -- 3. Add dashboard_layout JSON column to users ---------------------
    # Add only if it doesn't already exist (idempotent)
    op.execute(
        "DO $$ BEGIN "
        "  ALTER TABLE users ADD COLUMN dashboard_layout JSONB; "
        "  COMMENT ON COLUMN users.dashboard_layout IS 'Widget grid layout and panel preferences'; "
        "EXCEPTION WHEN duplicate_column THEN NULL; "
        "END $$"
    )


def downgrade() -> None:
    op.drop_column("users", "dashboard_layout")
    op.drop_table("strategy_regional_thresholds")
    op.drop_index("idx_strategy_region", table_name="investment_strategies")
    op.drop_column("investment_strategies", "region")
    # Don't drop marketregion enum — it may be referenced elsewhere
