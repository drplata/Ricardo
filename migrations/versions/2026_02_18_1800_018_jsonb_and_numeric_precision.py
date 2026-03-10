"""Batch 4: JSON → JSONB columns, Float → Numeric for monetary columns.

- Convert all JSON columns to JSONB for GIN indexing and query operators
- Convert price / dollar-amount columns from Float to Numeric(14,4) / Numeric(16,2)
  to eliminate IEEE-754 rounding in financial calculations

Revision ID: 018_jsonb_numeric
Revises: 017_audit_hardening
Create Date: 2026-02-18

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "018_jsonb_numeric"
down_revision = "017_audit_hardening"
branch_labels = None
depends_on = None

# ---------------------------------------------------------------------------
# All (table, column) pairs that are currently JSON and need JSONB
# ---------------------------------------------------------------------------
_JSON_COLUMNS: list[tuple[str, str]] = [
    # models.py
    ("users", "totp_backup_codes"),
    ("users", "esg_excluded_sectors"),
    ("user_portfolios", "positions"),
    ("user_portfolios", "target_allocation"),
    ("analysis_results", "result_data"),
    ("stock_data", "fundamentals"),
    ("stock_valuations", "fundamental_data"),
    ("stock_valuations", "technical_data"),
    ("stock_valuations", "recent_headlines"),
    ("stock_valuations", "sentiment_data"),
    ("stock_strategy_alignments", "criteria_matches"),
    ("stock_strategy_alignments", "criteria_values"),
    ("audit_log", "details"),
    ("dead_letter_entries", "payload"),
    ("webhook_event_log", "response_body"),
    ("analysis_tasks", "args"),
    ("analysis_tasks", "kwargs"),
    # strategy_models.py
    ("investment_strategies", "entry_rules"),
    ("investment_strategies", "exit_rules"),
    ("investment_strategies", "position_sizing_rules"),
    ("investment_strategies", "rebalancing_rules"),
    ("investment_strategies", "screening_criteria"),
    ("investment_strategies", "sector_focus"),
    ("investment_strategies", "sector_exclusions"),
    ("investment_strategies", "parameters"),
    ("investment_strategies", "data_requirements"),
    ("factors", "data_requirements"),
    ("strategy_backtests", "equity_curve"),
    ("strategy_backtests", "monthly_returns"),
    ("strategy_backtests", "drawdown_series"),
    ("strategy_backtests", "trade_log"),
    ("strategy_parameter_presets", "parameter_values"),
    ("user_strategy_preferences", "preferred_categories"),
    ("user_strategy_preferences", "excluded_categories"),
    ("user_strategy_preferences", "preferred_sectors"),
    ("user_strategy_preferences", "excluded_sectors"),
    ("strategy_signals", "signal_reasons"),
    # billing_models.py
    ("subscription_tiers", "features"),
    ("credit_purchases", "extra_data"),
    ("billing_metrics", "tier_breakdown"),
    # broker_models.py
    ("rebalance_preferences", "excluded_sectors"),
    ("rebalance_actions", "trigger_detail"),
    # ai_models.py
    ("ai_responses", "response_parsed"),
    ("compliance_audit_log", "details"),
    ("llm_response_cache", "response_structured"),
    # ops_models.py
    ("operation_incidents", "log_entries"),
    ("operation_incidents", "metrics"),
    ("performance_metrics", "drift_details"),
    ("feature_recommendations", "success_metrics"),
    ("feature_recommendations", "acceptance_criteria"),
    ("model_optimizations", "current_config"),
    ("model_optimizations", "current_metrics"),
    ("model_optimizations", "recommended_config"),
    ("model_optimizations", "analysis_details"),
    ("model_optimizations", "post_application_metrics"),
    ("ai_analysis_reports", "key_achievements"),
    ("ai_analysis_reports", "critical_findings"),
    ("ai_analysis_reports", "key_insights"),
    ("ai_analysis_reports", "top_recommendations"),
    ("ai_analysis_reports", "quick_wins"),
    ("ai_analysis_reports", "strategic_initiatives"),
    ("recommendation_impacts", "success_factors"),
    ("recommendation_impacts", "failure_factors"),
    ("analysis_tasks", "results_summary"),
    ("app_notifications", "extra_data"),
    ("scheduler_settings", "setting_value"),
    # admin_models.py
    ("system_alerts", "target_users"),
    # analytics_models.py
    ("chart_states", "indicators"),
    ("chart_states", "drawings"),
    ("support_resistance_cache", "resistance_levels"),
    ("support_resistance_cache", "support_levels"),
    # chat_models.py
    ("conversation_messages", "metadata"),
    # news_models.py
    ("news_signal_cache", "key_factors"),
    # fundamental_cache.py
    ("fundamental_cache", "ratios_json"),
    ("fundamental_analysis_cache", "analysis_data_json"),
    ("fundamental_analysis_cache", "errors_json"),
]

# ---------------------------------------------------------------------------
# Float → Numeric conversions for monetary / price columns
# ---------------------------------------------------------------------------
_NUMERIC_14_4: list[tuple[str, str]] = [
    # models.py — AnalysisResult
    ("analysis_results", "target_price"),
    ("analysis_results", "current_price"),
    # models.py — StockData
    ("stock_data", "current_price"),
    # models.py — StockValuation (valuation prices)
    ("stock_valuations", "dcf_value"),
    ("stock_valuations", "ddm_value"),
    ("stock_valuations", "comparable_value"),
    ("stock_valuations", "residual_income_value"),
    ("stock_valuations", "intrinsic_value"),
    ("stock_valuations", "current_price"),
    # models.py — StockValuation (technicals that are price levels)
    ("stock_valuations", "sma_20"),
    ("stock_valuations", "sma_50"),
    ("stock_valuations", "sma_200"),
    ("stock_valuations", "ema_12"),
    ("stock_valuations", "ema_26"),
    ("stock_valuations", "bollinger_upper"),
    ("stock_valuations", "bollinger_lower"),
    ("stock_valuations", "atr_14"),
    ("stock_valuations", "support_level"),
    ("stock_valuations", "resistance_level"),
    # models.py — StockValuation (price targets)
    ("stock_valuations", "price_target_mean"),
    ("stock_valuations", "price_target_high"),
    ("stock_valuations", "price_target_low"),
    ("stock_valuations", "target_price"),
    ("stock_valuations", "stop_loss_price"),
    # models.py — StockStrategyAlignment
    ("stock_strategy_alignments", "current_price"),
    # models.py — ValuationHistory
    ("valuation_history", "intrinsic_value"),
    ("valuation_history", "current_price"),
    # strategy_models.py — StrategySignal
    ("strategy_signals", "suggested_entry_price"),
    ("strategy_signals", "suggested_stop_loss"),
    ("strategy_signals", "suggested_take_profit"),
]

_NUMERIC_16_2: list[tuple[str, str]] = [
    # strategy_models.py — InvestmentStrategy
    ("investment_strategies", "minimum_capital"),
    # strategy_models.py — StrategyBacktest
    ("strategy_backtests", "initial_capital"),
    ("strategy_backtests", "final_value"),
    # strategy_models.py — UserStrategyPreference
    ("user_strategy_preferences", "available_capital"),
    # models.py — StockStrategyAlignment
    ("stock_strategy_alignments", "market_cap"),
]

_NUMERIC_18_2: list[tuple[str, str]] = [
    # models.py — StockData (market cap can be huge)
    ("stock_data", "market_cap"),
]


def upgrade() -> None:
    # ── JSON → JSONB ─────────────────────────────────────────────
    for table, column in _JSON_COLUMNS:
        op.execute(
            f'ALTER TABLE "{table}" '
            f'ALTER COLUMN "{column}" '
            f"TYPE jsonb USING \"{column}\"::jsonb"
        )

    # ── Float → Numeric(14, 4) ───────────────────────────────────
    for table, column in _NUMERIC_14_4:
        op.alter_column(
            table,
            column,
            type_=sa.Numeric(14, 4),
            existing_type=sa.Float(),
            postgresql_using=f'"{column}"::numeric(14,4)',
        )

    # ── Float → Numeric(16, 2) ───────────────────────────────────
    for table, column in _NUMERIC_16_2:
        op.alter_column(
            table,
            column,
            type_=sa.Numeric(16, 2),
            existing_type=sa.Float(),
            postgresql_using=f'"{column}"::numeric(16,2)',
        )

    # ── Float → Numeric(18, 2) ───────────────────────────────────
    for table, column in _NUMERIC_18_2:
        op.alter_column(
            table,
            column,
            type_=sa.Numeric(18, 2),
            existing_type=sa.Float(),
            postgresql_using=f'"{column}"::numeric(18,2)',
        )


def downgrade() -> None:
    # ── Numeric → Float (reverse) ────────────────────────────────
    for table, column in _NUMERIC_14_4 + _NUMERIC_16_2 + _NUMERIC_18_2:
        op.alter_column(
            table,
            column,
            type_=sa.Float(),
            existing_type=sa.Numeric(),
            postgresql_using=f'"{column}"::double precision',
        )

    # ── JSONB → JSON ─────────────────────────────────────────────
    for table, column in _JSON_COLUMNS:
        op.execute(
            f'ALTER TABLE "{table}" '
            f'ALTER COLUMN "{column}" '
            f"TYPE json USING \"{column}\"::json"
        )
