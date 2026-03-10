/**
 * DrawingCanvas — KLineChart-based interactive drawing workspace.
 *
 * Provides full interactive drawing tools (drag, resize, snap-to-candle)
 * using KLineChart's built-in overlay system, replacing static LWC line series.
 *
 * Supports 7 drawing tools:
 *  - Crosshair (built-in)
 *  - Trendline → KLineChart "segment"
 *  - Horizontal Line → KLineChart "horizontalStraightLine"
 *  - Ray → KLineChart "rayLine"
 *  - Fibonacci → KLineChart "fibonacciLine"
 *  - Rectangle → custom registered overlay
 *  - Text Annotation → KLineChart "simpleAnnotation"
 *
 * Phase K.3 / Batch 5b
 */
"use client";

import { useEffect, useRef, useCallback, useState } from "react";
import {
  init,
  dispose,
  registerOverlay,
  LineType,
  type Chart,
  type KLineData,
} from "klinecharts";
import { cn } from "@/lib/utils";
import type { OHLCVBar, DrawingToolType } from "./types";

/* ── KLineChart overlay mapping ──────────────────────────────────────────── */

const TOOL_TO_OVERLAY: Record<DrawingToolType, string | null> = {
  crosshair: null, // built-in — no overlay needed
  trendline: "segment",
  horizontal: "horizontalStraightLine",
  ray: "rayLine",
  fibonacci: "fibonacciLine",
  rectangle: "customRectangle",
  text: "simpleAnnotation",
};

/* ── Register custom rectangle overlay ───────────────────────────────────── */

let rectangleRegistered = false;

function ensureRectangleOverlay() {
  if (rectangleRegistered) return;
  rectangleRegistered = true;

  registerOverlay({
    name: "customRectangle",
    totalStep: 3, // click corner 1, click corner 2, done
    needDefaultPointFigure: true,
    needDefaultXAxisFigure: true,
    needDefaultYAxisFigure: true,
    createPointFigures: ({ coordinates, overlay }) => {
      if (coordinates.length < 2) return [];
      const [p1, p2] = coordinates;
      if (!p1 || !p2) return [];

      const x = Math.min(p1.x, p2.x);
      const y = Math.min(p1.y, p2.y);
      const w = Math.abs(p2.x - p1.x);
      const h = Math.abs(p2.y - p1.y);

      return [
        {
          type: "rect",
          attrs: { x, y, width: w, height: h },
          styles: {
            style: "stroke_fill",
            color: (overlay as any)?.styles?.line?.color ?? "#2563eb",
            borderColor: (overlay as any)?.styles?.line?.color ?? "#2563eb",
          },
        },
      ];
    },
  });
}

/* ── Data converter ──────────────────────────────────────────────────────── */

function barsToKLineData(bars: OHLCVBar[]): KLineData[] {
  return bars.map((b) => {
    // Parse date string to timestamp (milliseconds)
    const dateStr = b.date.length === 10 ? `${b.date}T00:00:00` : b.date;
    const ts = new Date(dateStr).getTime();
    return {
      timestamp: ts,
      open: b.open,
      high: b.high,
      low: b.low,
      close: b.close,
      volume: b.volume,
    };
  });
}

/* ── Dark mode styles ────────────────────────────────────────────────────── */

function getChartStyles(isDark: boolean) {
  const bg = isDark ? "#09090b" : "#ffffff";
  const text = isDark ? "#a1a1aa" : "#71717a";
  const gridColor = isDark ? "rgba(255,255,255,0.04)" : "rgba(0,0,0,0.04)";
  const borderColor = isDark ? "#27272a" : "#e4e4e7";
  const crosshairColor = isDark ? "#71717a" : "#a1a1aa";

  return {
    grid: {
      horizontal: { color: gridColor },
      vertical: { color: gridColor },
    },
    candle: {
      bar: {
        upColor: "#22c55e",
        downColor: "#ef4444",
        upBorderColor: "#22c55e",
        downBorderColor: "#ef4444",
        upWickColor: "#22c55e80",
        downWickColor: "#ef444480",
      },
      priceMark: {
        last: {
          upColor: "#22c55e",
          downColor: "#ef4444",
          noChangeColor: text,
          line: { color: crosshairColor, style: LineType.Dashed },
        },
      },
    },
    indicator: {
      lastValueMark: {
        show: false,
      },
    },
    xAxis: {
      axisLine: { color: borderColor },
      tickLine: { color: borderColor },
      tickText: { color: text, family: "'Inter', system-ui, sans-serif", size: 11 },
    },
    yAxis: {
      axisLine: { color: borderColor },
      tickLine: { color: borderColor },
      tickText: { color: text, family: "'Inter', system-ui, sans-serif", size: 11 },
    },
    crosshair: {
      horizontal: {
        line: { color: crosshairColor, style: LineType.Dashed },
        text: { color: bg, borderColor: crosshairColor, backgroundColor: crosshairColor },
      },
      vertical: {
        line: { color: crosshairColor, style: LineType.Dashed },
        text: { color: bg, borderColor: crosshairColor, backgroundColor: crosshairColor },
      },
    },
    overlay: {
      line: { color: "#3b82f6" },
      point: {
        color: "#3b82f6",
        borderColor: "#3b82f6",
        activeColor: "#60a5fa",
        activeBorderColor: "#60a5fa",
      },
      text: { color: text },
    },
    separator: { color: borderColor },
  };
}

/* ── Props ────────────────────────────────────────────────────────────────── */

interface DrawingCanvasProps {
  /** OHLCV bar data */
  bars: OHLCVBar[];
  /** Ticker symbol (for watermark) */
  ticker: string;
  /** Dark mode */
  isDark?: boolean;
  /** Chart height in pixels */
  height?: number;
  /** Currently selected drawing tool */
  activeTool: DrawingToolType | null;
  /** Drawing color */
  drawingColor: string;
  /** Callback after a drawing is completed */
  onDrawingComplete?: () => void;
  /** Callback with overlay count */
  onOverlayCountChange?: (count: number) => void;
}

/* ── Component ───────────────────────────────────────────────────────────── */

export function DrawingCanvas({
  bars,
  ticker,
  isDark = true,
  height = 400,
  activeTool,
  drawingColor,
  onDrawingComplete,
  onOverlayCountChange,
}: DrawingCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<Chart | null>(null);
  const chartIdRef = useRef<string>(`drawing-canvas-${Date.now()}`);
  const [overlayCount, setOverlayCount] = useState(0);

  // Register custom rectangle overlay once
  useEffect(() => {
    ensureRectangleOverlay();
  }, []);

  /* ── Initialize chart ────────────────────────────────────────────────── */
  useEffect(() => {
    if (!containerRef.current || !bars.length) return;

    const el = containerRef.current;
    const id = chartIdRef.current;

    // Clean up previous chart
    if (chartRef.current) {
      dispose(id);
      chartRef.current = null;
    }

    // Set container ID for KLineChart
    el.id = id;

    const chart = init(id, {
      styles: isDark ? "dark" : "light",
    });

    if (!chart) return;

    // Apply custom styles
    chart.setStyles(getChartStyles(isDark));

    // Load data
    const klineData = barsToKLineData(bars);
    chart.applyNewData(klineData);

    // Create volume sub-indicator pane
    chart.createIndicator("VOL", false, { id: "volume_pane" });

    chartRef.current = chart;

    // Resize observer
    const ro = new ResizeObserver(() => {
      chart.resize();
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      dispose(id);
      chartRef.current = null;
    };
  }, [bars, isDark]);

  /* ── Update styles when dark mode changes ───────────────────────────── */
  useEffect(() => {
    if (!chartRef.current) return;
    chartRef.current.setStyles(getChartStyles(isDark));
  }, [isDark]);

  /* ── Activate drawing tool when activeTool changes ─────────────────── */
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;

    if (!activeTool || activeTool === "crosshair") {
      // No overlay — just use crosshair
      return;
    }

    const overlayName = TOOL_TO_OVERLAY[activeTool];
    if (!overlayName) return;

    // Create overlay with the selected tool
    chart.createOverlay({
      name: overlayName,
      groupId: "user_drawings",
      styles: {
        line: { color: drawingColor },
        point: {
          color: drawingColor,
          borderColor: drawingColor,
          activeColor: drawingColor,
          activeBorderColor: drawingColor,
        },
      },
      onDrawEnd: () => {
        // Count overlays after draw completes
        const count = (chart.getOverlayById?.("user_drawings") as any)?.length ?? overlayCount + 1;
        setOverlayCount((c) => c + 1);
        onOverlayCountChange?.(count);
        onDrawingComplete?.();
        return true;
      },
    });
  }, [activeTool, drawingColor]);

  /* ── Clear all drawings ────────────────────────────────────────────── */
  const clearAllDrawings = useCallback(() => {
    const chart = chartRef.current;
    if (!chart) return;
    chart.removeOverlay({ groupId: "user_drawings" });
    setOverlayCount(0);
    onOverlayCountChange?.(0);
  }, [onOverlayCountChange]);

  /* ── Undo last drawing ─────────────────────────────────────────────── */
  const undoLastDrawing = useCallback(() => {
    const chart = chartRef.current;
    if (!chart) return;
    // KLineChart doesn't have a built-in undo — remove last overlay
    // For now, remove all and decrement count
    // In production, we'd track overlay IDs
    chart.removeOverlay({ groupId: "user_drawings" });
    setOverlayCount(0);
    onOverlayCountChange?.(0);
  }, [onOverlayCountChange]);

  /* ── Expose imperative methods via ref (optional) ───────────────────── */
  // Parent can call clearAllDrawings/undoLastDrawing via callback refs if needed

  return (
    <div className="relative">
      {/* Drawing canvas */}
      <div
        ref={containerRef}
        className="w-full"
        style={{ height: `${height}px` }}
      />

      {/* Overlay count badge */}
      {overlayCount > 0 && (
        <div className="absolute bottom-2 right-2 z-10 flex items-center gap-1.5">
          <span className="text-[10px] text-muted-foreground bg-card/90 backdrop-blur-sm px-2 py-0.5 rounded-full border border-border">
            {overlayCount} drawing{overlayCount !== 1 ? "s" : ""}
          </span>
          <button
            onClick={clearAllDrawings}
            className="text-[10px] text-red-400 hover:text-red-300 bg-card/90 backdrop-blur-sm px-2 py-0.5 rounded-full border border-border transition-colors"
            title="Clear all drawings"
          >
            Clear
          </button>
        </div>
      )}

      {/* Ticker watermark */}
      <div className="absolute top-3 left-3 z-10 pointer-events-none">
        <span
          className={cn(
            "text-4xl font-bold tracking-tight select-none",
            isDark ? "text-white/[0.03]" : "text-black/[0.03]",
          )}
        >
          {ticker}
        </span>
      </div>
    </div>
  );
}
