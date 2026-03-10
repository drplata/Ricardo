/**
 * ChartWrapper — unified chart component that renders SimpleChart or
 * the full-featured TradingChart based on the current chart mode.
 *
 * Expert mode features (via TradingChart):
 *  - 6 chart types (Candlestick, Heikin-Ashi, Line, Area, OHLC Bar, Baseline)
 *  - 15 technical indicators with configurable parameters
 *  - 7 drawing tools (trendline, horizontal, ray, fibonacci, rectangle, text, crosshair)
 *  - 11 candlestick pattern detection
 *  - Support/resistance levels
 *  - Volume histogram
 *
 * Phase K.1 / K.2 / K.3 → V8 upgrade
 */
"use client";

import { useState, useMemo, useCallback } from "react";
import dynamic from "next/dynamic";
import { useQuery } from "@tanstack/react-query";
import { useChartMode, ChartModeToggle } from "@/contexts/ChartModeContext";
import { analyticsApi, useAuthStore } from "@/lib/api";
import type { SimpleChartDataPoint } from "./SimpleChart";
import type {
  OHLCVBar,
  Timeframe,
  ChartType,
  ActiveIndicator,
  ChartDrawing,
} from "@/components/trading-chart/types";
import { INDICATOR_DEFS } from "@/components/trading-chart/types";
import type { DrawingToolType } from "@/components/trading-chart/types";

/* ── Dynamic imports — keep initial bundle lean ──────────────────────────── */

const SimpleChart = dynamic(
  () => import("./SimpleChart").then((m) => ({ default: m.SimpleChart })),
  { ssr: false, loading: () => <ChartSkeleton /> },
);

const TradingChart = dynamic(
  () =>
    import("@/components/trading-chart/TradingChart").then((m) => ({
      default: m.TradingChart,
    })),
  { ssr: false, loading: () => <ChartSkeleton /> },
);

const IndicatorPanel = dynamic(
  () =>
    import("@/components/trading-chart/IndicatorPanel").then((m) => ({
      default: m.IndicatorPanel,
    })),
  { ssr: false },
);

const SubIndicatorPane = dynamic(
  () =>
    import("@/components/trading-chart/SubIndicatorPane").then((m) => ({
      default: m.SubIndicatorPane,
    })),
  { ssr: false },
);

const DrawingToolbar = dynamic(
  () =>
    import("@/components/trading-chart/DrawingToolbar").then((m) => ({
      default: m.DrawingToolbar,
    })),
  { ssr: false },
);

const DrawingCanvas = dynamic(
  () =>
    import("@/components/trading-chart/DrawingCanvas").then((m) => ({
      default: m.DrawingCanvas,
    })),
  { ssr: false, loading: () => <ChartSkeleton /> },
);

/* ── Skeleton ─────────────────────────────────────────────────────────────── */

function ChartSkeleton() {
  return (
    <div className="flex items-center justify-center h-96 bg-card rounded-xl border border-border animate-pulse">
      <div className="text-muted-foreground text-sm">Loading chart…</div>
    </div>
  );
}

/* ── Props ────────────────────────────────────────────────────────────────── */

export interface ChartWrapperProps {
  /** Ticker symbol */
  ticker: string;
  /** Price data. Used by both simple & expert modes. */
  data: Array<{
    date: string;
    open: number;
    high: number;
    low: number;
    close: number;
    volume?: number;
  }>;
  /** Optional benchmark data for simple mode */
  benchmarkData?: SimpleChartDataPoint[];
  /** Benchmark label */
  benchmarkTicker?: string;
  /** Chart height */
  height?: number;
  /** Timeframe change handler (expert mode) */
  onTimeframeChange?: (tf: string) => void;
  /** CSS class */
  className?: string;
  /** Hide the mode toggle (e.g. when it's rendered elsewhere) */
  hideToggle?: boolean;
}

/* ── Component ───────────────────────────────────────────────────────────── */

export function ChartWrapper({
  ticker,
  data,
  benchmarkData,
  benchmarkTicker,
  height = 400,
  onTimeframeChange,
  className,
  hideToggle = false,
}: ChartWrapperProps) {
  const { mode } = useChartMode();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);

  /* ── Expert-mode state ─────────────────────────────────────────────────── */
  const [chartType, setChartType] = useState<ChartType>("candlestick");
  const [timeframe, setTimeframe] = useState<Timeframe>("1D");
  const [activeIndicators, setActiveIndicators] = useState<ActiveIndicator[]>(
    [],
  );
  const [drawings, setDrawings] = useState<ChartDrawing[]>([]);
  const [activeTool, setActiveTool] = useState<DrawingToolType | null>(null);
  const [drawingColor, setDrawingColor] = useState("#2563eb");
  const [showIndicatorPanel, setShowIndicatorPanel] = useState(false);
  const [drawingMode, setDrawingMode] = useState(false);

  /* ── Bridge data shape: volume optional → required for TradingChart ───── */
  const bars: OHLCVBar[] = useMemo(
    () =>
      data.map((d) => ({
        date: d.date,
        open: d.open,
        high: d.high,
        low: d.low,
        close: d.close,
        volume: d.volume ?? 0,
      })),
    [data],
  );

  /* ── Fetch indicator data from backend when indicators are active ─────── */
  const indicatorKeys = activeIndicators.map((i) => i.key).join(",");

  const { data: indicatorResponse } = useQuery({
    queryKey: ["chart-indicators", ticker, timeframe, indicatorKeys],
    queryFn: () => analyticsApi.indicators(ticker, indicatorKeys, timeframe),
    enabled:
      mode === "expert" &&
      isAuthenticated &&
      !!ticker &&
      activeIndicators.length > 0,
    staleTime: 60_000,
  });

  const indicatorData = useMemo(
    () => (indicatorResponse?.indicators ?? {}) as Record<string, unknown>,
    [indicatorResponse],
  );

  /* ── Timeframe handler: notify parent and update internal state ───────── */
  const handleTimeframeChange = useCallback(
    (tf: Timeframe) => {
      setTimeframe(tf);
      onTimeframeChange?.(tf);
    },
    [onTimeframeChange],
  );

  /* ── Indicator management ──────────────────────────────────────────────── */
  const handleToggleIndicator = useCallback((indicator: ActiveIndicator) => {
    setActiveIndicators((prev) => {
      const exists = prev.find((i) => i.id === indicator.id);
      if (exists) return prev.filter((i) => i.id !== indicator.id);
      return [...prev, indicator];
    });
  }, []);

  const handleRemoveIndicator = useCallback((id: string) => {
    setActiveIndicators((prev) => prev.filter((i) => i.id !== id));
  }, []);

  const handleIndicatorParamChange = useCallback(
    (id: string, params: Record<string, number>) => {
      setActiveIndicators((prev) =>
        prev.map((i) => (i.id === id ? { ...i, params } : i)),
      );
    },
    [],
  );

  /* ── Drawing management ────────────────────────────────────────────────── */
  const handleAddDrawing = useCallback((drawing: ChartDrawing) => {
    setDrawings((prev) => [...prev, drawing]);
  }, []);

  const handleRemoveDrawing = useCallback((id: string) => {
    setDrawings((prev) => prev.filter((d) => d.id !== id));
  }, []);

  const handleUndoDrawing = useCallback(() => {
    setDrawings((prev) => prev.slice(0, -1));
  }, []);

  const handleClearDrawings = useCallback(() => {
    setDrawings([]);
    setActiveTool(null);
  }, []);

  /* ── Sub-indicators (non-overlay: RSI, MACD, Stochastic, etc.) ─────── */
  const subIndicators = activeIndicators.filter(
    (i) => {
      const def = INDICATOR_DEFS.find((d) => d.key === i.key);
      return def && !def.overlay;
    },
  );

  /* ── Render ─────────────────────────────────────────────────────────── */
  return (
    <div className={`relative ${className ?? ""}`}>
      {/* Mode toggle — pinned top-right */}
      {!hideToggle && (
        <div className="absolute top-2 right-2 z-10">
          <ChartModeToggle />
        </div>
      )}

      {mode === "simple" ? (
        <SimpleChart
          ticker={ticker}
          data={data as SimpleChartDataPoint[]}
          benchmarkData={benchmarkData}
          benchmarkTicker={benchmarkTicker}
          height={height}
        />
      ) : (
        <div className="flex flex-col gap-0">
          {/* ── Toolbar row ───────────────────────────────────────────── */}
          <div className="flex items-center gap-2 px-2 py-1.5 bg-card border border-border rounded-t-xl">
            {/* Analysis / Draw mode toggle */}
            <div className="flex items-center gap-0.5 bg-muted/50 rounded-lg p-0.5">
              <button
                onClick={() => setDrawingMode(false)}
                className={`px-2.5 py-1 text-xs font-medium rounded-md transition-colors ${
                  !drawingMode
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                📊 Analysis
              </button>
              <button
                onClick={() => setDrawingMode(true)}
                className={`px-2.5 py-1 text-xs font-medium rounded-md transition-colors ${
                  drawingMode
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                ✏️ Draw
              </button>
            </div>

            <div className="h-5 w-px bg-border" />

            {/* Indicator toggle (only in analysis mode) */}
            {!drawingMode && (
              <button
                onClick={() => setShowIndicatorPanel((p) => !p)}
                className={`px-2.5 py-1 text-xs font-medium rounded-md transition-colors ${
                  showIndicatorPanel
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted text-muted-foreground hover:text-foreground"
                }`}
                title="Toggle indicators panel"
              >
                📊 Indicators
                {activeIndicators.length > 0 && (
                  <span className="ml-1 bg-primary/20 text-primary text-[10px] px-1 rounded">
                    {activeIndicators.length}
                  </span>
                )}
              </button>
            )}

            {/* Drawing toolbar */}
            <DrawingToolbar
              activeTool={activeTool}
              onToolSelect={setActiveTool}
              drawings={drawings}
              onUndoDrawing={handleUndoDrawing}
              onClearDrawings={handleClearDrawings}
              selectedColor={drawingColor}
              onColorChange={setDrawingColor}
              orientation="horizontal"
            />
          </div>

          {/* ── Main chart area ───────────────────────────────────────── */}
          <div className="flex">
            <div className="flex-1 min-w-0">
              {drawingMode ? (
                <DrawingCanvas
                  bars={bars}
                  ticker={ticker}
                  height={height}
                  activeTool={activeTool}
                  drawingColor={drawingColor}
                  onDrawingComplete={() => setActiveTool(null)}
                />
              ) : (
                <TradingChart
                  bars={bars}
                  ticker={ticker}
                  timeframe={timeframe}
                  onTimeframeChange={handleTimeframeChange}
                  chartType={chartType}
                  onChartTypeChange={setChartType}
                  activeIndicators={activeIndicators}
                  indicatorData={indicatorData}
                  showPatterns
                  drawings={drawings}
                  height={height}
                  showVolume
                />
              )}
            </div>

            {/* ── Indicator panel (slide-in from right, analysis mode only) */}
            {!drawingMode && showIndicatorPanel && (
              <div className="w-64 border-l border-border overflow-y-auto max-h-[500px]">
                <IndicatorPanel
                  activeIndicators={activeIndicators}
                  onToggle={handleToggleIndicator}
                  onRemove={handleRemoveIndicator}
                  onParamChange={handleIndicatorParamChange}
                />
              </div>
            )}
          </div>

          {/* ── Sub-indicator panes (RSI, MACD, etc. — analysis mode only) */}
          {!drawingMode && subIndicators.map((ind) => {
            const indData = indicatorData[ind.key];
            if (!indData) return null;
            return (
              <SubIndicatorPane
                key={ind.id}
                indicator={ind}
                data={indData}
                bars={bars}
                height={120}
                onRemove={() =>
                  setActiveIndicators((prev) =>
                    prev.filter((i) => i.id !== ind.id),
                  )
                }
              />
            );
          })}
        </div>
      )}
    </div>
  );
}
