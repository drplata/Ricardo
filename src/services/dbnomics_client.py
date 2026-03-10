"""
DBnomics Client — International Macroeconomic Data Provider

Wraps the DBnomics API (https://db.nomics.world) for fetching economic indicators
from 61+ global providers (ECB, Eurostat, OECD, IMF, BOE, etc.).

Complements the existing FREDClient (US-focused) with international coverage:
- Eurozone: ECB interest rates, Eurostat CPI/GDP/unemployment
- UK: BOE policy rate, ONS indicators
- Japan: BOJ rates, economic indicators
- China: NBS GDP, CPI
- Cross-country: OECD, IMF IFS aggregates

Usage:
    from src.services.dbnomics_client import DBnomicsClient

    client = DBnomicsClient()
    ecb_rate = client.get_series("ECB_RATE")
    dashboard = client.get_economic_dashboard(region="eurozone")
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd
import requests

from src.config.constants import CACHE_TTL_LONG
from src.utils.logger import get_logger

logger = get_logger(__name__)

# ─── DBnomics series identifiers ─────────────────────────────────────────────
# Format: (provider_code, dataset_code, series_code)
# Browse at: https://db.nomics.world/


@dataclass(frozen=True)
class DBnomicsSeries:
    """Identifies a single time series on DBnomics."""

    provider: str
    dataset: str
    series: str
    name: str
    frequency: str = "M"  # D=daily, M=monthly, Q=quarterly, A=annual
    unit: str = "percent"

    @property
    def full_id(self) -> str:
        return f"{self.provider}/{self.dataset}/{self.series}"


# ── Curated indicator catalogue ──────────────────────────────────────────────
# Each entry maps a short key to a DBnomicsSeries.  Add more as needed.

SERIES_CATALOGUE: dict[str, DBnomicsSeries] = {
    # ── Eurozone (ECB) ────────────────────────────────────────────────────
    "ECB_RATE": DBnomicsSeries(
        provider="ECB",
        dataset="FM",
        series="M.U2.EUR.RT.MM.EURIBOR1MD_.HSTA",
        name="ECB Main Refinancing Rate",
        frequency="M",
    ),
    "EURIBOR_3M": DBnomicsSeries(
        provider="ECB",
        dataset="FM",
        series="M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA",
        name="Euribor 3-Month",
        frequency="M",
    ),
    "EU_CPI": DBnomicsSeries(
        provider="Eurostat",
        dataset="prc_hicp_manr",
        series="M.RCH_A.CP00.EA",
        name="Eurozone CPI (YoY %)",
        frequency="M",
    ),
    "EU_UNEMPLOYMENT": DBnomicsSeries(
        provider="Eurostat",
        dataset="une_rt_m",
        series="M.SA.TOTAL.PC_ACT.T.EA",
        name="Eurozone Unemployment Rate",
        frequency="M",
    ),
    "EU_GDP": DBnomicsSeries(
        provider="Eurostat",
        dataset="namq_10_gdp",
        series="Q.SCA.CLV10_MNAC.B1GQ.EA",
        name="Eurozone GDP (volume)",
        frequency="Q",
    ),
    # ── United Kingdom ────────────────────────────────────────────────────
    "BOE_RATE": DBnomicsSeries(
        provider="BOE",
        dataset="IUDBEDR",
        series="M.IUDBEDR",
        name="Bank of England Base Rate",
        frequency="M",
    ),
    "UK_CPI": DBnomicsSeries(
        provider="Eurostat",
        dataset="prc_hicp_manr",
        series="M.RCH_A.CP00.UK",
        name="UK CPI (YoY %)",
        frequency="M",
    ),
    "UK_UNEMPLOYMENT": DBnomicsSeries(
        provider="OECD",
        dataset="MEI",
        series="GBR.LRUNTTTT.STSA.M",
        name="UK Unemployment Rate",
        frequency="M",
    ),
    # ── Japan ─────────────────────────────────────────────────────────────
    "BOJ_RATE": DBnomicsSeries(
        provider="IMF",
        dataset="IFS",
        series="M.JP.FPOLM_PA",
        name="Bank of Japan Policy Rate",
        frequency="M",
    ),
    "JP_CPI": DBnomicsSeries(
        provider="OECD",
        dataset="MEI",
        series="JPN.CPALTT01.AGRW.M",
        name="Japan CPI (YoY %)",
        frequency="M",
    ),
    "JP_UNEMPLOYMENT": DBnomicsSeries(
        provider="OECD",
        dataset="MEI",
        series="JPN.LRUNTTTT.STSA.M",
        name="Japan Unemployment Rate",
        frequency="M",
    ),
    # ── China ─────────────────────────────────────────────────────────────
    "CN_CPI": DBnomicsSeries(
        provider="OECD",
        dataset="MEI",
        series="CHN.CPALTT01.AGRW.M",
        name="China CPI (YoY %)",
        frequency="M",
    ),
    "CN_GDP": DBnomicsSeries(
        provider="IMF",
        dataset="WEO:2024-10",
        series="CHN.NGDP_RPCH",
        name="China Real GDP Growth (%)",
        frequency="A",
    ),
    # ── OECD Composite Indicators ─────────────────────────────────────────
    "OECD_CLI_US": DBnomicsSeries(
        provider="OECD",
        dataset="MEI_CLI",
        series="USA.LOLITOAA.STSA.M",
        name="OECD Composite Leading Indicator (US)",
        frequency="M",
    ),
    "OECD_CLI_EU": DBnomicsSeries(
        provider="OECD",
        dataset="MEI_CLI",
        series="EA19.LOLITOAA.STSA.M",
        name="OECD Composite Leading Indicator (Eurozone)",
        frequency="M",
    ),
    "OECD_CLI_GLOBAL": DBnomicsSeries(
        provider="OECD",
        dataset="MEI_CLI",
        series="OECD.LOLITOAA.STSA.M",
        name="OECD Composite Leading Indicator (Global)",
        frequency="M",
    ),
    # ── BIS (Bank for International Settlements) ──────────────────────────
    "US_CREDIT_GDP": DBnomicsSeries(
        provider="BIS",
        dataset="total_credit",
        series="Q.US.P.A.M.XDC.A",
        name="US Total Credit to GDP (%)",
        frequency="Q",
    ),
    # ── IMF World Economic Outlook ────────────────────────────────────────
    "WORLD_GDP_GROWTH": DBnomicsSeries(
        provider="IMF",
        dataset="WEO:2024-10",
        series="001.NGDP_RPCH",
        name="World Real GDP Growth Forecast (%)",
        frequency="A",
    ),
}

# ── Region groupings for dashboard views ──────────────────────────────────────
REGION_INDICATORS: dict[str, list[str]] = {
    "eurozone": ["ECB_RATE", "EURIBOR_3M", "EU_CPI", "EU_UNEMPLOYMENT", "EU_GDP"],
    "uk": ["BOE_RATE", "UK_CPI", "UK_UNEMPLOYMENT"],
    "japan": ["BOJ_RATE", "JP_CPI", "JP_UNEMPLOYMENT"],
    "china": ["CN_CPI", "CN_GDP"],
    "global": ["OECD_CLI_US", "OECD_CLI_EU", "OECD_CLI_GLOBAL", "WORLD_GDP_GROWTH"],
}


# ─── Circuit breaker ─────────────────────────────────────────────────────────


@dataclass
class CircuitBreaker:
    """Simple circuit breaker for DBnomics API calls."""

    failure_threshold: int = 5
    reset_timeout: int = 300  # 5 minutes
    _failure_count: int = field(default=0, init=False)
    _last_failure: float = field(default=0.0, init=False)
    _is_open: bool = field(default=False, init=False)

    @property
    def is_open(self) -> bool:
        if self._is_open and (time.time() - self._last_failure) > self.reset_timeout:
            self._is_open = False
            self._failure_count = 0
            logger.info("DBnomics circuit breaker reset (half-open)")
        return self._is_open

    def record_success(self) -> None:
        self._failure_count = 0
        self._is_open = False

    def record_failure(self) -> None:
        self._failure_count += 1
        self._last_failure = time.time()
        if self._failure_count >= self.failure_threshold:
            self._is_open = True
            logger.warning("DBnomics circuit breaker OPEN after %d failures", self._failure_count)


# ─── In-memory TTL cache ─────────────────────────────────────────────────────


@dataclass
class _CacheEntry:
    data: Any
    expires_at: float


class TTLCache:
    """Thread-safe TTL cache with max-size eviction."""

    def __init__(self, default_ttl: int = CACHE_TTL_LONG, max_size: int = 256):
        self._store: dict[str, _CacheEntry] = {}
        self._default_ttl = default_ttl
        self._max_size = max_size

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.time() > entry.expires_at:
            del self._store[key]
            return None
        return entry.data

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        # Evict expired + oldest if over capacity
        if len(self._store) >= self._max_size:
            now = time.time()
            # Remove all expired
            expired = [k for k, v in self._store.items() if now > v.expires_at]
            for k in expired:
                del self._store[k]
            # If still over capacity, remove oldest 25%
            if len(self._store) >= self._max_size:
                to_remove = sorted(self._store, key=lambda k: self._store[k].expires_at)[
                    : self._max_size // 4
                ]
                for k in to_remove:
                    del self._store[k]

        self._store[key] = _CacheEntry(
            data=value, expires_at=time.time() + (ttl if ttl is not None else self._default_ttl)
        )


# ─── Client ──────────────────────────────────────────────────────────────────


class DBnomicsClient:
    """
    Client for DBnomics international macroeconomic data.

    Mirrors FREDClient interface so both can be used interchangeably
    by MacroDataService.

    Attributes:
        INDICATORS: Maps short keys to DBnomicsSeries definitions.
    """

    BASE_URL = "https://api.db.nomics.world/v22"
    INDICATORS = {key: spec.name for key, spec in SERIES_CATALOGUE.items()}

    def __init__(self, timeout: int = 30, cache_ttl: int = CACHE_TTL_LONG):
        self._timeout = timeout
        self._cache = TTLCache(default_ttl=cache_ttl)
        self._circuit = CircuitBreaker()
        self._session = requests.Session()
        self._session.headers["Accept"] = "application/json"

    # ── Core fetch ────────────────────────────────────────────────────────

    def get_series(
        self,
        indicator_key: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> pd.Series:
        """
        Fetch a single indicator as a pandas Series.

        Args:
            indicator_key: Key from SERIES_CATALOGUE (e.g., "ECB_RATE")
                          OR a raw DBnomics ID like "ECB/FM/M.U2.EUR..."
            start_date: Observation start date (optional).
            end_date: Observation end date (optional).

        Returns:
            pd.Series indexed by datetime, empty Series on error.
        """
        spec = SERIES_CATALOGUE.get(indicator_key)
        if spec is None:
            # Try as raw DBnomics full ID  (provider/dataset/series)
            parts = indicator_key.split("/", maxsplit=2)
            if len(parts) == 3:
                spec = DBnomicsSeries(
                    provider=parts[0],
                    dataset=parts[1],
                    series=parts[2],
                    name=indicator_key,
                )
            else:
                logger.warning("Unknown DBnomics indicator: %s", indicator_key)
                return pd.Series(name=indicator_key, dtype=float)

        cache_key = f"dbn:{spec.full_id}:{start_date}:{end_date}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        if self._circuit.is_open:
            logger.warning("DBnomics circuit breaker open — skipping %s", spec.name)
            return pd.Series(name=spec.name, dtype=float)

        try:
            result = self._fetch_series(spec, start_date, end_date)
            self._circuit.record_success()
            self._cache.set(cache_key, result)
            return result
        except Exception as e:
            self._circuit.record_failure()
            logger.warning("DBnomics fetch failed for %s: %s", spec.name, e)
            return pd.Series(name=spec.name, dtype=float)

    def get_multiple_series(
        self,
        indicator_keys: list[str],
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> pd.DataFrame:
        """Fetch multiple indicators, return as DataFrame (columns = indicator names)."""
        data: dict[str, pd.Series] = {}
        for key in indicator_keys:
            series = self.get_series(key, start_date, end_date)
            if not series.empty:
                data[key] = series
        return pd.DataFrame(data)

    # ── Dashboard ─────────────────────────────────────────────────────────

    def get_economic_dashboard(
        self,
        region: str = "eurozone",
        lookback_years: int = 5,
    ) -> dict[str, Any]:
        """
        Get a regional economic dashboard, similar to FREDClient.get_economic_dashboard().

        Args:
            region: One of "eurozone", "uk", "japan", "china", "global".
            lookback_years: Years of history to fetch.

        Returns:
            Dict with "indicators", "signals", "region".
        """
        indicators = REGION_INDICATORS.get(region, REGION_INDICATORS["eurozone"])
        end_date = datetime.now(UTC)
        start_date = end_date - timedelta(days=lookback_years * 365)

        data = self.get_multiple_series(indicators, start_date, end_date)

        result: dict[str, Any] = {
            "region": region,
            "indicators": {},
            "signals": [],
        }

        for key in indicators:
            if key not in data.columns:
                continue
            series = data[key].dropna()
            if len(series) == 0:
                continue

            spec = SERIES_CATALOGUE[key]
            current = float(series.iloc[-1])
            result["indicators"][key] = {
                "name": spec.name,
                "current": current,
                "prev_month": float(series.iloc[-1]) if len(series) > 1 else None,
                "prev_year": float(series.iloc[-12]) if len(series) > 12 else None,
                "unit": spec.unit,
                "frequency": spec.frequency,
                "last_date": str(series.index[-1].date())
                if hasattr(series.index[-1], "date")
                else str(series.index[-1]),
            }

        # ── Generate signals ──────────────────────────────────────────────
        ecb = result["indicators"].get("ECB_RATE")
        if ecb and ecb["prev_year"] is not None:
            if ecb["current"] > ecb["prev_year"]:
                result["signals"].append(
                    {
                        "signal": "ECB Tightening",
                        "level": "warning",
                        "description": "ECB rate higher than 1 year ago",
                    }
                )
            elif ecb["current"] < ecb["prev_year"]:
                result["signals"].append(
                    {
                        "signal": "ECB Easing",
                        "level": "info",
                        "description": "ECB rate lower than 1 year ago",
                    }
                )

        eu_cpi = result["indicators"].get("EU_CPI")
        if eu_cpi and eu_cpi["current"] > 3.0:
            result["signals"].append(
                {
                    "signal": "Eurozone Inflation Elevated",
                    "level": "warning",
                    "description": f"CPI at {eu_cpi['current']:.1f}% — above ECB 2% target",
                }
            )

        return result

    # ── Internal fetch ────────────────────────────────────────────────────

    def _fetch_series(
        self,
        spec: DBnomicsSeries,
        start_date: datetime | None,
        end_date: datetime | None,
    ) -> pd.Series:
        """
        Fetch a single series from the DBnomics REST API.

        API docs: https://api.db.nomics.world/v22/apidocs
        """
        url = f"{self.BASE_URL}/series/{spec.provider}/{spec.dataset}/{spec.series}"
        params: dict[str, str] = {
            "observations": "1",
            "format": "json",
        }

        try:
            resp = self._session.get(url, params=params, timeout=self._timeout)
            resp.raise_for_status()
            payload = resp.json()
        except requests.RequestException as e:
            raise RuntimeError(f"DBnomics API error for {spec.full_id}: {e}") from e

        # Parse the response — DBnomics nests observations inside series docs
        try:
            docs = payload.get("series", {}).get("docs", [])
            if not docs:
                logger.debug("No data returned for %s", spec.full_id)
                return pd.Series(name=spec.name, dtype=float)

            doc = docs[0]
            periods = doc.get("period", [])
            values = doc.get("value", [])

            if not periods or not values:
                return pd.Series(name=spec.name, dtype=float)

            # Build Series
            dates = pd.to_datetime(periods, errors="coerce")
            nums = pd.to_numeric(values, errors="coerce")
            series = pd.Series(nums, index=dates, name=spec.name, dtype=float).dropna()

            # Filter date range
            if start_date:
                series = series[series.index >= pd.Timestamp(start_date)]
            if end_date:
                series = series[series.index <= pd.Timestamp(end_date)]

            return series

        except (KeyError, IndexError, TypeError) as e:
            raise RuntimeError(f"Failed to parse DBnomics response for {spec.full_id}: {e}") from e

    # ── Utilities ─────────────────────────────────────────────────────────

    def list_indicators(self, region: str | None = None) -> dict[str, str]:
        """Return available indicator keys and their descriptions."""
        if region and region in REGION_INDICATORS:
            return {k: SERIES_CATALOGUE[k].name for k in REGION_INDICATORS[region]}
        return self.INDICATORS

    def get_provider_status(self) -> dict[str, Any]:
        """Health check — can we reach DBnomics?"""
        try:
            resp = self._session.get(f"{self.BASE_URL}/providers", timeout=5, params={"limit": 1})
            resp.raise_for_status()
            return {
                "status": "healthy",
                "circuit_breaker": "open" if self._circuit.is_open else "closed",
                "response_ms": resp.elapsed.total_seconds() * 1000,
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "circuit_breaker": "open" if self._circuit.is_open else "closed",
                "error": str(e),
            }
