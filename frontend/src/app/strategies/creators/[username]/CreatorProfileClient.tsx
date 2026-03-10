"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  User,
  Star,
  Copy,
  Eye,
  Users,
  CalendarBlank,
} from "@phosphor-icons/react";
import { communityApi } from "@/lib/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { GlassCard } from "@/components/ui/GlassCard";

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

export default function CreatorProfileClient() {
  const params = useParams();
  const username = params.username as string;

  const { data: profile, isLoading } = useQuery({
    queryKey: ["creator-profile", username],
    queryFn: () => communityApi.getCreatorProfile(username),
    enabled: !!username,
  });

  if (isLoading) {
    return (
      <AuthenticatedLayout titleKey="community.title">
        <div className="min-h-screen bg-background p-6">
          <div className="mx-auto max-w-4xl animate-pulse space-y-6">
            <div className="h-32 rounded-2xl glass-card" />
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="h-48 rounded-2xl glass-card" />
              <div className="h-48 rounded-2xl glass-card" />
            </div>
          </div>
        </div>
      </AuthenticatedLayout>
    );
  }

  if (!profile) {
    return (
      <AuthenticatedLayout titleKey="community.title">
        <div className="min-h-screen bg-background p-6 text-center">
          <p className="text-lg text-muted-foreground">Creator not found</p>
          <Link href="/strategies/community" className="mt-4 inline-block text-primary hover:underline">
            ← Back to Community
          </Link>
        </div>
      </AuthenticatedLayout>
    );
  }

  return (
    <AuthenticatedLayout titleKey="community.title">
      <div className="min-h-screen bg-background">
        <div className="border-b border-border bg-background/80 backdrop-blur-sm px-6 py-4">
          <div className="mx-auto max-w-4xl">
            <Link
              href="/strategies/community"
              className="mb-3 flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors"
            >
              <ArrowLeft size={16} /> Back to Community
            </Link>
          </div>
        </div>

        <div className="mx-auto max-w-4xl px-6 py-6 space-y-6">
          {/* Profile Header */}
          <GlassCard className="p-6" hoverGlow={false}>
            <div className="flex items-start gap-4">
              <div className="flex h-16 w-16 items-center justify-center rounded-full bg-primary/20">
                <User size={32} className="text-primary" />
              </div>
              <div className="flex-1">
                <h1 className="text-2xl font-bold text-foreground">{profile.username}</h1>
                {profile.member_since && (
                  <p className="mt-1 flex items-center gap-1 text-sm text-muted-foreground">
                    <CalendarBlank size={14} /> Member since{" "}
                    {new Date(profile.member_since).toLocaleDateString()}
                  </p>
                )}
                {profile.avg_rating != null && (
                  <div className="mt-2 flex items-center gap-1">
                    {[1, 2, 3, 4, 5].map((i) => (
                      <Star
                        key={i}
                        size={14}
                        weight={i <= Math.round(profile.avg_rating!) ? "fill" : "regular"}
                        className={i <= Math.round(profile.avg_rating!) ? "text-amber-400" : "text-muted-foreground/30"}
                      />
                    ))}
                    <span className="ml-1 text-sm font-medium">{profile.avg_rating.toFixed(1)}</span>
                    <span className="text-xs text-muted-foreground">avg across strategies</span>
                  </div>
                )}
              </div>
            </div>

            {/* Stats */}
            <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4 stagger-in">
              <div className="rounded-2xl glass-card p-3 text-center">
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Strategies</p>
                <p className="mt-1 text-xl font-bold text-foreground">{profile.strategy_count}</p>
              </div>
              <div className="rounded-2xl glass-card p-3 text-center">
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Total Copies</p>
                <p className="mt-1 text-xl font-bold text-foreground">{profile.total_copies}</p>
              </div>
              <div className="rounded-2xl glass-card p-3 text-center">
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Total Views</p>
                <p className="mt-1 text-xl font-bold text-foreground">{profile.total_views}</p>
              </div>
              <div className="rounded-2xl glass-card p-3 text-center">
                <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Avg Rating</p>
                <p className="mt-1 text-xl font-bold text-foreground">{profile.avg_rating?.toFixed(1) ?? "—"}</p>
              </div>
            </div>
          </GlassCard>

          {/* Published Strategies */}
          <div>
            <h2 className="mb-4 text-lg font-semibold">Published Strategies</h2>
            {profile.strategies.length === 0 ? (
              <p className="text-sm text-muted-foreground">No published strategies yet.</p>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 stagger-in">
                {profile.strategies.map((s) => {
                  const riskLabel = RISK_LABEL[s.risk_level] || "Unknown";
                  return (
                    <GlassCard
                      key={s.id}
                      href={`/strategies/community/${s.id}`}
                      className="p-5"
                    >
                      <div className="flex items-start justify-between">
                        <h3 className="font-semibold text-foreground">{s.name}</h3>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${RISK_COLOR[riskLabel] || "glass-badge-muted"}`}
                        >
                          {riskLabel}
                        </span>
                      </div>

                      {s.avg_rating != null && (
                        <div className="mt-1 flex items-center gap-1">
                          {[1, 2, 3, 4, 5].map((i) => (
                            <Star
                              key={i}
                              size={10}
                              weight={i <= Math.round(s.avg_rating!) ? "fill" : "regular"}
                              className={i <= Math.round(s.avg_rating!) ? "text-amber-400" : "text-muted-foreground/30"}
                            />
                          ))}
                          <span className="ml-1 text-[10px] text-muted-foreground">({s.rating_count})</span>
                        </div>
                      )}

                      <p className="mt-2 line-clamp-2 text-sm text-muted-foreground">
                        {s.description || "No description"}
                      </p>

                      <div className="mt-3 flex items-center gap-3 text-[10px] text-muted-foreground">
                        <span className="flex items-center gap-1"><Eye size={10} /> {s.view_count || 0}</span>
                        <span className="flex items-center gap-1"><Copy size={10} /> {s.copy_count || 0}</span>
                        <span className="glass-badge-purple text-[10px] capitalize">{s.investment_category}</span>
                      </div>
                    </GlassCard>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </AuthenticatedLayout>
  );
}
