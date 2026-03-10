/**
 * Sector Heatmap Page
 *
 * Displays a TreeMap visualization of sector performance, color-coded by daily
 * percentage change and sized by market capitalization.
 *
 * Uses the `/market-movers/heatmap` API endpoint which combines index
 * constituents with real-time quotes to produce sector-grouped data.
 *
 * Phase 5 of feature expansion plan.
 */
"use client";

import { useState, useMemo, useCallback } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Treemap, ResponsiveContainer, Tooltip } from "recharts";
import {
  CircleNotch,
  WarningCircle,
  ArrowsClockwise,
  CaretDown,
  ArrowSquareOut,
  TrendUp,
  TrendDown,
  Info,
} from "@phosphor-icons/react";
import { marketMoversApi, useAuthStore } from "@/lib/api";
import type { HeatmapResponse, HeatmapSector, HeatmapStock } from "@/types/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { AuthGuard } from "@/components/AuthGuard";
import { PageHeader } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";
import { cn, safeNum, formatLargeNumber } from "@/lib/utils";

// ── Index selector ───────────────────────────────────────────────────────

type IndexId = "sp500" | "nasdaq" | "dowjones";

const INDEX_OPTIONS: { id: IndexId; label: string }[] = [
  { id: "sp500", label: "S&P 500" },
  { id: "nasdaq", label: "NASDAQ 100" },
  { id: "dowjones", label: "Dow Jones" },
];

// ── Color mapping ────────────────────────────────────────────────────────

/**
 * Map a percentage change to a color on a red ↔ green gradient.
 * Clamps at ±5% for vivid saturation. Returns an HSL string.
 */
function pctToColor(pct: number): string {
  const clamped = Math.max(-5, Math.min(5, pct));
  // -5 → 0 (red), 0 → 60 (yellow), +5 → 120 (green)
  const hue = ((clamped + 5) / 10) * 120;
  const saturation = 65;
  // More vivid for larger changes, muted near 0
  const lightness = 40 + (1 - Math.abs(clamped) / 5) * 15;
  return `hsl(${hue}, ${saturation}%, ${lightness}%)`;
}

/**
 * Contrast-aware text color: white for dark backgrounds, dark for light.
 */
function textColorForPct(pct: number): string {
  const absPct = Math.abs(pct);
  return absPct > 1.5 ? "#ffffff" : "#1a1a2e";
}

// ── Treemap custom cell ──────────────────────────────────────────────────

interface TreemapCellProps {
  x: number;
  y: number;
  width: number;
  height: number;
  name: string;
  changesPercentage: number;
  symbol?: string;
  depth?: number;
  index?: number;
}

function HeatmapCell(props: TreemapCellProps) {
  const { x, y, width, height, name, changesPercentage, symbol, depth } = props;
  const pct = safeNum(changesPercentage);

  // Only render leaf nodes (stocks) — depth=2 in our sector→stock tree
  if (depth !== 2) return null;

  const bgColor = pctToColor(pct);
  const textColor = textColorForPct(pct);
  const showLabel = width > 50 && height > 30;
  const showPct = width > 40 && height > 22;

  return (
    <g>
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        fill={bgColor}
        stroke="var(--background)"
        strokeWidth={2}
        rx={3}
        style={{ cursor: "pointer" }}
        data-testid={`heatmap-cell-${symbol || name}`}
      />
      {showLabel && (
        <text
          x={x + width / 2}
          y={y + height / 2 - (showPct ? 6 : 0)}
          textAnchor="middle"
          dominantBaseline="central"
          fill={textColor}
          fontSize={Math.min(14, width / 5)}
          fontWeight="bold"
          style={{ pointerEvents: "none" }}
        >
          {symbol || name}
        </text>
      )}
      {showPct && (
        <text
          x={x + width / 2}
          y={y + height / 2 + 10}
          textAnchor="middle"
          dominantBaseline="central"
          fill={textColor}
          fontSize={Math.min(11, width / 6)}
          style={{ pointerEvents: "none", opacity: 0.9 }}
        >
          {pct >= 0 ? "+" : ""}
          {pct.toFixed(2)}%
        </text>
      )}
    </g>
  );
}

// ── Tooltip ──────────────────────────────────────────────────────────────

interface HeatmapTooltipProps {
  active?: boolean;
  payload?: Array<{
    payload: {
      name: string;
      symbol?: string;
      sector?: string;
      changesPercentage?: number;
      price?: number;
      change?: number;
      marketCap?: number;
    };
  }>;
}

function HeatmapTooltip({ active, payload }: HeatmapTooltipProps) {
  if (!active || !payload?.length) return null;

  const entry = payload[0];
  if (!entry) return null;
  const data = entry.payload;
  if (!data.symbol) return null; // Don't show for sector groups

  const pct = safeNum(data.changesPercentage);
  const isPositive = pct >= 0;

  return (
    <div className="glass-card p-3 text-sm max-w-[240px] shadow-xl">
      <div className="flex items-center justify-between gap-3 mb-1">
        <span className="font-bold text-foreground">{data.symbol}</span>
        <span
          className={cn(
            "text-xs font-mono font-semibold px-1.5 py-0.5 rounded",
            isPositive ? "bg-green-500/15 text-green-600" : "bg-red-500/15 text-red-600",
          )}
        >
          {isPositive ? "+" : ""}
          {pct.toFixed(2)}%
        </span>
      </div>
      <p className="text-xs text-muted-foreground truncate mb-2">{data.name}</p>
      <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
        <span className="text-muted-foreground">Price</span>
        <span className="text-right font-mono">${safeNum(data.price).toFixed(2)}</span>
        <span className="text-muted-foreground">Change</span>
        <span
          className={cn(
            "text-right font-mono",
            isPositive ? "text-green-600" : "text-red-600",
          )}
        >
          {isPositive ? "+" : ""}
          {safeNum(data.change).toFixed(2)}
        </span>
        <span className="text-muted-foreground">Mkt Cap</span>
        <span className="text-right font-mono">
          {formatLargeNumber(safeNum(data.marketCap))}
        </span>
        {data.sector && (
          <>
            <span className="text-muted-foreground">Sector</span>
            <span className="text-right truncate">{data.sector}</span>
          </>
        )}
      </div>
    </div>
  );
}

// ── Sector Summary Bar ───────────────────────────────────────────────────

function SectorSummaryBar({
  sectors,
  onSectorClick,
}: {
  sectors: HeatmapSector[];
  onSectorClick: (sectorName: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2 stagger-in" data-testid="sector-summary-bar">
      {sectors.map((sector) => {
        const pct = safeNum(sector.changesPercentage);
        const isPositive = pct >= 0;
        return (
          <button
            key={sector.name}
            onClick={() => onSectorClick(sector.name)}
            className={cn(
              "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium",
              "glass-card transition-colors",
              "hover:bg-muted/50",
            )}
            data-testid={`sector-badge-${sector.name}`}
          >
            <span className="truncate max-w-[120px]">{sector.name}</span>
            <span
              className={cn(
                "font-mono font-semibold",
                isPositive ? "text-green-600" : "text-red-600",
              )}
            >
              {isPositive ? "+" : ""}
              {pct.toFixed(2)}%
            </span>
          </button>
        );
      })}
    </div>
  );
}

// ── Drill-down Table ─────────────────────────────────────────────────────

function SectorDrillDown({
  sector,
  onClose,
  onStockClick,
}: {
  sector: HeatmapSector;
  onClose: () => void;
  onStockClick: (symbol: string) => void;
}) {
  const pct = safeNum(sector.changesPercentage);
  const isPositive = pct >= 0;

  return (
    <div
      className="glass-card overflow-hidden"
      data-testid="sector-drilldown"
    >
      <div className="flex items-center justify-between px-5 py-4 border-b border-border">
        <div>
          <h3 className="font-heading font-semibold text-lg">{sector.name}</h3>
          <div className="flex items-center gap-3 mt-1 text-sm text-muted-foreground">
            <span>{sector.stockCount} stocks</span>
            <span>•</span>
            <span>{formatLargeNumber(safeNum(sector.marketCap))}</span>
            <span>•</span>
            <span
              className={cn(
                "font-mono font-semibold",
                isPositive ? "text-green-600" : "text-red-600",
              )}
            >
              {isPositive ? "+" : ""}
              {pct.toFixed(2)}%
            </span>
          </div>
        </div>
        <button onClick={onClose} className="btn-secondary text-xs">
          Back to map
        </button>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="drilldown-table">
          <thead>
            <tr className="border-b border-border/50 bg-muted/20">
              <th className="px-4 py-3 text-left text-xs font-semibold text-muted-foreground">
                Symbol
              </th>
              <th className="px-4 py-3 text-left text-xs font-semibold text-muted-foreground">
                Company
              </th>
              <th className="px-4 py-3 text-right text-xs font-semibold text-muted-foreground">
                Price
              </th>
              <th className="px-4 py-3 text-right text-xs font-semibold text-muted-foreground">
                Change
              </th>
              <th className="px-4 py-3 text-right text-xs font-semibold text-muted-foreground">
                Change %
              </th>
              <th className="px-4 py-3 text-right text-xs font-semibold text-muted-foreground">
                Mkt Cap
              </th>
              <th className="w-10 px-4 py-3" />
            </tr>
          </thead>
          <tbody>
            {sector.stocks.map((stock) => {
              const sPct = safeNum(stock.changesPercentage);
              const sChange = safeNum(stock.change);
              const sPos = sChange >= 0;

              return (
                <tr
                  key={stock.symbol}
                  onClick={() => onStockClick(stock.symbol)}
                  className="border-b border-border/50 last:border-b-0 glass-table-row cursor-pointer transition-colors group"
                  data-testid={`drilldown-row-${stock.symbol}`}
                >
                  <td className="px-4 py-3 font-semibold">{stock.symbol}</td>
                  <td className="px-4 py-3 text-muted-foreground max-w-[200px] truncate">
                    {stock.name}
                  </td>
                  <td className="px-4 py-3 text-right font-mono">
                    ${safeNum(stock.price).toFixed(2)}
                  </td>
                  <td
                    className={cn(
                      "px-4 py-3 text-right font-mono",
                      sPos ? "text-green-600" : "text-red-600",
                    )}
                  >
                    {sPos ? "+" : ""}
                    {sChange.toFixed(2)}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <span
                      className={cn(
                        "inline-flex items-center gap-0.5 px-2 py-0.5 rounded-full text-xs font-mono font-semibold",
                        sPos
                          ? "bg-green-500/10 text-green-600"
                          : "bg-red-500/10 text-red-600",
                      )}
                    >
                      {sPos ? (
                        <TrendUp size={12} weight="bold" />
                      ) : (
                        <TrendDown size={12} weight="bold" />
                      )}
                      {sPos ? "+" : ""}
                      {sPct.toFixed(2)}%
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-muted-foreground">
                    {formatLargeNumber(safeNum(stock.marketCap))}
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
    </div>
  );
}

// ── Color Legend ──────────────────────────────────────────────────────────

function ColorLegend() {
  const steps = [-5, -3, -1, 0, 1, 3, 5];
  return (
    <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
      <span>−5%</span>
      <div className="flex h-3 rounded overflow-hidden">
        {steps.map((pct) => (
          <div
            key={pct}
            className="w-6 h-3"
            style={{ backgroundColor: pctToColor(pct) }}
          />
        ))}
      </div>
      <span>+5%</span>
    </div>
  );
}

// ── Page component ───────────────────────────────────────────────────────

export default function HeatmapPage() {
  return (
    <AuthGuard>
      <HeatmapContent />
    </AuthGuard>
  );
}

function HeatmapContent() {
  const router = useRouter();
  const { t } = useTranslation();
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);

  const [selectedIndex, setSelectedIndex] = useState<IndexId>("sp500");
  const [drillSector, setDrillSector] = useState<string | null>(null);

  // ── Data fetching ─────────────────────────────────────────────────────

  const {
    data: heatmapData,
    isLoading,
    isFetching,
    error,
    refetch,
  } = useQuery({
    queryKey: ["heatmap", selectedIndex],
    queryFn: () => marketMoversApi.heatmap(selectedIndex),
    enabled: isAuthenticated,
    staleTime: 5 * 60_000, // 5 min — matches backend cache TTL
    refetchInterval: 5 * 60_000,
  });

  // ── Transform data for Recharts Treemap ───────────────────────────────

  const treemapData = useMemo(() => {
    if (!heatmapData?.sectors) return [];

    return heatmapData.sectors.map((sector) => ({
      name: sector.name,
      children: sector.stocks.map((stock) => ({
        name: stock.name,
        symbol: stock.symbol,
        sector: sector.name,
        size: safeNum(stock.marketCap),
        marketCap: safeNum(stock.marketCap),
        changesPercentage: safeNum(stock.changesPercentage),
        price: safeNum(stock.price),
        change: safeNum(stock.change),
      })),
    }));
  }, [heatmapData]);

  // ── Drill-down sector ─────────────────────────────────────────────────

  const drillSectorData = useMemo(() => {
    if (!drillSector || !heatmapData?.sectors) return null;
    return heatmapData.sectors.find((s) => s.name === drillSector) ?? null;
  }, [drillSector, heatmapData]);

  // ── Handlers ──────────────────────────────────────────────────────────

  const handleTreemapClick = useCallback(
    (data: { symbol?: string; sector?: string }) => {
      if (data.symbol) {
        router.push(`/analysis/?ticker=${encodeURIComponent(data.symbol)}`);
      } else if (data.sector) {
        setDrillSector(data.sector);
      }
    },
    [router],
  );

  const handleSectorClick = useCallback((sectorName: string) => {
    setDrillSector(sectorName);
  }, []);

  const goToAnalysis = useCallback(
    (symbol: string) => {
      router.push(`/analysis/?ticker=${encodeURIComponent(symbol)}`);
    },
    [router],
  );

  // ── Stats summary ─────────────────────────────────────────────────────

  const stats = useMemo(() => {
    if (!heatmapData) return null;
    const allStocks = heatmapData.sectors.flatMap((s) => s.stocks);
    const advancing = allStocks.filter((s) => safeNum(s.changesPercentage) > 0).length;
    const declining = allStocks.filter((s) => safeNum(s.changesPercentage) < 0).length;
    const unchanged = allStocks.length - advancing - declining;
    return { advancing, declining, unchanged, total: allStocks.length };
  }, [heatmapData]);

  return (
    <AuthenticatedLayout>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {/* ── Header ──────────────────────────────────────────────────── */}
        <PageHeader
          title={t("nav.heatmap")}
          subtitle="Market cap weighted sector performance — size = market cap, color = daily change"
          actions={
            <div className="flex items-center gap-3">
              {/* Index selector */}
              <div className="relative">
                <select
                  value={selectedIndex}
                  onChange={(e) => {
                    setSelectedIndex(e.target.value as IndexId);
                    setDrillSector(null);
                  }}
                  className="glass-input appearance-none px-4 py-2 pr-8 text-sm font-medium cursor-pointer"
                  data-testid="index-selector"
                >
                  {INDEX_OPTIONS.map((opt) => (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                    </option>
                  ))}
                </select>
                <CaretDown
                  size={14}
                  weight="bold"
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground pointer-events-none"
                />
              </div>

              <button
                onClick={() => refetch()}
                className="btn-accent flex items-center gap-1.5 text-sm"
              >
                <ArrowsClockwise size={16} />
                Refresh
              </button>
            </div>
          }
        />

        {/* ── SWR Refresh Banner ─────────────────────────────────── */}
        {isFetching && !isLoading && (
          <div className="relative overflow-hidden rounded-lg border border-blue-200 dark:border-blue-800 bg-blue-50/80 dark:bg-blue-500/10 px-4 py-2.5">
            <div className="flex items-center gap-2">
              <ArrowsClockwise size={14} weight="bold" className="text-blue-500 animate-spin" />
              <span className="text-sm font-medium text-blue-700 dark:text-blue-300">Heatmap is refreshing…</span>
              <span className="text-xs text-blue-500/70">Showing cached data while updating</span>
            </div>
            <div className="absolute bottom-0 left-0 h-0.5 w-full bg-blue-200 dark:bg-blue-800">
              <div className="h-full bg-blue-500 animate-[swr-slide_1.5s_ease-in-out_infinite]" style={{ width: '40%' }} />
            </div>
          </div>
        )}

        {/* ── Stats Bar ───────────────────────────────────────────────── */}
        {stats && (
          <div className="flex items-center flex-wrap gap-4 text-sm">
            <div className="flex items-center gap-2 px-3 py-1.5 glass-badge-muted">
              <span className="text-muted-foreground">{heatmapData?.index}</span>
              <span className="font-semibold">{stats.total} stocks</span>
            </div>
            <div className="flex items-center gap-1.5 text-green-600">
              <TrendUp size={14} weight="bold" />
              <span className="font-semibold">{stats.advancing}</span>
              <span className="text-muted-foreground text-xs">advancing</span>
            </div>
            <div className="flex items-center gap-1.5 text-red-600">
              <TrendDown size={14} weight="bold" />
              <span className="font-semibold">{stats.declining}</span>
              <span className="text-muted-foreground text-xs">declining</span>
            </div>
            {stats.unchanged > 0 && (
              <div className="flex items-center gap-1.5 text-muted-foreground">
                <span className="font-semibold">{stats.unchanged}</span>
                <span className="text-xs">unchanged</span>
              </div>
            )}
            <div className="ml-auto">
              <ColorLegend />
            </div>
          </div>
        )}

        {/* ── Loading / Error ─────────────────────────────────────────── */}
        {isLoading ? (
          <div className="glass-card flex items-center justify-center py-32">
            <div className="flex flex-col items-center gap-3">
              <CircleNotch
                size={40}
                weight="bold"
                className="text-primary animate-spin"
              />
              <p className="text-sm text-muted-foreground">
                Loading heatmap data...
              </p>
              <p className="text-xs text-muted-foreground/60">
                This may take a few seconds for the first load
              </p>
            </div>
          </div>
        ) : error ? (
          <div className="glass-card flex flex-col items-center justify-center py-24 gap-3">
            <WarningCircle
              size={40}
              weight="fill"
              className="text-destructive"
            />
            <p className="text-sm text-muted-foreground">
              Failed to load heatmap data
            </p>
            <button onClick={() => refetch()} className="btn-secondary text-xs">
              Retry
            </button>
          </div>
        ) : drillSectorData ? (
          /* ── Drill-down view ─────────────────────────────────────── */
          <SectorDrillDown
            sector={drillSectorData}
            onClose={() => setDrillSector(null)}
            onStockClick={goToAnalysis}
          />
        ) : (
          <>
            {/* ── Sector Summary Badges ────────────────────────────── */}
            {heatmapData && (
              <SectorSummaryBar
                sectors={heatmapData.sectors}
                onSectorClick={handleSectorClick}
              />
            )}

            {/* ── Treemap Chart ────────────────────────────────────── */}
            <div
              className="glass-card p-4"
              data-testid="heatmap-chart"
            >
              <div className="flex items-center gap-2 mb-3 text-xs text-muted-foreground">
                <Info size={14} />
                <span>
                  Click a stock to analyze it. Click a sector badge above to
                  drill down.
                </span>
              </div>

              <div style={{ width: "100%", height: 560 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <Treemap
                    data={treemapData}
                    dataKey="size"
                    stroke="var(--background)"
                    isAnimationActive={false}
                    content={
                      <HeatmapCell
                        x={0}
                        y={0}
                        width={0}
                        height={0}
                        name=""
                        changesPercentage={0}
                      />
                    }
                    onClick={(data) => {
                      if (data && typeof data === "object") {
                        handleTreemapClick(
                          data as { symbol?: string; sector?: string },
                        );
                      }
                    }}
                  >
                    <Tooltip content={<HeatmapTooltip />} />
                  </Treemap>
                </ResponsiveContainer>
              </div>
            </div>

            {/* ── Total Market Cap ─────────────────────────────────── */}
            {heatmapData && (
              <div className="text-xs text-muted-foreground text-center">
                Total market cap:{" "}
                {formatLargeNumber(safeNum(heatmapData.totalMarketCap))} •{" "}
                {heatmapData.sectorCount} sectors •{" "}
                {heatmapData.stockCount} stocks
              </div>
            )}
          </>
        )}
      </div>
    </AuthenticatedLayout>
  );
}
