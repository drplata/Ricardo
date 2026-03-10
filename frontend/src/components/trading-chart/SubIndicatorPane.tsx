/**
 * SubIndicatorPane — renders a sub-panel indicator (RSI, MACD, Stochastic, etc.)
 * using TradingView Lightweight Charts.
 *
 * Each non-overlay indicator gets its own pane below the main chart.
 *
 * Phase K.3
 */
"use client";

import { useEffect, useRef } from "react";
import {
  createChart,
  LineSeries,
  HistogramSeries,
  type IChartApi,
  ColorType,
  LineStyle,
  CrosshairMode,
  type Time,
} from "lightweight-charts";
import { cn } from "@/lib/utils";
import { INDICATOR_DEFS, type ActiveIndicator, type OHLCVBar } from "./types";

/* ── Helpers ─────────────────────────────────────────────────────────────── */

function barToTime(date: string): Time {
  if (date.length === 10) return date as unknown as Time;
  return date.replace(" ", "T") as unknown as Time;
}

/* ── Props ────────────────────────────────────────────────────────────────── */

interface SubIndicatorPaneProps {
  indicator: ActiveIndicator;
  /** Raw indicator data from backend */
  data: unknown;
  /** Bars for time axis alignment */
  bars: OHLCVBar[];
  isDark?: boolean;
  height?: number;
  onRemove: (id: string) => void;
}

/* ── Component ───────────────────────────────────────────────────────────── */

export function SubIndicatorPane({
  indicator,
  data,
  bars,
  isDark = true,
  height = 120,
  onRemove,
}: SubIndicatorPaneProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);

  const def = INDICATOR_DEFS.find((d) => d.key === indicator.key);
  const label = def?.name ?? indicator.key.toUpperCase();

  useEffect(() => {
    if (!containerRef.current || !data) return;
    const el = containerRef.current;

    // Clean previous
    if (chartRef.current) {
      chartRef.current.remove();
      chartRef.current = null;
    }

    const bg = isDark ? "#09090b" : "#ffffff";
    const text = isDark ? "#a1a1aa" : "#71717a";
    const grid = isDark ? "rgba(255,255,255,0.02)" : "rgba(0,0,0,0.02)";
    const border = isDark ? "#27272a" : "#e4e4e7";

    const chart = createChart(el, {
      width: el.clientWidth,
      height,
      layout: {
        background: { type: ColorType.Solid, color: bg },
        textColor: text,
        fontFamily: "'Inter', system-ui, sans-serif",
        fontSize: 10,
      },
      grid: { vertLines: { color: grid }, horzLines: { color: grid } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: {
        borderColor: border,
        scaleMargins: { top: 0.1, bottom: 0.1 },
      },
      timeScale: {
        borderColor: border,
        visible: false, // time axis shared with main chart
      },
      handleScroll: { vertTouchDrag: false },
    });
    chartRef.current = chart;

    // ── RSI ──────────────────────────────────────────────────────────
    if (indicator.key === "rsi" && Array.isArray(data)) {
      const s = chart.addSeries(LineSeries, {
        color: indicator.color,
        lineWidth: 2,
        crosshairMarkerVisible: true,
      });
      s.setData(
        (data as (number | null)[])
          .map((v, i) =>
            v != null && bars[i]
              ? { time: barToTime(bars[i]!.date), value: v }
              : null,
          )
          .filter(Boolean) as { time: Time; value: number }[],
      );
      // Overbought / oversold lines
      for (const level of [30, 70]) {
        const ref = chart.addSeries(LineSeries, {
          color: isDark ? "#52525b" : "#d4d4d8",
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          crosshairMarkerVisible: false,
          lastValueVisible: false,
          priceLineVisible: false,
        });
        if (bars.length > 0) {
          ref.setData([
            { time: barToTime(bars[0]!.date), value: level },
            { time: barToTime(bars[bars.length - 1]!.date), value: level },
          ]);
        }
      }
    }

    // ── MACD ─────────────────────────────────────────────────────────
    if (indicator.key === "macd" && typeof data === "object" && !Array.isArray(data)) {
      const macdData = data as Record<string, (number | null)[]>;
      // MACD line
      if (macdData.macd) {
        const s = chart.addSeries(LineSeries, {
          color: "#3b82f6",
          lineWidth: 2,
          crosshairMarkerVisible: true,
        });
        s.setData(
          macdData.macd
            .map((v, i) =>
              v != null && bars[i] ? { time: barToTime(bars[i]!.date), value: v } : null,
            )
            .filter(Boolean) as { time: Time; value: number }[],
        );
      }
      // Signal line
      if (macdData.signal) {
        const s = chart.addSeries(LineSeries, {
          color: "#f59e0b",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          crosshairMarkerVisible: false,
        });
        s.setData(
          macdData.signal
            .map((v, i) =>
              v != null && bars[i] ? { time: barToTime(bars[i]!.date), value: v } : null,
            )
            .filter(Boolean) as { time: Time; value: number }[],
        );
      }
      // Histogram
      if (macdData.histogram) {
        const s = chart.addSeries(HistogramSeries, {
          priceScaleId: "macd_hist",
        });
        chart.priceScale("macd_hist").applyOptions({
          scaleMargins: { top: 0.6, bottom: 0 },
        });
        s.setData(
          macdData.histogram
            .map((v, i) =>
              v != null && bars[i]
                ? {
                    time: barToTime(bars[i]!.date),
                    value: v,
                    color: v >= 0 ? "rgba(34,197,94,0.5)" : "rgba(239,68,68,0.5)",
                  }
                : null,
            )
            .filter(Boolean) as { time: Time; value: number; color: string }[],
        );
      }
    }

    // ── Stochastic ──────────────────────────────────────────────────
    if (indicator.key === "stochastic" && typeof data === "object" && !Array.isArray(data)) {
      const stoch = data as Record<string, (number | null)[]>;
      if (stoch.k) {
        const s = chart.addSeries(LineSeries, { color: "#3b82f6", lineWidth: 2 });
        s.setData(
          stoch.k
            .map((v, i) =>
              v != null && bars[i] ? { time: barToTime(bars[i]!.date), value: v } : null,
            )
            .filter(Boolean) as { time: Time; value: number }[],
        );
      }
      if (stoch.d) {
        const s = chart.addSeries(LineSeries, { color: "#f59e0b", lineWidth: 1, lineStyle: LineStyle.Dashed });
        s.setData(
          stoch.d
            .map((v, i) =>
              v != null && bars[i] ? { time: barToTime(bars[i]!.date), value: v } : null,
            )
            .filter(Boolean) as { time: Time; value: number }[],
        );
      }
      // 20/80 lines
      for (const level of [20, 80]) {
        const ref = chart.addSeries(LineSeries, {
          color: isDark ? "#52525b" : "#d4d4d8",
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          crosshairMarkerVisible: false,
          lastValueVisible: false,
          priceLineVisible: false,
        });
        if (bars.length > 0) {
          ref.setData([
            { time: barToTime(bars[0]!.date), value: level },
            { time: barToTime(bars[bars.length - 1]!.date), value: level },
          ]);
        }
      }
    }

    // ── Generic single-line indicators (ADX, ATR, OBV, CCI, Williams, ROC, MFI) ─
    if (
      Array.isArray(data) &&
      !["rsi"].includes(indicator.key)
    ) {
      const s = chart.addSeries(LineSeries, {
        color: indicator.color,
        lineWidth: 2,
        crosshairMarkerVisible: true,
      });
      s.setData(
        (data as (number | null)[])
          .map((v, i) =>
            v != null && bars[i] ? { time: barToTime(bars[i]!.date), value: v } : null,
          )
          .filter(Boolean) as { time: Time; value: number }[],
      );

      // Add zero line for oscillators
      if (["cci", "roc"].includes(indicator.key) && bars.length > 0) {
        const ref = chart.addSeries(LineSeries, {
          color: isDark ? "#52525b" : "#d4d4d8",
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          crosshairMarkerVisible: false,
          lastValueVisible: false,
          priceLineVisible: false,
        });
        ref.setData([
          { time: barToTime(bars[0]!.date), value: 0 },
          { time: barToTime(bars[bars.length - 1]!.date), value: 0 },
        ]);
      }

      // MFI / Williams %R overbought/oversold lines
      if (indicator.key === "mfi" && bars.length > 0) {
        for (const level of [20, 80]) {
          const ref = chart.addSeries(LineSeries, {
            color: isDark ? "#52525b" : "#d4d4d8",
            lineWidth: 1,
            lineStyle: LineStyle.Dotted,
            crosshairMarkerVisible: false,
            lastValueVisible: false,
            priceLineVisible: false,
          });
          ref.setData([
            { time: barToTime(bars[0]!.date), value: level },
            { time: barToTime(bars[bars.length - 1]!.date), value: level },
          ]);
        }
      }
    }

    // Resize observer
    const ro = new ResizeObserver(() => {
      const { width } = el.getBoundingClientRect();
      chart.applyOptions({ width, height });
    });
    ro.observe(el);

    chart.timeScale().fitContent();

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
    };
  }, [indicator, data, bars, isDark, height]);

  return (
    <div className="relative border-t border-border">
      {/* Label + remove */}
      <div className="absolute top-1 left-2 z-10 flex items-center gap-1.5">
        <span className="text-[10px] font-mono font-medium" style={{ color: indicator.color }}>
          {label}
          {Object.keys(indicator.params).length > 0 && (
            <span className="text-muted-foreground">
              ({Object.values(indicator.params).join(",")})
            </span>
          )}
        </span>
        <button
          onClick={() => onRemove(indicator.id)}
          className="text-muted-foreground hover:text-red-400 text-[10px] opacity-0 group-hover:opacity-100 transition-opacity"
          title="Remove"
        >
          ✕
        </button>
      </div>
      <div ref={containerRef} className="w-full group" style={{ height: `${height}px` }} />
    </div>
  );
}
