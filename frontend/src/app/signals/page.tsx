"use client";

import { useState, useMemo, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Megaphone,
  ShareNetwork,
  ChatCircle,
  Copy,
  PaperPlaneTilt,
  TrendUp,
  TrendDown,
  Minus,
  Users,
  Clock,
  Eye,
  Plus,
  X,
  CircleNotch,
  Check,
  CaretDown,
  MagnifyingGlass,
  FunnelSimple,
  WhatsappLogo,
} from "@phosphor-icons/react";
import type { Icon as PhosphorIcon } from "@phosphor-icons/react";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useAuthStore, signalsApi } from "@/lib/api";
import type { CommunitySignal } from "@/lib/api";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import Link from "next/link";
import { TickerSearch } from "@/components/TickerSearch";

// ── Types ────────────────────────────────────────────────────────────────────
type MainTab = "feed" | "my";
type MySubTab = "created" | "followed";

// ── Helpers ──────────────────────────────────────────────────────────────────
const ACTION_STYLES: Record<string, { badge: string; text: string; icon: PhosphorIcon }> = {
  BUY: { badge: "glass-badge-green", text: "text-green-500", icon: TrendUp },
  SELL: { badge: "glass-badge-red", text: "text-red-500", icon: TrendDown },
  HOLD: { badge: "glass-badge-amber", text: "text-amber-500", icon: Minus },
};

function getActionStyle(action: string): { badge: string; text: string; icon: PhosphorIcon } {
  return ACTION_STYLES[(action ?? "HOLD").toUpperCase()] ?? ACTION_STYLES.HOLD!;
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

// ── Action Badge ─────────────────────────────────────────────────────────────
function ActionBadge({ action }: { action: string }) {
  const style = getActionStyle(action);
  const Icon = style.icon;
  return (
    <span className={cn(style.badge, "uppercase")}>
      <Icon size={14} weight="bold" />
      {action}
    </span>
  );
}

// ── Signal Card ──────────────────────────────────────────────────────────────
function SignalCard({ signal, onClick }: { signal: CommunitySignal; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="w-full text-left glass-card rounded-xl p-4 transition glass-card-hover focus:outline-none focus:ring-2 focus:ring-primary/40"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="text-2xl font-bold">{signal.ticker}</span>
          <ActionBadge action={signal.action} />
        </div>
        {signal.allocation_pct != null && (
          <span className="whitespace-nowrap rounded-md bg-primary/10 px-2 py-0.5 text-xs text-primary">
            {signal.allocation_pct}%
          </span>
        )}
      </div>

      {signal.rationale && (
        <p className="mt-2 line-clamp-2 text-sm text-muted-foreground">{signal.rationale}</p>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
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
        {signal.follow_count != null && signal.follow_count > 0 && (
          <span className="flex items-center gap-1 text-primary">
            <Eye size={14} /> {signal.follow_count}
          </span>
        )}
      </div>
    </button>
  );
}

// ── Signal Detail Modal ──────────────────────────────────────────────────────
function SignalDetailModal({
  signal,
  onClose,
}: {
  signal: CommunitySignal;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [followSuccess, setFollowSuccess] = useState(false);
  const [sharesCopied, setSharesCopied] = useState(false);
  const [followForm, setFollowForm] = useState({ shares_traded: "", execution_price: "" });

  const followMutation = useMutation({
    mutationFn: () =>
      signalsApi.follow(signal.id, {
        shares_traded: followForm.shares_traded ? Number(followForm.shares_traded) : undefined,
        execution_price: followForm.execution_price ? Number(followForm.execution_price) : undefined,
      }),
    onSuccess: () => {
      setFollowSuccess(true);
      queryClient.invalidateQueries({ queryKey: ["signals"] });
      queryClient.invalidateQueries({ queryKey: ["my-followed-signals"] });
    },
  });

  const shareQuery = useQuery({
    queryKey: ["signal-share-links", signal.id],
    queryFn: () => signalsApi.shareLinks(signal.id),
    enabled: true,
  });

  const copyLink = useCallback(async () => {
    if (shareQuery.data?.signal_url) {
      await navigator.clipboard.writeText(shareQuery.data.signal_url);
      setSharesCopied(true);
      setTimeout(() => setSharesCopied(false), 2000);
    }
  }, [shareQuery.data]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4" onClick={onClose}>
      <div
        className="relative w-full max-w-lg glass-card rounded-2xl p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <button onClick={onClose} className="absolute right-4 top-4 text-muted-foreground hover:text-foreground">
          <X size={20} />
        </button>

        {/* Header */}
        <div className="flex items-center gap-3">
          <span className="text-3xl font-bold">{signal.ticker}</span>
          <ActionBadge action={signal.action} />
        </div>

        {signal.allocation_pct != null && (
          <p className="mt-2 text-sm text-muted-foreground">
            Allocation: <span className="text-primary font-medium">{signal.allocation_pct}%</span>
          </p>
        )}

        {/* Meta */}
        <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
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

        {/* Rationale */}
        {signal.rationale && (
          <div className="mt-4 glass-card rounded-xl p-3">
            <p className="text-sm leading-relaxed text-muted-foreground">{signal.rationale}</p>
          </div>
        )}

        {/* Follow form */}
        {!followSuccess ? (
          <div className="mt-5 space-y-3">
            <h4 className="text-sm font-semibold">Follow This Signal</h4>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-muted-foreground">Shares Traded</label>
                <input
                  type="number"
                  min="0"
                  value={followForm.shares_traded}
                  onChange={(e) => setFollowForm((f) => ({ ...f, shares_traded: e.target.value }))}
                  placeholder="Optional"
                  className="glass-input w-full px-3 py-2 text-sm"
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
                  className="glass-input w-full px-3 py-2 text-sm"
                />
              </div>
            </div>
            <button
              onClick={() => followMutation.mutate()}
              disabled={followMutation.isPending}
              className="btn-accent flex w-full items-center justify-center gap-2 disabled:opacity-50"
            >
              {followMutation.isPending ? (
                <CircleNotch size={18} className="animate-spin" />
              ) : (
                <PaperPlaneTilt size={18} />
              )}
              Follow &amp; Trade
            </button>
            {followMutation.isError && (
              <p className="text-xs text-destructive">Failed to follow signal. Please try again.</p>
            )}
          </div>
        ) : (
          <div className="mt-5 flex items-center gap-2 glass-card rounded-xl border-green-500/20 p-3 text-sm text-green-500">
            <Check size={18} weight="bold" />
            Signal followed successfully!
          </div>
        )}

        {/* Share links */}
        <div className="mt-5 border-t pt-4">
          <h4 className="mb-2 text-sm font-semibold">Share</h4>
          <div className="flex items-center gap-2">
            {shareQuery.data?.whatsapp_url && (
              <a
                href={shareQuery.data.whatsapp_url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1.5 glass-badge-green px-3 py-2 transition hover:brightness-110"
              >
                <ShareNetwork size={16} /> WhatsApp
              </a>
            )}
            {shareQuery.data?.telegram_url && (
              <a
                href={shareQuery.data.telegram_url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1.5 glass-badge-purple px-3 py-2 transition hover:brightness-110"
              >
                <ChatCircle size={16} /> Telegram
              </a>
            )}
            <button
              onClick={copyLink}
              className="flex items-center gap-1.5 glass-badge-muted px-3 py-2 transition hover:brightness-110"
            >
              {sharesCopied ? <Check size={16} /> : <Copy size={16} />}
              {sharesCopied ? "Copied!" : "Copy Link"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

// ── Create Signal Form ───────────────────────────────────────────────────────
function CreateSignalForm({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    ticker: "",
    action: "BUY",
    allocation_pct: 10,
    rationale: "",
  });

  const createMutation = useMutation({
    mutationFn: () =>
      signalsApi.create({
        ticker: form.ticker.toUpperCase().trim(),
        action: form.action,
        allocation_pct: form.allocation_pct || undefined,
        rationale: form.rationale || undefined,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-created-signals"] });
      queryClient.invalidateQueries({ queryKey: ["signals"] });
      onCreated();
    },
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4" onClick={onClose}>
      <div
        className="relative w-full max-w-md glass-card rounded-2xl p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <button onClick={onClose} className="absolute right-4 top-4 text-muted-foreground hover:text-foreground">
          <X size={20} />
        </button>

        <h3 className="flex items-center gap-2 text-lg font-bold">
          <PaperPlaneTilt size={22} className="text-primary" />
          Create Signal
        </h3>

        <div className="mt-5 space-y-4">
          {/* Ticker */}
          <div>
            <label className="mb-1 block text-xs font-medium text-muted-foreground">Ticker *</label>
            <TickerSearch
              onSelect={(symbol) => setForm((f) => ({ ...f, ticker: symbol }))}
              value={form.ticker}
              placeholder="Search ticker (e.g. AAPL)…"
              compact
              showPopular={false}
              showFilter={false}
              allowFreeText
              maxResults={5}
            />
          </div>

          {/* Action */}
          <div>
            <label className="mb-1 block text-xs font-medium text-muted-foreground">Action *</label>
            <div className="flex gap-2">
              {(["BUY", "SELL", "HOLD"] as const).map((a) => {
                const s = getActionStyle(a);
                return (
                  <button
                    key={a}
                    onClick={() => setForm((f) => ({ ...f, action: a }))}
                    className={cn(
                      "flex-1 rounded-lg border py-2 text-sm font-semibold uppercase transition",
                      form.action === a
                        ? cn(s.badge, s.text, "border-current")
                        : "border-border text-muted-foreground hover:border-muted-foreground/50"
                    )}
                  >
                    {a}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Allocation */}
          <div>
            <label className="mb-1 flex items-center justify-between text-xs font-medium text-muted-foreground">
              <span>Allocation %</span>
              <span className="text-primary">{form.allocation_pct}%</span>
            </label>
            <input
              type="range"
              min={1}
              max={100}
              value={form.allocation_pct}
              onChange={(e) => setForm((f) => ({ ...f, allocation_pct: Number(e.target.value) }))}
              className="w-full accent-primary"
            />
          </div>

          {/* Rationale */}
          <div>
            <label className="mb-1 block text-xs font-medium text-muted-foreground">Rationale</label>
            <textarea
              rows={3}
              value={form.rationale}
              onChange={(e) => setForm((f) => ({ ...f, rationale: e.target.value }))}
              placeholder="Why are you sharing this signal?"
              className="glass-input w-full px-3 py-2 text-sm resize-none"
            />
          </div>

          {/* Submit */}
          <button
            onClick={() => createMutation.mutate()}
            disabled={!form.ticker.trim() || createMutation.isPending}
            className="btn-accent flex w-full items-center justify-center gap-2 disabled:opacity-50"
          >
            {createMutation.isPending ? (
              <CircleNotch size={18} className="animate-spin" />
            ) : (
              <Megaphone size={18} />
            )}
            Share Signal
          </button>

          {createMutation.isError && (
            <p className="text-xs text-destructive">Failed to create signal. Please try again.</p>
          )}
        </div>
      </div>
    </div>
  );
}

// ═════════════════════════════════════════════════════════════════════════════
// Page Component
// ═════════════════════════════════════════════════════════════════════════════
export default function SignalsPage() {
  const { isAuthenticated } = useAuthStore();
  const { t } = useTranslation();

  // ── State ──────────────────────────────────────────────────────────────────
  const [mainTab, setMainTab] = useState<MainTab>("feed");
  const [mySubTab, setMySubTab] = useState<MySubTab>("created");
  const [selectedSignal, setSelectedSignal] = useState<CommunitySignal | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [filterAction, setFilterAction] = useState<string>("");
  const [filterTicker, setFilterTicker] = useState("");
  const [offset, setOffset] = useState(0);
  const LIMIT = 20;

  // ── Queries ────────────────────────────────────────────────────────────────
  const feedQuery = useQuery({
    queryKey: ["signals", filterAction, filterTicker, offset],
    queryFn: () =>
      signalsApi.list({
        action: filterAction || undefined,
        ticker: filterTicker.toUpperCase().trim() || undefined,
        limit: LIMIT,
        offset,
      }),
    enabled: isAuthenticated && mainTab === "feed",
  });

  const myCreatedQuery = useQuery({
    queryKey: ["my-created-signals"],
    queryFn: () => signalsApi.myCreated(),
    enabled: isAuthenticated && mainTab === "my",
  });

  const myFollowedQuery = useQuery({
    queryKey: ["my-followed-signals"],
    queryFn: () => signalsApi.myFollowed(),
    enabled: isAuthenticated && mainTab === "my",
  });

  const signals = useMemo(() => feedQuery.data?.signals ?? [], [feedQuery.data]);
  const total = feedQuery.data?.total ?? 0;
  const hasMore = offset + LIMIT < total;

  // ── Render helpers ─────────────────────────────────────────────────────────
  const renderEmptyState = (message: string) => (
    <div className="flex flex-col items-center justify-center py-16 text-muted-foreground">
      <Megaphone size={48} weight="duotone" className="mb-3 opacity-50" />
      <p className="text-sm">{message}</p>
    </div>
  );

  const renderSignalGrid = (items: CommunitySignal[]) => (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 stagger-in">
      {items.map((s) => (
        <SignalCard key={s.id} signal={s} onClick={() => setSelectedSignal(s)} />
      ))}
    </div>
  );

  return (
    <AuthenticatedLayout>
      <div className="mx-auto max-w-7xl space-y-6 px-4 py-6">
        {/* ── Page header ─────────────────────────────────────────────── */}
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="flex items-center gap-2 text-2xl font-heading font-bold">
              <div className="p-2 bg-primary/10 rounded-2xl">
                <Megaphone size={24} weight="duotone" className="text-primary" />
              </div>
              {t("nav.signals")}
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Discover and share trading signals with the community
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href="/signals/distribution/"
              className="flex items-center gap-2 glass-card rounded-xl px-4 py-2.5 text-sm font-medium text-muted-foreground transition hover:text-foreground"
            >
              <WhatsappLogo size={18} weight="fill" className="text-green-500" />
              Trade Broadcast
            </Link>
            <button
              onClick={() => setShowCreateForm(true)}
              className="btn-accent flex items-center gap-2"
            >
              <Plus size={18} /> Create Signal
            </button>
          </div>
        </div>

        {/* ── Main tabs ───────────────────────────────────────────────── */}
        <div className="flex gap-1 glass-card rounded-2xl p-1">
          {([
            { key: "feed" as const, label: "Signal Feed", icon: Megaphone },
            { key: "my" as const, label: "My Signals", icon: Users },
          ]).map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              onClick={() => setMainTab(key)}
              className={cn(
                "flex flex-1 items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium transition",
                mainTab === key
                  ? "bg-background text-foreground shadow"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              <Icon size={18} />
              {label}
            </button>
          ))}
        </div>

        {/* ══════════════════════════════════════════════════════════════ */}
        {/* TAB 1: Signal Feed                                          */}
        {/* ══════════════════════════════════════════════════════════════ */}
        {mainTab === "feed" && (
          <>
            {/* Filter bar */}
            <div className="flex flex-wrap items-center gap-3">
              <div className="relative">
                <FunnelSimple size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                <select
                  value={filterAction}
                  onChange={(e) => {
                    setFilterAction(e.target.value);
                    setOffset(0);
                  }}
                  className="glass-input appearance-none py-2 pl-9 pr-8 text-sm"
                >
                  <option value="">All Actions</option>
                  <option value="BUY">BUY</option>
                  <option value="SELL">SELL</option>
                  <option value="HOLD">HOLD</option>
                </select>
                <CaretDown size={14} className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
              </div>
              <div className="relative flex-1 sm:max-w-xs">
                <MagnifyingGlass size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                <input
                  type="text"
                  value={filterTicker}
                  onChange={(e) => {
                    setFilterTicker(e.target.value);
                    setOffset(0);
                  }}
                  placeholder="Search ticker..."
                  className="glass-input w-full py-2 pl-9 pr-3 text-sm"
                />
              </div>
            </div>

            {/* Feed content */}
            {feedQuery.isLoading ? (
              <div className="flex items-center justify-center py-16">
                <CircleNotch size={32} className="animate-spin text-primary" />
              </div>
            ) : feedQuery.isError ? (
              <div className="flex flex-col items-center py-16 text-destructive">
                <p className="text-sm">Failed to load signals.</p>
                <button
                  onClick={() => feedQuery.refetch()}
                  className="mt-2 text-xs text-primary underline hover:no-underline"
                >
                  Retry
                </button>
              </div>
            ) : signals.length === 0 ? (
              renderEmptyState("No signals found. Be the first to share one!")
            ) : (
              <>
                {renderSignalGrid(signals)}

                {/* Load More */}
                {hasMore && (
                  <div className="flex justify-center pt-4">
                    <button
                      onClick={() => setOffset((o) => o + LIMIT)}
                      className="glass-card rounded-xl px-6 py-2 text-sm text-muted-foreground transition hover:text-foreground"
                    >
                      Load More
                    </button>
                  </div>
                )}
              </>
            )}
          </>
        )}

        {/* ══════════════════════════════════════════════════════════════ */}
        {/* TAB 2: My Signals                                           */}
        {/* ══════════════════════════════════════════════════════════════ */}
        {mainTab === "my" && (
          <>
            {/* Sub-tabs */}
            <div className="flex gap-1 glass-card rounded-xl p-1">
              {([
                { key: "created" as const, label: "Created by Me" },
                { key: "followed" as const, label: "Signals I Followed" },
              ]).map(({ key, label }) => (
                <button
                  key={key}
                  onClick={() => setMySubTab(key)}
                  className={cn(
                    "flex-1 rounded-md px-3 py-2 text-sm font-medium transition",
                    mySubTab === key
                      ? "bg-background text-foreground shadow-sm"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  {label}
                </button>
              ))}
            </div>

            {/* Created by me */}
            {mySubTab === "created" && (
              <>
                {myCreatedQuery.isLoading ? (
                  <div className="flex items-center justify-center py-16">
                    <CircleNotch size={32} className="animate-spin text-primary" />
                  </div>
                ) : (myCreatedQuery.data?.signals?.length ?? 0) === 0 ? (
                  renderEmptyState("You haven't created any signals yet.")
                ) : (
                  renderSignalGrid(myCreatedQuery.data!.signals)
                )}
              </>
            )}

            {/* Followed */}
            {mySubTab === "followed" && (
              <>
                {myFollowedQuery.isLoading ? (
                  <div className="flex items-center justify-center py-16">
                    <CircleNotch size={32} className="animate-spin text-primary" />
                  </div>
                ) : (myFollowedQuery.data?.signals?.length ?? 0) === 0 ? (
                  renderEmptyState("You haven't followed any signals yet.")
                ) : (
                  renderSignalGrid(myFollowedQuery.data!.signals)
                )}
              </>
            )}
          </>
        )}

        {/* ── Modals ──────────────────────────────────────────────────── */}
        {selectedSignal && (
          <SignalDetailModal signal={selectedSignal} onClose={() => setSelectedSignal(null)} />
        )}

        {showCreateForm && (
          <CreateSignalForm
            onClose={() => setShowCreateForm(false)}
            onCreated={() => setShowCreateForm(false)}
          />
        )}
      </div>
    </AuthenticatedLayout>
  );
}
