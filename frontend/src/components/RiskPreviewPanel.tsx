"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Shield,
  CaretDown,
  CaretUp,
  Warning,
  CircleNotch,
  Pulse,
  TrendDown,
  Lightning,
  ChartBar,
  CheckCircle,
} from "@phosphor-icons/react";
import { strategyApi } from "@/lib/api";
import type { RiskPreviewResponse } from "@/types/api";
import { cn, formatPercent, formatCurrency } from "@/lib/utils";
import { AIProfessorButton } from "@/components/AIProfessorButton";

// ── Score ring (SVG donut) ──────────────────────────────────────────────────

function ScoreRing({
  value,
  max,
  label,
  color,
}: {
  value: number;
  max: number;
  label: string;
  color: string;
}) {
  const pct = Math.min(value / max, 1);
  const r = 36;
  const circ = 2 * Math.PI * r;
  const offset = circ * (1 - pct);

  return (
    <div className="flex flex-col items-center gap-1">
      <svg width={88} height={88} viewBox="0 0 88 88">
        <circle
          cx={44}
          cy={44}
          r={r}
          fill="none"
          stroke="hsl(var(--border))"
          strokeWidth={6}
        />
        <circle
          cx={44}
          cy={44}
          r={r}
          fill="none"
          stroke={color}
          strokeWidth={6}
          strokeDasharray={circ}
          strokeDashoffset={offset}
          strokeLinecap="round"
          transform="rotate(-90 44 44)"
          className="transition-all duration-700"
        />
        <text
          x={44}
          y={44}
          textAnchor="middle"
          dominantBaseline="central"
          className="fill-foreground text-lg font-bold"
          fontSize={18}
        >
          {Math.round(value)}
        </text>
      </svg>
      <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
        {label}
      </span>
    </div>
  );
}

// ── Metric row ──────────────────────────────────────────────────────────────

function MetricRow({
  label,
  value,
  concept,
}: {
  label: string;
  value: string;
  concept?: string;
}) {
  return (
    <div className="flex items-center justify-between py-1.5">
      <span className="flex items-center gap-1 text-xs text-muted-foreground">
        {label}
        {concept && <AIProfessorButton concept={concept} size="sm" />}
      </span>
      <span className="text-xs font-semibold text-foreground">{value}</span>
    </div>
  );
}

// ── Stress test bar ─────────────────────────────────────────────────────────

const SCENARIO_LABELS: Record<string, string> = {
  "2008_crisis": "2008 Financial Crisis",
  covid_crash: "COVID-19 Crash",
  dot_com: "Dot-Com Bubble",
  flash_crash: "Flash Crash",
  mild_correction: "Mild Correction",
  bear_market: "Bear Market",
};

function StressBar({
  scenario,
  impact,
  capital,
}: {
  scenario: string;
  impact: number;
  capital: number;
}) {
  const pct = Math.abs(impact / capital) * 100;
  const barWidth = Math.min(pct / 60, 1) * 100; // scale to 60% max
  const label = SCENARIO_LABELS[scenario] ?? scenario.replace(/_/g, " ");

  return (
    <div className="space-y-0.5">
      <div className="flex items-center justify-between text-[11px]">
        <span className="text-muted-foreground">{label}</span>
        <span className="font-mono font-medium text-destructive">
          {formatCurrency(impact)}
        </span>
      </div>
      <div className="h-1.5 w-full rounded-full bg-muted">
        <div
          className="h-1.5 rounded-full bg-destructive/70 transition-all duration-500"
          style={{ width: `${barWidth}%` }}
        />
      </div>
    </div>
  );
}

// ── Main component ──────────────────────────────────────────────────────────

export default function RiskPreviewPanel({
  allocations,
  capital,
  strategyName,
  className,
}: {
  allocations: Record<string, number>;
  capital: number;
  strategyName?: string;
  className?: string;
}) {
  const [isExpanded, setIsExpanded] = useState(true);

  const hasAllocations =
    Object.values(allocations).some((v) => v > 0) && capital > 0;

  const { data, isLoading, isError, error } = useQuery<RiskPreviewResponse>({
    queryKey: ["risk-preview", allocations, capital],
    queryFn: () =>
      strategyApi.riskPreview({
        allocations,
        capital,
        strategy_name: strategyName,
      }),
    enabled: hasAllocations,
    staleTime: 60_000,
    retry: 1,
  });

  if (!hasAllocations) return null;

  const riskColor =
    (data?.risk_score ?? 5) <= 3
      ? "#22c55e"
      : (data?.risk_score ?? 5) <= 5
        ? "#3b82f6"
        : (data?.risk_score ?? 5) <= 7
          ? "#f59e0b"
          : "#ef4444";

  const divColor =
    (data?.diversification_score ?? 50) >= 70
      ? "#22c55e"
      : (data?.diversification_score ?? 50) >= 40
        ? "#f59e0b"
        : "#ef4444";

  return (
    <div
      className={cn(
        "rounded-xl border border-border bg-card overflow-hidden",
        className,
      )}
    >
      {/* Header */}
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="flex w-full items-center justify-between px-5 py-4 text-left transition-colors hover:bg-muted/50"
      >
        <div className="flex items-center gap-3">
          <div className="rounded-lg bg-primary/10 p-2">
            <Shield size={20} weight="duotone" className="text-primary" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-foreground">
              Risk Agent Assessment
            </h3>
            <p className="text-[11px] text-muted-foreground">
              Pre-creation portfolio risk analysis
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          {isLoading && (
            <CircleNotch
              size={16}
              className="animate-spin text-muted-foreground"
            />
          )}
          {data && !isLoading && (
            <span
              className="rounded-full px-2.5 py-0.5 text-[11px] font-semibold"
              style={{
                backgroundColor: `${riskColor}20`,
                color: riskColor,
              }}
            >
              {data.risk_label}
            </span>
          )}
          {isExpanded ? (
            <CaretUp size={16} className="text-muted-foreground" />
          ) : (
            <CaretDown size={16} className="text-muted-foreground" />
          )}
        </div>
      </button>

      {/* Body */}
      {isExpanded && (
        <div className="border-t border-border px-5 pb-5 pt-4">
          {isLoading && (
            <div className="flex flex-col items-center justify-center gap-2 py-8">
              <CircleNotch
                size={28}
                className="animate-spin text-primary"
              />
              <span className="text-xs text-muted-foreground">
                Analysing portfolio risk...
              </span>
            </div>
          )}

          {isError && (
            <div className="flex items-center gap-2 rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-xs text-destructive">
              <Warning size={16} weight="fill" />
              <span>
                {(error as Error)?.message ??
                  "Risk analysis unavailable. Try again later."}
              </span>
            </div>
          )}

          {data && !isLoading && (
            <div className="space-y-5">
              {/* Score rings */}
              <div className="flex items-center justify-center gap-8">
                <ScoreRing
                  value={data.risk_score}
                  max={10}
                  label="Risk Score"
                  color={riskColor}
                />
                <ScoreRing
                  value={data.diversification_score}
                  max={100}
                  label="Diversification"
                  color={divColor}
                />
              </div>

              {/* Recommendation */}
              <div className="rounded-lg bg-muted px-4 py-3 text-xs text-muted-foreground">
                <div className="mb-1 flex items-center gap-1.5">
                  <Pulse size={14} className="text-primary" />
                  <span className="font-semibold text-foreground">
                    Recommendation
                  </span>
                </div>
                {data.recommendation}
              </div>

              {/* Concentration warnings */}
              {data.concentration_warnings.length > 0 && (
                <div className="space-y-1.5">
                  {data.concentration_warnings.map((w, i) => (
                    <div
                      key={i}
                      className="flex items-start gap-2 rounded-lg border border-yellow-500/20 bg-yellow-500/5 px-3 py-2 text-[11px] text-yellow-600 dark:text-yellow-400"
                    >
                      <Warning
                        size={14}
                        weight="fill"
                        className="mt-0.5 shrink-0"
                      />
                      <span>{w}</span>
                    </div>
                  ))}
                </div>
              )}

              {/* Key metrics grid */}
              <div className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
                <div className="space-y-0 divide-y divide-border/50">
                  <MetricRow
                    label="Volatility (ann.)"
                    value={
                      data.metrics.portfolio_volatility != null
                        ? formatPercent(data.metrics.portfolio_volatility * 100)
                        : "N/A"
                    }
                    concept="Portfolio Volatility"
                  />
                  <MetricRow
                    label="Beta"
                    value={
                      data.metrics.portfolio_beta != null
                        ? data.metrics.portfolio_beta.toFixed(2)
                        : "N/A"
                    }
                    concept="Portfolio Beta"
                  />
                  <MetricRow
                    label="Sharpe Ratio"
                    value={
                      data.metrics.sharpe_ratio != null
                        ? data.metrics.sharpe_ratio.toFixed(2)
                        : "N/A"
                    }
                    concept="Sharpe Ratio"
                  />
                  <MetricRow
                    label="Sortino Ratio"
                    value={
                      data.metrics.sortino_ratio != null
                        ? data.metrics.sortino_ratio.toFixed(2)
                        : "N/A"
                    }
                    concept="Sortino Ratio"
                  />
                </div>
                <div className="space-y-0 divide-y divide-border/50">
                  <MetricRow
                    label="Max Drawdown"
                    value={
                      data.metrics.max_drawdown != null
                        ? formatPercent(data.metrics.max_drawdown * 100)
                        : "N/A"
                    }
                    concept="Maximum Drawdown"
                  />
                  <MetricRow
                    label="Value at Risk (95%)"
                    value={
                      data.metrics.var_95 != null
                        ? formatCurrency(data.metrics.var_95)
                        : "N/A"
                    }
                    concept="Value at Risk"
                  />
                  <MetricRow
                    label="CVaR (95%)"
                    value={
                      data.metrics.cvar_95 != null
                        ? formatCurrency(data.metrics.cvar_95)
                        : "N/A"
                    }
                    concept="Conditional Value at Risk"
                  />
                  <MetricRow
                    label="R-Squared"
                    value={
                      data.metrics.r_squared != null
                        ? data.metrics.r_squared.toFixed(2)
                        : "N/A"
                    }
                    concept="R-Squared"
                  />
                </div>
              </div>

              {/* Stress tests */}
              {Object.keys(data.stress_tests).length > 0 && (
                <div>
                  <h4 className="mb-3 flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
                    <Lightning size={14} className="text-yellow-400" />
                    Stress Scenarios
                    <AIProfessorButton
                      concept="Portfolio Stress Testing"
                      size="sm"
                    />
                  </h4>
                  <div className="space-y-2">
                    {Object.entries(data.stress_tests).map(
                      ([scenario, impact]) => (
                        <StressBar
                          key={scenario}
                          scenario={scenario}
                          impact={impact}
                          capital={capital}
                        />
                      ),
                    )}
                  </div>
                </div>
              )}

              {/* Footer info */}
              <div className="flex items-start gap-2 text-[10px] text-muted-foreground/60">
                <CheckCircle size={12} className="mt-0.5 shrink-0" />
                <span>
                  Based on 252-day historical data. Metrics update when you
                  adjust allocations. This is not investment advice.
                </span>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
