"""
Alert Service

Business logic for user price/news/indicator alerts:
- CRUD on UserAlert records
- Evaluating price conditions against live market data
- Evaluating technical indicator conditions (RSI, MACD, SMA, Bollinger)
- Firing alerts and writing AlertTriggerLog entries
- Delivering notifications (in-app and/or email) via a CircuitBreaker-guarded
  call so that an email provider outage cannot cascade to the evaluation loop.
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from src.database.alert_models import (
    AlertDelivery,
    AlertStatus,
    AlertTriggerLog,
    AlertType,
    UserAlert,
    utc_now,
)
from src.database.models import User
from src.utils.resilience import CircuitBreaker

logger = logging.getLogger(__name__)

# CircuitBreaker for external email delivery provider
_email_circuit = CircuitBreaker(name="email_delivery", failure_threshold=3, reset_timeout=60)

# Technical indicator alert types
INDICATOR_ALERT_TYPES: frozenset[str] = frozenset(
    {
        AlertType.RSI_ABOVE,
        AlertType.RSI_BELOW,
        AlertType.MACD_CROSSOVER,
        AlertType.SMA_CROSS_ABOVE,
        AlertType.SMA_CROSS_BELOW,
        AlertType.BOLLINGER_UPPER,
        AlertType.BOLLINGER_LOWER,
    }
)


# =============================================================================
# REQUEST DATACLASSES
# =============================================================================


@dataclass
class IndicatorParamsData:
    """Parameters for technical indicator alert evaluation."""

    period: int = 14
    sma_short: int = 20
    sma_long: int = 50
    bb_window: int = 20
    bb_std: float = 2.0


@dataclass
class AlertCreateRequest:
    """Validated payload for creating a new alert."""

    ticker: str
    alert_type: AlertType
    threshold: float | None = None
    keyword: str | None = None
    delivery: AlertDelivery = AlertDelivery.IN_APP
    note: str | None = None
    expires_at: datetime | None = None
    indicator_params: IndicatorParamsData | None = None


@dataclass
class AlertUpdateRequest:
    """Validated payload for patching an existing alert."""

    status: AlertStatus | None = None
    threshold: float | None = None
    delivery: AlertDelivery | None = None
    note: str | None = None
    expires_at: datetime | None = None


# =============================================================================
# INDICATOR EVALUATOR
# =============================================================================


def _last_valid(series: pd.Series, offset: int = 0) -> float | None:
    """
    Return the last non-NaN value from *series*, optionally shifted by *offset*.

    Parameters
    ----------
    series : pd.Series
        The pandas Series to extract from.
    offset : int
        0 = last value, 1 = second-to-last, etc.

    Returns
    -------
    float or None
        The extracted value, or None if the series is too short or all NaN.
    """
    if series is None or len(series) == 0:
        return None
    idx = len(series) - 1 - offset
    if idx < 0:
        return None
    val = series.iloc[idx]
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return None
    return float(val)


class IndicatorEvaluator:
    """
    Evaluates technical indicator conditions against price history.

    Uses functions from ``src.tools.technical_indicators`` for computation.
    """

    @staticmethod
    def evaluate(
        alert_type: str,
        close_prices: pd.Series,
        threshold: float | None,
        params: IndicatorParamsData,
    ) -> tuple[bool, float | None]:
        """
        Evaluate a single indicator alert condition.

        Parameters
        ----------
        alert_type : str
            One of the INDICATOR_ALERT_TYPES enum values.
        close_prices : pd.Series
            Historical close prices (oldest first).
        threshold : float or None
            User-defined threshold (e.g., RSI level of 70).
        params : IndicatorParamsData
            Indicator computation parameters.

        Returns
        -------
        tuple[bool, float | None]
            (condition_met, current_indicator_value)
        """
        from src.tools.technical_indicators import (
            calculate_bollinger_bands,
            calculate_macd,
            calculate_moving_average,
            calculate_relative_strength_index,
        )

        if close_prices is None or len(close_prices) < 5:
            return False, None

        # ── RSI ──────────────────────────────────────────────────────────
        if alert_type in (AlertType.RSI_ABOVE, AlertType.RSI_BELOW):
            rsi = calculate_relative_strength_index(close_prices, period=params.period)
            current_rsi = _last_valid(rsi)
            if current_rsi is None or threshold is None:
                return False, current_rsi
            if alert_type == AlertType.RSI_ABOVE:
                return current_rsi >= threshold, current_rsi
            return current_rsi <= threshold, current_rsi

        # ── MACD crossover ───────────────────────────────────────────────
        if alert_type == AlertType.MACD_CROSSOVER:
            macd_df = calculate_macd(close_prices)
            macd_curr = _last_valid(macd_df["macd"], offset=0)
            sig_curr = _last_valid(macd_df["signal_line"], offset=0)
            macd_prev = _last_valid(macd_df["macd"], offset=1)
            sig_prev = _last_valid(macd_df["signal_line"], offset=1)

            if any(v is None for v in (macd_curr, sig_curr, macd_prev, sig_prev)):
                return False, macd_curr

            # Bullish crossover: MACD crosses above signal line
            crossed = macd_prev <= sig_prev and macd_curr > sig_curr
            return crossed, macd_curr

        # ── SMA crossover ────────────────────────────────────────────────
        if alert_type in (AlertType.SMA_CROSS_ABOVE, AlertType.SMA_CROSS_BELOW):
            sma_short = calculate_moving_average(close_prices, window=params.sma_short)
            sma_long = calculate_moving_average(close_prices, window=params.sma_long)

            short_curr = _last_valid(sma_short, offset=0)
            long_curr = _last_valid(sma_long, offset=0)
            short_prev = _last_valid(sma_short, offset=1)
            long_prev = _last_valid(sma_long, offset=1)

            if any(v is None for v in (short_curr, long_curr, short_prev, long_prev)):
                return False, short_curr

            if alert_type == AlertType.SMA_CROSS_ABOVE:
                # Short SMA crosses above long SMA (golden cross)
                crossed = short_prev <= long_prev and short_curr > long_curr
            else:
                # Short SMA crosses below long SMA (death cross)
                crossed = short_prev >= long_prev and short_curr < long_curr

            return crossed, short_curr

        # ── Bollinger Bands ──────────────────────────────────────────────
        if alert_type in (AlertType.BOLLINGER_UPPER, AlertType.BOLLINGER_LOWER):
            bb = calculate_bollinger_bands(
                close_prices,
                window=params.bb_window,
                num_std_dev=params.bb_std,
            )
            last_close = _last_valid(close_prices)
            if last_close is None:
                return False, None

            if alert_type == AlertType.BOLLINGER_UPPER:
                upper = _last_valid(bb["upper_band"])
                if upper is None:
                    return False, last_close
                return last_close >= upper, last_close
            else:
                lower = _last_valid(bb["lower_band"])
                if lower is None:
                    return False, last_close
                return last_close <= lower, last_close

        return False, None


# =============================================================================
# ALERT SERVICE
# =============================================================================


class AlertService:
    """
    Stateless service — all state lives in the database.

    Instantiated once as a module-level singleton (``alert_service``).
    """

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def create_alert(self, db: Session, user: User, req: AlertCreateRequest) -> UserAlert:
        """Persist a new alert for *user* and return the ORM instance."""
        # For indicator alerts, serialize params into the keyword column
        keyword = req.keyword
        if req.indicator_params is not None and req.alert_type in INDICATOR_ALERT_TYPES:
            keyword = json.dumps(
                {
                    "period": req.indicator_params.period,
                    "sma_short": req.indicator_params.sma_short,
                    "sma_long": req.indicator_params.sma_long,
                    "bb_window": req.indicator_params.bb_window,
                    "bb_std": req.indicator_params.bb_std,
                }
            )

        alert = UserAlert(
            user_id=user.id,
            ticker=req.ticker,
            alert_type=req.alert_type,
            threshold=req.threshold,
            keyword=keyword,
            delivery=req.delivery,
            note=req.note,
            expires_at=req.expires_at,
            status=AlertStatus.ACTIVE,
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)
        logger.info("Created alert id=%s for user=%s ticker=%s", alert.id, user.id, req.ticker)
        return alert

    def get_alerts(
        self,
        db: Session,
        user_id: int,
        status: AlertStatus | None,
        skip: int,
        limit: int,
    ) -> list[UserAlert]:
        """Return a page of alerts owned by *user_id*, optionally filtered by *status*."""
        query = db.query(UserAlert).filter(UserAlert.user_id == user_id)
        if status is not None:
            query = query.filter(UserAlert.status == status)
        return query.order_by(UserAlert.created_at.desc()).offset(skip).limit(limit).all()

    def count_alerts(
        self,
        db: Session,
        user_id: int,
        status: AlertStatus | None,
    ) -> int:
        """Return total count matching the same filters as *get_alerts*."""
        query = db.query(UserAlert).filter(UserAlert.user_id == user_id)
        if status is not None:
            query = query.filter(UserAlert.status == status)
        return query.count()

    def get_alert_by_id(self, db: Session, alert_id: int, user_id: int) -> UserAlert | None:
        """Fetch a single alert, returning ``None`` if not found or not owned by *user_id*."""
        return (
            db.query(UserAlert)
            .filter(UserAlert.id == alert_id, UserAlert.user_id == user_id)
            .first()
        )

    def update_alert(
        self,
        db: Session,
        alert_id: int,
        user_id: int,
        req: AlertUpdateRequest,
    ) -> UserAlert:
        """Apply non-None fields from *req* to the alert and persist."""
        alert = self.get_alert_by_id(db, alert_id, user_id)
        if alert is None:
            raise ValueError(f"Alert {alert_id} not found for user {user_id}")

        if req.status is not None:
            alert.status = req.status
        if req.threshold is not None:
            alert.threshold = req.threshold
        if req.delivery is not None:
            alert.delivery = req.delivery
        if req.note is not None:
            alert.note = req.note
        if req.expires_at is not None:
            alert.expires_at = req.expires_at

        alert.updated_at = utc_now()
        db.commit()
        db.refresh(alert)
        logger.info("Updated alert id=%s for user=%s", alert_id, user_id)
        return alert

    def delete_alert(self, db: Session, alert_id: int, user_id: int) -> None:
        """Hard-delete an alert.  Raises ``ValueError`` if not found / not owned."""
        alert = self.get_alert_by_id(db, alert_id, user_id)
        if alert is None:
            raise ValueError(f"Alert {alert_id} not found for user {user_id}")
        db.delete(alert)
        db.commit()
        logger.info("Deleted alert id=%s for user=%s", alert_id, user_id)

    def acknowledge_alert(self, db: Session, alert_id: int, user_id: int) -> UserAlert:
        """
        Acknowledge a triggered alert — re-arms it so it can fire again.

        Transitions: TRIGGERED → ACTIVE.  If the alert is not in TRIGGERED
        state the call is a no-op (returns the alert unchanged).
        """
        alert = self.get_alert_by_id(db, alert_id, user_id)
        if alert is None:
            raise ValueError(f"Alert {alert_id} not found for user {user_id}")

        if alert.status == AlertStatus.TRIGGERED:
            alert.status = AlertStatus.ACTIVE
            alert.updated_at = utc_now()
            db.commit()
            db.refresh(alert)
            logger.info("Alert acknowledged (re-armed) id=%s user=%s", alert_id, user_id)
        return alert

    def dismiss_alert(self, db: Session, alert_id: int, user_id: int) -> UserAlert:
        """
        Dismiss an alert — pauses it so it no longer evaluates.

        Transitions: any status → PAUSED.
        """
        alert = self.get_alert_by_id(db, alert_id, user_id)
        if alert is None:
            raise ValueError(f"Alert {alert_id} not found for user {user_id}")

        alert.status = AlertStatus.PAUSED
        alert.updated_at = utc_now()
        db.commit()
        db.refresh(alert)
        logger.info("Alert dismissed (paused) id=%s user=%s", alert_id, user_id)
        return alert

    # ------------------------------------------------------------------
    # EVALUATION — Price Alerts
    # ------------------------------------------------------------------

    def evaluate_price_alerts(
        self,
        db: Session,
        ticker: str,
        current_price: float,
    ) -> list[AlertTriggerLog]:
        """
        Evaluate all ACTIVE price/volume alerts for *ticker* against *current_price*.

        Fires matching alerts, writes trigger logs, and transitions alert status
        to TRIGGERED.  Returns the list of logs created in this evaluation run.
        """
        now = utc_now()
        candidates = (
            db.query(UserAlert)
            .filter(
                UserAlert.ticker == ticker,
                UserAlert.status == AlertStatus.ACTIVE,
                UserAlert.alert_type.in_(
                    [AlertType.PRICE_ABOVE, AlertType.PRICE_BELOW, AlertType.PCT_CHANGE]
                ),
            )
            .all()
        )

        fired: list[AlertTriggerLog] = []
        for alert in candidates:
            # Expire stale alerts before evaluation
            if alert.expires_at and alert.expires_at < now:
                alert.status = AlertStatus.EXPIRED
                alert.updated_at = now
                db.commit()
                continue

            if self._condition_met(alert, current_price):
                meta: dict[str, Any] = {
                    "evaluated_at": now.isoformat(),
                    "current_price": current_price,
                }
                log = self._fire_alert(db, alert, current_price, meta)
                fired.append(log)

        return fired

    def _condition_met(self, alert: UserAlert, current_price: float) -> bool:
        """Return True when *current_price* satisfies the alert condition."""
        if alert.threshold is None:
            return False

        threshold = float(alert.threshold)
        if alert.alert_type == AlertType.PRICE_ABOVE:
            return current_price >= threshold
        if alert.alert_type == AlertType.PRICE_BELOW:
            return current_price <= threshold
        if alert.alert_type == AlertType.PCT_CHANGE:
            # threshold treated as minimum absolute % change from trigger baseline
            return abs(current_price - threshold) / max(threshold, 1e-9) * 100 >= threshold
        return False

    # ------------------------------------------------------------------
    # EVALUATION — Indicator Alerts
    # ------------------------------------------------------------------

    def _parse_indicator_params(self, alert: UserAlert) -> IndicatorParamsData:
        """
        Extract indicator parameters from the alert's keyword column (JSON).

        Falls back to defaults if the column is empty or unparseable.
        """
        if alert.keyword:
            try:
                raw = json.loads(alert.keyword)
                return IndicatorParamsData(
                    period=raw.get("period", 14),
                    sma_short=raw.get("sma_short", 20),
                    sma_long=raw.get("sma_long", 50),
                    bb_window=raw.get("bb_window", 20),
                    bb_std=raw.get("bb_std", 2.0),
                )
            except (json.JSONDecodeError, TypeError):
                logger.warning(
                    "Invalid indicator params JSON for alert id=%s, using defaults", alert.id
                )
        return IndicatorParamsData()

    def evaluate_indicator_alerts(
        self,
        db: Session,
        ticker: str,
        close_prices: pd.Series,
    ) -> list[AlertTriggerLog]:
        """
        Evaluate all ACTIVE indicator-based alerts for *ticker*.

        Fetches the necessary price data via `close_prices` (passed in by
        the caller, typically a background task), then delegates computation
        to ``IndicatorEvaluator``.

        Parameters
        ----------
        db : Session
            SQLAlchemy session.
        ticker : str
            Stock ticker symbol.
        close_prices : pd.Series
            Historical close prices (oldest first), at least 50+ bars
            for accurate indicator calculation.

        Returns
        -------
        list[AlertTriggerLog]
            Trigger logs created during this evaluation run.
        """
        now = utc_now()
        candidates = (
            db.query(UserAlert)
            .filter(
                UserAlert.ticker == ticker,
                UserAlert.status == AlertStatus.ACTIVE,
                UserAlert.alert_type.in_(list(INDICATOR_ALERT_TYPES)),
            )
            .all()
        )

        fired: list[AlertTriggerLog] = []
        for alert in candidates:
            # Expire stale alerts
            if alert.expires_at and alert.expires_at < now:
                alert.status = AlertStatus.EXPIRED
                alert.updated_at = now
                db.commit()
                continue

            params = self._parse_indicator_params(alert)
            threshold = float(alert.threshold) if alert.threshold is not None else None

            condition_met, indicator_value = IndicatorEvaluator.evaluate(
                alert_type=alert.alert_type,
                close_prices=close_prices,
                threshold=threshold,
                params=params,
            )

            if condition_met and indicator_value is not None:
                meta: dict[str, Any] = {
                    "evaluated_at": now.isoformat(),
                    "indicator_type": alert.alert_type,
                    "indicator_value": indicator_value,
                    "threshold": threshold,
                    "params": {
                        "period": params.period,
                        "sma_short": params.sma_short,
                        "sma_long": params.sma_long,
                        "bb_window": params.bb_window,
                        "bb_std": params.bb_std,
                    },
                }
                log = self._fire_alert(db, alert, indicator_value, meta)
                fired.append(log)

        return fired

    # ------------------------------------------------------------------
    # FIRE + DELIVER
    # ------------------------------------------------------------------

    def _fire_alert(
        self,
        db: Session,
        alert: UserAlert,
        trigger_value: float,
        meta: dict[str, Any],
    ) -> AlertTriggerLog:
        """
        Write an AlertTriggerLog, transition alert to TRIGGERED, then attempt delivery.

        This is the single point of truth for marking an alert as fired.
        """
        now = utc_now()

        log = AlertTriggerLog(
            alert_id=alert.id,
            user_id=alert.user_id,
            ticker=alert.ticker,
            trigger_value=trigger_value,
            metadata=meta,
            delivered=False,
        )
        db.add(log)

        alert.status = AlertStatus.TRIGGERED
        alert.triggered_at = now
        alert.triggered_value = trigger_value
        alert.updated_at = now

        db.commit()
        db.refresh(log)

        logger.info(
            "Alert id=%s fired for user=%s ticker=%s value=%s",
            alert.id,
            alert.user_id,
            alert.ticker,
            trigger_value,
        )

        self._deliver(db, log, alert)
        return log

    def _deliver(self, db: Session, log: AlertTriggerLog, alert: UserAlert) -> None:
        """
        Attempt notification delivery for *log*.

        In-app delivery is always recorded; email delivery is gated behind
        the email circuit breaker so provider outages don't cascade.
        """
        delivery = alert.delivery

        if delivery in (AlertDelivery.IN_APP, AlertDelivery.BOTH):
            # In-app delivery: mark as delivered immediately (downstream consumers
            # read alert_trigger_logs for in-app notification feeds).
            log.delivered = True
            db.commit()
            logger.debug("In-app delivery recorded for log id=%s", log.id)

        if delivery in (AlertDelivery.EMAIL, AlertDelivery.BOTH):
            can_proceed, reason = _email_circuit.can_execute()
            if not can_proceed:
                logger.warning(
                    "Email circuit open for log id=%s reason=%s — skipping email", log.id, reason
                )
                return
            try:
                self._send_email_notification(log, alert)
                _email_circuit.record_success()
                if not log.delivered:
                    log.delivered = True
                    db.commit()
            except Exception as exc:
                _email_circuit.record_failure(str(exc))
                logger.error(
                    "Email delivery failed for log id=%s: %s",
                    log.id,
                    exc,
                    exc_info=True,
                )

    def _send_email_notification(self, log: AlertTriggerLog, alert: UserAlert) -> None:
        """
        Placeholder for the real email provider call.

        Replace with an actual SMTP / SES / SendGrid client call.
        The CircuitBreaker in ``_deliver`` guards this method.
        """
        logger.info(
            "Email notification enqueued for alert_id=%s user_id=%s ticker=%s",
            log.alert_id,
            log.user_id,
            log.ticker,
        )


# Module-level singleton
alert_service = AlertService()
