/**
 * Dashboard Page — widget-based customizable grid layout.
 *
 * Sub-components (GlassCard, AnalyzeBadge, etc.) remain here.
 * Each logical section is wrapped as a widget rendered via
 * react-grid-layout through <DashboardGrid>.
 *
 * Batch 6 — full rewrite with drag-and-drop widgets.
 */
"use client";

import { useState, useRef, useCallback, useEffect, useMemo } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  ArrowRight,
  ChartBar,
  ChartLine,
  ChartPie,
  Clock,
  Coins,
  CurrencyDollar,
  Newspaper,
  Plus,
  Receipt,
  Sparkle,
  Wallet,
  ArrowSquareOut,
  CaretRight,
  ChartLineUp,
  CircleNotch,
  Warning,
  ArrowsClockwise,
  Lightning,
  TrendUp,
  TrendDown,
  Eye,
  Pulse,
  PencilSimple,
  FloppyDisk,
} from "@phosphor-icons/react";
import {
  portfolioApi,
  useAuthStore,
  marketApi,
  strategyApi,
  marketMoversApi,
} from "@/lib/api";
import { formatPercent, getValueColor, cn } from "@/lib/utils";
import { useCurrency } from "@/contexts/CurrencyContext";
import dynamic from "next/dynamic";
import { SPYChart, SectorBarChart } from "@/components/Charts";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import type { LayoutItem } from "react-grid-layout/legacy";

const MacroIndicators = dynamic(
  () =>
    import("@/components/dashboard/MacroIndicators").catch(() => ({
      default: () => null,
    })),
  { ssr: false },
);
const DashboardGrid = dynamic(
  () =>
    import("./DashboardGrid").then((m) => ({ default: m.DashboardGrid })),
  { ssr: false },
);
import { useTranslation } from "@/lib/i18n";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { WelcomeModal, OnboardingChecklist } from "@/components/Onboarding";
import { AIProfessorFAB } from "@/components/AIProfessorFAB";
import { AuthGuard } from "@/components/AuthGuard";
import { StatSkeleton, NewsItemSkeleton } from "@/components/ui/Skeleton";
import {
  StaggerContainer,
  StaggerItem,
} from "@/components/ui/PageTransition";
import { WidgetPicker } from "./WidgetPicker";
import {
  DEFAULT_LAYOUT,
  DEFAULT_VISIBLE_IDS,
  loadLayout,
  saveLayout,
  loadVisibleWidgets,
  saveVisibleWidgets,
  resetLayout as resetLayoutStorage,
  loadLayoutFromServer,
} from "./widget-registry";

/* ═══════════════════════════════════════════════════
   Types
   ═══════════════════════════════════════════════════ */

interface DashboardPortfolio {
  id: number;
  name: string;
  current_value?: number;
  capital?: number;
  total_gain_loss?: number;
  total_return?: number;
  holdings_count?: number;
  strategy_name?: string;
  created_at?: string;
  is_paper?: boolean;
}

interface NewsItem {
  title?: string;
  headline?: string;
  summary?: string;
  description?: string;
  source?: string;
  url?: string;
  published_at?: string;
  publishedDate?: string;
}

interface FeaturedStrategy {
  id: number;
  name: string;
  slug?: string;
  description?: string;
  category?: string;
  risk_level?: string;
  universe_name?: string;
  expected_annual_return?: number;
}

interface MarketMover {
  symbol: string;
  name?: string;
  price?: number;
  change?: number;
  changesPercentage?: number;
}

/* ═══════════════════════════════════════════════════
   Reusable Sub-Components  (unchanged)
   ═══════════════════════════════════════════════════ */

/** Glass-morphic clickable card with hover glow */
function GlassCard({
  children,
  href,
  onClick,
  className,
  hoverGlow = true,
}: {
  children: React.ReactNode;
  href?: string;
  onClick?: () => void;
  className?: string;
  hoverGlow?: boolean;
}) {
  const baseClass = cn(
    "block group relative glass-card",
    "transition-all duration-300",
    hoverGlow && "glass-card-hover",
    href || onClick ? "cursor-pointer" : "",
    className,
  );

  if (href) {
    return (
      <Link href={href} className={baseClass}>
        {children}
        {hoverGlow && (
          <div className="absolute inset-0 rounded-2xl opacity-0 group-hover:opacity-100 transition-opacity duration-500 pointer-events-none bg-gradient-to-br from-[#720886]/5 to-transparent" />
        )}
      </Link>
    );
  }

  return (
    <div className={baseClass} onClick={onClick}>
      {children}
      {hoverGlow && (
        <div className="absolute inset-0 rounded-2xl opacity-0 group-hover:opacity-100 transition-opacity duration-500 pointer-events-none bg-gradient-to-br from-[#720886]/5 to-transparent" />
      )}
    </div>
  );
}

/** Hover-reveal "Analyze" affordance badge */
function AnalyzeBadge({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 px-2 py-0.5 rounded-full",
        "text-[10px] font-semibold uppercase tracking-wide",
        "bg-[#720886]/20 text-[#c77ddb] border border-[#720886]/30",
        "opacity-0 group-hover:opacity-100 transition-all duration-300",
        "translate-y-1 group-hover:translate-y-0",
        className,
      )}
    >
      Analyze <ArrowRight size={10} weight="bold" />
    </span>
  );
}

/** Inline error block with retry */
function QueryError({
  onRetry,
  compact,
}: {
  onRetry: () => void;
  compact?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex items-center gap-2 text-red-400",
        compact ? "" : "flex-col text-center py-4",
      )}
    >
      <Warning
        size={compact ? 16 : 28}
        weight="bold"
        className="opacity-70"
      />
      <span className="text-sm">
        {compact ? "Load failed" : "Unable to load"}
      </span>
      <button
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          onRetry();
        }}
        className="text-xs font-medium underline underline-offset-2 hover:text-red-300 flex items-center gap-1"
      >
        <ArrowsClockwise size={12} /> Retry
      </button>
    </div>
  );
}

/** Skeleton placeholder for a list section */
function ListSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="animate-pulse divide-y divide-border">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="p-4 space-y-2">
          <div className="h-4 bg-muted rounded w-3/4" />
          <div className="h-3 bg-muted rounded w-1/2" />
        </div>
      ))}
    </div>
  );
}

/** Animated counter for stat values */
function AnimatedValue({
  value,
  prefix = "",
  suffix = "",
  decimals = 0,
}: {
  value: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
}) {
  const [displayed, setDisplayed] = useState(0);
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!value) {
      setDisplayed(0);
      return;
    }
    let frame: number;
    const duration = 800;
    const start = performance.now();
    const from = 0;
    const animate = (now: number) => {
      const elapsed = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - elapsed, 3);
      setDisplayed(from + (value - from) * eased);
      if (elapsed < 1) frame = requestAnimationFrame(animate);
    };
    frame = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(frame);
  }, [value]);

  return (
    <span ref={ref}>
      {prefix}
      {displayed.toLocaleString(undefined, {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      })}
      {suffix}
    </span>
  );
}

/* ── Market helpers ── */

function IndexTile({
  symbol,
  data,
}: {
  symbol: string;
  data: { price?: number; change_percent?: number; name?: string };
}) {
  const pct = data?.change_percent || 0;
  const isPositive = pct >= 0;
  const tickerMap: Record<string, string> = {
    SPY: "SPY",
    QQQ: "QQQ",
    DIA: "DIA",
    IXIC: "QQQ",
    VIX: "VIX",
    IWM: "IWM",
    "^GSPC": "SPY",
    "^DJI": "DIA",
  };
  const analysisTicker = tickerMap[symbol] || symbol;

  return (
    <GlassCard
      href={`/analysis/?ticker=${analysisTicker}`}
      className="p-4 h-full"
    >
      <div className="relative">
        <div className="flex items-center justify-between mb-1">
          <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
            {symbol}
          </p>
          <AnalyzeBadge />
        </div>
        <p className="text-lg font-bold text-foreground tabular-nums">
          {Number(data?.price || 0).toLocaleString(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
          })}
        </p>
        <div
          className={cn(
            "flex items-center gap-1 text-sm font-medium mt-0.5",
            isPositive ? "text-emerald-400" : "text-red-400",
          )}
        >
          {isPositive ? (
            <TrendUp size={14} weight="bold" />
          ) : (
            <TrendDown size={14} weight="bold" />
          )}
          <span className="tabular-nums">
            {isPositive ? "+" : ""}
            {formatPercent(pct)}
          </span>
        </div>
      </div>
    </GlassCard>
  );
}

function MoverRow({ mover, rank }: { mover: MarketMover; rank: number }) {
  const pct = mover.changesPercentage || 0;
  const isPositive = pct >= 0;

  return (
    <Link
      href={`/analysis/?ticker=${mover.symbol}`}
      className={cn(
        "group flex items-center gap-3 px-4 py-3",
        "hover:bg-muted/50 transition-colors",
        "border-b border-border/60 last:border-b-0",
      )}
    >
      <span className="text-[10px] font-bold text-muted-foreground/50 w-4 tabular-nums">
        {rank}
      </span>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-sm font-bold text-foreground">
            {mover.symbol}
          </span>
          <span className="text-xs text-muted-foreground/70 truncate hidden sm:inline">
            {mover.name}
          </span>
        </div>
      </div>
      <div className="text-right flex items-center gap-3">
        <span className="text-sm text-muted-foreground tabular-nums hidden sm:block">
          ${Number(mover.price || 0).toFixed(2)}
        </span>
        <span
          className={cn(
            "text-xs font-bold tabular-nums px-2 py-0.5 rounded-full",
            isPositive
              ? "bg-emerald-500/15 text-emerald-400"
              : "bg-red-500/15 text-red-400",
          )}
        >
          {isPositive ? "+" : ""}
          {pct.toFixed(2)}%
        </span>
      </div>
      <ArrowRight
        size={14}
        weight="bold"
        className="text-transparent group-hover:text-[#c77ddb] transition-colors"
      />
    </Link>
  );
}

function SectorRow({
  name,
  changePct,
}: {
  name: string;
  changePct: number;
}) {
  const isPositive = changePct >= 0;
  const barWidth = Math.min(Math.abs(changePct) * 10, 100);

  return (
    <Link
      href="/heatmap"
      className="group flex items-center gap-3 px-3 py-2.5 hover:bg-muted/50 rounded-lg transition-colors"
    >
      <span className="text-xs text-muted-foreground flex-1 truncate group-hover:text-foreground/80 transition-colors">
        {name}
      </span>
      <div className="w-20 h-1.5 bg-muted rounded-full overflow-hidden">
        <div
          className={cn(
            "h-full rounded-full transition-all duration-500",
            isPositive ? "bg-emerald-500/60" : "bg-red-500/60",
          )}
          style={{ width: `${barWidth}%` }}
        />
      </div>
      <span
        className={cn(
          "text-xs font-semibold tabular-nums w-16 text-right",
          isPositive ? "text-emerald-400" : "text-red-400",
        )}
      >
        {isPositive ? "+" : ""}
        {formatPercent(changePct)}
      </span>
    </Link>
  );
}

/* ═══════════════════════════════════════════════════
   Main Dashboard Page
   ═══════════════════════════════════════════════════ */

export default function DashboardPage() {
  return (
    <AuthGuard>
      <DashboardContent />
    </AuthGuard>
  );
}

function DashboardContent() {
  const router = useRouter();
  const { user, isAuthenticated } = useAuthStore();
  const { t } = useTranslation();
  const { formatMoney } = useCurrency();

  const displayName =
    user?.display_name?.split(" ")[0] ||
    user?.name?.split(" ")[0] ||
    user?.email?.split("@")[0] ||
    "Investor";

  /* ── Layout state ── */

  const [gridLayout, setGridLayout] = useState<LayoutItem[]>(() => {
    if (typeof window === "undefined") return DEFAULT_LAYOUT;
    return loadLayout() ?? DEFAULT_LAYOUT;
  });
  const [visibleWidgets, setVisibleWidgets] = useState<string[]>(() => {
    if (typeof window === "undefined") return DEFAULT_VISIBLE_IDS;
    return loadVisibleWidgets() ?? DEFAULT_VISIBLE_IDS;
  });
  const [isEditing, setIsEditing] = useState(false);

  // Hydrate layout from server on first mount (if localStorage is empty)
  useEffect(() => {
    const local = loadLayout();
    if (!local) {
      loadLayoutFromServer().then((server) => {
        if (server?.layouts?.length) {
          setGridLayout(server.layouts as LayoutItem[]);
          saveLayout(server.layouts as LayoutItem[]);
        }
        if (server?.visible_widgets?.length) {
          setVisibleWidgets(server.visible_widgets);
          saveVisibleWidgets(server.visible_widgets);
        }
      }).catch(() => {/* non-critical */});
    }
  }, []);

  const handleLayoutChange = useCallback((newLayout: LayoutItem[]) => {
    setGridLayout(newLayout);
    saveLayout(newLayout);
  }, []);

  const handleToggleWidget = useCallback(
    (id: string) => {
      setVisibleWidgets((prev) => {
        const next = prev.includes(id)
          ? prev.filter((w) => w !== id)
          : [...prev, id];
        saveVisibleWidgets(next);
        return next;
      });
    },
    [],
  );

  const handleRemoveWidget = useCallback((id: string) => {
    setVisibleWidgets((prev) => {
      const next = prev.filter((w) => w !== id);
      saveVisibleWidgets(next);
      return next;
    });
  }, []);

  const handleResetLayout = useCallback(() => {
    resetLayoutStorage();
    setGridLayout(DEFAULT_LAYOUT);
    setVisibleWidgets(DEFAULT_VISIBLE_IDS);
  }, []);

  /* ── Data queries ── */

  const {
    data: portfolios,
    isLoading: portfoliosLoading,
    isError: portfoliosError,
    refetch: refetchPortfolios,
  } = useQuery({
    queryKey: ["portfolios"],
    queryFn: portfolioApi.list,
    enabled: isAuthenticated,
    staleTime: 2 * 60 * 1000,
  });

  const {
    data: marketOverview,
    isLoading: marketLoading,
    isError: marketError,
    refetch: refetchMarket,
  } = useQuery({
    queryKey: ["market-overview"],
    queryFn: marketApi.marketOverview,
    enabled: isAuthenticated,
    staleTime: 60000,
  });

  const {
    data: newsData,
    isLoading: newsLoading,
    isError: newsError,
    refetch: refetchNews,
  } = useQuery({
    queryKey: ["market-news"],
    queryFn: () => marketApi.news(10),
    enabled: isAuthenticated,
    staleTime: 300000,
    retry: 1,
  });

  const { data: strategiesData } = useQuery({
    queryKey: ["strategies-featured"],
    queryFn: strategyApi.list,
    enabled: isAuthenticated,
    staleTime: 600000,
  });

  const { data: spyChartData } = useQuery({
    queryKey: ["spy-chart"],
    queryFn: marketApi.spyChart,
    enabled: isAuthenticated,
    staleTime: 300000,
    retry: 1,
  });

  const { data: moversData } = useQuery({
    queryKey: ["market-movers"],
    queryFn: marketMoversApi.all,
    enabled: isAuthenticated,
    staleTime: 60000,
    retry: 1,
  });

  /* ── Computed values ── */

  const totalValue =
    portfolios?.portfolios?.reduce(
      (sum: number, p: DashboardPortfolio) =>
        sum + (p.current_value || p.capital || 0),
      0,
    ) || 0;
  const totalGainLoss =
    portfolios?.portfolios?.reduce(
      (sum: number, p: DashboardPortfolio) => sum + (p.total_gain_loss || 0),
      0,
    ) || 0;
  const totalReturn = totalValue > 0 ? (totalGainLoss / totalValue) * 100 : 0;

  const indices = marketOverview?.indices || {};
  const sectors = marketOverview?.sectors || {};
  const featuredStrategies =
    (strategiesData as { strategies?: FeaturedStrategy[] })?.strategies?.slice(
      0,
      4,
    ) || [];
  const gainers = moversData?.gainers?.slice(0, 5) || [];
  const losers = moversData?.losers?.slice(0, 5) || [];

  /* ── Widget map: id → JSX ── */

  const widgetMap = useMemo(
    () => ({
      /* ── Stats Grid ── */
      stats: (
        <div className="h-full">
          <StaggerContainer className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 h-full">
            {/* Total Value */}
            <StaggerItem>
              <GlassCard href="/portfolios" className="p-5 h-full">
                <div className="flex items-center justify-between mb-3">
                  <span className="text-[11px] font-semibold text-muted-foreground uppercase tracking-widest">
                    Total Value
                  </span>
                  <div className="w-8 h-8 rounded-lg bg-[#720886]/15 flex items-center justify-center">
                    <Wallet
                      size={16}
                      weight="fill"
                      className="text-[#c77ddb]"
                    />
                  </div>
                </div>
                {portfoliosLoading ? (
                  <StatSkeleton />
                ) : (
                  <>
                    <div className="text-2xl font-bold text-foreground tabular-nums">
                      {formatMoney(totalValue)}
                    </div>
                    <div
                      className={cn(
                        "flex items-center gap-1 text-sm mt-1",
                        totalGainLoss >= 0
                          ? "text-emerald-400"
                          : "text-red-400",
                      )}
                    >
                      {totalGainLoss >= 0 ? (
                        <ArrowUp size={14} weight="bold" />
                      ) : (
                        <ArrowDown size={14} weight="bold" />
                      )}
                      <span className="tabular-nums">
                        {formatPercent(totalReturn)}
                      </span>
                    </div>
                  </>
                )}
                <AnalyzeBadge className="mt-2" />
              </GlassCard>
            </StaggerItem>

            {/* Portfolios Count */}
            <StaggerItem>
              <GlassCard href="/portfolios" className="p-5 h-full">
                <div className="flex items-center justify-between mb-3">
                  <span className="text-[11px] font-semibold text-muted-foreground uppercase tracking-widest">
                    Portfolios
                  </span>
                  <div className="w-8 h-8 rounded-lg bg-[#720886]/15 flex items-center justify-center">
                    <ChartPie
                      size={16}
                      weight="fill"
                      className="text-[#c77ddb]"
                    />
                  </div>
                </div>
                {portfoliosLoading ? (
                  <StatSkeleton />
                ) : portfoliosError ? (
                  <QueryError onRetry={refetchPortfolios} compact />
                ) : (
                  <>
                    <div className="text-2xl font-bold text-foreground tabular-nums">
                      {portfolios?.portfolios?.length || 0}
                    </div>
                    <div className="text-sm text-muted-foreground mt-1">
                      Active portfolios
                    </div>
                  </>
                )}
              </GlassCard>
            </StaggerItem>

            {/* S&P 500 */}
            <StaggerItem>
              <GlassCard href="/analysis/?ticker=SPY" className="p-5 h-full">
                <div className="flex items-center justify-between mb-3">
                  <span className="text-[11px] font-semibold text-muted-foreground uppercase tracking-widest">
                    S&P 500
                  </span>
                  <div className="w-8 h-8 rounded-lg bg-emerald-500/10 flex items-center justify-center">
                    <ChartLine
                      size={16}
                      weight="fill"
                      className="text-emerald-400"
                    />
                  </div>
                </div>
                {marketLoading ? (
                  <StatSkeleton />
                ) : marketError ? (
                  <QueryError onRetry={refetchMarket} compact />
                ) : (
                  <>
                    <div className="text-2xl font-bold text-foreground tabular-nums">
                      {Number(
                        indices?.SPY?.price || 0,
                      ).toLocaleString(undefined, {
                        minimumFractionDigits: 2,
                        maximumFractionDigits: 2,
                      })}
                    </div>
                    <div
                      className={cn(
                        "flex items-center gap-1 text-sm mt-1",
                        (indices?.SPY?.change_percent || 0) >= 0
                          ? "text-emerald-400"
                          : "text-red-400",
                      )}
                    >
                      {(indices?.SPY?.change_percent || 0) >= 0 ? (
                        <ArrowUp size={14} weight="bold" />
                      ) : (
                        <ArrowDown size={14} weight="bold" />
                      )}
                      <span className="tabular-nums">
                        {formatPercent(indices?.SPY?.change_percent || 0)}
                      </span>
                    </div>
                  </>
                )}
                <AnalyzeBadge className="mt-2" />
              </GlassCard>
            </StaggerItem>

            {/* VIX */}
            <StaggerItem>
              <GlassCard href="/analysis/?ticker=VIX" className="p-5 h-full">
                <div className="flex items-center justify-between mb-3">
                  <span className="text-[11px] font-semibold text-muted-foreground uppercase tracking-widest">
                    VIX (Fear)
                  </span>
                  <div className="w-8 h-8 rounded-lg bg-amber-500/10 flex items-center justify-center">
                    <Pulse
                      size={16}
                      weight="fill"
                      className="text-amber-400"
                    />
                  </div>
                </div>
                {marketLoading ? (
                  <StatSkeleton />
                ) : marketError ? (
                  <QueryError onRetry={refetchMarket} compact />
                ) : (
                  <>
                    <div className="text-2xl font-bold text-foreground tabular-nums">
                      {Number(indices?.VIX?.price || 0).toFixed(2)}
                    </div>
                    <div className="text-sm text-muted-foreground mt-1">
                      {(indices?.VIX?.price || 0) < 20
                        ? "🟢 Low volatility"
                        : (indices?.VIX?.price || 0) < 30
                          ? "🟡 Moderate"
                          : "🔴 High volatility"}
                    </div>
                  </>
                )}
                <AnalyzeBadge className="mt-2" />
              </GlassCard>
            </StaggerItem>
          </StaggerContainer>
        </div>
      ),

      /* ── S&P Chart ── */
      "spy-chart": (
        <GlassCard
          href="/analysis/?ticker=SPY"
          className="p-6 h-full"
          hoverGlow={false}
        >
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3">
              <h2 className="text-sm font-semibold text-foreground/80">
                S&P 500 Performance
              </h2>
              <span className="text-[10px] text-muted-foreground/70 px-2 py-0.5 rounded-full border border-border">
                3 Months
              </span>
            </div>
            <div className="flex items-center gap-3">
              <AIProfessorButton
                concept="S&P 500 Index"
                context="A stock market index tracking 500 large US companies"
              />
              <div className="flex items-center gap-4 text-xs text-muted-foreground/70">
                <span className="flex items-center gap-1">
                  <span className="w-3 h-0.5 bg-[#720886] rounded" />
                  SPY
                </span>
                <span className="flex items-center gap-1">
                  <span className="w-3 h-0.5 bg-muted-foreground/30 rounded" />
                  MA20
                </span>
              </div>
              <AnalyzeBadge />
            </div>
          </div>
          {spyChartData?.data && spyChartData.data.length > 0 ? (
            <SPYChart data={spyChartData.data} height={220} />
          ) : (
            <div className="h-[220px] flex items-center justify-center text-muted-foreground/70">
              <div className="text-center">
                <ChartLine size={40} className="mx-auto mb-2 opacity-40" />
                <p className="text-sm">Chart data loading...</p>
              </div>
            </div>
          )}
        </GlassCard>
      ),

      /* ── Sector Bar Chart ── */
      "sector-chart": (
        <GlassCard href="/heatmap" className="p-6 h-full" hoverGlow={false}>
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-foreground/80">
              Sectors
            </h2>
            <div className="flex items-center gap-2">
              <AIProfessorButton
                concept="Sector Performance"
                context="How different market sectors are performing"
              />
              <AnalyzeBadge />
            </div>
          </div>
          {Object.keys(sectors).length > 0 ? (
            <SectorBarChart
              data={Object.entries(sectors).map(
                ([name, data]: [string, any]) => ({
                  name,
                  value: data?.change_percent || 0,
                }),
              )}
              height={280}
            />
          ) : (
            <div className="h-[280px] flex items-center justify-center text-muted-foreground/70">
              <ChartBar size={40} className="mx-auto mb-2 opacity-40" />
              <p className="text-sm">Sector data loading...</p>
            </div>
          )}
        </GlassCard>
      ),

      /* ── Market Indices ── */
      "market-indices": (
        <div className="h-full">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-muted-foreground">
              <AIProfessorButton
                concept="Market Indices"
                context="Key stock market indices like S&P 500, NASDAQ, Dow Jones"
              />{" "}
              Market Indices
            </h2>
            <Link
              href="/market-movers"
              className="text-xs text-[#c77ddb] hover:text-[#d99ae5] transition-colors flex items-center gap-1"
            >
              View All <ArrowRight size={12} weight="bold" />
            </Link>
          </div>
          {marketLoading ? (
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-3">
              {Array.from({ length: 5 }).map((_, i) => (
                <div
                  key={i}
                  className="animate-pulse p-4 rounded-2xl border border-border bg-card/80"
                >
                  <div className="h-3 bg-muted rounded w-12 mb-2" />
                  <div className="h-5 bg-muted rounded w-20 mb-1" />
                  <div className="h-3 bg-muted rounded w-14" />
                </div>
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-3">
              {Object.entries(indices).map(([symbol, data]) => (
                <IndexTile key={symbol} symbol={symbol} data={data as any} />
              ))}
            </div>
          )}
        </div>
      ),

      /* ── Portfolios ── */
      portfolios: (
        <GlassCard className="overflow-hidden h-full" hoverGlow={false}>
          <div className="px-5 py-4 border-b border-border flex justify-between items-center">
            <h2 className="text-sm font-semibold text-foreground/80 flex items-center gap-2">
              <Wallet size={16} weight="fill" className="text-[#c77ddb]" />
              Your Portfolios
            </h2>
            <Link
              href="/portfolios"
              className="text-xs text-[#c77ddb] hover:text-[#d99ae5] transition-colors"
            >
              View All
            </Link>
          </div>
          {portfoliosLoading ? (
            <ListSkeleton rows={3} />
          ) : portfoliosError ? (
            <div className="p-8">
              <QueryError onRetry={refetchPortfolios} />
            </div>
          ) : portfolios?.portfolios?.length === 0 ? (
            <div className="p-10 text-center">
              <ChartPie
                size={40}
                weight="light"
                className="mx-auto text-muted-foreground/50 mb-3"
              />
              <h3 className="font-heading font-semibold text-muted-foreground mb-1 text-sm">
                No portfolios yet
              </h3>
              <p className="text-xs text-muted-foreground/70 mb-4">
                Create your first portfolio to start tracking.
              </p>
              <Link
                href="/portfolios/new"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg
                           bg-[#720886] text-white text-xs font-semibold
                           hover:bg-[#8a0aa3] transition-colors"
              >
                <Plus size={14} weight="bold" />
                Create Portfolio
              </Link>
            </div>
          ) : (
            <div className="divide-y divide-border overflow-y-auto max-h-[calc(100%-52px)]">
              {portfolios?.portfolios
                ?.slice(0, 5)
                .map((portfolio: DashboardPortfolio) => (
                  <Link
                    key={portfolio.id}
                    href="/portfolios"
                    className="group flex items-center justify-between px-5 py-3.5
                               hover:bg-muted/30 transition-colors"
                  >
                    <div>
                      <h3 className="text-sm font-semibold text-foreground group-hover:text-foreground transition-colors">
                        {portfolio.name}
                      </h3>
                      <p className="text-xs text-muted-foreground/70">
                        {portfolio.holdings_count || 0} positions
                        {portfolio.is_paper && (
                          <span className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded-full bg-amber-500/10 text-amber-400 border border-amber-500/20">
                            Paper
                          </span>
                        )}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-sm font-bold text-foreground tabular-nums">
                        {formatMoney(
                          portfolio.current_value || portfolio.capital || 0,
                        )}
                      </p>
                      <p
                        className={cn(
                          "text-xs tabular-nums",
                          (portfolio.total_return || 0) >= 0
                            ? "text-emerald-400"
                            : "text-red-400",
                        )}
                      >
                        {(portfolio.total_return || 0) >= 0 ? "+" : ""}
                        {formatPercent(portfolio.total_return || 0)}
                      </p>
                    </div>
                  </Link>
                ))}
            </div>
          )}
        </GlassCard>
      ),

      /* ── Top Movers ── */
      "top-movers": (
        <GlassCard className="overflow-hidden h-full" hoverGlow={false}>
          <div className="px-5 py-4 border-b border-border flex justify-between items-center">
            <h2 className="text-sm font-semibold text-foreground/80 flex items-center gap-2">
              <Lightning
                size={16}
                weight="fill"
                className="text-amber-400"
              />
              Top Movers
            </h2>
            <Link
              href="/market-movers"
              className="text-xs text-[#c77ddb] hover:text-[#d99ae5] transition-colors"
            >
              View All
            </Link>
          </div>
          <div className="grid grid-cols-2 divide-x divide-border overflow-y-auto max-h-[calc(100%-52px)]">
            {/* Gainers */}
            <div>
              <div className="px-4 py-2 border-b border-border/60">
                <span className="text-[10px] font-bold uppercase tracking-widest text-emerald-400/60">
                  Gainers
                </span>
              </div>
              {gainers.length > 0 ? (
                gainers.map((mover: MarketMover, i: number) => (
                  <MoverRow key={mover.symbol} mover={mover} rank={i + 1} />
                ))
              ) : (
                <div className="p-6 text-center text-muted-foreground/50 text-xs">
                  Loading...
                </div>
              )}
            </div>
            {/* Losers */}
            <div>
              <div className="px-4 py-2 border-b border-border/60">
                <span className="text-[10px] font-bold uppercase tracking-widest text-red-400/60">
                  Losers
                </span>
              </div>
              {losers.length > 0 ? (
                losers.map((mover: MarketMover, i: number) => (
                  <MoverRow key={mover.symbol} mover={mover} rank={i + 1} />
                ))
              ) : (
                <div className="p-6 text-center text-muted-foreground/50 text-xs">
                  Loading...
                </div>
              )}
            </div>
          </div>
        </GlassCard>
      ),

      /* ── Market News ── */
      "market-news": (
        <GlassCard className="overflow-hidden h-full" hoverGlow={false}>
          <div className="px-5 py-4 border-b border-border flex justify-between items-center">
            <h2 className="text-sm font-semibold text-foreground/80 flex items-center gap-2">
              <Newspaper
                size={16}
                weight="fill"
                className="text-sky-400"
              />
              Market News
            </h2>
            <Link
              href="/news"
              className="text-xs text-[#c77ddb] hover:text-[#d99ae5] transition-colors"
            >
              More
            </Link>
          </div>
          {newsLoading ? (
            <div className="p-4">
              <NewsItemSkeleton count={5} />
            </div>
          ) : newsError ? (
            <div className="p-8">
              <QueryError onRetry={refetchNews} />
            </div>
          ) : (newsData?.news?.length ?? 0) > 0 ? (
            <div className="divide-y divide-border overflow-y-auto max-h-[calc(100%-52px)]">
              {newsData?.news
                ?.slice(0, 6)
                .map((item: NewsItem, index: number) => (
                  <a
                    key={item.url || item.title || `news-${index}`}
                    href={item.url || "#"}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="group block px-5 py-3.5 hover:bg-muted/30 transition-colors"
                  >
                    <h4 className="text-sm font-medium text-foreground/80 group-hover:text-foreground mb-1 line-clamp-2 transition-colors">
                      {item.title || item.headline}
                    </h4>
                    <p className="text-xs text-muted-foreground/70 line-clamp-2 mb-2">
                      {item.summary || item.description || ""}
                    </p>
                    <div className="flex items-center gap-2 text-[10px] text-muted-foreground/50">
                      <Clock size={10} />
                      <span>{item.source || "Market News"}</span>
                      {(item.published_at || item.publishedDate) && (
                        <>
                          <span>•</span>
                          <span>
                            {new Date(
                              item.published_at || item.publishedDate || "",
                            ).toLocaleDateString()}
                          </span>
                        </>
                      )}
                      <ArrowSquareOut
                        size={10}
                        className="ml-auto opacity-0 group-hover:opacity-60 transition-opacity"
                      />
                    </div>
                  </a>
                ))}
            </div>
          ) : (
            <div className="p-10 text-center text-muted-foreground/50">
              <Newspaper size={32} className="mx-auto mb-2 opacity-30" />
              <p className="text-xs">No news available</p>
            </div>
          )}
        </GlassCard>
      ),

      /* ── Featured Strategies ── */
      "featured-strategies": (
        <GlassCard className="overflow-hidden h-full" hoverGlow={false}>
          <div className="px-5 py-4 border-b border-border flex justify-between items-center">
            <h2 className="text-sm font-semibold text-foreground/80 flex items-center gap-2">
              <Sparkle
                size={16}
                weight="fill"
                className="text-[#c77ddb]"
              />
              Strategies
            </h2>
            <Link
              href="/strategies"
              className="text-xs text-[#c77ddb] hover:text-[#d99ae5] transition-colors"
            >
              Explore
            </Link>
          </div>
          <div className="divide-y divide-border overflow-y-auto max-h-[calc(100%-88px)]">
            {featuredStrategies.map((strategy: FeaturedStrategy) => (
              <Link
                key={strategy.id}
                href={`/strategies/${strategy.slug}`}
                className="group block px-5 py-3.5 hover:bg-muted/30 transition-colors"
              >
                <div className="flex justify-between items-start">
                  <div className="flex-1 min-w-0">
                    <h4 className="text-sm font-medium text-foreground/80 group-hover:text-foreground truncate transition-colors">
                      {strategy.name}
                    </h4>
                    <p className="text-[10px] text-muted-foreground/70 capitalize">
                      {strategy.category?.replace("_", " ")} •{" "}
                      {strategy.risk_level?.replace("_", " ")}
                    </p>
                  </div>
                  <span className="text-sm font-bold text-emerald-400 tabular-nums">
                    {((strategy.expected_annual_return || 0) * 100).toFixed(0)}%
                  </span>
                </div>
              </Link>
            ))}
          </div>
          <div className="px-5 py-3 border-t border-border/60">
            <Link
              href="/strategies"
              className="flex items-center justify-center text-xs text-[#c77ddb] font-medium hover:text-[#d99ae5] transition-colors"
            >
              View all strategies
              <CaretRight size={14} weight="bold" className="ml-1" />
            </Link>
          </div>
        </GlassCard>
      ),

      /* ── Quick Actions ── */
      "quick-actions": (
        <div className="space-y-2 h-full">
          <h3 className="text-[10px] font-semibold uppercase tracking-widest text-muted-foreground/70 px-1">
            Quick Actions
          </h3>
          <GlassCard href="/options" className="p-3.5">
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-lg bg-sky-500/10 flex items-center justify-center">
                <ChartLineUp
                  size={16}
                  weight="fill"
                  className="text-sky-400"
                />
              </div>
              <div>
                <h4 className="text-sm font-medium text-foreground/80">
                  Options
                </h4>
                <p className="text-[10px] text-muted-foreground/70">
                  Black-Scholes pricing
                </p>
              </div>
            </div>
          </GlassCard>
          <GlassCard href="/crypto" className="p-3.5">
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-lg bg-amber-500/10 flex items-center justify-center">
                <Coins
                  size={16}
                  weight="fill"
                  className="text-amber-400"
                />
              </div>
              <div>
                <h4 className="text-sm font-medium text-foreground/80">
                  Crypto
                </h4>
                <p className="text-[10px] text-muted-foreground/70">
                  50+ cryptocurrencies
                </p>
              </div>
            </div>
          </GlassCard>
          <GlassCard href="/tax" className="p-3.5">
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-lg bg-emerald-500/10 flex items-center justify-center">
                <Receipt
                  size={16}
                  weight="fill"
                  className="text-emerald-400"
                />
              </div>
              <div>
                <h4 className="text-sm font-medium text-foreground/80">
                  Tax-Loss Harvesting
                </h4>
                <p className="text-[10px] text-muted-foreground/70">
                  Optimize tax efficiency
                </p>
              </div>
            </div>
          </GlassCard>
        </div>
      ),

      /* ── Macro Indicators ── */
      "macro-indicators": (
        <div className="h-full">
          <MacroIndicators />
        </div>
      ),

      /* ── Sector Performance ── */
      "sector-performance": (
        <GlassCard className="overflow-hidden h-full" hoverGlow={false}>
          <div className="px-4 py-3 border-b border-border flex justify-between items-center">
            <h3 className="text-xs font-semibold text-muted-foreground">
              Sector Performance
            </h3>
            <Link
              href="/heatmap"
              className="text-[10px] text-[#c77ddb] hover:text-[#d99ae5] transition-colors"
            >
              Heatmap →
            </Link>
          </div>
          <div className="p-2 overflow-y-auto max-h-[calc(100%-44px)]">
            {Object.entries(sectors).length > 0 ? (
              Object.entries(sectors)
                .slice(0, 8)
                .map(([name, data]: [string, any]) => (
                  <SectorRow
                    key={name}
                    name={name}
                    changePct={data?.change_percent || 0}
                  />
                ))
            ) : (
              <div className="p-6 text-center text-muted-foreground/50 text-xs">
                Loading sectors...
              </div>
            )}
          </div>
        </GlassCard>
      ),
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [
      portfoliosLoading,
      portfoliosError,
      portfolios,
      marketLoading,
      marketError,
      marketOverview,
      newsLoading,
      newsError,
      newsData,
      strategiesData,
      spyChartData,
      moversData,
      totalValue,
      totalGainLoss,
      totalReturn,
      indices,
      sectors,
      featuredStrategies,
      gainers,
      losers,
      formatMoney,
    ],
  );

  /* ── Render ── */

  return (
    <AuthenticatedLayout titleKey="dashboard.title">
      {/* Welcome Modal */}
      <WelcomeModal userName={displayName} />

      {/* ── Header Row ── */}
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-2xl font-heading font-bold text-foreground">
            {t("dashboard.title")}
          </h1>
          <p className="text-muted-foreground">Welcome, {displayName}!</p>
        </div>
        <div className="flex items-center gap-3">
          {/* Widget picker */}
          <WidgetPicker
            visibleWidgets={visibleWidgets}
            onToggleWidget={handleToggleWidget}
            onResetLayout={handleResetLayout}
          />
          {/* Edit mode toggle */}
          <button
            onClick={() => setIsEditing((v) => !v)}
            className={cn(
              "inline-flex items-center gap-2 px-3 py-2 rounded-xl text-sm font-medium",
              "border transition-all",
              isEditing
                ? "bg-emerald-500/20 border-emerald-500/40 text-emerald-400"
                : "border-border bg-card/80 text-muted-foreground hover:text-foreground hover:border-[#720886]/30",
            )}
            title={isEditing ? "Save layout" : "Customize layout"}
          >
            {isEditing ? (
              <>
                <FloppyDisk size={16} weight="bold" />
                Done
              </>
            ) : (
              <>
                <PencilSimple size={16} weight="bold" />
                Customize
              </>
            )}
          </button>
          {/* New Portfolio CTA */}
          <Link
            href="/portfolios/new"
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl
                       bg-[#720886] text-white text-sm font-semibold
                       hover:bg-[#8a0aa3] transition-colors shadow-lg shadow-[#720886]/20"
          >
            <Plus size={16} weight="bold" />
            New Portfolio
          </Link>
        </div>
      </div>

      {/* ── Market Status Pulse ── */}
      <div
        className={cn(
          "mb-6 px-4 py-2.5 rounded-xl flex items-center justify-between",
          "border",
          marketOverview?.market_status === "open"
            ? "border-emerald-500/20 bg-emerald-500/5"
            : "border-amber-500/20 bg-amber-500/5",
        )}
      >
        <div className="flex items-center gap-2">
          <div
            className={cn(
              "w-2 h-2 rounded-full",
              marketOverview?.market_status === "open"
                ? "bg-emerald-500 animate-pulse"
                : "bg-amber-500",
            )}
          />
          <span className="text-sm font-medium text-foreground/80">
            Market{" "}
            {marketOverview?.market_status === "open" ? "Open" : "Closed"}
          </span>
        </div>
        <span className="text-xs text-muted-foreground/70 tabular-nums">
          {new Date().toLocaleTimeString()}
        </span>
      </div>

      {/* ── Edit-mode indicator ── */}
      {isEditing && (
        <div className="mb-4 px-4 py-2 rounded-xl border border-[#720886]/30 bg-[#720886]/5 flex items-center gap-2 text-sm text-[#c77ddb]">
          <PencilSimple size={14} weight="bold" />
          <span>
            Drag widgets to rearrange • Resize from edges • Click{" "}
            <strong>Done</strong> when finished
          </span>
        </div>
      )}

      {/* ── Widget Grid ── */}
      <DashboardGrid
        layout={gridLayout}
        visibleWidgets={visibleWidgets}
        onLayoutChange={handleLayoutChange}
        onRemoveWidget={handleRemoveWidget}
        isEditing={isEditing}
        widgetMap={widgetMap}
      />

      {/* ── Fixed elements ── */}
      <OnboardingChecklist />
      <AIProfessorFAB />

      {/* Disclaimer */}
      <div className="mt-10 pt-6 border-t border-border">
        <p className="text-[10px] text-muted-foreground/50 text-center leading-relaxed max-w-2xl mx-auto">
          Investment information provided is for educational purposes only and
          does not constitute financial advice. Past performance is not
          indicative of future results. Please consult a qualified financial
          advisor before making investment decisions.
        </p>
      </div>
    </AuthenticatedLayout>
  );
}
