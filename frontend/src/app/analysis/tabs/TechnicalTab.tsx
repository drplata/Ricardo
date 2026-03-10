"use client";

import dynamic from "next/dynamic";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { EmptyState } from "@/components/ui/EmptyState";
import { TrendUp, TrendDown, Minus, ChartLine } from "@phosphor-icons/react";
import type { TechnicalData } from "../types";

const DynamicFallback = () => (
  <div className="p-4 text-center text-sm text-muted-foreground">
    Component unavailable — try refreshing the page.
  </div>
);
const MonteCarloPanel = dynamic(
  () => import("@/components/MonteCarloPanel").catch(() => ({ default: DynamicFallback })),
  { ssr: false },
);
const MacroDashboard = dynamic(
  () => import("@/components/MacroDashboard").catch(() => ({ default: DynamicFallback })),
  { ssr: false },
);

interface TechnicalTabProps {
  data: TechnicalData | null;
  symbol: string | null;
}

/**
 * Technical analysis tab — signal badge, indicator grid, S/R levels,
 * pattern detection, Monte Carlo panel, Macro dashboard.
 */
export function TechnicalTab({ data, symbol }: TechnicalTabProps) {
  if (!data) {
    return (
      <EmptyState
        icon={<ChartLine size={32} />}
        title="No technical data"
        description="Technical analysis data is not yet available. Run an analysis first."
      />
    );
  }

  // Map backend fields to display values
  const rawSignal = (data.signal || data.signal_label || "neutral").toLowerCase();
  const displaySignal = rawSignal.includes("buy") || rawSignal === "bullish"
    ? "BULLISH"
    : rawSignal.includes("sell") || rawSignal === "bearish"
      ? "BEARISH"
      : "NEUTRAL";
  const rawConf = data.confidence ?? data.trend_strength ?? 0;
  const confidence = rawConf <= 1 ? rawConf * 100 : rawConf;

  return (
    <div role="tabpanel" id="tabpanel-technical" aria-labelledby="tab-technical" className="space-y-6">
      {/* Signal */}
      <div className={`p-4 rounded-lg ${
        displaySignal === "BULLISH"
          ? "bg-green-500/10 dark:bg-green-500/15 border-l-4 border-green-500"
          : displaySignal === "BEARISH"
            ? "bg-red-500/10 dark:bg-red-500/15 border-l-4 border-red-500"
            : "bg-yellow-500/10 dark:bg-yellow-500/15 border-l-4 border-yellow-500"
      }`}>
        <div className="flex items-center gap-3">
          {displaySignal === "BULLISH" ? (
            <TrendUp size={24} weight="regular" className="text-green-600 dark:text-green-400" />
          ) : displaySignal === "BEARISH" ? (
            <TrendDown size={24} weight="regular" className="text-red-600 dark:text-red-400" />
          ) : (
            <Minus size={24} weight="regular" className="text-yellow-600 dark:text-yellow-400" />
          )}
          <span className="text-xl font-bold text-foreground">{displaySignal}</span>
          <span className="text-muted-foreground">Confidence: {confidence.toFixed(1)}%</span>
        </div>
      </div>

      {/* Indicators */}
      {data.indicators && (
        <div>
          <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3 flex items-center gap-2">
            Technical Indicators
            <AIProfessorButton concept="Technical Analysis Indicators" context="RSI, MACD, Moving Averages, and other technical indicators" />
          </h4>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 stagger-in">
            {Object.entries(data.indicators).map(([name, value]: [string, number | Record<string, unknown>]) => {
              let formatted: string;
              if (typeof value === "number") {
                const abs = Math.abs(value);
                if (abs >= 1e12) formatted = (value / 1e12).toFixed(2) + "T";
                else if (abs >= 1e9) formatted = (value / 1e9).toFixed(2) + "B";
                else if (abs >= 1e6) formatted = (value / 1e6).toFixed(2) + "M";
                else if (abs >= 1e4) formatted = (value / 1e3).toFixed(2) + "K";
                else formatted = value.toFixed(2);
              } else {
                formatted = JSON.stringify(value);
              }
              return (
                <div key={name} className="glass-card rounded-xl p-3">
                  <p className="text-xs text-muted-foreground uppercase flex items-center gap-1">
                    {name}
                    <AIProfessorButton concept={name} context="Technical indicator for stock analysis" size="sm" />
                  </p>
                  <p className="text-lg font-semibold text-foreground">{formatted}</p>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Support/Resistance */}
      {(data.support_levels || data.resistance_levels) && (
        <div className="grid grid-cols-2 gap-4">
          {data.support_levels && (
            <div className="glass-card rounded-xl p-4">
              <h4 className="text-sm font-semibold text-green-700 dark:text-green-400 mb-2 flex items-center gap-2">
                Support Levels
                <AIProfessorButton concept="Support Level" context="Price level where buying interest is strong" size="sm" />
              </h4>
              <div className="space-y-1">
                {data.support_levels.map((level: number, i: number) => (
                  <p key={i} className="text-green-600 dark:text-green-400 font-medium">${(Number(level) || 0).toFixed(2)}</p>
                ))}
              </div>
            </div>
          )}
          {data.resistance_levels && (
            <div className="glass-card rounded-xl p-4">
              <h4 className="text-sm font-semibold text-red-700 dark:text-red-400 mb-2 flex items-center gap-2">
                Resistance Levels
                <AIProfessorButton concept="Resistance Level" context="Price level where selling pressure is strong" size="sm" />
              </h4>
              <div className="space-y-1">
                {data.resistance_levels.map((level: number, i: number) => (
                  <p key={i} className="text-red-600 dark:text-red-400 font-medium">${(Number(level) || 0).toFixed(2)}</p>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Pattern Detection */}
      {data.patterns && data.patterns.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-foreground uppercase tracking-wider mb-3">Detected Patterns</h4>
          <div className="flex flex-wrap gap-2">
            {data.patterns.map((pattern: string, i: number) => (
              <span key={i} className="glass-badge-purple rounded-full text-sm font-medium">
                {pattern}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Summary */}
      {data.summary && (
        <div className="glass-card rounded-xl p-4">
          <h4 className="text-sm font-semibold text-foreground mb-2">Technical Summary</h4>
          <p className="text-muted-foreground">{data.summary}</p>
        </div>
      )}

      {/* Monte Carlo Simulation */}
      {symbol && (
        <div className="mt-6">
          <MonteCarloPanel ticker={symbol} />
        </div>
      )}

      {/* Economic Context / Macro Dashboard */}
      <div className="mt-6">
        <MacroDashboard />
      </div>
    </div>
  );
}
