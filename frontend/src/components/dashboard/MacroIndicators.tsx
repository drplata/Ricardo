"use client";

import { useQuery } from "@tanstack/react-query";
import { macroApi } from "@/lib/api";
import {
  Globe,
  Minus,
  TrendDown,
  TrendUp,
  Warning,
} from "@phosphor-icons/react";
import { cn } from "@/lib/utils";
import { useTranslation } from "@/lib/i18n";

interface IndicatorEntry {
  value: number;
  date: string;
  name: string;
}

const INDICATOR_META: Record<string, { label: string; format: (v: number) => string }> = {
  FEDFUNDS: { label: "Fed Funds Rate", format: (v) => `${(Number(v) || 0).toFixed(2)}%` },
  DGS10:    { label: "10Y Treasury",   format: (v) => `${(Number(v) || 0).toFixed(2)}%` },
  UNRATE:   { label: "Unemployment",   format: (v) => `${(Number(v) || 0).toFixed(1)}%` },
  CPIAUCSL: { label: "CPI (YoY)",      format: (v) => `${(Number(v) || 0).toFixed(1)}%` },
  GDP:      { label: "GDP Growth",     format: (v) => `${(Number(v) || 0).toFixed(1)}%` },
  VIXCLS:   { label: "VIX",            format: (v) => (Number(v) || 0).toFixed(1) },
};

function signalBadge(signal: string) {
  const s = signal?.toLowerCase() ?? "";
  if (s.includes("bullish") || s.includes("positive") || s.includes("expansionary")) {
    return {
      icon: <TrendUp size={12} weight="bold" />,
      className: "bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300",
    };
  }
  if (s.includes("bearish") || s.includes("negative") || s.includes("contractionary")) {
    return {
      icon: <TrendDown size={12} weight="bold" />,
      className: "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300",
    };
  }
  return {
    icon: <Minus size={12} weight="bold" />,
    className: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/40 dark:text-yellow-300",
  };
}

function recessionColor(prob: number): string {
  if (prob < 25) return "bg-green-500";
  if (prob < 50) return "bg-yellow-500";
  if (prob < 75) return "bg-orange-500";
  return "bg-red-500";
}

export default function MacroIndicators() {
  const { t } = useTranslation();

  const { data, isLoading, isError } = useQuery({
    queryKey: ["macroDashboard"],
    queryFn: () => macroApi.dashboard(),
    staleTime: 10 * 60_000,
  });

  const indicators = data?.indicators ?? {};
  const signals = data?.signals ?? {};
  const recessionProb = data?.recession_probability ?? 0;

  const entries = Object.entries(indicators).map(([key, entry]: [string, IndicatorEntry]) => {
    const meta = INDICATOR_META[key] ?? {
      label: entry.name || key,
      format: (v: number) => (Number(v) || 0).toFixed(2),
    };
    return {
      key,
      label: meta.label,
      value: meta.format(Number(entry.value) || 0),
      signal: signals[key] ?? "neutral",
    };
  });

  return (
    <div className="card">
      {/* Header */}
      <div className="p-6 border-b border-border flex items-center justify-between">
        <h2 className="card-title flex items-center">
          <Globe size={20} weight="fill" className="mr-2 text-blue-500" />
          {t("macro.title")}
        </h2>
        {data?.last_updated && (
          <span className="text-[10px] text-muted-foreground">
            {new Date(data.last_updated).toLocaleDateString()}
          </span>
        )}
      </div>

      <div className="p-5">
        {/* Loading skeleton */}
        {isLoading && (
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="animate-pulse rounded-lg bg-muted/30 p-3 space-y-2">
                <div className="h-3 w-20 bg-muted/50 rounded" />
                <div className="h-5 w-14 bg-muted/50 rounded" />
              </div>
            ))}
          </div>
        )}

        {/* Error state */}
        {isError && (
          <div className="text-center py-6">
            <Warning size={28} weight="regular" className="text-muted-foreground mx-auto mb-2" />
            <p className="text-sm text-muted-foreground">{t("macro.error")}</p>
          </div>
        )}

        {/* Indicator tiles */}
        {!isLoading && !isError && entries.length > 0 && (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mb-4">
              {entries.slice(0, 6).map((e) => {
                const badge = signalBadge(e.signal);
                return (
                  <div key={e.key} className="rounded-lg bg-muted/40 p-3">
                    <p className="text-[10px] text-muted-foreground uppercase tracking-wider mb-1">
                      {e.label}
                    </p>
                    <p className="text-lg font-bold text-foreground">{e.value}</p>
                    <span
                      className={cn(
                        "inline-flex items-center gap-1 mt-1 px-1.5 py-0.5 rounded text-[10px] font-medium",
                        badge.className
                      )}
                    >
                      {badge.icon}
                      {e.signal}
                    </span>
                  </div>
                );
              })}
            </div>

            {/* Recession probability bar */}
            <div className="rounded-lg bg-muted/40 p-3">
              <div className="flex items-center justify-between mb-1">
                <span className="text-[10px] text-muted-foreground uppercase tracking-wider">
                  {t("macro.recession_probability")}
                </span>
                <span className={cn(
                  "text-sm font-bold",
                  recessionProb < 25 ? "text-green-500" :
                  recessionProb < 50 ? "text-yellow-500" :
                  recessionProb < 75 ? "text-orange-500" : "text-red-500"
                )}>
                  {(Number(recessionProb) || 0).toFixed(0)}%
                </span>
              </div>
              <div className="h-2 bg-muted rounded-full overflow-hidden">
                <div
                  className={cn("h-full rounded-full transition-all", recessionColor(recessionProb))}
                  style={{ width: `${Math.min(100, recessionProb)}%` }}
                />
              </div>
            </div>
          </>
        )}

        {/* Empty state */}
        {!isLoading && !isError && entries.length === 0 && (
          <div className="text-center py-6">
            <Globe size={32} weight="regular" className="text-muted-foreground mx-auto mb-2" />
            <p className="text-sm text-muted-foreground">{t("macro.no_data")}</p>
          </div>
        )}
      </div>
    </div>
  );
}
