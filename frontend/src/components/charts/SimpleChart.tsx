/**
 * SimpleChart — clean gradient area chart for "Simple" chart mode.
 *
 * Features (K.2):
 *  - Green gradient fill when positive period, red when negative
 *  - Time range selector buttons (1D / 1W / 1M / 3M / 6M / 1Y / 5Y / ALL)
 *  - Performance summary strip above chart
 *  - Benchmark overlay toggle (S&P 500 as dotted line)
 *  - Responsive design using Recharts
 *
 * Phase K.2
 */
"use client";

import { useMemo, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

/* ── Types ────────────────────────────────────────────────────────────────── */

export interface SimpleChartDataPoint {
  date: string;
  close: number;
  open?: number;
  high?: number;
  low?: number;
  volume?: number;
  benchmark?: number;
}

type TimeRange = "1D" | "1W" | "1M" | "3M" | "6M" | "1Y" | "5Y" | "ALL";

const TIME_RANGES: TimeRange[] = ["1D", "1W", "1M", "3M", "6M", "1Y", "5Y", "ALL"];

const RANGE_DAYS: Record<TimeRange, number | null> = {
  "1D": 1,
  "1W": 7,
  "1M": 30,
  "3M": 90,
  "6M": 180,
  "1Y": 365,
  "5Y": 1825,
  ALL: null,
};

export interface SimpleChartProps {
  /** Price data points (must include at least `date` and `close`) */
  data: SimpleChartDataPoint[];
  /** Ticker symbol */
  ticker: string;
  /** Optional benchmark data points for overlay comparison */
  benchmarkData?: SimpleChartDataPoint[];
  /** Benchmark ticker label */
  benchmarkTicker?: string;
  /** Chart height in px */
  height?: number;
  /** CSS class */
  className?: string;
}

/* ── Helpers ──────────────────────────────────────────────────────────────── */

function formatCurrency(v: number): string {
  const n = Number(v) || 0;
  return n.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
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

function formatPct(v: number): string {
  const n = Number(v) || 0;
  return `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`;
}

/* ── Component ───────────────────────────────────────────────────────────── */

export function SimpleChart({
  data,
  ticker,
  benchmarkData,
  benchmarkTicker = "S&P 500",
  height = 400,
  className,
}: SimpleChartProps) {
  const [timeRange, setTimeRange] = useState<TimeRange>("1Y");
  const [showBenchmark, setShowBenchmark] = useState(false);

  /* ── Filter data by time range ── */
  const filteredData = useMemo(() => {
    if (!data.length) return [];
    const days = RANGE_DAYS[timeRange];
    if (days === null) return data;
    return data.slice(-days);
  }, [data, timeRange]);

  /* ── Performance stats ── */
  const stats = useMemo(() => {
    if (filteredData.length < 1) return null;
    const first = filteredData[0]!;
    const last = filteredData[filteredData.length - 1]!;
    const prev = filteredData.length >= 2 ? filteredData[filteredData.length - 2]! : last;

    const periodChange = last.close - first.close;
    const periodReturn = first.close !== 0 ? (periodChange / first.close) * 100 : 0;
    const dayChange = last.close - prev.close;
    const dayChangePct = prev.close !== 0 ? (dayChange / prev.close) * 100 : 0;

    // 52-week high/low from full data
    const yearSlice = data.slice(-365);
    const highs = yearSlice.map((d) => d.high ?? d.close);
    const lows = yearSlice.map((d) => d.low ?? d.close);
    const high52w = Math.max(...highs);
    const low52w = Math.min(...lows);

    // Volume
    const lastVol = last.volume ?? 0;

    return {
      price: last.close,
      dayChange,
      dayChangePct,
      periodReturn,
      high52w,
      low52w,
      volume: lastVol,
    };
  }, [filteredData, data]);

  /* ── Chart data with optional benchmark ── */
  const chartData = useMemo(() => {
    if (!filteredData.length) return [];
    const benchMap = new Map<string, number>();
    if (showBenchmark && benchmarkData?.length) {
      benchmarkData.forEach((b) => benchMap.set(b.date, b.close));
    }
    return filteredData.map((d) => ({
      date: d.date,
      close: d.close,
      benchmark: benchMap.get(d.date) ?? undefined,
    }));
  }, [filteredData, showBenchmark, benchmarkData]);

  const isPositive = useMemo(() => {
    if (filteredData.length < 2) return true;
    return filteredData[filteredData.length - 1]!.close >= filteredData[0]!.close;
  }, [filteredData]);

  const gradientId = isPositive ? "simpleGradientGreen" : "simpleGradientRed";
  const strokeColor = isPositive ? "#22c55e" : "#ef4444";
  const fillStart = isPositive ? "rgba(34,197,94,0.3)" : "rgba(239,68,68,0.3)";
  const fillEnd = isPositive ? "rgba(34,197,94,0.02)" : "rgba(239,68,68,0.02)";
  const isUp = (stats?.dayChange ?? 0) >= 0;

  if (!filteredData.length) {
    return (
      <div className={`flex items-center justify-center h-64 text-muted-foreground ${className ?? ""}`}>
        No chart data available
      </div>
    );
  }

  return (
    <div className={`flex flex-col bg-card rounded-xl border border-border overflow-hidden ${className ?? ""}`}>
      {/* ── Performance Summary Strip ── */}
      {stats && (
        <div className="flex items-center gap-4 px-4 py-2 border-b border-border bg-card/50 overflow-x-auto text-xs">
          <div className="flex items-center gap-2 shrink-0">
            <span className="font-bold text-sm">{ticker}</span>
            <span className="font-semibold text-sm tabular-nums">
              {formatCurrency(stats.price)}
            </span>
            <span
              className={`font-medium tabular-nums ${isUp ? "text-green-500" : "text-red-500"}`}
            >
              {formatPct(stats.dayChangePct)}
            </span>
          </div>
          <div className="h-4 w-px bg-border shrink-0" />
          <div className="flex items-center gap-1 shrink-0">
            <span className="text-muted-foreground">Period:</span>
            <span
              className={`font-medium tabular-nums ${stats.periodReturn >= 0 ? "text-green-500" : "text-red-500"}`}
            >
              {formatPct(stats.periodReturn)}
            </span>
          </div>
          <div className="h-4 w-px bg-border shrink-0" />
          <div className="flex items-center gap-1 shrink-0">
            <span className="text-muted-foreground">52w H:</span>
            <span className="tabular-nums">{formatCurrency(stats.high52w)}</span>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            <span className="text-muted-foreground">52w L:</span>
            <span className="tabular-nums">{formatCurrency(stats.low52w)}</span>
          </div>
          {stats.volume > 0 && (
            <>
              <div className="h-4 w-px bg-border shrink-0" />
              <div className="flex items-center gap-1 shrink-0">
                <span className="text-muted-foreground">Vol:</span>
                <span className="tabular-nums">{formatVolume(stats.volume)}</span>
              </div>
            </>
          )}
        </div>
      )}

      {/* ── Controls: Time Range + Benchmark Toggle ── */}
      <div className="flex items-center justify-between px-4 py-2 border-b border-border">
        {/* Time range selector */}
        <div className="flex items-center gap-0.5 bg-muted/50 rounded-lg p-0.5">
          {TIME_RANGES.map((range) => (
            <button
              key={range}
              onClick={() => setTimeRange(range)}
              className={`px-2.5 py-1 text-xs font-medium rounded-md transition-colors ${
                timeRange === range
                  ? "bg-primary text-primary-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {range}
            </button>
          ))}
        </div>

        {/* Benchmark toggle */}
        {benchmarkData && benchmarkData.length > 0 && (
          <button
            onClick={() => setShowBenchmark(!showBenchmark)}
            className={`px-3 py-1.5 text-xs font-medium rounded-md border transition-colors ${
              showBenchmark
                ? "bg-primary/10 text-primary border-primary/30"
                : "text-muted-foreground border-border hover:text-foreground hover:border-foreground/30"
            }`}
          >
            {showBenchmark ? `✓ ${benchmarkTicker}` : `📈 ${benchmarkTicker}`}
          </button>
        )}
      </div>

      {/* ── Chart ── */}
      <div className="px-2 py-3">
        <ResponsiveContainer width="100%" height={height}>
          <ComposedChart data={chartData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={fillStart} stopOpacity={1} />
                <stop offset="100%" stopColor={fillEnd} stopOpacity={1} />
              </linearGradient>
            </defs>
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="hsl(var(--border))"
              opacity={0.3}
              vertical={false}
            />
            <XAxis
              dataKey="date"
              tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
              tickFormatter={(v: string) =>
                typeof v === "string" ? v.slice(5) : v
              }
              minTickGap={50}
              axisLine={{ stroke: "hsl(var(--border))" }}
              tickLine={false}
            />
            <YAxis
              domain={["auto", "auto"]}
              tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
              tickFormatter={(v: number) => `$${(Number(v) || 0).toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`}
              orientation="right"
              axisLine={false}
              tickLine={false}
              width={70}
            />
            <Tooltip
              contentStyle={{
                background: "hsl(var(--card))",
                border: "1px solid hsl(var(--border))",
                borderRadius: 8,
                fontSize: 12,
                boxShadow: "0 4px 20px rgba(0,0,0,0.12)",
              }}
              labelFormatter={(label: string) => label}
              formatter={(value: number, name: string) => {
                if (name === "benchmark") return [formatCurrency(value), benchmarkTicker];
                return [formatCurrency(value), ticker];
              }}
              cursor={{
                stroke: "hsl(var(--muted-foreground))",
                strokeWidth: 1,
                strokeDasharray: "4 4",
                opacity: 0.4,
              }}
            />
            <Area
              type="monotone"
              dataKey="close"
              stroke={strokeColor}
              fill={`url(#${gradientId})`}
              strokeWidth={2}
              dot={false}
              name={ticker}
              isAnimationActive={false}
            />
            {showBenchmark && (
              <Line
                type="monotone"
                dataKey="benchmark"
                stroke="hsl(var(--muted-foreground))"
                strokeWidth={1.5}
                strokeDasharray="6 4"
                dot={false}
                name="benchmark"
                isAnimationActive={false}
                connectNulls
              />
            )}
            <ReferenceLine
              y={filteredData[0]?.close}
              stroke="hsl(var(--muted-foreground))"
              strokeDasharray="3 3"
              strokeWidth={0.6}
              opacity={0.4}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
