"use client";

import { useState, useEffect, useCallback } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  TrendUp,
  Star,
  StarHalf,
  Plus,
  MagnifyingGlass,
  Trash,
  CircleNotch,
  ArrowUpRight,
  ArrowDownRight,
  ArrowSquareOut,
  ChartBar,
  ArrowsClockwise,
  Eye,
  CaretRight,
  X,
  Bell,
  BellSlash,
} from "@phosphor-icons/react";
import { useAuthStore, marketApi, watchlistApi } from "@/lib/api";
import { formatCurrency, formatPercent, getValueColor, cn } from "@/lib/utils";
import { useModalAccessibility } from "@/hooks/useModalAccessibility";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { ConfirmDialog } from "@/components/LazyConfirmDialog";
import { TickerSearch } from "@/components/TickerSearch";
import { useTranslation } from "@/lib/i18n";
import { toast } from "sonner";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/GlassCard";

// Local storage key for watchlist (fallback when API unavailable)
const WATCHLIST_KEY = "strategy-investor-watchlist";

interface WatchlistItem {
  symbol: string;
  name: string;
  addedAt: string;
  alertPrice?: number;
  alertEnabled?: boolean;
}

interface StockQuote {
  symbol: string;
  name: string;
  price: number;
  change: number;
  change_percent: number;
  volume?: number;
  market_cap?: number;
  pe_ratio?: number;
}

// Hook: server-side watchlist with localStorage fallback
function useWatchlist() {
  const queryClient = useQueryClient();
  const { isAuthenticated } = useAuthStore();

  // ---- Server query ----
  const serverQuery = useQuery({
    queryKey: ["watchlist-items"],
    queryFn: async () => {
      const data = await watchlistApi.list();
      // Normalise server shape → WatchlistItem[]
      return (data.items ?? data ?? []).map((item) => ({
        symbol: item.symbol,
        name: item.notes || item.symbol,
        addedAt: item.added_at || new Date().toISOString(),
        alertPrice: item.target_price_high ?? undefined,
        alertEnabled: item.auto_alert ?? false,
      })) as WatchlistItem[];
    },
    enabled: isAuthenticated,
    staleTime: 30_000,
    retry: 1,
  });

  // ---- localStorage fallback ----
  const [localItems, setLocalItems] = useState<WatchlistItem[]>([]);
  useEffect(() => {
    const stored = localStorage.getItem(WATCHLIST_KEY);
    if (stored) {
      try { setLocalItems(JSON.parse(stored)); } catch { setLocalItems([]); }
    }
  }, []);
  const saveLocal = (items: WatchlistItem[]) => {
    setLocalItems(items);
    localStorage.setItem(WATCHLIST_KEY, JSON.stringify(items));
  };

  // Use server data when available, else localStorage
  const usingServer = isAuthenticated && !serverQuery.isError;
  const items = usingServer ? (serverQuery.data ?? []) : localItems;

  // ---- Mutations ----
  const addMutation = useMutation({
    mutationFn: async ({ symbol, name }: { symbol: string; name: string }) => {
      if (usingServer) {
        await watchlistApi.add({ symbol, notes: name, auto_alert: false });
      } else {
        const updated = [...localItems, { symbol, name, addedAt: new Date().toISOString() }];
        saveLocal(updated);
      }
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["watchlist-items"] }),
  });

  const removeMutation = useMutation({
    mutationFn: async (symbol: string) => {
      if (usingServer) {
        await watchlistApi.remove(symbol);
      } else {
        saveLocal(localItems.filter((i) => i.symbol !== symbol));
      }
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["watchlist-items"] }),
    onError: () => toast.error("Failed to remove from watchlist. Please try again."),
  });

  const updateAlertMutation = useMutation({
    mutationFn: async ({
      symbol,
      alertPrice,
      alertEnabled,
    }: {
      symbol: string;
      alertPrice?: number;
      alertEnabled?: boolean;
    }) => {
      if (usingServer) {
        await watchlistApi.update(symbol, {
          target_price_high: alertPrice,
          auto_alert: alertEnabled,
        });
      } else {
        saveLocal(
          localItems.map((i) =>
            i.symbol === symbol ? { ...i, alertPrice, alertEnabled } : i
          )
        );
      }
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["watchlist-items"] }),
  });

  return {
    items,
    isLoading: usingServer && serverQuery.isLoading,
    addItem: (symbol: string, name: string) => {
      if (items.some((i) => i.symbol === symbol)) return false;
      addMutation.mutate({ symbol, name });
      return true;
    },
    removeItem: (symbol: string) => removeMutation.mutate(symbol),
    updateAlert: (symbol: string, alertPrice?: number, alertEnabled?: boolean) =>
      updateAlertMutation.mutate({ symbol, alertPrice, alertEnabled }),
    isWatched: (symbol: string) => items.some((i) => i.symbol === symbol),
  };
}

// Stock Search Modal
function AddStockModal({
  isOpen,
  onClose,
  onAdd,
}: {
  isOpen: boolean;
  onClose: () => void;
  onAdd: (symbol: string, name: string) => void;
}) {
  const modalRef = useModalAccessibility(isOpen, onClose);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-label="Add to watchlist">
      <div ref={modalRef} className="glass-card rounded-2xl w-full max-w-md max-h-[80vh] overflow-hidden" tabIndex={-1}>
        <div className="p-4 border-b border-border/50 flex items-center justify-between">
          <h2 className="font-semibold">Add to Watchlist</h2>
          <button onClick={onClose} className="p-2 hover:bg-muted/60 rounded-lg transition-colors" aria-label="Close add-stock dialog">
            <X size={20} weight="regular" />
          </button>
        </div>

        <div className="p-4">
          <TickerSearch
            onSelect={(symbol, name) => {
              onAdd(symbol, name || symbol);
              onClose();
            }}
            placeholder="Search symbol or company..."
            showPopular={true}
            showFilter={false}
            autoFocus={true}
          />
        </div>
      </div>
    </div>
  );
}

// Stock Row Component
function StockRow({
  item,
  quote,
  isLoading,
  onRemove,
  onSetAlert,
}: {
  item: WatchlistItem;
  quote?: Record<string, unknown>;
  isLoading: boolean;
  onRemove: () => void;
  onSetAlert: () => void;
}) {
  const change = (quote?.change_percent as number) || 0;
  const isPositive = change >= 0;

  return (
    <div className="flex items-center justify-between p-4 glass-table-row border-b border-border/30 last:border-0">
      <div className="flex items-center gap-4 flex-1 min-w-0">
        <div className="flex-shrink-0">
          <Star size={20} weight="fill" className="text-yellow-500" />
        </div>
        <div className="min-w-0">
          <Link
            href={`/analysis?symbol=${item.symbol}`}
            className="font-semibold hover:text-primary transition-colors"
          >
            {item.symbol}
          </Link>
          <p className="text-sm text-muted-foreground truncate">
            {(quote?.name as string) || item.name}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-6">
        {/* Price & Change */}
        <div className="text-right min-w-[100px]">
          {isLoading ? (
            <CircleNotch size={16} weight="regular" className="animate-spin ml-auto" />
          ) : quote ? (
            <>
              <p className="font-semibold">{formatCurrency((quote.price as number) ?? 0)}</p>
              <p
                className={cn(
                  "text-sm flex items-center justify-end gap-1",
                  getValueColor(change)
                )}
              >
                {isPositive ? (
                  <ArrowUpRight size={12} weight="regular" />
                ) : (
                  <ArrowDownRight size={12} weight="regular" />
                )}
                {formatPercent(change)}
              </p>
            </>
          ) : (
            <p className="text-muted-foreground">—</p>
          )}
        </div>

        {/* Alert indicator */}
        {item.alertEnabled && item.alertPrice && (
          <span className="glass-badge-amber text-xs px-2 py-0.5 rounded-full">
            Alert @ ${item.alertPrice}
          </span>
        )}

        {/* Actions */}
        <div className="flex items-center gap-1">
          <Link
            href={`/analysis?symbol=${item.symbol}`}
            className="p-2 hover:bg-muted/60 rounded-lg text-muted-foreground hover:text-foreground transition-colors"
            title="Analyze"
          >
            <ChartBar size={16} weight="regular" />
          </Link>
          <button
            onClick={onSetAlert}
            className="p-2 hover:bg-muted/60 rounded-lg text-muted-foreground hover:text-foreground transition-colors"
            title="Set Alert"
          >
            {item.alertEnabled ? (
              <Bell size={16} weight="fill" className="text-yellow-500" />
            ) : (
              <BellSlash size={16} weight="regular" />
            )}
          </button>
          <button
            onClick={onRemove}
            className="p-2 hover:bg-muted/60 rounded-lg text-muted-foreground hover:text-destructive transition-colors"
            title="Remove"
          >
            <Trash size={16} weight="regular" />
          </button>
        </div>
      </div>
    </div>
  );
}

export default function WatchlistPage() {
  const router = useRouter();
  const { isAuthenticated, _hasHydrated } = useAuthStore();
  const { items, addItem, removeItem, updateAlert, isWatched } = useWatchlist();
  const [showAddModal, setShowAddModal] = useState(false);
  const [alertModal, setAlertModal] = useState<WatchlistItem | null>(null);
  const [alertPrice, setAlertPrice] = useState("");
  const [removeTarget, setRemoveTarget] = useState<string | null>(null);

  const closeAlertModal = useCallback(() => setAlertModal(null), []);
  const alertModalRef = useModalAccessibility(!!alertModal, closeAlertModal);
  const { t } = useTranslation();

  useEffect(() => {
    if (_hasHydrated && !isAuthenticated) {
      router.push("/login");
    }
  }, [isAuthenticated, _hasHydrated, router]);

  // Fetch quotes for all watchlist items
  const { data: quotes, isLoading } = useQuery({
    queryKey: ["watchlist-quotes", items.map((i) => i.symbol).join(",")],
    queryFn: async () => {
      if (items.length === 0) return {};
      const symbols = items.map((i) => i.symbol);
      const data = await marketApi.quotes(symbols);
      return data.quotes || {};
    },
    enabled: items.length > 0 && isAuthenticated,
    staleTime: 30000, // 30 seconds
    refetchInterval: 60000, // Refresh every minute
  });

  const handleAddStock = (symbol: string, name: string) => {
    addItem(symbol, name);
  };

  const handleSetAlert = (item: WatchlistItem) => {
    setAlertModal(item);
    setAlertPrice(item.alertPrice?.toString() || "");
  };

  const saveAlert = () => {
    if (alertModal) {
      const price = alertPrice ? parseFloat(alertPrice) : undefined;
      updateAlert(alertModal.symbol, price, !!price);
      setAlertModal(null);
    }
  };

  if (!isAuthenticated) return null;

  return (
    <AuthenticatedLayout titleKey="watchlist.title">
      <main className="container mx-auto px-4 py-8 max-w-4xl">
        {/* Summary */}
        <PageHeader
          title={t("watchlist.title")}
          subtitle="Track your favorite stocks and get notified when they hit your target prices."
          actions={
            <>
              <AIProfessorButton concept="Stock Watchlists" context="How to build and use stock watchlists to monitor price targets, alerts, and market movements" />
              <button
                onClick={() => setShowAddModal(true)}
                className="btn-accent flex items-center gap-2"
              >
                <Plus size={18} weight="bold" />
                Add Stock
              </button>
            </>
          }
        />

        {/* Stats */}
        {items.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-8 stagger-in">
            <div className="glass-card p-4 text-center">
              <p className="text-2xl font-bold tabular-nums">{items.length}</p>
              <p className="text-[11px] font-semibold text-muted-foreground uppercase tracking-widest mt-1">Stocks Watched</p>
            </div>
            <div className="glass-card p-4 text-center">
              <p className="text-2xl font-bold tabular-nums">
                <span className="glass-badge-green inline-flex px-2 py-0.5 rounded-full text-2xl font-bold">
                  {quotes
                    ? Object.values(quotes).filter((q) => ((q as Record<string, unknown>)?.change_percent as number || 0) >= 0).length
                    : 0}
                </span>
              </p>
              <p className="text-[11px] font-semibold text-muted-foreground uppercase tracking-widest mt-1">Gaining Today</p>
            </div>
            <div className="glass-card p-4 text-center">
              <p className="text-2xl font-bold tabular-nums">
                <span className="glass-badge-red inline-flex px-2 py-0.5 rounded-full text-2xl font-bold">
                  {quotes
                    ? Object.values(quotes).filter((q) => ((q as Record<string, unknown>)?.change_percent as number || 0) < 0).length
                    : 0}
                </span>
              </p>
              <p className="text-[11px] font-semibold text-muted-foreground uppercase tracking-widest mt-1">Losing Today</p>
            </div>
          </div>
        )}

        {/* Watchlist */}
        {items.length > 0 ? (
          <div className="glass-card overflow-hidden">
            {items.map((item) => (
              <StockRow
                key={item.symbol}
                item={item}
                quote={quotes?.[item.symbol]}
                isLoading={isLoading}
                onRemove={() => setRemoveTarget(item.symbol)}
                onSetAlert={() => handleSetAlert(item)}
              />
            ))}
          </div>
        ) : (
          <div className="glass-card overflow-hidden">
            <EmptyState
              icon={<Star size={40} weight="regular" />}
              title="No stocks in your watchlist"
              description="Start tracking stocks by adding them to your watchlist. You can set price alerts and monitor daily performance."
              actionLabel="Browse Stocks"
              actionHref="/analysis"
            />
          </div>
        )}

        {/* Quick links */}
        <div className="mt-8 flex justify-center gap-4 text-sm">
          <Link href="/strategies" className="text-primary hover:underline">
            Browse Strategies
          </Link>
          <span className="text-muted-foreground">•</span>
          <Link href="/analysis" className="text-primary hover:underline">
            Analyze Stock
          </Link>
          <span className="text-muted-foreground">•</span>
          <Link href="/dashboard" className="text-primary hover:underline">
            Dashboard
          </Link>
        </div>
      </main>

      {/* Add Stock Modal */}
      <AddStockModal
        isOpen={showAddModal}
        onClose={() => setShowAddModal(false)}
        onAdd={handleAddStock}
      />

      {/* Alert Modal */}
      {alertModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-label="Set price alert">
          <div ref={alertModalRef} className="glass-card rounded-2xl w-full max-w-sm" tabIndex={-1}>
            <div className="p-4 border-b border-border/50 flex items-center justify-between">
              <h2 className="font-semibold">Set Price Alert</h2>
              <button
                onClick={() => setAlertModal(null)}
                className="p-2 hover:bg-muted/60 rounded-lg transition-colors"
                aria-label="Close alert dialog"
              >
                <X size={20} weight="regular" />
              </button>
            </div>
            <div className="p-4 space-y-4">
              <p className="text-sm text-muted-foreground">
                Get notified when <strong>{alertModal.symbol}</strong> reaches your target price.
              </p>
              <div>
                <label className="block text-sm font-medium mb-2">Target Price ($)</label>
                <input
                  type="number"
                  value={alertPrice}
                  onChange={(e) => setAlertPrice(e.target.value)}
                  placeholder="Enter price..."
                  className="glass-input w-full"
                  step="0.01"
                />
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => {
                    updateAlert(alertModal.symbol, undefined, false);
                    setAlertModal(null);
                  }}
                  className="flex-1 px-4 py-2 border border-border/50 rounded-lg hover:bg-muted/60 transition-colors"
                >
                  Remove Alert
                </button>
                <button onClick={saveAlert} className="flex-1 btn-accent">
                  Save Alert
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={removeTarget !== null}
        onConfirm={() => {
          if (removeTarget) removeItem(removeTarget);
          setRemoveTarget(null);
        }}
        onCancel={() => setRemoveTarget(null)}
        title="Remove from Watchlist"
        description={`Remove ${removeTarget || "this stock"} from your watchlist? You can always add it back later.`}
        confirmLabel="Remove"
        variant="warning"
      />
    </AuthenticatedLayout>
  );
}
