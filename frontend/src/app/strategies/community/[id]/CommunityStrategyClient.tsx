"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  Star,
  Copy,
  Eye,
  Users,
  Clock,
  ChartLine,
  TrendUp,
  TrendDown,
  ShieldCheck,
} from "@phosphor-icons/react";
import { communityApi } from "@/lib/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { GlassCard, PageHeader, SectionHeader } from "@/components/ui/GlassCard";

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

function StarRatingInput({
  value,
  onChange,
}: {
  value: number;
  onChange: (v: number) => void;
}) {
  const [hover, setHover] = useState(0);
  return (
    <div className="flex items-center gap-1">
      {[1, 2, 3, 4, 5].map((i) => (
        <button
          key={i}
          type="button"
          onClick={() => onChange(i)}
          onMouseEnter={() => setHover(i)}
          onMouseLeave={() => setHover(0)}
          className="transition-transform hover:scale-110"
        >
          <Star
            size={24}
            weight={i <= (hover || value) ? "fill" : "regular"}
            className={i <= (hover || value) ? "text-amber-400" : "text-muted-foreground/30"}
          />
        </button>
      ))}
    </div>
  );
}

function StarRatingDisplay({ rating, count }: { rating: number | null | undefined; count?: number }) {
  const stars = rating ?? 0;
  return (
    <div className="flex items-center gap-1">
      {[1, 2, 3, 4, 5].map((i) => (
        <Star
          key={i}
          size={14}
          weight={i <= Math.round(stars) ? "fill" : "regular"}
          className={i <= Math.round(stars) ? "text-amber-400" : "text-muted-foreground/30"}
        />
      ))}
      {rating != null && (
        <span className="ml-1 text-sm font-medium text-foreground">{rating.toFixed(1)}</span>
      )}
      {count != null && (
        <span className="text-xs text-muted-foreground">({count} reviews)</span>
      )}
    </div>
  );
}

export default function CommunityStrategyClient() {
  const params = useParams();
  const router = useRouter();
  const queryClient = useQueryClient();
  const strategyId = Number(params.id);

  const [myRating, setMyRating] = useState(0);
  const [reviewText, setReviewText] = useState("");
  const [perfPeriod, setPerfPeriod] = useState("1Y");

  const { data: strategy, isLoading } = useQuery({
    queryKey: ["community-strategy", strategyId],
    queryFn: () => communityApi.getStrategy(strategyId),
    enabled: !!strategyId,
  });

  const { data: ratings } = useQuery({
    queryKey: ["community-strategy-ratings", strategyId],
    queryFn: () => communityApi.getRatings(strategyId),
    enabled: !!strategyId,
  });

  const { data: performance } = useQuery({
    queryKey: ["community-strategy-perf", strategyId, perfPeriod],
    queryFn: () => communityApi.getPerformance(strategyId, perfPeriod),
    enabled: !!strategyId,
  });

  const copyMutation = useMutation({
    mutationFn: () => communityApi.copyStrategy(strategyId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["community-strategy"] });
    },
  });

  const rateMutation = useMutation({
    mutationFn: () => communityApi.rateStrategy(strategyId, myRating, reviewText || undefined),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["community-strategy-ratings"] });
      queryClient.invalidateQueries({ queryKey: ["community-strategy"] });
      setMyRating(0);
      setReviewText("");
    },
  });

  if (isLoading) {
    return (
      <AuthenticatedLayout titleKey="community.title">
        <div className="min-h-screen bg-background p-6">
          <div className="mx-auto max-w-4xl animate-pulse space-y-6 stagger-in">
            <div className="h-8 w-64 rounded-2xl glass-card" />
            <div className="h-48 rounded-2xl glass-card" />
            <div className="h-64 rounded-2xl glass-card" />
          </div>
        </div>
      </AuthenticatedLayout>
    );
  }

  if (!strategy) {
    return (
      <AuthenticatedLayout titleKey="community.title">
        <div className="min-h-screen bg-background p-6 text-center">
          <p className="text-lg text-muted-foreground">Strategy not found</p>
          <Link href="/strategies/community" className="mt-4 text-primary hover:underline">
            ← Back to Community
          </Link>
        </div>
      </AuthenticatedLayout>
    );
  }

  const riskLabel = RISK_LABEL[strategy.risk_level] || "Unknown";
  const riskColor = RISK_COLOR[riskLabel] || "glass-badge-muted";

  return (
    <AuthenticatedLayout titleKey="community.title">
      <div className="min-h-screen bg-background">
        {/* Header */}
        <div className="glass-card rounded-none border-x-0 border-t-0 px-6 py-4">
          <div className="mx-auto max-w-4xl">
            <Link
              href="/strategies/community"
              className="mb-3 flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors"
            >
              <ArrowLeft size={16} /> Back to Community
            </Link>
            <div className="flex items-start justify-between">
              <div>
                <h1 className="text-2xl font-heading font-bold text-foreground">{strategy.name}</h1>
                <div className="mt-2 flex items-center gap-4">
                  <StarRatingDisplay
                    rating={strategy.avg_rating}
                    count={strategy.rating_count}
                  />
                  <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${riskColor}`}>
                    {riskLabel} Risk
                  </span>
                </div>
              </div>
              <button
                onClick={() => copyMutation.mutate()}
                disabled={copyMutation.isPending}
                className="btn-accent flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-medium disabled:opacity-50 transition-colors"
              >
                <Copy size={16} />
                {copyMutation.isPending ? "Copying..." : copyMutation.isSuccess ? "Copied!" : "Copy to My Strategies"}
              </button>
            </div>
          </div>
        </div>

        <div className="mx-auto max-w-4xl px-6 py-6 space-y-6">
          {/* Strategy Info */}
          <div className="glass-card rounded-2xl p-6">
            <p className="text-sm text-muted-foreground">{strategy.description || "No description provided"}</p>

            <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div>
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Category</p>
                <p className="text-sm font-medium capitalize">{strategy.investment_category}</p>
              </div>
              <div>
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Horizon</p>
                <p className="text-sm font-medium capitalize">{strategy.time_horizon}</p>
              </div>
              <div>
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Creator</p>
                <Link
                  href={`/strategies/creators/${strategy.author_username}`}
                  className="text-sm font-medium text-primary hover:underline"
                >
                  {strategy.author_username}
                </Link>
              </div>
              <div>
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Published</p>
                <p className="text-sm font-medium">
                  {strategy.published_at
                    ? new Date(strategy.published_at).toLocaleDateString()
                    : "N/A"}
                </p>
              </div>
            </div>

            {/* Stats */}
            <div className="mt-4 flex items-center gap-6 border-t border-border/50 pt-4 text-xs text-muted-foreground">
              <span className="flex items-center gap-1"><Eye size={14} /> {strategy.view_count || 0} views</span>
              <span className="flex items-center gap-1"><Copy size={14} /> {strategy.copy_count || 0} copies</span>
              <span className="flex items-center gap-1"><Users size={14} /> {strategy.used_count || 0} users</span>
            </div>
          </div>

          {/* KPI Selections */}
          {strategy.kpi_selections && strategy.kpi_selections.length > 0 && (
            <div className="glass-card rounded-2xl p-6">
              <h2 className="mb-4 text-lg font-semibold flex items-center gap-2 text-foreground">
                <ShieldCheck size={20} className="text-primary" /> KPI Criteria
              </h2>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {strategy.kpi_selections.map((kpi, i) => (
                  <div
                    key={i}
                    className="flex items-center justify-between rounded-xl glass-card p-3"
                  >
                    <div>
                      <p className="text-sm font-medium">{kpi.kpi_name}</p>
                      <p className="text-[10px] text-muted-foreground">Priority {String(kpi.priority ?? '')}</p>
                    </div>
                    <span className="font-mono text-sm text-amber-400">
                      {kpi.operator} {kpi.threshold_value}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Performance */}
          <div className="glass-card rounded-2xl p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold flex items-center gap-2 text-foreground">
                <ChartLine size={20} className="text-primary" /> Performance
              </h2>
              <div className="flex gap-1">
                {["1M", "3M", "6M", "1Y", "ALL"].map((p) => (
                  <button
                    key={p}
                    onClick={() => setPerfPeriod(p)}
                    className={`rounded px-2 py-1 text-xs font-medium transition-colors ${
                      perfPeriod === p ? "bg-primary text-primary-foreground" : "bg-muted/50 text-muted-foreground hover:bg-muted"
                    }`}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>

            {performance && performance.total_return_pct != null ? (
              <div className="grid grid-cols-3 gap-4 stagger-in">
                <div className="rounded-2xl glass-card p-4 text-center">
                  <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Return</p>
                  <p className={`mt-1 text-xl font-bold ${(performance.total_return_pct || 0) >= 0 ? "text-green-400" : "text-red-400"}`}>
                    {(performance.total_return_pct || 0) >= 0 ? "+" : ""}
                    {performance.total_return_pct?.toFixed(2)}%
                  </p>
                </div>
                <div className="rounded-2xl glass-card p-4 text-center">
                  <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Sharpe Ratio</p>
                  <p className="mt-1 text-xl font-bold text-foreground">{performance.sharpe_ratio?.toFixed(2) ?? "N/A"}</p>
                </div>
                <div className="rounded-2xl glass-card p-4 text-center">
                  <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Max Drawdown</p>
                  <p className="mt-1 text-xl font-bold text-red-400">
                    {performance.max_drawdown_pct?.toFixed(2) ?? "N/A"}%
                  </p>
                </div>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No performance data available yet.</p>
            )}
          </div>

          {/* Leave a Review */}
          <div className="glass-card rounded-2xl p-6">
            <h2 className="mb-4 text-lg font-semibold flex items-center gap-2 text-foreground">
              <Star size={20} className="text-amber-400" /> Leave a Review
            </h2>
            <div className="space-y-3">
              <StarRatingInput value={myRating} onChange={setMyRating} />
              <textarea
                value={reviewText}
                onChange={(e) => setReviewText(e.target.value)}
                placeholder="Write your review (optional)..."
                maxLength={500}
                rows={3}
                className="w-full glass-input rounded-xl px-3 py-2 text-sm"
              />
              <button
                onClick={() => rateMutation.mutate()}
                disabled={myRating === 0 || rateMutation.isPending}
                className="btn-accent rounded-xl px-4 py-2 text-sm font-medium disabled:opacity-50 transition-colors"
              >
                {rateMutation.isPending ? "Submitting..." : "Submit Review"}
              </button>
              {rateMutation.isSuccess && (
                <p className="text-sm text-green-400">✓ Review submitted!</p>
              )}
            </div>
          </div>

          {/* Reviews */}
          <div className="glass-card rounded-2xl p-6">
            <h2 className="mb-4 text-lg font-semibold text-foreground">
              Reviews ({ratings?.total || 0})
            </h2>
            {ratings && ratings.ratings.length > 0 ? (
              <div className="space-y-4">
                {ratings.ratings.map((r) => (
                  <div key={r.id} className="border-b border-border/30 pb-4 last:border-0">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium">{r.username}</span>
                        <div className="flex items-center gap-0.5">
                          {[1, 2, 3, 4, 5].map((i) => (
                            <Star
                              key={i}
                              size={10}
                              weight={i <= r.stars ? "fill" : "regular"}
                              className={i <= r.stars ? "text-amber-400" : "text-muted-foreground/30"}
                            />
                          ))}
                        </div>
                      </div>
                      <span className="text-[10px] text-muted-foreground">
                        {new Date(r.created_at).toLocaleDateString()}
                      </span>
                    </div>
                    {r.review_text && (
                      <p className="mt-1 text-sm text-muted-foreground">{r.review_text}</p>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No reviews yet. Be the first!</p>
            )}
          </div>
        </div>
      </div>
    </AuthenticatedLayout>
  );
}
