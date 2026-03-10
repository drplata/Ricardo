/**
 * Financial Calendars Dashboard
 *
 * Displays earnings, dividends, IPO, and economic event calendars
 * sourced from FMP via the /calendars/* API endpoints.
 *
 * Phase 3 of feature expansion plan.
 */
"use client";

import { useState, useMemo, useCallback } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  CalendarDots,
  CurrencyDollar,
  Rocket,
  ChartLineUp,
  TrendUp,
  TrendDown,
  CircleNotch,
  WarningCircle,
  ArrowsClockwise,
  ArrowSquareOut,
  CalendarBlank,
  CaretUp,
  CaretDown,
} from "@phosphor-icons/react";
import { calendarsApi, useAuthStore } from "@/lib/api";
import { EmptyState } from "@/components/ui/EmptyState";
import type {
  EarningsCalendarEntry,
  DividendCalendarEntry,
  IPOCalendarEntry,
  EconomicCalendarEntry,
} from "@/types/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { AuthGuard } from "@/components/AuthGuard";
import { PageHeader } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";
import { cn, safeNum } from "@/lib/utils";

// ── Helpers ─────────────────────────────────────────────────────────────

/** Format a date as YYYY-MM-DD for API params */
function fmtDate(d: Date): string {
  return d.toISOString().slice(0, 10);
}

/** Default "from" is today, "to" is +30 days */
function defaultRange(): { from: string; to: string } {
  const now = new Date();
  const to = new Date(now);
  to.setDate(to.getDate() + 30);
  return { from: fmtDate(now), to: fmtDate(to) };
}

/** Short human-readable date (e.g. "Feb 28") */
function shortDate(dateStr: string): string {
  if (!dateStr) return "—";
  const d = new Date(dateStr + "T00:00:00");
  if (isNaN(d.getTime())) return dateStr;
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

/** Format large numbers compactly (e.g. 1.2B, 350M) */
function compactNum(n: number | null | undefined): string {
  if (n == null || !Number.isFinite(n)) return "—";
  const abs = Math.abs(n);
  if (abs >= 1e12) return `${(n / 1e12).toFixed(1)}T`;
  if (abs >= 1e9) return `${(n / 1e9).toFixed(1)}B`;
  if (abs >= 1e6) return `${(n / 1e6).toFixed(1)}M`;
  if (abs >= 1e3) return `${(n / 1e3).toFixed(1)}K`;
  return n.toFixed(2);
}

// ── Tab config ──────────────────────────────────────────────────────────

type TabId = "earnings" | "dividends" | "ipo" | "economic";

const TABS: { id: TabId; label: string; icon: typeof CalendarDots }[] = [
  { id: "earnings", label: "Earnings", icon: ChartLineUp },
  { id: "dividends", label: "Dividends", icon: CurrencyDollar },
  { id: "ipo", label: "IPO", icon: Rocket },
  { id: "economic", label: "Economic", icon: CalendarBlank },
];

// ── Sort utilities ──────────────────────────────────────────────────────

type SortDir = "asc" | "desc";

function sortByField<T>(data: T[], field: string, dir: SortDir): T[] {
  return [...data].sort((a, b) => {
    const av = (a as Record<string, unknown>)[field];
    const bv = (b as Record<string, unknown>)[field];
    if (typeof av === "number" && typeof bv === "number") {
      return dir === "asc" ? av - bv : bv - av;
    }
    const as = String(av ?? "").toLowerCase();
    const bs = String(bv ?? "").toLowerCase();
    return dir === "asc" ? as.localeCompare(bs) : bs.localeCompare(as);
  });
}

// ── Page component ──────────────────────────────────────────────────────

export default function CalendarsPage() {
  return (
    <AuthGuard>
      <CalendarsContent />
    </AuthGuard>
  );
}

function CalendarsContent() {
  const router = useRouter();
  const { t } = useTranslation();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);

  const [activeTab, setActiveTab] = useState<TabId>("earnings");
  const [dateRange, setDateRange] = useState(defaultRange);
  const [sortField, setSortField] = useState<string>("date");
  const [sortDir, setSortDir] = useState<SortDir>("asc");

  // ── Data fetching ───────────────────────────────────────────────────

  const {
    data: earningsData,
    isLoading: earningsLoading,
    error: earningsError,
    refetch: refetchEarnings,
  } = useQuery({
    queryKey: ["calendars-earnings", dateRange],
    queryFn: () => calendarsApi.earnings(dateRange),
    enabled: isAuthenticated && activeTab === "earnings",
    staleTime: 300_000,
  });

  const {
    data: dividendsData,
    isLoading: dividendsLoading,
    error: dividendsError,
    refetch: refetchDividends,
  } = useQuery({
    queryKey: ["calendars-dividends", dateRange],
    queryFn: () => calendarsApi.dividends(dateRange),
    enabled: isAuthenticated && activeTab === "dividends",
    staleTime: 300_000,
  });

  const {
    data: ipoData,
    isLoading: ipoLoading,
    error: ipoError,
    refetch: refetchIPO,
  } = useQuery({
    queryKey: ["calendars-ipo", dateRange],
    queryFn: () => calendarsApi.ipo(dateRange),
    enabled: isAuthenticated && activeTab === "ipo",
    staleTime: 300_000,
  });

  const {
    data: economicData,
    isLoading: economicLoading,
    error: economicError,
    refetch: refetchEconomic,
  } = useQuery({
    queryKey: ["calendars-economic", dateRange],
    queryFn: () => calendarsApi.economic(dateRange),
    enabled: isAuthenticated && activeTab === "economic",
    staleTime: 300_000,
  });

  // ── Sorting ─────────────────────────────────────────────────────────

  const handleSort = useCallback(
    (field: string) => {
      if (sortField === field) {
        setSortDir((d) => (d === "asc" ? "desc" : "asc"));
      } else {
        setSortField(field);
        setSortDir("asc");
      }
    },
    [sortField],
  );

  // Reset sort when switching tabs
  const handleTabChange = useCallback((tab: TabId) => {
    setActiveTab(tab);
    setSortField("date");
    setSortDir("asc");
  }, []);

  // ── Navigate to analysis page ───────────────────────────────────────

  const goToAnalysis = (symbol: string) => {
    router.push(`/analysis/?ticker=${encodeURIComponent(symbol)}`);
  };

  // ── Active state resolution ─────────────────────────────────────────

  const loadingMap: Record<TabId, boolean> = {
    earnings: earningsLoading,
    dividends: dividendsLoading,
    ipo: ipoLoading,
    economic: economicLoading,
  };
  const errorMap: Record<TabId, Error | null> = {
    earnings: earningsError,
    dividends: dividendsError,
    ipo: ipoError,
    economic: economicError,
  };
  const refetchMap: Record<TabId, () => void> = {
    earnings: refetchEarnings,
    dividends: refetchDividends,
    ipo: refetchIPO,
    economic: refetchEconomic,
  };

  const isLoading = loadingMap[activeTab];
  const error = errorMap[activeTab];

  return (
    <AuthenticatedLayout>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {/* ── Header ──────────────────────────────────────────────── */}
        <PageHeader
          title={t("nav.calendars")}
          subtitle="Earnings, dividends, IPOs, and economic events"
          actions={
            <div className="flex items-center gap-3 flex-wrap">
              <div className="flex items-center gap-2 text-sm">
                <label htmlFor="cal-from" className="text-muted-foreground">
                  From
                </label>
                <input
                  id="cal-from"
                  type="date"
                  value={dateRange.from}
                  onChange={(e) =>
                    setDateRange((r) => ({ ...r, from: e.target.value }))
                  }
                  className="glass-input px-3 py-1.5 text-sm"
                  data-testid="date-from"
                />
                <label htmlFor="cal-to" className="text-muted-foreground">
                  To
                </label>
                <input
                  id="cal-to"
                  type="date"
                  value={dateRange.to}
                  onChange={(e) =>
                    setDateRange((r) => ({ ...r, to: e.target.value }))
                  }
                  className="glass-input px-3 py-1.5 text-sm"
                  data-testid="date-to"
                />
              </div>

              <button
                onClick={() => refetchMap[activeTab]()}
                className="btn-secondary flex items-center gap-1.5 text-sm"
              >
                <ArrowsClockwise size={16} />
                Refresh
              </button>
            </div>
          }
        />

        {/* ── Tabs ────────────────────────────────────────────────── */}
        <div
          className="flex gap-1.5 rounded-xl p-1 overflow-x-auto"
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
                onClick={() => handleTabChange(tab.id)}
                className={cn(
                  "flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium transition-all whitespace-nowrap",
                  active
                    ? "btn-accent"
                    : "glass-card text-muted-foreground hover:text-foreground hover:bg-muted/50",
                )}
              >
                <TabIcon
                  size={16}
                  weight={active ? "fill" : "regular"}
                />
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* ── Content ─────────────────────────────────────────────── */}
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
                Failed to load calendar data
              </p>
              <button
                onClick={() => refetchMap[activeTab]()}
                className="btn-secondary text-xs"
              >
                Retry
              </button>
            </div>
          ) : activeTab === "earnings" ? (
            <EarningsTable
              entries={earningsData?.earnings ?? []}
              sortField={sortField}
              sortDir={sortDir}
              onSort={handleSort}
              onRowClick={goToAnalysis}
            />
          ) : activeTab === "dividends" ? (
            <DividendsTable
              entries={dividendsData?.dividends ?? []}
              sortField={sortField}
              sortDir={sortDir}
              onSort={handleSort}
              onRowClick={goToAnalysis}
            />
          ) : activeTab === "ipo" ? (
            <IPOTable
              entries={ipoData?.ipos ?? []}
              sortField={sortField}
              sortDir={sortDir}
              onSort={handleSort}
              onRowClick={goToAnalysis}
            />
          ) : (
            <EconomicTable
              entries={economicData?.events ?? []}
              sortField={sortField}
              sortDir={sortDir}
              onSort={handleSort}
            />
          )}
        </div>
      </div>
    </AuthenticatedLayout>
  );
}

// ── Sort header component ──────────────────────────────────────────────

interface SortHeaderProps {
  field: string;
  label: string;
  sortField: string;
  sortDir: SortDir;
  onSort: (field: string) => void;
  align?: string;
}

function SortHeader({
  field,
  label,
  sortField,
  sortDir,
  onSort,
  align,
}: SortHeaderProps) {
  return (
    <th
      className={cn(
        "px-4 py-3 text-xs font-semibold text-muted-foreground cursor-pointer select-none hover:text-foreground transition-colors",
        align ?? "text-left",
      )}
      onClick={() => onSort(field)}
    >
      <span className="inline-flex items-center gap-1">
        {label}
        {sortField === field &&
          (sortDir === "asc" ? (
            <CaretUp size={12} weight="bold" />
          ) : (
            <CaretDown size={12} weight="bold" />
          ))}
      </span>
    </th>
  );
}

// ── Earnings Table ─────────────────────────────────────────────────────

interface EarningsTableProps {
  entries: EarningsCalendarEntry[];
  sortField: string;
  sortDir: SortDir;
  onSort: (field: string) => void;
  onRowClick: (symbol: string) => void;
}

function EarningsTable({
  entries,
  sortField,
  sortDir,
  onSort,
  onRowClick,
}: EarningsTableProps) {
  const sorted = useMemo(
    () => sortByField(entries, sortField, sortDir),
    [entries, sortField, sortDir],
  );

  if (sorted.length === 0) {
    return (
      <EmptyState
        icon={<CalendarDots size={32} />}
        title="No earnings data"
        description="No earnings reports found for the selected date range. Try adjusting the dates."
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" data-testid="earnings-table">
        <thead>
          <tr className="border-b border-border/50 bg-muted/20">
            <SortHeader field="date" label="Date" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="symbol" label="Symbol" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="eps" label="EPS" sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <SortHeader field="epsEstimated" label="EPS Est." sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <th className="px-4 py-3 text-xs font-semibold text-muted-foreground text-center">
              Surprise
            </th>
            <SortHeader field="revenue" label="Revenue" sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <SortHeader field="revenueEstimated" label="Rev. Est." sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <SortHeader field="time" label="Time" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <th className="w-10 px-4 py-3" />
          </tr>
        </thead>
        <tbody>
          {sorted.map((e, idx) => {
            const eps = safeNum(e.eps);
            const epsEst = safeNum(e.epsEstimated);
            const beat = eps > epsEst;
            const miss = eps < epsEst && eps !== 0;

            return (
              <tr
                key={`${e.symbol}-${e.date}-${idx}`}
                onClick={() => onRowClick(e.symbol)}
                className="glass-table-row border-b border-border/50 last:border-b-0 cursor-pointer group"
                data-testid={`earnings-row-${e.symbol}`}
              >
                <td className="px-4 py-3 text-muted-foreground">
                  {shortDate(e.date)}
                </td>
                <td className="px-4 py-3 font-semibold text-foreground">
                  {e.symbol}
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  ${eps.toFixed(2)}
                </td>
                <td className="px-4 py-3 text-right font-mono text-muted-foreground">
                  ${epsEst.toFixed(2)}
                </td>
                <td className="px-4 py-3 text-center">
                  {eps !== 0 && epsEst !== 0 ? (
                    <span
                      className={cn(
                        "inline-flex items-center gap-0.5",
                        beat
                          ? "glass-badge-green"
                          : miss
                            ? "glass-badge-red"
                            : "glass-badge-muted",
                      )}
                    >
                      {beat ? (
                        <TrendUp size={12} weight="bold" />
                      ) : miss ? (
                        <TrendDown size={12} weight="bold" />
                      ) : null}
                      {beat ? "Beat" : miss ? "Miss" : "In-line"}
                    </span>
                  ) : (
                    <span className="text-xs text-muted-foreground">—</span>
                  )}
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  {compactNum(e.revenue)}
                </td>
                <td className="px-4 py-3 text-right font-mono text-muted-foreground">
                  {compactNum(e.revenueEstimated)}
                </td>
                <td className="px-4 py-3 text-muted-foreground capitalize text-xs">
                  {e.time || "—"}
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

// ── Dividends Table ────────────────────────────────────────────────────

interface DividendsTableProps {
  entries: DividendCalendarEntry[];
  sortField: string;
  sortDir: SortDir;
  onSort: (field: string) => void;
  onRowClick: (symbol: string) => void;
}

function DividendsTable({
  entries,
  sortField,
  sortDir,
  onSort,
  onRowClick,
}: DividendsTableProps) {
  const sorted = useMemo(
    () => sortByField(entries, sortField, sortDir),
    [entries, sortField, sortDir],
  );

  if (sorted.length === 0) {
    return (
      <EmptyState
        icon={<CurrencyDollar size={32} />}
        title="No dividend data"
        description="No upcoming dividends found for the selected date range."
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" data-testid="dividends-table">
        <thead>
          <tr className="border-b border-border/50 bg-muted/20">
            <SortHeader field="date" label="Ex-Date" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="symbol" label="Symbol" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="dividend" label="Dividend" sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <SortHeader field="adjDividend" label="Adj. Dividend" sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <SortHeader field="recordDate" label="Record Date" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="paymentDate" label="Payment Date" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="declarationDate" label="Declaration" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <th className="w-10 px-4 py-3" />
          </tr>
        </thead>
        <tbody>
          {sorted.map((d, idx) => (
            <tr
              key={`${d.symbol}-${d.date}-${idx}`}
              onClick={() => onRowClick(d.symbol)}
              className="glass-table-row border-b border-border/50 last:border-b-0 cursor-pointer group"
              data-testid={`dividend-row-${d.symbol}`}
            >
              <td className="px-4 py-3 text-muted-foreground">
                {shortDate(d.date)}
              </td>
              <td className="px-4 py-3 font-semibold text-foreground">
                {d.symbol}
              </td>
              <td className="px-4 py-3 text-right font-mono text-green-600">
                ${safeNum(d.dividend).toFixed(2)}
              </td>
              <td className="px-4 py-3 text-right font-mono text-muted-foreground">
                ${safeNum(d.adjDividend).toFixed(2)}
              </td>
              <td className="px-4 py-3 text-muted-foreground text-xs">
                {shortDate(d.recordDate)}
              </td>
              <td className="px-4 py-3 text-muted-foreground text-xs">
                {shortDate(d.paymentDate)}
              </td>
              <td className="px-4 py-3 text-muted-foreground text-xs">
                {shortDate(d.declarationDate)}
              </td>
              <td className="px-4 py-3">
                <ArrowSquareOut
                  size={16}
                  className="text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity"
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ── IPO Table ──────────────────────────────────────────────────────────

interface IPOTableProps {
  entries: IPOCalendarEntry[];
  sortField: string;
  sortDir: SortDir;
  onSort: (field: string) => void;
  onRowClick: (symbol: string) => void;
}

function IPOTable({
  entries,
  sortField,
  sortDir,
  onSort,
  onRowClick,
}: IPOTableProps) {
  const sorted = useMemo(
    () => sortByField(entries, sortField, sortDir),
    [entries, sortField, sortDir],
  );

  if (sorted.length === 0) {
    return (
      <EmptyState
        icon={<Rocket size={32} />}
        title="No IPO data"
        description="No upcoming IPOs found for the selected date range."
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" data-testid="ipo-table">
        <thead>
          <tr className="border-b border-border/50 bg-muted/20">
            <SortHeader field="date" label="Date" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="symbol" label="Symbol" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="company" label="Company" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="exchange" label="Exchange" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="priceRange" label="Price Range" sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <SortHeader field="shares" label="Shares" sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <th className="w-10 px-4 py-3" />
          </tr>
        </thead>
        <tbody>
          {sorted.map((ipo, idx) => (
            <tr
              key={`${ipo.symbol}-${ipo.date}-${idx}`}
              onClick={() => ipo.symbol && onRowClick(ipo.symbol)}
              className={cn(
                "glass-table-row border-b border-border/50 last:border-b-0 group",
                ipo.symbol ? "cursor-pointer" : "",
              )}
              data-testid={`ipo-row-${ipo.symbol || idx}`}
            >
              <td className="px-4 py-3 text-muted-foreground">
                {shortDate(ipo.date)}
              </td>
              <td className="px-4 py-3 font-semibold text-foreground">
                {ipo.symbol || "TBD"}
              </td>
              <td className="px-4 py-3 text-muted-foreground max-w-[200px] truncate">
                {ipo.company}
              </td>
              <td className="px-4 py-3 text-muted-foreground text-xs">
                {ipo.exchange || "—"}
              </td>
              <td className="px-4 py-3 text-right font-mono text-sm">
                {ipo.priceRange || "—"}
              </td>
              <td className="px-4 py-3 text-right font-mono text-muted-foreground">
                {ipo.shares ? compactNum(ipo.shares) : "—"}
              </td>
              <td className="px-4 py-3">
                {ipo.symbol && (
                  <ArrowSquareOut
                    size={16}
                    className="text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity"
                  />
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ── Economic Events Table ──────────────────────────────────────────────

interface EconomicTableProps {
  entries: EconomicCalendarEntry[];
  sortField: string;
  sortDir: SortDir;
  onSort: (field: string) => void;
}

function EconomicTable({
  entries,
  sortField,
  sortDir,
  onSort,
}: EconomicTableProps) {
  const sorted = useMemo(
    () => sortByField(entries, sortField, sortDir),
    [entries, sortField, sortDir],
  );

  if (sorted.length === 0) {
    return (
      <EmptyState
        icon={<ChartLineUp size={32} />}
        title="No economic events"
        description="No economic events found for the selected date range."
      />
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" data-testid="economic-table">
        <thead>
          <tr className="border-b border-border/50 bg-muted/20">
            <SortHeader field="date" label="Date" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="event" label="Event" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="country" label="Country" sortField={sortField} sortDir={sortDir} onSort={onSort} />
            <SortHeader field="actual" label="Actual" sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <SortHeader field="consensus" label="Consensus" sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <SortHeader field="previous" label="Previous" sortField={sortField} sortDir={sortDir} onSort={onSort} align="text-right" />
            <SortHeader field="impact" label="Impact" sortField={sortField} sortDir={sortDir} onSort={onSort} />
          </tr>
        </thead>
        <tbody>
          {sorted.map((ev, idx) => {
            const actual = ev.actual;
            const consensus = ev.consensus;
            const better =
              actual != null && consensus != null && actual > consensus;
            const worse =
              actual != null && consensus != null && actual < consensus;

            return (
              <tr
                key={`${ev.event}-${ev.date}-${idx}`}
                className="glass-table-row border-b border-border/50 last:border-b-0"
                data-testid={`economic-row-${idx}`}
              >
                <td className="px-4 py-3 text-muted-foreground">
                  {shortDate(ev.date)}
                </td>
                <td className="px-4 py-3 font-medium text-foreground max-w-[250px] truncate">
                  {ev.event}
                </td>
                <td className="px-4 py-3 text-muted-foreground text-xs">
                  {ev.country || "—"}
                </td>
                <td
                  className={cn(
                    "px-4 py-3 text-right font-mono",
                    better
                      ? "text-green-600"
                      : worse
                        ? "text-red-600"
                        : "",
                  )}
                >
                  {actual != null ? actual.toFixed(2) : "—"}
                </td>
                <td className="px-4 py-3 text-right font-mono text-muted-foreground">
                  {consensus != null ? consensus.toFixed(2) : "—"}
                </td>
                <td className="px-4 py-3 text-right font-mono text-muted-foreground">
                  {ev.previous != null ? ev.previous.toFixed(2) : "—"}
                </td>
                <td className="px-4 py-3">
                  <ImpactBadge impact={ev.impact} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// ── Impact badge ───────────────────────────────────────────────────────

function ImpactBadge({ impact }: { impact: string }) {
  const level = (impact || "").toLowerCase();
  const badgeClass =
    level === "high"
      ? "glass-badge-red"
      : level === "medium"
        ? "glass-badge-amber"
        : level === "low"
          ? "glass-badge-green"
          : "glass-badge-muted";

  return (
    <span className={cn(badgeClass, "capitalize")}>
      {level || "—"}
    </span>
  );
}
