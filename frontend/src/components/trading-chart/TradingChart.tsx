/**
 * TradingChart — TradingView Lightweight Charts–based Expert chart.
 *
 * Full-featured charting with:
 *  - Candlestick, Heikin-Ashi, Line, Area, OHLC Bar, Baseline
 *  - 15 technical indicators (overlay + sub-panel)
 *  - Drawing tools (trendline, horizontal, ray, fibonacci, rectangle, text)
 *  - Pattern detection overlay (11 patterns)
 *  - Multi-timeframe support (1m → 1M)
 *  - Touch-friendly zoom/pan
 *  - Chart state save/load
 *
 * Phase K.3
 */
"use client";

import { useEffect, useRef, useCallback, useState, useMemo } from "react";
import {
  createChart,
  CandlestickSeries,
  LineSeries,
  AreaSeries,
  BarSeries,
  BaselineSeries,
  HistogramSeries,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  ColorType,
  CrosshairMode,
  type CandlestickData,
  type LineData,
  type HistogramData,
  type Time,
  type DeepPartial,
  type ChartOptions,
  type SeriesMarker,
  LineStyle,
} from "lightweight-charts";
import { cn } from "@/lib/utils";
import type {
  OHLCVBar,
  Timeframe,
  ChartType,
  ActiveIndicator,
  ChartDrawing,
  SRData,
  DetectedPattern,
} from "./types";
import {
  TIMEFRAMES,
  CHART_TYPES,
  INDICATOR_DEFS,
  DRAWING_TOOLS,
  type DrawingToolType,
} from "./types";
import { toHeikinAshi } from "./heikin-ashi";
import { detectPatterns } from "./pattern-detection";

/* ── Helpers ─────────────────────────────────────────────────────────────── */

function barToTime(date: string): Time {
  // ISO date "2025-02-10" → UTC seconds
  if (date.length === 10) return date as unknown as Time;
  // datetime "2025-02-10 14:30:00" → also works as string time
  return date.replace(" ", "T") as unknown as Time;
}

function formatPrice(v: number): string {
  return v.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

/* ── Theme ───────────────────────────────────────────────────────────────── */

function makeChartOptions(
  isDark: boolean,
  watermark?: string,
): DeepPartial<ChartOptions> {
  const bg = isDark ? "#09090b" : "#ffffff";
  const text = isDark ? "#d4d4d8" : "#27272a";
  const grid = isDark ? "rgba(255,255,255,0.03)" : "rgba(0,0,0,0.03)";
  const border = isDark ? "#27272a" : "#e4e4e7";
  const ch = isDark ? "#52525b" : "#a1a1aa";

  return {
    layout: {
      background: { type: ColorType.Solid, color: bg },
      textColor: text,
      fontFamily: "'Inter', system-ui, sans-serif",
      fontSize: 12,
    },
    grid: { vertLines: { color: grid }, horzLines: { color: grid } },
    crosshair: {
      mode: CrosshairMode.Normal,
      vertLine: { color: ch, width: 1, style: 3, labelBackgroundColor: border },
      horzLine: { color: ch, width: 1, style: 3, labelBackgroundColor: border },
    },
    rightPriceScale: {
      borderColor: border,
      scaleMargins: { top: 0.08, bottom: 0.15 },
    },
    timeScale: {
      borderColor: border,
      timeVisible: true,
      secondsVisible: false,
      rightOffset: 5,
      barSpacing: 8,
      minBarSpacing: 2,
    },
    handleScroll: { vertTouchDrag: true },
    handleScale: { pinch: true, mouseWheel: true, axisPressedMouseMove: true },
  };
}

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Component Props                                                            */
/* ═══════════════════════════════════════════════════════════════════════════ */

export interface TradingChartProps {
  /** Raw OHLCV bars from backend */
  bars: OHLCVBar[];
  /** Current ticker symbol */
  ticker: string;
  /** Current timeframe */
  timeframe: Timeframe;
  onTimeframeChange: (tf: Timeframe) => void;
  /** Current chart type */
  chartType: ChartType;
  onChartTypeChange: (ct: ChartType) => void;
  /** Active technical indicators with computed data from backend */
  activeIndicators: ActiveIndicator[];
  /** Indicator data keyed by id (e.g. "sma_20" → number[]) */
  indicatorData: Record<string, unknown>;
  /** S/R data from backend */
  srData?: SRData | null;
  /** Show pattern detection? */
  showPatterns?: boolean;
  /** Drawings the user has placed */
  drawings?: ChartDrawing[];
  /** Dark mode */
  isDark?: boolean;
  /** Chart height in px */
  height?: number;
  /** CSS class */
  className?: string;
  /** Volume visible? */
  showVolume?: boolean;
  /** Called when user clicks a price level (for alerts) */
  onPriceClick?: (price: number) => void;
}

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Component                                                                  */
/* ═══════════════════════════════════════════════════════════════════════════ */

export function TradingChart({
  bars,
  ticker,
  timeframe,
  onTimeframeChange,
  chartType,
  onChartTypeChange,
  activeIndicators,
  indicatorData,
  srData,
  showPatterns = true,
  drawings = [],
  isDark = true,
  height = 520,
  className,
  showVolume = true,
  onPriceClick,
}: TradingChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const mainSeriesRef = useRef<ISeriesApi<"Candlestick"> | ISeriesApi<"Line"> | ISeriesApi<"Area"> | ISeriesApi<"Bar"> | ISeriesApi<"Baseline"> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const overlaySeriesRefs = useRef<Map<string, ISeriesApi<"Line">>>(new Map());
  const srSeriesRefs = useRef<ISeriesApi<"Line">[]>([]);

  /* ── Crosshair legend state ──────────────────────────────────────────── */
  const [crosshairData, setCrosshairData] = useState<{
    time: string;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number;
    change: number;
    changePercent: number;
  } | null>(null);

  /* ── Compute display bars (apply HA transform if needed) ─────────────── */
  const displayBars = useMemo(() => {
    if (chartType === "heikin_ashi") return toHeikinAshi(bars);
    return bars;
  }, [bars, chartType]);

  /* ── Pattern detection ───────────────────────────────────────────────── */
  const detectedPatterns = useMemo(
    () => (showPatterns ? detectPatterns(bars) : []),
    [bars, showPatterns],
  );

  /* ── Create chart ────────────────────────────────────────────────────── */
  useEffect(() => {
    if (!containerRef.current) return;
    const el = containerRef.current;

    // Clean previous
    if (chartRef.current) {
      chartRef.current.remove();
      chartRef.current = null;
    }
    overlaySeriesRefs.current.clear();
    srSeriesRefs.current = [];

    const chart = createChart(el, {
      ...makeChartOptions(isDark, ticker),
      width: el.clientWidth,
      height,
    });
    chartRef.current = chart;

    // ── Main price series ──────────────────────────────────────────────
    let mainSeries: typeof mainSeriesRef.current = null;

    if (chartType === "candlestick" || chartType === "heikin_ashi") {
      const s = chart.addSeries(CandlestickSeries, {
        upColor: "#22c55e",
        downColor: "#ef4444",
        borderUpColor: "#22c55e",
        borderDownColor: "#ef4444",
        wickUpColor: "#22c55e80",
        wickDownColor: "#ef444480",
      });
      const data: CandlestickData[] = displayBars.map((b) => ({
        time: barToTime(b.date),
        open: b.open,
        high: b.high,
        low: b.low,
        close: b.close,
      }));
      s.setData(data);
      mainSeries = s as typeof mainSeriesRef.current;
    } else if (chartType === "bar") {
      const s = chart.addSeries(BarSeries, {
        upColor: "#22c55e",
        downColor: "#ef4444",
      });
      const data = displayBars.map((b) => ({
        time: barToTime(b.date),
        open: b.open,
        high: b.high,
        low: b.low,
        close: b.close,
      }));
      s.setData(data);
      mainSeries = s as typeof mainSeriesRef.current;
    } else if (chartType === "line") {
      const s = chart.addSeries(LineSeries, {
        color: "#3b82f6",
        lineWidth: 2,
        crosshairMarkerVisible: true,
        crosshairMarkerRadius: 4,
      });
      s.setData(
        displayBars.map((b) => ({
          time: barToTime(b.date),
          value: b.close,
        })),
      );
      mainSeries = s as typeof mainSeriesRef.current;
    } else if (chartType === "area") {
      const s = chart.addSeries(AreaSeries, {
        topColor: "rgba(59,130,246,0.4)",
        bottomColor: "rgba(59,130,246,0.02)",
        lineColor: "#3b82f6",
        lineWidth: 2,
        crosshairMarkerVisible: true,
      });
      s.setData(
        displayBars.map((b) => ({
          time: barToTime(b.date),
          value: b.close,
        })),
      );
      mainSeries = s as typeof mainSeriesRef.current;
    } else if (chartType === "baseline") {
      const closes = displayBars.map((b) => b.close);
      const avg = closes.reduce((a, c) => a + c, 0) / (closes.length || 1);
      const s = chart.addSeries(BaselineSeries, {
        baseValue: { type: "price" as const, price: avg },
        topLineColor: "#22c55e",
        topFillColor1: "rgba(34,197,94,0.2)",
        topFillColor2: "rgba(34,197,94,0.02)",
        bottomLineColor: "#ef4444",
        bottomFillColor1: "rgba(239,68,68,0.02)",
        bottomFillColor2: "rgba(239,68,68,0.2)",
        lineWidth: 2,
      });
      s.setData(
        displayBars.map((b) => ({
          time: barToTime(b.date),
          value: b.close,
        })),
      );
      mainSeries = s as typeof mainSeriesRef.current;
    }

    mainSeriesRef.current = mainSeries;

    // ── Volume ─────────────────────────────────────────────────────────
    if (showVolume && bars.length > 0) {
      const volSeries = chart.addSeries(HistogramSeries, {
        priceFormat: { type: "volume" },
        priceScaleId: "volume",
      });
      chart.priceScale("volume").applyOptions({
        scaleMargins: { top: 0.85, bottom: 0 },
      });
      volSeries.setData(
        bars.map((b) => ({
          time: barToTime(b.date),
          value: b.volume,
          color: b.close >= b.open ? "rgba(34,197,94,0.35)" : "rgba(239,68,68,0.35)",
        })),
      );
      volumeSeriesRef.current = volSeries;
    }

    // ── Overlay indicators (SMA, EMA, Bollinger, VWAP, Ichimoku) ──────
    activeIndicators
      .filter((ind) => {
        const def = INDICATOR_DEFS.find((d) => d.key === ind.key);
        return def?.overlay;
      })
      .forEach((ind) => {
        const raw = indicatorData[ind.id];
        if (!raw) return;

        if (ind.key === "bollinger" && typeof raw === "object" && !Array.isArray(raw)) {
          // Bollinger: upper, middle, lower
          const boll = raw as Record<string, (number | null)[]>;
          for (const [subKey, color, dashStyle] of [
            ["upper", ind.color, LineStyle.Dashed],
            ["middle", ind.color, LineStyle.Solid],
            ["lower", ind.color, LineStyle.Dashed],
          ] as const) {
            const arr = boll[subKey];
            if (!arr) continue;
            const s = chart.addSeries(LineSeries, {
              color: color as string,
              lineWidth: 1,
              lineStyle: dashStyle as LineStyle,
              crosshairMarkerVisible: false,
            });
            s.setData(
              arr
                .map((v, i) =>
                  v != null && bars[i]
                    ? { time: barToTime(bars[i]!.date), value: v }
                    : null,
                )
                .filter(Boolean) as LineData[],
            );
            overlaySeriesRefs.current.set(`${ind.id}_${subKey}`, s);
          }
        } else if (ind.key === "ichimoku" && typeof raw === "object" && !Array.isArray(raw)) {
          // Ichimoku: tenkan, kijun, senkou_a, senkou_b, chikou
          const ich = raw as Record<string, (number | null)[]>;
          const ichColors: Record<string, string> = {
            tenkan: "#3b82f6",
            kijun: "#ef4444",
            senkou_a: "#22c55e",
            senkou_b: "#f59e0b",
            chikou: "#a855f7",
          };
          for (const subKey of Object.keys(ich)) {
            const arr = ich[subKey];
            if (!arr) continue;
            const s = chart.addSeries(LineSeries, {
              color: ichColors[subKey] ?? ind.color,
              lineWidth: subKey.startsWith("senkou") ? 1 : 2,
              lineStyle: subKey === "chikou" ? LineStyle.Dotted : LineStyle.Solid,
              crosshairMarkerVisible: false,
            });
            s.setData(
              arr
                .map((v, i) =>
                  v != null && bars[i]
                    ? { time: barToTime(bars[i]!.date), value: v }
                    : null,
                )
                .filter(Boolean) as LineData[],
            );
            overlaySeriesRefs.current.set(`${ind.id}_${subKey}`, s);
          }
        } else if (Array.isArray(raw)) {
          const s = chart.addSeries(LineSeries, {
            color: ind.color,
            lineWidth: 2,
            crosshairMarkerVisible: false,
          });
          s.setData(
            (raw as (number | null)[])
              .map((v, i) =>
                v != null && bars[i]
                  ? { time: barToTime(bars[i]!.date), value: v }
                  : null,
              )
              .filter(Boolean) as LineData[],
          );
          overlaySeriesRefs.current.set(ind.id, s);
        }
      });

    // ── S/R price lines ────────────────────────────────────────────────
    if (srData && mainSeries) {
      const addLine = (price: number, label: string, color: string) => {
        const s = chart.addSeries(LineSeries, {
          color,
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          crosshairMarkerVisible: false,
          lastValueVisible: false,
          priceLineVisible: false,
        });
        // Horizontal constant line across all bars
        if (bars.length > 0) {
          s.setData([
            { time: barToTime(bars[0]!.date), value: price },
            { time: barToTime(bars[bars.length - 1]!.date), value: price },
          ]);
        }
        srSeriesRefs.current.push(s);
      };
      srData.resistance_levels?.forEach((r) =>
        addLine(r.price, r.label, "#ef4444"),
      );
      srData.support_levels?.forEach((s) =>
        addLine(s.price, s.label, "#22c55e"),
      );
    }

    // ── Pattern markers ────────────────────────────────────────────────
    if (showPatterns && detectedPatterns.length > 0 && mainSeries) {
      const markers: SeriesMarker<Time>[] = detectedPatterns
        .filter((p) => bars[p.endIdx])
        .map((p) => ({
          time: barToTime(bars[p.endIdx]!.date),
          position: p.type === "bearish" ? "aboveBar" as const : "belowBar" as const,
          color:
            p.type === "bullish"
              ? "#22c55e"
              : p.type === "bearish"
                ? "#ef4444"
                : "#f59e0b",
          shape: p.type === "bearish" ? "arrowDown" as const : "arrowUp" as const,
          text: p.name,
        }));
      createSeriesMarkers(mainSeries, markers);
    }

    // ── Drawing overlays (horizontal lines, trendlines as line series) ─
    drawings.forEach((d) => {
      if (d.type === "horizontal" && d.points[0] && bars.length > 0) {
        const s = chart.addSeries(LineSeries, {
          color: d.color,
          lineWidth: 1,
          lineStyle: LineStyle.LargeDashed,
          crosshairMarkerVisible: false,
          lastValueVisible: true,
          priceLineVisible: false,
        });
        s.setData([
          { time: barToTime(bars[0]!.date), value: d.points[0]!.price },
          { time: barToTime(bars[bars.length - 1]!.date), value: d.points[0]!.price },
        ]);
      }
      // Trendline: 2-point line
      if (d.type === "trendline" && d.points.length >= 2) {
        const s = chart.addSeries(LineSeries, {
          color: d.color,
          lineWidth: 2,
          lineStyle: LineStyle.Dashed,
          crosshairMarkerVisible: false,
          lastValueVisible: false,
          priceLineVisible: false,
        });
        s.setData(
          d.points.map((pt) => ({
            time: pt.time as Time,
            value: pt.price,
          })),
        );
      }
      // Fibonacci: multiple horizontal lines
      if (d.type === "fibonacci" && d.points.length >= 2) {
        const high = Math.max(d.points[0]!.price, d.points[1]!.price);
        const low = Math.min(d.points[0]!.price, d.points[1]!.price);
        const diff = high - low;
        const levels = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
        levels.forEach((level) => {
          const price = high - level * diff;
          const s = chart.addSeries(LineSeries, {
            color: d.color,
            lineWidth: 1,
            lineStyle: LineStyle.Dotted,
            crosshairMarkerVisible: false,
            lastValueVisible: false,
            priceLineVisible: false,
          });
          if (bars.length > 0) {
            s.setData([
              { time: barToTime(bars[0]!.date), value: price },
              { time: barToTime(bars[bars.length - 1]!.date), value: price },
            ]);
          }
        });
      }
    });

    // ── Crosshair subscriber ───────────────────────────────────────────
    chart.subscribeCrosshairMove((param) => {
      if (!param.time || !param.point) {
        setCrosshairData(null);
        return;
      }
      const timeStr = String(param.time);
      const bar = bars.find((b) => b.date === timeStr || b.date.startsWith(timeStr));
      if (bar) {
        const change = bar.close - bar.open;
        const changePct = bar.open ? (change / bar.open) * 100 : 0;
        setCrosshairData({
          time: bar.date,
          open: bar.open,
          high: bar.high,
          low: bar.low,
          close: bar.close,
          volume: bar.volume,
          change,
          changePercent: changePct,
        });
      }
    });

    // ── Right-click for price alerts ───────────────────────────────────
    if (onPriceClick) {
      el.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        const series = mainSeriesRef.current;
        if (series) {
          const rect = el.getBoundingClientRect();
          const y = e.clientY - rect.top;
          const price = series.coordinateToPrice(y);
          if (price !== null && Number.isFinite(price as number)) {
            onPriceClick(price as number);
          }
        }
      });
    }

    // ── Resize observer ────────────────────────────────────────────────
    const ro = new ResizeObserver(() => {
      const { width } = el.getBoundingClientRect();
      chart.applyOptions({ width, height });
    });
    ro.observe(el);

    // Fit content
    chart.timeScale().fitContent();

    // Copy refs for cleanup
    const overlayRefs = overlaySeriesRefs.current;
    const srRefs = srSeriesRefs.current;

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
      mainSeriesRef.current = null;
      volumeSeriesRef.current = null;
      overlayRefs.clear();
      srRefs.length = 0;
    };
    // Re-create chart when key props change
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bars, displayBars, chartType, isDark, ticker, showVolume, activeIndicators, indicatorData, srData, showPatterns, drawings, height]);

  // Sync theme without full recreate
  useEffect(() => {
    chartRef.current?.applyOptions(makeChartOptions(isDark, ticker));
  }, [isDark, ticker]);

  /* ── Last bar summary (when crosshair not active) ────────────────────── */
  const lastBar = bars.length > 0 ? bars[bars.length - 1]! : null;
  const displayInfo = crosshairData ?? (lastBar
    ? {
        time: lastBar.date,
        open: lastBar.open,
        high: lastBar.high,
        low: lastBar.low,
        close: lastBar.close,
        volume: lastBar.volume,
        change: lastBar.close - lastBar.open,
        changePercent: lastBar.open ? ((lastBar.close - lastBar.open) / lastBar.open) * 100 : 0,
      }
    : null);
  const isPositive = displayInfo ? displayInfo.close >= displayInfo.open : true;

  return (
    <div className={cn("relative rounded-lg border border-border bg-card overflow-hidden", className)}>
      {/* ── Top toolbar ───────────────────────────────────────────────── */}
      <div className="flex items-center gap-1 px-3 py-1.5 border-b border-border bg-card/80 backdrop-blur-sm overflow-x-auto">
        {/* Timeframe buttons */}
        <div className="flex items-center gap-0.5 mr-2">
          {TIMEFRAMES.map((tf) => (
            <button
              key={tf.value}
              onClick={() => onTimeframeChange(tf.value)}
              className={cn(
                "px-2 py-1 text-xs font-medium rounded transition-colors",
                timeframe === tf.value
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground hover:bg-muted",
              )}
            >
              {tf.label}
            </button>
          ))}
        </div>

        <div className="w-px h-5 bg-border mx-1" />

        {/* Chart type buttons */}
        <div className="flex items-center gap-0.5 mr-2">
          {CHART_TYPES.map((ct) => (
            <button
              key={ct.value}
              onClick={() => onChartTypeChange(ct.value)}
              title={ct.label}
              className={cn(
                "px-1.5 py-1 text-xs rounded transition-colors",
                chartType === ct.value
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground hover:bg-muted",
              )}
            >
              {ct.icon}
            </button>
          ))}
        </div>

        <div className="w-px h-5 bg-border mx-1" />

        {/* OHLCV legend */}
        {displayInfo && (
          <div className="flex items-center gap-3 text-xs font-mono ml-2">
            <span className="text-muted-foreground font-semibold">{ticker}</span>
            <span className="text-muted-foreground">O</span>
            <span className="font-medium">{formatPrice(displayInfo.open)}</span>
            <span className="text-muted-foreground">H</span>
            <span className="font-medium">{formatPrice(displayInfo.high)}</span>
            <span className="text-muted-foreground">L</span>
            <span className="font-medium">{formatPrice(displayInfo.low)}</span>
            <span className="text-muted-foreground">C</span>
            <span className={cn("font-semibold", isPositive ? "text-green-500" : "text-red-500")}>
              {formatPrice(displayInfo.close)}
            </span>
            <span className={cn("font-medium", isPositive ? "text-green-500" : "text-red-500")}>
              {isPositive ? "+" : ""}
              {(displayInfo.changePercent ?? 0).toFixed(2)}%
            </span>
            {displayInfo.volume > 0 && (
              <>
                <span className="text-muted-foreground">Vol</span>
                <span className="font-medium">
                  {displayInfo.volume >= 1e6
                    ? `${(displayInfo.volume / 1e6).toFixed(1)}M`
                    : displayInfo.volume >= 1e3
                      ? `${(displayInfo.volume / 1e3).toFixed(0)}K`
                      : displayInfo.volume.toString()}
                </span>
              </>
            )}
          </div>
        )}
      </div>

      {/* ── Chart container ───────────────────────────────────────────── */}
      <div
        ref={containerRef}
        className="w-full"
        style={{ height: `${height}px` }}
      />

      {/* ── Active indicator labels ───────────────────────────────────── */}
      {activeIndicators.length > 0 && (
        <div className="absolute top-12 left-3 flex flex-col gap-0.5 z-10">
          {activeIndicators
            .filter((ind) => {
              const def = INDICATOR_DEFS.find((d) => d.key === ind.key);
              return def?.overlay;
            })
            .map((ind) => {
              const def = INDICATOR_DEFS.find((d) => d.key === ind.key);
              const paramsStr = Object.entries(ind.params)
                .map(([, v]) => v)
                .join(",");
              return (
                <span
                  key={ind.id}
                  className="text-[10px] font-mono px-1 rounded"
                  style={{ color: ind.color }}
                >
                  {def?.name ?? ind.key}({paramsStr})
                </span>
              );
            })}
        </div>
      )}

      {/* ── Pattern markers legend ────────────────────────────────────── */}
      {showPatterns && detectedPatterns.length > 0 && (
        <div className="absolute top-12 right-3 z-10">
          <div className="bg-card/90 backdrop-blur-sm border border-border rounded-md px-2 py-1.5 text-[10px]">
            <div className="text-muted-foreground font-medium mb-1">Patterns</div>
            {detectedPatterns.slice(0, 5).map((p, i) => (
              <div key={i} className="flex items-center gap-1.5">
                <span
                  className={cn(
                    "w-1.5 h-1.5 rounded-full",
                    p.type === "bullish" ? "bg-green-500" : p.type === "bearish" ? "bg-red-500" : "bg-yellow-500",
                  )}
                />
                <span className="text-foreground">{p.name}</span>
                <span className="text-muted-foreground">{(p.confidence * 100).toFixed(0)}%</span>
              </div>
            ))}
            {detectedPatterns.length > 5 && (
              <div className="text-muted-foreground mt-0.5">+{detectedPatterns.length - 5} more</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
