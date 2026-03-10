"use client";

import { useState, useMemo } from "react";
import Link from "next/link";
import { useQuery, useMutation } from "@tanstack/react-query";
import {
  ArrowLeft,
  ChartPie,
  CircleNotch,
  Scales,
  TrendUp,
  TrendDown,
  CheckSquare,
  Square,
  ArrowsInSimple,
  CurrencyDollar,
  ChartBar,
  Intersect,
} from "@phosphor-icons/react";
import { portfolioApi, useAuthStore } from "@/lib/api";
import type {
  PortfolioResponse,
  PortfolioComparisonResponse,
  ComparisonPortfolio,
} from "@/types/api";
import { formatCurrency, formatPercent, cn } from "@/lib/utils";
import { AuthGuard } from "@/components/AuthGuard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { EmptyState } from "@/components/ui/EmptyState";
import { GlassCard, PageHeader, MetricCard } from "@/components/ui/GlassCard";
import { toast } from "sonner";

// ─── Color palette for portfolios ─────────────────────────────────────────

const PORTFOLIO_COLORS = [
  "bg-violet-500",
  "bg-sky-500",
  "bg-emerald-500",
  "bg-amber-500",
  "bg-rose-500",
];

const PORTFOLIO_TEXT_COLORS = [
  "text-violet-500",
  "text-sky-500",
  "text-emerald-500",
  "text-amber-500",
  "text-rose-500",
];

const PORTFOLIO_BG_LIGHT = [
  "bg-violet-500/10",
  "bg-sky-500/10",
  "bg-emerald-500/10",
  "bg-amber-500/10",
  "bg-rose-500/10",
];

// ─── Helpers ──────────────────────────────────────────────────────────────

function ReturnBadge({ value }: { value: number }) {
  const positive = value >= 0;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-0.5",
        positive ? "glass-badge-green" : "glass-badge-red",
      )}
    >
      {positive ? (
        <TrendUp size={12} weight="bold" />
      ) : (
        <TrendDown size={12} weight="bold" />
      )}
      {formatPercent(Math.abs(value))}
    </span>
  );
}

function StatCard({
  label,
  value,
  icon,
}: {
  label: string;
  value: string;
  icon: React.ReactNode;
}) {
  return <MetricCard label={label} value={value} icon={icon} />;
}

// ─── Overlap Matrix ───────────────────────────────────────────────────────

function OverlapMatrix({
  data,
}: {
  data: PortfolioComparisonResponse;
}) {
  if (data.overlap.length === 0) return null;

  const names: Record<number, string> = {};
  data.portfolios.forEach((p) => {
    names[p.portfolio_id] = p.name;
  });

  return (
    <GlassCard className="overflow-hidden" hoverGlow={false}>
      <div className="border-b border-border px-5 py-3">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <Intersect size={16} className="text-primary" />
          Holdings Overlap
        </h3>
      </div>
      <div className="overflow-x-auto p-4">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th className="px-3 py-2 text-left text-xs text-muted-foreground">
                Pair
              </th>
              <th className="px-3 py-2 text-center text-xs text-muted-foreground">
                Shared
              </th>
              <th className="px-3 py-2 text-center text-xs text-muted-foreground">
                Similarity
              </th>
              <th className="px-3 py-2 text-left text-xs text-muted-foreground">
                Common Symbols
              </th>
            </tr>
          </thead>
          <tbody>
            {data.overlap.map((o, idx) => (
              <tr
                key={idx}
                className="glass-table-row border-t border-border"
              >
                <td className="px-3 py-2.5 font-medium text-foreground">
                  {names[o.portfolio_a]} &harr; {names[o.portfolio_b]}
                </td>
                <td className="px-3 py-2.5 text-center text-foreground">
                  {o.shared_count}
                </td>
                <td className="px-3 py-2.5 text-center">
                  <div className="flex items-center justify-center gap-2">
                    <div className="h-1.5 w-16 rounded-full bg-muted">
                      <div
                        className="h-1.5 rounded-full bg-primary"
                        style={{
                          width: `${Math.round(o.jaccard_similarity * 100)}%`,
                        }}
                      />
                    </div>
                    <span className="text-xs text-muted-foreground">
                      {Math.round(o.jaccard_similarity * 100)}%
                    </span>
                  </div>
                </td>
                <td className="px-3 py-2.5">
                  <div className="flex flex-wrap gap-1">
                    {o.shared_symbols.length > 0 ? (
                      o.shared_symbols.map((s) => (
                        <span
                          key={s}
                          className="glass-badge-purple"
                        >
                          {s}
                        </span>
                      ))
                    ) : (
                      <span className="glass-badge-muted">
                        No overlap
                      </span>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </GlassCard>
  );
}

// ─── Side-by-Side Comparison ──────────────────────────────────────────────

function ComparisonTable({
  portfolios,
}: {
  portfolios: ComparisonPortfolio[];
}) {
  const metrics: {
    label: string;
    render: (p: ComparisonPortfolio) => React.ReactNode;
  }[] = [
    {
      label: "Capital Invested",
      render: (p) => formatCurrency(p.capital),
    },
    {
      label: "Current Value",
      render: (p) => formatCurrency(p.current_value),
    },
    {
      label: "Total Return",
      render: (p) => (
        <div className="flex items-center gap-2">
          {formatCurrency(p.total_return)}
          <ReturnBadge value={p.total_return_percent} />
        </div>
      ),
    },
    {
      label: "Holdings",
      render: (p) => p.holdings_count,
    },
    {
      label: "Top Concentration",
      render: (p) => `${p.top_holding_weight.toFixed(1)}%`,
    },
    {
      label: "Risk Profile",
      render: (p) => (
        <span className="capitalize">{p.risk_tolerance ?? "N/A"}</span>
      ),
    },
  ];

  return (
    <GlassCard className="overflow-hidden" hoverGlow={false}>
      <div className="border-b border-border px-5 py-3">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <Scales size={16} className="text-primary" />
          Side-by-Side Metrics
        </h3>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border">
              <th className="px-4 py-3 text-left text-xs text-muted-foreground">
                Metric
              </th>
              {portfolios.map((p, i) => (
                <th
                  key={p.portfolio_id}
                  className="px-4 py-3 text-left text-xs"
                >
                  <div className="flex items-center gap-2">
                    <div
                      className={cn(
                        "h-2.5 w-2.5 rounded-full",
                        PORTFOLIO_COLORS[i % PORTFOLIO_COLORS.length],
                      )}
                    />
                    <span className="text-foreground">{p.name}</span>
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {metrics.map((m) => (
              <tr
                key={m.label}
                className="glass-table-row border-t border-border"
              >
                <td className="px-4 py-3 text-muted-foreground">{m.label}</td>
                {portfolios.map((p) => (
                  <td
                    key={p.portfolio_id}
                    className="px-4 py-3 text-foreground"
                  >
                    {m.render(p)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </GlassCard>
  );
}

// ─── Holdings Breakdown ───────────────────────────────────────────────────

function HoldingsBreakdown({
  portfolios,
}: {
  portfolios: ComparisonPortfolio[];
}) {
  return (
    <div className="stagger-in grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      {portfolios.map((p, i) => (
        <GlassCard key={p.portfolio_id} className="overflow-hidden" hoverGlow={false}>
          <div className="flex items-center gap-2 border-b border-border px-4 py-3">
            <div
              className={cn(
                "h-2.5 w-2.5 rounded-full",
                PORTFOLIO_COLORS[i % PORTFOLIO_COLORS.length],
              )}
            />
            <h4 className="text-sm font-semibold text-foreground">{p.name}</h4>
            <span className="ml-auto glass-badge-muted">
              {p.holdings_count} holdings
            </span>
          </div>
          <div className="p-3">
            {p.holdings.length > 0 ? (
              <div className="space-y-2">
                {p.holdings.map((h) => (
                  <div key={h.symbol} className="flex items-center gap-2">
                    <Link
                      href={`/analysis/?symbol=${h.symbol}`}
                      className="w-14 text-xs font-semibold text-primary hover:underline"
                    >
                      {h.symbol}
                    </Link>
                    <div className="flex-1">
                      <div className="h-1.5 rounded-full bg-muted">
                        <div
                          className={cn(
                            "h-1.5 rounded-full",
                            PORTFOLIO_COLORS[i % PORTFOLIO_COLORS.length],
                          )}
                          style={{
                            width: `${Math.min(h.weight, 100)}%`,
                          }}
                        />
                      </div>
                    </div>
                    <span className="w-12 text-right text-xs text-muted-foreground">
                      {h.weight.toFixed(1)}%
                    </span>
                    <span
                      className={cn(
                        "w-16 text-right text-xs font-medium",
                        h.pnl_percent >= 0 ? "text-green-500" : "text-red-500",
                      )}
                    >
                      {h.pnl_percent >= 0 ? "+" : ""}
                      {h.pnl_percent.toFixed(1)}%
                    </span>
                  </div>
                ))}
                {p.holdings_count > p.holdings.length && (
                  <p className="text-center text-xs text-muted-foreground">
                    + {p.holdings_count - p.holdings.length} more
                  </p>
                )}
              </div>
            ) : (
              <p className="py-4 text-center text-xs text-muted-foreground">
                No holdings
              </p>
            )}
          </div>
        </GlassCard>
      ))}
    </div>
  );
}

// ─── Portfolio Selector ───────────────────────────────────────────────────

function PortfolioSelector({
  portfolios,
  selected,
  onToggle,
}: {
  portfolios: PortfolioResponse[];
  selected: Set<number>;
  onToggle: (id: number) => void;
}) {
  return (
    <div className="stagger-in grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {portfolios.map((p) => {
        const isSelected = selected.has(p.id);
        const gain = (p.total_pnl ?? p.total_gain_loss) ?? 0;
        return (
          <button
            key={p.id}
            onClick={() => onToggle(p.id)}
            className={cn(
              "glass-card flex items-start gap-3 rounded-2xl p-4 text-left transition-all",
              isSelected
                ? "ring-2 ring-primary ring-offset-2 ring-offset-background"
                : "glass-card-hover",
            )}
          >
            <div className="mt-0.5">
              {isSelected ? (
                <CheckSquare
                  size={20}
                  weight="fill"
                  className="text-primary"
                />
              ) : (
                <Square size={20} className="text-muted-foreground" />
              )}
            </div>
            <div className="flex-1">
              <p className="text-sm font-semibold text-foreground">{p.name}</p>
              <p className="mt-1 text-xs text-muted-foreground">
                {formatCurrency(p.total_value ?? p.current_value ?? 0)}
              </p>
              <span
                className={cn(
                  "mt-1 inline-block text-xs font-medium",
                  gain >= 0 ? "text-green-500" : "text-red-500",
                )}
              >
                {gain >= 0 ? "+" : ""}
                {formatCurrency(gain)}
              </span>
            </div>
          </button>
        );
      })}
    </div>
  );
}

// ─── Main Page ────────────────────────────────────────────────────────────

function CompareContent() {
  const { isAuthenticated } = useAuthStore();
  const [selected, setSelected] = useState<Set<number>>(new Set());

  // Fetch user portfolios for the selector
  const {
    data: listData,
    isLoading: listLoading,
    isError: listError,
  } = useQuery({
    queryKey: ["portfolios"],
    queryFn: portfolioApi.list,
    enabled: isAuthenticated,
  });

  const portfolios = listData?.portfolios ?? [];

  // Comparison mutation (POST, not cached query)
  const compareMutation = useMutation({
    mutationFn: (ids: number[]) => portfolioApi.compare(ids),
    onError: () => {
      toast.error("Failed to compare portfolios");
    },
  });

  const handleToggle = (id: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else if (next.size < 5) {
        next.add(id);
      } else {
        toast.error("Maximum 5 portfolios can be compared");
      }
      return next;
    });
  };

  const handleCompare = () => {
    if (selected.size < 2) {
      toast.error("Select at least 2 portfolios");
      return;
    }
    compareMutation.mutate(Array.from(selected));
  };

  const comparison = compareMutation.data;

  // Determine best/worst performers from comparison data
  const bestPerformer = useMemo(() => {
    if (!comparison) return null;
    return comparison.portfolios.reduce((best, p) =>
      p.total_return_percent > best.total_return_percent ? p : best,
    );
  }, [comparison]);

  return (
    <AuthenticatedLayout>
      <div className="space-y-6">
        {/* Header */}
        <PageHeader
          title="Compare Portfolios"
          subtitle="Select 2-5 portfolios for side-by-side analysis"
          actions={
            <div className="flex items-center gap-3">
              <Link
                href="/portfolios/"
                className="glass-card flex h-9 w-9 items-center justify-center rounded-2xl transition-colors hover:bg-muted"
                aria-label="Back to portfolios"
              >
                <ArrowLeft size={16} />
              </Link>
              <button
                onClick={handleCompare}
                disabled={
                  selected.size < 2 || compareMutation.isPending
                }
                className={cn(
                  "btn-accent flex items-center gap-2 rounded-2xl px-5 py-2.5 text-sm font-semibold",
                  (selected.size < 2 || compareMutation.isPending) &&
                    "!bg-muted !text-muted-foreground !shadow-none cursor-not-allowed",
                )}
              >
                {compareMutation.isPending ? (
                  <CircleNotch size={16} className="animate-spin" />
                ) : (
                  <Scales size={16} weight="bold" />
                )}
                Compare ({selected.size})
              </button>
            </div>
          }
        />

        {/* Portfolio Selector */}
        {listLoading && (
          <div className="flex items-center justify-center py-16">
            <CircleNotch size={32} className="animate-spin text-primary" />
          </div>
        )}

        {listError && (
          <GlassCard className="p-8 text-center" hoverGlow={false}>
            <p className="text-sm text-red-500">
              Failed to load portfolios. Please try again.
            </p>
          </GlassCard>
        )}

        {!listLoading && portfolios.length === 0 && (
          <EmptyState
            icon={<ChartPie size={40} weight="light" />}
            title="No portfolios yet"
            description="Create at least 2 portfolios to start comparing."
            actionLabel="Create Portfolio"
            actionHref="/portfolios/new/"
          />
        )}

        {!listLoading && portfolios.length === 1 && (
          <GlassCard className="p-8 text-center" hoverGlow={false}>
            <ChartPie
              size={40}
              weight="light"
              className="mx-auto mb-3 text-muted-foreground"
            />
            <p className="text-sm font-medium text-foreground">
              One portfolio found
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Create at least one more portfolio to compare.
            </p>
            <Link
              href="/portfolios/new/"
              className="btn-accent mt-4 inline-block rounded-2xl px-4 py-2 text-sm"
            >
              Create Portfolio
            </Link>
          </GlassCard>
        )}

        {!listLoading && portfolios.length >= 2 && !comparison && (
          <PortfolioSelector
            portfolios={portfolios}
            selected={selected}
            onToggle={handleToggle}
          />
        )}

        {/* Comparison Results */}
        {comparison && (
          <div className="space-y-6">
            {/* Aggregate Stats */}
            <div className="stagger-in grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard
                label="Total Capital"
                value={formatCurrency(comparison.aggregate.total_capital)}
                icon={
                  <CurrencyDollar size={20} className="text-primary" />
                }
              />
              <StatCard
                label="Total Value"
                value={formatCurrency(comparison.aggregate.total_value)}
                icon={<ChartBar size={20} className="text-primary" />}
              />
              <StatCard
                label="Unique Symbols"
                value={String(comparison.aggregate.unique_symbols)}
                icon={
                  <ArrowsInSimple size={20} className="text-primary" />
                }
              />
              <StatCard
                label="Avg. Return"
                value={formatPercent(
                  Math.abs(comparison.aggregate.avg_return_percent),
                )}
                icon={
                  comparison.aggregate.avg_return_percent >= 0 ? (
                    <TrendUp size={20} className="text-green-500" />
                  ) : (
                    <TrendDown size={20} className="text-red-500" />
                  )
                }
              />
            </div>

            {/* Best Performer callout */}
            {bestPerformer && comparison.portfolios.length > 1 && (
              <div className="glass-card flex items-center gap-3 rounded-2xl border-green-500/20 bg-green-500/5 px-5 py-3">
                <TrendUp size={20} className="text-green-500" />
                <p className="text-sm text-foreground">
                  <span className="font-semibold">{bestPerformer.name}</span> is
                  the top performer at{" "}
                  <span className="font-semibold text-green-500">
                    {bestPerformer.total_return_percent >= 0 ? "+" : ""}
                    {bestPerformer.total_return_percent.toFixed(2)}%
                  </span>{" "}
                  return.
                </p>
              </div>
            )}

            {/* Side-by-Side Metrics */}
            <ComparisonTable portfolios={comparison.portfolios} />

            {/* Overlap Matrix */}
            <OverlapMatrix data={comparison} />

            {/* Holdings Breakdown */}
            <HoldingsBreakdown portfolios={comparison.portfolios} />

            {/* Reset button */}
            <div className="flex justify-center pt-2">
              <button
                onClick={() => {
                  compareMutation.reset();
                  setSelected(new Set());
                }}
                className="text-sm text-muted-foreground hover:text-foreground transition-colors"
              >
                Compare different portfolios
              </button>
            </div>
          </div>
        )}
      </div>
    </AuthenticatedLayout>
  );
}

export default function ComparePage() {
  return (
    <AuthGuard>
      <CompareContent />
    </AuthGuard>
  );
}
