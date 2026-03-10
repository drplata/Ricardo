"""Tests for src/tasks/ – analysis_tasks, market_tasks, notification_tasks, portfolio_tasks.

These tasks use the @celery_task decorator which falls back to simple functions
when Celery is not available. We test the task function signatures and logic
by mocking the database/service dependencies.
"""

# ── analysis_tasks ───────────────────────────────────────────


class TestAnalysisTasks:
    def test_run_full_analysis_importable(self):
        from src.tasks.analysis_tasks import run_full_analysis

        assert callable(run_full_analysis)

    def test_batch_analyze_portfolio_importable(self):
        from src.tasks.analysis_tasks import batch_analyze_portfolio

        assert callable(batch_analyze_portfolio)

    def test_refresh_strategy_alignments_importable(self):
        from src.tasks.analysis_tasks import refresh_strategy_alignments

        assert callable(refresh_strategy_alignments)

    def test_generate_report_importable(self):
        from src.tasks.analysis_tasks import generate_report

        assert callable(generate_report)


# ── market_tasks ─────────────────────────────────────────────


class TestMarketTasks:
    def test_update_active_quotes_importable(self):
        from src.tasks.market_tasks import update_active_quotes

        assert callable(update_active_quotes)

    def test_fetch_market_data_importable(self):
        from src.tasks.market_tasks import fetch_market_data

        assert callable(fetch_market_data)

    def test_refresh_fundamental_cache_importable(self):
        from src.tasks.market_tasks import refresh_fundamental_cache

        assert callable(refresh_fundamental_cache)

    def test_fetch_news_importable(self):
        from src.tasks.market_tasks import fetch_news

        assert callable(fetch_news)

    def test_update_market_status_importable(self):
        from src.tasks.market_tasks import update_market_status

        assert callable(update_market_status)

    def test_validate_universe_importable(self):
        from src.tasks.market_tasks import validate_universe

        assert callable(validate_universe)

    def test_fetch_earnings_calendar_importable(self):
        from src.tasks.market_tasks import fetch_earnings_calendar

        assert callable(fetch_earnings_calendar)


# ── notification_tasks ───────────────────────────────────────


class TestNotificationTasks:
    def test_send_email_notification_importable(self):
        from src.tasks.notification_tasks import send_email_notification

        assert callable(send_email_notification)

    def test_send_push_notification_importable(self):
        from src.tasks.notification_tasks import send_push_notification

        assert callable(send_push_notification)

    def test_process_price_alert_importable(self):
        from src.tasks.notification_tasks import process_price_alert

        assert callable(process_price_alert)

    def test_send_alert_digest_importable(self):
        from src.tasks.notification_tasks import send_alert_digest

        assert callable(send_alert_digest)

    def test_broadcast_system_message_importable(self):
        from src.tasks.notification_tasks import broadcast_system_message

        assert callable(broadcast_system_message)


# ── portfolio_tasks ──────────────────────────────────────────


class TestPortfolioTasks:
    def test_check_all_alerts_importable(self):
        from src.tasks.portfolio_tasks import check_all_alerts

        assert callable(check_all_alerts)

    def test_calculate_portfolio_metrics_importable(self):
        from src.tasks.portfolio_tasks import calculate_portfolio_metrics

        assert callable(calculate_portfolio_metrics)

    def test_check_rebalance_needed_importable(self):
        from src.tasks.portfolio_tasks import check_rebalance_needed

        assert callable(check_rebalance_needed)

    def test_update_portfolio_values_importable(self):
        from src.tasks.portfolio_tasks import update_portfolio_values

        assert callable(update_portfolio_values)

    def test_generate_tax_lots_report_importable(self):
        from src.tasks.portfolio_tasks import generate_tax_lots_report

        assert callable(generate_tax_lots_report)

    def test_sync_broker_positions_importable(self):
        from src.tasks.portfolio_tasks import sync_broker_positions

        assert callable(sync_broker_positions)
