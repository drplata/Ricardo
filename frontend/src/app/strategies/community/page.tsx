"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import {
  ArrowLeft,
  Users,
  MagnifyingGlass,
  Lightning,
  ArrowRight,
  Star,
  Copy,
  Eye,
  Trophy,
} from "@phosphor-icons/react";
import { customStrategyApi, communityApi } from "@/lib/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { PageHeader } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";

const SORT_OPTIONS = [
  { value: "popular", label: "Most Popular" },
  { value: "recent", label: "Most Recent" },
  { value: "name", label: "Alphabetical" },
];

const CATEGORY_FILTERS = [
  "all", "value", "growth", "income", "momentum", "quality",
  "dividend", "defensive", "tech", "quantitative",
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

function StarRating({ rating, count }: { rating: number | null | undefined; count?: number }) {
  const stars = rating ?? 0;
  return (
    <div className="flex items-center gap-1">
      {[1, 2, 3, 4, 5].map((i) => (
        <Star
          key={i}
          size={12}
          weight={i <= Math.round(stars) ? "fill" : "regular"}
          className={i <= Math.round(stars) ? "text-amber-400" : "text-muted-foreground/30"}
        />
      ))}
      {count !== undefined && (
        <span className="ml-1 text-[10px] text-muted-foreground">
          ({count})
        </span>
      )}
    </div>
  );
}

export default function CommunityStrategiesPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [category, setCategory] = useState("all");
  const [sortBy, setSortBy] = useState("popular");
  const [copyingId, setCopyingId] = useState<number | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["community-strategies", category, sortBy],
    queryFn: () =>
      customStrategyApi.community(
        category === "all" ? undefined : category,
        sortBy
      ),
  });

  const copyMutation = useMutation({
    mutationFn: (strategyId: number) => communityApi.copyStrategy(strategyId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["community-strategies"] });
      queryClient.invalidateQueries({ queryKey: ["custom-strategies"] });
      setCopyingId(null);
    },
    onError: () => {
      setCopyingId(null);
    },
  });

  const handleCopy = (strategyId: number) => {
    setCopyingId(strategyId);
    copyMutation.mutate(strategyId);
  };

  const strategies = data?.strategies || [];

  return (
    <AuthenticatedLayout titleKey="community.title">
    <div className="min-h-screen bg-background">
      <div className="glass-card rounded-none border-x-0 border-t-0 px-6 py-4">
        <div className="mx-auto max-w-6xl">
          <Link href="/strategies" className="mb-3 flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors">
            <ArrowLeft size={16} /> Back to Strategies
          </Link>
          <PageHeader
            title={t("community.title")}
            actions={
              <>
                <Link
                  href="/strategies/leaderboard"
                  className="flex items-center gap-2 glass-card rounded-xl px-4 py-2 text-sm font-medium text-foreground hover:text-foreground transition-colors"
                >
                  <Trophy size={16} className="text-amber-400" /> Leaderboard
                </Link>
                <Link
                  href="/strategies/create"
                  className="btn-accent flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium"
                >
                  <Lightning size={16} /> Create Your Own
                </Link>
              </>
            }
          />
        </div>
      </div>

      <div className="mx-auto max-w-6xl px-6 py-6">
        {/* Filters */}
        <div className="mb-6 flex flex-wrap items-center gap-3">
          <div className="flex flex-wrap gap-1">
            {CATEGORY_FILTERS.map((c) => (
              <button
                key={c}
                onClick={() => setCategory(c)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition-colors ${
                  category === c ? "bg-primary text-primary-foreground" : "bg-muted/30 text-muted-foreground hover:bg-muted/50"
                }`}
              >
                {c}
              </button>
            ))}
          </div>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="ml-auto glass-input rounded-xl px-3 py-1.5 text-sm"
          >
            {SORT_OPTIONS.map((o) => (
              <option key={o.value} value={o.value} className="bg-card">
                {o.label}
              </option>
            ))}
          </select>
        </div>

        {/* Success toast */}
        {copyMutation.isSuccess && (
          <div className="mb-4 glass-badge-green rounded-xl p-3 text-sm">
            ✓ Strategy copied to your strategies!
          </div>
        )}

        {/* Strategy Grid */}
        {isLoading ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3 stagger-in">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="h-56 animate-pulse rounded-2xl glass-card" />
            ))}
          </div>
        ) : strategies.length === 0 ? (
          <div className="glass-card rounded-2xl p-12 text-center">
            <MagnifyingGlass size={48} className="mx-auto mb-4 text-muted-foreground" />
            <p className="text-lg text-foreground">No community strategies found</p>
            <p className="mt-1 text-sm text-muted-foreground">Be the first to publish one!</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3 stagger-in">
            {strategies.map((s) => {
              const riskLabel = RISK_LABEL[s.risk_level] || "Unknown";
              return (
                <div
                  key={s.id}
                  className="glass-card glass-card-hover rounded-2xl p-5 transition-all"
                >
                  <div className="flex items-start justify-between">
                    <Link
                      href={`/strategies/community/${s.id}`}
                      className="font-semibold hover:text-primary transition-colors"
                    >
                      {s.name}
                    </Link>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                        RISK_COLOR[riskLabel] || "glass-badge-muted"
                      }`}
                    >
                      {riskLabel}
                    </span>
                  </div>

                  {/* Rating */}
                  <div className="mt-1.5">
                    <StarRating rating={s.avg_rating} count={s.rating_count} />
                  </div>

                  <p className="mt-2 line-clamp-2 text-sm text-muted-foreground">
                    {s.description || "No description provided"}
                  </p>

                  <div className="mt-3 flex flex-wrap gap-2">
                    <span className="glass-badge-purple rounded-full px-2 py-0.5 text-[10px] capitalize">
                      {s.investment_category}
                    </span>
                    <span className="glass-badge-muted rounded-full px-2 py-0.5 text-[10px] capitalize">
                      {s.time_horizon}
                    </span>
                  </div>

                  {s.kpi_selections && s.kpi_selections.length > 0 && (
                    <div className="mt-3 space-y-1">
                      {s.kpi_selections.slice(0, 3).map((kpi, i) => (
                        <div key={i} className="text-xs text-muted-foreground">
                          • {kpi.kpi_name}{" "}
                          <span className="font-mono text-amber-400/80">
                            {kpi.operator} {kpi.threshold_value}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Stats row */}
                  <div className="mt-3 flex items-center gap-3 text-[10px] text-muted-foreground">
                    <span className="flex items-center gap-1">
                      <Eye size={10} /> {s.view_count || 0}
                    </span>
                    <span className="flex items-center gap-1">
                      <Copy size={10} /> {s.copy_count || 0}
                    </span>
                    <span className="flex items-center gap-1">
                      <Users size={10} /> {s.used_count || 0}
                    </span>
                  </div>

                  <div className="mt-3 flex items-center justify-between border-t border-border/50 pt-3">
                    <Link
                      href={`/strategies/creators/${s.author_username}`}
                      className="text-xs text-muted-foreground hover:text-primary transition-colors"
                    >
                      by <span className="font-medium">{s.author_username || "Anonymous"}</span>
                    </Link>
                    <div className="flex items-center gap-2">
                      <Link
                        href={`/strategies/community/${s.id}`}
                        className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
                      >
                        View <ArrowRight size={12} />
                      </Link>
                      <button
                        onClick={() => handleCopy(s.id)}
                        disabled={copyingId === s.id}
                        className="btn-accent flex items-center gap-1 rounded-lg px-2 py-1 text-xs disabled:opacity-50 transition-colors"
                      >
                        <Copy size={12} />
                        {copyingId === s.id ? "Copying..." : "Copy"}
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
    </AuthenticatedLayout>
  );
}
