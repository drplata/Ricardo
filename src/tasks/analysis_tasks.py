"""
Analysis Tasks

Background tasks for running computationally intensive analysis operations.
"""

import logging
from datetime import UTC, datetime

from src.core.celery_app import celery_task, task_tracker

logger = logging.getLogger(__name__)


@celery_task(name="src.tasks.analysis_tasks.run_full_analysis", bind=True, max_retries=3)
def run_full_analysis(
    self,
    user_id: str,
    ticker: str,
    analysis_depth: str = "standard",
    include_sentiment: bool = True,
    include_technicals: bool = True,
) -> dict:
    """
    Run a comprehensive analysis on a stock.

    This is a long-running task that combines fundamental, technical,
    and sentiment analysis.
    """
    task_id = self.request.id
    task_tracker.update_status(task_id, "STARTED")

    logger.info(f"Starting full analysis for {ticker} (user: {user_id})")

    try:
        from src.database.connection import SessionLocal
        from src.services.analysis_service import AnalysisService

        db = SessionLocal()
        try:
            service = AnalysisService(db)

            result = service.run_comprehensive_analysis(
                ticker=ticker,
                depth=analysis_depth,
                include_sentiment=include_sentiment,
                include_technicals=include_technicals,
            )

            task_tracker.update_status(task_id, "SUCCESS", result=result)
            logger.info(f"Completed full analysis for {ticker}")

            return {
                "ticker": ticker,
                "analysis_depth": analysis_depth,
                "completed_at": datetime.now(UTC).isoformat(),
                "result": result,
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Analysis failed for {ticker}: {e}")
        task_tracker.update_status(task_id, "FAILURE", error=str(e))
        raise self.retry(exc=e)


@celery_task(name="src.tasks.analysis_tasks.batch_analyze_portfolio", bind=True)
def batch_analyze_portfolio(
    self,
    user_id: str,
    portfolio_id: str,
    tickers: list[str],
) -> dict:
    """
    Analyze all positions in a portfolio.

    Runs analysis on each ticker and aggregates results.
    """
    task_id = self.request.id
    task_tracker.update_status(task_id, "STARTED")

    logger.info(f"Starting portfolio analysis: {len(tickers)} tickers")

    results = {}
    errors = []

    for ticker in tickers:
        try:
            # Run lightweight analysis for each
            result = run_full_analysis.delay(
                user_id=user_id,
                ticker=ticker,
                analysis_depth="light",
                include_sentiment=False,
            )
            results[ticker] = {
                "status": "queued",
                "task_id": result.task_id if hasattr(result, "task_id") else None,
            }
        except Exception as e:
            errors.append({"ticker": ticker, "error": str(e)})

    task_tracker.update_status(task_id, "SUCCESS")

    return {
        "portfolio_id": portfolio_id,
        "tickers_queued": len(results),
        "errors": errors,
        "completed_at": datetime.now(UTC).isoformat(),
    }


@celery_task(name="src.tasks.analysis_tasks.refresh_strategy_alignments", bind=True)
def refresh_strategy_alignments(self) -> dict:
    """
    Refresh strategy alignment scores for all S&P stocks.

    Scheduled to run weekly.
    """
    task_id = self.request.id
    task_tracker.update_status(task_id, "STARTED")

    logger.info("Starting weekly strategy alignment refresh")

    try:
        from scripts.refresh_alignments import refresh_all_alignments

        result = refresh_all_alignments()

        task_tracker.update_status(task_id, "SUCCESS", result=result)
        logger.info(f"Strategy alignment refresh complete: {result}")

        return result

    except Exception as e:
        logger.error(f"Strategy alignment refresh failed: {e}")
        task_tracker.update_status(task_id, "FAILURE", error=str(e))
        raise


@celery_task(name="src.tasks.analysis_tasks.generate_report", bind=True)
def generate_report(
    self,
    user_id: str,
    report_type: str,
    portfolio_id: str | None = None,
    format: str = "pdf",
) -> dict:
    """
    Generate a report (PDF, Excel, etc.).

    Report types: portfolio_summary, performance, tax_report
    """
    task_id = self.request.id
    task_tracker.update_status(task_id, "STARTED")

    logger.info(f"Generating {report_type} report for user {user_id}")

    try:
        from src.utils.exports import generate_report as gen_report

        _report_data = gen_report(
            user_id=user_id,
            report_type=report_type,
            portfolio_id=portfolio_id,
            output_format=format,
        )

        # In production, would upload to S3 and return URL
        result = {
            "report_type": report_type,
            "format": format,
            "generated_at": datetime.now(UTC).isoformat(),
            "download_url": f"/api/v1/reports/{task_id}/download",
        }

        task_tracker.update_status(task_id, "SUCCESS", result=result)
        return result

    except Exception as e:
        logger.error(f"Report generation failed: {e}")
        task_tracker.update_status(task_id, "FAILURE", error=str(e))
        raise
