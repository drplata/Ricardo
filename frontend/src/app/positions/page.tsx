"use client";

import { useState, useMemo, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowsClockwise,
  CaretDown,
  CaretUp,
  CheckSquare,
  FolderPlus,
  Funnel,
  MagnifyingGlass,
  Square,
  TrendDown,
  TrendUp,
  X,
} from "@phosphor-icons/react";
import { toast } from "sonner";

import { positionsApi, useAuthStore } from "@/lib/api";
import { formatCurrency, formatPercent, cn } from "@/lib/utils";
import { useTranslation } from "@/lib/i18n";
import { AuthGuard } from "@/components/AuthGuard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { PageHeader } from "@/components/ui/GlassCard";
import { EmptyState } from "@/components/ui/EmptyState";

import type {
  UnifiedPosition,
  UnifiedPositionsResponse,
  BundlePositionsResponse,
} from "@/types/api";

// ── Sort helpers ─────────────────────────────────────────────────────────────

type SortKey =
  | "ticker"
  | "market_value"
  | "unrealized_pnl"
  | "unrealized_pnl_pct"
  | "quantity"
  | "avg_cost"
  | "weight";

function sortPositions(
  positions: UnifiedPosition[],
  key: SortKey,
  asc: boolean,
): UnifiedPosition[] {
  return [...positions].sort((a, b) => {
    const va = a[key] ?? 0;
    const vb = b[key] ?? 0;
    if (typeof va === "string" && typeof vb === "string")
      return asc ? va.localeCompare(vb) : vb.localeCompare(va);
    return asc
      ? (va as number) - (vb as number)
      : (vb as number) - (va as number);
  });
}

// ── Source badge ──────────────────────────────────────────────────────────────

function SourceBadge({ source }: { source: string }) {
  const color: Record<string, string> = {
    manual: "bg-blue-500/20 text-blue-400",
    strategy: "bg-emerald-500/20 text-emerald-400",
    rl_model: "bg-purple-500/20 text-purple-400",
    custom: "bg-amber-500/20 text-amber-400",
    broker_sync: "bg-cyan-500/20 text-cyan-400",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium",
        color[source] ?? "bg-muted text-muted-foreground",
      )}
    >
      {source.replace("_", " ")}
    </span>
  );
}

// ── PnL display ──────────────────────────────────────────────────────────────

function PnLCell({ value, percent }: { value: number; percent: number }) {
  const positive = value >= 0;
  return (
    <span
      className={cn(
        "flex items-center gap-1 tabular-nums",
        positive ? "text-emerald-500" : "text-red-400",
      )}
    >
      {positive ? (
        <TrendUp weight="bold" size={14} />
      ) : (
        <TrendDown weight="bold" size={14} />
      )}
      {formatCurrency(Math.abs(value))}
      <span className="text-xs opacity-70">({formatPercent(percent)})</span>
    </span>
  );
}

// ── Summary stat card ────────────────────────────────────────────────────────

function StatCard({
  label,
  value,
  subValue,
  positive,
}: {
  label: string;
  value: string;
  subValue?: string;
  positive?: boolean;
}) {
  return (
    <div className="glass-card rounded-xl p-4 flex flex-col gap-1">
      <span className="text-xs text-muted-foreground uppercase tracking-wider">
        {label}
      </span>
      <span className="text-xl font-bold text-foreground tabular-nums">
        {value}
      </span>
      {subValue && (
        <span
          className={cn(
            "text-sm tabular-nums",
            positive === undefined
              ? "text-muted-foreground"
              : positive
                ? "text-emerald-500"
                : "text-red-400",
          )}
        >
          {subValue}
        </span>
      )}
    </div>
  );
}

// ── Bundle modal ─────────────────────────────────────────────────────────────

function BundleModal({
  selectedIds,
  onClose,
  onSuccess,
}: {
  selectedIds: number[];
  onClose: () => void;
  onSuccess: (r: BundlePositionsResponse) => void;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  const mutation = useMutation({
    mutationFn: () =>
      positionsApi.bundle({
        name,
        description: description || undefined,
        position_ids: selectedIds,
      }),
    onSuccess: (data) => {
      toast.success(
        t("positions.bundle_success").replace("{count}", String(data.positions_moved)),
      );
      onSuccess(data);
    },
    onError: (err: Error & { response?: { data?: { detail?: string } } }) => {
      toast.error(err.response?.data?.detail || "Failed to create portfolio");
    },
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm">
      <div className="glass-card rounded-2xl p-6 w-full max-w-md mx-4 shadow-xl">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-foreground">
            {t("positions.bundle")}
          </h3>
          <button
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-muted transition-colors"
          >
            <X size={18} />
          </button>
        </div>

        <p className="text-sm text-muted-foreground mb-4">
          {t("positions.bundle_desc")} ({selectedIds.length}{" "}
          {t("positions.selected").replace("{count}", String(selectedIds.length))})
        </p>

        <div className="space-y-3">
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">
              {t("positions.bundle_name")}
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={100}
              placeholder="e.g. Tech Portfolio"
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
              data-testid="bundle-name-input"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">
              {t("positions.bundle_description")}
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              maxLength={500}
              rows={2}
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary resize-none"
              data-testid="bundle-desc-input"
            />
          </div>
        </div>

        <div className="flex justify-end gap-2 mt-5">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-lg text-sm text-muted-foreground hover:bg-muted transition-colors"
          >
            {t("positions.cancel")}
          </button>
          <button
            onClick={() => mutation.mutate()}
            disabled={!name.trim() || mutation.isPending}
            className="px-4 py-2 rounded-lg text-sm font-medium bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50 transition-colors"
            data-testid="bundle-submit"
          >
            {mutation.isPending ? "..." : t("positions.bundle")}
          </button>
        </div>
      </div>
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// MAIN PAGE
// ══════════════════════════════════════════════════════════════════════════════

export default function PositionsPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const token = useAuthStore((s) => s.token);

  // ── Filters ──────────────────────────────────────────────────────────────
  const [sourceFilter, setSourceFilter] = useState<string>("");
  const [paperFilter, setPaperFilter] = useState<string>("");
  const [search, setSearch] = useState("");
  const [showFilters, setShowFilters] = useState(false);

  // ── Sort ─────────────────────────────────────────────────────────────────
  const [sortKey, setSortKey] = useState<SortKey>("market_value");
  const [sortAsc, setSortAsc] = useState(false);

  // ── Selection ────────────────────────────────────────────────────────────
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [showBundleModal, setShowBundleModal] = useState(false);

  // ── Data fetching ────────────────────────────────────────────────────────
  const { data, isLoading, error } = useQuery<UnifiedPositionsResponse>({
    queryKey: ["positions", sourceFilter, paperFilter],
    queryFn: () =>
      positionsApi.list({
        source: sourceFilter || undefined,
        is_paper:
          paperFilter === "paper"
            ? true
            : paperFilter === "live"
              ? false
              : undefined,
      }),
    enabled: !!token,
    staleTime: 30_000,
  });

  const refreshMutation = useMutation({
    mutationFn: () => positionsApi.refreshPrices(),
    onSuccess: (r) => {
      toast.success(
        t("positions.prices_updated").replace("{count}", String(r.updated)),
      );
      queryClient.invalidateQueries({ queryKey: ["positions"] });
    },
    onError: () => toast.error("Failed to refresh prices"),
  });

  // ── Derived data ─────────────────────────────────────────────────────────
  const positions = useMemo(() => {
    if (!data?.positions) return [];
    let result = data.positions;
    if (search) {
      const q = search.toLowerCase();
      result = result.filter(
        (p) =>
          p.ticker.toLowerCase().includes(q) ||
          (p.company_name && p.company_name.toLowerCase().includes(q)),
      );
    }
    return sortPositions(result, sortKey, sortAsc);
  }, [data, search, sortKey, sortAsc]);

  // ── Selection helpers ────────────────────────────────────────────────────
  const toggleSelection = useCallback((id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const toggleAll = useCallback(() => {
    setSelectedIds((prev) => {
      if (prev.size === positions.length) return new Set();
      return new Set(positions.map((p) => p.id));
    });
  }, [positions]);

  // ── Sort handler ─────────────────────────────────────────────────────────
  const handleSort = useCallback(
    (key: SortKey) => {
      if (sortKey === key) setSortAsc(!sortAsc);
      else {
        setSortKey(key);
        setSortAsc(false);
      }
    },
    [sortKey, sortAsc],
  );

  const SortIcon = ({ col }: { col: SortKey }) =>
    sortKey === col ? (
      sortAsc ? (
        <CaretUp weight="bold" size={12} />
      ) : (
        <CaretDown weight="bold" size={12} />
      )
    ) : null;

  // ── Bundle callback ──────────────────────────────────────────────────────
  const handleBundleSuccess = useCallback(() => {
    setSelectedIds(new Set());
    setShowBundleModal(false);
    queryClient.invalidateQueries({ queryKey: ["positions"] });
    queryClient.invalidateQueries({ queryKey: ["portfolios"] });
  }, [queryClient]);

  // ════════════════════════════════════════════════════════════════════════
  // RENDER
  // ════════════════════════════════════════════════════════════════════════

  return (
    <AuthGuard>
      <AuthenticatedLayout>
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6">
          {/* Header */}
          <PageHeader
            title={t("positions.title")}
            subtitle={t("positions.subtitle")}
            actions={
              <div className="flex items-center gap-2 flex-wrap">
                {selectedIds.size > 0 && (
                  <button
                    onClick={() => setShowBundleModal(true)}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium bg-primary text-primary-foreground hover:bg-primary/90 transition-colors"
                    data-testid="bundle-btn"
                  >
                    <FolderPlus size={16} />
                    {t("positions.bundle")} ({selectedIds.size})
                  </button>
                )}
                <button
                  onClick={() => refreshMutation.mutate()}
                  disabled={refreshMutation.isPending}
                  className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm border border-border text-foreground hover:bg-muted transition-colors disabled:opacity-50"
                  data-testid="refresh-btn"
                >
                  <ArrowsClockwise
                    size={16}
                    className={refreshMutation.isPending ? "animate-spin" : ""}
                  />
                  {t("positions.refresh_prices")}
                </button>
              </div>
            }
          />

          {/* Summary stats */}
          {data && data.count > 0 && (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
              <StatCard
                label={t("positions.total_value")}
                value={formatCurrency(data.total_value)}
              />
              <StatCard
                label={t("positions.total_cost")}
                value={formatCurrency(data.total_cost_basis)}
              />
              <StatCard
                label={t("positions.total_pnl")}
                value={formatCurrency(Math.abs(data.total_unrealized_pnl))}
                subValue={`${data.total_unrealized_pnl >= 0 ? "+" : "-"}${formatPercent(Math.abs(data.total_unrealized_pnl_pct))}`}
                positive={data.total_unrealized_pnl >= 0}
              />
              <StatCard
                label="Positions"
                value={String(data.count)}
              />
            </div>
          )}

          {/* Search + Filters */}
          <div className="flex flex-col sm:flex-row items-start sm:items-center gap-3 mb-4">
            <div className="relative flex-1 w-full sm:max-w-sm">
              <MagnifyingGlass
                size={16}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
              />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search by ticker or name..."
                className="w-full rounded-lg border border-border bg-background pl-9 pr-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
                data-testid="position-search"
              />
            </div>
            <button
              onClick={() => setShowFilters(!showFilters)}
              className={cn(
                "flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm border transition-colors",
                showFilters
                  ? "border-primary text-primary bg-primary/10"
                  : "border-border text-muted-foreground hover:bg-muted",
              )}
            >
              <Funnel size={16} />
              Filters
            </button>
          </div>

          {showFilters && (
            <div className="flex flex-wrap gap-3 mb-4 glass-card rounded-xl p-4">
              <select
                value={sourceFilter}
                onChange={(e) => setSourceFilter(e.target.value)}
                className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm text-foreground"
                data-testid="source-filter"
              >
                <option value="">{t("positions.all_sources")}</option>
                <option value="manual">{t("positions.source_manual")}</option>
                <option value="strategy">{t("positions.source_strategy")}</option>
                <option value="rl_model">{t("positions.source_rl_model")}</option>
                <option value="custom">{t("positions.source_custom")}</option>
                <option value="broker_sync">{t("positions.source_broker_sync")}</option>
              </select>
              <select
                value={paperFilter}
                onChange={(e) => setPaperFilter(e.target.value)}
                className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm text-foreground"
                data-testid="paper-filter"
              >
                <option value="">{t("positions.all_types")}</option>
                <option value="paper">{t("positions.paper_only")}</option>
                <option value="live">{t("positions.live_only")}</option>
              </select>
            </div>
          )}

          {/* Loading */}
          {isLoading && (
            <div className="flex justify-center py-20">
              <div className="h-8 w-8 rounded-full border-2 border-primary border-t-transparent animate-spin" />
            </div>
          )}

          {/* Error */}
          {error && (
            <div className="glass-card rounded-xl p-8 text-center">
              <p className="text-red-400">
                Failed to load positions. Please try again.
              </p>
            </div>
          )}

          {/* Empty state */}
          {!isLoading && !error && data && data.count === 0 && (
            <EmptyState
              title={t("positions.no_positions")}
              description={t("positions.no_positions_desc")}
            />
          )}

          {/* Position table */}
          {!isLoading && positions.length > 0 && (
            <div className="glass-card rounded-xl overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-sm" data-testid="positions-table">
                  <thead>
                    <tr className="border-b border-border text-left">
                      <th className="px-4 py-3 w-10">
                        <button
                          onClick={toggleAll}
                          className="text-muted-foreground hover:text-foreground transition-colors"
                          data-testid="select-all"
                        >
                          {selectedIds.size === positions.length &&
                          positions.length > 0 ? (
                            <CheckSquare size={18} weight="fill" />
                          ) : (
                            <Square size={18} />
                          )}
                        </button>
                      </th>
                      <SortableHeader
                        label="Ticker"
                        col="ticker"
                        current={sortKey}
                        asc={sortAsc}
                        onClick={handleSort}
                      />
                      <th className="px-4 py-3 text-muted-foreground font-medium">
                        Source
                      </th>
                      <SortableHeader
                        label="Qty"
                        col="quantity"
                        current={sortKey}
                        asc={sortAsc}
                        onClick={handleSort}
                        align="right"
                      />
                      <SortableHeader
                        label="Avg Cost"
                        col="avg_cost"
                        current={sortKey}
                        asc={sortAsc}
                        onClick={handleSort}
                        align="right"
                      />
                      <SortableHeader
                        label="Market Value"
                        col="market_value"
                        current={sortKey}
                        asc={sortAsc}
                        onClick={handleSort}
                        align="right"
                      />
                      <SortableHeader
                        label="P&L"
                        col="unrealized_pnl"
                        current={sortKey}
                        asc={sortAsc}
                        onClick={handleSort}
                        align="right"
                      />
                      <SortableHeader
                        label="Weight"
                        col="weight"
                        current={sortKey}
                        asc={sortAsc}
                        onClick={handleSort}
                        align="right"
                      />
                      <th className="px-4 py-3 text-muted-foreground font-medium text-center">
                        Type
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {positions.map((p) => (
                      <tr
                        key={p.id}
                        className={cn(
                          "border-b border-border/50 hover:bg-muted/30 transition-colors",
                          selectedIds.has(p.id) && "bg-primary/5",
                        )}
                        data-testid={`position-row-${p.ticker}`}
                      >
                        <td className="px-4 py-3">
                          <button
                            onClick={() => toggleSelection(p.id)}
                            className="text-muted-foreground hover:text-foreground transition-colors"
                          >
                            {selectedIds.has(p.id) ? (
                              <CheckSquare size={18} weight="fill" className="text-primary" />
                            ) : (
                              <Square size={18} />
                            )}
                          </button>
                        </td>
                        <td className="px-4 py-3">
                          <div>
                            <span className="font-semibold text-foreground">
                              {p.ticker}
                            </span>
                            {p.company_name && (
                              <p className="text-xs text-muted-foreground truncate max-w-[160px]">
                                {p.company_name}
                              </p>
                            )}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <SourceBadge source={p.source} />
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums text-foreground">
                          {p.quantity.toLocaleString(undefined, {
                            maximumFractionDigits: 4,
                          })}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums text-foreground">
                          {formatCurrency(p.avg_cost)}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums font-medium text-foreground">
                          {formatCurrency(p.market_value)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <PnLCell
                            value={p.unrealized_pnl}
                            percent={p.unrealized_pnl_pct}
                          />
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums text-muted-foreground">
                          {p.weight > 0
                            ? `${p.weight.toFixed(1)}%`
                            : "—"}
                        </td>
                        <td className="px-4 py-3 text-center">
                          <span
                            className={cn(
                              "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium",
                              p.is_paper
                                ? "bg-amber-500/20 text-amber-400"
                                : "bg-emerald-500/20 text-emerald-400",
                            )}
                          >
                            {p.is_paper ? "Paper" : "Live"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Bundle modal */}
          {showBundleModal && (
            <BundleModal
              selectedIds={Array.from(selectedIds)}
              onClose={() => setShowBundleModal(false)}
              onSuccess={handleBundleSuccess}
            />
          )}
        </div>
      </AuthenticatedLayout>
    </AuthGuard>
  );
}

// ── Sortable header helper ───────────────────────────────────────────────────

function SortableHeader({
  label,
  col,
  current,
  asc,
  onClick,
  align = "left",
}: {
  label: string;
  col: SortKey;
  current: SortKey;
  asc: boolean;
  onClick: (k: SortKey) => void;
  align?: "left" | "right";
}) {
  return (
    <th
      className={cn(
        "px-4 py-3 font-medium text-muted-foreground cursor-pointer select-none hover:text-foreground transition-colors",
        align === "right" && "text-right",
      )}
      onClick={() => onClick(col)}
    >
      <span className="inline-flex items-center gap-1">
        {label}
        {current === col &&
          (asc ? (
            <CaretUp weight="bold" size={12} />
          ) : (
            <CaretDown weight="bold" size={12} />
          ))}
      </span>
    </th>
  );
}
