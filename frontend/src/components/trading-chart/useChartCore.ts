/**
 * useChartCore — React hook that manages a TradingView Lightweight Charts instance.
 *
 * Handles: chart creation, theme sync, resize, series management, crosshair,
 * watermark, and cleanup.
 *
 * Phase K.3.1
 */
"use client";

import { useEffect, useRef, useCallback, useState } from "react";
import {
  createChart,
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
} from "lightweight-charts";

export interface ChartCoreOptions {
  /** Container element ref */
  containerRef: React.RefObject<HTMLDivElement | null>;
  /** Dark mode? */
  isDark: boolean;
  /** Watermark text (ticker symbol) */
  watermarkText?: string;
}

export interface ChartCoreReturn {
  chart: IChartApi | null;
  /** Force a size recalculation */
  handleResize: () => void;
}

/* ── Theme palettes ──────────────────────────────────────────────────────── */

function chartOptions(isDark: boolean, watermark?: string): DeepPartial<ChartOptions> {
  const bg = isDark ? "#0a0a0a" : "#ffffff";
  const text = isDark ? "#d4d4d8" : "#27272a";
  const grid = isDark ? "rgba(255,255,255,0.04)" : "rgba(0,0,0,0.04)";
  const border = isDark ? "#27272a" : "#e4e4e7";
  const crosshairColor = isDark ? "#71717a" : "#a1a1aa";

  return {
    layout: {
      background: { type: ColorType.Solid, color: bg },
      textColor: text,
      fontFamily: "'Inter', 'SF Pro', system-ui, sans-serif",
      fontSize: 12,
    },
    grid: {
      vertLines: { color: grid },
      horzLines: { color: grid },
    },
    crosshair: {
      mode: CrosshairMode.Normal,
      vertLine: { color: crosshairColor, width: 1, style: 3, labelBackgroundColor: border },
      horzLine: { color: crosshairColor, width: 1, style: 3, labelBackgroundColor: border },
    },
    rightPriceScale: {
      borderColor: border,
      scaleMargins: { top: 0.1, bottom: 0.2 },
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
    handleScale: {
      axisPressedMouseMove: true,
      pinch: true,
      mouseWheel: true,
    },
  };
}

/* ── Hook ─────────────────────────────────────────────────────────────────── */

export function useChartCore({ containerRef, isDark, watermarkText }: ChartCoreOptions): ChartCoreReturn {
  const chartRef = useRef<IChartApi | null>(null);

  const handleResize = useCallback(() => {
    if (!chartRef.current || !containerRef.current) return;
    const { width, height } = containerRef.current.getBoundingClientRect();
    chartRef.current.applyOptions({ width, height });
  }, [containerRef]);

  // Create / destroy chart
  useEffect(() => {
    if (!containerRef.current) return;
    const el = containerRef.current;

    const chart = createChart(el, {
      ...chartOptions(isDark, watermarkText),
      width: el.clientWidth,
      height: el.clientHeight,
    });
    chartRef.current = chart;

    // ResizeObserver for responsive behaviour
    const ro = new ResizeObserver(() => {
      const { width, height } = el.getBoundingClientRect();
      chart.applyOptions({ width, height });
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
    };
    // Only create once — theme changes handled below
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [containerRef]);

  // Sync theme
  useEffect(() => {
    chartRef.current?.applyOptions(chartOptions(isDark, watermarkText));
  }, [isDark, watermarkText]);

  return { chart: chartRef.current, handleResize };
}

/* ── Re-export LW types for downstream convenience ───────────────────────── */
export type {
  IChartApi,
  ISeriesApi,
  CandlestickData,
  LineData,
  HistogramData,
  Time,
  SeriesMarker,
};
