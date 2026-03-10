/**
 * SimpleChart — clean gradient area chart for the "Simple" chart mode.
 *
 * Features (K.2):
 *  - Green gradient when positive, red when negative
 *  - Optional benchmark overlay (e.g. SPY)
 *  - Clean, minimal UI — no indicators, no drawing tools
 *  - Crosshair with price + change tooltip
 *
 * Phase K.2
 */
"use client";

import { useEffect, useRef, useState, useMemo } from "react";
import {
  createChart,
  AreaSeries,
  LineSeries,
  type IChartApi,
  type ISeriesApi,
  ColorType,
  CrosshairMode,
  LineStyle,
  type Time,
} from "lightweight-charts";
import { cn } from "@/lib/utils";
import type { OHLCVBar, Timeframe } from "./types";
import { TIMEFRAMES } from "./types";

/* ── Helpers ─────────────────────────────────────────────────────────────── */

function barToTime(date: string): Time {
  if (date.length === 10) return date as unknown as Time;
  return date.replace(" ", "T") as unknown as Time;
}

function formatPrice(v: number): string {
  return v.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function formatPct(v: number): string {
  const n = Number(v) || 0;
  return `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`;
}

/* ── Props ────────────────────────────────────────────────────────────────── */

interface SimpleChartProps {
  bars: OHLCVBar[];
  ticker: string;
  /** Optional benchmark data for overlay comparison */
  benchmarkBars?: OHLCVBar[];
  benchmarkTicker?: string;
  timeframe: Timeframe;
  onTimeframeChange: (tf: Timeframe) => void;
  isDark?: boolean;
  height?: number;
}

/* ── Component ───────────────────────────────────────────────────────────── */

export function SimpleChart({
  bars,
  ticker,
  benchmarkBars,
  benchmarkTicker = "SPY",
  timeframe,
  onTimeframeChange,
  isDark = true,
  height = 400,
}: SimpleChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const [legend, setLegend] = useState({
    price: 0,
    change: 0,
    changePct: 0,
    date: "",
  });

  // Compute if overall performance is positive
  const isPositive = useMemo(() => {
    if (bars.length < 2) return true;
    return bars[bars.length - 1]!.close >= bars[0]!.close;
  }, [bars]);

  // Normalized series for benchmark comparison (percentage returns)
  const normalizedMain = useMemo(() => {
    if (!bars.length) return [];
    const base = bars[0]!.close;
    return bars.map((b) => ({
      time: barToTime(b.date),
      value: ((b.close - base) / base) * 100,
    }));
  }, [bars]);

  const normalizedBenchmark = useMemo(() => {
    if (!benchmarkBars?.length) return [];
    const base = benchmarkBars[0]!.close;
    return benchmarkBars.map((b) => ({
      time: barToTime(b.date),
      value: ((b.close - base) / base) * 100,
    }));
  }, [benchmarkBars]);

  useEffect(() => {
    if (!containerRef.current || !bars.length) return;
    const el = containerRef.current;

    if (chartRef.current) {
      chartRef.current.remove();
      chartRef.current = null;
    }

    const bg = isDark ? "#09090b" : "#ffffff";
    const text = isDark ? "#a1a1aa" : "#71717a";
    const grid = isDark ? "rgba(255,255,255,0.03)" : "rgba(0,0,0,0.03)";
    const border = isDark ? "#27272a" : "#e4e4e7";

    const chart = createChart(el, {
      width: el.clientWidth,
      height,
      layout: {
        background: { type: ColorType.Solid, color: bg },
        textColor: text,
        fontFamily: "'Inter', system-ui, sans-serif",
        fontSize: 11,
      },
      grid: { vertLines: { color: grid }, horzLines: { color: grid } },
      crosshair: {
        mode: CrosshairMode.Magnet,
        vertLine: { labelBackgroundColor: isDark ? "#27272a" : "#e4e4e7" },
        horzLine: { labelBackgroundColor: isDark ? "#27272a" : "#e4e4e7" },
      },
      rightPriceScale: { borderColor: border },
      timeScale: {
        borderColor: border,
        timeVisible: true,
        secondsVisible: false,
      },
      handleScroll: { mouseWheel: true, pressedMouseMove: true },
      handleScale: { axisPressedMouseMove: true, mouseWheel: true, pinch: true },
    });
    chartRef.current = chart;

    // Choose whether to show absolute prices or normalized %
    const showComparison = benchmarkBars && benchmarkBars.length > 0;

    if (showComparison) {
      // ── Normalized comparison mode ──
      const mainColor = isPositive ? "#22c55e" : "#ef4444";

      const mainSeries = chart.addSeries(AreaSeries, {
        lineColor: mainColor,
        topColor: isPositive ? "rgba(34,197,94,0.3)" : "rgba(239,68,68,0.3)",
        bottomColor: isPositive ? "rgba(34,197,94,0.02)" : "rgba(239,68,68,0.02)",
        lineWidth: 2,
        crosshairMarkerVisible: true,
        crosshairMarkerRadius: 4,
        crosshairMarkerBorderColor: mainColor,
        crosshairMarkerBackgroundColor: bg,
      });
      mainSeries.setData(normalizedMain);

      // Benchmark
      const benchSeries = chart.addSeries(LineSeries, {
        color: isDark ? "rgba(161,161,170,0.6)" : "rgba(113,113,122,0.6)",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        crosshairMarkerVisible: false,
        lastValueVisible: true,
        priceLineVisible: false,
      });
      benchSeries.setData(normalizedBenchmark);

      // Zero line
      if (bars.length > 0) {
        const zeroSeries = chart.addSeries(LineSeries, {
          color: isDark ? "#3f3f46" : "#d4d4d8",
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          crosshairMarkerVisible: false,
          lastValueVisible: false,
          priceLineVisible: false,
        });
        zeroSeries.setData([
          { time: barToTime(bars[0]!.date), value: 0 },
          { time: barToTime(bars[bars.length - 1]!.date), value: 0 },
        ]);
      }

      // Crosshair subscriber
      chart.subscribeCrosshairMove((param) => {
        if (!param.time || !param.seriesData.size) return;
        const mainVal = param.seriesData.get(mainSeries) as { value: number } | undefined;
        if (mainVal) {
          const idx = normalizedMain.findIndex((d) => d.time === param.time);
          setLegend({
            price: idx >= 0 && bars[idx] ? bars[idx]!.close : 0,
            change: mainVal.value,
            changePct: mainVal.value,
            date: String(param.time),
          });
        }
      });
    } else {
      // ── Absolute price mode ──
      const lineColor = isPositive ? "#22c55e" : "#ef4444";

      const areaSeries = chart.addSeries(AreaSeries, {
        lineColor,
        topColor: isPositive ? "rgba(34,197,94,0.25)" : "rgba(239,68,68,0.25)",
        bottomColor: isPositive ? "rgba(34,197,94,0.01)" : "rgba(239,68,68,0.01)",
        lineWidth: 2,
        crosshairMarkerVisible: true,
        crosshairMarkerRadius: 4,
        crosshairMarkerBorderColor: lineColor,
        crosshairMarkerBackgroundColor: bg,
      });
      areaSeries.setData(
        bars.map((b) => ({
          time: barToTime(b.date),
          value: b.close,
        })),
      );

      // Crosshair subscriber
      chart.subscribeCrosshairMove((param) => {
        if (!param.time || !param.seriesData.size) return;
        const val = param.seriesData.get(areaSeries) as { value: number } | undefined;
        if (val && bars.length > 0) {
          const basePrice = bars[0]!.close;
          const change = val.value - basePrice;
          const changePct = (change / basePrice) * 100;
          setLegend({
            price: val.value,
            change,
            changePct,
            date: String(param.time),
          });
        }
      });
    }

    chart.timeScale().fitContent();

    // Resize
    const ro = new ResizeObserver(() => {
      const { width } = el.getBoundingClientRect();
      chart.applyOptions({ width, height });
    });
    ro.observe(el);

    // Init legend
    if (bars.length > 0) {
      const last = bars[bars.length - 1]!;
      const first = bars[0]!;
      const change = last.close - first.close;
      setLegend({
        price: last.close,
        change,
        changePct: (change / first.close) * 100,
        date: last.date,
      });
    }

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
    };
  }, [bars, benchmarkBars, isDark, height, isPositive, normalizedMain, normalizedBenchmark]);

  return (
    <div className="flex flex-col">
      {/* Top bar — price + timeframes */}
      <div className="flex items-center justify-between px-3 py-2 border-b border-border bg-card/50">
        {/* Price legend */}
        <div className="flex items-center gap-3">
          <span className="font-semibold text-base tabular-nums">
            ${formatPrice(legend.price)}
          </span>
          <span
            className={cn(
              "text-sm font-medium tabular-nums",
              legend.changePct >= 0 ? "text-green-500" : "text-red-500",
            )}
          >
            {formatPct(legend.changePct)}
          </span>
          {benchmarkBars && benchmarkBars.length > 0 && (
            <span className="text-xs text-muted-foreground">
              vs {benchmarkTicker}
            </span>
          )}
        </div>

        {/* Timeframe selector */}
        <div className="flex items-center gap-0.5 bg-muted/50 rounded-lg p-0.5">
          {TIMEFRAMES.filter((tf) =>
            ["1D", "1W", "1M", "1hour", "4hour"].includes(tf.value),
          ).map((tf) => (
            <button
              key={tf.value}
              onClick={() => onTimeframeChange(tf.value)}
              className={cn(
                "px-2.5 py-1 text-xs font-medium rounded-md transition-colors",
                timeframe === tf.value
                  ? "bg-primary text-primary-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {tf.label}
            </button>
          ))}
        </div>
      </div>

      {/* Chart */}
      <div ref={containerRef} className="w-full" style={{ height: `${height}px` }} />
    </div>
  );
}
