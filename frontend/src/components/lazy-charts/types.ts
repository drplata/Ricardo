/** Shared types used by the lazy-loaded chart components. */

export interface ActiveIndicator {
  key: string;
  name: string;
  overlay: boolean;
  params: Record<string, number>;
  color: string;
  data?: (number | null)[] | Record<string, (number | null)[]>;
}

export type DrawingType = "trendline" | "horizontal" | "fibonacci";

export interface Drawing {
  id: string;
  type: DrawingType;
  points: number[];
  color: string;
}

export interface DetectedPattern {
  name: string;
  startIdx: number;
  endIdx: number;
  type: "bullish" | "bearish" | "neutral";
  confidence: number;
}

export interface SRData {
  resistance_levels?: { label: string; price: number }[];
  support_levels?: { label: string; price: number }[];
  current_position?: string;
}

/** Single OHLCV + indicator data point used by all analytics charts. */
export type ChartDataPoint = Record<string, any>;

export const CHART_COLORS = ["#3b82f6", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#06b6d4"];
