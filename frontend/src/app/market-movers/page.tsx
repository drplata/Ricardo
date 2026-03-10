/**
 * Market Movers Dashboard
 *
 * Displays daily gainers, losers, most active stocks, and sector performance.
 * Data sourced from FMP via the /market-movers/* API endpoints.
 *
 * Phase 2 of feature expansion plan.
 */
"use client";

import { useState, useMemo, useCallback } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  TrendUp,
  TrendDown,
  Lightning,
  ChartBar,
  CaretUp,
  CaretDown,
  ArrowSquareOut,
  CircleNotch,
  WarningCircle,
  ArrowsClockwise,
} from "@phosphor-icons/react";
import { marketMoversApi, useAuthStore } from "@/lib/api";
import { EmptyState } from "@/components/ui/EmptyState";
import type { MarketMover, SectorPerformanceItem } from "@/types/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { AuthGuard } from "@/components/AuthGuard";
import { PageHeader } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";
import { cn, safeNum } from "@/lib/utils";

// ── Tab config ──────────────────────────────────────────────────────────

type TabId = "gainers" | "losers" | "actives" | "sectors";

const TABS: { id: TabId; labelKey: string; icon: typeof TrendUp }[] = [
  { id: "gainers", labelKey: "Gainers", icon: TrendUp },
  { id: "losers", labelKey: "Losers", icon: TrendDown },
  { id: "actives", labelKey: "Most Active", icon: Lightning },
  { id: "sectors", labelKey: "Sectors", icon: ChartBar },
];

// ── Sort config ─────────────────────────────────────────────────────────

type SortField = "symbol" | "name" | "price" | "change" | "changesPercentage";
type SortDir = "asc" | "desc";

function sortMovers(
  data: MarketMover[],
  field: SortField,
  dir: SortDir,
): MarketMover[] {
  return [...data].sort((a, b) => {
    const av = a[field];
    const bv = b[field];
    if (typeof av === "number" && typeof bv === "number") {
      return dir === "asc" ? av - bv : bv - av;
    }
    const as = String(av).toLowerCase();
    const bs = String(bv).toLowerCase();
    return dir === "asc" ? as.localeCompare(bs) : bs.localeCompare(as);
  });
}

// ── Page component ──────────────────────────────────────────────────────

export default function MarketMoversPage() {
  return (
    <AuthGuard>
      <MarketMoversContent />
    </AuthGuard>
  );
}

function MarketMoversContent() {
  const router = useRouter();
  const { t } = useTranslation();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);

  const [activeTab, setActiveTab] = useState<TabId>("gainers");
  const [sortField, setSortField] = useState<SortField>("changesPercentage");
  const [sortDir, setSortDir] = useState<SortDir>("desc");

  // ── Data fetching ───────────────────────────────────────────────────

  const {
    data: moversData,
    isLoading: moversLoading,
    error: moversError,
    refetch: refetchMovers,
  } = useQuery({
    queryKey: ["market-movers-all"],
    queryFn: marketMoversApi.all,
    enabled: isAuthenticated,
    staleTime: 60_000, // 1 min — matches backend cache TTL
    refetchInterval: 60_000,
  });

  const {
    data: sectorsData,
    isLoading: sectorsLoading,
    error: sectorsError,
    refetch: refetchSectors,
  } = useQuery({
    queryKey: ["market-movers-sectors"],
    queryFn: marketMoversApi.sectors,
    enabled: isAuthenticated && activeTab === "sectors",
    staleTime: 60_000,
    refetchInterval: 60_000,
  });

  // ── Sorting ─────────────────────────────────────────────────────────

  const handleSort = useCallback(
    (field: SortField) => {
      if (sortField === field) {
        setSortDir((d) => (d === "asc" ? "desc" : "asc"));
      } else {
        setSortField(field);
        setSortDir(field === "symbol" || field === "name" ? "asc" : "desc");
      }
    },
    [sortField],
  );

  const activeMovers = useMemo(() => {
    if (!moversData || activeTab === "sectors") return [];
    const raw = moversData[activeTab] ?? [];
    return sortMovers(raw, sortField, sortDir);
  }, [moversData, activeTab, sortField, sortDir]);

  const sortedSectors = useMemo(() => {
    if (!sectorsData?.sectors) return [];
    return [...sectorsData.sectors].sort(
      (a, b) => safeNum(b.changesPercentage) - safeNum(a.changesPercentage),
    );
  }, [sectorsData]);

  // ── Navigate to analysis page ───────────────────────────────────────

  const goToAnalysis = (symbol: string) => {
    router.push(`/analysis/?ticker=${encodeURIComponent(symbol)}`);
  };

  // ── Loading / error states ──────────────────────────────────────────

  const isLoading = activeTab === "sectors" ? sectorsLoading : moversLoading;
  const error = activeTab === "sectors" ? sectorsError : moversError;

  return (
    <AuthenticatedLayout>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {/* ── Header ────────────────────────────────────────────────── */}
        <PageHeader
          title={t("nav.market_movers")}
          subtitle="Daily top movers and sector performance"
          actions={
            <button
              onClick={() => {
                refetchMovers();
                refetchSectors();
              }}
              className="btn-accent flex items-center gap-1.5 text-sm"
            >
              <ArrowsClockwise size={16} />
              Refresh
            </button>
          }
        />

        {/* ── Tabs ──────────────────────────────────────────────────── */}
        <div
          className="flex gap-2 overflow-x-auto"
          role="tablist"
        >
          {TABS.map((tab) => {
            const TabIcon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                role="tab"
                aria-selected={active}
                onClick={() => setActiveTab(tab.id)}
                className={cn(
                  "flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium transition-all whitespace-nowrap",
                  active
                    ? "btn-accent"
                    : "glass-card hover:bg-muted/50 text-muted-foreground hover:text-foreground",
                )}
              >
                <TabIcon
                  size={16}
                  weight={active ? "fill" : "regular"}
                  className={
                    active
                      ? "text-white"
                      : ""
                  }
                />
                {tab.labelKey}
              </button>
            );
          })}
        </div>

        {/* ── Content ───────────────────────────────────────────────── */}
        <div className="glass-card overflow-hidden">
          {isLoading ? (
            <div className="flex items-center justify-center py-20">
              <CircleNotch
                size={32}
                weight="bold"
                className="text-primary animate-spin"
              />
            </div>
          ) : error ? (
            <div className="flex flex-col items-center justify-center py-20 gap-3">
              <WarningCircle
                size={40}
                weight="fill"
                className="text-destructive"
              />
              <p className="text-sm text-muted-foreground">
                Failed to load market data
              </p>
              <button
                onClick={() =>
                  activeTab === "sectors" ? refetchSectors() : refetchMovers()
                }
                className="btn-secondary text-xs"
              >
                Retry
              </button>
            </div>
          ) : activeTab === "sectors" ? (
            <SectorsTable sectors={sortedSectors} />
          ) : (
            <MoversTable
              movers={activeMovers}
              sortField={sortField}
              sortDir={sortDir}
              onSort={handleSort}
              onRowClick={goToAnalysis}
              tab={activeTab}
            />
          )}
        </div>
      </div>
    </AuthenticatedLayout>
  );
}

// ── Movers Table ──────────────────────────────────────────────────────

interface MoversTableProps {
  movers: MarketMover[];
  sortField: SortField;
  sortDir: SortDir;
  onSort: (field: SortField) => void;
  onRowClick: (symbol: string) => void;
  tab: TabId;
}

function MoversTable({
  movers,
  sortField,
  sortDir,
  onSort,
  onRowClick,
  tab,
}: MoversTableProps) {
  if (movers.length === 0) {
    return (
      <EmptyState
        icon={<Lightning size={32} />}
        title="No market movers"
        description="Market data is currently unavailable. Try refreshing in a few moments."
      />
    );
  }

  const columns: { field: SortField; label: string; align?: string }[] = [
    { field: "symbol", label: "Symbol" },
    { field: "name", label: "Company" },
    { field: "price", label: "Price", align: "text-right" },
    { field: "change", label: "Change", align: "text-right" },
    { field: "changesPercentage", label: "Change %", align: "text-right" },
  ];

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" data-testid="movers-table">
        <thead>
          <tr className="border-b border-border/50 bg-muted/20">
            <th className="w-10 px-4 py-3 text-left text-xs font-semibold text-muted-foreground">
              #
            </th>
            {columns.map((col) => (
              <th
                key={col.field}
                className={cn(
                  "px-4 py-3 text-xs font-semibold text-muted-foreground cursor-pointer select-none hover:text-foreground transition-colors",
                  col.align ?? "text-left",
                )}
                onClick={() => onSort(col.field)}
              >
                <span className="inline-flex items-center gap-1">
                  {col.label}
                  {sortField === col.field &&
                    (sortDir === "asc" ? (
                      <CaretUp size={12} weight="bold" />
                    ) : (
                      <CaretDown size={12} weight="bold" />
                    ))}
                </span>
              </th>
            ))}
            <th className="w-10 px-4 py-3" />
          </tr>
        </thead>
        <tbody>
          {movers.map((mover, idx) => {
            const pct = safeNum(mover.changesPercentage);
            const change = safeNum(mover.change);
            const isPositive = change >= 0;

            return (
              <tr
                key={mover.symbol}
                onClick={() => onRowClick(mover.symbol)}
                className="border-b border-border/50 last:border-b-0 glass-table-row cursor-pointer transition-colors group"
                data-testid={`mover-row-${mover.symbol}`}
              >
                <td className="px-4 py-3 text-muted-foreground text-xs">
                  {idx + 1}
                </td>
                <td className="px-4 py-3 font-semibold text-foreground">
                  {mover.symbol}
                </td>
                <td className="px-4 py-3 text-muted-foreground max-w-[200px] truncate">
                  {mover.name}
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  ${safeNum(mover.price).toFixed(2)}
                </td>
                <td
                  className={cn(
                    "px-4 py-3 text-right font-mono",
                    isPositive ? "text-green-600" : "text-red-600",
                  )}
                >
                  {isPositive ? "+" : ""}
                  {change.toFixed(2)}
                </td>
                <td
                  className={cn(
                    "px-4 py-3 text-right font-mono font-semibold",
                    isPositive ? "text-green-600" : "text-red-600",
                  )}
                >
                  <span
                    className={cn(
                      "inline-flex items-center gap-0.5 px-2 py-0.5 rounded-full text-xs",
                      isPositive
                        ? "bg-green-500/10 text-green-600"
                        : "bg-red-500/10 text-red-600",
                    )}
                  >
                    {isPositive ? (
                      <TrendUp size={12} weight="bold" />
                    ) : (
                      <TrendDown size={12} weight="bold" />
                    )}
                    {isPositive ? "+" : ""}
                    {pct.toFixed(2)}%
                  </span>
                </td>
                <td className="px-4 py-3">
                  <ArrowSquareOut
                    size={16}
                    className="text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity"
                  />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// ── Sectors Table ─────────────────────────────────────────────────────

interface SectorsTableProps {
  sectors: SectorPerformanceItem[];
}

function SectorsTable({ sectors }: SectorsTableProps) {
  if (sectors.length === 0) {
    return (
      <EmptyState
        icon={<ChartBar size={32} />}
        title="No sector data"
        description="Sector performance data is currently unavailable."
      />
    );
  }

  return (
    <div className="divide-y divide-border/50" data-testid="sectors-table">
      {sectors.map((sector) => {
        const pct = safeNum(sector.changesPercentage);
        const isPositive = pct >= 0;
        // Bar width proportional to the max absolute value
        const maxAbs = Math.max(
          ...sectors.map((s) => Math.abs(safeNum(s.changesPercentage))),
          1,
        );
        const barWidth = (Math.abs(pct) / maxAbs) * 100;

        return (
          <div
            key={sector.sector}
            className="flex items-center gap-4 px-5 py-4 glass-table-row transition-colors"
            data-testid={`sector-row-${sector.sector}`}
          >
            <div className="flex-1 min-w-0">
              <p className="font-medium text-sm truncate">{sector.sector}</p>
            </div>

            {/* Performance bar */}
            <div className="w-48 hidden sm:block">
              <div className="relative h-3 bg-muted rounded-full overflow-hidden">
                <div
                  className={cn(
                    "absolute top-0 h-full rounded-full transition-all",
                    isPositive ? "bg-green-500/60 left-1/2" : "bg-red-500/60 right-1/2",
                  )}
                  style={{ width: `${barWidth / 2}%` }}
                />
                {/* Center tick mark */}
                <div className="absolute left-1/2 top-0 w-px h-full bg-border" />
              </div>
            </div>

            <span
              className={cn(
                "text-sm font-mono font-semibold w-20 text-right",
                isPositive ? "text-green-600" : "text-red-600",
              )}
            >
              {isPositive ? "+" : ""}
              {pct.toFixed(2)}%
            </span>
          </div>
        );
      })}
    </div>
  );
}
