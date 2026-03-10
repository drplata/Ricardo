"""
Portfolio Tasks

Background tasks for portfolio monitoring and management.
"""

import logging
from datetime import UTC, datetime, timedelta

from src.core.celery_app import celery_task, task_tracker

logger = logging.getLogger(__name__)


@celery_task(name="src.tasks.portfolio_tasks.check_all_alerts", bind=True)
def check_all_alerts(self) -> dict:
    """
    Check all active portfolio alerts across all users.

    Scheduled to run every 5 minutes.
    """
    _task_id = self.request.id

    logger.info("Checking all portfolio alerts")

    try:
        # In production, would iterate through all active alerts
        # and evaluate conditions

        alerts_checked = 0
        alerts_triggered = 0

        return {
            "alerts_checked": alerts_checked,
            "alerts_triggered": alerts_triggered,
            "checked_at": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"Portfolio alert check failed: {e}")
        raise


@celery_task(name="src.tasks.portfolio_tasks.calculate_portfolio_metrics", bind=True)
def calculate_portfolio_metrics(
    self,
    user_id: str,
    portfolio_id: str,
) -> dict:
    """
    Calculate comprehensive portfolio metrics.

    Includes: returns, risk metrics, sector exposure, etc.
    """
    task_id = self.request.id
    task_tracker.update_status(task_id, "STARTED")

    logger.info(f"Calculating metrics for portfolio {portfolio_id}")

    try:
        from src.database.connection import SessionLocal

        db = SessionLocal()
        try:
            # Calculate various metrics
            metrics = {
                "portfolio_id": portfolio_id,
                "total_value": 0.0,
                "total_cost": 0.0,
                "total_return": 0.0,
                "total_return_pct": 0.0,
                "day_change": 0.0,
                "day_change_pct": 0.0,
                "risk_metrics": {
                    "volatility": 0.0,
                    "sharpe_ratio": 0.0,
                    "beta": 0.0,
                    "var_95": 0.0,
                },
                "sector_exposure": {},
                "top_holdings": [],
                "calculated_at": datetime.now(UTC).isoformat(),
            }

            task_tracker.update_status(task_id, "SUCCESS", result=metrics)
            return metrics

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Portfolio metrics calculation failed: {e}")
        task_tracker.update_status(task_id, "FAILURE", error=str(e))
        raise


@celery_task(name="src.tasks.portfolio_tasks.check_rebalance_needed", bind=True)
def check_rebalance_needed(
    self,
    user_id: str,
    portfolio_id: str,
    drift_threshold: float = 0.05,
) -> dict:
    """
    Check if portfolio needs rebalancing.

    Compares current weights to target weights and determines if
    drift exceeds threshold.
    """
    logger.info(f"Checking rebalance for portfolio {portfolio_id}")

    try:
        from src.database.connection import SessionLocal

        db = SessionLocal()
        try:
            from src.agents.rebalancing_agent import RebalancingAgent

            agent = RebalancingAgent(db)
            plan = agent.evaluate(
                portfolio_id=int(portfolio_id),
                user_id=int(user_id),
                trigger_type="scheduled",
            )

            result = {
                "portfolio_id": portfolio_id,
                "needs_rebalance": plan.needs_rebalance,
                "max_drift": plan.max_drift,
                "positions_to_adjust": len(plan.actions),
                "total_trade_value": plan.total_trade_value,
                "checked_at": datetime.now(UTC).isoformat(),
            }

            # If full_auto mode and rebalance needed, execute
            if plan.needs_rebalance and plan.actions:
                first_mode = plan.actions[0].get("mode_used", "manual")
                if first_mode == "full_auto":
                    import asyncio

                    loop = asyncio.new_event_loop()
                    try:
                        exec_result = loop.run_until_complete(
                            agent.execute(plan, portfolio_id=int(portfolio_id))
                        )
                        result["execution"] = exec_result
                    finally:
                        loop.close()
                else:
                    # Save planned actions for user review
                    import asyncio

                    loop = asyncio.new_event_loop()
                    try:
                        exec_result = loop.run_until_complete(
                            agent.execute(plan, portfolio_id=int(portfolio_id))
                        )
                        result["saved_actions"] = exec_result
                    finally:
                        loop.close()

            return result

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Rebalance check failed for {portfolio_id}: {e}")
        raise


# ── C4: Frequency-Dispatched Rebalance Check ────────────────────────────────


FREQUENCY_INTERVALS = {
    "daily": timedelta(days=1),
    "weekly": timedelta(weeks=1),
    "biweekly": timedelta(weeks=2),
    "monthly": timedelta(days=30),
    "quarterly": timedelta(days=90),
}


@celery_task(name="src.tasks.portfolio_tasks.check_rebalancing_all", bind=True)
def check_rebalancing_all(self) -> dict:
    """
    Scheduled task: iterate all active RebalancePreferences and dispatch
    individual rebalance checks for portfolios whose frequency interval
    has elapsed since last_rebalance_at.
    """
    logger.info("Running scheduled rebalancing check for all portfolios")

    try:
        from src.database.connection import SessionLocal

        db = SessionLocal()
        try:
            from src.database.broker_models import RebalancePreferences

            all_prefs = (
                db.query(RebalancePreferences)
                .filter(RebalancePreferences.is_active.is_(True))
                .all()
            )

            dispatched = 0
            skipped = 0
            now = datetime.now(UTC)

            for pref in all_prefs:
                freq_val = (
                    pref.frequency.value if hasattr(pref.frequency, "value") else pref.frequency
                )
                interval = FREQUENCY_INTERVALS.get(freq_val, timedelta(weeks=1))

                last = pref.last_rebalance_at
                if last and (now - last) < interval:
                    skipped += 1
                    continue

                # Dispatch individual check
                check_rebalance_needed.delay(
                    user_id=str(pref.user_id),
                    portfolio_id=str(pref.portfolio_id),
                    drift_threshold=float(pref.drift_threshold or 0.05),
                )
                dispatched += 1

            result = {
                "total_preferences": len(all_prefs),
                "dispatched": dispatched,
                "skipped": skipped,
                "checked_at": now.isoformat(),
            }
            logger.info(f"Rebalancing dispatch: {result}")
            return result

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Scheduled rebalancing check failed: {e}")
        raise


# ── C5: Event-Driven Rebalance Trigger ──────────────────────────────────────


@celery_task(name="src.tasks.portfolio_tasks.trigger_rebalance_event", bind=True)
def trigger_rebalance_event(
    self,
    event_type: str,
    event_data: dict,
) -> dict:
    """
    Trigger rebalance evaluation for portfolios affected by an external event.

    Called by NewsSignalService, earnings pipeline, or sentiment monitors.

    Args:
        event_type: One of 'news_signals', 'earnings', 'sentiment'
        event_data: Must contain 'symbols' (list of affected tickers)
    """
    symbols = event_data.get("symbols", [])
    logger.info(f"Event trigger '{event_type}' for symbols: {symbols}")

    if not symbols:
        return {"affected_portfolios": 0, "plans_generated": 0}

    try:
        import asyncio

        from src.database.connection import SessionLocal

        db = SessionLocal()
        try:
            from src.database.broker_models import RebalancePreferences, SyncedPosition

            # Find portfolios holding any of the affected symbols
            affected_portfolio_ids = (
                db.query(SyncedPosition.portfolio_id)
                .filter(
                    SyncedPosition.symbol.in_(symbols),
                    SyncedPosition.is_tracked.is_(True),
                )
                .distinct()
                .all()
            )
            portfolio_ids = [row[0] for row in affected_portfolio_ids]

            # Batch-query all active rebalance prefs upfront (avoids N+1)
            all_prefs = (
                db.query(RebalancePreferences)
                .filter(
                    RebalancePreferences.portfolio_id.in_(portfolio_ids),
                    RebalancePreferences.is_active.is_(True),
                )
                .all()
            )
            prefs_by_pid = {p.portfolio_id: p for p in all_prefs}

            plans_generated = 0
            for pid in portfolio_ids:
                pref = prefs_by_pid.get(pid)
                if not pref:
                    continue

                from src.agents.rebalancing_agent import RebalancingAgent

                agent = RebalancingAgent(db)

                loop = asyncio.new_event_loop()
                try:
                    plan = loop.run_until_complete(
                        agent.check_event_triggers(
                            portfolio_id=pid,
                            user_id=pref.user_id,
                            event_type=event_type,
                            event_data=event_data,
                        )
                    )
                    if plan and plan.needs_rebalance:
                        # Execute or save based on mode
                        exec_result = loop.run_until_complete(agent.execute(plan, portfolio_id=pid))
                        plans_generated += 1
                        logger.info(f"Event rebalance for portfolio {pid}: {exec_result}")
                finally:
                    loop.close()

            return {
                "event_type": event_type,
                "symbols": symbols,
                "affected_portfolios": len(portfolio_ids),
                "plans_generated": plans_generated,
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Event-driven rebalance failed: {e}")
        raise


@celery_task(name="src.tasks.portfolio_tasks.update_portfolio_values", bind=True)
def update_portfolio_values(
    self,
    portfolio_ids: list[str] | None = None,
) -> dict:
    """
    Update portfolio values with latest market prices.

    If portfolio_ids is None, updates all portfolios.
    """
    logger.info(f"Updating portfolio values: {len(portfolio_ids) if portfolio_ids else 'all'}")

    try:
        from src.services.websocket_service import get_websocket_service

        _ws_service = get_websocket_service()

        # In production, would:
        # 1. Fetch all portfolio positions
        # 2. Get latest prices for all symbols
        # 3. Calculate new values
        # 4. Update database
        # 5. Send WebSocket updates

        portfolios_updated = 0

        return {
            "portfolios_updated": portfolios_updated,
            "updated_at": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"Portfolio value update failed: {e}")
        raise


@celery_task(name="src.tasks.portfolio_tasks.generate_tax_lots_report", bind=True)
def generate_tax_lots_report(
    self,
    user_id: str,
    portfolio_id: str,
    tax_year: int,
) -> dict:
    """
    Generate a tax lots report for a portfolio.

    Calculates realized gains/losses for the tax year.
    """
    task_id = self.request.id
    task_tracker.update_status(task_id, "STARTED")

    logger.info(f"Generating tax lots report for portfolio {portfolio_id}, year {tax_year}")

    try:
        # In production, would:
        # 1. Get all trades for the year
        # 2. Match buys with sells (FIFO, LIFO, specific ID)
        # 3. Calculate short-term vs long-term gains
        # 4. Generate summary

        report = {
            "portfolio_id": portfolio_id,
            "tax_year": tax_year,
            "short_term_gains": 0.0,
            "short_term_losses": 0.0,
            "long_term_gains": 0.0,
            "long_term_losses": 0.0,
            "net_gain_loss": 0.0,
            "wash_sales_disallowed": 0.0,
            "transactions": [],
            "generated_at": datetime.now(UTC).isoformat(),
        }

        task_tracker.update_status(task_id, "SUCCESS", result=report)
        return report

    except Exception as e:
        logger.error(f"Tax lots report failed: {e}")
        task_tracker.update_status(task_id, "FAILURE", error=str(e))
        raise


@celery_task(name="src.tasks.portfolio_tasks.sync_broker_positions", bind=True, max_retries=3)
def sync_broker_positions(
    self,
    user_id: str,
    connection_id: str | None = None,
) -> dict:
    """
    Sync portfolio positions with connected broker.

    Fetches current positions from broker (SnapTrade) and updates
    synced_positions table.
    """
    _task_id = self.request.id

    logger.info(f"Syncing broker positions for user {user_id}, connection {connection_id}")

    try:
        import asyncio

        from src.database.connection import SessionLocal

        db = SessionLocal()
        try:
            from src.database.broker_models import BrokerConnection
            from src.services.portfolio_sync_service import PortfolioSyncService

            svc = PortfolioSyncService(db)

            if connection_id:
                # Sync specific connection
                loop = asyncio.new_event_loop()
                try:
                    result = loop.run_until_complete(
                        svc.sync(user_id=int(user_id), connection_id=int(connection_id))
                    )
                finally:
                    loop.close()
                return result
            else:
                # Sync all active connections for the user
                conns = (
                    db.query(BrokerConnection)
                    .filter(
                        BrokerConnection.user_id == int(user_id),
                        BrokerConnection.is_active.is_(True),
                    )
                    .all()
                )
                total_synced = 0
                total_added = 0
                total_removed = 0
                for conn in conns:
                    loop = asyncio.new_event_loop()
                    try:
                        r = loop.run_until_complete(
                            svc.sync(user_id=int(user_id), connection_id=conn.id)
                        )
                    finally:
                        loop.close()
                    total_synced += r.get("positions_synced", 0)
                    total_added += r.get("positions_added", 0)
                    total_removed += r.get("positions_removed", 0)

                return {
                    "connections_synced": len(conns),
                    "positions_synced": total_synced,
                    "positions_added": total_added,
                    "positions_removed": total_removed,
                    "synced_at": datetime.now(UTC).isoformat(),
                }
        finally:
            db.close()

    except Exception as e:
        logger.error(f"Broker sync failed for user {user_id}: {e}")
        raise self.retry(exc=e, countdown=30)
