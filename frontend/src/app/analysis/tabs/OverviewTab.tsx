"use client";

import { useState, useCallback } from "react";
import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { analysisApi, marketApi } from "@/lib/api";
import { useStreaming } from "@/hooks/useStreaming";
import { AssetClassBadge, detectAssetClassFromTicker } from "@/components/AssetClassBadge";
import {
  Sparkle,
  Lightning,
  ArrowUp,
  ArrowDown,
  Minus,
  TrendUp,
  CurrencyDollar,
  ChartBar,
  Buildings,
  Scales,
  Newspaper,
  Gavel,
  ArrowsClockwise,
  Copy,
  Check,
} from "@phosphor-icons/react";

const DynamicFallback = () => (
  <div className="p-4 text-center text-sm text-muted-foreground">
    Component unavailable — try refreshing the page.
  </div>
);
const CompanyDescription = dynamic(
  () => import("@/components/CompanyDescription").catch(() => ({ default: DynamicFallback })),
  { ssr: false },
);

/* ── Prompt Chips ──────────────────────────────────────────────────────── */

const PROMPT_CHIPS = [
  { label: "Latest outlook", prompt: "Give a concise latest market outlook for {symbol}. Cover recent price action, analyst upgrades/downgrades, and any catalysts in the next 30 days.", icon: TrendUp },
  { label: "Dividends", prompt: "Analyze {symbol}'s dividend history, payout ratio, yield trend, and sustainability. Is it a good income stock?", icon: CurrencyDollar },
  { label: "Earnings", prompt: "Summarize {symbol}'s last 4 quarterly earnings results. Highlight beats/misses, revenue growth trends, and forward guidance.", icon: ChartBar },
  { label: "Competitive position", prompt: "Analyze {symbol}'s competitive moat, market share, and positioning vs key competitors in its industry.", icon: Buildings },
  { label: "Legal / court cases", prompt: "Are there any ongoing legal issues, lawsuits, SEC investigations, or regulatory challenges facing {symbol}? Summarize recent developments.", icon: Gavel },
  { label: "Growth plans", prompt: "What are {symbol}'s strategic growth plans? Cover M&A activity, new products, geographic expansion, and capex guidance.", icon: Scales },
  { label: "News summary", prompt: "Summarize the most important news about {symbol} from the past 2 weeks. Focus on material events that could impact the stock price.", icon: Newspaper },
] as const;

/* ── Component ─────────────────────────────────────────────────────────── */

interface OverviewTabProps {
  symbol: string;
  analysisData?: {
    fundamental?: { current_price?: number; market_cap?: number; ratios?: Record<string, number | string | null>; summary?: string };
    technical?: { signal?: string; signal_label?: string };
    sentiment?: { overall_sentiment?: string; sentiment_label?: string };
  } | null;
  quote?: { price?: number | null; change?: number | null; change_percent?: number | null; volume?: number | null; high?: number | null; low?: number | null } | null;
}

export function OverviewTab({ symbol, analysisData, quote }: OverviewTabProps) {
  const [activeChip, setActiveChip] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // Streaming AI response for prompt chips
  const {
    content: streamContent,
    status: streamStatus,
    startStream,
    abort: abortStream,
    reset: resetStream,
  } = useStreaming({
    onError: (err) => console.error("Prompt chip stream error:", err),
  });

  const handleChipClick = useCallback(
    (chip: typeof PROMPT_CHIPS[number]) => {
      setActiveChip(chip.label);
      resetStream();
      startStream("/analysis/stream", {
        prompt: chip.prompt.replace("{symbol}", symbol),
        system_prompt:
          "You are a senior financial analyst. Be specific, data-driven, and concise. Use markdown formatting with headers and bullet points.",
        max_tokens: 1500,
        temperature: 0.6,
      });
    },
    [symbol, startStream, resetStream],
  );

  const handleCopy = useCallback(() => {
    if (streamContent) {
      navigator.clipboard.writeText(streamContent);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  }, [streamContent]);

  // Derive key stats
  const fundamental = analysisData?.fundamental;
  const price = quote?.price ?? fundamental?.current_price;
  const change = quote?.change;
  const changePct = quote?.change_percent;
  const ratios = fundamental?.ratios || {};
  const assetClass = detectAssetClassFromTicker(symbol);

  const keyStats = [
    { label: "Price", value: price != null ? `$${Number(price).toFixed(2)}` : "—" },
    { label: "P/E", value: ratios.pe_ratio != null ? Number(ratios.pe_ratio).toFixed(2) : "—" },
    { label: "P/B", value: ratios.pb_ratio != null ? Number(ratios.pb_ratio).toFixed(2) : "—" },
    { label: "Market Cap", value: fundamental?.market_cap ? formatLargeNumber(fundamental.market_cap) : "—" },
    { label: "Volume", value: quote?.volume ? formatLargeNumber(quote.volume) : "—" },
    { label: "Day Range", value: quote?.low != null && quote?.high != null ? `$${Number(quote.low).toFixed(2)} - $${Number(quote.high).toFixed(2)}` : "—" },
  ];

  return (
    <div role="tabpanel" id="tabpanel-overview" aria-labelledby="tab-overview" className="space-y-6">
      {/* ── Symbol Header with Asset Class Badge ─── */}
      <div className="flex flex-col sm:flex-row sm:items-center gap-4">
        <div className="flex items-center gap-3">
          <h3 className="text-3xl font-bold text-foreground">{symbol}</h3>
          <AssetClassBadge ticker={symbol} />
        </div>
        {price != null && (
          <div className="flex items-center gap-3">
            <span className="text-2xl font-semibold text-foreground">${Number(price).toFixed(2)}</span>
            {change != null && changePct != null && (
              <span className={`flex items-center gap-1 text-sm font-medium ${Number(change) >= 0 ? "text-green-600 dark:text-green-400" : "text-red-600 dark:text-red-400"}`}>
                {Number(change) >= 0 ? <ArrowUp size={14} weight="bold" /> : <ArrowDown size={14} weight="bold" />}
                {Number(change) >= 0 ? "+" : ""}
                {Number(change).toFixed(2)} ({Number(changePct).toFixed(2)}%)
              </span>
            )}
          </div>
        )}
      </div>

      {/* ── Key Stats Grid ─── */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {keyStats.map((stat) => (
          <div key={stat.label} className="glass-card rounded-xl p-3 text-center">
            <p className="text-[10px] text-muted-foreground uppercase tracking-wider">{stat.label}</p>
            <p className="text-sm font-semibold text-foreground">{stat.value}</p>
          </div>
        ))}
      </div>

      {/* ── Quick Signal Badges ─── */}
      {analysisData && (
        <div className="flex flex-wrap gap-3">
          {analysisData.technical?.signal && (
            <SignalBadge
              label="Technical"
              value={analysisData.technical.signal_label || analysisData.technical.signal}
            />
          )}
          {analysisData.sentiment?.overall_sentiment && (
            <SignalBadge
              label="Sentiment"
              value={analysisData.sentiment.sentiment_label || analysisData.sentiment.overall_sentiment}
            />
          )}
          {analysisData.fundamental?.summary && (
            <div className="flex items-center gap-2 glass-badge-muted rounded-full text-xs px-3 py-1">
              <span className="text-muted-foreground">Fundamental:</span>
              <span className="font-medium text-foreground truncate max-w-[200px]">
                {analysisData.fundamental.summary || "Analyzed"}
              </span>
            </div>
          )}
        </div>
      )}

      {/* ── AI Company Description ─── */}
      {symbol && (
        <div className="glass-card rounded-xl p-5">
          <CompanyDescription ticker={symbol} />
        </div>
      )}

      {/* ── Prompt Chips ─── */}
      <div>
        <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3 flex items-center gap-2">
          <Lightning size={16} weight="fill" className="text-amber-500" />
          Quick AI Insights
        </h4>
        <div className="flex flex-wrap gap-2">
          {PROMPT_CHIPS.map((chip) => {
            const Icon = chip.icon;
            const isActive = activeChip === chip.label;
            return (
              <button
                key={chip.label}
                onClick={() => handleChipClick(chip)}
                disabled={streamStatus === "streaming" && !isActive}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-sm font-medium transition-all ${
                  isActive
                    ? "bg-purple-100 dark:bg-purple-500/20 text-purple-700 dark:text-purple-300 ring-2 ring-purple-400/50"
                    : "glass-badge-muted hover:bg-muted/80"
                } disabled:opacity-40`}
              >
                <Icon size={14} weight="regular" />
                {chip.label}
              </button>
            );
          })}
        </div>

        {/* Streaming AI Response */}
        {(streamContent || streamStatus === "streaming") && (
          <div className="mt-4 glass-card rounded-xl p-5 relative">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Sparkle size={16} weight="fill" className="text-purple-500" />
                <span className="text-sm font-semibold text-foreground">{activeChip}</span>
                {streamStatus === "streaming" && (
                  <span className="relative flex h-2 w-2">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-purple-400 opacity-75" />
                    <span className="relative inline-flex rounded-full h-2 w-2 bg-purple-500" />
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1">
                {streamStatus === "streaming" && (
                  <button onClick={abortStream} className="text-xs text-muted-foreground hover:text-red-500 px-2 py-1 rounded">
                    Stop
                  </button>
                )}
                {streamContent && streamStatus !== "streaming" && (
                  <button onClick={handleCopy} className="text-xs text-muted-foreground hover:text-foreground px-2 py-1 rounded flex items-center gap-1">
                    {copied ? <Check size={12} /> : <Copy size={12} />}
                    {copied ? "Copied" : "Copy"}
                  </button>
                )}
              </div>
            </div>
            <div className="prose prose-sm dark:prose-invert max-w-none text-sm text-muted-foreground leading-relaxed whitespace-pre-wrap">
              {streamContent || "Generating..."}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

/* ── Helpers ────────────────────────────────────────────────────────────── */

function SignalBadge({ label, value }: { label: string; value: string }) {
  const normalized = value.toLowerCase();
  const color = normalized.includes("buy") || normalized.includes("bullish") || normalized.includes("positive")
    ? "glass-badge-green"
    : normalized.includes("sell") || normalized.includes("bearish") || normalized.includes("negative")
      ? "glass-badge-red"
      : "glass-badge-amber";
  return (
    <div className={`flex items-center gap-2 ${color} rounded-full text-xs px-3 py-1`}>
      <span className="text-muted-foreground">{label}:</span>
      <span className="font-medium">{value}</span>
    </div>
  );
}

function formatLargeNumber(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1e12) return `$${(value / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `$${(value / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `$${(value / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${(value / 1e3).toFixed(1)}K`;
  return value.toLocaleString();
}
