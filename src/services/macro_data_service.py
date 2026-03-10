"""
Macro Data Service — Unified Interface for Economic Indicators

Provides a single entry point for all macro/economic data in the platform,
with automatic failover between FRED (US-primary) and DBnomics (international).

Every financial model that needs macro data (DCF, reward functions, backtesting,
Monte Carlo, risk manager, regime detection, RL state builder) should call this
service instead of accessing FRED or DBnomics directly.

Usage:
    from src.services.macro_data_service import MacroDataService

    macro = MacroDataService()
    rate = macro.get_risk_free_rate()            # Current 10Y Treasury
    spread = macro.get_yield_curve_spread()      # 10Y-2Y
    prob = macro.get_recession_probability()     # Composite score
    snap = macro.get_macro_snapshot()            # All key indicators
    hist = macro.get_historical_rate("DGS10", start, end)  # Time series
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd

from src.config.constants import (
    CACHE_TTL_MEDIUM,
    DEFAULT_GROWTH_RATE,
    DEFAULT_WACC,
    RISK_FREE_RATE,
)
from src.config.settings import config
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Equity Risk Premium — Damodaran implied ERP (~4.7% historical geometric avg)
_FALLBACK_ERP = 0.047


# ── Lazy imports to avoid hard dependency on clients at module load ────────────


def _get_fred_client():
    """Lazy-init FREDClient with configured API key."""
    from src.tools.alternative_data import FREDClient

    return FREDClient(api_key=config.FRED_API_KEY)


def _get_dbnomics_client():
    """Lazy-init DBnomicsClient."""
    from src.services.dbnomics_client import DBnomicsClient

    return DBnomicsClient()


# ── In-memory TTL cache (shared across service instances) ─────────────────────


@dataclass
class _CacheEntry:
    value: Any
    expires_at: float


_cache: dict[str, _CacheEntry] = {}


def _cached(key: str, ttl: int = CACHE_TTL_MEDIUM):
    """Simple in-memory cache get/set (module-level, survives instance recreation)."""
    entry = _cache.get(key)
    if entry and time.time() < entry.expires_at:
        return entry.value
    return None


def _set_cache(key: str, value: Any, ttl: int = CACHE_TTL_MEDIUM) -> None:
    _cache[key] = _CacheEntry(value=value, expires_at=time.time() + ttl)


# ── FRED ↔ DBnomics equivalence mapping ──────────────────────────────────────
# Maps FRED series IDs to their closest DBnomics equivalents for failover.

FRED_TO_DBNOMICS: dict[str, str] = {
    # Interest rates
    "DFF": "IMF/IFS/M.US.FPOLM_PA",  # US Federal Funds Rate
    "DGS10": "IMF/IFS/M.US.FIGB_PA",  # US 10Y Gov Bond Yield
    "DGS2": "OECD/MEI/USA.IRSTCI01.ST.M",  # Short-term rate proxy
    # Inflation
    "CPIAUCSL": "OECD/MEI/USA.CPALTT01.IXOB.M",  # CPI index
    # Employment
    "UNRATE": "OECD/MEI/USA.LRUNTTTT.STSA.M",  # Unemployment
    # GDP
    "GDP": "OECD/MEI/USA.NAEXKP01.STSA.Q",  # Real GDP
}

# Country → FRED/DBnomics series for key indicators
COUNTRY_RISK_FREE_RATE: dict[str, dict[str, str]] = {
    "US": {"fred": "DGS10", "dbnomics": "IMF/IFS/M.US.FIGB_PA"},
    "EU": {"dbnomics": "ECB_RATE"},
    "UK": {"dbnomics": "BOE_RATE"},
    "JP": {"dbnomics": "BOJ_RATE"},
}

COUNTRY_CPI: dict[str, dict[str, str]] = {
    "US": {"fred": "CPIAUCSL"},
    "EU": {"dbnomics": "EU_CPI"},
    "UK": {"dbnomics": "UK_CPI"},
    "JP": {"dbnomics": "JP_CPI"},
    "CN": {"dbnomics": "CN_CPI"},
}

COUNTRY_UNEMPLOYMENT: dict[str, dict[str, str]] = {
    "US": {"fred": "UNRATE"},
    "EU": {"dbnomics": "EU_UNEMPLOYMENT"},
    "UK": {"dbnomics": "UK_UNEMPLOYMENT"},
    "JP": {"dbnomics": "JP_UNEMPLOYMENT"},
}


# ── Service ──────────────────────────────────────────────────────────────────


class MacroDataService:
    """
    Unified macro data interface with FRED/DBnomics failover.

    Primary: FRED for US data, DBnomics for international.
    Fallback: If primary fails, tries the other provider.
    Last resort: Returns hardcoded constants from constants.py.
    """

    def __init__(self):
        self._fred = None
        self._dbnomics = None

    @property
    def fred(self):
        if self._fred is None:
            self._fred = _get_fred_client()
        return self._fred

    @property
    def dbnomics(self):
        if self._dbnomics is None:
            self._dbnomics = _get_dbnomics_client()
        return self._dbnomics

    # ── Primary API: semantic methods ─────────────────────────────────────

    def get_risk_free_rate(self, country: str = "US") -> float:
        """
        Get the current risk-free rate (government bond yield).

        Provider cascade:
        1. FRED / DBnomics (country-aware)
        2. yfinance ^TNX (US only, 10-Year Treasury)
        3. Hardcoded ``RISK_FREE_RATE`` from constants.py

        Args:
            country: ISO country code ("US", "EU", "UK", "JP").

        Returns:
            Annual rate as decimal (e.g., 0.043 for 4.3%).
            Falls back to RISK_FREE_RATE constant on failure.
        """
        cache_key = f"macro:rfr:{country}"
        cached = _cached(cache_key, CACHE_TTL_MEDIUM)
        if cached is not None:
            return cached

        mapping = COUNTRY_RISK_FREE_RATE.get(country, COUNTRY_RISK_FREE_RATE["US"])
        value = self._fetch_latest(mapping)

        if value is not None:
            # Convert from percentage to decimal if needed (FRED returns %, DBnomics varies)
            rate = value / 100.0 if value > 1.0 else value
            _set_cache(cache_key, rate, CACHE_TTL_MEDIUM)
            return rate

        # Fallback: yfinance ^TNX (US 10-Year Treasury)
        if country == "US":
            rate = self._fetch_tnx_yfinance()
            if rate is not None:
                _set_cache(cache_key, rate, CACHE_TTL_MEDIUM)
                return rate

        logger.warning(
            "Could not fetch risk-free rate for %s — using fallback %.3f", country, RISK_FREE_RATE
        )
        return RISK_FREE_RATE

    def get_equity_risk_premium(self) -> float:
        """
        Return the current equity risk premium.

        Currently uses Damodaran's implied ERP (~4.7% historical geometric avg).
        TODO: Fetch dynamically from Damodaran's online dataset.

        Returns:
            ERP as decimal (e.g. 0.047 for 4.7%).
        """
        cache_key = "macro:erp"
        cached = _cached(cache_key, CACHE_TTL_MEDIUM)
        if cached is not None:
            return cached

        # TODO: scrape Damodaran's implied ERP page for live data
        erp = _FALLBACK_ERP
        _set_cache(cache_key, erp, CACHE_TTL_MEDIUM)
        return erp

    def get_inflation_rate(self, country: str = "US") -> float:
        """
        Get the current CPI inflation rate (YoY %).

        Returns:
            Inflation as decimal (e.g., 0.032 for 3.2%).
            Falls back to 0.025 (2.5%) on failure.
        """
        cache_key = f"macro:cpi:{country}"
        cached = _cached(cache_key, CACHE_TTL_MEDIUM)
        if cached is not None:
            return cached

        mapping = COUNTRY_CPI.get(country, COUNTRY_CPI["US"])

        if country == "US" and "fred" in mapping:
            # FRED CPI is an index (e.g., 310.5) — need YoY % change
            rate = self._compute_cpi_yoy_fred()
            if rate is not None:
                _set_cache(cache_key, rate, CACHE_TTL_MEDIUM)
                return rate

        # DBnomics CPI series are already YoY %
        value = self._fetch_latest(mapping, skip_fred=True)
        if value is not None:
            rate = value / 100.0 if abs(value) > 1.0 else value
            _set_cache(cache_key, rate, CACHE_TTL_MEDIUM)
            return rate

        fallback = 0.025
        logger.warning("Could not fetch CPI for %s — using fallback %.3f", country, fallback)
        return fallback

    def get_yield_curve_spread(self) -> float:
        """
        Get the 10Y-2Y Treasury yield spread (US).

        Returns:
            Spread in percentage points (e.g., 0.5 for 50bps).
            Negative = inverted → recession signal.
            Falls back to 0.0 on failure.
        """
        cache_key = "macro:t10y2y"
        cached = _cached(cache_key, CACHE_TTL_MEDIUM)
        if cached is not None:
            return cached

        # Try FRED directly (T10Y2Y is pre-computed)
        try:
            series = self.fred.get_series("T10Y2Y")
            if not series.empty:
                value = float(series.iloc[-1])
                _set_cache(cache_key, value, CACHE_TTL_MEDIUM)
                return value
        except Exception as e:
            logger.debug("FRED T10Y2Y failed: %s", e)

        # Fallback: compute from DBnomics 10Y and 2Y rates
        try:
            ten_y = self._fetch_latest({"dbnomics": "IMF/IFS/M.US.FIGB_PA"})
            two_y = self._fetch_latest({"dbnomics": "OECD/MEI/USA.IRSTCI01.ST.M"})
            if ten_y is not None and two_y is not None:
                spread = ten_y - two_y
                _set_cache(cache_key, spread, CACHE_TTL_MEDIUM)
                return spread
        except Exception as e:
            logger.debug("DBnomics yield spread calculation failed: %s", e)

        logger.warning("Could not fetch yield curve spread — using fallback 0.0")
        return 0.0

    def get_vix(self) -> float:
        """
        Get current VIX level.

        Returns:
            VIX index value (e.g., 18.5). Falls back to 20.0.
        """
        cache_key = "macro:vix"
        cached = _cached(cache_key, CACHE_TTL_MEDIUM)
        if cached is not None:
            return cached

        try:
            series = self.fred.get_series("VIXCLS")
            if not series.empty:
                value = float(series.iloc[-1])
                _set_cache(cache_key, value, CACHE_TTL_MEDIUM)
                return value
        except Exception as e:
            logger.debug("FRED VIX failed: %s", e)

        fallback = 20.0
        logger.warning("Could not fetch VIX — using fallback %.1f", fallback)
        return fallback

    def get_credit_spread(self) -> float:
        """
        Get high-yield credit spread (OAS).

        Returns:
            Spread in percentage points (e.g., 3.5). Falls back to 4.0.
        """
        cache_key = "macro:hy_spread"
        cached = _cached(cache_key, CACHE_TTL_MEDIUM)
        if cached is not None:
            return cached

        try:
            series = self.fred.get_series("BAMLH0A0HYM2")
            if not series.empty:
                value = float(series.iloc[-1])
                _set_cache(cache_key, value, CACHE_TTL_MEDIUM)
                return value
        except Exception as e:
            logger.debug("FRED credit spread failed: %s", e)

        fallback = 4.0
        logger.warning("Could not fetch credit spread — using fallback %.1f", fallback)
        return fallback

    def get_unemployment_rate(self, country: str = "US") -> float:
        """
        Get current unemployment rate.

        Returns:
            Rate as percentage (e.g., 3.7 for 3.7%). Falls back to 4.0.
        """
        cache_key = f"macro:unrate:{country}"
        cached = _cached(cache_key, CACHE_TTL_MEDIUM)
        if cached is not None:
            return cached

        mapping = COUNTRY_UNEMPLOYMENT.get(country, COUNTRY_UNEMPLOYMENT["US"])
        value = self._fetch_latest(mapping)

        if value is not None:
            _set_cache(cache_key, value, CACHE_TTL_MEDIUM)
            return value

        fallback = 4.0
        logger.warning(
            "Could not fetch unemployment for %s — using fallback %.1f", country, fallback
        )
        return fallback

    def get_recession_probability(self) -> float:
        """
        Composite recession probability score (0-100).

        Signals:
        - Yield curve inversion (T10Y2Y < 0):   +30
        - Unemployment rising YoY:               +20
        - VIX > 30:                              +15
        - Credit spread > 5%:                    +15
        - OECD CLI below 99 (slowdown):          +20

        Returns:
            Score from 0 to 100. Falls back to 0.
        """
        cache_key = "macro:recession_prob"
        cached = _cached(cache_key, CACHE_TTL_MEDIUM)
        if cached is not None:
            return cached

        score = 0.0

        # 1. Yield curve
        spread = self.get_yield_curve_spread()
        if spread < 0:
            score += 30

        # 2. VIX
        vix = self.get_vix()
        if vix > 30:
            score += 15

        # 3. Credit spreads
        hy_spread = self.get_credit_spread()
        if hy_spread > 5.0:
            score += 15

        # 4. Unemployment trend (rising = bad)
        try:
            unrate_series = self.fred.get_series(
                "UNRATE",
                start_date=datetime.now(UTC) - timedelta(days=400),
            )
            if len(unrate_series) > 12:
                current = float(unrate_series.iloc[-1])
                year_ago = float(unrate_series.iloc[-12])
                if current > year_ago:
                    score += 20
        except Exception:
            pass

        # 5. OECD CLI (below 99 = contraction)
        try:
            cli = self.dbnomics.get_series("OECD_CLI_US")
            if not cli.empty:
                latest_cli = float(cli.iloc[-1])
                if latest_cli < 99.0:
                    score += 20
        except Exception:
            pass

        result = min(score, 100.0)
        _set_cache(cache_key, result, CACHE_TTL_MEDIUM)
        return result

    def get_macro_snapshot(self, country: str = "US") -> dict[str, float]:
        """
        Get a snapshot of key macro indicators for regime detection and RL state.

        Returns dict with keys: risk_free_rate, inflation, yield_spread,
        vix, credit_spread, unemployment, recession_probability.
        All values are floats (rates as decimals, VIX/spread as raw values).
        """
        cache_key = f"macro:snapshot:{country}"
        cached = _cached(cache_key, CACHE_TTL_MEDIUM)
        if cached is not None:
            return cached

        snapshot = {
            "risk_free_rate": self.get_risk_free_rate(country),
            "inflation": self.get_inflation_rate(country),
            "yield_spread": self.get_yield_curve_spread(),
            "vix": self.get_vix(),
            "credit_spread": self.get_credit_spread(),
            "unemployment": self.get_unemployment_rate(country),
            "recession_probability": self.get_recession_probability(),
        }
        _set_cache(cache_key, snapshot, CACHE_TTL_MEDIUM)
        return snapshot

    def get_historical_rate(
        self,
        series_id: str,
        start_date: datetime,
        end_date: datetime,
        source: str = "auto",
    ) -> pd.Series:
        """
        Get a historical time series for backtesting.

        Args:
            series_id: FRED ID (e.g., "DFF", "DGS10") or DBnomics key.
            start_date: Start of range.
            end_date: End of range.
            source: "fred", "dbnomics", or "auto" (try FRED first, then DBnomics).

        Returns:
            pd.Series indexed by date.
        """
        if source in ("fred", "auto"):
            try:
                result = self.fred.get_series(series_id, start_date, end_date)
                if not result.empty:
                    return result
            except Exception as e:
                logger.debug("FRED historical fetch failed for %s: %s", series_id, e)

        if source in ("dbnomics", "auto"):
            # Try DBnomics catalogue key first, then FRED→DBnomics mapping
            dbn_key = series_id
            if series_id in FRED_TO_DBNOMICS:
                dbn_key = FRED_TO_DBNOMICS[series_id]
            try:
                result = self.dbnomics.get_series(dbn_key, start_date, end_date)
                if not result.empty:
                    return result
            except Exception as e:
                logger.debug("DBnomics historical fetch failed for %s: %s", series_id, e)

        logger.warning("No historical data found for %s", series_id)
        return pd.Series(name=series_id, dtype=float)

    def get_dynamic_wacc(
        self,
        beta: float = 1.0,
        equity_risk_premium: float = 0.055,
        debt_ratio: float = 0.3,
        cost_of_debt: float | None = None,
        tax_rate: float = 0.21,
        country: str = "US",
    ) -> float:
        """
        Compute a dynamic WACC using live risk-free rate.

        WACC = E/(E+D) × (Rf + β×ERP) + D/(E+D) × Rd × (1-T)

        Args:
            beta: Asset beta (default 1.0 for market).
            equity_risk_premium: ERP (default 5.5% — Damodaran long-term avg).
            debt_ratio: D / (D+E) proportion (default 30%).
            cost_of_debt: Pre-tax cost of debt. If None, uses risk-free + credit spread.
            tax_rate: Corporate tax rate (default 21% US).
            country: Country for risk-free rate lookup.

        Returns:
            WACC as decimal (e.g., 0.092 for 9.2%).
            Falls back to DEFAULT_WACC on complete failure.
        """
        try:
            rf = self.get_risk_free_rate(country)
            cost_of_equity = rf + beta * equity_risk_premium

            if cost_of_debt is None:
                spread = self.get_credit_spread()
                cost_of_debt = rf + (spread / 100.0)  # spread is in percentage points

            equity_ratio = 1.0 - debt_ratio
            wacc = (equity_ratio * cost_of_equity) + (debt_ratio * cost_of_debt * (1.0 - tax_rate))

            # Sanity check
            if 0.01 < wacc < 0.30:
                return round(wacc, 4)
            else:
                logger.warning("WACC %.4f outside sane range — using fallback", wacc)
                return DEFAULT_WACC

        except Exception as e:
            logger.warning("Dynamic WACC computation failed: %s — using fallback", e)
            return DEFAULT_WACC

    def get_dynamic_growth_rate(self, country: str = "US") -> float:
        """
        Estimate long-term growth rate from inflation + real GDP growth.

        Nominal growth ≈ inflation + real GDP growth.

        Returns:
            Growth rate as decimal. Falls back to DEFAULT_GROWTH_RATE.
        """
        try:
            inflation = self.get_inflation_rate(country)
            # Long-term real GDP growth ~ 2% for US, adjust per country
            real_gdp_growth = {"US": 0.02, "EU": 0.015, "UK": 0.015, "JP": 0.005, "CN": 0.045}
            real_growth = real_gdp_growth.get(country, 0.02)
            nominal = inflation + real_growth

            # Clamp to sane range
            if 0.005 < nominal < 0.08:
                return round(nominal, 4)
            return DEFAULT_GROWTH_RATE

        except Exception as e:
            logger.debug("Dynamic growth rate failed: %s", e)
            return DEFAULT_GROWTH_RATE

    # ── Provider health ───────────────────────────────────────────────────

    def get_provider_status(self) -> dict[str, Any]:
        """Return health status of both macro data providers."""
        status: dict[str, Any] = {"fred": "unknown", "dbnomics": "unknown"}

        try:
            test = self.fred.get_series("DFF")
            status["fred"] = "healthy" if not test.empty else "degraded"
        except Exception as e:
            status["fred"] = f"unhealthy: {e}"

        try:
            dbn_status = self.dbnomics.get_provider_status()
            status["dbnomics"] = dbn_status.get("status", "unknown")
        except Exception as e:
            status["dbnomics"] = f"unhealthy: {e}"

        return status

    # ── Internal helpers ──────────────────────────────────────────────────

    def _fetch_latest(
        self,
        mapping: dict[str, str],
        skip_fred: bool = False,
    ) -> float | None:
        """
        Try FRED first (if mapping has 'fred' key), then DBnomics.

        Returns the latest value or None.
        """
        # Try FRED
        if not skip_fred and "fred" in mapping:
            try:
                series = self.fred.get_series(mapping["fred"])
                if not series.empty:
                    return float(series.iloc[-1])
            except Exception as e:
                logger.debug("FRED fetch failed for %s: %s", mapping["fred"], e)

        # Try DBnomics
        if "dbnomics" in mapping:
            try:
                series = self.dbnomics.get_series(mapping["dbnomics"])
                if not series.empty:
                    return float(series.iloc[-1])
            except Exception as e:
                logger.debug("DBnomics fetch failed for %s: %s", mapping["dbnomics"], e)

        return None

    def _compute_cpi_yoy_fred(self) -> float | None:
        """Compute CPI YoY% from FRED's CPIAUCSL index series."""
        try:
            series = self.fred.get_series(
                "CPIAUCSL",
                start_date=datetime.now(UTC) - timedelta(days=400),
                frequency="m",
            )
            if len(series) >= 13:
                current = float(series.iloc[-1])
                year_ago = float(series.iloc[-13])
                if year_ago > 0:
                    return round((current - year_ago) / year_ago, 4)
        except Exception as e:
            logger.debug("FRED CPI YoY computation failed: %s", e)
        return None

    @staticmethod
    def _fetch_tnx_yfinance() -> float | None:
        """Fetch the 10-Year Treasury yield via yfinance (^TNX).

        ^TNX quotes the yield in percentage points (e.g. 4.3 means 4.3%),
        so we divide by 100 to return a decimal (0.043).
        """
        try:
            import yfinance as yf

            tnx = yf.Ticker("^TNX")
            hist = tnx.history(period="5d")
            if hist.empty:
                logger.debug("yfinance ^TNX: no data returned")
                return None
            yield_pct = float(hist["Close"].iloc[-1])
            if yield_pct <= 0 or yield_pct > 20:
                logger.debug("yfinance ^TNX: suspicious yield %.2f%%", yield_pct)
                return None
            rate = yield_pct / 100.0
            logger.info("yfinance ^TNX live 10Y yield: %.4f (%.2f%%)", rate, yield_pct)
            return rate
        except Exception as e:
            logger.debug("yfinance ^TNX fetch failed: %s", e)
            return None


# ── Module-level convenience functions ────────────────────────────────────────
# These allow simple ``from src.services.macro_data_service import get_risk_free_rate``
# usage so callers don't need to instantiate the service.  A module-scoped
# singleton is created lazily on first call.

_singleton: MacroDataService | None = None


def _get_service() -> MacroDataService:
    global _singleton
    if _singleton is None:
        _singleton = MacroDataService()
    return _singleton


def get_risk_free_rate(country: str = "US") -> float:
    """Module-level convenience: return current risk-free rate via MacroDataService."""
    return _get_service().get_risk_free_rate(country)


def get_equity_risk_premium() -> float:
    """Module-level convenience: return current ERP via MacroDataService."""
    return _get_service().get_equity_risk_premium()
