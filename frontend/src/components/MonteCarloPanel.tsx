'use client';

import { useQuery } from "@tanstack/react-query";
import { advancedAnalyticsApi } from "@/lib/api";
import {
  Cube,
  TrendUp,
  ShieldWarning,
  Percent,
  ChartLine,
  ArrowDown,
  Spinner,
  WarningCircle,
} from "@phosphor-icons/react";

interface MonteCarloProps {
  ticker: string;
}

export default function MonteCarloPanel({ ticker }: MonteCarloProps) {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["monte-carlo", ticker],
    queryFn: () =>
      advancedAnalyticsApi.monteCarlo(ticker, {
        num_simulations: 1000,
        time_horizon_days: 252,
      }),
    enabled: !!ticker,
    staleTime: 5 * 60 * 1000,
  });

  if (isLoading) {
    return (
      <div className="bg-card border border-border rounded-xl p-6 flex items-center justify-center min-h-[200px]">
        <Spinner size={32} className="text-primary animate-spin" />
        <span className="ml-3 text-muted-foreground">Running Monte Carlo simulation...</span>
      </div>
    );
  }

  if (isError) {
    return (
      <div className="bg-card border border-border rounded-xl p-6">
        <div className="flex items-center gap-2 text-destructive">
          <WarningCircle size={20} weight="fill" />
          <span className="text-sm">
            Failed to load Monte Carlo simulation
            {error instanceof Error ? `: ${error.message}` : ""}
          </span>
        </div>
      </div>
    );
  }

  if (!data) return null;

  const pct = (v: number) => `${(v * 100).toFixed(2)}%`;

  const stats = [
    {
      label: "Expected Return",
      value: pct(data.expected_return),
      icon: TrendUp,
      color: data.expected_return >= 0 ? "text-green-400" : "text-red-400",
    },
    {
      label: "VaR 95%",
      value: pct(data.var_95),
      icon: ShieldWarning,
      color: "text-amber-400",
    },
    {
      label: "CVaR 95%",
      value: pct(data.cvar_95),
      icon: ShieldWarning,
      color: "text-orange-400",
    },
    {
      label: "Prob. of Loss",
      value: pct(data.probability_of_loss),
      icon: Percent,
      color: data.probability_of_loss > 0.5 ? "text-red-400" : "text-green-400",
    },
    {
      label: "Volatility",
      value: "volatility" in data && data.volatility != null
        ? pct(Number(data.volatility))
        : "—",
      icon: ChartLine,
      color: "text-blue-400",
    },
    {
      label: "Gain >10% Prob",
      value: "probability_of_gain_10" in data && data.probability_of_gain_10 != null
        ? pct(Number(data.probability_of_gain_10))
        : "—",
      icon: ArrowDown,
      color: data.probability_of_loss > 0.5 ? "text-red-400" : "text-green-400",
    },
  ];

  // Percentile fan chart data
  const percentiles = data.percentiles as Record<string, number[]> | undefined;
  const percentileLabels = ["p5", "p25", "p50", "p75", "p95"];
  const percentileColors: Record<string, string> = {
    p5: "bg-red-500",
    p25: "bg-orange-400",
    p50: "bg-blue-400",
    p75: "bg-green-400",
    p95: "bg-emerald-500",
  };

  // Get the last value of each percentile series for the fan display
  const fanValues: { label: string; value: number }[] = [];
  if (percentiles) {
    for (const p of percentileLabels) {
      const series = percentiles[p];
      if (series && series.length > 0) {
        fanValues.push({ label: p.toUpperCase(), value: series[series.length - 1] ?? 0 });
      }
    }
  }

  const minFan: number = fanValues.length > 0 ? Math.min(...fanValues.map((f) => f.value)) : 0;
  const maxFan: number = fanValues.length > 0 ? Math.max(...fanValues.map((f) => f.value)) : 1;
  const fanRange: number = maxFan - minFan || 1;

  return (
    <div className="bg-card border border-border rounded-xl p-6">
      {/* Header */}
      <div className="flex items-center gap-2 mb-5">
        <Cube size={24} weight="duotone" className="text-primary" />
        <h3 className="text-lg font-semibold text-foreground">Monte Carlo Simulation</h3>
        <span className="ml-auto text-xs text-muted-foreground">
          1,000 sims · 252 days
        </span>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 mb-6">
        {stats.map((s) => (
          <div
            key={s.label}
            className="bg-muted/60 border border-border/50 rounded-lg p-3"
          >
            <div className="flex items-center gap-1.5 mb-1">
              <s.icon size={14} weight="bold" className={s.color} />
              <span className="text-xs text-muted-foreground">{s.label}</span>
            </div>
            <p className={`text-lg font-semibold ${s.color}`}>{s.value}</p>
          </div>
        ))}
      </div>

      {/* Percentile Fan */}
      {fanValues.length > 0 && (
        <div>
          <h4 className="text-sm font-medium text-foreground mb-3">
            Percentile Range (P5 → P95)
          </h4>
          <div className="space-y-2">
            {fanValues.map((f) => {
              const widthPct = ((f.value - minFan) / fanRange) * 100;
              return (
                <div key={f.label} className="flex items-center gap-3">
                  <span className="text-xs text-muted-foreground w-8 text-right font-mono">
                    {f.label}
                  </span>
                  <div className="flex-1 bg-muted/60 rounded-full h-4 overflow-hidden">
                    <div
                      className={`h-full rounded-full ${percentileColors[f.label.toLowerCase()] ?? "bg-muted-foreground"} transition-all`}
                      style={{ width: `${Math.max(widthPct, 2)}%` }}
                    />
                  </div>
                  <span className="text-xs text-foreground w-20 text-right font-mono">
                    {typeof f.value === "number" ? f.value.toFixed(2) : f.value}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
