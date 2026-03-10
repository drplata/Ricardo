"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  ArrowLeft,
  Trophy,
  Eye,
  Copy,
  Star,
  User,
  ChartLineUp,
  FunnelSimple,
} from "@phosphor-icons/react";
import { communityApi } from "@/lib/api";
import { LeaderboardEntry } from "@/types/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { PageHeader } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";

const SORT_OPTIONS = [
  { value: "returns", label: "Highest Returns", icon: <ChartLineUp size={14} /> },
  { value: "sharpe", label: "Best Risk-Adjusted", icon: <FunnelSimple size={14} /> },
  { value: "most_copied", label: "Most Copied", icon: <Copy size={14} /> },
  { value: "most_viewed", label: "Most Viewed", icon: <Eye size={14} /> },
] as const;

const PERIOD_OPTIONS = [
  { value: "1M", label: "1 Month" },
  { value: "3M", label: "3 Months" },
  { value: "6M", label: "6 Months" },
  { value: "1Y", label: "1 Year" },
  { value: "ALL", label: "All Time" },
] as const;

const CATEGORY_OPTIONS = [
  { value: "", label: "All Categories" },
  { value: "stocks", label: "Stocks" },
  { value: "etfs", label: "ETFs" },
  { value: "crypto", label: "Crypto" },
  { value: "bonds", label: "Bonds" },
  { value: "options", label: "Options" },
];

const RISK_LABEL: Record<number, string> = {
  1: "Very Low", 2: "Very Low", 3: "Low", 4: "Low",
  5: "Moderate", 6: "Moderate", 7: "High", 8: "High",
  9: "Very High", 10: "Very High",
};

const RISK_COLOR: Record<string, string> = {
  "Very Low": "glass-badge-green",
  Low: "glass-badge-green",
  Moderate: "glass-badge-amber",
  High: "glass-badge-red",
  "Very High": "glass-badge-red",
};

export default function LeaderboardPage() {
  const [sort, setSort] = useState<string>("returns");
  const [period, setPeriod] = useState<string>("ALL");
  const [category, setCategory] = useState<string>("");
  const { t } = useTranslation();

  const { data, isLoading } = useQuery({
    queryKey: ["leaderboard", sort, period, category],
    queryFn: () =>
      communityApi.getLeaderboard(
        sort,
        period,
        category || undefined,
      ),
  });

  const entries = data?.leaderboard ?? [];

  return (
    <AuthenticatedLayout titleKey="community.title">
      <div className="min-h-screen bg-background">
        {/* Header */}
        <div className="glass-card rounded-none border-x-0 border-t-0 px-6 py-4">
          <div className="mx-auto max-w-5xl">
            <Link
              href="/strategies/community"
              className="mb-3 flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors"
            >
              <ArrowLeft size={16} /> {t("community.back")}
            </Link>
            <PageHeader
              title={t("leaderboard.title")}
              subtitle={t("leaderboard.subtitle")}
              className="mb-0"
            />
          </div>
        </div>

        <div className="mx-auto max-w-5xl px-6 py-6 space-y-6">
          {/* Filters */}
          <div className="flex flex-wrap gap-3">
            {/* Sort */}
            <div className="flex flex-wrap gap-1 rounded-xl glass-card p-1">
              {SORT_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  onClick={() => setSort(opt.value)}
                  className={`flex items-center gap-1 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                    sort === opt.value
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {opt.icon} {opt.label}
                </button>
              ))}
            </div>

            {/* Period */}
            <div className="flex gap-1 rounded-xl glass-card p-1">
              {PERIOD_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  onClick={() => setPeriod(opt.value)}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                    period === opt.value
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            {/* Category */}
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="glass-input rounded-xl px-3 py-1.5 text-xs"
            >
              {CATEGORY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Table */}
          {isLoading ? (
            <div className="animate-pulse space-y-3 stagger-in">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="h-16 rounded-2xl glass-card" />
              ))}
            </div>
          ) : entries.length === 0 ? (
            <div className="glass-card rounded-2xl p-12 text-center">
              <Trophy size={40} className="mx-auto text-muted-foreground/30" />
              <p className="mt-3 text-muted-foreground">No strategies found</p>
            </div>
          ) : (
            <div className="overflow-hidden rounded-2xl glass-card">
              {/* Table header */}
              <div className="hidden md:grid md:grid-cols-12 gap-4 bg-white/5 px-5 py-3 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                <div className="col-span-1">#</div>
                <div className="col-span-4">{t("leaderboard.strategy")}</div>
                <div className="col-span-2 text-right">{t("leaderboard.return")}</div>
                <div className="col-span-1 text-right">{t("leaderboard.sharpe")}</div>
                <div className="col-span-1 text-right">{t("leaderboard.rating")}</div>
                <div className="col-span-1 text-right">{t("leaderboard.copies")}</div>
                <div className="col-span-2 text-right">{t("leaderboard.creator")}</div>
              </div>

              {entries.map((entry: LeaderboardEntry, idx: number) => {
                const riskLabel = RISK_LABEL[entry.risk_level] || "";
                const returnPct = entry.return_pct;
                const isPositive = returnPct != null && returnPct >= 0;

                return (
                  <Link
                    key={entry.id}
                    href={`/strategies/community/${entry.id}`}
                    className="grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-4 items-center border-t border-border px-5 py-4 glass-table-row transition-colors"
                  >
                    {/* Rank */}
                    <div className="col-span-1">
                      <span
                        className={`inline-flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold ${
                          idx === 0
                            ? "bg-amber-500/20 text-amber-400"
                            : idx === 1
                            ? "bg-muted text-muted-foreground"
                            : idx === 2
                            ? "bg-orange-500/20 text-orange-400"
                            : "bg-muted/30 text-muted-foreground"
                        }`}
                      >
                        {entry.rank || idx + 1}
                      </span>
                    </div>

                    {/* Strategy info */}
                    <div className="col-span-4">
                      <p className="font-semibold text-sm">{entry.name}</p>
                      <div className="mt-0.5 flex items-center gap-2 text-[10px] text-muted-foreground">
                        <span className={`rounded-full px-2 py-0.5 ${RISK_COLOR[riskLabel] || "glass-badge-muted"}`}>
                          {riskLabel}
                        </span>
                        <span className="glass-badge-purple rounded-full px-2 py-0.5 capitalize">
                          {entry.investment_category}
                        </span>
                      </div>
                    </div>

                    {/* Return */}
                    <div className="col-span-2 text-right">
                      {returnPct != null ? (
                        <span
                          className={`text-sm font-bold ${isPositive ? "text-green-400" : "text-red-400"}`}
                        >
                          {isPositive ? "+" : ""}{returnPct.toFixed(2)}%
                        </span>
                      ) : (
                        <span className="text-xs text-muted-foreground">—</span>
                      )}
                    </div>

                    {/* Sharpe */}
                    <div className="col-span-1 text-right text-sm">
                      {entry.sharpe_ratio != null ? entry.sharpe_ratio.toFixed(2) : "—"}
                    </div>

                    {/* Rating */}
                    <div className="col-span-1 text-right">
                      {entry.avg_rating != null ? (
                        <span className="flex items-center justify-end gap-0.5 text-sm">
                          <Star size={12} weight="fill" className="text-amber-400" />
                          {entry.avg_rating.toFixed(1)}
                        </span>
                      ) : (
                        <span className="text-xs text-muted-foreground">—</span>
                      )}
                    </div>

                    {/* Copies */}
                    <div className="col-span-1 text-right text-sm">
                      {entry.copy_count || 0}
                    </div>

                    {/* Creator */}
                    <div className="col-span-2 text-right">
                      {entry.author_username ? (
                        <span className="flex items-center justify-end gap-1 text-xs text-muted-foreground">
                          <User size={12} />
                          {entry.author_username}
                        </span>
                      ) : (
                        <span className="text-xs text-muted-foreground">—</span>
                      )}
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </AuthenticatedLayout>
  );
}
