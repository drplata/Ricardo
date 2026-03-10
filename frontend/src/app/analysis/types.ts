/**
 * Shared types for the Analysis page and its tab components.
 *
 * Extracted from the monolithic page.tsx so every tab file imports from
 * one place and stays in sync.
 */

export interface WatchlistItem {
  id?: string;
  symbol: string;
  name?: string;
  addedAt?: string;
}

export interface OHLCDataPoint {
  date?: string;
  timestamp?: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

export interface WACCComponents {
  risk_free_rate?: number;
  equity_risk_premium?: number;
  beta?: number;
  equity_weight?: number;
  debt_weight?: number;
  cost_of_equity?: number;
  cost_of_debt?: number;
  tax_rate?: number;
  computed_wacc?: number;
}

export interface FundamentalData {
  verdict: string;
  confidence?: number;
  upside_potential?: number;
  current_price?: number;
  dcf_value?: number;
  fmp_dcf_value?: number;
  ddm_value?: number;
  comparable_value?: number;
  intrinsic_value?: number;
  ratios?: Record<string, number | string | null>;
  summary?: string;
  wacc_used?: number;
  wacc_components?: WACCComponents;
}

export interface TechnicalData {
  signal?: string;
  signal_label?: string;
  confidence?: number;
  trend_strength?: number;
  indicators?: Record<string, number | Record<string, unknown>>;
  support_levels?: number[];
  resistance_levels?: number[];
  patterns?: string[];
  summary?: string;
}

export interface SentimentNewsItem {
  title?: string;
  source?: string;
  date?: string;
  url?: string;
  sentiment_score?: number;
  sentiment_label?: string;
  panic_keywords?: string[];
  model_used?: string;
}

export interface SentimentData {
  /** Backend sends "sentiment_label" — mapped via alias */
  overall_sentiment?: string;
  sentiment_label?: string;
  sentiment_score?: number;
  news_sentiment?: number;
  social_sentiment?: number;
  key_topics?: string[];
  recent_headlines?: Headline[];
  summary?: string;
  /** Rich fields from SentimentScoutAgent */
  panic_detected?: boolean;
  panic_keywords?: string[];
  panic_severity?: string;
  news_analyzed?: number;
  news_items?: SentimentNewsItem[];
  confidence?: number;
  model_used?: string;
  company_name?: string;
  ticker?: string;
}

export type Headline = { title?: string; source?: string } | string;

export interface AgentOpinion {
  agent?: string;
  stance?: string;
  confidence?: number;
  reasoning?: string;
  opinion?: string;
  summary?: string;
  error?: string;
}

export interface DebateEntry {
  speaker?: string;
  agent?: string;
  message?: string;
  content?: string;
}

export interface ApiError {
  response?: { data?: { detail?: string } };
  message?: string;
}

/** Action verdict colours used in the AI verdict banner and fundamental tab. */
export const VERDICT_COLORS: Record<string, { bg: string; text: string; border: string }> = {
  STRONG_BUY: { bg: "bg-green-500/10 dark:bg-green-500/20", text: "text-green-700 dark:text-green-400", border: "border-green-500" },
  BUY: { bg: "bg-green-500/10 dark:bg-green-500/15", text: "text-green-600 dark:text-green-400", border: "border-green-400" },
  HOLD: { bg: "bg-yellow-500/10 dark:bg-yellow-500/20", text: "text-yellow-700 dark:text-yellow-400", border: "border-yellow-500" },
  SELL: { bg: "bg-red-500/10 dark:bg-red-500/15", text: "text-red-600 dark:text-red-400", border: "border-red-400" },
  STRONG_SELL: { bg: "bg-red-500/10 dark:bg-red-500/20", text: "text-red-700 dark:text-red-400", border: "border-red-500" },
  ETF_INDEX: { bg: "bg-primary/5", text: "text-primary", border: "border-primary" },
  INSUFFICIENT_DATA: { bg: "bg-background", text: "text-muted-foreground", border: "border-border" },
};

export type AnalysisTab = "overview" | "chart" | "fundamental" | "technical" | "sentiment" | "committee";
