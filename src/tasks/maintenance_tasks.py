"""
Maintenance Tasks

Periodic housekeeping tasks for database cleanup and system health.

Tasks:
- cleanup_idempotency_keys: Purge expired idempotency keys (AUD-005)
- expire_stale_orders: Cancel paper orders stuck in PENDING state
"""

import logging

from src.core.celery_app import celery_task

logger = logging.getLogger(__name__)


@celery_task(name="src.tasks.maintenance_tasks.cleanup_idempotency_keys")
def cleanup_idempotency_keys():
    """Purge expired idempotency keys from the database."""
    from src.api.middleware.idempotency import cleanup_expired_keys

    count = cleanup_expired_keys()
    logger.info("Maintenance: purged %d expired idempotency keys", count)
    return {"purged": count}


@celery_task(name="src.tasks.maintenance_tasks.expire_stale_orders")
def expire_stale_orders():
    """Expire paper trading orders stuck in PENDING beyond the DAY cutoff.

    Uses OrderExpirationService from order_lifecycle module.
    Runs hourly via Celery beat.
    """
    from src.database.connection import SessionLocal
    from src.services.order_lifecycle import OrderExpirationService

    db = SessionLocal()
    try:
        svc = OrderExpirationService()
        expired = svc.expire_stale_orders(db)
        logger.info("Maintenance: expired %d stale paper orders", len(expired))
        return {"expired_count": len(expired), "orders": expired}
    except Exception:
        db.rollback()
        logger.exception("expire_stale_orders failed")
        raise
    finally:
        db.close()
