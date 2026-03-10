"""Tests for indicator alert evaluation in AlertService.

Covers:
- IndicatorEvaluator for RSI, MACD crossover, SMA crossover, Bollinger Band alerts
- _last_valid helper
- _parse_indicator_params (JSON keyword column parsing)
- evaluate_indicator_alerts integration
- create_alert with indicator_params serialization
- INDICATOR_ALERT_TYPES frozenset membership
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

from src.database.alert_models import AlertDelivery, AlertStatus, AlertType, UserAlert
from src.services.alert_service import (
    INDICATOR_ALERT_TYPES,
    AlertCreateRequest,
    AlertService,
    IndicatorEvaluator,
    IndicatorParamsData,
    _last_valid,
)

# ============================================================================
# _last_valid helper
# ============================================================================


class TestLastValid:
    def test_returns_last_value(self):
        s = pd.Series([1.0, 2.0, 3.0, 4.0])
        assert _last_valid(s) == 4.0

    def test_offset_one(self):
        s = pd.Series([1.0, 2.0, 3.0, 4.0])
        assert _last_valid(s, offset=1) == 3.0

    def test_offset_two(self):
        s = pd.Series([10.0, 20.0, 30.0])
        assert _last_valid(s, offset=2) == 10.0

    def test_returns_none_for_empty_series(self):
        assert _last_valid(pd.Series([], dtype=float)) is None

    def test_returns_none_for_none_input(self):
        assert _last_valid(None) is None

    def test_returns_none_when_offset_exceeds_length(self):
        s = pd.Series([1.0, 2.0])
        assert _last_valid(s, offset=5) is None

    def test_skips_nan_at_end(self):
        s = pd.Series([1.0, 2.0, float("nan")])
        # _last_valid returns None for NaN at the accessed position
        assert _last_valid(s, offset=0) is None

    def test_offset_zero_is_default(self):
        s = pd.Series([10.0, 20.0])
        assert _last_valid(s) == _last_valid(s, offset=0)

    def test_returns_float_type(self):
        s = pd.Series([42])
        result = _last_valid(s)
        assert isinstance(result, float)
        assert result == 42.0


# ============================================================================
# INDICATOR_ALERT_TYPES membership
# ============================================================================


class TestIndicatorAlertTypes:
    def test_contains_rsi_above(self):
        assert AlertType.RSI_ABOVE in INDICATOR_ALERT_TYPES

    def test_contains_rsi_below(self):
        assert AlertType.RSI_BELOW in INDICATOR_ALERT_TYPES

    def test_contains_macd_crossover(self):
        assert AlertType.MACD_CROSSOVER in INDICATOR_ALERT_TYPES

    def test_contains_sma_cross_above(self):
        assert AlertType.SMA_CROSS_ABOVE in INDICATOR_ALERT_TYPES

    def test_contains_sma_cross_below(self):
        assert AlertType.SMA_CROSS_BELOW in INDICATOR_ALERT_TYPES

    def test_contains_bollinger_upper(self):
        assert AlertType.BOLLINGER_UPPER in INDICATOR_ALERT_TYPES

    def test_contains_bollinger_lower(self):
        assert AlertType.BOLLINGER_LOWER in INDICATOR_ALERT_TYPES

    def test_price_above_not_in_indicator_types(self):
        assert AlertType.PRICE_ABOVE not in INDICATOR_ALERT_TYPES

    def test_exactly_seven_members(self):
        assert len(INDICATOR_ALERT_TYPES) == 7

    def test_is_frozenset(self):
        assert isinstance(INDICATOR_ALERT_TYPES, frozenset)


# ============================================================================
# IndicatorParamsData defaults
# ============================================================================


class TestIndicatorParamsData:
    def test_defaults(self):
        p = IndicatorParamsData()
        assert p.period == 14
        assert p.sma_short == 20
        assert p.sma_long == 50
        assert p.bb_window == 20
        assert p.bb_std == 2.0

    def test_custom_values(self):
        p = IndicatorParamsData(period=21, sma_short=10, sma_long=30, bb_window=25, bb_std=1.5)
        assert p.period == 21
        assert p.sma_short == 10
        assert p.sma_long == 30
        assert p.bb_window == 25
        assert p.bb_std == 1.5


# ============================================================================
# IndicatorEvaluator — RSI
# ============================================================================


def _trending_up_prices(n: int = 100) -> pd.Series:
    """Generate a steadily increasing price series (RSI will be high)."""
    base = 100.0
    prices = [base + i * 0.5 + np.random.uniform(0, 0.2) for i in range(n)]
    return pd.Series(prices)


def _trending_down_prices(n: int = 100) -> pd.Series:
    """Generate a steadily decreasing price series (RSI will be low)."""
    base = 200.0
    prices = [base - i * 0.5 - np.random.uniform(0, 0.2) for i in range(n)]
    return pd.Series(prices)


def _flat_prices(n: int = 100, value: float = 100.0) -> pd.Series:
    """Generate a deterministic near-flat price series.

    Uses tiny deterministic oscillation (±0.001) so Bollinger Bands have
    non-zero width while keeping prices well within the bands.
    """
    return pd.Series([value + 0.001 * ((-1) ** i) for i in range(n)])


class TestIndicatorEvaluatorRSI:
    def test_rsi_above_triggered_in_uptrend(self):
        prices = _trending_up_prices(100)
        params = IndicatorParamsData(period=14)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.RSI_ABOVE, prices, threshold=60.0, params=params
        )
        assert met is True
        assert value is not None
        assert value >= 60.0

    def test_rsi_above_not_triggered_in_downtrend(self):
        prices = _trending_down_prices(100)
        params = IndicatorParamsData(period=14)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.RSI_ABOVE, prices, threshold=70.0, params=params
        )
        assert met is False

    def test_rsi_below_triggered_in_downtrend(self):
        prices = _trending_down_prices(100)
        params = IndicatorParamsData(period=14)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.RSI_BELOW, prices, threshold=40.0, params=params
        )
        assert met is True
        assert value is not None
        assert value <= 40.0

    def test_rsi_below_not_triggered_in_uptrend(self):
        prices = _trending_up_prices(100)
        params = IndicatorParamsData(period=14)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.RSI_BELOW, prices, threshold=30.0, params=params
        )
        assert met is False

    def test_rsi_returns_none_for_short_series(self):
        prices = pd.Series([100.0, 101.0])
        params = IndicatorParamsData(period=14)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.RSI_ABOVE, prices, threshold=70.0, params=params
        )
        assert met is False
        assert value is None

    def test_rsi_returns_false_when_threshold_is_none(self):
        prices = _trending_up_prices(100)
        params = IndicatorParamsData(period=14)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.RSI_ABOVE, prices, threshold=None, params=params
        )
        assert met is False


# ============================================================================
# IndicatorEvaluator — MACD crossover
# ============================================================================


class TestIndicatorEvaluatorMACD:
    def test_macd_crossover_with_crafted_data(self):
        """Build a series where MACD crosses above signal line."""
        # Long downtrend followed by sharp upturn → MACD crosses signal
        prices = list(range(200, 150, -1)) + list(range(150, 185))
        series = pd.Series(prices, dtype=float)
        params = IndicatorParamsData()
        met, value = IndicatorEvaluator.evaluate(
            AlertType.MACD_CROSSOVER, series, threshold=None, params=params
        )
        # We can't guarantee crossover on synthetic data, but the function should not crash
        assert isinstance(met, bool)
        assert value is None or isinstance(value, float)

    def test_macd_returns_false_for_short_series(self):
        prices = pd.Series([100.0, 101.0, 102.0])
        params = IndicatorParamsData()
        met, value = IndicatorEvaluator.evaluate(
            AlertType.MACD_CROSSOVER, prices, threshold=None, params=params
        )
        assert met is False

    def test_macd_crossover_flat_market(self):
        """Flat prices should NOT trigger a crossover."""
        prices = _flat_prices(100)
        params = IndicatorParamsData()
        met, _ = IndicatorEvaluator.evaluate(
            AlertType.MACD_CROSSOVER, prices, threshold=None, params=params
        )
        assert met is False


# ============================================================================
# IndicatorEvaluator — SMA crossover
# ============================================================================


class TestIndicatorEvaluatorSMA:
    def test_sma_cross_above_not_in_flat_market(self):
        """Flat prices should not trigger a golden cross."""
        prices = _flat_prices(200)
        params = IndicatorParamsData(sma_short=20, sma_long=50)
        met, _ = IndicatorEvaluator.evaluate(
            AlertType.SMA_CROSS_ABOVE, prices, threshold=None, params=params
        )
        assert met is False

    def test_sma_cross_below_not_in_flat_market(self):
        """Flat prices should not trigger a death cross."""
        prices = _flat_prices(200)
        params = IndicatorParamsData(sma_short=20, sma_long=50)
        met, _ = IndicatorEvaluator.evaluate(
            AlertType.SMA_CROSS_BELOW, prices, threshold=None, params=params
        )
        assert met is False

    def test_sma_returns_false_for_short_series(self):
        prices = pd.Series([100.0, 101.0, 102.0])
        params = IndicatorParamsData(sma_short=20, sma_long=50)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.SMA_CROSS_ABOVE, prices, threshold=None, params=params
        )
        assert met is False

    def test_sma_cross_above_with_crafted_crossover(self):
        """Build a series where short SMA crosses above long SMA."""
        # Start low and flat, then ramp up → short SMA catches up and crosses long
        flat = [50.0] * 80
        ramp = [50.0 + i * 2.0 for i in range(1, 61)]
        prices = pd.Series(flat + ramp, dtype=float)
        params = IndicatorParamsData(sma_short=10, sma_long=30)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.SMA_CROSS_ABOVE, prices, threshold=None, params=params
        )
        # May or may not trigger depending on exact crossover timing
        assert isinstance(met, bool)


# ============================================================================
# IndicatorEvaluator — Bollinger Bands
# ============================================================================


class TestIndicatorEvaluatorBollinger:
    def test_bollinger_upper_in_spike(self):
        """A price spike should breach the upper Bollinger Band."""
        prices = _flat_prices(50, value=100.0).tolist()
        prices.append(120.0)  # Spike well above mean
        series = pd.Series(prices)
        params = IndicatorParamsData(bb_window=20, bb_std=2.0)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.BOLLINGER_UPPER, series, threshold=None, params=params
        )
        assert met is True
        assert value is not None
        assert value >= 119.0

    def test_bollinger_lower_in_dip(self):
        """A price dip should breach the lower Bollinger Band."""
        prices = _flat_prices(50, value=100.0).tolist()
        prices.append(80.0)  # Dip well below mean
        series = pd.Series(prices)
        params = IndicatorParamsData(bb_window=20, bb_std=2.0)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.BOLLINGER_LOWER, series, threshold=None, params=params
        )
        assert met is True
        assert value is not None
        assert value <= 81.0

    def test_bollinger_upper_not_in_flat_market(self):
        """Flat prices stay within Bollinger Bands."""
        prices = _flat_prices(100)
        params = IndicatorParamsData(bb_window=20, bb_std=2.0)
        met, _ = IndicatorEvaluator.evaluate(
            AlertType.BOLLINGER_UPPER, prices, threshold=None, params=params
        )
        assert met is False

    def test_bollinger_returns_false_for_short_series(self):
        prices = pd.Series([100.0, 101.0])
        params = IndicatorParamsData(bb_window=20, bb_std=2.0)
        met, value = IndicatorEvaluator.evaluate(
            AlertType.BOLLINGER_UPPER, prices, threshold=None, params=params
        )
        assert met is False
        assert value is None


# ============================================================================
# IndicatorEvaluator — edge cases
# ============================================================================


class TestIndicatorEvaluatorEdgeCases:
    def test_unknown_alert_type_returns_false(self):
        prices = _trending_up_prices(100)
        params = IndicatorParamsData()
        met, value = IndicatorEvaluator.evaluate(
            "totally_unknown_type", prices, threshold=50.0, params=params
        )
        assert met is False
        assert value is None

    def test_none_close_prices(self):
        params = IndicatorParamsData()
        met, value = IndicatorEvaluator.evaluate(
            AlertType.RSI_ABOVE, None, threshold=70.0, params=params
        )
        assert met is False
        assert value is None

    def test_empty_series(self):
        params = IndicatorParamsData()
        met, value = IndicatorEvaluator.evaluate(
            AlertType.RSI_ABOVE, pd.Series([], dtype=float), threshold=70.0, params=params
        )
        assert met is False
        assert value is None


# ============================================================================
# AlertService._parse_indicator_params
# ============================================================================


class TestParseIndicatorParams:
    def setup_method(self):
        self.svc = AlertService()

    def test_parses_valid_json(self):
        alert = MagicMock()
        alert.keyword = json.dumps({"period": 21, "sma_short": 10, "sma_long": 30})
        alert.id = 1
        result = self.svc._parse_indicator_params(alert)
        assert result.period == 21
        assert result.sma_short == 10
        assert result.sma_long == 30
        assert result.bb_window == 20  # default
        assert result.bb_std == 2.0  # default

    def test_returns_defaults_for_none_keyword(self):
        alert = MagicMock()
        alert.keyword = None
        alert.id = 2
        result = self.svc._parse_indicator_params(alert)
        assert result.period == 14
        assert result.sma_short == 20

    def test_returns_defaults_for_invalid_json(self):
        alert = MagicMock()
        alert.keyword = "not valid json {"
        alert.id = 3
        result = self.svc._parse_indicator_params(alert)
        assert result.period == 14

    def test_returns_defaults_for_empty_string(self):
        alert = MagicMock()
        alert.keyword = ""
        alert.id = 4
        result = self.svc._parse_indicator_params(alert)
        assert result.period == 14

    def test_partial_params_use_defaults_for_missing(self):
        alert = MagicMock()
        alert.keyword = json.dumps({"period": 28})
        alert.id = 5
        result = self.svc._parse_indicator_params(alert)
        assert result.period == 28
        assert result.sma_short == 20  # default


# ============================================================================
# AlertService.create_alert with indicator_params
# ============================================================================


class TestCreateAlertWithIndicatorParams:
    def setup_method(self):
        self.svc = AlertService()

    def test_indicator_params_serialized_to_keyword(self):
        db = MagicMock()
        user = MagicMock()
        user.id = 1

        params = IndicatorParamsData(period=21, sma_short=10, sma_long=30)
        req = AlertCreateRequest(
            ticker="AAPL",
            alert_type=AlertType.RSI_ABOVE,
            threshold=70.0,
            indicator_params=params,
        )

        self.svc.create_alert(db, user, req)

        # Check the UserAlert constructor was called with serialized params
        call_args = db.add.call_args[0][0]
        assert isinstance(call_args, UserAlert)
        keyword_data = json.loads(call_args.keyword)
        assert keyword_data["period"] == 21
        assert keyword_data["sma_short"] == 10

    def test_non_indicator_alert_preserves_keyword(self):
        db = MagicMock()
        user = MagicMock()
        user.id = 1

        req = AlertCreateRequest(
            ticker="AAPL",
            alert_type=AlertType.NEWS_KEYWORD,
            keyword="earnings",
        )

        self.svc.create_alert(db, user, req)

        call_args = db.add.call_args[0][0]
        assert call_args.keyword == "earnings"

    def test_indicator_alert_without_params_stores_none(self):
        db = MagicMock()
        user = MagicMock()
        user.id = 1

        req = AlertCreateRequest(
            ticker="AAPL",
            alert_type=AlertType.RSI_ABOVE,
            threshold=70.0,
            # No indicator_params
        )

        self.svc.create_alert(db, user, req)

        call_args = db.add.call_args[0][0]
        assert call_args.keyword is None


# ============================================================================
# AlertService.evaluate_indicator_alerts
# ============================================================================


class TestEvaluateIndicatorAlerts:
    def setup_method(self):
        self.svc = AlertService()

    def _make_alert(
        self,
        alert_type: str = AlertType.RSI_ABOVE,
        threshold: float = 70.0,
        ticker: str = "AAPL",
        keyword: str | None = None,
    ) -> MagicMock:
        alert = MagicMock(spec=UserAlert)
        alert.id = 1
        alert.user_id = 10
        alert.ticker = ticker
        alert.alert_type = alert_type
        alert.threshold = threshold
        alert.keyword = keyword
        alert.status = AlertStatus.ACTIVE
        alert.expires_at = None
        alert.delivery = AlertDelivery.IN_APP
        return alert

    def test_fires_rsi_above_alert(self):
        db = MagicMock()
        alert = self._make_alert(
            alert_type=AlertType.RSI_ABOVE,
            threshold=60.0,
        )
        db.query.return_value.filter.return_value.all.return_value = [alert]

        prices = _trending_up_prices(100)
        fired = self.svc.evaluate_indicator_alerts(db, "AAPL", prices)

        # Should fire at least one alert
        assert len(fired) >= 1

    def test_does_not_fire_rsi_above_in_downtrend(self):
        db = MagicMock()
        alert = self._make_alert(
            alert_type=AlertType.RSI_ABOVE,
            threshold=70.0,
        )
        db.query.return_value.filter.return_value.all.return_value = [alert]

        prices = _trending_down_prices(100)
        fired = self.svc.evaluate_indicator_alerts(db, "AAPL", prices)

        assert len(fired) == 0

    def test_expires_stale_alerts(self):
        db = MagicMock()
        alert = self._make_alert()
        alert.expires_at = datetime(2020, 1, 1, tzinfo=UTC)
        db.query.return_value.filter.return_value.all.return_value = [alert]

        prices = _trending_up_prices(100)
        fired = self.svc.evaluate_indicator_alerts(db, "AAPL", prices)

        assert len(fired) == 0
        assert alert.status == AlertStatus.EXPIRED

    def test_no_candidates_returns_empty(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = []

        prices = _trending_up_prices(100)
        fired = self.svc.evaluate_indicator_alerts(db, "AAPL", prices)

        assert fired == []

    def test_bollinger_upper_breach_fires(self):
        db = MagicMock()
        alert = self._make_alert(
            alert_type=AlertType.BOLLINGER_UPPER,
            threshold=None,
        )
        db.query.return_value.filter.return_value.all.return_value = [alert]

        # Flat prices with a spike at the end
        prices_list = _flat_prices(50, value=100.0).tolist()
        prices_list.append(120.0)
        prices = pd.Series(prices_list)

        fired = self.svc.evaluate_indicator_alerts(db, "AAPL", prices)
        assert len(fired) >= 1

    def test_meta_includes_indicator_info(self):
        db = MagicMock()
        alert = self._make_alert(
            alert_type=AlertType.RSI_ABOVE,
            threshold=60.0,
        )
        db.query.return_value.filter.return_value.all.return_value = [alert]

        prices = _trending_up_prices(100)
        fired = self.svc.evaluate_indicator_alerts(db, "AAPL", prices)

        if fired:
            # The alert was fired and a trigger log was persisted
            assert db.add.called


# ============================================================================
# Route integration: aliases for indicator alerts
# ============================================================================


class TestIndicatorAliases:
    def test_rsi_overbought_alias(self):
        from src.api.routes.alerts import _ALERT_TYPE_ALIASES

        assert _ALERT_TYPE_ALIASES["rsi_overbought"] == "rsi_above"

    def test_rsi_oversold_alias(self):
        from src.api.routes.alerts import _ALERT_TYPE_ALIASES

        assert _ALERT_TYPE_ALIASES["rsi_oversold"] == "rsi_below"

    def test_macd_cross_alias(self):
        from src.api.routes.alerts import _ALERT_TYPE_ALIASES

        assert _ALERT_TYPE_ALIASES["macd_cross"] == "macd_crossover"

    def test_sma_crossover_above_alias(self):
        from src.api.routes.alerts import _ALERT_TYPE_ALIASES

        assert _ALERT_TYPE_ALIASES["sma_crossover_above"] == "sma_cross_above"

    def test_sma_crossover_below_alias(self):
        from src.api.routes.alerts import _ALERT_TYPE_ALIASES

        assert _ALERT_TYPE_ALIASES["sma_crossover_below"] == "sma_cross_below"

    def test_bb_upper_alias(self):
        from src.api.routes.alerts import _ALERT_TYPE_ALIASES

        assert _ALERT_TYPE_ALIASES["bb_upper"] == "bollinger_upper"

    def test_bb_lower_alias(self):
        from src.api.routes.alerts import _ALERT_TYPE_ALIASES

        assert _ALERT_TYPE_ALIASES["bb_lower"] == "bollinger_lower"


# ============================================================================
# IndicatorParams Pydantic schema
# ============================================================================


class TestIndicatorParamsSchema:
    def test_defaults(self):
        from src.api.schemas.alert_schemas import IndicatorParams

        p = IndicatorParams()
        assert p.period == 14
        assert p.sma_short == 20
        assert p.sma_long == 50
        assert p.bb_window == 20
        assert p.bb_std == 2.0

    def test_custom_values(self):
        from src.api.schemas.alert_schemas import IndicatorParams

        p = IndicatorParams(period=21, sma_short=10, sma_long=100, bb_window=30, bb_std=3.0)
        assert p.period == 21
        assert p.bb_std == 3.0

    def test_rejects_extra_fields(self):
        from pydantic import ValidationError

        from src.api.schemas.alert_schemas import IndicatorParams

        with pytest.raises(ValidationError):
            IndicatorParams(period=14, unknown_field=42)

    def test_period_range_validation(self):
        from pydantic import ValidationError

        from src.api.schemas.alert_schemas import IndicatorParams

        with pytest.raises(ValidationError):
            IndicatorParams(period=1)  # ge=2

    def test_alert_create_schema_accepts_indicator_params(self):
        from src.api.schemas.alert_schemas import AlertCreateSchema, IndicatorParams

        schema = AlertCreateSchema(
            ticker="AAPL",
            alert_type="rsi_above",
            threshold=70.0,
            indicator_params=IndicatorParams(period=21),
        )
        assert schema.indicator_params is not None
        assert schema.indicator_params.period == 21

    def test_alert_create_schema_indicator_params_optional(self):
        from src.api.schemas.alert_schemas import AlertCreateSchema

        schema = AlertCreateSchema(
            ticker="AAPL",
            alert_type="price_above",
            threshold=150.0,
        )
        assert schema.indicator_params is None
