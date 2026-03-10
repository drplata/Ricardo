"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  ArrowDownRight,
  ArrowUpRight,
  ChartBar,
  CurrencyBtc,
  Coins,
  CurrencyDollar,
  Info,
  CircleNotch,
  MagnifyingGlass,
  TrendUp,
  Wallet,
  WarningCircle,
} from "@phosphor-icons/react";
import { cryptoApi } from "@/lib/api";
import { AuthGuard } from "@/components/AuthGuard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useTranslation } from "@/lib/i18n";
import { formatCurrency, formatPercent, getValueColor, cn, formatLargeNumber } from "@/lib/utils";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { JurisdictionDisclaimer } from "@/components/JurisdictionDisclaimer";
import { PageHeader, SectionHeader } from "@/components/ui/GlassCard";
import type { CryptoAsset, CryptoCategory } from "@/types/api";

export default function CryptoPage() {
  return (
    <AuthGuard>
      <CryptoContent />
    </AuthGuard>
  );
}

function CryptoContent() {
  const { t } = useTranslation();
  const [category, setCategory] = useState<string | undefined>(undefined);
  const [searchQuery, setSearchQuery] = useState("");

  const { data: marketOverview, isLoading: overviewLoading, isError: overviewError } = useQuery({
    queryKey: ["crypto-overview"],
    queryFn: cryptoApi.marketOverview,
    staleTime: 60000,
    retry: 2,
  });

  const { data: topAssets, isLoading: assetsLoading, isError: assetsError } = useQuery({
    queryKey: ["crypto-top", category],
    queryFn: () => cryptoApi.top(20, category),
    staleTime: 60000,
    retry: 2,
  });

  const { data: categories } = useQuery({
    queryKey: ["crypto-categories"],
    queryFn: cryptoApi.categories,
    staleTime: 300000,
  });

  const filteredAssets = topAssets?.assets?.filter((asset: CryptoAsset) =>
    asset.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    asset.symbol.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <AuthenticatedLayout titleKey="crypto.title">
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="border-b border-border/50 bg-background/60 backdrop-blur-xl sticky top-0 z-40">
        <div className="container mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center space-x-4">
            <Link href="/dashboard" className="flex items-center space-x-2">
              <TrendUp size={24} weight="regular" className="text-primary" />
              <span className="font-bold">Strategy Investor</span>
            </Link>
            <span className="text-muted-foreground">/</span>
            <h1 className="font-semibold">{t("crypto.title")}</h1>
            <AIProfessorButton concept="Cryptocurrency Markets" context="Bitcoin, Ethereum, altcoins, market cap, DeFi, and crypto trading" />
          </div>
        </div>
      </header>

      <main className="container mx-auto px-4 py-8">
        <PageHeader
          title={t("crypto.title")}
          subtitle="Track cryptocurrency markets, top gainers, and portfolio insights"
        />

        {/* Jurisdiction disclaimer */}
        <JurisdictionDisclaimer type="investment_risk" variant="warning" className="mb-4" />

        {/* Error State */}
        {(overviewError || assetsError) && (
          <div className="mb-6 p-4 rounded-2xl glass-card border-red-500/30 flex items-start space-x-3">
            <Info size={20} className="text-red-500 mt-0.5 shrink-0" />
            <div>
              <p className="font-medium text-red-800 dark:text-red-300">Unable to load crypto data</p>
              <p className="text-sm text-red-600 dark:text-red-400 mt-1">
                Market data is temporarily unavailable. Please try again later.
              </p>
            </div>
          </div>
        )}

        {/* Market Overview */}
        <SectionHeader title="Market Overview" />
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8 stagger-in">
          <div className="glass-card rounded-2xl p-6">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-muted-foreground">Total Market Cap</span>
              <ChartBar size={16} weight="regular" className="text-muted-foreground" />
            </div>
            {overviewLoading ? (
              <CircleNotch size={20} weight="regular" className="shimmer" />
            ) : (
              <div className="text-2xl font-bold">
                {formatLargeNumber(marketOverview?.total_market_cap || 0)}
              </div>
            )}
          </div>

          <div className="glass-card rounded-2xl p-6">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-muted-foreground">24h Volume</span>
              <CurrencyDollar size={16} weight="regular" className="text-muted-foreground" />
            </div>
            {overviewLoading ? (
              <CircleNotch size={20} weight="regular" className="shimmer" />
            ) : (
              <div className="text-2xl font-bold">
                {formatLargeNumber(marketOverview?.total_volume_24h || 0)}
              </div>
            )}
          </div>

          <div className="glass-card rounded-2xl p-6">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-muted-foreground">BTC Dominance</span>
              <CurrencyBtc size={16} weight="regular" className="text-muted-foreground" />
            </div>
            {overviewLoading ? (
              <CircleNotch size={20} weight="regular" className="shimmer" />
            ) : (
              <div className="text-2xl font-bold">
                {marketOverview?.btc_dominance?.toFixed(1)}%
              </div>
            )}
          </div>

          <div className="glass-card rounded-2xl p-6">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-muted-foreground">ETH Dominance</span>
              <Coins size={16} weight="regular" className="text-muted-foreground" />
            </div>
            {overviewLoading ? (
              <CircleNotch size={20} weight="regular" className="shimmer" />
            ) : (
              <div className="text-2xl font-bold">
                {marketOverview?.eth_dominance?.toFixed(1)}%
              </div>
            )}
          </div>
        </div>

        {/* Top Movers */}
        {!overviewLoading && marketOverview && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8 stagger-in">
            <div className="glass-card rounded-2xl p-6">
              <h3 className="font-semibold mb-4 flex items-center">
                <ArrowUpRight size={20} weight="regular" className="text-green-500 mr-2" />
                Top Gainers (24h)
              </h3>
              <div className="space-y-3">
                {marketOverview.top_gainers?.map((asset: CryptoAsset) => (
                  <div key={asset.symbol} className="flex items-center justify-between">
                    <div>
                      <span className="font-medium">{asset.symbol}</span>
                      <span className="text-sm text-muted-foreground ml-2">{asset.name}</span>
                    </div>
                    <span className="text-green-500 font-medium">
                      {formatPercent(asset.change_24h ?? 0)}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="glass-card rounded-2xl p-6">
              <h3 className="font-semibold mb-4 flex items-center">
                <ArrowDownRight size={20} weight="regular" className="text-red-500 mr-2" />
                Top Losers (24h)
              </h3>
              <div className="space-y-3">
                {marketOverview.top_losers?.map((asset: CryptoAsset) => (
                  <div key={asset.symbol} className="flex items-center justify-between">
                    <div>
                      <span className="font-medium">{asset.symbol}</span>
                      <span className="text-sm text-muted-foreground ml-2">{asset.name}</span>
                    </div>
                    <span className="text-red-500 font-medium">
                      {formatPercent(asset.change_24h ?? 0)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Filters */}
        <div className="flex flex-col sm:flex-row gap-4 mb-6">
          <div className="relative flex-1">
            <MagnifyingGlass size={16} weight="regular" className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input
              type="text"
              placeholder="Search cryptocurrencies..."
              className="glass-input pl-10"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search cryptocurrencies"
            />
          </div>
          <select
            className="glass-input w-full sm:w-48"
            value={category || ""}
            onChange={(e) => setCategory(e.target.value || undefined)}
            aria-label="Filter by category"
          >
            <option value="">All Categories</option>
            {categories?.categories?.map((cat: CryptoCategory) => (
              <option key={cat.id} value={cat.id}>
                {cat.name}
              </option>
            ))}
          </select>
        </div>

        {/* Assets Table */}
        <div className="glass-card rounded-2xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="table">
              <thead className="table-header">
                <tr>
                  <th className="table-head">#</th>
                  <th className="table-head">Name</th>
                  <th className="table-head text-right">Price</th>
                  <th className="table-head text-right">24h Change</th>
                  <th className="table-head text-right">7d Change</th>
                  <th className="table-head text-right">Market Cap</th>
                  <th className="table-head text-right">Volume (24h)</th>
                </tr>
              </thead>
              <tbody className="table-body">
                {assetsLoading ? (
                  <tr>
                    <td colSpan={7} className="table-cell text-center py-12">
                      <CircleNotch size={24} weight="regular" className="shimmer mx-auto" />
                    </td>
                  </tr>
                ) : assetsError ? (
                  <tr>
                    <td colSpan={7} className="table-cell text-center py-12 text-muted-foreground">
                      <WarningCircle size={32} className="mx-auto mb-2 text-red-400" />
                      <p>Failed to load cryptocurrency data</p>
                      <p className="text-sm mt-1">Please refresh the page to try again</p>
                    </td>
                  </tr>
                ) : filteredAssets?.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="table-cell text-center py-12 text-muted-foreground">
                      No cryptocurrencies found
                    </td>
                  </tr>
                ) : (
                  filteredAssets?.map((asset: CryptoAsset, index: number) => (
                    <tr key={asset.symbol} className="table-row glass-table-row">
                      <td className="table-cell text-muted-foreground">{index + 1}</td>
                      <td className="table-cell">
                        <div className="flex items-center space-x-3">
                          <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center">
                            <span className="text-xs font-bold text-primary">
                              {asset.symbol.slice(0, 2)}
                            </span>
                          </div>
                          <div>
                            <div className="font-medium">{asset.name}</div>
                            <div className="text-sm text-muted-foreground">{asset.symbol}</div>
                          </div>
                        </div>
                      </td>
                      <td className="table-cell text-right font-mono">
                        {(asset.price_usd ?? asset.price ?? 0) < 1
                          ? `$${(asset.price_usd ?? asset.price ?? 0).toFixed(6)}`
                          : formatCurrency(asset.price_usd ?? asset.price ?? 0)}
                      </td>
                      <td className={cn("table-cell text-right", getValueColor(asset.change_24h ?? 0))}>
                        {formatPercent(asset.change_24h ?? 0)}
                      </td>
                      <td className={cn("table-cell text-right", getValueColor(asset.change_7d ?? 0))}>
                        {formatPercent(asset.change_7d ?? 0)}
                      </td>
                      <td className="table-cell text-right">
                        {formatLargeNumber(asset.market_cap ?? 0)}
                      </td>
                      <td className="table-cell text-right">
                        {formatLargeNumber(asset.volume_24h ?? 0)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Recommendations Link */}
        <div className="mt-8 glass-card rounded-2xl p-6">
          <div className="flex items-start space-x-4">
            <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center flex-shrink-0">
              <Wallet size={24} weight="regular" className="text-primary" />
            </div>
            <div className="flex-1">
              <h3 className="font-semibold mb-1">Get Portfolio Recommendations</h3>
              <p className="text-sm text-muted-foreground mb-4">
                Based on your risk tolerance, we can suggest an optimal crypto allocation.
              </p>
              <Link href="/crypto/recommendations" className="btn-accent">
                Get Recommendations
              </Link>
            </div>
          </div>
        </div>

        {/* Disclaimer */}
        <div className="mt-8 p-4 rounded-2xl glass-card flex items-start space-x-3">
          <Info size={20} weight="regular" className="text-muted-foreground flex-shrink-0 mt-0.5" />
          <p className="text-sm text-muted-foreground">
            <strong>Disclaimer:</strong> Cryptocurrency investments are highly volatile and risky.
            The information provided is for educational purposes only and should not be considered
            financial advice. Always do your own research and consult with a financial advisor
            before making investment decisions.
          </p>
        </div>
      </main>
    </div>
    </AuthenticatedLayout>
  );
}
