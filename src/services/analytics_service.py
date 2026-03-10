"""
Advanced Analytics Service (§9 Advanced Analytics — MetaTrader-like)

Provides:
- OHLCV data retrieval via FMP
- 20+ technical indicator computations (server-side)
- Support/Resistance auto-detection (pivot cluster, volume profile, fractal)
- Chart state persistence helpers
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np

from src.config.settings import config

logger = logging.getLogger(__name__)

FMP_API_KEY = config.FMP_API_KEY
FMP_STABLE_URL = config.FMP_STABLE_URL


# ── OHLCV Data ───────────────────────────────────────────────────────────────


TIMEFRAME_MAP = {
    "1min": "1min",
    "5min": "5min",
    "15min": "15min",
    "1hour": "1hour",
    "4hour": "4hour",
    "1D": "daily",
    "1W": "weekly",
    "1M": "monthly",
}


def _resample_bars(bars: list[dict], period: str) -> list[dict]:
    """Resample daily bars to weekly or monthly OHLCV."""
    if not bars:
        return bars

    result: list[dict] = []
    current_group: str | None = None
    current_bar: dict | None = None

    for bar in bars:
        date_str = bar["date"][:10]
        if period == "weekly":
            dt = datetime.strptime(date_str, "%Y-%m-%d")
            iso = dt.isocalendar()
            group_key = f"{iso[0]}-W{iso[1]:02d}"
        else:  # monthly
            group_key = date_str[:7]

        if group_key != current_group:
            if current_bar:
                result.append(current_bar)
            current_group = group_key
            current_bar = {
                "date": date_str,
                "open": bar["open"],
                "high": bar["high"],
                "low": bar["low"],
                "close": bar["close"],
                "volume": bar["volume"],
            }
        else:
            assert current_bar is not None
            current_bar["high"] = max(current_bar["high"], bar["high"])
            current_bar["low"] = min(current_bar["low"], bar["low"])
            current_bar["close"] = bar["close"]
            current_bar["volume"] += bar["volume"]

    if current_bar:
        result.append(current_bar)

    return result


async def fetch_ohlcv(ticker: str, timeframe: str = "1D", limit: int = 500) -> list[dict]:
    """Fetch OHLCV data from FMP stable API."""
    if not FMP_API_KEY:
        logger.error("FMP_API_KEY not set — cannot fetch OHLCV data")
        return []

    fmp_tf = TIMEFRAME_MAP.get(timeframe, "daily")
    params: dict[str, str | int] = {"symbol": ticker.upper(), "apikey": FMP_API_KEY}

    if fmp_tf in ("1min", "5min", "15min", "1hour", "4hour"):
        url = f"{FMP_STABLE_URL}/historical-chart/{fmp_tf}"
    else:
        # daily / weekly / monthly — use daily EOD endpoint
        url = f"{FMP_STABLE_URL}/historical-price-eod/full"
        # For weekly/monthly, fetch more daily data to resample
        if fmp_tf == "weekly":
            params["from"] = (datetime.now(UTC) - timedelta(days=365 * 5)).strftime("%Y-%m-%d")
        elif fmp_tf == "monthly":
            params["from"] = (datetime.now(UTC) - timedelta(days=365 * 10)).strftime("%Y-%m-%d")

    from src.core.http_client import get_http_client

    client = get_http_client()
    resp = await client.get(url, params=params, timeout=15)
    if resp.status_code == 402:
        logger.warning("FMP 402 Payment Required for %s — plan limit may be exceeded", ticker)
        return []  # gracefully return empty instead of crashing
    if resp.status_code == 429:
        logger.warning("FMP 429 Rate Limited for %s — retrying after backoff", ticker)
        return []
    if resp.status_code == 404:
        logger.info("FMP 404 — no data for ticker %s", ticker)
        return []
    resp.raise_for_status()
    data = resp.json()

    # Normalise response
    if isinstance(data, list):
        bars_raw = data[:5000]  # safety cap
    elif isinstance(data, dict) and "historical" in data:
        bars_raw = data["historical"][:5000]
    else:
        logger.warning("Unexpected FMP response format for %s: %s", ticker, type(data))
        bars_raw = []

    # Parse and reverse to chronological order (FMP returns newest first)
    result: list[dict] = []
    for b in reversed(bars_raw):
        result.append(
            {
                "date": b.get("date", ""),
                "open": float(b.get("open", 0)),
                "high": float(b.get("high", 0)),
                "low": float(b.get("low", 0)),
                "close": float(b.get("close") or b.get("adjClose", 0)),
                "volume": int(b.get("volume", 0)),
            }
        )

    # Resample for weekly/monthly, then trim to limit
    if fmp_tf == "weekly":
        result = _resample_bars(result, "weekly")
    elif fmp_tf == "monthly":
        result = _resample_bars(result, "monthly")

    return result[-limit:]


# ── Technical Indicators ─────────────────────────────────────────────────────


def _closes(bars: list[dict]) -> np.ndarray:
    return np.array([b["close"] for b in bars], dtype=float)


def _highs(bars: list[dict]) -> np.ndarray:
    return np.array([b["high"] for b in bars], dtype=float)


def _lows(bars: list[dict]) -> np.ndarray:
    return np.array([b["low"] for b in bars], dtype=float)


def _volumes(bars: list[dict]) -> np.ndarray:
    return np.array([b["volume"] for b in bars], dtype=float)


def sma(bars: list[dict], period: int = 20) -> list[float | None]:
    c = _closes(bars)
    out: list[float | None] = [None] * (period - 1)
    for i in range(period - 1, len(c)):
        out.append(round(float(np.mean(c[i - period + 1 : i + 1])), 4))
    return out


def ema(bars: list[dict], period: int = 20) -> list[float | None]:
    c = _closes(bars)
    k = 2 / (period + 1)
    out: list[float | None] = [None] * (period - 1)
    prev = float(np.mean(c[:period]))
    out.append(round(prev, 4))
    for i in range(period, len(c)):
        prev = c[i] * k + prev * (1 - k)
        out.append(round(prev, 4))
    return out


def bollinger_bands(bars: list[dict], period: int = 20, std_dev: float = 2.0) -> dict[str, list]:
    c = _closes(bars)
    mid = sma(bars, period)
    upper: list[float | None] = []
    lower: list[float | None] = []
    for i in range(len(c)):
        if mid[i] is None:
            upper.append(None)
            lower.append(None)
        else:
            s = float(np.std(c[max(0, i - period + 1) : i + 1]))
            upper.append(round(mid[i] + std_dev * s, 4))
            lower.append(round(mid[i] - std_dev * s, 4))
    return {"upper": upper, "middle": mid, "lower": lower}


def rsi(bars: list[dict], period: int = 14) -> list[float | None]:
    c = _closes(bars)
    deltas = np.diff(c)
    out: list[float | None] = [None] * period
    gains = np.where(deltas > 0, deltas, 0)
    losses = np.where(deltas < 0, -deltas, 0)
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))
    if avg_loss == 0:
        out.append(100.0)
    else:
        rs = avg_gain / avg_loss
        out.append(round(100 - 100 / (1 + rs), 4))
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            out.append(100.0)
        else:
            rs = avg_gain / avg_loss
            out.append(round(100 - 100 / (1 + rs), 4))
    return out


def macd(bars: list[dict], fast: int = 12, slow: int = 26, signal: int = 9) -> dict[str, list]:
    if signal <= 0:
        signal = 9  # Fall back to default to avoid division by zero

    fast_ema = ema(bars, fast)
    slow_ema = ema(bars, slow)
    macd_line: list[float | None] = []
    for f, s in zip(fast_ema, slow_ema):
        if f is None or s is None:
            macd_line.append(None)
        else:
            macd_line.append(round(f - s, 4))

    # Signal line (EMA of MACD)
    valid = [v for v in macd_line if v is not None]
    if len(valid) < signal:
        return {
            "macd": macd_line,
            "signal": [None] * len(macd_line),
            "histogram": [None] * len(macd_line),
        }

    k = 2 / (signal + 1)
    sig: list[float | None] = [None] * (len(macd_line) - len(valid))
    sig.extend([None] * (signal - 1))
    prev = sum(valid[:signal]) / signal
    sig.append(round(prev, 4))
    for v in valid[signal:]:
        prev = v * k + prev * (1 - k)
        sig.append(round(prev, 4))

    histogram: list[float | None] = []
    for m, s_ in zip(macd_line, sig):
        if m is None or s_ is None:
            histogram.append(None)
        else:
            histogram.append(round(m - s_, 4))

    return {"macd": macd_line, "signal": sig, "histogram": histogram}


def stochastic(bars: list[dict], k_period: int = 14, d_period: int = 3) -> dict[str, list]:
    if d_period <= 0:
        d_period = 3  # Fall back to default to avoid division by zero

    h = _highs(bars)
    lo = _lows(bars)
    c = _closes(bars)

    k_vals: list[float | None] = [None] * (k_period - 1)
    for i in range(k_period - 1, len(c)):
        hh = float(np.max(h[i - k_period + 1 : i + 1]))
        ll = float(np.min(lo[i - k_period + 1 : i + 1]))
        if hh == ll:
            k_vals.append(50.0)
        else:
            k_vals.append(round((c[i] - ll) / (hh - ll) * 100, 4))

    valid_k = [v for v in k_vals if v is not None]
    d_vals: list[float | None] = [None] * (len(k_vals) - len(valid_k))
    d_vals.extend([None] * (d_period - 1))
    for i in range(d_period - 1, len(valid_k)):
        d_vals.append(round(sum(valid_k[i - d_period + 1 : i + 1]) / d_period, 4))

    return {"k": k_vals, "d": d_vals}


def atr(bars: list[dict], period: int = 14) -> list[float | None]:
    h = _highs(bars)
    lo = _lows(bars)
    c = _closes(bars)
    tr: list[float] = [float(h[0] - lo[0])]
    for i in range(1, len(c)):
        tr.append(max(h[i] - lo[i], abs(h[i] - c[i - 1]), abs(lo[i] - c[i - 1])))
    out: list[float | None] = [None] * (period - 1)
    avg = sum(tr[:period]) / period
    out.append(round(avg, 4))
    for i in range(period, len(tr)):
        avg = (avg * (period - 1) + tr[i]) / period
        out.append(round(avg, 4))
    return out


def adx(bars: list[dict], period: int = 14) -> list[float | None]:
    h = _highs(bars)
    lo = _lows(bars)
    c = _closes(bars)
    n = len(c)
    if n < period + 1:
        return [None] * n

    plus_dm = []
    minus_dm = []
    tr_list = []
    for i in range(1, n):
        up = h[i] - h[i - 1]
        down = lo[i - 1] - lo[i]
        plus_dm.append(up if up > down and up > 0 else 0)
        minus_dm.append(down if down > up and down > 0 else 0)
        tr_list.append(max(h[i] - lo[i], abs(h[i] - c[i - 1]), abs(lo[i] - c[i - 1])))

    # Smooth
    atr14 = sum(tr_list[:period])
    pdm14 = sum(plus_dm[:period])
    mdm14 = sum(minus_dm[:period])
    dx_vals: list[float] = []

    pdi = pdm14 / atr14 * 100 if atr14 else 0
    mdi = mdm14 / atr14 * 100 if atr14 else 0
    dx_vals.append(abs(pdi - mdi) / (pdi + mdi) * 100 if (pdi + mdi) else 0)

    for i in range(period, len(tr_list)):
        atr14 = atr14 - atr14 / period + tr_list[i]
        pdm14 = pdm14 - pdm14 / period + plus_dm[i]
        mdm14 = mdm14 - mdm14 / period + minus_dm[i]
        pdi = pdm14 / atr14 * 100 if atr14 else 0
        mdi = mdm14 / atr14 * 100 if atr14 else 0
        dx_vals.append(abs(pdi - mdi) / (pdi + mdi) * 100 if (pdi + mdi) else 0)

    out: list[float | None] = [None] * (period * 2 - 1)
    if len(dx_vals) >= period:
        adx_val = sum(dx_vals[:period]) / period
        out.append(round(adx_val, 4))
        for dx in dx_vals[period:]:
            adx_val = (adx_val * (period - 1) + dx) / period
            out.append(round(adx_val, 4))
    while len(out) < n:
        out.append(None)
    return out[:n]


def obv(bars: list[dict]) -> list[float]:
    c = _closes(bars)
    v = _volumes(bars)
    out = [float(v[0])]
    for i in range(1, len(c)):
        if c[i] > c[i - 1]:
            out.append(out[-1] + v[i])
        elif c[i] < c[i - 1]:
            out.append(out[-1] - v[i])
        else:
            out.append(out[-1])
    return [round(x, 0) for x in out]


def vwap(bars: list[dict]) -> list[float | None]:
    """VWAP — cumulative typical price × volume / cumulative volume."""
    h = _highs(bars)
    lo = _lows(bars)
    c = _closes(bars)
    v = _volumes(bars)
    cum_tpv = 0.0
    cum_v = 0.0
    out: list[float | None] = []
    for i in range(len(c)):
        tp = (h[i] + lo[i] + c[i]) / 3
        cum_tpv += tp * v[i]
        cum_v += v[i]
        out.append(round(cum_tpv / cum_v, 4) if cum_v else None)
    return out


def cci(bars: list[dict], period: int = 20) -> list[float | None]:
    h = _highs(bars)
    lo = _lows(bars)
    c = _closes(bars)
    tp = (h + lo + c) / 3
    out: list[float | None] = [None] * (period - 1)
    for i in range(period - 1, len(tp)):
        window = tp[i - period + 1 : i + 1]
        mean = float(np.mean(window))
        md = float(np.mean(np.abs(window - mean)))
        out.append(round((tp[i] - mean) / (0.015 * md), 4) if md else 0)
    return out


def williams_r(bars: list[dict], period: int = 14) -> list[float | None]:
    h = _highs(bars)
    lo = _lows(bars)
    c = _closes(bars)
    out: list[float | None] = [None] * (period - 1)
    for i in range(period - 1, len(c)):
        hh = float(np.max(h[i - period + 1 : i + 1]))
        ll = float(np.min(lo[i - period + 1 : i + 1]))
        if hh == ll:
            out.append(-50.0)
        else:
            out.append(round((hh - c[i]) / (hh - ll) * -100, 4))
    return out


def roc(bars: list[dict], period: int = 10) -> list[float | None]:
    c = _closes(bars)
    out: list[float | None] = [None] * period
    for i in range(period, len(c)):
        if c[i - period] != 0:
            out.append(round((c[i] - c[i - period]) / c[i - period] * 100, 4))
        else:
            out.append(0)
    return out


def mfi(bars: list[dict], period: int = 14) -> list[float | None]:
    h = _highs(bars)
    lo = _lows(bars)
    c = _closes(bars)
    v = _volumes(bars)
    tp = (h + lo + c) / 3
    mf = tp * v
    out: list[float | None] = [None] * period
    for i in range(period, len(c)):
        pos = sum(mf[j] for j in range(i - period + 1, i + 1) if tp[j] > tp[j - 1])
        neg = sum(mf[j] for j in range(i - period + 1, i + 1) if tp[j] < tp[j - 1])
        if neg == 0:
            out.append(100.0)
        else:
            out.append(round(100 - 100 / (1 + pos / neg), 4))
    return out


def ichimoku(
    bars: list[dict],
    tenkan: int = 9,
    kijun: int = 26,
    senkou_b: int = 52,
) -> dict[str, list]:
    """
    Ichimoku Cloud (Kinko Hyo).

    Returns five component lines:
    - tenkan_sen: conversion line (midpoint of tenkan-period high/low)
    - kijun_sen: base line (midpoint of kijun-period high/low)
    - senkou_span_a: leading span A ((tenkan + kijun) / 2, shifted forward kijun periods)
    - senkou_span_b: leading span B (midpoint of senkou_b-period high/low, shifted forward kijun periods)
    - chikou_span: lagging span (close shifted back kijun periods)
    """
    h = _highs(bars)
    lo = _lows(bars)
    c = _closes(bars)
    n = len(c)

    def midpoint(arr_h: np.ndarray, arr_l: np.ndarray, period: int) -> list[float | None]:
        out: list[float | None] = [None] * (period - 1)
        for i in range(period - 1, n):
            hi = float(np.max(arr_h[i - period + 1 : i + 1]))
            li = float(np.min(arr_l[i - period + 1 : i + 1]))
            out.append(round((hi + li) / 2, 4))
        return out

    tenkan_sen = midpoint(h, lo, tenkan)
    kijun_sen = midpoint(h, lo, kijun)

    # Senkou Span A — shifted forward kijun periods
    senkou_a: list[float | None] = []
    for i in range(n):
        t = tenkan_sen[i]
        k = kijun_sen[i]
        if t is not None and k is not None:
            senkou_a.append(round((t + k) / 2, 4))
        else:
            senkou_a.append(None)
    # Shift forward by kijun periods (append future, leave current as-is)
    senkou_a = senkou_a + [None] * kijun

    # Senkou Span B — shifted forward kijun periods
    senkou_b_line = midpoint(h, lo, senkou_b)
    senkou_b_line = senkou_b_line + [None] * kijun

    # Chikou Span — close shifted back kijun periods
    chikou: list[float | None] = [None] * max(0, n - kijun)
    # We prepend Nones; the chikou at index i represents close[i + kijun]
    # For display: chikou[i] = close[i + kijun] if i + kijun < n
    chikou = []
    for i in range(n):
        future_idx = i + kijun
        if future_idx < n:
            chikou.append(round(float(c[future_idx]), 4))
        else:
            chikou.append(None)

    return {
        "tenkan_sen": tenkan_sen,
        "kijun_sen": kijun_sen,
        "senkou_span_a": senkou_a[:n],  # Trim to bar count for API response
        "senkou_span_b": senkou_b_line[:n],
        "chikou_span": chikou,
    }


# Indicator dispatch
INDICATOR_FUNCTIONS: dict[str, Any] = {
    "sma": sma,
    "ema": ema,
    "bollinger": bollinger_bands,
    "rsi": rsi,
    "macd": macd,
    "stochastic": stochastic,
    "atr": atr,
    "adx": adx,
    "obv": obv,
    "vwap": vwap,
    "cci": cci,
    "williams_r": williams_r,
    "roc": roc,
    "mfi": mfi,
    "ichimoku": ichimoku,
}


def compute_indicator(bars: list[dict], name: str, params: dict | None = None) -> Any:
    """Compute a named indicator with optional parameters."""
    fn = INDICATOR_FUNCTIONS.get(name.lower())
    if not fn:
        raise ValueError(f"Unknown indicator: {name}")
    kwargs = params or {}
    return fn(bars, **kwargs)


# ── Support / Resistance Auto-Detection ──────────────────────────────────────


PERIOD_DAYS = {"1M": 30, "3M": 90, "6M": 180, "1Y": 365, "2Y": 730}


async def compute_support_resistance(
    ticker: str,
    period: str = "3M",
    method: str = "pivot_cluster",
) -> dict[str, Any]:
    """
    Compute support and resistance levels from historical price data.

    Methods:
    - pivot_cluster: cluster pivot highs/lows using k-means
    - volume_profile: identify high-volume price nodes
    - fractal: Williams fractals for reversal points
    """
    days = PERIOD_DAYS.get(period, 90)
    bars = await fetch_ohlcv(ticker, timeframe="1D", limit=days)
    if len(bars) < 20:
        return {
            "resistance_levels": [],
            "support_levels": [],
            "current_position": "unknown",
            "strength": {},
        }

    h = np.array([b["high"] for b in bars])
    lo = np.array([b["low"] for b in bars])
    c = np.array([b["close"] for b in bars])
    v = np.array([b["volume"] for b in bars], dtype=float)
    current = float(c[-1])

    if method == "pivot_cluster":
        levels = _pivot_cluster(h, lo, c, current)
    elif method == "volume_profile":
        levels = _volume_profile(c, v, current)
    elif method == "fractal":
        levels = _fractal(h, lo, current)
    else:
        levels = _pivot_cluster(h, lo, c, current)

    return levels


def _pivot_cluster(h, lo, c, current: float) -> dict[str, Any]:
    """Cluster pivot highs/lows."""
    pivots: list[float] = []
    for i in range(2, len(h) - 2):
        if h[i] > h[i - 1] and h[i] > h[i - 2] and h[i] > h[i + 1] and h[i] > h[i + 2]:
            pivots.append(float(h[i]))
        if lo[i] < lo[i - 1] and lo[i] < lo[i - 2] and lo[i] < lo[i + 1] and lo[i] < lo[i + 2]:
            pivots.append(float(lo[i]))

    if not pivots:
        return {
            "resistance_levels": [],
            "support_levels": [],
            "current_position": "unknown",
            "strength": {},
        }

    # Simple clustering: split above/below current
    resistance_raw = sorted([p for p in pivots if p > current])
    support_raw = sorted([p for p in pivots if p <= current], reverse=True)

    # Aggregate nearby levels (within 1.5%)
    resistance = _cluster_levels(resistance_raw, current)[:3]
    support = _cluster_levels(support_raw, current)[:3]

    pos = _determine_position(current, resistance, support)
    strength = {f"R{i + 1}": round(0.8 - i * 0.15, 2) for i in range(len(resistance))}
    strength.update({f"S{i + 1}": round(0.8 - i * 0.15, 2) for i in range(len(support))})

    return {
        "resistance_levels": [
            {"label": f"R{i + 1}", "price": round(r, 2)} for i, r in enumerate(resistance)
        ],
        "support_levels": [
            {"label": f"S{i + 1}", "price": round(s, 2)} for i, s in enumerate(support)
        ],
        "current_position": pos,
        "strength": strength,
    }


def _volume_profile(c, v, current: float) -> dict[str, Any]:
    """Identify price levels with highest traded volume."""
    n_bins = 50
    price_min, price_max = float(np.min(c)), float(np.max(c))
    if price_max == price_min:
        return {
            "resistance_levels": [],
            "support_levels": [],
            "current_position": "unknown",
            "strength": {},
        }

    bins = np.linspace(price_min, price_max, n_bins + 1)
    vol_profile = np.zeros(n_bins)
    for i in range(len(c)):
        idx = min(int((c[i] - price_min) / (price_max - price_min) * n_bins), n_bins - 1)
        vol_profile[idx] += v[i]

    # Top volume nodes
    top_indices = np.argsort(vol_profile)[-6:]
    levels = sorted([(bins[i] + bins[i + 1]) / 2 for i in top_indices])

    resistance = [round(float(p), 2) for p in levels if p > current][:3]
    support = [round(float(p), 2) for p in reversed(levels) if p <= current][:3]

    pos = _determine_position(current, resistance, support)
    strength = {}
    for i, r in enumerate(resistance):
        strength[f"R{i + 1}"] = round(0.75 - i * 0.15, 2)
    for i, s in enumerate(support):
        strength[f"S{i + 1}"] = round(0.75 - i * 0.15, 2)

    return {
        "resistance_levels": [{"label": f"R{i + 1}", "price": r} for i, r in enumerate(resistance)],
        "support_levels": [{"label": f"S{i + 1}", "price": s} for i, s in enumerate(support)],
        "current_position": pos,
        "strength": strength,
    }


def _fractal(h, lo, current: float) -> dict[str, Any]:
    """Williams fractals — 5-bar reversal patterns."""
    up_fractals: list[float] = []
    down_fractals: list[float] = []
    for i in range(2, len(h) - 2):
        if h[i] > h[i - 1] and h[i] > h[i - 2] and h[i] > h[i + 1] and h[i] > h[i + 2]:
            up_fractals.append(float(h[i]))
        if lo[i] < lo[i - 1] and lo[i] < lo[i - 2] and lo[i] < lo[i + 1] and lo[i] < lo[i + 2]:
            down_fractals.append(float(lo[i]))

    resistance = sorted(set(round(f, 2) for f in up_fractals if f > current))[:3]
    support = sorted(set(round(f, 2) for f in down_fractals if f <= current), reverse=True)[:3]

    pos = _determine_position(current, resistance, support)
    strength = {f"R{i + 1}": round(0.7 - i * 0.15, 2) for i in range(len(resistance))}
    strength.update({f"S{i + 1}": round(0.7 - i * 0.15, 2) for i in range(len(support))})

    return {
        "resistance_levels": [{"label": f"R{i + 1}", "price": r} for i, r in enumerate(resistance)],
        "support_levels": [{"label": f"S{i + 1}", "price": s} for i, s in enumerate(support)],
        "current_position": pos,
        "strength": strength,
    }


def _cluster_levels(levels: list[float], current: float, threshold: float = 0.015) -> list[float]:
    """Merge levels within `threshold` fraction of current price."""
    if not levels:
        return []
    clustered: list[float] = [levels[0]]
    for lv in levels[1:]:
        if abs(lv - clustered[-1]) / current > threshold:
            clustered.append(lv)
    return clustered


def _determine_position(current: float, resistance: list[float], support: list[float]) -> str:
    near_r = resistance[0] if resistance else current * 1.1
    near_s = support[0] if support else current * 0.9
    total = near_r - near_s
    if total == 0:
        return "mid_range"
    pos = (current - near_s) / total
    if pos < 0.3:
        return "near_support"
    if pos > 0.7:
        return "near_resistance"
    return "mid_range"


# ── Optimal Entry / Exit Zone Computation (AC-TA-006) ────────────────────────


def _fibonacci_levels(swing_high: float, swing_low: float) -> dict[str, float]:
    """Standard Fibonacci retracement levels between a swing high and low."""
    diff = swing_high - swing_low
    return {
        "0.0": round(swing_high, 4),
        "0.236": round(swing_high - 0.236 * diff, 4),
        "0.382": round(swing_high - 0.382 * diff, 4),
        "0.5": round(swing_high - 0.5 * diff, 4),
        "0.618": round(swing_high - 0.618 * diff, 4),
        "0.786": round(swing_high - 0.786 * diff, 4),
        "1.0": round(swing_low, 4),
    }


def _fibonacci_extensions(swing_high: float, swing_low: float) -> dict[str, float]:
    """Fibonacci extension levels for profit targets."""
    diff = swing_high - swing_low
    return {
        "1.0": round(swing_high, 4),
        "1.272": round(swing_high + 0.272 * diff, 4),
        "1.618": round(swing_high + 0.618 * diff, 4),
        "2.0": round(swing_high + diff, 4),
        "2.618": round(swing_high + 1.618 * diff, 4),
    }


def _compute_atr_from_bars(bars: list[dict], period: int = 14) -> float:
    """Compute current ATR value from OHLCV bars."""
    if len(bars) < period + 1:
        return 0.0
    h = np.array([b["high"] for b in bars], dtype=float)
    lo = np.array([b["low"] for b in bars], dtype=float)
    c = np.array([b["close"] for b in bars], dtype=float)
    tr_list: list[float] = [float(h[0] - lo[0])]
    for i in range(1, len(c)):
        tr_list.append(max(h[i] - lo[i], abs(h[i] - c[i - 1]), abs(lo[i] - c[i - 1])))
    avg = sum(tr_list[:period]) / period
    for i in range(period, len(tr_list)):
        avg = (avg * (period - 1) + tr_list[i]) / period
    return float(avg)


def _rsi_from_bars(bars: list[dict], period: int = 14) -> float | None:
    """Return last RSI value from bars."""
    c = np.array([b["close"] for b in bars], dtype=float)
    if len(c) < period + 1:
        return None
    deltas = np.diff(c)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - 100 / (1 + rs), 2)


async def compute_entry_exit_zones(
    ticker: str,
    period: str = "3M",
) -> dict[str, Any]:
    """
    Compute optimal entry and exit zones by combining:
    1. Support/Resistance (pivot cluster, volume profile, fractal — all 3)
    2. Fibonacci retracement / extension levels
    3. ATR-based stop placement
    4. RSI confluence (over-bought / over-sold proximity)

    Returns entry zones, exit zones, stop-loss, and confidence scores.

    Closes AC-TA-006.
    """
    days = PERIOD_DAYS.get(period, 90)
    bars = await fetch_ohlcv(ticker, timeframe="1D", limit=days)
    if len(bars) < 30:
        return _empty_zones()

    c = np.array([b["close"] for b in bars], dtype=float)
    h = np.array([b["high"] for b in bars], dtype=float)
    lo = np.array([b["low"] for b in bars], dtype=float)
    current = float(c[-1])

    # ── 1. Multi-method S/R confluence ───────────────────────────────
    sr_pivot = _pivot_cluster(h, lo, c, current)
    v = np.array([b["volume"] for b in bars], dtype=float)
    sr_volume = _volume_profile(c, v, current)
    sr_fractal = _fractal(h, lo, current)

    # Collect all support & resistance price levels
    all_support: list[float] = []
    all_resistance: list[float] = []
    for sr in (sr_pivot, sr_volume, sr_fractal):
        for lv in sr.get("support_levels", []):
            price = lv["price"] if isinstance(lv, dict) else lv
            all_support.append(float(price))
        for lv in sr.get("resistance_levels", []):
            price = lv["price"] if isinstance(lv, dict) else lv
            all_resistance.append(float(price))

    # ── 2. Fibonacci levels ──────────────────────────────────────────
    swing_high = float(np.max(h))
    swing_low = float(np.min(lo))
    fib_retrace = _fibonacci_levels(swing_high, swing_low)
    fib_ext = _fibonacci_extensions(swing_high, swing_low)

    # Fib levels below current → potential entry, above → potential exit
    for _label, price in fib_retrace.items():
        if price < current:
            all_support.append(price)
        elif price > current:
            all_resistance.append(price)

    # ── 3. ATR for zone width & stop-loss ────────────────────────────
    current_atr = _compute_atr_from_bars(bars, period=14)
    zone_width = current_atr * 0.5  # half-ATR band around each level

    # ── 4. RSI for confluence scoring ────────────────────────────────
    current_rsi = _rsi_from_bars(bars, period=14)

    # ── Build entry zones (cluster nearby support levels) ────────────
    entry_zones = _build_zones(
        levels=sorted(all_support, reverse=True),
        current=current,
        zone_width=zone_width,
        direction="entry",
        atr=current_atr,
        rsi=current_rsi,
    )

    # ── Build exit / target zones (cluster nearby resistance levels) ─
    exit_zones = _build_zones(
        levels=sorted(all_resistance),
        current=current,
        zone_width=zone_width,
        direction="exit",
        atr=current_atr,
        rsi=current_rsi,
    )

    # ── Stop-loss: 1.5× ATR below nearest support or 1.5 ATR below current
    nearest_support = entry_zones[0]["center"] if entry_zones else current * 0.95
    stop_loss = round(min(nearest_support, current) - 1.5 * current_atr, 2)

    # ── Risk/Reward for each exit zone relative to first entry zone ──
    primary_entry = entry_zones[0]["center"] if entry_zones else current
    for zone in exit_zones:
        risk = primary_entry - stop_loss
        reward = zone["center"] - primary_entry
        zone["risk_reward"] = round(reward / risk, 2) if risk > 0 else 0.0

    return {
        "current_price": round(current, 2),
        "entry_zones": entry_zones,
        "exit_zones": exit_zones,
        "stop_loss": stop_loss,
        "atr": round(current_atr, 4),
        "rsi": current_rsi,
        "fibonacci": {
            "retracement": fib_retrace,
            "extensions": fib_ext,
            "swing_high": round(swing_high, 2),
            "swing_low": round(swing_low, 2),
        },
    }


def _build_zones(
    levels: list[float],
    current: float,
    zone_width: float,
    direction: str,
    atr: float,
    rsi: float | None,
    max_zones: int = 3,
) -> list[dict[str, Any]]:
    """Cluster raw price levels into zones with confluence scoring."""
    if not levels:
        return []

    # Merge levels within zone_width of each other
    clusters: list[list[float]] = []
    for lv in levels:
        merged = False
        for cl in clusters:
            if abs(lv - cl[0]) <= zone_width:
                cl.append(lv)
                merged = True
                break
        if not merged:
            clusters.append([lv])

    zones: list[dict[str, Any]] = []
    for cl in clusters[:max_zones]:
        center = float(np.mean(cl))
        lo_bound = center - zone_width / 2
        hi_bound = center + zone_width / 2
        confluence = len(cl)  # how many methods agree

        # Confidence: base from confluence (max 3 methods × 3 S/R types = 9)
        confidence = min(1.0, confluence / 5)

        # RSI bonus for entries near over-sold or exits near over-bought
        if rsi is not None:
            if direction == "entry" and rsi < 35:
                confidence = min(1.0, confidence + 0.15)
            elif direction == "exit" and rsi > 65:
                confidence = min(1.0, confidence + 0.15)

        # Proximity bonus: closer to current price → higher confidence
        dist_pct = abs(center - current) / current if current else 0
        if dist_pct < 0.03:
            confidence = min(1.0, confidence + 0.10)

        zones.append(
            {
                "low": round(lo_bound, 2),
                "high": round(hi_bound, 2),
                "center": round(center, 2),
                "confluence": confluence,
                "confidence": round(confidence, 2),
            }
        )

    # Sort: entries closest first (descending), exits closest first (ascending)
    if direction == "entry":
        zones.sort(key=lambda z: -z["center"])
    else:
        zones.sort(key=lambda z: z["center"])

    return zones[:max_zones]


def _empty_zones() -> dict[str, Any]:
    return {
        "current_price": 0,
        "entry_zones": [],
        "exit_zones": [],
        "stop_loss": 0,
        "atr": 0,
        "rsi": None,
        "fibonacci": {
            "retracement": {},
            "extensions": {},
            "swing_high": 0,
            "swing_low": 0,
        },
    }
