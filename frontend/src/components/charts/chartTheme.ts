/**
 * Shared chart theme constants — used across LWC, KLineChart, and custom components.
 *
 * Centralises colours, fonts, and sizing so every chart in the app is visually
 * consistent regardless of the underlying library.
 *
 * Batch 5a deliverable.
 */

/* ── Colour Palette ──────────────────────────────────────────────────────── */

export const CHART_COLORS = {
  /** Candle / bar positive (green family) */
  up: "#22c55e",
  upBorder: "#16a34a",
  upWick: "#16a34a",

  /** Candle / bar negative (red family) */
  down: "#ef4444",
  downBorder: "#dc2626",
  downWick: "#dc2626",

  /** Volume histogram */
  volumeUp: "rgba(34, 197, 94, 0.35)",
  volumeDown: "rgba(239, 68, 68, 0.35)",

  /** Grid & axis */
  grid: "rgba(128, 128, 128, 0.08)",
  axis: "rgba(128, 128, 128, 0.25)",
  axisLabel: "#71717a",
  crosshair: "#a1a1aa",

  /** Background */
  bgLight: "#ffffff",
  bgDark: "#0a0a0a",

  /** Overlay indicators (moving averages, Bollinger, etc.) */
  ma5: "#f59e0b",
  ma10: "#3b82f6",
  ma20: "#8b5cf6",
  ma50: "#ec4899",
  ma100: "#14b8a6",
  ma200: "#6366f1",
  ema: "#f59e0b",
  bollinger: "#8b5cf6",
  bollingerFill: "rgba(139, 92, 246, 0.08)",

  /** Sub-pane indicators */
  rsi: "#8b5cf6",
  rsiOverbought: "rgba(239, 68, 68, 0.15)",
  rsiOversold: "rgba(34, 197, 94, 0.15)",
  macdLine: "#3b82f6",
  macdSignal: "#ef4444",
  macdHistUp: "rgba(34, 197, 94, 0.5)",
  macdHistDown: "rgba(239, 68, 68, 0.5)",

  /** Drawing tools */
  trendline: "#2563eb",
  horizontalLine: "#f59e0b",
  fibonacci: "#8b5cf6",
  rectangle: "rgba(99, 102, 241, 0.15)",
  rectangleBorder: "#6366f1",
} as const;

/* ── Font ─────────────────────────────────────────────────────────────────── */

export const CHART_FONT = {
  family: "'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
  size: 11,
  axisFontSize: 10,
  tooltipFontSize: 12,
  headerFontSize: 13,
} as const;

/* ── Sizing ───────────────────────────────────────────────────────────────── */

export const CHART_SIZING = {
  /** Default chart height */
  defaultHeight: 400,
  /** Sub-indicator pane height */
  subPaneHeight: 120,
  /** Minimum chart height */
  minHeight: 250,
  /** Volume pane height ratio (% of main chart) */
  volumeRatio: 0.2,
  /** Grid line width */
  gridLineWidth: 1,
  /** Crosshair line width */
  crosshairWidth: 1,
} as const;

/* ── LWC-specific theme (Lightweight Charts v5) ──────────────────────────── */

export function getLWCTheme(isDark: boolean) {
  return {
    layout: {
      background: { color: isDark ? CHART_COLORS.bgDark : CHART_COLORS.bgLight },
      textColor: CHART_COLORS.axisLabel,
      fontFamily: CHART_FONT.family,
      fontSize: CHART_FONT.size,
    },
    grid: {
      vertLines: { color: CHART_COLORS.grid },
      horzLines: { color: CHART_COLORS.grid },
    },
    crosshair: {
      vertLine: { color: CHART_COLORS.crosshair, width: CHART_SIZING.crosshairWidth, style: 2 },
      horzLine: { color: CHART_COLORS.crosshair, width: CHART_SIZING.crosshairWidth, style: 2 },
    },
    rightPriceScale: {
      borderColor: CHART_COLORS.axis,
    },
    timeScale: {
      borderColor: CHART_COLORS.axis,
    },
  };
}

/* ── KLineChart-specific theme ───────────────────────────────────────────── */

export function getKLineTheme(isDark: boolean) {
  return {
    candle: {
      priceMark: {
        high: { color: CHART_COLORS.axisLabel },
        low: { color: CHART_COLORS.axisLabel },
        last: {
          upColor: CHART_COLORS.up,
          downColor: CHART_COLORS.down,
        },
      },
      bar: {
        upColor: CHART_COLORS.up,
        downColor: CHART_COLORS.down,
        upBorderColor: CHART_COLORS.upBorder,
        downBorderColor: CHART_COLORS.downBorder,
        upWickColor: CHART_COLORS.upWick,
        downWickColor: CHART_COLORS.downWick,
      },
    },
    grid: {
      horizontal: { color: CHART_COLORS.grid },
      vertical: { color: CHART_COLORS.grid },
    },
    xAxis: {
      axisLine: { color: CHART_COLORS.axis },
      tickLine: { color: CHART_COLORS.axis },
      tickText: { color: CHART_COLORS.axisLabel, size: CHART_FONT.axisFontSize },
    },
    yAxis: {
      axisLine: { color: CHART_COLORS.axis },
      tickLine: { color: CHART_COLORS.axis },
      tickText: { color: CHART_COLORS.axisLabel, size: CHART_FONT.axisFontSize },
    },
    crosshair: {
      horizontal: {
        line: { color: CHART_COLORS.crosshair },
        text: { color: CHART_COLORS.axisLabel },
      },
      vertical: {
        line: { color: CHART_COLORS.crosshair },
        text: { color: CHART_COLORS.axisLabel },
      },
    },
    indicator: {
      lineColors: [
        CHART_COLORS.ma5,
        CHART_COLORS.ma10,
        CHART_COLORS.ma20,
        CHART_COLORS.ma50,
        CHART_COLORS.ma100,
      ],
    },
    separator: {
      color: CHART_COLORS.axis,
    },
  };
}
