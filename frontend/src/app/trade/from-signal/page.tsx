"use client";

import { useState, useEffect, useMemo, Suspense } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { useQuery, useMutation } from "@tanstack/react-query";
import {
  Megaphone,
  TrendUp,
  TrendDown,
  Minus,
  Users,
  Clock,
  PaperPlaneTilt,
  CircleNotch,
  Check,
  Warning,
  LinkBreak,
} from "@phosphor-icons/react";
import type { Icon as PhosphorIcon } from "@phosphor-icons/react";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useAuthStore, signalsApi } from "@/lib/api";
import type { CommunitySignal } from "@/lib/api";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { GlassCard } from "@/components/ui/GlassCard";

// ── Helpers ──────────────────────────────────────────────────────────────────
const ACTION_STYLES: Record<string, { bg: string; text: string; icon: PhosphorIcon }> = {
  BUY: { bg: "bg-green-500/20", text: "text-green-400", icon: TrendUp },
  SELL: { bg: "bg-red-500/20", text: "text-red-400", icon: TrendDown },
  HOLD: { bg: "bg-amber-500/20", text: "text-amber-400", icon: Minus },
};

function getActionStyle(action: string) {
  return ACTION_STYLES[action.toUpperCase()] ?? { bg: "bg-amber-500/20", text: "text-amber-400", icon: Minus };
}

function timeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60_000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

function expiresIn(dateStr: string): string {
  const diff = new Date(dateStr).getTime() - Date.now();
  if (diff <= 0) return "expired";
  const hours = Math.floor(diff / 3_600_000);
  if (hours < 1) {
    const mins = Math.floor(diff / 60_000);
    return `${mins}m left`;
  }
  if (hours < 24) return `${hours}h left`;
  const days = Math.floor(hours / 24);
  return `${days}d left`;
}

// ═════════════════════════════════════════════════════════════════════════════
// Page Component
// ═════════════════════════════════════════════════════════════════════════════
export default function FromSignalPage() {
  return (
    <Suspense fallback={
      <AuthenticatedLayout>
        <div className="flex min-h-screen items-center justify-center">
          <CircleNotch size={32} className="animate-spin text-primary" />
        </div>
      </AuthenticatedLayout>
    }>
      <FromSignalContent />
    </Suspense>
  );
}

function FromSignalContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token");
  const { isAuthenticated } = useAuthStore();
  const { t } = useTranslation();

  const [followForm, setFollowForm] = useState({ shares_traded: "", execution_price: "" });
  const [followed, setFollowed] = useState(false);
  const [expired, setExpired] = useState(false);

  // Redirect if no token
  useEffect(() => {
    if (!token) {
      router.replace("/signals");
    }
  }, [token, router]);

  // Fetch signal by deep-link token
  const signalQuery = useQuery({
    queryKey: ["signal-by-token", token],
    queryFn: () => signalsApi.getByToken(token!),
    enabled: !!token && isAuthenticated,
    retry: (failureCount, error: unknown) => {
      // Don't retry on 410 Gone (expired)
      if (error && typeof error === "object" && "response" in error) {
        const axiosErr = error as { response?: { status?: number } };
        if (axiosErr.response?.status === 410) return false;
      }
      return failureCount < 2;
    },
  });

  // Detect expired signal from error
  useEffect(() => {
    if (signalQuery.isError) {
      const err = signalQuery.error as { response?: { status?: number } } | undefined;
      if (err?.response?.status === 410) {
        setExpired(true);
      }
    }
  }, [signalQuery.isError, signalQuery.error]);

  const signal = signalQuery.data?.signal;

  // Follow mutation
  const followMutation = useMutation({
    mutationFn: () =>
      signalsApi.follow(signal!.id, {
        shares_traded: followForm.shares_traded ? Number(followForm.shares_traded) : undefined,
        execution_price: followForm.execution_price ? Number(followForm.execution_price) : undefined,
      }),
    onSuccess: () => {
      setFollowed(true);
      // After a brief delay, redirect to analysis page
      setTimeout(() => {
        router.push(`/analysis?symbol=${signal!.ticker}`);
      }, 1500);
    },
  });

  // ── No token → will redirect ──────────────────────────────────────────────
  if (!token) return null;

  return (
    <AuthenticatedLayout>
      <div className="mx-auto max-w-xl px-4 py-12">
        {/* ── Loading ─────────────────────────────────────────────────── */}
        {signalQuery.isLoading && (
          <div className="flex flex-col items-center py-20">
            <CircleNotch size={40} className="animate-spin text-primary" />
            <p className="mt-4 text-sm text-muted-foreground">Loading signal…</p>
          </div>
        )}

        {/* ── Expired ─────────────────────────────────────────────────── */}
        {expired && (
          <GlassCard hoverGlow={false} className="flex flex-col items-center py-16 text-center">
            <LinkBreak size={56} weight="duotone" className="mb-4 text-amber-400" />
            <h2 className="text-xl font-bold text-foreground">This signal has expired</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              The signal you&apos;re looking for is no longer active.
            </p>
            <button
              onClick={() => router.push("/signals")}
              className="btn-accent mt-6 px-6 py-2.5 text-sm font-semibold"
            >
              Browse Signals
            </button>
          </GlassCard>
        )}

        {/* ── Error (non-expired) ─────────────────────────────────────── */}
        {signalQuery.isError && !expired && (
          <GlassCard hoverGlow={false} className="flex flex-col items-center py-16 text-center">
            <Warning size={56} weight="duotone" className="mb-4 text-red-400" />
            <h2 className="text-xl font-bold text-foreground">Signal not found</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              We couldn&apos;t find this signal. It may have been removed.
            </p>
            <button
              onClick={() => router.push("/signals")}
              className="btn-accent mt-6 px-6 py-2.5 text-sm font-semibold"
            >
              Browse Signals
            </button>
          </GlassCard>
        )}

        {/* ── Signal loaded ───────────────────────────────────────────── */}
        {signal && !expired && (
          <GlassCard hoverGlow={false} className="p-6">
            {/* Header */}
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Megaphone size={16} className="text-primary" />
              Community Signal
            </div>

            <div className="mt-4 flex items-center gap-4">
              <span className="text-4xl font-bold text-foreground">{signal.ticker}</span>
              {(() => {
                const style = getActionStyle(signal.action);
                const Icon = style.icon;
                const badgeClass =
                  signal.action.toUpperCase() === "BUY"
                    ? "glass-badge-green"
                    : signal.action.toUpperCase() === "SELL"
                      ? "glass-badge-red"
                      : "glass-badge-amber";
                return (
                  <span className={cn(badgeClass, "inline-flex items-center gap-1.5 text-sm font-semibold uppercase")}>
                    <Icon size={18} weight="bold" />
                    {signal.action}
                  </span>
                );
              })()}
            </div>

            {/* Details */}
            <div className="mt-4 space-y-3">
              {signal.allocation_pct != null && (
                <div className="flex items-center justify-between rounded-xl glass-card px-4 py-2.5">
                  <span className="text-sm text-muted-foreground">Allocation</span>
                  <span className="text-sm font-semibold text-primary">{signal.allocation_pct}%</span>
                </div>
              )}

              {signal.rationale && (
                <div className="rounded-xl glass-card p-4">
                  <p className="text-sm leading-relaxed text-foreground/80">{signal.rationale}</p>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
                {signal.leader_name && (
                  <span className="flex items-center gap-1">
                    <Users size={14} /> {signal.leader_name}
                  </span>
                )}
                <span className="flex items-center gap-1">
                  <Clock size={14} /> {timeAgo(signal.created_at)}
                </span>
                <span className="flex items-center gap-1">
                  <Clock size={14} weight="duotone" /> {expiresIn(signal.expires_at)}
                </span>
              </div>
            </div>

            {/* Follow & Trade */}
            {!followed ? (
              <div className="mt-6 space-y-4 border-t border-border pt-5">
                <h3 className="text-sm font-semibold text-foreground">Follow & Trade</h3>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs text-muted-foreground">Shares Traded</label>
                    <input
                      type="number"
                      min="0"
                      value={followForm.shares_traded}
                      onChange={(e) => setFollowForm((f) => ({ ...f, shares_traded: e.target.value }))}
                      placeholder="Optional"
                      className="glass-input w-full"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-muted-foreground">Execution Price</label>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={followForm.execution_price}
                      onChange={(e) => setFollowForm((f) => ({ ...f, execution_price: e.target.value }))}
                      placeholder="Optional"
                      className="glass-input w-full"
                    />
                  </div>
                </div>

                <button
                  onClick={() => followMutation.mutate()}
                  disabled={followMutation.isPending}
                  className="btn-accent flex w-full items-center justify-center gap-2 py-3 disabled:opacity-50"
                >
                  {followMutation.isPending ? (
                    <CircleNotch size={18} className="animate-spin" />
                  ) : (
                    <PaperPlaneTilt size={18} />
                  )}
                  Follow &amp; Trade
                </button>

                {followMutation.isError && (
                  <p className="text-xs text-red-400">Failed to follow signal. Please try again.</p>
                )}
              </div>
            ) : (
              <div className="mt-6 flex items-center gap-2 rounded-2xl glass-badge-green p-4 text-sm">
                <Check size={18} weight="bold" />
                Signal followed! Redirecting to analysis…
              </div>
            )}
          </GlassCard>
        )}
      </div>
    </AuthenticatedLayout>
  );
}
