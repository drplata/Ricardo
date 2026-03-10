/**
 * trading-chart barrel export
 *
 * Phase K — TradingView Lightweight Charts integration
 */

// ── Types ──
export type {
  OHLCVBar,
  Timeframe,
  ChartType,
  ActiveIndicator,
  IndicatorDefinition,
  DrawingToolType,
  ChartDrawing,
  ChartMode,
  SRLevel,
  SRData,
  DetectedPattern,
  PersistedChartState,
} from "./types";

export {
  TIMEFRAMES,
  CHART_TYPES,
  INDICATOR_DEFS,
  DRAWING_TOOLS,
} from "./types";

// ── Utilities ──
export { toHeikinAshi } from "./heikin-ashi";
export { detectPatterns } from "./pattern-detection";
export { useChartCore } from "./useChartCore";

// ── Components ──
export { TradingChart } from "./TradingChart";
export { SimpleChart } from "./SimpleChart";
export { IndicatorPanel } from "./IndicatorPanel";
export { SubIndicatorPane } from "./SubIndicatorPane";
export { DrawingToolbar } from "./DrawingToolbar";
export { ChartModeToggle, getPersistedChartMode } from "./ChartModeToggle";
export { PerformanceSummaryStrip } from "./PerformanceSummaryStrip";
