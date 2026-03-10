/**
 * PerformanceSummaryStrip — horizontal strip above the chart showing
 * key price metrics at a glance.
 *
 * Displays: current price, day change, period return, 52-week high/low, volume.
 *
 * Phase K.2.3
 */
"use client";

import { useMemo } from "react";
import { cn } from "@/lib/utils";
import type { OHLCVBar } from "./types";

/* ── Helpers ─────────────────────────────────────────────────────────────── */

function fmt(v: number, decimals = 2): string {
  return v.toLocaleString("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

function fmtVol(v: number): string {
  const n = Number(v) || 0;
  if (n >= 1e9) return `${(n / 1e9).toFixed(2)}B`;
  if (n >= 1e6) return `${(n / 1e6).toFixed(2)}M`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(1)}K`;
  return n.toString();
}

function fmtPct(v: number): string {
  const n = Number(v) || 0;
  return `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`;
}

/* ── Props ────────────────────────────────────────────────────────────────── */

interface PerformanceSummaryStripProps {
  bars: OHLCVBar[];
  ticker: string;
  /** Full 52-week bar history for high/low (optional — if not provided, uses current bars) */
  yearBars?: OHLCVBar[];
}

/* ── Component ───────────────────────────────────────────────────────────── */

export function PerformanceSummaryStrip({
  bars,
  ticker,
  yearBars,
}: PerformanceSummaryStripProps) {
  const stats = useMemo(() => {
    if (!bars.length) return null;

    const last = bars[bars.length - 1]!;
    const prev = bars.length >= 2 ? bars[bars.length - 2]! : last;
    const first = bars[0]!;

    const dayChange = last.close - prev.close;
    const dayChangePct = prev.close !== 0 ? (dayChange / prev.close) * 100 : 0;

    const periodReturn = first.close !== 0 ? ((last.close - first.close) / first.close) * 100 : 0;

    // 52-week high/low
    const refBars = yearBars && yearBars.length > 0 ? yearBars : bars;
    const high52w = Math.max(...refBars.map((b) => b.high));
    const low52w = Math.min(...refBars.map((b) => b.low));

    // Average volume (last 20 bars or all if fewer)
    const volBars = bars.slice(-20);
    const avgVol = volBars.reduce((s, b) => s + b.volume, 0) / volBars.length;

    return {
      price: last.close,
      dayChange,
      dayChangePct,
      periodReturn,
      high52w,
      low52w,
      lastVolume: last.volume,
      avgVolume: avgVol,
      open: last.open,
      high: last.high,
      low: last.low,
    };
  }, [bars, yearBars]);

  if (!stats) return null;

  const isUp = stats.dayChange >= 0;

  return (
    <div className="flex items-center gap-4 px-3 py-1.5 border-b border-border bg-card/30 overflow-x-auto text-xs">
      {/* Ticker + Price */}
      <div className="flex items-center gap-2 shrink-0">
        <span className="font-bold text-sm">{ticker}</span>
        <span className="font-semibold text-sm tabular-nums">${fmt(stats.price)}</span>
        <span
          className={cn(
            "font-medium tabular-nums",
            isUp ? "text-green-500" : "text-red-500",
          )}
        >
          {isUp ? "▲" : "▼"} {fmt(Math.abs(stats.dayChange))} ({fmtPct(stats.dayChangePct)})
        </span>
      </div>

      {/* Separator */}
      <div className="w-px h-4 bg-border shrink-0" />

      {/* Period return */}
      <div className="flex items-center gap-1 shrink-0">
        <span className="text-muted-foreground">Period:</span>
        <span
          className={cn(
            "font-medium tabular-nums",
            stats.periodReturn >= 0 ? "text-green-500" : "text-red-500",
          )}
        >
          {fmtPct(stats.periodReturn)}
        </span>
      </div>

      {/* Separator */}
      <div className="w-px h-4 bg-border shrink-0" />

      {/* O/H/L */}
      <div className="flex items-center gap-2 shrink-0">
        <span className="text-muted-foreground">O</span>
        <span className="tabular-nums">{fmt(stats.open)}</span>
        <span className="text-muted-foreground">H</span>
        <span className="tabular-nums">{fmt(stats.high)}</span>
        <span className="text-muted-foreground">L</span>
        <span className="tabular-nums">{fmt(stats.low)}</span>
      </div>

      {/* Separator */}
      <div className="w-px h-4 bg-border shrink-0" />

      {/* 52-week range */}
      <div className="flex items-center gap-1 shrink-0">
        <span className="text-muted-foreground">52W:</span>
        <span className="tabular-nums">{fmt(stats.low52w)}</span>
        <span className="text-muted-foreground">–</span>
        <span className="tabular-nums">{fmt(stats.high52w)}</span>
        {/* Visual range bar */}
        <div className="relative w-16 h-1.5 bg-muted rounded-full mx-1">
          <div
            className="absolute h-full rounded-full bg-primary"
            style={{
              left: `${((stats.price - stats.low52w) / (stats.high52w - stats.low52w || 1)) * 100}%`,
              width: "3px",
              transform: "translateX(-50%)",
            }}
          />
        </div>
      </div>

      {/* Separator */}
      <div className="w-px h-4 bg-border shrink-0" />

      {/* Volume */}
      <div className="flex items-center gap-1 shrink-0">
        <span className="text-muted-foreground">Vol:</span>
        <span className="tabular-nums">{fmtVol(stats.lastVolume)}</span>
        <span className="text-muted-foreground">Avg:</span>
        <span className="tabular-nums">{fmtVol(stats.avgVolume)}</span>
      </div>
    </div>
  );
}
