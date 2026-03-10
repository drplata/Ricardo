/**
 * Types for the TradingView Lightweight Charts–based Expert charting system.
 *
 * Phase K.3 — Expert Chart Rework
 */

/* ── OHLCV bar (matches backend response) ────────────────────────────────── */
export interface OHLCVBar {
  date: string;           // ISO date or datetime string
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

/* ── Timeframes ──────────────────────────────────────────────────────────── */
export type Timeframe =
  | "1min"
  | "5min"
  | "15min"
  | "1hour"
  | "4hour"
  | "1D"
  | "1W"
  | "1M";

export const TIMEFRAMES: { value: Timeframe; label: string }[] = [
  { value: "1min", label: "1m" },
  { value: "5min", label: "5m" },
  { value: "15min", label: "15m" },
  { value: "1hour", label: "1H" },
  { value: "4hour", label: "4H" },
  { value: "1D", label: "1D" },
  { value: "1W", label: "1W" },
  { value: "1M", label: "1M" },
];

/* ── Chart type ──────────────────────────────────────────────────────────── */
export type ChartType =
  | "candlestick"
  | "heikin_ashi"
  | "line"
  | "area"
  | "bar"
  | "baseline";

export const CHART_TYPES: { value: ChartType; label: string; icon: string }[] = [
  { value: "candlestick", label: "Candles", icon: "📊" },
  { value: "heikin_ashi", label: "Heikin-Ashi", icon: "🕯️" },
  { value: "line", label: "Line", icon: "📈" },
  { value: "area", label: "Area", icon: "📉" },
  { value: "bar", label: "OHLC Bar", icon: "📶" },
  { value: "baseline", label: "Baseline", icon: "⚖️" },
];

/* ── Indicator definitions ───────────────────────────────────────────────── */
export interface IndicatorParam {
  name: string;
  label: string;
  default: number;
  min: number;
  max: number;
  step: number;
}

export interface IndicatorDefinition {
  key: string;
  name: string;
  category: "trend" | "momentum" | "volatility" | "volume";
  overlay: boolean;           // true → drawn on price chart; false → sub-panel
  params: IndicatorParam[];
  color: string;
  description: string;
}

export const INDICATOR_DEFS: IndicatorDefinition[] = [
  {
    key: "sma",
    name: "Simple Moving Average",
    category: "trend",
    overlay: true,
    params: [{ name: "period", label: "Period", default: 20, min: 2, max: 500, step: 1 }],
    color: "#3b82f6",
    description: "Average closing price over N periods",
  },
  {
    key: "ema",
    name: "Exponential Moving Average",
    category: "trend",
    overlay: true,
    params: [{ name: "period", label: "Period", default: 20, min: 2, max: 500, step: 1 }],
    color: "#f59e0b",
    description: "Weighted average giving more weight to recent prices",
  },
  {
    key: "bollinger",
    name: "Bollinger Bands",
    category: "volatility",
    overlay: true,
    params: [
      { name: "period", label: "Period", default: 20, min: 5, max: 100, step: 1 },
      { name: "std_dev", label: "Std Dev", default: 2, min: 0.5, max: 5, step: 0.5 },
    ],
    color: "#8b5cf6",
    description: "Price envelope based on standard deviation",
  },
  {
    key: "vwap",
    name: "VWAP",
    category: "volume",
    overlay: true,
    params: [],
    color: "#06b6d4",
    description: "Volume-weighted average price",
  },
  {
    key: "ichimoku",
    name: "Ichimoku Cloud",
    category: "trend",
    overlay: true,
    params: [
      { name: "tenkan", label: "Tenkan", default: 9, min: 5, max: 50, step: 1 },
      { name: "kijun", label: "Kijun", default: 26, min: 10, max: 100, step: 1 },
      { name: "senkou_b", label: "Senkou B", default: 52, min: 20, max: 200, step: 1 },
    ],
    color: "#ef4444",
    description: "Multi-component trend, momentum, and S/R system",
  },
  {
    key: "rsi",
    name: "Relative Strength Index",
    category: "momentum",
    overlay: false,
    params: [{ name: "period", label: "Period", default: 14, min: 2, max: 100, step: 1 }],
    color: "#8b5cf6",
    description: "Momentum oscillator (0–100) measuring overbought/oversold conditions",
  },
  {
    key: "macd",
    name: "MACD",
    category: "momentum",
    overlay: false,
    params: [
      { name: "fast", label: "Fast", default: 12, min: 2, max: 50, step: 1 },
      { name: "slow", label: "Slow", default: 26, min: 5, max: 100, step: 1 },
      { name: "signal", label: "Signal", default: 9, min: 2, max: 50, step: 1 },
    ],
    color: "#3b82f6",
    description: "Trend-following momentum indicator",
  },
  {
    key: "stochastic",
    name: "Stochastic",
    category: "momentum",
    overlay: false,
    params: [
      { name: "k_period", label: "%K Period", default: 14, min: 2, max: 100, step: 1 },
      { name: "d_period", label: "%D Period", default: 3, min: 1, max: 30, step: 1 },
    ],
    color: "#f59e0b",
    description: "Momentum comparing close to high-low range",
  },
  {
    key: "adx",
    name: "Average Directional Index",
    category: "trend",
    overlay: false,
    params: [{ name: "period", label: "Period", default: 14, min: 5, max: 50, step: 1 }],
    color: "#10b981",
    description: "Measures trend strength regardless of direction",
  },
  {
    key: "atr",
    name: "Average True Range",
    category: "volatility",
    overlay: false,
    params: [{ name: "period", label: "Period", default: 14, min: 2, max: 100, step: 1 }],
    color: "#ef4444",
    description: "Average daily price range measuring volatility",
  },
  {
    key: "obv",
    name: "On-Balance Volume",
    category: "volume",
    overlay: false,
    params: [],
    color: "#06b6d4",
    description: "Cumulative volume flow indicator",
  },
  {
    key: "cci",
    name: "Commodity Channel Index",
    category: "momentum",
    overlay: false,
    params: [{ name: "period", label: "Period", default: 20, min: 5, max: 100, step: 1 }],
    color: "#f97316",
    description: "Measures price deviation from statistical mean",
  },
  {
    key: "williams_r",
    name: "Williams %R",
    category: "momentum",
    overlay: false,
    params: [{ name: "period", label: "Period", default: 14, min: 2, max: 100, step: 1 }],
    color: "#a855f7",
    description: "Overbought/oversold oscillator (-100 to 0)",
  },
  {
    key: "roc",
    name: "Rate of Change",
    category: "momentum",
    overlay: false,
    params: [{ name: "period", label: "Period", default: 10, min: 1, max: 100, step: 1 }],
    color: "#ec4899",
    description: "Percentage price change over N periods",
  },
  {
    key: "mfi",
    name: "Money Flow Index",
    category: "volume",
    overlay: false,
    params: [{ name: "period", label: "Period", default: 14, min: 2, max: 100, step: 1 }],
    color: "#14b8a6",
    description: "Volume-weighted RSI (0–100)",
  },
];

/* ── Active indicator instance (with user-chosen params) ─────────────────── */
export interface ActiveIndicator {
  id: string;              // unique instance id (e.g. "sma_20")
  key: string;             // indicator key (matches IndicatorDefinition.key)
  params: Record<string, number>;
  color: string;
  visible: boolean;
}

/* ── Drawing tools ───────────────────────────────────────────────────────── */
export type DrawingToolType =
  | "crosshair"
  | "trendline"
  | "horizontal"
  | "ray"
  | "fibonacci"
  | "rectangle"
  | "text";

export interface DrawingTool {
  type: DrawingToolType;
  label: string;
  icon: string;
}

export const DRAWING_TOOLS: DrawingTool[] = [
  { type: "crosshair", label: "Crosshair", icon: "⊕" },
  { type: "trendline", label: "Trend Line", icon: "╱" },
  { type: "horizontal", label: "Horizontal Line", icon: "━" },
  { type: "ray", label: "Ray", icon: "↗" },
  { type: "fibonacci", label: "Fibonacci Retracement", icon: "𝓕" },
  { type: "rectangle", label: "Rectangle", icon: "▭" },
  { type: "text", label: "Text Note", icon: "T" },
];

export interface ChartDrawing {
  id: string;
  type: DrawingToolType;
  points: { time: number; price: number }[];
  color: string;
  text?: string;
}

/* ── Chart mode toggle ───────────────────────────────────────────────────── */
export type ChartMode = "simple" | "expert";

/* ── S/R levels (from backend) ───────────────────────────────────────────── */
export interface SRLevel {
  label: string;
  price: number;
}

export interface SRData {
  resistance_levels: SRLevel[];
  support_levels: SRLevel[];
  current_position: string;
}

/* ── Pattern detection ───────────────────────────────────────────────────── */
export interface DetectedPattern {
  name: string;
  startIdx: number;
  endIdx: number;
  type: "bullish" | "bearish" | "neutral";
  confidence: number;
}

/* ── Chart state persistence ─────────────────────────────────────────────── */
export interface PersistedChartState {
  timeframe: Timeframe;
  chartType: ChartType;
  indicators: ActiveIndicator[];
  drawings: ChartDrawing[];
  mode: ChartMode;
}
