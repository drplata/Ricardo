/**
 * ExpertChartKline — KLineChart-powered expert chart with native drawing overlays.
 *
 * Uses klinecharts v9 `init()` / `createIndicator()` / `createOverlay()` APIs
 * directly, providing a TradingView-like experience with built-in drawing tools.
 *
 * This is the KLineChart alternative to ExpertChart (which uses LWC).
 * Activated via ChartModeContext when mode is "expert" and user opts in to
 * the KLineChart engine (future feature flag).
 *
 * Batch 5a/5b deliverable.
 */
"use client";

import { useEffect, useRef, useCallback, useState } from "react";
import type { Chart } from "klinecharts";
import { getKLineTheme, CHART_COLORS } from "./chartTheme";

/* ── Types ────────────────────────────────────────────────────────────────── */

export interface KLineDataPoint {
  timestamp: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

export interface ExpertChartKlineProps {
  data: KLineDataPoint[];
  ticker: string;
  height?: number;
  isDark?: boolean;
  className?: string;
  /** Indicators to create on mount (e.g., ["MA", "VOL", "MACD"]) */
  defaultIndicators?: string[];
}

/* ── Top 20 indicators supported by KLineChart ───────────────────────────── */

export const KLINE_INDICATORS = [
  { key: "MA", label: "Moving Average", pane: "candle_pane" },
  { key: "EMA", label: "Exponential MA", pane: "candle_pane" },
  { key: "SMA", label: "Simple MA", pane: "candle_pane" },
  { key: "BOLL", label: "Bollinger Bands", pane: "candle_pane" },
  { key: "SAR", label: "Parabolic SAR", pane: "candle_pane" },
  { key: "VOL", label: "Volume", pane: "new" },
  { key: "MACD", label: "MACD", pane: "new" },
  { key: "RSI", label: "RSI", pane: "new" },
  { key: "KDJ", label: "KDJ Stochastic", pane: "new" },
  { key: "WR", label: "Williams %R", pane: "new" },
  { key: "OBV", label: "On Balance Volume", pane: "new" },
  { key: "DMI", label: "DMI / ADX", pane: "new" },
  { key: "CCI", label: "CCI", pane: "new" },
  { key: "ROC", label: "Rate of Change", pane: "new" },
  { key: "MTM", label: "Momentum", pane: "new" },
  { key: "EMV", label: "Ease of Movement", pane: "new" },
  { key: "VR", label: "Volume Ratio", pane: "new" },
  { key: "TRIX", label: "TRIX", pane: "new" },
  { key: "CR", label: "CR", pane: "new" },
  { key: "PSY", label: "Psychological Line", pane: "new" },
] as const;

/* ── Drawing overlay types (KLineChart native) ───────────────────────────── */

export const KLINE_OVERLAY_TOOLS = [
  { key: "horizontalStraightLine", label: "Horizontal Line", icon: "─" },
  { key: "verticalStraightLine", label: "Vertical Line", icon: "│" },
  { key: "straightLine", label: "Trend Line", icon: "╱" },
  { key: "rayLine", label: "Ray", icon: "→" },
  { key: "segment", label: "Segment", icon: "—" },
  { key: "horizontalRayLine", label: "Horizontal Ray", icon: "⟶" },
  { key: "parallelStraightLine", label: "Parallel Channel", icon: "═" },
  { key: "priceLine", label: "Price Line", icon: "$" },
  { key: "fibonacciLine", label: "Fibonacci", icon: "𝜑" },
  { key: "rect", label: "Rectangle", icon: "▭" },
  { key: "circle", label: "Circle", icon: "○" },
  { key: "arc", label: "Arc", icon: "⌒" },
  { key: "simpleAnnotation", label: "Annotation", icon: "T" },
  { key: "simpleTag", label: "Tag", icon: "🏷" },
  { key: "weakMagnet", label: "Weak Magnet", icon: "🧲" },
  { key: "strongMagnet", label: "Strong Magnet", icon: "🧲" },
] as const;

/* ── Component ────────────────────────────────────────────────────────────── */

export function ExpertChartKline({
  data,
  ticker,
  height = 450,
  isDark = false,
  className = "",
  defaultIndicators = ["MA", "VOL"],
}: ExpertChartKlineProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<Chart | null>(null);
  const [activeIndicators, setActiveIndicators] = useState<string[]>(defaultIndicators);
  const [activeOverlay, setActiveOverlay] = useState<string | null>(null);

  /* ── Initialize chart ───────────────────────────────────────────────── */
  useEffect(() => {
    let chart: Chart | null = null;

    async function initChart() {
      if (!containerRef.current) return;

      const klinecharts = await import("klinecharts");
      const { init } = klinecharts;

      // Dispose previous instance
      if (chartRef.current) {
        klinecharts.dispose(containerRef.current);
        chartRef.current = null;
      }

      chart = init(containerRef.current, {
        styles: getKLineTheme(isDark),
      });
      chartRef.current = chart;

      if (!chart) return;

      // Apply data
      const klineData = data.map((d) => ({
        timestamp: d.timestamp,
        open: d.open,
        high: d.high,
        low: d.low,
        close: d.close,
        volume: d.volume ?? 0,
      }));
      chart.applyNewData(klineData);

      // Add default indicators
      for (const ind of defaultIndicators) {
        const def = KLINE_INDICATORS.find((i) => i.key === ind);
        if (def) {
          chart.createIndicator({ name: ind }, def.pane === "candle_pane", { id: def.pane === "candle_pane" ? "candle_pane" : undefined });
        }
      }
    }

    initChart();

    const node = containerRef.current;
    return () => {
      if (node && chartRef.current) {
        import("klinecharts").then((kc) => {
          kc.dispose(node);
        }).catch(() => {});
        chartRef.current = null;
      }
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ticker, isDark]);

  /* ── Update data when it changes ────────────────────────────────────── */
  useEffect(() => {
    if (chartRef.current && data.length > 0) {
      const klineData = data.map((d) => ({
        timestamp: d.timestamp,
        open: d.open,
        high: d.high,
        low: d.low,
        close: d.close,
        volume: d.volume ?? 0,
      }));
      chartRef.current.applyNewData(klineData);
    }
  }, [data]);

  /* ── Indicator management ───────────────────────────────────────────── */
  const toggleIndicator = useCallback((key: string) => {
    const chart = chartRef.current;
    if (!chart) return;

    setActiveIndicators((prev) => {
      if (prev.includes(key)) {
        // Remove indicator
        chart.removeIndicator(key);
        return prev.filter((k) => k !== key);
      }
      // Add indicator
      const def = KLINE_INDICATORS.find((i) => i.key === key);
      if (def) {
        chart.createIndicator({ name: key }, def.pane === "candle_pane", { id: def.pane === "candle_pane" ? "candle_pane" : undefined });
      }
      return [...prev, key];
    });
  }, []);

  /* ── Overlay (drawing) management ───────────────────────────────────── */
  const activateOverlay = useCallback((overlayKey: string) => {
    const chart = chartRef.current;
    if (!chart) return;
    setActiveOverlay(overlayKey);
    chart.createOverlay({ name: overlayKey });
  }, []);

  const removeAllOverlays = useCallback(() => {
    const chart = chartRef.current;
    if (!chart) return;
    chart.removeOverlay();
    setActiveOverlay(null);
  }, []);

  return (
    <div className={`flex flex-col gap-0 ${className}`}>
      {/* ── Indicator + Drawing toolbar ──────────────────────────────── */}
      <div className="flex flex-wrap items-center gap-1.5 px-2 py-1.5 bg-card border border-border rounded-t-xl text-xs">
        {/* Indicators */}
        <span className="text-muted-foreground font-medium mr-1">Indicators:</span>
        {KLINE_INDICATORS.slice(0, 10).map((ind) => (
          <button
            key={ind.key}
            onClick={() => toggleIndicator(ind.key)}
            className={`px-2 py-0.5 rounded transition-colors ${
              activeIndicators.includes(ind.key)
                ? "bg-primary text-primary-foreground"
                : "bg-muted/50 text-muted-foreground hover:text-foreground"
            }`}
            title={ind.label}
          >
            {ind.key}
          </button>
        ))}

        <div className="h-4 w-px bg-border mx-1" />

        {/* Drawing overlays */}
        <span className="text-muted-foreground font-medium mr-1">Draw:</span>
        {KLINE_OVERLAY_TOOLS.slice(0, 8).map((tool) => (
          <button
            key={tool.key}
            onClick={() => activateOverlay(tool.key)}
            className={`px-1.5 py-0.5 rounded transition-colors ${
              activeOverlay === tool.key
                ? "bg-purple-500 text-white"
                : "bg-muted/50 text-muted-foreground hover:text-foreground"
            }`}
            title={tool.label}
          >
            {tool.icon}
          </button>
        ))}

        {activeOverlay && (
          <button
            onClick={removeAllOverlays}
            className="px-2 py-0.5 rounded bg-red-500/10 text-red-500 hover:bg-red-500/20"
          >
            Clear
          </button>
        )}
      </div>

      {/* ── Chart container ───────────────────────────────────────── */}
      <div
        ref={containerRef}
        className="w-full border border-t-0 border-border rounded-b-xl"
        style={{ height }}
      />

      {/* ── Desktop disclaimer ────────────────────────────────────── */}
      <p className="text-[10px] text-muted-foreground text-center mt-1 opacity-60">
        Expert chart powered by KLineChart — optimized for desktop. Drawing tools use device coordinates.
      </p>
    </div>
  );
}
