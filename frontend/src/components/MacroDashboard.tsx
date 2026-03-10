"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { macroApi } from "@/lib/api";
import type {
  InternationalMacroResponse,
  MacroRegimeResponse,
} from "@/types/api";
import {
  Globe,
  GlobeHemisphereWest,
  TrendUp,
  TrendDown,
  Minus,
  Warning,
  Lightning,
} from "@phosphor-icons/react";

interface MacroDashboardProps {
  ticker?: string;
}

interface IndicatorEntry {
  value: number;
  date: string;
  name: string;
}

type TabKey = "us" | "international" | "regime";

// ─── Region options ─────────────────────────────────────────────────────────

const REGIONS = [
  { key: "eurozone", label: "Eurozone" },
  { key: "uk", label: "United Kingdom" },
  { key: "japan", label: "Japan" },
  { key: "china", label: "China" },
  { key: "global", label: "Global (OECD)" },
] as const;

type RegionKey = (typeof REGIONS)[number]["key"];

// ─── Helpers ─────────────────────────────────────────────────────────────────

const INDICATOR_META: Record<
  string,
  { label: string; format: (v: number) => string }
> = {
  FEDFUNDS: {
    label: "Fed Funds Rate",
    format: (v) => `${(Number(v) || 0).toFixed(2)}%`,
  },
  DGS10: {
    label: "10Y Treasury",
    format: (v) => `${(Number(v) || 0).toFixed(2)}%`,
  },
  UNRATE: {
    label: "Unemployment",
    format: (v) => `${(Number(v) || 0).toFixed(1)}%`,
  },
  CPIAUCSL: {
    label: "CPI (YoY)",
    format: (v) => `${(Number(v) || 0).toFixed(1)}%`,
  },
  GDP: {
    label: "GDP Growth",
    format: (v) => `${(Number(v) || 0).toFixed(1)}%`,
  },
  T10Y2Y: {
    label: "10Y-2Y Spread",
    format: (v) => `${(Number(v) || 0).toFixed(2)}%`,
  },
  VIXCLS: { label: "VIX", format: (v) => (Number(v) || 0).toFixed(1) },
};

function signalColor(signal: string): string {
  const s = signal?.toLowerCase() ?? "";
  if (
    s.includes("bullish") ||
    s.includes("positive") ||
    s.includes("expansionary")
  )
    return "bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300";
  if (
    s.includes("bearish") ||
    s.includes("negative") ||
    s.includes("contractionary")
  )
    return "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300";
  return "bg-yellow-100 text-yellow-700 dark:bg-yellow-900 dark:text-yellow-300";
}

function signalIcon(signal: string) {
  const s = signal?.toLowerCase() ?? "";
  if (
    s.includes("bullish") ||
    s.includes("positive") ||
    s.includes("expansionary")
  )
    return <TrendUp size={14} weight="bold" className="text-green-600" />;
  if (
    s.includes("bearish") ||
    s.includes("negative") ||
    s.includes("contractionary")
  )
    return <TrendDown size={14} weight="bold" className="text-red-600" />;
  return <Minus size={14} weight="bold" className="text-yellow-600" />;
}

function recessionBarColor(probability: number): string {
  if (probability < 25) return "bg-green-500";
  if (probability < 50) return "bg-yellow-500";
  if (probability < 75) return "bg-orange-500";
  return "bg-red-500";
}

function regimeBadge(regime: string) {
  switch (regime) {
    case "bull":
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300">
          <TrendUp size={12} weight="bold" /> Bull
        </span>
      );
    case "bear":
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300">
          <TrendDown size={12} weight="bold" /> Bear
        </span>
      );
    default:
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold bg-yellow-100 text-yellow-700 dark:bg-yellow-900 dark:text-yellow-300">
          <Minus size={12} weight="bold" /> Neutral
        </span>
      );
  }
}

function regimeSignalColor(signal: string): string {
  const bearish = ["Crisis", "Inverted", "Stress"];
  const bullish = ["Calm", "Normal", "Healthy"];
  if (bearish.includes(signal)) return "text-red-600 dark:text-red-400";
  if (bullish.includes(signal)) return "text-green-600 dark:text-green-400";
  return "text-yellow-600 dark:text-yellow-400";
}

/** Format unit-aware international indicator values. */
function formatIntlValue(
  value: number | null | undefined,
  unit: string,
): string {
  const v = Number(value) || 0;
  if (unit === "percent" || unit === "%") return `${v.toFixed(2)}%`;
  if (unit === "index") return v.toFixed(1);
  return v.toFixed(2);
}

// ─── Tabs ───────────────────────────────────────────────────────────────────

const TABS: { key: TabKey; label: string; icon: typeof Globe }[] = [
  { key: "us", label: "US Economy", icon: Globe },
  { key: "international", label: "International", icon: GlobeHemisphereWest },
  { key: "regime", label: "Regime", icon: Lightning },
];

// ─── Component ──────────────────────────────────────────────────────────────

export default function MacroDashboard({ ticker }: MacroDashboardProps) {
  const [activeTab, setActiveTab] = useState<TabKey>("us");
  const [region, setRegion] = useState<RegionKey>("eurozone");

  // ── US dashboard query ──────────────────────────────────────────────────
  const usDashboard = useQuery({
    queryKey: ["macroDashboard"],
    queryFn: () => macroApi.dashboard(),
    staleTime: 10 * 60_000,
    enabled: activeTab === "us",
  });

  // ── International query (fetches on tab + region change) ────────────────
  const intlDashboard = useQuery<InternationalMacroResponse>({
    queryKey: ["macroInternational", region],
    queryFn: () => macroApi.international(region),
    staleTime: 10 * 60_000,
    enabled: activeTab === "international",
  });

  // ── Regime query ────────────────────────────────────────────────────────
  const regimeQuery = useQuery<MacroRegimeResponse>({
    queryKey: ["macroRegime"],
    queryFn: () => macroApi.regime(),
    staleTime: 5 * 60_000,
    enabled: activeTab === "regime",
  });

  // ── US indicator entries ────────────────────────────────────────────────
  const indicators = usDashboard.data?.indicators ?? {};
  const signals = usDashboard.data?.signals ?? {};
  const recessionProb = usDashboard.data?.recession_probability ?? 0;

  const usEntries = Object.entries(indicators).map(
    ([key, entry]: [string, IndicatorEntry]) => {
      const meta = INDICATOR_META[key] ?? {
        label: entry.name || key,
        format: (v: number) => (Number(v) || 0).toFixed(2),
      };
      return {
        key,
        label: meta.label,
        value: meta.format(Number(entry.value) || 0),
        signal: (signals as Record<string, string>)[key] ?? "neutral",
      };
    },
  );

  return (
    <div className="bg-card rounded-xl shadow-card border border-border overflow-hidden">
      {/* Header with tabs */}
      <div className="border-b border-border">
        <div className="flex items-center gap-2 px-5 py-3">
          <Globe size={20} weight="fill" className="text-blue-500" />
          <h3 className="text-sm font-semibold text-foreground">
            Economic Context
          </h3>
        </div>
        <div className="flex px-3 gap-1" data-testid="macro-tabs">
          {TABS.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`flex items-center gap-1.5 px-3 py-2 text-xs font-medium rounded-t-lg transition-colors ${
                activeTab === tab.key
                  ? "bg-background text-foreground border-b-2 border-primary"
                  : "text-muted-foreground hover:text-foreground hover:bg-muted/30"
              }`}
              data-testid={`tab-${tab.key}`}
            >
              <tab.icon size={14} weight={activeTab === tab.key ? "fill" : "regular"} />
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Body */}
      <div className="p-4">
        {/* ═══════════ US Tab ═══════════ */}
        {activeTab === "us" && (
          <>
            {usDashboard.isLoading && <LoadingSkeleton />}
            {usDashboard.isError && <ErrorState />}
            {!usDashboard.isLoading &&
              !usDashboard.isError &&
              usEntries.length > 0 && (
                <>
                  <IndicatorGrid entries={usEntries} />
                  <RecessionGauge probability={recessionProb} />
                </>
              )}
            {!usDashboard.isLoading &&
              !usDashboard.isError &&
              usEntries.length === 0 && <EmptyState />}
          </>
        )}

        {/* ═══════════ International Tab ═══════════ */}
        {activeTab === "international" && (
          <>
            {/* Region selector */}
            <div className="flex items-center gap-2 mb-4 flex-wrap" data-testid="region-selector">
              {REGIONS.map((r) => (
                <button
                  key={r.key}
                  onClick={() => setRegion(r.key)}
                  className={`px-3 py-1.5 text-xs font-medium rounded-full border transition-colors ${
                    region === r.key
                      ? "bg-primary text-primary-foreground border-primary"
                      : "border-border text-muted-foreground hover:text-foreground hover:bg-muted/30"
                  }`}
                  data-testid={`region-${r.key}`}
                >
                  {r.label}
                </button>
              ))}
            </div>

            {intlDashboard.isLoading && <LoadingSkeleton />}
            {intlDashboard.isError && <ErrorState />}
            {intlDashboard.data && !intlDashboard.isLoading && (
              <InternationalPanel data={intlDashboard.data} />
            )}
          </>
        )}

        {/* ═══════════ Regime Tab ═══════════ */}
        {activeTab === "regime" && (
          <>
            {regimeQuery.isLoading && <LoadingSkeleton />}
            {regimeQuery.isError && <ErrorState />}
            {regimeQuery.data && !regimeQuery.isLoading && (
              <RegimePanel data={regimeQuery.data} />
            )}
          </>
        )}
      </div>
    </div>
  );
}

// ─── Shared Sub-Components ──────────────────────────────────────────────────

function LoadingSkeleton() {
  return (
    <div className="grid grid-cols-2 gap-3">
      {Array.from({ length: 6 }).map((_, i) => (
        <div
          key={i}
          className="animate-pulse rounded-lg bg-muted/30 p-3 space-y-2"
        >
          <div className="h-3 w-20 bg-muted/50 rounded" />
          <div className="h-5 w-14 bg-muted/50 rounded" />
          <div className="h-3 w-16 bg-muted/50 rounded" />
        </div>
      ))}
    </div>
  );
}

function ErrorState() {
  return (
    <div className="text-center py-6">
      <Warning
        size={28}
        weight="regular"
        className="text-muted-foreground mx-auto mb-2"
      />
      <p className="text-sm text-muted-foreground">
        Unable to load economic data.
      </p>
    </div>
  );
}

function EmptyState() {
  return (
    <div className="text-center py-6">
      <Globe
        size={32}
        weight="regular"
        className="text-muted-foreground mx-auto mb-2"
      />
      <p className="text-sm text-muted-foreground">
        No economic data available
      </p>
    </div>
  );
}

function IndicatorGrid({
  entries,
}: {
  entries: Array<{
    key: string;
    label: string;
    value: string;
    signal: string;
  }>;
}) {
  return (
    <div className="grid grid-cols-2 gap-3">
      {entries.map((ind) => (
        <div
          key={ind.key}
          className="rounded-lg border border-border bg-background p-3 flex flex-col gap-1"
        >
          <div className="flex items-center gap-1.5">
            {signalIcon(ind.signal)}
            <span className="text-[11px] text-muted-foreground leading-tight">
              {ind.label}
            </span>
          </div>
          <span className="text-lg font-semibold text-foreground leading-tight">
            {ind.value}
          </span>
          <span
            className={`self-start text-[10px] font-semibold uppercase px-1.5 py-0.5 rounded ${signalColor(ind.signal)}`}
          >
            {ind.signal}
          </span>
        </div>
      ))}
    </div>
  );
}

function RecessionGauge({ probability }: { probability: number }) {
  return (
    <div className="mt-4 rounded-lg border border-border bg-background p-3">
      <div className="flex items-center justify-between mb-1.5">
        <span className="text-[11px] text-muted-foreground font-medium">
          Recession Probability
        </span>
        <span
          className={`text-sm font-bold ${
            probability < 25
              ? "text-green-600"
              : probability < 50
                ? "text-yellow-600"
                : probability < 75
                  ? "text-orange-600"
                  : "text-red-600"
          }`}
        >
          {(Number(probability) || 0).toFixed(0)}%
        </span>
      </div>
      <div className="h-2.5 bg-muted rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-700 ease-out ${recessionBarColor(probability)}`}
          style={{
            width: `${Math.min(100, Math.max(0, probability))}%`,
          }}
        />
      </div>
      <div className="flex justify-between text-[9px] text-muted-foreground mt-1">
        <span>Low Risk</span>
        <span>High Risk</span>
      </div>
    </div>
  );
}

// ─── International Panel ────────────────────────────────────────────────────

function InternationalPanel({
  data,
}: {
  data: InternationalMacroResponse;
}) {
  const entries = Object.entries(data.indicators);

  if (entries.length === 0) {
    return <EmptyState />;
  }

  return (
    <div data-testid="intl-panel">
      {/* Indicator cards */}
      <div className="grid grid-cols-2 gap-3">
        {entries.map(([key, ind]) => (
          <div
            key={key}
            className="rounded-lg border border-border bg-background p-3 flex flex-col gap-1"
          >
            <span className="text-[11px] text-muted-foreground leading-tight truncate">
              {ind.name}
            </span>
            <span className="text-lg font-semibold text-foreground leading-tight">
              {formatIntlValue(ind.current, ind.unit)}
            </span>
            <div className="flex items-center gap-2 text-[10px] text-muted-foreground">
              {ind.prev_year != null && (
                <span>
                  YoY:{" "}
                  <span
                    className={
                      (ind.current ?? 0) > ind.prev_year
                        ? "text-red-500"
                        : "text-green-500"
                    }
                  >
                    {((ind.current ?? 0) - ind.prev_year).toFixed(2)}
                  </span>
                </span>
              )}
              <span className="ml-auto">{ind.frequency}</span>
            </div>
          </div>
        ))}
      </div>

      {/* Signals */}
      {data.signals.length > 0 && (
        <div className="mt-3 space-y-1.5" data-testid="intl-signals">
          {data.signals.map((sig, i) => (
            <div
              key={i}
              className={`flex items-center gap-2 rounded-lg px-3 py-2 text-xs border ${
                sig.level === "warning"
                  ? "border-yellow-300 bg-yellow-50 dark:border-yellow-700 dark:bg-yellow-900/20"
                  : "border-blue-200 bg-blue-50 dark:border-blue-700 dark:bg-blue-900/20"
              }`}
            >
              <Warning size={14} className="shrink-0" />
              <span className="font-medium">{sig.signal}</span>
              <span className="text-muted-foreground">{sig.description}</span>
            </div>
          ))}
        </div>
      )}

      {data.last_updated && (
        <p className="text-[10px] text-muted-foreground mt-3 text-right">
          Updated {new Date(data.last_updated).toLocaleDateString()}
        </p>
      )}
    </div>
  );
}

// ─── Regime Panel ───────────────────────────────────────────────────────────

function RegimePanel({ data }: { data: MacroRegimeResponse }) {
  return (
    <div data-testid="regime-panel">
      {/* Regime badge */}
      <div className="flex items-center justify-between mb-4">
        <div>
          <span className="text-xs text-muted-foreground block mb-1">
            Current Macro Regime
          </span>
          {regimeBadge(data.regime)}
        </div>
        <p className="text-[10px] text-muted-foreground">
          {new Date(data.last_updated).toLocaleString()}
        </p>
      </div>

      {/* Signal breakdown */}
      <div className="space-y-2">
        {data.signals.map((sig, i) => (
          <div
            key={i}
            className="flex items-center justify-between rounded-lg border border-border bg-background px-3 py-2"
          >
            <span className="text-xs text-muted-foreground">
              {sig.indicator}
            </span>
            <span
              className={`text-xs font-semibold ${regimeSignalColor(sig.signal)}`}
            >
              {sig.signal}
            </span>
            <span className="text-[10px] text-muted-foreground">
              {sig.detail}
            </span>
          </div>
        ))}
      </div>

      {/* Snapshot values */}
      <div className="mt-4 grid grid-cols-2 gap-2">
        {Object.entries(data.snapshot).map(([key, value]) => (
          <div key={key} className="text-xs">
            <span className="text-muted-foreground">
              {key.replace(/_/g, " ")}
            </span>
            <span className="float-right font-mono font-medium text-foreground">
              {typeof value === "number" ? value.toFixed(2) : value}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
