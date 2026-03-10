"use client";

import { useEffect, useState, useMemo, useCallback, useRef } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import Link from "next/link";
import { useQuery, useMutation } from "@tanstack/react-query";
import {
  ArrowLeft,
  ChartBar,
  ChartLine,
  ChartLineUp,
  MagnifyingGlass,
  CircleNotch,
  ArrowsOutSimple,
  DownloadSimple,
  Crosshair,
  SlidersHorizontal,
  Trash,
  FloppyDisk,
  Lightning,
  CaretDown,
  TrendUp,
  TrendDown,
} from "@phosphor-icons/react";
import { analyticsApi, advancedAnalyticsApi, alertsApi, useAuthStore } from "@/lib/api";
import { formatCurrency, cn } from "@/lib/utils";
import { toast } from "sonner";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { TickerSearch } from "@/components/TickerSearch";
import { useTranslation } from "@/lib/i18n";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { useChartMode } from "@/contexts/ChartModeContext";
import { useModalAccessibility } from "@/hooks/useModalAccessibility";
import {
  LazyCandlestickChart,
  LazyLineAreaChart,
  LazyVolumeChart,
  LazySubIndicatorChart,
  LazyComparisonChart,
} from "@/components/lazy-charts";
import type { ActiveIndicator, Drawing, DrawingType, DetectedPattern } from "@/components/lazy-charts/types";
import { CHART_COLORS as COLORS } from "@/components/lazy-charts/types";
import {
  TradingChart,
  SimpleChart,
  IndicatorPanel,
  SubIndicatorPane,
  DrawingToolbar,
  ChartModeToggle,
  PerformanceSummaryStrip,
  detectPatterns as detectPatternsNew,
  INDICATOR_DEFS,
  TIMEFRAMES as TF_DEFS,
  CHART_TYPES as CT_DEFS,
  type ChartMode,
  type Timeframe as TFType,
  type ChartType as CTType,
  type ActiveIndicator as NewActiveIndicator,
  type ChartDrawing,
  type DrawingToolType,
  type OHLCVBar as NewOHLCVBar,
} from "@/components/trading-chart";

interface OHLCVBar {
  date?: string;
  timestamp?: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

const TIMEFRAMES = ["1min", "5min", "15min", "1hour", "4hour", "1D", "1W", "1M"];
const CHART_TYPES = [
  { id: "candlestick", label: "Candlestick", icon: ChartBar },
  { id: "line", label: "Line", icon: ChartLine },
  { id: "area", label: "Area", icon: ChartLineUp },
];

const INDICATOR_CATALOG = [
  { name: "SMA", key: "sma", category: "Trend", overlay: true, defaultParams: { period: 20 } },
  { name: "EMA", key: "ema", category: "Trend", overlay: true, defaultParams: { period: 20 } },
  { name: "Bollinger Bands", key: "bollinger", category: "Volatility", overlay: true, defaultParams: { period: 20, std_dev: 2 } },
  { name: "VWAP", key: "vwap", category: "Volume", overlay: true, defaultParams: {} },
  { name: "RSI", key: "rsi", category: "Momentum", overlay: false, defaultParams: { period: 14 } },
  { name: "MACD", key: "macd", category: "Momentum", overlay: false, defaultParams: { fast: 12, slow: 26, signal: 9 } },
  { name: "Stochastic", key: "stochastic", category: "Momentum", overlay: false, defaultParams: { k_period: 14, d_period: 3 } },
  { name: "ADX", key: "adx", category: "Trend", overlay: false, defaultParams: { period: 14 } },
  { name: "ATR", key: "atr", category: "Volatility", overlay: false, defaultParams: { period: 14 } },
  { name: "OBV", key: "obv", category: "Volume", overlay: false, defaultParams: {} },
  { name: "CCI", key: "cci", category: "Momentum", overlay: false, defaultParams: { period: 20 } },
  { name: "Williams %R", key: "williams_r", category: "Momentum", overlay: false, defaultParams: { period: 14 } },
  { name: "ROC", key: "roc", category: "Momentum", overlay: false, defaultParams: { period: 10 } },
  { name: "MFI", key: "mfi", category: "Volume", overlay: false, defaultParams: { period: 14 } },
];

/* ── Drawing types ─────────────────────────────────────────────── */

const DRAWING_TOOLS: { type: DrawingType; label: string; labelKey: string }[] = [
  { type: "trendline", label: "Trendline", labelKey: "advanced_analytics.trendline" },
  { type: "horizontal", label: "H-Line", labelKey: "advanced_analytics.horizontal_line" },
  { type: "fibonacci", label: "Fibonacci", labelKey: "advanced_analytics.fibonacci" },
];

/* ── Pattern Detection (client-side) ──────────────────────────── */
function detectPatterns(bars: OHLCVBar[]): DetectedPattern[] {
  const patterns: DetectedPattern[] = [];
  if (bars.length < 10) return patterns;

  for (let i = 2; i < bars.length; i++) {
    const prev2 = bars[i - 2];
    const prev1 = bars[i - 1];
    const curr = bars[i];
    if (!prev2 || !prev1 || !curr) continue;

    const bodySize = Math.abs(curr.close - curr.open);
    const range = curr.high - curr.low;

    // Doji
    if (range > 0 && bodySize / range < 0.1) {
      patterns.push({ name: "Doji", startIdx: i, endIdx: i, type: "neutral", confidence: 0.7 });
    }

    // Hammer
    const lowerShadow = Math.min(curr.open, curr.close) - curr.low;
    const upperShadow = curr.high - Math.max(curr.open, curr.close);
    if (range > 0 && lowerShadow / range > 0.6 && upperShadow / range < 0.1 && bodySize / range < 0.3 && prev1.close < prev2.close) {
      patterns.push({ name: "Hammer", startIdx: i, endIdx: i, type: "bullish", confidence: 0.65 });
    }

    // Engulfing
    const prev1Body = Math.abs(prev1.close - prev1.open);
    if (bodySize > prev1Body * 1.2) {
      if (prev1.close < prev1.open && curr.close > curr.open && curr.open <= prev1.close && curr.close >= prev1.open) {
        patterns.push({ name: "Bullish Engulfing", startIdx: i - 1, endIdx: i, type: "bullish", confidence: 0.75 });
      }
      if (prev1.close > prev1.open && curr.close < curr.open && curr.open >= prev1.close && curr.close <= prev1.open) {
        patterns.push({ name: "Bearish Engulfing", startIdx: i - 1, endIdx: i, type: "bearish", confidence: 0.75 });
      }
    }

    // Three White Soldiers / Three Black Crows
    if (i >= 3) {
      if (prev2.close > prev2.open && prev1.close > prev1.open && curr.close > curr.open
        && prev1.open > prev2.open && curr.open > prev1.open
        && prev1.close > prev2.close && curr.close > prev1.close) {
        patterns.push({ name: "Three White Soldiers", startIdx: i - 2, endIdx: i, type: "bullish", confidence: 0.8 });
      }
      if (prev2.close < prev2.open && prev1.close < prev1.open && curr.close < curr.open
        && prev1.open < prev2.open && curr.open < prev1.open
        && prev1.close < prev2.close && curr.close < prev1.close) {
        patterns.push({ name: "Three Black Crows", startIdx: i - 2, endIdx: i, type: "bearish", confidence: 0.8 });
      }
    }
  }

  // Deduplicate
  const unique: DetectedPattern[] = [];
  for (const p of patterns) {
    if (!unique.find((u) => Math.abs(u.startIdx - p.startIdx) < 3 && u.name === p.name)) unique.push(p);
  }
  return unique.slice(-20);
}

function AdvancedAnalyticsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { isAuthenticated, _hasHydrated } = useAuthStore();
  const { t } = useTranslation();

  const [ticker, setTicker] = useState(searchParams.get("ticker") || "");
  const [timeframe, setTimeframe] = useState("1D");
  const [chartType, setChartType] = useState("candlestick");
  const [activeIndicators, setActiveIndicators] = useState<ActiveIndicator[]>([]);
  const [showIndicatorPanel, setShowIndicatorPanel] = useState(false);
  const indicatorModalRef = useModalAccessibility(showIndicatorPanel, () => setShowIndicatorPanel(false));
  const [srPeriod, setSrPeriod] = useState("3M");
  const [srMethod, setSrMethod] = useState("pivot_cluster");

  // ── Chart Mode (K.1.1) — from global context ──
  const { mode: chartMode, setMode: setChartMode } = useChartMode();

  // ── Expert chart state (K.3) ──
  const [expertChartType, setExpertChartType] = useState<CTType>("candlestick");
  const [expertTimeframe, setExpertTimeframe] = useState<TFType>("1D");
  const [expertIndicators, setExpertIndicators] = useState<NewActiveIndicator[]>([]);
  const [showExpertIndicatorPanel, setShowExpertIndicatorPanel] = useState(false);
  const [expertDrawings, setExpertDrawings] = useState<ChartDrawing[]>([]);
  const [expertDrawingTool, setExpertDrawingTool] = useState<DrawingToolType | null>(null);
  const [expertDrawingColor, setExpertDrawingColor] = useState("#f59e0b");
  const [showExpertPatterns, setShowExpertPatterns] = useState(false);

  // Drawing tools state
  const [drawings, setDrawings] = useState<Drawing[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      const saved = localStorage.getItem(`drawings_${ticker || "_"}`);
      return saved ? JSON.parse(saved) : [];
    } catch { return []; }
  });
  const [activeDrawingTool, setActiveDrawingTool] = useState<DrawingType | null>(null);
  const [drawingInProgress, setDrawingInProgress] = useState<number[]>([]);
  const [detectedPatterns, setDetectedPatterns] = useState<DetectedPattern[]>([]);
  const [showPatterns, setShowPatterns] = useState(false);

  // Persist drawings to localStorage
  useEffect(() => {
    if (ticker) {
      localStorage.setItem(`drawings_${ticker}`, JSON.stringify(drawings));
    }
  }, [drawings, ticker]);

  // M.1.6 – Load chart state from server on mount / ticker change
  const { data: serverChartState } = useQuery({
    queryKey: ["chart-state", ticker],
    queryFn: () => analyticsApi.chartState(ticker),
    enabled: isAuthenticated && !!ticker,
    staleTime: 5 * 60_000,
    retry: 1,
  });

  // Load drawings when ticker changes – prefer server state (M.1.6)
  useEffect(() => {
    if (!ticker) return;
    if (serverChartState) {
      // Restore drawings from server
      if (Array.isArray(serverChartState.drawings) && serverChartState.drawings.length > 0) {
        setDrawings(
          serverChartState.drawings.map((d: Record<string, unknown>) => ({
            id: crypto.randomUUID(),
            type: d.type as DrawingType,
            points: d.points as number[],
            color: (d.color as string) || "#f59e0b",
          })),
        );
      } else {
        // Server returned empty drawings – fall back to localStorage
        try {
          const saved = localStorage.getItem(`drawings_${ticker}`);
          setDrawings(saved ? JSON.parse(saved) : []);
        } catch { setDrawings([]); }
      }
      // Restore indicators from server
      if (Array.isArray(serverChartState.indicators) && serverChartState.indicators.length > 0) {
        setActiveIndicators((prev) => {
          if (prev.length > 0) return prev; // don't overwrite user changes
          return serverChartState.indicators.map((key: string) => ({ key, name: key, overlay: false, params: {}, color: "#3b82f6", data: undefined }));
        });
      }
      // Restore chart settings from server
      if (serverChartState.settings) {
        const s = serverChartState.settings;
        if (typeof s.timeframe === "string") setTimeframe(s.timeframe as string);
        if (typeof s.chart_type === "string") setChartType(s.chart_type as string);
      }
    } else {
      // No server data yet – fall back to localStorage
      try {
        const saved = localStorage.getItem(`drawings_${ticker}`);
        setDrawings(saved ? JSON.parse(saved) : []);
      } catch { setDrawings([]); }
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ticker, serverChartState]);

  const addDrawing = useCallback((type: DrawingType, price: number, idx: number) => {
    if (type === "horizontal") {
      setDrawings((prev) => [...prev, { id: crypto.randomUUID(), type, points: [price], color: "#f59e0b" }]);
      setActiveDrawingTool(null);
      return;
    }
    // Trendline / Fibonacci: need two clicks
    setDrawingInProgress((prev) => {
      if (prev.length === 0) return [idx, price];
      if (prev.length === 2) {
        const [x1, y1] = prev as [number, number];
        const newDrawing: Drawing = {
          id: crypto.randomUUID(),
          type,
          points: [x1, y1, idx, price],
          color: type === "fibonacci" ? "#8b5cf6" : "#3b82f6",
        };
        setDrawings((d) => [...d, newDrawing]);
        setActiveDrawingTool(null);
        return [];
      }
      return prev;
    });
  }, []);

  const clearDrawings = useCallback(() => {
    setDrawings([]);
    setActiveDrawingTool(null);
    setDrawingInProgress([]);
  }, []);

  useEffect(() => {
    if (_hasHydrated && !isAuthenticated) router.push("/login");
  }, [_hasHydrated, isAuthenticated, router]);

  // OHLCV Data
  const { data: ohlcvData, isLoading: loadingOhlcv } = useQuery({
    queryKey: ["ohlcv", ticker, timeframe],
    queryFn: () => analyticsApi.ohlcv(ticker, timeframe, 500),
    enabled: isAuthenticated && !!ticker,
    staleTime: 60_000,
  });

  // Support/Resistance
  const srMutation = useMutation({
    mutationFn: () => analyticsApi.supportResistance(ticker, srPeriod, srMethod),
  });

  // Entry/Exit Zones
  const { data: entryExitData } = useQuery({
    queryKey: ["entry-exit-zones", ticker],
    queryFn: () => advancedAnalyticsApi.entryExitZones(ticker),
    enabled: isAuthenticated && !!ticker,
    staleTime: 5 * 60_000,
  });

  // Chart state (includes drawings persistence)
  const saveMutation = useMutation({
    mutationFn: () =>
      analyticsApi.saveChartState(ticker, {
        timeframe,
        chart_type: chartType,
        indicators: activeIndicators.map((i) => ({ key: i.key, params: i.params })),
        drawings: drawings.map((d) => ({ type: d.type, points: d.points, color: d.color })),
        layout: "single",
      }),
    onSuccess: () => toast.success(t("advanced_analytics.save_chart")),
  });

  // ── Right-click → price alert ───────────────────────────────────────
  const handlePriceAlert = useCallback(
    (price: number) => {
      if (!ticker) return;
      const rounded = Math.round(price * 100) / 100;
      alertsApi
        .create({
          alert_type: "price",
          ticker,
          threshold: rounded,
          delivery: "in_app",
          note: `Price alert at $${rounded.toFixed(2)}`,
        })
        .then(() => toast.success(`Alert set for ${ticker} at $${rounded.toFixed(2)}`))
        .catch(() => toast.error("Failed to create price alert"));
    },
    [ticker],
  );

  // Fetch indicators when they change
  const indicatorKeys = activeIndicators.map((i) => i.key).join(",");
  const { data: indicatorData } = useQuery({
    queryKey: ["indicators", ticker, timeframe, indicatorKeys],
    queryFn: () => analyticsApi.indicators(ticker, indicatorKeys, timeframe),
    enabled: isAuthenticated && !!ticker && activeIndicators.length > 0,
    staleTime: 60_000,
  });

  // Merge indicator data
  useEffect(() => {
    if (indicatorData?.indicators) {
      setActiveIndicators((prev) =>
        prev.map((ind) => ({
          ...ind,
          data: indicatorData.indicators?.[ind.key],
        }))
      );
    }
  }, [indicatorData]);

  const addIndicator = (catalog: (typeof INDICATOR_CATALOG)[0]) => {
    if (activeIndicators.find((i) => i.key === catalog.key)) return;
    const params: Record<string, number> = {};
    for (const [k, v] of Object.entries(catalog.defaultParams)) {
      params[k] = v;
    }
    setActiveIndicators((prev) => [
      ...prev,
      {
        key: catalog.key,
        name: catalog.name,
        overlay: catalog.overlay,
        params,
        color: COLORS[prev.length % COLORS.length]!,
      },
    ]);
    setShowIndicatorPanel(false);
  };

  const removeIndicator = (key: string) => {
    setActiveIndicators((prev) => prev.filter((i) => i.key !== key));
  };

  const bars = ohlcvData?.bars || [];
  const subIndicators = activeIndicators.filter((i) => !i.overlay && i.data);

  // ── Expert OHLCV fetch (uses same data but respects expertTimeframe) ──
  const { data: expertOhlcvData } = useQuery({
    queryKey: ["ohlcv", ticker, expertTimeframe],
    queryFn: () => analyticsApi.ohlcv(ticker, expertTimeframe, 500),
    enabled: isAuthenticated && !!ticker && chartMode === "expert",
    staleTime: 60_000,
  });
  const expertBars: NewOHLCVBar[] = useMemo(() => {
    const raw = expertOhlcvData?.bars || ohlcvData?.bars || [];
    return raw.map((b: OHLCVBar) => ({
      date: b.date || b.timestamp || "",
      open: b.open,
      high: b.high,
      low: b.low,
      close: b.close,
      volume: b.volume,
    }));
  }, [expertOhlcvData, ohlcvData]);

  // ── Expert indicator data fetch ──
  const expertIndicatorKeys = expertIndicators.map((i) => i.key).join(",");
  const { data: expertIndicatorData } = useQuery({
    queryKey: ["indicators", ticker, expertTimeframe, expertIndicatorKeys],
    queryFn: () => analyticsApi.indicators(ticker, expertIndicatorKeys, expertTimeframe),
    enabled: isAuthenticated && !!ticker && expertIndicators.length > 0 && chartMode === "expert",
    staleTime: 60_000,
  });

  // Expert sub-indicators (non-overlay)
  const expertSubIndicators = useMemo(() => {
    return expertIndicators.filter((ind) => {
      const def = INDICATOR_DEFS.find((d) => d.key === ind.key);
      return def && !def.overlay;
    });
  }, [expertIndicators]);

  // Prepare chart data
  const chartData = useMemo(() => {
    return bars.map((b: OHLCVBar, idx: number) => {
      const entry: Record<string, string | number | null> = {
        date: b.date || b.timestamp || "",
        open: b.open,
        high: b.high,
        low: b.low,
        close: b.close,
        volume: b.volume,
      };
      activeIndicators.forEach((ind) => {
        if (ind.data && Array.isArray(ind.data)) {
          entry[ind.key] = ind.data[idx] ?? null;
        } else if (ind.data && typeof ind.data === "object") {
          // Compound indicators (bollinger, macd, stochastic)
          const obj = ind.data as Record<string, (number | null)[]>;
          for (const [subKey, arr] of Object.entries(obj)) {
            if (Array.isArray(arr)) {
              entry[`${ind.key}_${subKey}`] = arr[idx] ?? null;
            }
          }
        }
      });
      return entry;
    });
  }, [bars, activeIndicators]);

  // Y-axis domain: for candlestick mode, include full low–high range + 3% padding
  const yDomain = useMemo((): [number, number] | ["auto", "auto"] => {
    if (chartType !== "candlestick" || bars.length === 0) return ["auto", "auto"];
    let minLow = Infinity, maxHigh = -Infinity;
    for (const b of bars as OHLCVBar[]) {
      if (b.low < minLow) minLow = b.low;
      if (b.high > maxHigh) maxHigh = b.high;
    }
    const pad = (maxHigh - minLow) * 0.03;
    return [Math.max(0, minLow - pad), maxHigh + pad];
  }, [bars, chartType]);

  if (!_hasHydrated) return null;

  return (
    <AuthenticatedLayout titleKey="advanced_analytics.title" className="p-0">
    <div className="p-4 lg:p-6 space-y-4 stagger-in">
      {/* Top Bar */}
      <PageHeader
        title={t("advanced_analytics.title")}
        subtitle={ticker ? undefined : t("advanced_analytics.select_stock_desc")}
        actions={
          <div className="flex items-center gap-2">
            <Link href="/dashboard" className="glass-card p-2 rounded-xl hover:bg-white/10 transition" aria-label="Back to dashboard">
              <ArrowLeft size={18} weight="bold" />
            </Link>
            <AIProfessorButton concept="Technical Analysis" context={`advanced technical analysis for ${ticker}`} />
          </div>
        }
        className="mb-4"
      />

      <div className="flex flex-wrap items-center gap-3">
        {/* Ticker Search */}
        <TickerSearch
          onSelect={(sym) => setTicker(sym)}
          value={ticker}
          placeholder="Search…"
          showPopular={true}
          showFilter={false}
          compact={true}
          selectedSymbol={ticker || null}
          allowFreeText={true}
          className="flex-1 max-w-md"
        />

        {ticker && <span className="text-lg font-bold text-foreground">{ticker}</span>}
        {bars.length > 0 && (
          <span className={cn("text-lg font-semibold", (bars[bars.length - 1]?.close ?? 0) >= (bars[bars.length - 2]?.close ?? 0) ? "text-green-500" : "text-red-500")}>
            {formatCurrency(bars[bars.length - 1]?.close ?? 0)}
          </span>
        )}

        {/* Chart Mode Toggle (K.1.1) */}
        <ChartModeToggle mode={chartMode} onModeChange={setChartMode} />

        {/* Timeframes — shown in simple mode */}
        {chartMode === "simple" && (
        <div className="flex gap-0.5 glass-card rounded-xl p-0.5 ml-auto">
          {TIMEFRAMES.map((tf) => (
            <button
              key={tf}
              onClick={() => setTimeframe(tf)}
              className={cn(
                "px-3 py-2 text-xs font-medium rounded-lg transition min-h-[36px]",
                timeframe === tf ? "btn-accent" : "hover:bg-white/10 text-muted-foreground"
              )}
            >
              {tf}
            </button>
          ))}
        </div>
        )}

        <div className="flex gap-1">
          <button onClick={() => saveMutation.mutate()} className="glass-card p-2 rounded-xl hover:bg-white/10 transition" title={t("advanced_analytics.save_chart")}>
            <FloppyDisk size={16} />
          </button>
          <button
            onClick={() => {
              const chartEl = document.querySelector('.recharts-wrapper svg');
              if (!chartEl) { toast.error('No chart to export'); return; }
              const svgData = new XMLSerializer().serializeToString(chartEl);
              const svgBlob = new Blob([svgData], { type: 'image/svg+xml;charset=utf-8' });
              const url = URL.createObjectURL(svgBlob);
              const link = document.createElement('a');
              link.href = url;
              link.download = `${ticker || 'chart'}_${timeframe}_${new Date().toISOString().slice(0,10)}.svg`;
              link.click();
              URL.revokeObjectURL(url);
              toast.success('Chart exported as SVG');
            }}
            className="glass-card p-2 rounded-xl hover:bg-white/10 transition"
            title="Export chart as SVG"
          >
            <DownloadSimple size={16} />
          </button>
          <button onClick={() => setShowIndicatorPanel(!showIndicatorPanel)} className="glass-card p-2 rounded-xl hover:bg-white/10 transition" title={t("advanced_analytics.add_indicator")}>
            <SlidersHorizontal size={16} />
          </button>
        </div>
      </div>

      {/* ── Empty state when no ticker selected ── */}
      {!ticker && (
        <GlassCard hoverGlow={false} className="p-4 text-center py-20">
          <MagnifyingGlass size={40} className="mx-auto mb-3 text-muted-foreground opacity-40" />
          <p className="text-base font-medium text-foreground">{t("advanced_analytics.select_stock")}</p>
          <p className="text-sm mt-1 text-muted-foreground">{t("advanced_analytics.select_stock_desc")}</p>
        </GlassCard>
      )}

      {/* ── EXPERT MODE (K.3) — TradingView Lightweight Charts ── */}
      {chartMode === "expert" && ticker && (
        <div className="space-y-0">
          {/* Performance strip */}
          {expertBars.length > 0 && (
            <PerformanceSummaryStrip bars={expertBars} ticker={ticker} />
          )}

          <div className="flex gap-0">
            {/* Drawing toolbar — left side */}
            <DrawingToolbar
              activeTool={expertDrawingTool}
              onToolSelect={setExpertDrawingTool}
              drawings={expertDrawings}
              onClearDrawings={() => setExpertDrawings([])}
              onUndoDrawing={() => setExpertDrawings((d) => d.slice(0, -1))}
              selectedColor={expertDrawingColor}
              onColorChange={setExpertDrawingColor}
              orientation="vertical"
            />

            {/* Main chart area */}
            <div className="flex-1 min-w-0">
              <TradingChart
                bars={expertBars}
                ticker={ticker}
                timeframe={expertTimeframe}
                onTimeframeChange={setExpertTimeframe}
                chartType={expertChartType}
                onChartTypeChange={setExpertChartType}
                activeIndicators={expertIndicators}
                indicatorData={(expertIndicatorData?.indicators ?? {}) as Record<string, unknown>}
                srData={srMutation.data ? {
                  support_levels: (srMutation.data.support_levels || []).map((p: number) => ({ label: `${srMethod} ${p}`, price: p })),
                  resistance_levels: (srMutation.data.resistance_levels || []).map((p: number) => ({ label: `${srMethod} ${p}`, price: p })),
                  current_position: 'unknown',
                } : undefined}
                showPatterns={showExpertPatterns}
                drawings={expertDrawings}
                isDark={true}
                height={500}
                showVolume={true}
                onPriceClick={handlePriceAlert}
              />

              {/* Sub-indicator panes (RSI, MACD, etc.) */}
              {expertSubIndicators.map((ind) => (
                <SubIndicatorPane
                  key={ind.id}
                  indicator={ind}
                  data={expertIndicatorData?.indicators?.[ind.key]}
                  bars={expertBars}
                  isDark={true}
                  height={120}
                  onRemove={(id) => setExpertIndicators((prev) => prev.filter((i) => i.id !== id))}
                />
              ))}
            </div>

            {/* Indicator panel — right side */}
            {showExpertIndicatorPanel && (
              <div className="w-64 glass-card rounded-none rounded-r-2xl">
                <IndicatorPanel
                  activeIndicators={expertIndicators}
                  onToggle={(ind) => {
                    setExpertIndicators((prev) => {
                      const exists = prev.find((i) => i.id === ind.id);
                      if (exists) return prev.filter((i) => i.id !== ind.id);
                      return [...prev, ind];
                    });
                  }}
                  onRemove={(id) => setExpertIndicators((prev) => prev.filter((i) => i.id !== id))}
                  onParamChange={(id: string, params: Record<string, number>) => {
                    setExpertIndicators((prev) =>
                      prev.map((i) =>
                        i.id === id ? { ...i, params: { ...i.params, ...params } } : i,
                      ),
                    );
                  }}
                />
              </div>
            )}
          </div>

          {/* Expert toolbar */}
          <div className="flex items-center gap-2 px-3 py-2 glass-card rounded-none rounded-b-2xl">
            <button
              onClick={() => setShowExpertIndicatorPanel(!showExpertIndicatorPanel)}
              className={cn(
                "px-3 py-1.5 text-xs font-medium rounded-lg transition",
                showExpertIndicatorPanel ? "btn-accent" : "glass-card hover:bg-white/10 text-muted-foreground",
              )}
            >
              <SlidersHorizontal size={14} className="inline mr-1" />
              Indicators ({expertIndicators.length})
            </button>
            <button
              onClick={() => {
                setShowExpertPatterns(!showExpertPatterns);
              }}
              className={cn(
                "px-3 py-1.5 text-xs font-medium rounded-lg transition",
                showExpertPatterns ? "glass-badge-purple" : "glass-card hover:bg-white/10 text-muted-foreground",
              )}
            >
              <Lightning size={14} className="inline mr-1" />
              Patterns
            </button>
            <button
              onClick={() => srMutation.mutate()}
              disabled={srMutation.isPending}
              className="px-3 py-1.5 text-xs font-medium rounded-lg glass-card hover:bg-white/10 text-muted-foreground transition"
            >
              <Crosshair size={14} className="inline mr-1" />
              S/R
            </button>
            <button
              onClick={() => saveMutation.mutate()}
              className="px-3 py-1.5 text-xs font-medium rounded-lg glass-card hover:bg-white/10 text-muted-foreground transition"
            >
              <FloppyDisk size={14} className="inline mr-1" />
              Save
            </button>
          </div>
        </div>
      )}

      {/* ── SIMPLE MODE (K.2) — Clean gradient area chart ── */}
      {chartMode === "simple" && ticker && (
        expertBars.length > 0 ? (
        <GlassCard hoverGlow={false} className="overflow-hidden">
          <PerformanceSummaryStrip bars={expertBars} ticker={ticker} />
          <SimpleChart
            bars={expertBars}
            ticker={ticker}
            timeframe={expertTimeframe}
            onTimeframeChange={setExpertTimeframe}
            isDark={true}
            height={400}
          />
        </GlassCard>
        ) : !loadingOhlcv ? (
        <GlassCard hoverGlow={false} className="p-4 text-center py-20">
          <span className="text-muted-foreground">No data for {ticker}</span>
        </GlassCard>
        ) : null
      )}

      {/* Multi-Ticker Comparison */}
      {ticker && <ComparisonPanel activeTicker={ticker} timeframe={timeframe} />}
    </div>
    </AuthenticatedLayout>
  );
}

/* ── Multi-Ticker Comparison Panel ─────────────────────────────── */
function ComparisonPanel({ activeTicker, timeframe }: { activeTicker: string; timeframe: string }) {
  const { isAuthenticated } = useAuthStore();
  const [compareTickers, setCompareTickers] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const { t } = useTranslation();

  const allTickers = [activeTicker, ...compareTickers];

  const { data: compareData, isLoading } = useQuery({
    queryKey: ["compare", ...allTickers, timeframe],
    queryFn: () => analyticsApi.compare(allTickers, timeframe, 120),
    enabled: isAuthenticated && compareTickers.length > 0,
    staleTime: 60_000,
  });

  const addTicker = () => {
    const t = input.trim().toUpperCase();
    if (t && t !== activeTicker && !compareTickers.includes(t) && compareTickers.length < 4) {
      setCompareTickers([...compareTickers, t]);
      setInput("");
    }
  };

  // Normalize comparison data to percentage returns
  const chartData = useMemo(() => {
    if (!compareData?.series) return [];
    const series = compareData.series as Record<string, { dates: string[]; closes: number[] }>;
    const baseTicker = allTickers[0]!;
    const baseSeries = series[baseTicker];
    if (!baseSeries) return [];

    return baseSeries.dates.map((date: string, idx: number) => {
      const entry: Record<string, any> = { date };
      for (const tk of allTickers) {
        const s = series[tk];
        if (s && s.closes[0]) {
          entry[tk] = ((s.closes[idx]! - s.closes[0]) / s.closes[0]) * 100;
        }
      }
      return entry;
    });
  }, [compareData, allTickers]);

  return (
    <GlassCard hoverGlow={false} className="p-5">
      <h3 className="font-semibold mb-3 flex items-center gap-2 text-foreground">
        <ArrowsOutSimple size={18} className="text-primary" /> Compare Performance
      </h3>
      <div className="flex items-center gap-2 mb-4">
        <span className="glass-badge-purple text-xs px-2 py-1 rounded-full font-semibold">{activeTicker}</span>
        {compareTickers.map((tk) => (
          <span key={tk} className="glass-badge-muted text-xs px-2 py-1 rounded-full font-semibold flex items-center gap-1">
            {tk}
            <button onClick={() => setCompareTickers(compareTickers.filter((t) => t !== tk))} className="text-red-400 hover:text-red-600">×</button>
          </span>
        ))}
        {compareTickers.length < 4 && (
          <div className="flex items-center gap-1">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value.toUpperCase())}
              onKeyDown={(e) => e.key === "Enter" && addTicker()}
              placeholder="Add ticker…"
              className="glass-input px-2 py-1 text-xs w-24 rounded-lg"
            />
            <button onClick={addTicker} className="btn-accent text-xs px-2 py-1 rounded-lg">+</button>
          </div>
        )}
      </div>
      {compareTickers.length === 0 ? (
        <p className="text-xs text-muted-foreground">Add tickers above to compare normalized performance (% return) against {activeTicker}.</p>
      ) : isLoading ? (
        <div className="flex items-center justify-center py-8">
          <CircleNotch size={24} className="animate-spin text-primary" />
        </div>
      ) : chartData.length > 0 ? (
        <LazyComparisonChart chartData={chartData} tickers={allTickers} />
      ) : (
        <p className="text-xs text-muted-foreground">No comparison data available.</p>
      )}
    </GlassCard>
  );
}

export default function AdvancedAnalyticsPage() {
  return (
    <Suspense fallback={<div className="min-h-screen flex items-center justify-center"><CircleNotch size={32} className="animate-spin" /></div>}>
      <AdvancedAnalyticsContent />
    </Suspense>
  );
}
