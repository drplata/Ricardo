"use client";

import { useQuery } from "@tanstack/react-query";
import { advancedAnalyticsApi } from "@/lib/api";
import {
  Crosshair,
  ShieldWarning,
  TrendDown,
  TrendUp,
} from "@phosphor-icons/react";
import { cn } from "@/lib/utils";
import { useTranslation } from "@/lib/i18n";

interface EntryExitZonesProps {
  ticker: string;
}

interface Zone {
  low: number;
  high: number;
  center: number;
  confluence: number;
  confidence: number;
  risk_reward?: number;
}

function formatPrice(value: number): string {
  const v = Number(value) || 0;
  return `$${v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export default function EntryExitZones({ ticker }: EntryExitZonesProps) {
  const { t } = useTranslation();

  const { data, isLoading, isError } = useQuery({
    queryKey: ["entry-exit-zones", ticker],
    queryFn: () => advancedAnalyticsApi.entryExitZones(ticker),
    enabled: !!ticker,
    staleTime: 5 * 60_000,
  });

  if (isLoading) {
    return (
      <div className="bg-card rounded-xl shadow-card border border-border p-5 animate-pulse">
        <div className="flex items-center gap-2 mb-4">
          <div className="h-5 w-5 bg-muted/50 rounded" />
          <div className="h-4 w-32 bg-muted/50 rounded" />
        </div>
        <div className="space-y-2">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-6 bg-muted/30 rounded" />
          ))}
        </div>
      </div>
    );
  }

  if (isError || !data) return null;

  const entryZones: Zone[] = data.entry_zones ?? [];
  const exitZones: Zone[] = data.exit_zones ?? [];

  return (
    <div className="bg-card rounded-xl shadow-card border border-border overflow-hidden">
      {/* Header */}
      <div className="flex items-center gap-2 px-5 py-4 border-b border-border">
        <Crosshair size={20} weight="fill" className="text-emerald-500" />
        <h3 className="text-sm font-semibold text-foreground">
          {t("entry_exit_zones.title")}
        </h3>
        <span className="ml-auto text-xs text-muted-foreground">{ticker}</span>
      </div>

      <div className="p-4 space-y-4">
        {/* Entry Zones */}
        <div>
          <p className="text-green-500 font-medium text-xs mb-1.5 flex items-center gap-1">
            <TrendUp size={14} weight="bold" />
            {t("entry_exit_zones.entry")}
          </p>
          {entryZones.length > 0 ? (
            <div className="space-y-1">
              {entryZones.map((z, i) => {
                const strength = z.confluence >= 3 ? "strong" : "moderate";
                return (
                  <div
                    key={i}
                    className="flex items-center justify-between rounded-lg px-3 py-2 bg-green-50/60 dark:bg-green-950/30 border border-green-200 dark:border-green-900"
                  >
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-green-700 dark:text-green-300">
                        {formatPrice(z.center)}
                      </span>
                      <span className="text-[10px] text-muted-foreground">
                        {formatPrice(z.low)} – {formatPrice(z.high)}
                      </span>
                    </div>
                    <span
                      className={cn(
                        "px-1.5 py-0.5 rounded text-[10px] font-medium",
                        strength === "strong"
                          ? "bg-green-500/15 text-green-600 dark:text-green-400"
                          : "bg-green-500/10 text-green-500 dark:text-green-500"
                      )}
                    >
                      {strength}
                    </span>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">{t("entry_exit_zones.none")}</p>
          )}
        </div>

        {/* Exit Zones */}
        <div>
          <p className="text-red-500 font-medium text-xs mb-1.5 flex items-center gap-1">
            <TrendDown size={14} weight="bold" />
            {t("entry_exit_zones.exit")}
          </p>
          {exitZones.length > 0 ? (
            <div className="space-y-1">
              {exitZones.map((z, i) => {
                const strength = z.confluence >= 3 ? "strong" : "moderate";
                return (
                  <div
                    key={i}
                    className="flex items-center justify-between rounded-lg px-3 py-2 bg-red-50/60 dark:bg-red-950/30 border border-red-200 dark:border-red-900"
                  >
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-red-700 dark:text-red-300">
                        {formatPrice(z.center)}
                      </span>
                      <span className="text-[10px] text-muted-foreground">
                        {formatPrice(z.low)} – {formatPrice(z.high)}
                      </span>
                    </div>
                    <span
                      className={cn(
                        "px-1.5 py-0.5 rounded text-[10px] font-medium",
                        strength === "strong"
                          ? "bg-red-500/15 text-red-600 dark:text-red-400"
                          : "bg-red-500/10 text-red-500 dark:text-red-500"
                      )}
                    >
                      {strength}
                    </span>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">{t("entry_exit_zones.none")}</p>
          )}
        </div>

        {/* Stop-loss / Risk-Reward / Confidence */}
        {(() => {
          const riskReward = exitZones[0]?.risk_reward ?? 0;
          const avgConf =
            [...entryZones, ...exitZones].reduce(
              (sum, z) => sum + (z.confidence ?? 0),
              0,
            ) / (entryZones.length + exitZones.length || 1);

          return (
            <div className="border-t pt-3 space-y-1.5">
              <div className="flex justify-between text-xs">
                <span className="text-muted-foreground flex items-center gap-1">
                  <ShieldWarning size={12} weight="bold" />
                  {t("entry_exit_zones.stop_loss")}
                </span>
                <span className="font-medium text-amber-500">
                  {formatPrice(data.stop_loss ?? 0)}
                </span>
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-muted-foreground">
                  {t("entry_exit_zones.risk_reward")}
                </span>
                <span className="font-medium">{riskReward.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-muted-foreground">
                  {t("entry_exit_zones.confidence")}
                </span>
                <span
                  className={cn(
                    "font-medium",
                    avgConf >= 0.7
                      ? "text-green-500"
                      : avgConf >= 0.4
                        ? "text-amber-500"
                        : "text-red-500",
                  )}
                >
                  {(avgConf * 100).toFixed(0)}%
                </span>
              </div>
            </div>
          );
        })()}
      </div>
    </div>
  );
}
