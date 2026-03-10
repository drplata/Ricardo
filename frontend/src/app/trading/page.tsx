"use client";

import { useEffect, useState, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowsDownUp,
  TrendUp,
  TrendDown,
  MagnifyingGlass,
  CircleNotch,
  ShoppingCart,
  CurrencyDollar,
  ChartBar,
  WarningCircle,
  CheckCircle,
  Clock,
  XCircle,
  Pulse,
  ArrowsClockwise,
  ClockCounterClockwise,
  ToggleLeft,
  ToggleRight,
  Lightning,
  ShieldCheck,
  Warning,
  Wallet,
} from "@phosphor-icons/react";
import { portfolioApi, marketApi, tradingApi, brokerApi, useAuthStore } from "@/lib/api";
import { formatCurrency, formatPercent, cn } from "@/lib/utils";
import { toast } from "sonner";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { ConfirmDialog } from "@/components/LazyConfirmDialog";
import { JurisdictionDisclaimer, PaperTradingBanner } from "@/components/JurisdictionDisclaimer";
import { AuthGuard } from "@/components/AuthGuard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { TickerSearch } from "@/components/TickerSearch";
import { useTranslation } from "@/lib/i18n";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader, SectionHeader } from "@/components/ui/GlassCard";

type OrderType = "buy" | "sell";
type OrderKind = "market" | "limit" | "stop" | "stop_limit";
type AssetClass = "equity" | "option" | "crypto";
type OptionAction = "buy_to_open" | "buy_to_close" | "sell_to_open" | "sell_to_close";

interface OrderHistoryItem {
  id: string;
  symbol: string;
  side: "buy" | "sell";
  quantity: number;
  price: number;
  status: "filled" | "pending" | "cancelled" | "rejected";
  timestamp: string;
  orderType: "market" | "limit";
  is_paper: boolean;
}

interface RawOrder {
  id?: string;
  order_id?: string;
  symbol: string;
  side: "buy" | "sell";
  quantity?: number;
  qty?: number;
  filled_avg_price?: number;
  limit_price?: number;
  price?: number;
  status: string;
  submitted_at?: string;
  created_at?: string;
  timestamp?: string;
  order_type?: string;
  type?: string;
  is_paper?: boolean;
}

interface TradeFormData {
  symbol: string;
  side: OrderType | OptionAction;
  order_type: OrderKind;
  quantity: number;
  limit_price?: number;
  stop_price?: number;
  asset_class: AssetClass;
  option_type?: "call" | "put";
  strike_price?: number;
  expiry_date?: string;
  time_in_force: string;
  fractional: boolean;
  mode: "paper" | "live";
  portfolio_id?: string;
}

interface TradingPortfolio {
  id: string | number;
  name: string;
  current_value?: number;
  capital?: number;
}

interface ApiError {
  response?: { data?: { detail?: string | Record<string, unknown> } };
  message?: string;
}

interface ImpactData {
  trade_id?: string;
  symbol?: string;
  qty?: number;
  estimated_price?: number;
  estimated_total?: number;
  estimated_commission?: number;
  buying_power_before?: number;
  buying_power_after?: number;
  warnings?: string[];
  disclaimer?: string;
}

// Wrapper component to handle Suspense for useSearchParams
export default function TradingPage() {
  return (
    <AuthGuard>
      <Suspense fallback={
        <div className="min-h-screen bg-background flex items-center justify-center">
          <CircleNotch size={32} weight="bold" className="animate-spin text-muted-foreground" />
        </div>
      }>
        <TradingPageContent />
      </Suspense>
    </AuthGuard>
  );
}

function TradingPageContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const { t } = useTranslation();
  const { isAuthenticated, token } = useAuthStore();

  const [selectedPortfolio, setSelectedPortfolio] = useState<string>("");
  const [symbol, setSymbol] = useState(searchParams.get("symbol") || "");
  const [orderType, setOrderType] = useState<OrderType>("buy");
  const [orderKind, setOrderKind] = useState<OrderKind>("market");
  const [quantity, setQuantity] = useState("");
  const [limitPrice, setLimitPrice] = useState("");
  const [stopPrice, setStopPrice] = useState("");
  const [tradingMode, setTradingMode] = useState<"paper" | "live">("paper");
  const [showOrderHistory, setShowOrderHistory] = useState(false);
  const [showOrderConfirm, setShowOrderConfirm] = useState(false);
  const [impactData, setImpactData] = useState<ImpactData | null>(null);
  const [loadingImpact, setLoadingImpact] = useState(false);
  // D2/D3: Asset class, options, crypto
  const [assetClass, setAssetClass] = useState<AssetClass>("equity");
  const [optionAction, setOptionAction] = useState<OptionAction>("buy_to_open");
  const [optionType, setOptionType] = useState<"call" | "put">("call");
  const [strikePrice, setStrikePrice] = useState("");
  const [expiryDate, setExpiryDate] = useState("");
  const [timeInForce, setTimeInForce] = useState<string>("day");
  const [fractional, setFractional] = useState(false);

  // ── Strategy Execution Mode ────────────────────────────────────────────
  // When navigating from Strategy Explorer with ?strategy=...&principal=...&positions=AAPL:40,MSFT:35
  const strategyName = searchParams.get("strategy") || "";
  const strategyPrincipal = parseFloat(searchParams.get("principal") || "0");
  const strategyPositionsRaw = searchParams.get("positions") || "";

  interface StrategyPosition {
    ticker: string;
    allocation: number; // percentage
    dollarAmount: number;
    price: number | null;
    shares: number | null;
    status: "pending" | "executing" | "filled" | "error";
    error?: string;
  }

  const [strategyPositions, setStrategyPositions] = useState<StrategyPosition[]>([]);
  const [strategyQuotesLoaded, setStrategyQuotesLoaded] = useState(false);
  const [executingAll, setExecutingAll] = useState(false);

  const isStrategyMode = strategyName.length > 0 && strategyPositionsRaw.length > 0;

  // Parse positions from URL and fetch quotes
  useEffect(() => {
    if (!isStrategyMode || strategyQuotesLoaded) return;

    const entries = strategyPositionsRaw.split(",").filter(Boolean);
    const positions: StrategyPosition[] = entries.map((entry) => {
      const [ticker, pctStr] = entry.split(":") as [string, string];
      const allocation = parseFloat(pctStr) || 0;
      return {
        ticker: ticker.toUpperCase(),
        allocation,
        dollarAmount: (allocation / 100) * strategyPrincipal,
        price: null,
        shares: null,
        status: "pending" as const,
      };
    });

    setStrategyPositions(positions);

    // Fetch all quotes in parallel
    Promise.allSettled(
      positions.map((p) => marketApi.quote(p.ticker))
    ).then((results) => {
      setStrategyPositions((prev) =>
        prev.map((pos, i) => {
          const result = results[i]!;
          if (result.status === "fulfilled" && result.value?.price) {
            const price = result.value.price;
            const rawShares = pos.dollarAmount / price;
            const shares = Math.floor(rawShares); // whole shares
            return { ...pos, price, shares: Math.max(shares, 0) };
          }
          return { ...pos, price: null, shares: null, status: "error", error: "Quote unavailable" };
        })
      );
      setStrategyQuotesLoaded(true);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isStrategyMode, strategyPositionsRaw, strategyPrincipal]);

  // Initialize symbol from URL parameter
  useEffect(() => {
    const urlSymbol = searchParams.get("symbol");
    if (urlSymbol) {
      setSymbol(urlSymbol.toUpperCase());
    }
  }, [searchParams]);

  const { data: portfoliosData, isLoading: loadingPortfolios } = useQuery({
    queryKey: ["portfolios"],
    queryFn: portfolioApi.list,
    enabled: isAuthenticated,
  });

  // Auto-select portfolio from URL param (e.g., from "Execute Trades" button on Portfolios page)
  useEffect(() => {
    const urlPortfolioId = searchParams.get("portfolio_id");
    const loadedPortfolios = portfoliosData?.portfolios || [];
    if (urlPortfolioId && loadedPortfolios.length > 0 && !selectedPortfolio) {
      const match = loadedPortfolios.find(
        (p: TradingPortfolio) => String(p.id) === urlPortfolioId
      );
      if (match) {
        setSelectedPortfolio(urlPortfolioId);
      }
    }
  }, [searchParams, portfoliosData, selectedPortfolio]);

  // Broker connection status — uses broker health to determine live availability
  const { data: brokerHealth } = useQuery({
    queryKey: ["broker-health"],
    queryFn: brokerApi.health,
    enabled: isAuthenticated,
    staleTime: 60000,
  });

  const liveAvailable = !!(brokerHealth?.live_trading_enabled && brokerHealth?.has_live_connection);

  const { data: brokerStatus } = useQuery({
    queryKey: ["broker-status", tradingMode],
    queryFn: async () => {
      if (tradingMode === "paper") {
        return {
          connected: true,
          mode: "paper" as const,
          account: null,
          lastSync: new Date().toISOString(),
        };
      }
      try {
        const data = await brokerApi.account();
        return {
          connected: true,
          mode: "live" as const,
          account: data,
          lastSync: new Date().toISOString(),
        };
      } catch {
        return {
          connected: false,
          mode: "live" as const,
          account: null,
          lastSync: null,
        };
      }
    },
    enabled: isAuthenticated,
    staleTime: 60000,
  });

  // Order history
  const { data: orderHistoryData, isLoading: loadingOrders, refetch: refetchOrders } = useQuery({
    queryKey: ["order-history"],
    queryFn: async () => {
      const data = await tradingApi.listOrders({ page_size: 20 });
      // Normalize backend order shape → OrderHistoryItem
      const orders: OrderHistoryItem[] = (data.orders ?? data ?? []).map((o) => ({
        id: o.id,
        symbol: o.symbol,
        side: o.side as "buy" | "sell",
        quantity: Number(o.quantity ?? 0),
        price: Number(o.filled_price ?? o.limit_price ?? 0),
        status: (o.status === "new" ? "pending" : o.status) as OrderHistoryItem["status"],
        timestamp: o.created_at ?? "",
        orderType: (o.order_type ?? "market") as OrderHistoryItem["orderType"],
        is_paper: o.is_paper ?? true,
      }));
      return { orders };
    },
    enabled: isAuthenticated && showOrderHistory,
  });

  // Paper trading positions (broker-level, may include unlinked shares)
  const { data: paperPositionsData } = useQuery({
    queryKey: ["paper-positions"],
    queryFn: () => tradingApi.paperPositions(),
    enabled: isAuthenticated,
    staleTime: 30000,
  });

  const { data: quoteData, isLoading: loadingQuote } = useQuery({
    queryKey: ["quote", symbol],
    queryFn: () => marketApi.quote(symbol.toUpperCase()),
    enabled: isAuthenticated && symbol.length >= 1,
    retry: false,
  });

  const tradeMutation = useMutation({
    mutationFn: async (data: TradeFormData) => {
      // B1: Use checked order flow — execute via impact trade_id
      if (impactData?.trade_id) {
        return brokerApi.executeChecked({
          trade_id: impactData.trade_id,
          symbol: data.symbol,
          side: data.side,
          quantity: data.quantity,
          estimated_total: impactData.estimated_total,
          portfolio_id: selectedPortfolio ? parseInt(selectedPortfolio) : undefined,
          order_type: data.order_type,
          limit_price: data.limit_price,
          stop_price: data.stop_price,
          asset_class: data.asset_class,
          option_type: data.option_type,
          strike_price: data.strike_price,
          expiry_date: data.expiry_date,
          time_in_force: data.time_in_force,
          fractional: data.fractional,
          mode: data.mode,
        });
      }
      // Fallback: direct order via trading API
      return tradingApi.createOrder({
        ...data,
        portfolio_id: selectedPortfolio || undefined,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["portfolios"] });
      queryClient.invalidateQueries({ queryKey: ["portfolio", selectedPortfolio] });
      queryClient.invalidateQueries({ queryKey: ["order-history"] });
      toast.success(`${orderType === "buy" ? "Buy" : "Sell"} order placed successfully!`);
      setShowOrderHistory(true); // Auto-expand order history so user sees their trade
      // Reset form
      setSymbol("");
      setQuantity("");
      setLimitPrice("");
      setImpactData(null);
    },
    onError: (error: unknown) => {
      const apiError = error as ApiError;
      const message = apiError?.response?.data?.detail ?? "Failed to place order. Please try again.";
      toast.error(typeof message === "string" ? message : "Failed to place order.");
    },
  });

  // ── Strategy Execution Handlers ──────────────────────────────────────────
  const executeStrategyOrder = async (ticker: string, side: "buy" | "sell") => {
    if (!selectedPortfolio) {
      toast.error("Please select a portfolio before executing orders");
      return;
    }
    const pos = strategyPositions.find((p) => p.ticker === ticker);
    if (!pos || !pos.shares || pos.shares <= 0) {
      toast.error(`Cannot execute: no shares calculated for ${ticker}`);
      return;
    }
    setStrategyPositions((prev) =>
      prev.map((p) => (p.ticker === ticker ? { ...p, status: "executing" as const } : p))
    );
    try {
      await tradingApi.createOrder({
        symbol: ticker,
        side,
        order_type: "market",
        quantity: pos.shares,
        portfolio_id: selectedPortfolio || undefined,
      });
      setStrategyPositions((prev) =>
        prev.map((p) => (p.ticker === ticker ? { ...p, status: "filled" as const } : p))
      );
      toast.success(`${side === "buy" ? "Bought" : "Sold"} ${pos.shares} shares of ${ticker}`);
      queryClient.invalidateQueries({ queryKey: ["portfolios"] });
      queryClient.invalidateQueries({ queryKey: ["order-history"] });
      setShowOrderHistory(true); // Auto-expand order history
    } catch (err: unknown) {
      const apiErr = err as ApiError;
      const msg = apiErr?.response?.data?.detail || `Failed to ${side} ${ticker}`;
      setStrategyPositions((prev) =>
        prev.map((p) => (p.ticker === ticker ? { ...p, status: "error" as const, error: typeof msg === "string" ? msg : "Order failed" } : p))
      );
      toast.error(typeof msg === "string" ? msg : `Failed to ${side} ${ticker}`);
    }
  };

  const executeAllStrategyOrders = async (side: "buy" | "sell") => {
    if (!selectedPortfolio) {
      toast.error("Please select a portfolio before executing orders");
      return;
    }
    const executable = strategyPositions.filter(
      (p) => p.shares && p.shares > 0 && p.status !== "filled"
    );
    if (executable.length === 0) {
      toast.error("No executable positions");
      return;
    }
    setExecutingAll(true);
    for (const pos of executable) {
      await executeStrategyOrder(pos.ticker, side);
    }
    setExecutingAll(false);
    toast.success(`All ${side} orders completed`);
  };

  const strategyTotalEstimated = strategyPositions.reduce(
    (sum, p) => sum + (p.price && p.shares ? p.price * p.shares : 0),
    0
  );

  if (!isAuthenticated) {
    return null;
  }

  const portfolios = portfoliosData?.portfolios || [];
  const quote = quoteData;
  const estimatedValue = quote && quantity ? parseFloat(quantity) * (quote.price ?? 0) : 0;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!selectedPortfolio) {
      toast.error("Please select a portfolio");
      return;
    }

    if (!symbol.trim()) {
      toast.error("Please enter a symbol");
      return;
    }

    if (!quantity || parseFloat(quantity) <= 0) {
      toast.error("Please enter a valid quantity");
      return;
    }

    if ((orderKind === "limit" || orderKind === "stop_limit") && (!limitPrice || parseFloat(limitPrice) <= 0)) {
      toast.error("Please enter a valid limit price");
      return;
    }

    if ((orderKind === "stop" || orderKind === "stop_limit") && (!stopPrice || parseFloat(stopPrice) <= 0)) {
      toast.error("Please enter a valid stop price");
      return;
    }

    if (assetClass === "option") {
      if (!strikePrice || parseFloat(strikePrice) <= 0) {
        toast.error("Please enter a valid strike price");
        return;
      }
      if (!expiryDate) {
        toast.error("Please select an expiry date");
        return;
      }
    }

    // Determine effective side for options
    const effectiveSide = assetClass === "option" ? optionAction : orderType;

    // B1: Fetch order impact before showing confirmation
    setLoadingImpact(true);
    try {
      const impact = await brokerApi.orderImpact({
        symbol: symbol.toUpperCase(),
        side: effectiveSide,
        quantity: parseFloat(quantity),
        order_type: orderKind,
        limit_price: (orderKind === "limit" || orderKind === "stop_limit") ? parseFloat(limitPrice) : undefined,
        stop_price: (orderKind === "stop" || orderKind === "stop_limit") ? parseFloat(stopPrice!) : undefined,
        asset_class: assetClass,
        option_type: assetClass === "option" ? optionType : undefined,
        strike_price: assetClass === "option" ? parseFloat(strikePrice) : undefined,
        expiry_date: assetClass === "option" ? expiryDate : undefined,
        time_in_force: timeInForce,
        fractional: fractional,
        mode: tradingMode,
      });
      setImpactData(impact);
      setShowOrderConfirm(true);
    } catch (err: unknown) {
      // If impact endpoint fails, still allow trading with basic confirmation
      setImpactData(null);
      setShowOrderConfirm(true);
    } finally {
      setLoadingImpact(false);
    }
  };

  const executeOrder = () => {
    const effectiveSide = assetClass === "option" ? optionAction : orderType;
    tradeMutation.mutate({
      symbol: symbol.toUpperCase(),
      side: effectiveSide,
      order_type: orderKind,
      quantity: parseFloat(quantity),
      limit_price: (orderKind === "limit" || orderKind === "stop_limit") ? parseFloat(limitPrice) : undefined,
      stop_price: (orderKind === "stop" || orderKind === "stop_limit") ? parseFloat(stopPrice!) : undefined,
      asset_class: assetClass,
      option_type: assetClass === "option" ? optionType : undefined,
      strike_price: assetClass === "option" ? parseFloat(strikePrice) : undefined,
      expiry_date: assetClass === "option" ? expiryDate : undefined,
      time_in_force: timeInForce,
      fractional: fractional,
      mode: tradingMode,
    });
    setShowOrderConfirm(false);
    setImpactData(null);
  };

  return (
    <AuthenticatedLayout titleKey="trading.title">
    <div className="min-h-screen bg-background p-6">
      <div className="max-w-6xl mx-auto">
        {/* Jurisdiction banners */}
        <PaperTradingBanner className="mb-4" />
        <JurisdictionDisclaimer type="general_risk" variant="warning" className="mb-4" />

        {/* Header */}
        <PageHeader
          title={t("trading.title")}
          subtitle="Buy and sell securities"
          actions={
            <div className="flex items-center gap-3">
              <Link href="/dashboard" className="btn-outline p-2" aria-label="Back to dashboard">
                <ArrowLeft size={20} />
              </Link>
            </div>
          }
        />

        {/* Trading Mode Toggle & Broker Status */}
        <div className="flex items-center gap-4 mb-6">
            {/* Trading Mode Toggle */}
            <div className="flex items-center gap-2 glass-card rounded-xl p-1">
              <button
                onClick={() => setTradingMode("paper")}
                className={cn(
                  "px-3 py-1.5 rounded-md text-sm font-medium transition-colors flex items-center gap-1.5",
                  tradingMode === "paper"
                    ? "bg-card/80 backdrop-blur-sm text-primary shadow-card"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <ShieldCheck size={16} />
                Paper
              </button>
              <button
                onClick={() => {
                  if (liveAvailable) {
                    setTradingMode("live");
                    toast.success("Switched to live trading mode");
                  } else if (brokerHealth?.has_live_connection && !brokerHealth?.live_trading_enabled) {
                    toast.error("Live trading is currently disabled by the platform administrator");
                  } else {
                    toast.info("Connect a broker on the Broker page first to enable live trading");
                  }
                }}
                className={cn(
                  "px-3 py-1.5 rounded-md text-sm font-medium transition-colors flex items-center gap-1.5",
                  tradingMode === "live"
                    ? "bg-card/80 backdrop-blur-sm text-success shadow-card"
                    : liveAvailable
                      ? "text-muted-foreground hover:text-foreground"
                      : "text-muted-foreground/50 cursor-not-allowed"
                )}
              >
                <Lightning size={16} />
                Live
              </button>
            </div>

            {/* Broker Status */}
            {brokerStatus && (
              <div className={cn(
                "flex items-center gap-2 px-3 py-2 rounded-lg text-sm",
                tradingMode === "paper"
                  ? "bg-blue-50 dark:bg-blue-500/10 text-primary border border-blue-200 dark:border-blue-500/30"
                  : brokerStatus.connected
                    ? "bg-green-50 dark:bg-green-500/10 text-green-700 dark:text-green-300 border border-green-200 dark:border-green-500/30"
                    : "bg-red-50 dark:bg-red-500/10 text-red-700 dark:text-red-300 border border-red-200 dark:border-red-500/30"
              )}>
                {tradingMode === "paper" ? (
                  <>
                    <ShieldCheck size={16} />
                    <span className="font-medium">Paper Trading</span>
                  </>
                ) : brokerStatus.connected ? (
                  <>
                    <Pulse size={16} />
                    <span className="font-medium">Live · {brokerHealth?.active_adapter === "snaptrade" ? "SnapTrade" : "Broker"}</span>
                    {brokerStatus.account?.buying_power != null && (
                      <span className="text-success">
                        ${Number(brokerStatus.account.buying_power).toLocaleString()} BP
                      </span>
                    )}
                  </>
                ) : (
                  <>
                    <XCircle size={16} />
                    <span>Broker Disconnected</span>
                  </>
                )}
              </div>
            )}

            {/* Order History Button */}
            <button
              onClick={() => setShowOrderHistory(!showOrderHistory)}
              className={cn(
                "flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-colors",
                showOrderHistory
                  ? "bg-primary/10 text-primary"
                  : "glass-card text-foreground"
              )}
            >
              <ClockCounterClockwise size={16} />
              Orders
            </button>
        </div>

        {/* Live Trading Warning Banner */}
        {tradingMode === "live" && (
          <div className="mb-6 px-4 py-3 rounded-lg bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 flex items-center gap-3">
            <WarningCircle size={20} weight="fill" className="text-amber-500 shrink-0" />
            <div className="text-sm">
              <span className="font-semibold text-amber-700 dark:text-amber-300">Live Trading Mode</span>
              <span className="text-amber-600 dark:text-amber-400"> — Orders will be executed with real money through your connected broker. This is not investment advice. All trading involves risk of loss.</span>
            </div>
            <button
              onClick={() => setTradingMode("paper")}
              className="ml-auto shrink-0 text-xs px-3 py-1.5 rounded-lg bg-amber-200 dark:bg-amber-500/20 text-amber-800 dark:text-amber-300 hover:bg-amber-300 dark:hover:bg-amber-500/30 font-medium"
            >
              Switch to Paper
            </button>
          </div>
        )}

        {/* Order History Panel */}
        {showOrderHistory && (
          <div className="glass-card rounded-2xl p-6 mb-6">
            <SectionHeader
              title="Recent Orders"
              action={
                <button
                  onClick={() => refetchOrders()}
                  className="text-sm text-primary hover:text-primary/80 flex items-center gap-1"
                >
                  <ArrowsClockwise size={16} />
                  Refresh
                </button>
              }
            />

            {loadingOrders ? (
              <div className="flex items-center justify-center py-8">
                <CircleNotch size={24} weight="bold" className="animate-spin text-muted-foreground" />
              </div>
            ) : orderHistoryData?.orders?.length === 0 ? (
              <EmptyState
                icon={<ClockCounterClockwise size={40} />}
                title="No trading orders"
                description="Place your first trade to get started. Your order history will appear here once you execute a trade."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="text-left text-sm text-muted-foreground border-b border-border">
                      <th className="pb-3 font-medium">Time</th>
                      <th className="pb-3 font-medium">Symbol</th>
                      <th className="pb-3 font-medium">Side</th>
                      <th className="pb-3 font-medium">Type</th>
                      <th className="pb-3 font-medium">Qty</th>
                      <th className="pb-3 font-medium">Price</th>
                      <th className="pb-3 font-medium">Total</th>
                      <th className="pb-3 font-medium">Mode</th>
                      <th className="pb-3 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {orderHistoryData?.orders?.map((order: OrderHistoryItem) => (
                      <tr key={order.id} className="glass-table-row border-b border-border last:border-0">
                        <td className="py-3 text-sm text-muted-foreground">
                          {new Date(order.timestamp).toLocaleString("en-US", {
                            month: "short",
                            day: "numeric",
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </td>
                        <td className="py-3 font-medium">{order.symbol}</td>
                        <td className="py-3">
                          <span className={cn(
                            order.side === "buy"
                              ? "glass-badge-green"
                              : "glass-badge-red"
                          )}>
                            {order.side.toUpperCase()}
                          </span>
                        </td>
                        <td className="py-3 text-sm text-muted-foreground capitalize">{order.orderType}</td>
                        <td className="py-3">{order.quantity}</td>
                        <td className="py-3">{formatCurrency(order.price)}</td>
                        <td className="py-3 font-medium">{formatCurrency(order.quantity * order.price)}</td>
                        <td className="py-3">
                          <span className={cn(
                            order.is_paper
                              ? "glass-badge-muted"
                              : "glass-badge-purple"
                          )}>
                            {order.is_paper ? "Paper" : "Live"}
                          </span>
                        </td>
                        <td className="py-3">
                          <span className={cn(
                            "flex items-center gap-1 w-fit",
                            order.status === "filled" && "glass-badge-green",
                            order.status === "pending" && "glass-badge-amber",
                            order.status === "cancelled" && "glass-badge-muted",
                            order.status === "rejected" && "glass-badge-red"
                          )}>
                            {order.status === "filled" && <CheckCircle size={12} />}
                            {order.status === "pending" && <Clock size={12} />}
                            {order.status === "cancelled" && <XCircle size={12} />}
                            {order.status === "rejected" && <WarningCircle size={12} />}
                            {order.status.charAt(0).toUpperCase() + order.status.slice(1)}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* ── Paper Trading Positions (Individual Holdings) ─────────────────── */}
        {paperPositionsData && paperPositionsData.positions.length > 0 && (
          <div className="glass-card rounded-2xl p-6 mb-6">
            <h3 className="text-lg font-semibold flex items-center gap-2 mb-4">
              <Wallet size={20} />
              Individual Positions
              <span className="text-sm font-normal text-muted-foreground ml-1">
                (Paper Trading Account)
              </span>
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-muted-foreground border-b border-border uppercase tracking-wide">
                    <th className="pb-2 font-medium">Symbol</th>
                    <th className="pb-2 font-medium text-right">Shares</th>
                    <th className="pb-2 font-medium text-right">Avg Cost</th>
                    <th className="pb-2 font-medium text-right">Market Value</th>
                  </tr>
                </thead>
                <tbody>
                  {paperPositionsData.positions.map((pos) => (
                    <tr key={pos.symbol} className="glass-table-row border-b border-border last:border-0">
                      <td className="py-2 font-bold">{pos.symbol}</td>
                      <td className="py-2 text-right">{pos.quantity}</td>
                      <td className="py-2 text-right">{formatCurrency(pos.average_price)}</td>
                      <td className="py-2 text-right">{formatCurrency(pos.market_value)}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr className="border-t-2 border-border font-semibold">
                    <td className="pt-2" colSpan={3}>Total</td>
                    <td className="pt-2 text-right">{formatCurrency(paperPositionsData.total_value)}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        )}

        {/* ── Strategy Execution Panel ─────────────────────────────────────── */}
        {isStrategyMode && (
          <div className="glass-card rounded-2xl p-6 mb-6">
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-xl font-bold flex items-center gap-2">
                  <Lightning size={22} weight="fill" className="text-primary" />
                  Execute Strategy: {strategyName}
                </h2>
                <p className="text-sm text-muted-foreground mt-1">
                  Distributing {formatCurrency(strategyPrincipal)} across {strategyPositions.length} positions
                </p>
              </div>
              <div className="text-right">
                <div className="text-sm text-muted-foreground">Estimated Total</div>
                <div className="text-lg font-bold">
                  {strategyQuotesLoaded ? formatCurrency(strategyTotalEstimated) : "Loading..."}
                </div>
              </div>
            </div>

            {/* Portfolio Selection for Strategy */}
            <div className="mb-6">
              <label className="block text-sm font-medium mb-2">Target Portfolio</label>
              {loadingPortfolios ? (
                <div className="flex items-center py-2 text-sm text-muted-foreground">
                  <CircleNotch size={16} weight="bold" className="animate-spin mr-2" />
                  Loading portfolios...
                </div>
              ) : portfolios.length === 0 ? (
                <div className="p-3 bg-yellow-50 dark:bg-yellow-500/10 rounded-lg text-sm text-yellow-800 dark:text-yellow-200">
                  No portfolios found.{" "}
                  <Link href="/portfolios/new" className="underline font-medium">Create one first</Link>
                </div>
              ) : (
                <>
                  <select
                    value={selectedPortfolio}
                    onChange={(e) => setSelectedPortfolio(e.target.value)}
                    className="input w-full"
                  >
                    <option value="">Choose a portfolio...</option>
                    {portfolios.map((p: TradingPortfolio) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({formatCurrency(p.current_value || p.capital || 0)})
                      </option>
                    ))}
                  </select>
                  {!selectedPortfolio && (
                    <p className="mt-1.5 text-xs text-amber-600 dark:text-amber-400">
                      <Warning size={12} className="inline mr-1" weight="bold" />
                      Select a portfolio to enable order execution
                    </p>
                  )}
                </>
              )}
            </div>

            {/* Positions Breakdown */}
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="text-left text-xs text-muted-foreground border-b border-border uppercase tracking-wide">
                    <th className="pb-3 font-medium">Symbol</th>
                    <th className="pb-3 font-medium text-right">Allocation</th>
                    <th className="pb-3 font-medium text-right">Amount</th>
                    <th className="pb-3 font-medium text-right">Price</th>
                    <th className="pb-3 font-medium text-right">Shares</th>
                    <th className="pb-3 font-medium text-right">Est. Cost</th>
                    <th className="pb-3 font-medium text-center">Status</th>
                    <th className="pb-3 font-medium text-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {strategyPositions.map((pos) => (
                    <tr key={pos.ticker} className="glass-table-row border-b border-border last:border-0">
                      <td className="py-3">
                        <span className="font-bold">{pos.ticker}</span>
                      </td>
                      <td className="py-3 text-right text-sm">{pos.allocation}%</td>
                      <td className="py-3 text-right text-sm">{formatCurrency(pos.dollarAmount)}</td>
                      <td className="py-3 text-right text-sm">
                        {pos.price ? formatCurrency(pos.price) : (
                          <CircleNotch size={14} weight="bold" className="animate-spin inline" />
                        )}
                      </td>
                      <td className="py-3 text-right font-medium">
                        {pos.shares !== null ? pos.shares : "—"}
                      </td>
                      <td className="py-3 text-right text-sm font-medium">
                        {pos.price && pos.shares ? formatCurrency(pos.price * pos.shares) : "—"}
                      </td>
                      <td className="py-3 text-center">
                        {pos.status === "pending" && (
                          <span className="glass-badge-muted">Ready</span>
                        )}
                        {pos.status === "executing" && (
                          <CircleNotch size={16} weight="bold" className="animate-spin inline text-primary" />
                        )}
                        {pos.status === "filled" && (
                          <span className="glass-badge-green flex items-center gap-1 w-fit mx-auto">
                            <CheckCircle size={12} /> Filled
                          </span>
                        )}
                        {pos.status === "error" && (
                          <span className="glass-badge-red" title={pos.error}>
                            Error
                          </span>
                        )}
                      </td>
                      <td className="py-3 text-right">
                        <div className="flex items-center justify-end gap-1">
                          <button
                            onClick={() => executeStrategyOrder(pos.ticker, "buy")}
                            disabled={!pos.shares || pos.shares <= 0 || pos.status === "filled" || pos.status === "executing" || executingAll || !selectedPortfolio}
                            className="px-2.5 py-1 rounded text-xs font-medium bg-green-500 text-white hover:bg-green-600 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                          >
                            Buy
                          </button>
                          <button
                            onClick={() => executeStrategyOrder(pos.ticker, "sell")}
                            disabled={!pos.shares || pos.shares <= 0 || pos.status === "filled" || pos.status === "executing" || executingAll || !selectedPortfolio}
                            className="px-2.5 py-1 rounded text-xs font-medium bg-red-500 text-white hover:bg-red-600 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                          >
                            Sell
                          </button>
                          {pos.status === "filled" && (
                            <button
                              onClick={() => setStrategyPositions((prev) =>
                                prev.map((p) =>
                                  p.ticker === pos.ticker ? { ...p, status: "pending" as const } : p
                                )
                              )}
                              className="px-2 py-1 rounded text-xs font-medium text-primary hover:bg-primary/10 transition-colors flex items-center gap-0.5"
                              title="Reset to buy or sell more shares"
                            >
                              <ArrowsClockwise size={12} /> More
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Summary Row */}
            {strategyQuotesLoaded && (
              <div className="mt-4 pt-4 border-t flex items-center justify-between">
                <div className="text-sm text-muted-foreground">
                  <span className="font-medium text-foreground">
                    {strategyPositions.filter((p) => p.shares && p.shares > 0).length}
                  </span>{" "}
                  positions ready •{" "}
                  <span className="font-medium text-foreground">
                    {formatCurrency(strategyTotalEstimated)}
                  </span>{" "}
                  estimated total
                  {strategyPrincipal - strategyTotalEstimated > 1 && (
                    <span> • <span className="font-medium text-foreground">{formatCurrency(strategyPrincipal - strategyTotalEstimated)}</span> remaining cash (rounding)</span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => executeAllStrategyOrders("buy")}
                    disabled={executingAll || strategyPositions.every((p) => p.status === "filled") || !strategyQuotesLoaded || !selectedPortfolio}
                    className="px-4 py-2 rounded-lg text-sm font-semibold bg-green-500 text-white hover:bg-green-600 disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
                  >
                    {executingAll ? (
                      <CircleNotch size={16} weight="bold" className="animate-spin" />
                    ) : (
                      <TrendUp size={16} />
                    )}
                    Buy All Positions
                  </button>
                  <button
                    onClick={() => executeAllStrategyOrders("sell")}
                    disabled={executingAll || strategyPositions.every((p) => p.status === "filled") || !strategyQuotesLoaded || !selectedPortfolio}
                    className="px-4 py-2 rounded-lg text-sm font-semibold bg-red-500 text-white hover:bg-red-600 disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
                  >
                    {executingAll ? (
                      <CircleNotch size={16} weight="bold" className="animate-spin" />
                    ) : (
                      <TrendDown size={16} />
                    )}
                    Sell All Positions
                  </button>
                </div>
              </div>
            )}

            {/* Disclaimer */}
            <div className="mt-4 p-3 glass-card rounded-xl">
              <div className="flex items-start gap-2 text-xs text-muted-foreground">
                <ShieldCheck size={14} className="mt-0.5 shrink-0" />
                <p>Share quantities are rounded down to whole shares. Actual fill prices may vary from estimates. This is not investment advice. All trading involves risk of loss.</p>
              </div>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 stagger-in">
          {/* Order Form */}
          <div className="lg:col-span-2">
            <form onSubmit={handleSubmit} className="glass-card rounded-2xl p-6">
              <h2 className="text-xl font-semibold mb-6">Place Order<AIProfessorButton concept="Placing Stock Orders" context="How to buy and sell stocks, including market vs limit orders, order types, and execution" /></h2>

              {/* Portfolio Selection */}
              <div className="mb-6">
                <label className="block text-sm font-medium mb-2">
                  Select Portfolio
                </label>
                {loadingPortfolios ? (
                  <div className="flex items-center py-2">
                    <CircleNotch size={20} weight="bold" className="animate-spin mr-2" />
                    Loading portfolios...
                  </div>
                ) : portfolios.length === 0 ? (
                  <div className="p-4 bg-yellow-50 dark:bg-yellow-500/10 rounded-lg">
                    <p className="text-yellow-800 dark:text-yellow-200 text-sm">
                      No portfolios found.{" "}
                      <Link href="/portfolios/new" className="underline font-medium">
                        Create one first
                      </Link>
                    </p>
                  </div>
                ) : (
                  <select
                    value={selectedPortfolio}
                    onChange={(e) => setSelectedPortfolio(e.target.value)}
                    className="input w-full"
                  >
                    <option value="">Choose a portfolio...</option>
                    {portfolios.map((p: TradingPortfolio) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({formatCurrency(p.current_value || p.capital || 0)})
                      </option>
                    ))}
                  </select>
                )}
              </div>

              {/* Asset Class Tabs */}
              <div className="mb-6">
                <label className="block text-sm font-medium mb-2">Asset Class</label>
                <div className="flex space-x-2">
                  {(["equity", "option", "crypto"] as AssetClass[]).map((ac) => (
                    <button
                      key={ac}
                      type="button"
                      onClick={() => setAssetClass(ac)}
                      className={cn(
                        "flex-1 py-2 px-4 rounded-lg text-sm font-medium transition-colors capitalize",
                        assetClass === ac
                          ? "btn-accent"
                          : "glass-card"
                      )}
                    >
                      {ac === "equity" ? "Stocks" : ac === "option" ? "Options" : "Crypto"}
                    </button>
                  ))}
                </div>
              </div>

              {/* Order Type Toggle */}
              <div className="mb-6">
                <label className="block text-sm font-medium mb-2" id="order-type-label">
                  {assetClass === "option" ? "Action" : "Order Type"}
                  <AIProfessorButton concept="Buy vs Sell Orders" context="Buy orders purchase shares, sell orders liquidate existing positions" />
                </label>
                {assetClass === "option" ? (
                  <div className="grid grid-cols-2 gap-2" role="group" aria-labelledby="order-type-label">
                    {(["buy_to_open", "sell_to_close", "buy_to_close", "sell_to_open"] as OptionAction[]).map((action) => (
                      <button
                        key={action}
                        type="button"
                        aria-pressed={optionAction === action}
                        onClick={() => setOptionAction(action)}
                        className={cn(
                          "py-2 px-3 rounded-lg text-sm font-medium transition-colors",
                          optionAction === action
                            ? action.startsWith("buy") ? "bg-green-500 text-white" : "bg-red-500 text-white"
                            : "glass-card"
                        )}
                      >
                        {action.replace(/_/g, " ").replace(/\b\w/g, (l) => l.toUpperCase())}
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="flex space-x-2" role="group" aria-labelledby="order-type-label">
                    <button
                      type="button"
                      aria-pressed={orderType === "buy"}
                      onClick={() => setOrderType("buy")}
                      className={cn(
                        "flex-1 py-3 px-4 rounded-lg font-medium transition-colors",
                        orderType === "buy"
                          ? "bg-green-500 text-white"
                          : "glass-card"
                      )}
                    >
                      <TrendUp size={20} className="inline mr-2" />
                      Buy
                    </button>
                    <button
                      type="button"
                      aria-pressed={orderType === "sell"}
                      onClick={() => setOrderType("sell")}
                      className={cn(
                        "flex-1 py-3 px-4 rounded-lg font-medium transition-colors",
                        orderType === "sell"
                          ? "bg-red-500 text-white"
                          : "glass-card"
                      )}
                    >
                      <TrendDown size={20} className="inline mr-2" />
                      Sell
                    </button>
                  </div>
                )}
              </div>

              {/* Symbol Input */}
              <div className="mb-6">
                <TickerSearch
                  onSelect={(sym) => setSymbol(sym)}
                  value={symbol}
                  label="Symbol"
                  placeholder="e.g., AAPL, MSFT, GOOGL"
                  showPopular={true}
                  showFilter={false}
                  selectedSymbol={symbol || null}
                  allowFreeText={true}
                />
              </div>

              {/* Order Kind */}
              <div className="mb-6">
                <label className="block text-sm font-medium mb-2">
                  Order Kind
                </label>
                <div className="grid grid-cols-2 gap-2">
                  {(["market", "limit", "stop", "stop_limit"] as OrderKind[]).map((kind) => (
                    <button
                      key={kind}
                      type="button"
                      onClick={() => setOrderKind(kind)}
                      className={cn(
                        "py-2 px-4 rounded-lg text-sm transition-colors",
                        orderKind === kind
                          ? "btn-accent"
                          : "glass-card"
                      )}
                    >
                      {kind === "stop_limit" ? "Stop Limit" : kind.charAt(0).toUpperCase() + kind.slice(1)} Order
                    </button>
                  ))}
                </div>
              </div>

              {/* Quantity + Fractional Toggle */}
              <div className="mb-6">
                <div className="flex items-center justify-between mb-2">
                  <label className="block text-sm font-medium">Quantity</label>
                  <label className="flex items-center gap-2 text-sm cursor-pointer">
                    <input
                      type="checkbox"
                      checked={fractional}
                      onChange={(e) => setFractional(e.target.checked)}
                      className="rounded border-muted-foreground"
                    />
                    Fractional shares
                  </label>
                </div>
                <input
                  type="number"
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  placeholder={fractional ? "e.g., 0.5" : "Number of shares"}
                  min={fractional ? "0.001" : "1"}
                  step={fractional ? "any" : "1"}
                  className="input w-full"
                />
              </div>

              {/* Options Fields */}
              {assetClass === "option" && (
                <div className="mb-6 p-4 glass-card rounded-xl border-dashed space-y-4">
                  <h4 className="text-sm font-semibold text-muted-foreground uppercase tracking-wide">Options Details</h4>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="block text-sm font-medium mb-1">Option Type</label>
                      <div className="flex space-x-2">
                        <button
                          type="button"
                          onClick={() => setOptionType("call")}
                          className={cn(
                            "flex-1 py-2 rounded-lg text-sm transition-colors",
                            optionType === "call" ? "bg-green-500 text-white" : "glass-card"
                          )}
                        >
                          Call
                        </button>
                        <button
                          type="button"
                          onClick={() => setOptionType("put")}
                          className={cn(
                            "flex-1 py-2 rounded-lg text-sm transition-colors",
                            optionType === "put" ? "bg-red-500 text-white" : "glass-card"
                          )}
                        >
                          Put
                        </button>
                      </div>
                    </div>
                    <div>
                      <label className="block text-sm font-medium mb-1">Strike Price</label>
                      <div className="relative">
                        <CurrencyDollar size={18} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                        <input
                          type="number"
                          value={strikePrice}
                          onChange={(e) => setStrikePrice(e.target.value)}
                          placeholder="Strike"
                          min="0.01"
                          step="0.5"
                          className="input w-full pl-9"
                        />
                      </div>
                    </div>
                  </div>
                  <div>
                    <label className="block text-sm font-medium mb-1">Expiry Date</label>
                    <input
                      type="date"
                      value={expiryDate}
                      onChange={(e) => setExpiryDate(e.target.value)}
                      className="input w-full"
                    />
                  </div>
                </div>
              )}

              {/* Limit Price (conditional) */}
              {(orderKind === "limit" || orderKind === "stop_limit") && (
                <div className="mb-6">
                  <label className="block text-sm font-medium mb-2">
                    Limit Price<AIProfessorButton concept="Limit Price" context="The maximum price you're willing to pay (buy) or minimum you'll accept (sell)" />
                  </label>
                  <div className="relative">
                    <CurrencyDollar size={20} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                    <input
                      type="number"
                      value={limitPrice}
                      onChange={(e) => setLimitPrice(e.target.value)}
                      placeholder="Price per share"
                      min="0.01"
                      step="0.01"
                      className="input w-full pl-10"
                    />
                  </div>
                </div>
              )}

              {/* Stop Price (conditional) */}
              {(orderKind === "stop" || orderKind === "stop_limit") && (
                <div className="mb-6">
                  <label className="block text-sm font-medium mb-2">
                    Stop Price<AIProfessorButton concept="Stop Price" context="The trigger price at which a stop order becomes active" />
                  </label>
                  <div className="relative">
                    <CurrencyDollar size={20} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                    <input
                      type="number"
                      value={stopPrice}
                      onChange={(e) => setStopPrice(e.target.value)}
                      placeholder="Stop trigger price"
                      min="0.01"
                      step="0.01"
                      className="input w-full pl-10"
                    />
                  </div>
                </div>
              )}

              {/* Time in Force */}
              <div className="mb-6">
                <label className="block text-sm font-medium mb-2">Time in Force</label>
                <select
                  value={timeInForce}
                  onChange={(e) => setTimeInForce(e.target.value)}
                  className="input w-full"
                >
                  <option value="day">Day</option>
                  <option value="gtc">Good Till Cancelled (GTC)</option>
                  <option value="ioc">Immediate or Cancel (IOC)</option>
                  <option value="fok">Fill or Kill (FOK)</option>
                </select>
              </div>

              {/* Submit Button */}
              <button
                type="submit"
                disabled={tradeMutation.isPending || loadingImpact || !selectedPortfolio}
                className={cn(
                  "w-full py-4 rounded-lg font-semibold text-lg transition-colors",
                  orderType === "buy"
                    ? "bg-green-500 hover:bg-green-600 text-white"
                    : "bg-red-500 hover:bg-red-600 text-white",
                  (tradeMutation.isPending || loadingImpact || !selectedPortfolio) &&
                    "opacity-50 cursor-not-allowed"
                )}
              >
                {(tradeMutation.isPending || loadingImpact) ? (
                  <CircleNotch size={20} weight="bold" className="animate-spin inline mr-2" />
                ) : (
                  <ShoppingCart size={20} className="inline mr-2" />
                )}
                {loadingImpact ? "Checking Impact..." : `${orderType === "buy" ? "Buy" : "Sell"} ${symbol || "Securities"}`}
              </button>
            </form>
          </div>

          {/* Quote & Order Summary */}
          <div className="space-y-6 stagger-in">
            {/* Current Quote */}
            {symbol && (
              <div className="glass-card rounded-2xl p-6">
                <h3 className="text-lg font-semibold mb-4">Quote: {symbol}</h3>
                {loadingQuote ? (
                  <div className="flex items-center py-4">
                    <CircleNotch size={20} weight="bold" className="animate-spin mr-2" />
                    Loading quote...
                  </div>
                ) : quote ? (
                  <div className="space-y-3">
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Price</span>
                      <span className="font-bold text-xl">
                        {formatCurrency(quote.price ?? 0)}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Change</span>
                      <span
                        className={cn(
                          "font-medium",
                          (quote.change ?? 0) >= 0 ? "text-green-500" : "text-red-500"
                        )}
                      >
                        {(quote.change ?? 0) >= 0 ? "+" : ""}
                        {formatCurrency(quote.change ?? 0)} (
                        {formatPercent(quote.change_percent ?? 0)})
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Volume</span>
                      <span>{quote.volume?.toLocaleString() || "N/A"}</span>
                    </div>
                  </div>
                ) : (
                  <div className="flex items-center text-muted-foreground py-4">
                    <WarningCircle size={20} className="mr-2" />
                    Unable to fetch quote
                  </div>
                )}
              </div>
            )}

            {/* Order Summary */}
            {quantity && parseFloat(quantity) > 0 && (
              <div className="glass-card rounded-2xl p-6">
                <h3 className="text-lg font-semibold mb-4">Order Summary</h3>
                <div className="space-y-3">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Action</span>
                    <span
                      className={cn(
                        "font-medium",
                        orderType === "buy" ? "text-green-500" : "text-red-500"
                      )}
                    >
                      {orderType.toUpperCase()}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Symbol</span>
                    <span className="font-medium">{symbol || "-"}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Quantity</span>
                    <span className="font-medium">{quantity} shares</span>
                  </div>
                  {orderKind === "limit" && limitPrice && (
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Limit Price</span>
                      <span className="font-medium">
                        {formatCurrency(parseFloat(limitPrice))}
                      </span>
                    </div>
                  )}
                  <div className="border-t pt-3">
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">
                        Estimated {orderKind === "limit" ? "Max " : ""}Value
                      </span>
                      <span className="font-bold text-lg">
                        {orderKind === "limit" && limitPrice
                          ? formatCurrency(parseFloat(quantity) * parseFloat(limitPrice))
                          : quote
                          ? formatCurrency(estimatedValue)
                          : "-"}
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Disclaimer */}
            <div className="glass-card rounded-xl p-4 bg-yellow-50 dark:bg-yellow-500/10 border-yellow-200 dark:border-yellow-500/30">
              <div className="flex items-start space-x-3">
                <WarningCircle size={20} className="text-yellow-600 dark:text-yellow-400 mt-0.5" />
                <div className="text-sm text-yellow-800 dark:text-yellow-200">
                  <p className="font-medium mb-1">Paper Trading Mode</p>
                  <p>
                    Orders are simulated for educational purposes. No real money
                    is involved.
                  </p>
                  <p className="mt-2 text-xs opacity-80">
                    This is not investment advice. All trading involves risk of loss.
                    Past performance does not guarantee future results. You are solely
                    responsible for your trading decisions.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <ConfirmDialog
        open={showOrderConfirm}
        onConfirm={executeOrder}
        onCancel={() => { setShowOrderConfirm(false); setImpactData(null); }}
        title={`${orderType === "buy" ? "Buy" : "Sell"} ${symbol.toUpperCase()}`}
        description=""
        confirmLabel={`Confirm ${orderType === "buy" ? "Buy" : "Sell"}`}
        cancelLabel="Cancel"
        variant={orderType === "sell" ? "warning" : "info"}
        isPending={tradeMutation.isPending}
      >
        {/* B2: Order Impact Preview */}
        {impactData ? (
          <div className="space-y-3 text-sm mt-2">
            <div className="grid grid-cols-2 gap-2">
              <div className="text-muted-foreground">Symbol</div>
              <div className="font-medium text-right">{impactData.symbol}</div>
              <div className="text-muted-foreground">Shares</div>
              <div className="font-medium text-right">{impactData.qty}</div>
              <div className="text-muted-foreground">Est. Price</div>
              <div className="font-medium text-right">{formatCurrency(impactData.estimated_price ?? 0)}</div>
              <div className="text-muted-foreground">Est. Total</div>
              <div className="font-bold text-right text-base">{formatCurrency(impactData.estimated_total ?? 0)}</div>
              {(impactData.estimated_commission ?? 0) > 0 && (
                <>
                  <div className="text-muted-foreground">Commission</div>
                  <div className="font-medium text-right">{formatCurrency(impactData.estimated_commission ?? 0)}</div>
                </>
              )}
            </div>
            {((impactData.buying_power_before ?? 0) > 0 || (impactData.buying_power_after ?? 0) > 0) && (
              <div className="border-t pt-2 grid grid-cols-2 gap-2">
                <div className="text-muted-foreground">Buying Power Before</div>
                <div className="font-medium text-right">{formatCurrency(impactData.buying_power_before ?? 0)}</div>
                <div className="text-muted-foreground">Buying Power After</div>
                <div className={cn(
                  "font-medium text-right",
                  (impactData.buying_power_after ?? 0) < 0 ? "text-red-500" : ""
                )}>{formatCurrency(impactData.buying_power_after ?? 0)}</div>
              </div>
            )}
            {(impactData.warnings?.length ?? 0) > 0 && (
              <div className="space-y-1">
                {impactData.warnings!.map((w: string, i: number) => (
                  <div key={i} className="flex items-start gap-2 text-amber-600 dark:text-amber-400">
                    <WarningCircle size={14} className="mt-0.5 shrink-0" />
                    <span className="text-xs">{w}</span>
                  </div>
                ))}
              </div>
            )}
            {/* B7: Trading disclaimer */}
            <div className="border-t pt-2 text-xs text-muted-foreground flex items-start gap-2">
              <ShieldCheck size={14} className="mt-0.5 shrink-0 text-muted-foreground" />
              <span>{impactData.disclaimer || "This is not investment advice. All trading involves risk of loss. Past performance does not guarantee future results."}</span>
            </div>
          </div>
        ) : (
          <div className="text-sm mt-2">
            <p>You are about to place a {orderKind} order to {orderType} {quantity} share{parseFloat(quantity || "0") !== 1 ? "s" : ""} of {symbol.toUpperCase()}{estimatedValue ? ` (~${formatCurrency(estimatedValue)})` : ""}.</p>
            {/* B7: Trading disclaimer */}
            <p className="text-xs text-muted-foreground mt-3 flex items-start gap-2">
              <ShieldCheck size={14} className="mt-0.5 shrink-0" />
              <span>This is not investment advice. All trading involves risk of loss. Past performance does not guarantee future results.</span>
            </p>
          </div>
        )}
      </ConfirmDialog>
    </div>
    </AuthenticatedLayout>
  );
}
