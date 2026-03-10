"""Coverage tests for src/api/routes/analytics_advanced.py — schemas + helpers."""

from datetime import UTC
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError
from starlette.requests import Request

from src.api.schemas.analytics_schemas import (
    ChartStateIn,
    EntryExitZoneRequest,
    IndicatorRequest,
    SupportResistanceRequest,
    TickerMonteCarloRequest,
)


def _mock_request() -> Request:
    """Create a minimal Starlette Request for testing rate-limited endpoints."""
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/test",
        "query_string": b"",
        "headers": [],
    }
    return Request(scope)


# ── Schemas ──────────────────────────────────────────────────────


class TestIndicatorRequest:
    def test_defaults(self):
        r = IndicatorRequest(name="sma")
        assert r.name == "sma"
        assert r.params is None

    def test_with_params(self):
        r = IndicatorRequest(name="ema", params={"period": 20})
        assert r.params == {"period": 20}


class TestSupportResistanceRequest:
    def test_defaults(self):
        r = SupportResistanceRequest(ticker="AAPL")
        assert r.period == "3M"
        assert r.method == "pivot_cluster"

    def test_all_periods(self):
        for p in ("1M", "3M", "6M", "1Y", "2Y"):
            r = SupportResistanceRequest(ticker="X", period=p)
            assert r.period == p

    def test_all_methods(self):
        for m in ("pivot_cluster", "volume_profile", "fractal"):
            r = SupportResistanceRequest(ticker="X", method=m)
            assert r.method == m

    def test_invalid_period(self):
        with pytest.raises(ValidationError):
            SupportResistanceRequest(ticker="X", period="5Y")

    def test_invalid_method(self):
        with pytest.raises(ValidationError):
            SupportResistanceRequest(ticker="X", method="magic")


class TestEntryExitZoneRequest:
    def test_defaults(self):
        r = EntryExitZoneRequest(ticker="MSFT")
        assert r.period == "3M"

    def test_ticker_too_long(self):
        with pytest.raises(ValidationError):
            EntryExitZoneRequest(ticker="A" * 11)


class TestTickerMonteCarloRequest:
    def test_defaults(self):
        r = TickerMonteCarloRequest(ticker="TSLA")
        assert r.num_simulations == 1000
        assert r.time_horizon_days == 252

    def test_bounds(self):
        r = TickerMonteCarloRequest(ticker="X", num_simulations=100, time_horizon_days=5)
        assert r.num_simulations == 100
        assert r.time_horizon_days == 5

    def test_over_max_sims(self):
        with pytest.raises(ValidationError):
            TickerMonteCarloRequest(ticker="X", num_simulations=99999)

    def test_under_min_horizon(self):
        with pytest.raises(ValidationError):
            TickerMonteCarloRequest(ticker="X", time_horizon_days=2)


class TestChartStateIn:
    def test_defaults(self):
        c = ChartStateIn()
        assert c.timeframe == "1D"
        assert c.chart_type == "candlestick"
        assert c.indicators is None
        assert c.drawings is None
        assert c.layout == "single"

    def test_custom(self):
        c = ChartStateIn(
            timeframe="1W",
            chart_type="line",
            indicators=[{"name": "sma"}],
            drawings=[{"type": "line"}],
            layout="split",
        )
        assert c.timeframe == "1W"
        assert len(c.indicators) == 1
        assert len(c.drawings) == 1


# ── Route handler tests (mocked deps) ───────────────────────────


class TestGetOHLCV:
    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.analytics_advanced import get_ohlcv

        bars = [
            {"date": "2025-01-01", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 100}
        ]
        with patch(
            "src.services.analytics_service.fetch_ohlcv", new_callable=AsyncMock, return_value=bars
        ):
            result = await get_ohlcv(
                _mock_request(), "aapl", timeframe="1D", limit=500, current_user=MagicMock()
            )
        assert result["ticker"] == "AAPL"
        assert result["count"] == 1

    @pytest.mark.asyncio
    async def test_empty_bars(self):
        from src.api.routes.analytics_advanced import get_ohlcv

        with patch(
            "src.services.analytics_service.fetch_ohlcv", new_callable=AsyncMock, return_value=[]
        ):
            result = await get_ohlcv(
                _mock_request(), "xyz", timeframe="1D", limit=500, current_user=MagicMock()
            )
        assert result["count"] == 0
        assert "No chart data" in result["message"]

    @pytest.mark.asyncio
    async def test_exception_returns_503(self):
        from fastapi import HTTPException

        from src.api.routes.analytics_advanced import get_ohlcv

        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            side_effect=RuntimeError("fail"),
        ):
            with pytest.raises(HTTPException) as exc:
                await get_ohlcv(
                    _mock_request(), "bad", timeframe="1D", limit=500, current_user=MagicMock()
                )
            assert exc.value.status_code == 503


class TestGetIndicators:
    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.analytics_advanced import get_indicators

        bars = [{"date": "2025-01-01", "close": 100}]
        with (
            patch(
                "src.services.analytics_service.fetch_ohlcv",
                new_callable=AsyncMock,
                return_value=bars,
            ),
            patch(
                "src.services.analytics_service.compute_indicator", return_value={"values": [100]}
            ),
        ):
            result = await get_indicators(
                _mock_request(),
                "AAPL",
                indicators="sma",
                timeframe="1D",
                limit=500,
                params=None,
                current_user=MagicMock(),
            )
        assert "sma" in result["indicators"]

    @pytest.mark.asyncio
    async def test_no_bars_404(self):
        from fastapi import HTTPException

        from src.api.routes.analytics_advanced import get_indicators

        with patch(
            "src.services.analytics_service.fetch_ohlcv", new_callable=AsyncMock, return_value=[]
        ):
            with pytest.raises(HTTPException) as exc:
                await get_indicators(
                    _mock_request(),
                    "X",
                    indicators="sma",
                    timeframe="1D",
                    limit=500,
                    params=None,
                    current_user=MagicMock(),
                )
            assert exc.value.status_code == 404

    @pytest.mark.asyncio
    async def test_json_params_parsed(self):
        from src.api.routes.analytics_advanced import get_indicators

        bars = [{"date": "2025-01-01", "close": 100}]
        with (
            patch(
                "src.services.analytics_service.fetch_ohlcv",
                new_callable=AsyncMock,
                return_value=bars,
            ),
            patch(
                "src.services.analytics_service.compute_indicator", return_value={"v": [1]}
            ) as mock_ci,
        ):
            await get_indicators(
                _mock_request(),
                "X",
                indicators="ema",
                timeframe="1D",
                limit=500,
                params='{"period":20}',
                current_user=MagicMock(),
            )
        assert mock_ci.call_args[0][2] == {"period": 20}

    @pytest.mark.asyncio
    async def test_bad_json_params_uses_defaults(self):
        from src.api.routes.analytics_advanced import get_indicators

        bars = [{"date": "2025-01-01", "close": 100}]
        with (
            patch(
                "src.services.analytics_service.fetch_ohlcv",
                new_callable=AsyncMock,
                return_value=bars,
            ),
            patch(
                "src.services.analytics_service.compute_indicator", return_value={"v": [1]}
            ) as mock_ci,
        ):
            await get_indicators(
                _mock_request(),
                "X",
                indicators="sma",
                timeframe="1D",
                limit=500,
                params="not-json",
                current_user=MagicMock(),
            )
        assert mock_ci.call_args[0][2] is None

    @pytest.mark.asyncio
    async def test_indicator_value_error(self):
        from src.api.routes.analytics_advanced import get_indicators

        bars = [{"date": "2025-01-01", "close": 100}]
        with (
            patch(
                "src.services.analytics_service.fetch_ohlcv",
                new_callable=AsyncMock,
                return_value=bars,
            ),
            patch(
                "src.services.analytics_service.compute_indicator", side_effect=ValueError("bad")
            ),
        ):
            result = await get_indicators(
                _mock_request(),
                "X",
                indicators="bad_ind",
                timeframe="1D",
                limit=500,
                params=None,
                current_user=MagicMock(),
            )
        assert "error" in result["indicators"]["bad_ind"]

    @pytest.mark.asyncio
    async def test_indicator_generic_error(self):
        from src.api.routes.analytics_advanced import get_indicators

        bars = [{"date": "2025-01-01", "close": 100}]
        with (
            patch(
                "src.services.analytics_service.fetch_ohlcv",
                new_callable=AsyncMock,
                return_value=bars,
            ),
            patch(
                "src.services.analytics_service.compute_indicator",
                side_effect=RuntimeError("oops"),
            ),
        ):
            result = await get_indicators(
                _mock_request(),
                "X",
                indicators="broken",
                timeframe="1D",
                limit=500,
                params=None,
                current_user=MagicMock(),
            )
        assert "error" in result["indicators"]["broken"]


class TestComputeSR:
    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.analytics_advanced import compute_sr

        body = SupportResistanceRequest(ticker="AAPL")
        db = MagicMock()
        sr_result = {
            "support_levels": [100],
            "resistance_levels": [200],
            "current_position": "middle",
        }
        with patch(
            "src.services.analytics_service.compute_support_resistance",
            new_callable=AsyncMock,
            return_value=sr_result,
        ):
            result = await compute_sr(
                request=_mock_request(), body=body, current_user=MagicMock(), db=db
            )
        assert result["ticker"] == "AAPL"
        db.add.assert_called_once()
        db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_exception_returns_500(self):
        from fastapi import HTTPException

        from src.api.routes.analytics_advanced import compute_sr

        body = SupportResistanceRequest(ticker="X")
        with patch(
            "src.services.analytics_service.compute_support_resistance",
            new_callable=AsyncMock,
            side_effect=RuntimeError,
        ):
            with pytest.raises(HTTPException) as exc:
                await compute_sr(
                    request=_mock_request(),
                    body=body,
                    current_user=MagicMock(),
                    db=MagicMock(),
                )
            assert exc.value.status_code == 500


class TestComputeEntryExit:
    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.analytics_advanced import compute_entry_exit

        body = EntryExitZoneRequest(ticker="MSFT")
        zones = {"entry": [1], "exit": [2]}
        with patch(
            "src.services.analytics_service.compute_entry_exit_zones",
            new_callable=AsyncMock,
            return_value=zones,
        ):
            result = await compute_entry_exit(
                request=_mock_request(), body=body, current_user=MagicMock()
            )
        assert result["ticker"] == "MSFT"

    @pytest.mark.asyncio
    async def test_exception_returns_500(self):
        from fastapi import HTTPException

        from src.api.routes.analytics_advanced import compute_entry_exit

        body = EntryExitZoneRequest(ticker="X")
        with patch(
            "src.services.analytics_service.compute_entry_exit_zones",
            new_callable=AsyncMock,
            side_effect=RuntimeError,
        ):
            with pytest.raises(HTTPException) as exc:
                await compute_entry_exit(
                    request=_mock_request(), body=body, current_user=MagicMock()
                )
            assert exc.value.status_code == 500


class TestChartStateRoutes:
    def test_get_chart_state_not_found(self):
        from src.api.routes.analytics_advanced import get_chart_state

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        result = get_chart_state(_mock_request(), "AAPL", current_user=MagicMock(id=1), db=db)
        assert result["saved"] is False

    def test_get_chart_state_found(self):
        from datetime import datetime

        from src.api.routes.analytics_advanced import get_chart_state

        db = MagicMock()
        state = MagicMock()
        state.timeframe = "1W"
        state.chart_type = "line"
        state.indicators = [{"name": "sma"}]
        state.drawings = []
        state.layout = "split"
        state.updated_at = datetime(2025, 1, 1, tzinfo=UTC)
        db.query.return_value.filter.return_value.first.return_value = state
        result = get_chart_state(_mock_request(), "AAPL", current_user=MagicMock(id=1), db=db)
        assert result["saved"] is True
        assert result["timeframe"] == "1W"

    def test_save_chart_state_update(self):
        from src.api.routes.analytics_advanced import save_chart_state

        db = MagicMock()
        existing = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = existing
        body = ChartStateIn(timeframe="4H")
        result = save_chart_state(
            _mock_request(), "AAPL", body=body, current_user=MagicMock(id=1), db=db
        )
        assert result["message"] == "Chart state saved"
        assert existing.timeframe == "4H"

    def test_save_chart_state_create(self):
        from src.api.routes.analytics_advanced import save_chart_state

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        body = ChartStateIn()
        result = save_chart_state(
            _mock_request(), "AAPL", body=body, current_user=MagicMock(id=1), db=db
        )
        assert result["message"] == "Chart state saved"
        db.add.assert_called_once()
        db.commit.assert_called_once()


class TestCompareStocks:
    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.analytics_advanced import compare_stocks

        bars = [{"date": "2025-01-01", "close": 100}, {"date": "2025-01-02", "close": 110}]
        with patch(
            "src.services.analytics_service.fetch_ohlcv", new_callable=AsyncMock, return_value=bars
        ):
            result = await compare_stocks(
                _mock_request(),
                tickers="AAPL,MSFT",
                timeframe="1D",
                limit=250,
                current_user=MagicMock(),
            )
        assert "AAPL" in result["data"]
        assert "MSFT" in result["data"]
        # Check normalised values
        assert result["data"]["AAPL"]["normalised"][0]["value"] == 0.0
        assert result["data"]["AAPL"]["normalised"][1]["value"] == 10.0

    @pytest.mark.asyncio
    async def test_max_four_tickers(self):
        from src.api.routes.analytics_advanced import compare_stocks

        with patch(
            "src.services.analytics_service.fetch_ohlcv", new_callable=AsyncMock, return_value=[]
        ):
            result = await compare_stocks(
                _mock_request(),
                tickers="A,B,C,D,E",
                timeframe="1D",
                limit=250,
                current_user=MagicMock(),
            )
        assert len(result["tickers"]) == 4

    @pytest.mark.asyncio
    async def test_fetch_error_handled(self):
        from src.api.routes.analytics_advanced import compare_stocks

        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            side_effect=RuntimeError("fail"),
        ):
            result = await compare_stocks(
                _mock_request(),
                tickers="BAD",
                timeframe="1D",
                limit=250,
                current_user=MagicMock(),
            )
        assert "error" in result["data"]["BAD"]


class TestTickerMonteCarlo:
    @pytest.mark.asyncio
    async def test_success(self):
        import numpy as np

        from src.api.routes.analytics_advanced import ticker_monte_carlo

        body = TickerMonteCarloRequest(ticker="AAPL", num_simulations=100, time_horizon_days=10)
        mock_result = MagicMock()
        mock_result.errors = []
        mock_result.current_price = 150.0
        mock_result.num_simulations = 100
        mock_result.time_horizon_days = 10
        mock_result.expected_return = 0.1
        mock_result.volatility = 0.2
        mock_result.median_price = 155
        mock_result.mean_price = 156
        mock_result.probability_loss = 0.3
        mock_result.probability_gain_10 = 0.4
        mock_result.probability_gain_20 = 0.2
        mock_result.percentile_5 = 130
        mock_result.expected_shortfall = 125
        mock_result.confidence = "medium"

        paths = np.full((100, 11), 150.0)
        mock_mc = MagicMock()
        mock_mc.simulate.return_value = mock_result
        mock_mc.run_simulation.return_value = paths

        with patch("src.models.monte_carlo.MonteCarloSimulation", return_value=mock_mc):
            result = await ticker_monte_carlo(
                request=_mock_request(), body=body, current_user=MagicMock()
            )
        assert result["ticker"] == "AAPL"
        assert "percentiles" in result
        assert "p50" in result["percentiles"]

    @pytest.mark.asyncio
    async def test_no_data_returns_503(self):
        from fastapi import HTTPException

        from src.api.routes.analytics_advanced import ticker_monte_carlo

        body = TickerMonteCarloRequest(ticker="BAD", num_simulations=100, time_horizon_days=10)
        mock_result = MagicMock()
        mock_result.errors = ["No data"]
        mock_result.mean_price = 0

        mock_mc = MagicMock()
        mock_mc.simulate.return_value = mock_result

        with patch("src.models.monte_carlo.MonteCarloSimulation", return_value=mock_mc):
            with pytest.raises(HTTPException) as exc:
                await ticker_monte_carlo(
                    request=_mock_request(), body=body, current_user=MagicMock()
                )
            assert exc.value.status_code == 503

    @pytest.mark.asyncio
    async def test_generic_error_returns_500(self):
        from fastapi import HTTPException

        from src.api.routes.analytics_advanced import ticker_monte_carlo

        body = TickerMonteCarloRequest(ticker="X")
        with patch("src.models.monte_carlo.MonteCarloSimulation", side_effect=RuntimeError("boom")):
            with pytest.raises(HTTPException) as exc:
                await ticker_monte_carlo(
                    request=_mock_request(), body=body, current_user=MagicMock()
                )
            assert exc.value.status_code == 500
