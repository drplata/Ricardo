"use client";

import { useQuery } from "@tanstack/react-query";
import { secApi } from "@/lib/api";
import { Scales, TrendUp, TrendDown } from "@phosphor-icons/react";

interface InsiderTransactionsProps {
  ticker: string;
}

interface InsiderTransaction {
  insider_name: string;
  title: string;
  transaction_type: string;
  shares: number;
  price_per_share: number;
  total_value: number;
  date: string;
  ownership_type: string;
}

// ─── Helpers ─────────────────────────────────────────────────────────

function isBuy(type: string): boolean {
  return /buy|purchase|acquire/i.test(type);
}

function formatCompactValue(value: number): string {
  const v = Number(value) || 0;
  if (v >= 1_000_000) return `$${(v / 1_000_000).toFixed(1)}M`;
  if (v >= 1_000) return `$${(v / 1_000).toFixed(0)}K`;
  return `$${v.toLocaleString()}`;
}

function formatDate(dateStr: string): string {
  try {
    return new Date(dateStr).toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      year: "2-digit",
    });
  } catch {
    return dateStr;
  }
}

// ─── Component ───────────────────────────────────────────────────────

export default function InsiderTransactions({ ticker }: InsiderTransactionsProps) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["insiderTransactions", ticker],
    queryFn: () => secApi.insiderTransactions(ticker),
    enabled: !!ticker,
    staleTime: 5 * 60_000,
  });

  const transactions: InsiderTransaction[] = data?.transactions?.slice(0, 10) ?? [];

  return (
    <div className="bg-card rounded-xl shadow-card border border-border overflow-hidden">
      {/* Header */}
      <div className="flex items-center gap-2 px-5 py-4 border-b border-border">
        <Scales size={20} weight="fill" className="text-amber-500" />
        <h3 className="text-sm font-semibold text-foreground">Insider Trading</h3>
        <span className="ml-auto text-xs text-muted-foreground">{ticker}</span>
      </div>

      {/* Body */}
      <div className="p-4">
        {/* Loading skeleton */}
        {isLoading && (
          <div className="space-y-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="flex items-center gap-3 animate-pulse">
                <div className="h-4 w-24 bg-muted/30 rounded" />
                <div className="h-4 w-12 bg-muted/30 rounded" />
                <div className="ml-auto h-4 w-20 bg-muted/30 rounded" />
              </div>
            ))}
          </div>
        )}

        {/* Error state */}
        {isError && (
          <p className="text-sm text-muted-foreground text-center py-4">
            Unable to load insider transactions.
          </p>
        )}

        {/* Empty state */}
        {!isLoading && !isError && transactions.length === 0 && (
          <div className="text-center py-6">
            <Scales size={32} weight="regular" className="text-muted-foreground mx-auto mb-2" />
            <p className="text-sm text-muted-foreground">No insider transactions found</p>
          </div>
        )}

        {/* Transaction list */}
        {!isLoading && transactions.length > 0 && (
          <div className="space-y-2">
            {transactions.map((tx, i) => {
              const buy = isBuy(tx.transaction_type);
              return (
                <div
                  key={`${tx.date}-${tx.insider_name}-${i}`}
                  className={`flex items-start gap-3 rounded-lg px-3 py-2.5 border ${
                    buy
                      ? "border-green-200 bg-green-50/60 dark:border-green-900 dark:bg-green-950/30"
                      : "border-red-200 bg-red-50/60 dark:border-red-900 dark:bg-red-950/30"
                  }`}
                >
                  {/* Icon */}
                  <div className="mt-0.5">
                    {buy ? (
                      <TrendUp size={16} weight="bold" className="text-green-600" />
                    ) : (
                      <TrendDown size={16} weight="bold" className="text-red-600" />
                    )}
                  </div>

                  {/* Info */}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-foreground truncate">
                        {tx.insider_name}
                      </span>
                      <span
                        className={`shrink-0 text-[10px] font-semibold uppercase px-1.5 py-0.5 rounded ${
                          buy
                            ? "bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300"
                            : "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300"
                        }`}
                      >
                        {buy ? "Buy" : "Sell"}
                      </span>
                    </div>
                    {tx.title && (
                      <p className="text-[11px] text-muted-foreground truncate">{tx.title}</p>
                    )}
                    <p className="text-xs text-muted-foreground mt-0.5">
                      {(tx.shares ?? 0).toLocaleString()} shares × ${(tx.price_per_share ?? 0).toFixed(2)} ={" "}
                      <span className="font-medium text-foreground">
                        {formatCompactValue(tx.total_value)}
                      </span>
                    </p>
                  </div>

                  {/* Date */}
                  <span className="shrink-0 text-[11px] text-muted-foreground mt-0.5">
                    {formatDate(tx.date)}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
