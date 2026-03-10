"use client";

import { useState, useCallback, useMemo, Suspense } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowsLeftRight } from "@phosphor-icons/react";
import { useAuthStore, stockCompareApi } from "@/lib/api";
import { AuthGuard } from "@/components/AuthGuard";
import { EmptyState } from "@/components/ui/EmptyState";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { PageHeader, SectionHeader } from "@/components/ui/GlassCard";
import { TickerSearch } from "@/components/TickerSearch";
import type {
  CompareStock,
  CompareStockPricePoint,
} from "@/types/api";

// ── Constants ───────────────────────────────────────────────────────────────

const PERIODS = ["1M", "3M", "6M", "1Y", "2Y", "5Y"] as const;
type Period = (typeof PERIODS)[number];

const CHART_COLORS = [
  "#2563eb", // blue
  "#dc2626", // red
  "#16a34a", // green
  "#d97706", // amber
  "#9333ea", // purple
];

const METRIC_LABELS: Record<string, { label: string; fmt: (v: number) => string }> = {
  peRatio: { label: "P/E Ratio", fmt: (v) => v.toFixed(1) },
  pbRatio: { label: "P/B Ratio", fmt: (v) => v.toFixed(2) },
  evToEBITDA: { label: "EV/EBITDA", fmt: (v) => v.toFixed(1) },
  priceToSalesRatio: { label: "P/S Ratio", fmt: (v) => v.toFixed(2) },
  roe: { label: "ROE", fmt: (v) => (v * 100).toFixed(1) + "%" },
  dividendYield: {
    label: "Div. Yield",
    fmt: (v) => (v * 100).toFixed(2) + "%",
  },
  debtToEquity: { label: "D/E Ratio", fmt: (v) => v.toFixed(2) },
  currentRatio: { label: "Current Ratio", fmt: (v) => v.toFixed(2) },
  earningsYield: {
    label: "Earnings Yield",
    fmt: (v) => (v * 100).toFixed(2) + "%",
  },
  revenuePerShare: { label: "Rev./Share", fmt: (v) => "$" + v.toFixed(2) },
  netIncomePerShare: {
    label: "EPS",
    fmt: (v) => "$" + v.toFixed(2),
  },
  freeCashFlowPerShare: {
    label: "FCF/Share",
    fmt: (v) => "$" + v.toFixed(2),
  },
};

// Metrics for radar chart — values normalised to 0-100 scale
const RADAR_METRICS = [
  "peRatio",
  "roe",
  "dividendYield",
  "debtToEquity",
  "currentRatio",
  "earningsYield",
] as const;

// ── Helpers ─────────────────────────────────────────────────────────────────

function compactMktCap(v: number): string {
  if (v >= 1e12) return "$" + (v / 1e12).toFixed(2) + "T";
  if (v >= 1e9) return "$" + (v / 1e9).toFixed(2) + "B";
  if (v >= 1e6) return "$" + (v / 1e6).toFixed(1) + "M";
  return "$" + v.toLocaleString();
}

function pctClass(v: number): string {
  if (v > 0) return "text-green-600 dark:text-green-400";
  if (v < 0) return "text-red-600 dark:text-red-400";
  return "text-muted-foreground";
}

// ── Normalise radar values to 0-100 ─────────────────────────────────────────

function buildRadarData(
  stocks: CompareStock[],
): Array<Record<string, string | number>> {
  const data: Array<Record<string, string | number>> = [];

  for (const key of RADAR_METRICS) {
    const raw = stocks.map(
      (s) => Number((s.metrics as unknown as Record<string, number>)?.[key]) || 0,
    );
    const maxVal = Math.max(...raw.map(Math.abs), 0.001);

    const point: Record<string, string | number> = {
      metric: METRIC_LABELS[key]?.label ?? key,
    };
    stocks.forEach((s, i) => {
      // Normalise to 0-100 — for "lower is better" metrics (D/E, P/E)
      // we invert so a lower raw value shows as a larger radar area
      const rawVal = Number((s.metrics as unknown as Record<string, number>)?.[key]) || 0;
      const lowerIsBetter = key === "debtToEquity" || key === "peRatio";
      point[s.symbol] = lowerIsBetter
        ? Math.max(0, 100 - (Math.abs(rawVal) / maxVal) * 100)
        : (Math.abs(rawVal) / maxVal) * 100;
    });
    data.push(point);
  }
  return data;
}

// ── Normalised Price Chart (canvas) ─────────────────────────────────────────

function NormalisedPriceChart({
  stocks,
  colors,
}: {
  stocks: CompareStock[];
  colors: string[];
}) {
  // Merge all dates across symbols and build per-symbol lookup
  const allDates = useMemo(() => {
    const dateSet = new Set<string>();
    for (const s of stocks) {
      for (const p of s.prices) dateSet.add(p.date);
    }
    return [...dateSet].sort();
  }, [stocks]);

  const lookups = useMemo(() => {
    const maps: Record<string, Map<string, CompareStockPricePoint>> = {};
    for (const s of stocks) {
      const m = new Map<string, CompareStockPricePoint>();
      for (const p of s.prices) m.set(p.date, p);
      maps[s.symbol] = m;
    }
    return maps;
  }, [stocks]);

  if (allDates.length === 0) {
    return (
      <EmptyState
        icon={<ArrowsLeftRight size={32} />}
        title="No price data"
        description="Historical price data is unavailable for the selected stocks and period."
      />
    );
  }

  // Build recharts-compatible data
  const chartData = allDates.map((date) => {
    const point: Record<string, string | number | null> = { date };
    for (const s of stocks) {
      const p = lookups[s.symbol]?.get(date);
      point[s.symbol] = p ? p.normalised : null;
    }
    return point;
  });

  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center h-64 text-muted-foreground">
          Loading chart…
        </div>
      }
    >
      <PriceOverlayChart
        data={chartData}
        symbols={stocks.map((s) => s.symbol)}
        colors={colors}
      />
    </Suspense>
  );
}

// Separated into its own component so Recharts is only imported when rendered
function PriceOverlayChart({
  data,
  symbols,
  colors,
}: {
  data: Array<Record<string, string | number | null>>;
  symbols: string[];
  colors: string[];
}) {
  const {
    ResponsiveContainer,
    LineChart,
    Line,
    XAxis,
    YAxis,
    CartesianGrid,
    Tooltip,
    Legend,
  } = require("recharts");

  return (
    <ResponsiveContainer width="100%" height={360}>
      <LineChart data={data}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
        <XAxis
          dataKey="date"
          tick={{ fontSize: 11, fill: "var(--color-muted-foreground)" }}
          tickFormatter={(v: string) => {
            const d = new Date(v);
            return `${d.getMonth() + 1}/${String(d.getFullYear()).slice(2)}`;
          }}
          interval="preserveStartEnd"
          minTickGap={50}
        />
        <YAxis
          tick={{ fontSize: 11, fill: "var(--color-muted-foreground)" }}
          tickFormatter={(v: number) => v.toFixed(0)}
          domain={["auto", "auto"]}
          label={{
            value: "Normalised (Base=100)",
            angle: -90,
            position: "insideLeft",
            style: { fontSize: 11, fill: "var(--color-muted-foreground)" },
          }}
        />
        <Tooltip
          contentStyle={{
            backgroundColor: "var(--color-card)",
            border: "1px solid var(--color-border)",
            borderRadius: 8,
            fontSize: 12,
          }}
          formatter={(value: number, name: string) => [
            value?.toFixed(2),
            name,
          ]}
          labelFormatter={(label: string) => {
            const d = new Date(label);
            return d.toLocaleDateString("en-US", {
              year: "numeric",
              month: "short",
              day: "numeric",
            });
          }}
        />
        <Legend />
        {symbols.map((sym, i) => (
          <Line
            key={sym}
            type="monotone"
            dataKey={sym}
            stroke={colors[i % colors.length]}
            strokeWidth={2}
            dot={false}
            connectNulls
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

// ── Radar Chart ─────────────────────────────────────────────────────────────

function CompareRadarChart({
  stocks,
  colors,
}: {
  stocks: CompareStock[];
  colors: string[];
}) {
  const radarData = useMemo(() => buildRadarData(stocks), [stocks]);

  const {
    ResponsiveContainer,
    RadarChart,
    PolarGrid,
    PolarAngleAxis,
    Radar,
    Tooltip,
    Legend,
  } = require("recharts");

  return (
    <ResponsiveContainer width="100%" height={360}>
      <RadarChart data={radarData}>
        <PolarGrid stroke="var(--color-border)" />
        <PolarAngleAxis
          dataKey="metric"
          tick={{ fontSize: 11, fill: "var(--color-muted-foreground)" }}
        />
        <Tooltip
          contentStyle={{
            backgroundColor: "var(--color-card)",
            border: "1px solid var(--color-border)",
            borderRadius: 8,
            fontSize: 12,
          }}
        />
        <Legend />
        {stocks.map((s, i) => (
          <Radar
            key={s.symbol}
            name={s.symbol}
            dataKey={s.symbol}
            stroke={colors[i % colors.length]}
            fill={colors[i % colors.length]}
            fillOpacity={0.15}
          />
        ))}
      </RadarChart>
    </ResponsiveContainer>
  );
}

// ── Main Page ───────────────────────────────────────────────────────────────

function ComparePageInner() {
  const router = useRouter();
  const { isAuthenticated } = useAuthStore();
  const [selectedSymbols, setSelectedSymbols] = useState<string[]>([]);
  const [period, setPeriod] = useState<Period>("1Y");

  // Fetch comparison data when we have 2+ symbols
  const {
    data: compareData,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["stock-compare", selectedSymbols.join(","), period],
    queryFn: () => stockCompareApi.compare(selectedSymbols, period),
    enabled: isAuthenticated && selectedSymbols.length >= 2,
    staleTime: 300_000,
  });

  const handleAddSymbol = useCallback(
    (symbol: string) => {
      if (selectedSymbols.length >= 5) return;
      if (selectedSymbols.includes(symbol)) return;
      setSelectedSymbols((prev) => [...prev, symbol]);
    },
    [selectedSymbols],
  );

  const handleRemoveSymbol = useCallback((symbol: string) => {
    setSelectedSymbols((prev) => prev.filter((s) => s !== symbol));
  }, []);

  const stocks = compareData?.stocks ?? [];

  return (
    <div className="p-4 md:p-6 space-y-6 max-w-7xl mx-auto">
      {/* ── Header ── */}
      <PageHeader
        title="Compare Stocks"
        subtitle="Side-by-side comparison of up to 5 stocks with metrics, radar chart, and normalised price overlay."
      />

      {/* ── Symbol Selector ── */}
      <div className="glass-card p-4 space-y-4">
        <div className="flex flex-col md:flex-row gap-4 items-start">
          <div className="flex-1 w-full">
            <TickerSearch
              onSelect={handleAddSymbol}
              placeholder="Add a stock to compare…"
              showPopular={selectedSymbols.length === 0}
              showFilter={false}
              compact
              label={`Symbols (${selectedSymbols.length}/5)`}
              data-testid="ticker-search"
            />
          </div>

          {/* Period selector */}
          <div className="flex flex-wrap gap-1.5 shrink-0">
            {PERIODS.map((p) => (
              <button
                key={p}
                onClick={() => setPeriod(p)}
                className={`px-3 py-1.5 rounded-full text-sm font-medium transition-colors ${
                  period === p
                    ? "btn-accent"
                    : "glass-card text-foreground hover:bg-muted/50"
                }`}
                data-testid={`period-${p}`}
              >
                {p}
              </button>
            ))}
          </div>
        </div>

        {/* Selected chips */}
        {selectedSymbols.length > 0 && (
          <div className="flex flex-wrap gap-2" data-testid="selected-symbols">
            {selectedSymbols.map((sym, i) => (
              <span
                key={sym}
                className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-sm font-semibold border"
                style={{
                  borderColor: CHART_COLORS[i % CHART_COLORS.length],
                  color: CHART_COLORS[i % CHART_COLORS.length],
                  backgroundColor:
                    CHART_COLORS[i % CHART_COLORS.length] + "15",
                }}
              >
                {sym}
                <button
                  onClick={() => handleRemoveSymbol(sym)}
                  className="hover:opacity-70 transition-opacity"
                  aria-label={`Remove ${sym}`}
                  data-testid={`remove-${sym}`}
                >
                  ✕
                </button>
              </span>
            ))}
            {selectedSymbols.length < 2 && (
              <span className="text-sm text-muted-foreground self-center">
                Add at least {2 - selectedSymbols.length} more to compare
              </span>
            )}
          </div>
        )}
      </div>

      {/* ── Loading state ── */}
      {isLoading && selectedSymbols.length >= 2 && (
        <div
          className="flex items-center justify-center py-16"
          data-testid="loading-spinner"
        >
          <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-primary" />
        </div>
      )}

      {/* ── Error state ── */}
      {error && (
        <div
          className="glass-card bg-destructive/10 text-destructive p-4 text-center"
          data-testid="error-message"
        >
          Failed to load comparison data. Please try again.
        </div>
      )}

      {/* ── Results ── */}
      {stocks.length >= 2 && (
        <div className="space-y-6">
          {/* Company Overview Cards */}
          <section>
            <SectionHeader title="Company Overview" />
            <div
              className="grid gap-4 stagger-in"
              style={{
                gridTemplateColumns: `repeat(${Math.min(stocks.length, 5)}, minmax(0, 1fr))`,
              }}
              data-testid="overview-cards"
            >
              {stocks.map((s, i) => (
                <div
                  key={s.symbol}
                  className="glass-card p-4 space-y-2"
                  style={{ borderTopColor: CHART_COLORS[i % CHART_COLORS.length], borderTopWidth: 3 }}
                >
                  <div className="flex items-center gap-2">
                    {s.profile.image && (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={s.profile.image}
                        alt={s.symbol}
                        className="w-8 h-8 rounded"
                        onError={(e) => {
                          (e.target as HTMLImageElement).style.display = "none";
                        }}
                      />
                    )}
                    <div>
                      <h3 className="font-bold text-lg">{s.symbol}</h3>
                      <p className="text-xs text-muted-foreground truncate max-w-[160px]">
                        {s.profile.companyName}
                      </p>
                    </div>
                  </div>
                  <div className="text-xl font-bold">
                    ${Number(s.profile.price || 0).toFixed(2)}
                  </div>
                  <div className={`text-sm font-semibold ${pctClass(s.periodReturn)}`}>
                    {s.periodReturn > 0 ? "+" : ""}
                    {s.periodReturn.toFixed(2)}% ({compareData?.period})
                  </div>
                  <div className="text-xs text-muted-foreground space-y-0.5">
                    <p>{s.profile.sector} · {s.profile.industry}</p>
                    <p>Mkt Cap: {compactMktCap(s.profile.mktCap)}</p>
                    <p>Beta: {Number(s.profile.beta || 0).toFixed(2)}</p>
                  </div>
                  <button
                    onClick={() => router.push(`/analysis?ticker=${s.symbol}`)}
                    className="text-xs text-primary hover:underline mt-1"
                  >
                    Deep Analysis →
                  </button>
                </div>
              ))}
            </div>
          </section>

          {/* Normalised Price Chart */}
          <section className="glass-card p-4">
            <SectionHeader title="Price Performance (Normalised to 100)" />
            <NormalisedPriceChart
              stocks={stocks}
              colors={CHART_COLORS}
            />
          </section>

          {/* Side-by-side: Metrics Table + Radar */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Metrics comparison table */}
            <section className="glass-card p-4 overflow-x-auto">
              <SectionHeader title="Key Metrics" />
              <table className="w-full text-sm" data-testid="metrics-table">
                <thead>
                  <tr className="border-b border-border">
                    <th className="text-left py-2 px-2 text-muted-foreground font-medium">
                      Metric
                    </th>
                    {stocks.map((s, i) => (
                      <th
                        key={s.symbol}
                        className="text-right py-2 px-2 font-semibold"
                        style={{ color: CHART_COLORS[i % CHART_COLORS.length] }}
                      >
                        {s.symbol}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(METRIC_LABELS).map(([key, { label, fmt }]) => (
                    <tr
                      key={key}
                      className="glass-table-row border-b border-border/50"
                    >
                      <td className="py-1.5 px-2 text-muted-foreground">
                        {label}
                      </td>
                      {stocks.map((s) => {
                        const val = Number(
                          (s.metrics as unknown as Record<string, number>)?.[key] ?? 0,
                        );
                        return (
                          <td
                            key={s.symbol}
                            className="text-right py-1.5 px-2 font-mono tabular-nums"
                          >
                            {val !== 0 ? fmt(val) : "—"}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>

            {/* Radar chart */}
            <section className="glass-card p-4">
              <SectionHeader title="Radar Comparison" />
              <Suspense
                fallback={
                  <div className="flex items-center justify-center h-64 text-muted-foreground">
                    Loading chart…
                  </div>
                }
              >
                <CompareRadarChart stocks={stocks} colors={CHART_COLORS} />
              </Suspense>
            </section>
          </div>

          {/* Best performer callout */}
          <section className="glass-card border-primary/20 p-4">
            <SectionHeader title={`Period Summary (${compareData?.period})`} />
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm stagger-in">
              {(() => {
                const sorted = [...stocks].sort(
                  (a, b) => b.periodReturn - a.periodReturn,
                );
                const best = sorted[0];
                const worst = sorted[sorted.length - 1];
                const highestPE = [...stocks].sort(
                  (a, b) =>
                    (b.metrics.peRatio || 0) - (a.metrics.peRatio || 0),
                )[0];
                const highestDiv = [...stocks].sort(
                  (a, b) =>
                    (b.metrics.dividendYield || 0) -
                    (a.metrics.dividendYield || 0),
                )[0];

                return (
                  <>
                    <div>
                      <p className="text-muted-foreground">Best Return</p>
                      <p className="font-bold text-green-600 dark:text-green-400">
                        {best?.symbol}{" "}
                        <span className="text-xs">
                          (+{best?.periodReturn.toFixed(1)}%)
                        </span>
                      </p>
                    </div>
                    <div>
                      <p className="text-muted-foreground">Worst Return</p>
                      <p className="font-bold text-red-600 dark:text-red-400">
                        {worst?.symbol}{" "}
                        <span className="text-xs">
                          ({worst?.periodReturn.toFixed(1)}%)
                        </span>
                      </p>
                    </div>
                    <div>
                      <p className="text-muted-foreground">Highest P/E</p>
                      <p className="font-bold">
                        {highestPE?.symbol}{" "}
                        <span className="text-xs text-muted-foreground">
                          ({(highestPE?.metrics.peRatio || 0).toFixed(1)}x)
                        </span>
                      </p>
                    </div>
                    <div>
                      <p className="text-muted-foreground">Highest Yield</p>
                      <p className="font-bold">
                        {highestDiv?.symbol}{" "}
                        <span className="text-xs text-muted-foreground">
                          (
                          {(
                            (highestDiv?.metrics.dividendYield || 0) * 100
                          ).toFixed(2)}
                          %)
                        </span>
                      </p>
                    </div>
                  </>
                );
              })()}
            </div>
          </section>
        </div>
      )}

      {/* Empty state */}
      {selectedSymbols.length === 0 && (
        <div
          className="text-center py-16 text-muted-foreground"
          data-testid="empty-state"
        >
          <p className="text-4xl mb-3">⚖️</p>
          <p className="text-lg font-medium">
            Search and add 2-5 stocks to compare
          </p>
          <p className="text-sm mt-1">
            Compare company profiles, financial metrics, and price performance
            side by side.
          </p>
        </div>
      )}
    </div>
  );
}

export default function ComparePage() {
  return (
    <AuthGuard>
      <AuthenticatedLayout>
        <ComparePageInner />
      </AuthenticatedLayout>
    </AuthGuard>
  );
}
