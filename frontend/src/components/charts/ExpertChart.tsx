/**
 * ExpertChart — TradingView Lightweight Charts candlestick + indicators.
 *
 * Features (K.3):
 *  - Candlestick / OHLC chart
 *  - Indicator selector panel (MA, EMA, RSI, MACD, Bollinger Bands)
 *  - Multi-timeframe selector (1m, 5m, 15m, 1h, 4h, 1D, 1W, 1M)
 *  - Volume overlay histogram
 *
 * Dynamically imports `lightweight-charts` to keep the initial bundle small.
 *
 * Phase K.3
 */
"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";

/* ── Types ────────────────────────────────────────────────────────────────── */

export interface OHLCVDataPoint {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

type ExpertTimeframe = "1m" | "5m" | "15m" | "1h" | "4h" | "1D" | "1W" | "1M";

interface IndicatorConfig {
  key: string;
  label: string;
  overlay: boolean;
  defaultParams: Record<string, number>;
  color: string;
}

const EXPERT_TIMEFRAMES: { value: ExpertTimeframe; label: string }[] = [
  { value: "1m", label: "1m" },
  { value: "5m", label: "5m" },
  { value: "15m", label: "15m" },
  { value: "1h", label: "1H" },
  { value: "4h", label: "4H" },
  { value: "1D", label: "1D" },
  { value: "1W", label: "1W" },
  { value: "1M", label: "1M" },
];

const INDICATORS: IndicatorConfig[] = [
  { key: "sma", label: "SMA", overlay: true, defaultParams: { period: 20 }, color: "#3b82f6" },
  { key: "ema", label: "EMA", overlay: true, defaultParams: { period: 20 }, color: "#f59e0b" },
  { key: "bollinger", label: "Bollinger Bands", overlay: true, defaultParams: { period: 20, std_dev: 2 }, color: "#8b5cf6" },
  { key: "rsi", label: "RSI", overlay: false, defaultParams: { period: 14 }, color: "#8b5cf6" },
  { key: "macd", label: "MACD", overlay: false, defaultParams: { fast: 12, slow: 26, signal: 9 }, color: "#3b82f6" },
];

export interface ExpertChartProps {
  /** OHLCV data points */
  data: OHLCVDataPoint[];
  /** Ticker symbol */
  ticker: string;
  /** Current timeframe */
  timeframe?: ExpertTimeframe;
  /** Timeframe change callback */
  onTimeframeChange?: (tf: ExpertTimeframe) => void;
  /** Chart height in px */
  height?: number;
  /** CSS class */
  className?: string;
}

/* ── Helpers ──────────────────────────────────────────────────────────────── */

function formatPrice(v: number): string {
  const n = Number(v) || 0;
  return n.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function formatVolume(v: number): string {
  const n = Number(v) || 0;
  if (n >= 1e9) return `${(n / 1e9).toFixed(2)}B`;
  if (n >= 1e6) return `${(n / 1e6).toFixed(2)}M`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(1)}K`;
  return n.toString();
}

/* ── SMA / EMA computation (client-side) ─────────────────────────────────── */

function computeSMA(closes: number[], period: number): (number | null)[] {
  const result: (number | null)[] = [];
  for (let i = 0; i < closes.length; i++) {
    if (i < period - 1) {
      result.push(null);
    } else {
      const slice = closes.slice(i - period + 1, i + 1);
      result.push(slice.reduce((a, b) => a + b, 0) / period);
    }
  }
  return result;
}

function computeEMA(closes: number[], period: number): (number | null)[] {
  const result: (number | null)[] = [];
  const k = 2 / (period + 1);
  let ema: number | null = null;
  for (let i = 0; i < closes.length; i++) {
    if (i < period - 1) {
      result.push(null);
    } else if (ema === null) {
      ema = closes.slice(0, period).reduce((a, b) => a + b, 0) / period;
      result.push(ema);
    } else {
      ema = closes[i]! * k + ema * (1 - k);
      result.push(ema);
    }
  }
  return result;
}

/* ── Component ───────────────────────────────────────────────────────────── */

export function ExpertChart({
  data,
  ticker,
  timeframe: controlledTf,
  onTimeframeChange,
  height = 500,
  className,
}: ExpertChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<any>(null);
  const [timeframe, setTimeframe] = useState<ExpertTimeframe>(controlledTf ?? "1D");
  const [activeIndicators, setActiveIndicators] = useState<string[]>([]);
  const [showIndicatorPanel, setShowIndicatorPanel] = useState(false);
  const [legend, setLegend] = useState({
    open: 0,
    high: 0,
    low: 0,
    close: 0,
    volume: 0,
    date: "",
  });

  const currentTf = controlledTf ?? timeframe;

  const handleTimeframeChange = useCallback(
    (tf: ExpertTimeframe) => {
      if (onTimeframeChange) {
        onTimeframeChange(tf);
      } else {
        setTimeframe(tf);
      }
    },
    [onTimeframeChange],
  );

  const toggleIndicator = useCallback((key: string) => {
    setActiveIndicators((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key],
    );
  }, []);

  /* ── Compute overlay indicator data ── */
  const overlayData = useMemo(() => {
    const closes = data.map((d) => d.close);
    const result: Record<string, (number | null)[]> = {};
    for (const key of activeIndicators) {
      const cfg = INDICATORS.find((i) => i.key === key);
      if (!cfg || !cfg.overlay) continue;
      if (key === "sma") {
        result.sma = computeSMA(closes, cfg.defaultParams.period ?? 20);
      } else if (key === "ema") {
        result.ema = computeEMA(closes, cfg.defaultParams.period ?? 20);
      } else if (key === "bollinger") {
        const period = cfg.defaultParams.period ?? 20;
        const stdDev = cfg.defaultParams.std_dev ?? 2;
        const sma = computeSMA(closes, period);
        const upper: (number | null)[] = [];
        const lower: (number | null)[] = [];
        for (let i = 0; i < closes.length; i++) {
          if (sma[i] === null) {
            upper.push(null);
            lower.push(null);
          } else {
            const slice = closes.slice(Math.max(0, i - period + 1), i + 1);
            const mean = sma[i]!;
            const variance = slice.reduce((s, v) => s + (v - mean) ** 2, 0) / slice.length;
            const std = Math.sqrt(variance);
            upper.push(mean + stdDev * std);
            lower.push(mean - stdDev * std);
          }
        }
        result.bollinger_upper = upper;
        result.bollinger_middle = sma;
        result.bollinger_lower = lower;
      }
    }
    return result;
  }, [data, activeIndicators]);

  /* ── Chart rendering with lightweight-charts ── */
  useEffect(() => {
    if (!containerRef.current || !data.length) return;

    let chart: any;
    let cancelled = false;

    const initChart = async () => {
      const lc = await import("lightweight-charts");
      if (cancelled || !containerRef.current) return;

      const el = containerRef.current;

      // Detect dark mode
      const isDark = document.documentElement.classList.contains("dark");
      const bg = isDark ? "#09090b" : "#ffffff";
      const text = isDark ? "#d4d4d8" : "#27272a";
      const grid = isDark ? "rgba(255,255,255,0.03)" : "rgba(0,0,0,0.03)";
      const border = isDark ? "#27272a" : "#e4e4e7";

      chart = lc.createChart(el, {
        width: el.clientWidth,
        height,
        layout: {
          background: { type: lc.ColorType.Solid, color: bg },
          textColor: text,
          fontFamily: "'Inter', system-ui, sans-serif",
          fontSize: 12,
        },
        grid: {
          vertLines: { color: grid },
          horzLines: { color: grid },
        },
        crosshair: {
          mode: lc.CrosshairMode.Normal,
        },
        rightPriceScale: {
          borderColor: border,
          scaleMargins: { top: 0.08, bottom: 0.2 },
        },
        timeScale: {
          borderColor: border,
          timeVisible: true,
          secondsVisible: false,
        },
        handleScroll: { vertTouchDrag: true },
        handleScale: { pinch: true, mouseWheel: true, axisPressedMouseMove: true },
      });
      chartRef.current = chart;

      // Candlestick series
      const candleSeries = chart.addSeries(lc.CandlestickSeries, {
        upColor: "#22c55e",
        downColor: "#ef4444",
        borderUpColor: "#22c55e",
        borderDownColor: "#ef4444",
        wickUpColor: "#22c55e",
        wickDownColor: "#ef4444",
      });

      const candleData = data.map((d) => ({
        time: (d.date.length === 10 ? d.date : d.date.replace(" ", "T")) as any,
        open: d.open,
        high: d.high,
        low: d.low,
        close: d.close,
      }));
      candleSeries.setData(candleData);

      // Volume histogram
      const volumeSeries = chart.addSeries(lc.HistogramSeries, {
        priceFormat: { type: "volume" },
        priceScaleId: "volume",
      });
      chart.priceScale("volume").applyOptions({
        scaleMargins: { top: 0.85, bottom: 0 },
      });
      volumeSeries.setData(
        data.map((d) => ({
          time: (d.date.length === 10 ? d.date : d.date.replace(" ", "T")) as any,
          value: d.volume ?? 0,
          color: d.close >= d.open
            ? "rgba(34,197,94,0.3)"
            : "rgba(239,68,68,0.3)",
        })),
      );

      // Overlay indicators
      for (const [lineKey, lineData] of Object.entries(overlayData)) {
        const cfg = INDICATORS.find((ind) =>
          lineKey.startsWith(ind.key),
        );
        let color = cfg?.color ?? "#3b82f6";
        if (lineKey === "bollinger_upper" || lineKey === "bollinger_lower") {
          color = "rgba(139,92,246,0.5)";
        }
        const lineSeries = chart.addSeries(lc.LineSeries, {
          color,
          lineWidth: lineKey.includes("bollinger") ? 1 : 2,
          lineStyle: lineKey.includes("bollinger")
            ? lc.LineStyle.Dashed
            : lc.LineStyle.Solid,
          crosshairMarkerVisible: false,
          lastValueVisible: false,
          priceLineVisible: false,
        });
        const mapped = lineData
          .map((v: number | null, i: number) => {
            if (v === null || !data[i]) return null;
            return {
              time: (data[i]!.date.length === 10 ? data[i]!.date : data[i]!.date.replace(" ", "T")) as any,
              value: v,
            };
          })
          .filter(Boolean);
        lineSeries.setData(mapped);
      }

      // Crosshair legend
      chart.subscribeCrosshairMove((param: any) => {
        if (!param.time || !param.seriesData.size) return;
        const candle = param.seriesData.get(candleSeries);
        const vol = param.seriesData.get(volumeSeries);
        if (candle) {
          setLegend({
            open: candle.open ?? 0,
            high: candle.high ?? 0,
            low: candle.low ?? 0,
            close: candle.close ?? 0,
            volume: vol?.value ?? 0,
            date: String(param.time),
          });
        }
      });

      chart.timeScale().fitContent();

      // Resize observer
      const ro = new ResizeObserver(() => {
        if (!containerRef.current) return;
        const { width } = containerRef.current.getBoundingClientRect();
        chart.applyOptions({ width, height });
      });
      ro.observe(el);

      // Init legend
      if (data.length > 0) {
        const last = data[data.length - 1]!;
        setLegend({
          open: last.open,
          high: last.high,
          low: last.low,
          close: last.close,
          volume: last.volume ?? 0,
          date: last.date,
        });
      }

      // Cleanup function stored for teardown
      (chart as any).__ro = ro;
    };

    initChart();

    return () => {
      cancelled = true;
      if (chart) {
        (chart as any).__ro?.disconnect();
        chart.remove();
        chartRef.current = null;
      }
    };
  }, [data, ticker, height, overlayData]);

  if (!data.length) {
    return (
      <div className={`flex items-center justify-center h-64 text-muted-foreground ${className ?? ""}`}>
        No chart data available
      </div>
    );
  }

  const lastBar = data[data.length - 1]!;
  const prevBar = data.length >= 2 ? data[data.length - 2]! : lastBar;
  const isUp = lastBar.close >= prevBar.close;

  return (
    <div className={`flex flex-col bg-card rounded-xl border border-border overflow-hidden ${className ?? ""}`}>
      {/* ── Top bar: OHLCV legend + timeframe selector ── */}
      <div className="flex items-center justify-between px-4 py-2 border-b border-border bg-card/50 overflow-x-auto">
        {/* OHLCV legend */}
        <div className="flex items-center gap-3 text-xs shrink-0">
          <span className="font-bold text-sm">{ticker}</span>
          <div className="flex items-center gap-1.5">
            <span className="text-muted-foreground">O</span>
            <span className="tabular-nums">{formatPrice(legend.open)}</span>
            <span className="text-muted-foreground">H</span>
            <span className="tabular-nums">{formatPrice(legend.high)}</span>
            <span className="text-muted-foreground">L</span>
            <span className="tabular-nums">{formatPrice(legend.low)}</span>
            <span className="text-muted-foreground">C</span>
            <span className={`tabular-nums font-semibold ${isUp ? "text-green-500" : "text-red-500"}`}>
              {formatPrice(legend.close)}
            </span>
          </div>
          {legend.volume > 0 && (
            <>
              <div className="h-3 w-px bg-border" />
              <span className="text-muted-foreground">Vol</span>
              <span className="tabular-nums">{formatVolume(legend.volume)}</span>
            </>
          )}
        </div>

        {/* Timeframe + indicator toggle */}
        <div className="flex items-center gap-2 shrink-0">
          <div className="flex items-center gap-0.5 bg-muted/50 rounded-lg p-0.5">
            {EXPERT_TIMEFRAMES.map((tf) => (
              <button
                key={tf.value}
                onClick={() => handleTimeframeChange(tf.value)}
                className={`px-2 py-1 text-xs font-medium rounded-md transition-colors ${
                  currentTf === tf.value
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {tf.label}
              </button>
            ))}
          </div>

          <button
            onClick={() => setShowIndicatorPanel(!showIndicatorPanel)}
            className={`px-2.5 py-1.5 text-xs font-medium rounded-md border transition-colors ${
              showIndicatorPanel
                ? "bg-primary text-primary-foreground border-primary"
                : "bg-card text-muted-foreground border-border hover:text-foreground hover:bg-muted"
            }`}
          >
            📐 Indicators
          </button>
        </div>
      </div>

      {/* ── Indicator selector panel ── */}
      {showIndicatorPanel && (
        <div className="flex items-center gap-2 px-4 py-2 border-b border-border bg-muted/30 overflow-x-auto">
          {INDICATORS.map((ind) => {
            const isActive = activeIndicators.includes(ind.key);
            return (
              <button
                key={ind.key}
                onClick={() => toggleIndicator(ind.key)}
                className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md border transition-colors whitespace-nowrap ${
                  isActive
                    ? "border-primary/50 bg-primary/10 text-foreground"
                    : "border-border bg-card text-muted-foreground hover:text-foreground hover:bg-muted"
                }`}
              >
                <span
                  className="w-2 h-2 rounded-full shrink-0"
                  style={{ backgroundColor: ind.color }}
                />
                {ind.label}
                {isActive && (
                  <span className="text-[10px] text-muted-foreground">
                    ({Object.values(ind.defaultParams).join(",")})
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}

      {/* ── Chart container ── */}
      <div ref={containerRef} className="w-full" style={{ height: `${height}px` }} />
    </div>
  );
}
