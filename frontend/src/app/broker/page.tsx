"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  LinkSimple,
  LinkBreak,
  Plugs,
  ArrowsClockwise,
  ChartLine,
  TrendUp,
  TrendDown,
  WarningCircle,
  CheckCircle,
  CircleNotch,
  Trash,
  ArrowCounterClockwise,
  PaperPlaneTilt,
  Pulse,
} from "@phosphor-icons/react";
import { brokerApi, portfolioApi, useAuthStore } from "@/lib/api";
import { BrokerConnection } from "@/types/api";
import { formatCurrency, formatPercent, cn } from "@/lib/utils";
import { toast } from "sonner";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { RebalanceSettings } from "@/components/RebalanceSettings";
import { RebalanceDashboard } from "@/components/RebalanceDashboard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useTranslation } from "@/lib/i18n";
import { useModalAccessibility } from "@/hooks/useModalAccessibility";
import Link from "next/link";
import { LazyAllocationDonut } from "@/components/lazy-charts";
import { PageHeader, SectionHeader } from "@/components/ui/GlassCard";

interface LegacyPosition {
  symbol: string;
  quantity: number;
  avg_entry_price: number;
  current_price: number;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
}

interface BrokerPortfolio {
  id: number;
  name: string;
  current_value?: number;
  strategy_name?: string;
}

interface BrokerOrder {
  order_id: string;
  symbol: string;
  side: string;
  order_type: string;
  qty: number;
  filled_qty: number;
  filled_price?: number;
  status: string;
  submitted_at?: string;
}

interface BrokerPosition {
  symbol: string;
  symbol_type: string;
  market_value: number;
  avg_cost: number;
  quantity: number;
  is_tracked: boolean;
}

const ALLOCATION_COLORS = ["#3b82f6", "#a855f7", "#f59e0b", "#ec4899", "#6b7280"];

export default function BrokerPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { isAuthenticated, _hasHydrated } = useAuthStore();
  const { t } = useTranslation();
  const [showConnectModal, setShowConnectModal] = useState(false);
  const [connectingBroker, setConnectingBroker] = useState<string | null>(null);
  const connectModalRef = useModalAccessibility(showConnectModal, () => setShowConnectModal(false));

  useEffect(() => {
    if (_hasHydrated && !isAuthenticated) router.push("/login");
  }, [_hasHydrated, isAuthenticated, router]);

  // Queries
  const { data: connections, isLoading: loadingConns } = useQuery({
    queryKey: ["broker-connections"],
    queryFn: brokerApi.connections,
    enabled: isAuthenticated,
  });

  const { data: account, isLoading: loadingAccount } = useQuery({
    queryKey: ["broker-account"],
    queryFn: brokerApi.account,
    enabled: isAuthenticated,
  });

  const { data: positions, isLoading: loadingPositions } = useQuery({
    queryKey: ["broker-positions"],
    queryFn: brokerApi.positions,
    enabled: isAuthenticated,
  });

  const { data: orders } = useQuery({
    queryKey: ["broker-orders"],
    queryFn: () => brokerApi.orders(20),
    enabled: isAuthenticated,
  });

  const { data: health } = useQuery({
    queryKey: ["broker-health"],
    queryFn: brokerApi.health,
    enabled: isAuthenticated,
  });

  const { data: providerStatus } = useQuery({
    queryKey: ["broker-providers"],
    queryFn: brokerApi.providers,
    staleTime: 300_000,
  });

  // v7.0 queries
  const { data: syncedPositions, isLoading: loadingSynced } = useQuery({
    queryKey: ["broker-synced-positions"],
    queryFn: () => brokerApi.syncedPositions(),
    enabled: isAuthenticated,
  });

  // Portfolio sub-tabs state
  const [positionTab, setPositionTab] = useState<"all" | "stocks" | "options" | "crypto" | "untracked">("all");
  const [assignModalPos, setAssignModalPos] = useState<(BrokerPosition & { id?: number }) | null>(null);
  const assignModalRef = useModalAccessibility(!!assignModalPos, () => setAssignModalPos(null));
  const [selectedRebalPortfolio, setSelectedRebalPortfolio] = useState<number | null>(null);

  // Portfolios query (for assign modal)
  const { data: portfolios } = useQuery({
    queryKey: ["portfolios"],
    queryFn: portfolioApi.list,
    enabled: isAuthenticated,
  });

  // Track position mutation
  const trackMutation = useMutation({
    mutationFn: ({ positionId, portfolioId }: { positionId: number; portfolioId: number }) =>
      brokerApi.trackPosition(positionId, portfolioId),
    onSuccess: () => {
      toast.success("Position assigned to portfolio");
      queryClient.invalidateQueries({ queryKey: ["broker-synced-positions"] });
      setAssignModalPos(null);
    },
    onError: () => toast.error("Failed to assign position"),
  });

  // All synced positions
  const allSynced = (syncedPositions?.positions || []) as BrokerPosition[];

  // Allocation chart data
  const allocationMap: Record<string, number> = {};
  for (const p of allSynced) {
    const type =
      p.symbol_type === "cs" || p.symbol_type === "et" ? "Stocks & ETFs" :
      p.symbol_type === "crypto" ? "Crypto" :
      p.symbol_type === "option" ? "Options" : "Other";
    allocationMap[type] = (allocationMap[type] || 0) + (p.market_value || 0);
  }
  const allocationChart = Object.entries(allocationMap)
    .filter(([, v]) => v > 0)
    .map(([name, value]) => ({ name, value }));

  // Summary metrics (always from ALL synced positions)
  const totalPortfolioValue = allSynced.reduce((sum: number, p: BrokerPosition) => sum + (p.market_value || 0), 0);
  const totalPnl = allSynced.reduce((sum: number, p: BrokerPosition) => {
    const cost = (p.avg_cost || 0) * (p.quantity || 0);
    return sum + ((p.market_value || 0) - cost);
  }, 0);

  // Tab counts — stocks includes ETFs
  const isStock = (p: BrokerPosition) => p.symbol_type === "cs" || p.symbol_type === "et";
  const tabCounts = {
    all: allSynced.length,
    stocks: allSynced.filter(isStock).length,
    options: allSynced.filter((p: BrokerPosition) => p.symbol_type === "option").length,
    crypto: allSynced.filter((p: BrokerPosition) => p.symbol_type === "crypto").length,
    untracked: allSynced.filter((p: BrokerPosition) => !p.is_tracked).length,
  };

  // Filtered positions
  const filteredPositions = allSynced.filter((p: BrokerPosition) => {
    if (positionTab === "all") return true;
    if (positionTab === "stocks") return isStock(p);
    if (positionTab === "options") return p.symbol_type === "option";
    if (positionTab === "crypto") return p.symbol_type === "crypto";
    if (positionTab === "untracked") return !p.is_tracked;
    return true;
  });

  // Mutations
  const connectMutation = useMutation({
    mutationFn: async ({ provider, brokerage }: { provider: string; brokerage?: string }) => {
      const { token } = useAuthStore.getState();
      if (!token) {
        throw new Error("AUTH_REQUIRED");
      }
      const resp = await brokerApi.connect(provider, brokerage);
      return resp;
    },
    onSuccess: (data) => {
      if (data.redirect_url) {
        try {
          const url = new URL(data.redirect_url);
          const trusted = ["snaptrade.com"];
          if (trusted.some((d) => url.hostname.endsWith(d))) {
            window.open(data.redirect_url, "_blank");
            toast.info("Complete the connection in the new window");
          } else {
            toast.error("Untrusted broker redirect URL.");
          }
        } catch {
          toast.error("Invalid broker redirect URL.");
        }
      } else {
        toast.success(`Connected to ${data.provider === "paper" ? "Paper Trading" : data.provider}`);
      }
      queryClient.invalidateQueries({ queryKey: ["broker-connections"] });
      queryClient.invalidateQueries({ queryKey: ["broker-account"] });
      queryClient.invalidateQueries({ queryKey: ["broker-health"] });
      setShowConnectModal(false);
      setConnectingBroker(null);
    },
    onError: (err: unknown) => {
      setConnectingBroker(null);
      const axiosErr = err as { response?: { status?: number; data?: { detail?: string } }; code?: string; message?: string };
      const status = axiosErr?.response?.status;
      const detail = axiosErr?.response?.data?.detail;

      if (axiosErr?.message === "AUTH_REQUIRED" || status === 401) {
        toast.error("Session expired. Please log in again.");
        return; // The axios interceptor will handle the redirect
      } else if (detail === "SnapTrade not configured") {
        toast.error("This broker is not yet available. Try Paper Trading or connecting via SnapTrade.");
      } else if (axiosErr?.code === "ECONNABORTED" || axiosErr?.message?.includes("timeout")) {
        toast.error("Server is not responding. Please try again later.");
      } else {
        toast.error(typeof detail === "string" ? detail : "Connection failed. Please try again.");
      }
    },
    onSettled: () => {
      // Safety net: always clear connecting state when mutation finishes
      // (success, error, or cancelled)
      setConnectingBroker(null);
    },
  });

  const disconnectMutation = useMutation({
    mutationFn: (id: number) => brokerApi.disconnect(id),
    onSuccess: () => {
      toast.success("Disconnected");
      queryClient.invalidateQueries({ queryKey: ["broker-connections"] });
      queryClient.invalidateQueries({ queryKey: ["broker-health"] });
    },
  });

  const resetMutation = useMutation({
    mutationFn: brokerApi.resetPaper,
    onSuccess: (data) => {
      toast.success(`Paper account reset to ${formatCurrency(data.balance ?? 0)}`);
      queryClient.invalidateQueries({ queryKey: ["broker-account"] });
      queryClient.invalidateQueries({ queryKey: ["broker-positions"] });
      queryClient.invalidateQueries({ queryKey: ["broker-orders"] });
    },
  });

  const syncMutation = useMutation({
    mutationFn: (connectionId: number) => brokerApi.syncPositions(connectionId),
    onSuccess: (data) => {
      toast.success(`Synced ${data.positions_synced} positions (+${data.positions_added} new, -${data.positions_removed} removed)`);
      queryClient.invalidateQueries({ queryKey: ["broker-synced-positions"] });
      queryClient.invalidateQueries({ queryKey: ["broker-positions"] });
    },
    onError: () => toast.error("Sync failed"),
  });

  if (!_hasHydrated) return null;

  const statusIcon = (s: string) =>
    s === "connected" ? <CheckCircle weight="fill" className="text-green-500" size={16} /> :
    s === "error" ? <WarningCircle weight="fill" className="text-red-500" size={16} /> :
    <CircleNotch size={16} className="animate-spin text-muted-foreground" />;

  return (
    <AuthenticatedLayout titleKey="broker.title">
    <div className="min-h-screen bg-background text-foreground p-6 max-w-7xl mx-auto space-y-8">
      {/* Header */}
      <div className="mb-2">
        <Link href="/dashboard" className="text-sm text-muted-foreground hover:text-foreground transition-colors inline-flex items-center gap-1">
          ← Back to Dashboard
        </Link>
      </div>
      <PageHeader
        title={t("broker.title")}
        subtitle="Connect brokerages, manage positions, and trade — all in one place."
        actions={
          <div className="flex gap-2">
            <button
              onClick={() => setShowConnectModal(true)}
              className="btn-accent flex items-center gap-2"
            >
              <LinkSimple size={18} /> Connect Broker
            </button>
            <AIProfessorButton concept="Broker Integration" context="broker integration and paper trading" />
          </div>
        }
      />

      {/* Active Adapter Banner */}
      {health && (
        <div className="px-4 py-3 glass-card rounded-2xl flex items-center gap-3">
          <Pulse size={20} className="text-primary" />
          <span className="text-sm">
            Active adapter: <strong className="capitalize">{health.active_adapter?.replace("_", " ")}</strong>
            {health.paper_trading_available && <span className="text-muted-foreground ml-2">· Paper trading available</span>}
          </span>
        </div>
      )}

      {/* Connections */}
      <section>
        <SectionHeader title="Connections" />
        {loadingConns ? (
          <div className="flex justify-center py-8"><CircleNotch size={24} className="animate-spin" /></div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 stagger-in">
            {(connections?.connections || []).map((c: BrokerConnection) => (
              <div key={c.id} className="glass-card rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{c.brokerage_name || c.provider}</span>
                  {statusIcon(c.connection_status || c.status || "unknown")}
                </div>
                <p className="text-xs text-muted-foreground capitalize">{c.provider.replace("_", " ")} · {c.connection_status || c.status}</p>
                {c.last_sync_at && <p className="text-xs text-muted-foreground">Last sync: {new Date(c.last_sync_at).toLocaleString()}</p>}
                {c.error_message && <p className="text-xs text-red-400">{c.error_message}</p>}
                <button
                  onClick={() => disconnectMutation.mutate(c.id)}
                  className="text-xs text-red-500 hover:text-red-400 flex items-center gap-1"
                >
                  <LinkBreak size={14} /> Disconnect
                </button>
              </div>
            ))}
            {(!connections?.connections || connections.connections.length === 0) && (
              <div className="col-span-full text-center py-8 text-muted-foreground">
                No connections yet. Click &quot;Connect Broker&quot; to get started.
              </div>
            )}
          </div>
        )}
      </section>

      {/* Account Overview */}
      <section>
        <SectionHeader title="Account Overview" />
        {loadingAccount ? (
          <div className="flex justify-center py-8"><CircleNotch size={24} className="animate-spin" /></div>
        ) : account ? (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 stagger-in">
            {[
              { label: "Cash", value: formatCurrency(account.cash) },
              { label: "Portfolio Value", value: formatCurrency(account.portfolio_value) },
              { label: "Buying Power", value: formatCurrency(account.buying_power) },
              { label: "Equity", value: formatCurrency(account.equity) },
            ].map((item) => (
              <div key={item.label} className="glass-card rounded-2xl p-4">
                <p className="text-sm text-muted-foreground">{item.label}</p>
                <p className="text-xl font-bold">{item.value}</p>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-muted-foreground">Connect a broker or start paper trading to see account details.</p>
        )}
        {account?.adapter === "PaperTradingAdapter" && (
          <button
            onClick={() => resetMutation.mutate()}
            className="mt-4 text-sm text-amber-500 hover:text-amber-400 flex items-center gap-1"
          >
            <ArrowCounterClockwise size={16} /> Reset Paper Account
          </button>
        )}
      </section>

      {/* Positions */}
      <section>
        <SectionHeader title="Positions" />
        {loadingPositions ? (
          <div className="flex justify-center py-8"><CircleNotch size={24} className="animate-spin" /></div>
        ) : (positions?.positions?.length ?? 0) > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-muted-foreground border-b">
                <tr>
                  <th className="text-left py-3 px-4">Symbol</th>
                  <th className="text-right py-3 px-4">Qty</th>
                  <th className="text-right py-3 px-4">Avg Cost</th>
                  <th className="text-right py-3 px-4">Price</th>
                  <th className="text-right py-3 px-4">Market Value</th>
                  <th className="text-right py-3 px-4">P&L</th>
                  <th className="text-right py-3 px-4">P&L %</th>
                </tr>
              </thead>
              <tbody>
                {positions?.positions?.map((p) => {
                  const pos = p as unknown as LegacyPosition;
                  return (
                  <tr key={pos.symbol} className="glass-table-row">
                    <td className="py-3 px-4 font-semibold">{pos.symbol}</td>
                    <td className="text-right py-3 px-4">{pos.quantity.toFixed(2)}</td>
                    <td className="text-right py-3 px-4">{formatCurrency(pos.avg_entry_price)}</td>
                    <td className="text-right py-3 px-4">{formatCurrency(pos.current_price)}</td>
                    <td className="text-right py-3 px-4">{formatCurrency(pos.market_value)}</td>
                    <td className={cn("text-right py-3 px-4 font-medium", pos.unrealized_pnl >= 0 ? "text-green-500" : "text-red-500")}>
                      {pos.unrealized_pnl >= 0 ? "+" : ""}{formatCurrency(pos.unrealized_pnl)}
                    </td>
                    <td className={cn("text-right py-3 px-4", pos.unrealized_pnl_pct >= 0 ? "text-green-500" : "text-red-500")}>
                      {pos.unrealized_pnl_pct >= 0 ? "+" : ""}{pos.unrealized_pnl_pct.toFixed(2)}%
                    </td>
                  </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-muted-foreground">
            <p>No positions yet.</p>
            <p className="text-sm mt-1">Positions will appear here once your broker account syncs.</p>
          </div>
        )}
      </section>

      {/* Recent Orders */}
      <section>
        <SectionHeader
          title="Synced Portfolio Positions"
          action={
            <div className="flex gap-2">
              {(connections?.connections || []).map((c: BrokerConnection) => (
                c.is_active && (
                  <button
                    key={`sync-${c.id}`}
                    onClick={() => syncMutation.mutate(c.id)}
                    disabled={syncMutation.isPending}
                    className="text-xs px-3 py-1.5 bg-primary/10 text-primary rounded-lg hover:bg-primary/20 flex items-center gap-1"
                  >
                    <ArrowsClockwise size={14} className={syncMutation.isPending ? "animate-spin" : ""} />
                    Sync {c.brokerage_name || c.provider}
                  </button>
                )
              ))}
            </div>
          }
        />

        {/* Summary cards — always show ALL synced positions totals */}
        {allSynced.length > 0 && (
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6 stagger-in">
            <div className="glass-card rounded-2xl p-4">
              <p className="text-sm text-muted-foreground">Total Value</p>
              <p className="text-xl font-bold">{formatCurrency(totalPortfolioValue)}</p>
            </div>
            <div className="glass-card rounded-2xl p-4">
              <p className="text-sm text-muted-foreground">Total P&L</p>
              <p className={cn("text-xl font-bold", totalPnl >= 0 ? "text-green-500" : "text-red-500")}>
                {totalPnl >= 0 ? "+" : ""}{formatCurrency(totalPnl)}
              </p>
            </div>
            <div className="glass-card rounded-2xl p-4">
              <p className="text-sm text-muted-foreground">Cash Available</p>
              <p className="text-xl font-bold">{formatCurrency(account?.cash || 0)}</p>
            </div>
            <div className="glass-card rounded-2xl p-4">
              <p className="text-sm text-muted-foreground">Buying Power</p>
              <p className="text-xl font-bold">{formatCurrency(account?.buying_power || 0)}</p>
            </div>
            <div className="glass-card rounded-2xl p-4">
              <p className="text-sm text-muted-foreground">Positions</p>
              <p className="text-xl font-bold">{allSynced.length}</p>
            </div>
          </div>
        )}

        {/* Allocation donut chart */}
        {allocationChart.length > 0 && (
          <div className="glass-card rounded-2xl p-4 mb-6">
            <p className="text-sm font-medium mb-3">Allocation by Asset Class</p>
            <LazyAllocationDonut
              data={allocationChart}
              totalValue={totalPortfolioValue}
              formatCurrency={formatCurrency}
              colors={ALLOCATION_COLORS}
            />
          </div>
        )}

        {/* Sub-tabs */}
        <div className="flex flex-wrap gap-2 mb-4">
          {([
            { key: "all" as const, label: "All", count: tabCounts.all, color: "bg-primary text-primary-foreground" },
            { key: "stocks" as const, label: "Stocks & ETFs", count: tabCounts.stocks, color: "bg-blue-500 text-primary-foreground" },
            { key: "options" as const, label: "Options", count: tabCounts.options, color: "bg-pink-500 text-primary-foreground" },
            { key: "crypto" as const, label: "Crypto", count: tabCounts.crypto, color: "bg-amber-500 text-primary-foreground" },
            { key: "untracked" as const, label: "Untracked", count: tabCounts.untracked, color: "bg-muted-foreground text-background" },
          ]).map((tab) => (
            <button
              key={tab.key}
              className={cn(
                "px-4 py-2 rounded-lg text-sm font-medium transition-colors",
                positionTab === tab.key ? tab.color : "bg-muted text-muted-foreground hover:bg-muted/80"
              )}
              onClick={() => setPositionTab(tab.key)}
            >
              {tab.label} ({tab.count})
            </button>
          ))}
        </div>

        {/* Filtered positions table */}
        {loadingSynced ? (
          <div className="flex justify-center py-8"><CircleNotch size={24} className="animate-spin" /></div>
        ) : filteredPositions.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-muted-foreground border-b">
                <tr>
                  <th className="text-left py-3 px-3">Symbol</th>
                  <th className="text-left py-3 px-3">Type</th>
                  <th className="text-right py-3 px-3">Qty</th>
                  <th className="text-right py-3 px-3">Avg Cost</th>
                  <th className="text-right py-3 px-3">Price</th>
                  <th className="text-right py-3 px-3">Mkt Value</th>
                  <th className="text-right py-3 px-3">P&L</th>
                  <th className="text-right py-3 px-3">P&L %</th>
                  {positionTab === "options" && <th className="text-left py-3 px-3">Put/Call</th>}
                  {positionTab === "options" && <th className="text-right py-3 px-3">Strike</th>}
                  {positionTab === "options" && <th className="text-right py-3 px-3">Expiry</th>}
                  {positionTab === "untracked" && <th className="text-center py-3 px-3">Action</th>}
                </tr>
              </thead>
              <tbody>
                {filteredPositions.map((p: BrokerPosition & { id?: number; current_price?: number; option_type?: string; strike_price?: number; expiry_date?: string }) => {
                  const cost = (p.avg_cost || 0) * (p.quantity || 0);
                  const pnl = (p.market_value || 0) - cost;
                  const pnlPct = cost > 0 ? (pnl / cost) * 100 : 0;
                  return (
                    <tr key={p.id} className="glass-table-row">
                      <td className="py-3 px-3 font-semibold">{p.symbol}</td>
                      <td className="py-3 px-3">
                        <span className={cn(
                          "px-2 py-0.5 rounded-full text-xs font-medium",
                          p.symbol_type === "cs" ? "glass-badge-green" :
                          p.symbol_type === "et" ? "glass-badge-purple" :
                          p.symbol_type === "crypto" ? "glass-badge-amber" :
                          p.symbol_type === "option" ? "glass-badge-red" :
                          "glass-badge-muted"
                        )}>
                          {p.symbol_type === "cs" ? "Stock" : p.symbol_type === "et" ? "ETF" : p.symbol_type === "crypto" ? "Crypto" : p.symbol_type === "option" ? "Option" : p.symbol_type || "Other"}
                        </span>
                      </td>
                      <td className="text-right py-3 px-3">{p.quantity?.toFixed(p.symbol_type === "crypto" ? 6 : 2)}</td>
                      <td className="text-right py-3 px-3">{p.avg_cost ? formatCurrency(p.avg_cost) : "—"}</td>
                      <td className="text-right py-3 px-3">{p.current_price ? formatCurrency(p.current_price) : "—"}</td>
                      <td className="text-right py-3 px-3">{p.market_value ? formatCurrency(p.market_value) : "—"}</td>
                      <td className={cn("text-right py-3 px-3 font-medium", pnl >= 0 ? "text-green-500" : "text-red-500")}>
                        {pnl >= 0 ? "+" : ""}{formatCurrency(pnl)}
                      </td>
                      <td className={cn("text-right py-3 px-3", pnl >= 0 ? "text-green-500" : "text-red-500")}>
                        {cost > 0 ? `${pnl >= 0 ? "+" : ""}${pnlPct.toFixed(2)}%` : "—"}
                      </td>
                      {positionTab === "options" && <td className="text-left py-3 px-3 capitalize">{p.option_type || "—"}</td>}
                      {positionTab === "options" && <td className="text-right py-3 px-3">{p.strike_price ? formatCurrency(p.strike_price) : "—"}</td>}
                      {positionTab === "options" && <td className="text-right py-3 px-3">{p.expiry_date || "—"}</td>}
                      {positionTab === "untracked" && (
                        <td className="text-center py-3 px-3">
                          <button
                            onClick={() => setAssignModalPos(p)}
                            className="text-xs px-3 py-1 bg-primary/10 text-primary rounded-lg hover:bg-primary/20 transition-colors"
                          >
                            Assign
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="text-xs text-muted-foreground mt-3">
              Showing {filteredPositions.length} of {allSynced.length} synced position{allSynced.length !== 1 ? "s" : ""}
            </p>
          </div>
        ) : (
          <div className="text-center py-8 text-muted-foreground">
            <p>No positions in this category.</p>
            <p className="text-sm mt-1">Try selecting a different tab or sync your broker.</p>
          </div>
        )}
      </section>

      {/* Rebalancing Preferences */}
      {(portfolios?.portfolios?.length ?? 0) > 0 && (
        <section>
          <SectionHeader title="Rebalancing Preferences" />
          {!selectedRebalPortfolio ? (
            <div className="glass-card rounded-2xl p-6">
              <label className="text-sm font-medium mb-2 block">Select a Portfolio to Configure</label>
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3 stagger-in">
                {portfolios?.portfolios?.map((p: BrokerPortfolio) => (
                  <button
                    key={p.id}
                    onClick={() => setSelectedRebalPortfolio(p.id)}
                    className="p-4 glass-card rounded-2xl hover:border-primary hover:bg-primary/5 text-left transition-all"
                  >
                    <p className="font-medium text-sm">{p.name}</p>
                    {p.current_value != null && (
                      <p className="text-xs text-muted-foreground mt-1">{formatCurrency(p.current_value)}</p>
                    )}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              <button
                onClick={() => setSelectedRebalPortfolio(null)}
                className="text-sm text-muted-foreground hover:text-foreground transition-colors flex items-center gap-1"
              >
                ← Back to portfolio list
              </button>
              <RebalanceSettings
                portfolioId={selectedRebalPortfolio}
                portfolioName={
                  portfolios?.portfolios?.find((p: BrokerPortfolio) => p.id === selectedRebalPortfolio)?.name || "Portfolio"
                }
              />
              <RebalanceDashboard
                portfolioId={selectedRebalPortfolio}
                portfolioName={
                  portfolios?.portfolios?.find((p: BrokerPortfolio) => p.id === selectedRebalPortfolio)?.name || "Portfolio"
                }
              />
            </div>
          )}
        </section>
      )}

      {/* Recent Orders */}
      <section>
        <SectionHeader title="Recent Orders" />
        {(orders?.orders?.length ?? 0) > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-muted-foreground border-b">
                <tr>
                  <th className="text-left py-3 px-4">Symbol</th>
                  <th className="text-left py-3 px-4">Side</th>
                  <th className="text-left py-3 px-4">Type</th>
                  <th className="text-right py-3 px-4">Qty</th>
                  <th className="text-right py-3 px-4">Filled</th>
                  <th className="text-right py-3 px-4">Price</th>
                  <th className="text-left py-3 px-4">Status</th>
                  <th className="text-left py-3 px-4">Date</th>
                </tr>
              </thead>
              <tbody>
                {orders?.orders?.map((o) => {
                  const order = o as unknown as BrokerOrder;
                  return (
                  <tr key={order.order_id} className="glass-table-row">
                    <td className="py-3 px-4 font-semibold">{order.symbol}</td>
                    <td className={cn("py-3 px-4 capitalize", order.side === "buy" ? "text-green-500" : "text-red-500")}>{order.side}</td>
                    <td className="py-3 px-4 capitalize">{order.order_type}</td>
                    <td className="text-right py-3 px-4">{order.qty}</td>
                    <td className="text-right py-3 px-4">{order.filled_qty}</td>
                    <td className="text-right py-3 px-4">{order.filled_price ? formatCurrency(order.filled_price) : "—"}</td>
                    <td className="py-3 px-4">
                      <span className={cn(
                        "px-2 py-0.5 rounded-full text-xs font-medium",
                        order.status === "filled" ? "glass-badge-green" :
                        order.status === "pending" ? "glass-badge-amber" :
                        "glass-badge-muted"
                      )}>{order.status}</span>
                    </td>
                    <td className="py-3 px-4 text-muted-foreground text-xs">{order.submitted_at ? new Date(order.submitted_at).toLocaleString() : "—"}</td>
                  </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-muted-foreground">
            <p>No orders yet.</p>
            <p className="text-sm mt-1">Orders placed through your connected broker will appear here.</p>
          </div>
        )}
      </section>

      {/* Connect Modal */}
      {showConnectModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => setShowConnectModal(false)}>
          <div ref={connectModalRef} role="dialog" aria-modal="true" aria-labelledby="connect-modal-title" className="glass-card rounded-2xl p-6 max-w-lg w-full space-y-5" onClick={(e) => e.stopPropagation()}>
            <h3 id="connect-modal-title" className="text-lg font-semibold">Connect a Broker</h3>
            <p className="text-sm text-muted-foreground">
              Link your real brokerage account through SnapTrade&apos;s secure portal, or practice with virtual money.
            </p>

            {/* SnapTrade — real brokerage */}
            <button
              onClick={() => {
                const snapConfigured = !providerStatus || providerStatus.providers?.snaptrade?.available !== false;
                if (!snapConfigured) {
                  toast.error("SnapTrade is not configured. Contact support.");
                  return;
                }
                setConnectingBroker("snaptrade");
                connectMutation.mutate({ provider: "snaptrade" });
              }}
              disabled={connectMutation.isPending}
              className="w-full p-4 glass-card rounded-2xl border-primary/30 hover:bg-primary/10 transition text-left space-y-2"
            >
              <div className="flex items-center gap-3">
                <span className="text-3xl">🔗</span>
                <div className="flex-1">
                  <div className="flex items-center gap-2">
                    <p className="font-semibold text-base">Connect Real Brokerage</p>
                    {connectingBroker === "snaptrade" && <CircleNotch size={18} className="animate-spin text-primary shrink-0" />}
                  </div>
                  <p className="text-sm text-muted-foreground">
                    Fidelity, Interactive Brokers, Schwab, E*TRADE, Questrade, Webull &amp; 50+ more
                  </p>
                </div>
              </div>
              <p className="text-xs text-muted-foreground pl-11">
                Powered by <strong>SnapTrade</strong> — you&apos;ll be redirected to securely authorize your brokerage. Your credentials are never stored on our servers.
              </p>
            </button>

            {/* Paper Trading */}
            <button
              onClick={() => {
                setConnectingBroker("paper");
                connectMutation.mutate({ provider: "paper" });
              }}
              disabled={connectMutation.isPending}
              className="w-full p-4 glass-card rounded-2xl hover:bg-muted/50 transition text-left"
            >
              <div className="flex items-center gap-3">
                <span className="text-3xl">📝</span>
                <div className="flex-1">
                  <p className="font-semibold">Paper Trading</p>
                  <p className="text-sm text-muted-foreground">Practice with $100k virtual cash — no real money involved</p>
                </div>
                {connectingBroker === "paper" && <CircleNotch size={18} className="animate-spin text-primary shrink-0" />}
              </div>
            </button>

            <button onClick={() => setShowConnectModal(false)} className="w-full text-sm text-muted-foreground hover:text-foreground py-2">
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Assign Position Modal */}
      {assignModalPos && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => setAssignModalPos(null)}>
          <div ref={assignModalRef} role="dialog" aria-modal="true" aria-labelledby="assign-modal-title" className="glass-card rounded-2xl p-6 max-w-md w-full space-y-4" onClick={(e) => e.stopPropagation()}>
            <h3 id="assign-modal-title" className="text-lg font-semibold">Assign Position</h3>
            <p className="text-sm text-muted-foreground">
              Assign <strong>{assignModalPos.symbol}</strong> ({assignModalPos.quantity?.toFixed(2)} shares) to a portfolio:
            </p>
            <div className="space-y-2 max-h-60 overflow-y-auto">
              {(portfolios?.portfolios || []).length > 0 ? (
                (portfolios?.portfolios || []).map((port: BrokerPortfolio) => (
                  <button
                    key={port.id}
                    onClick={() => trackMutation.mutate({ positionId: assignModalPos.id ?? 0, portfolioId: port.id })}
                    disabled={trackMutation.isPending}
                    className="w-full flex items-center justify-between p-3 glass-card rounded-2xl hover:bg-muted/50 transition text-left"
                  >
                    <div>
                      <p className="font-medium">{port.name}</p>
                      {port.strategy_name && <p className="text-xs text-muted-foreground">{port.strategy_name}</p>}
                    </div>
                    <ChartLine size={18} className="text-muted-foreground" />
                  </button>
                ))
              ) : (
                <p className="text-sm text-muted-foreground text-center py-4">No portfolios found. Create a portfolio first.</p>
              )}
            </div>
            <button onClick={() => setAssignModalPos(null)} className="w-full text-sm text-muted-foreground hover:text-foreground py-2">
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
    </AuthenticatedLayout>
  );
}
