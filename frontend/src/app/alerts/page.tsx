"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  BellRinging,
  Plus,
  Trash,
  CheckCircle,
  CircleNotch,
  WarningCircle,
  TrendUp,
  TrendDown,
  CurrencyDollar,
  ChartLineUp,
  Percent,
  Eye,
  EyeSlash,
  Check,
  X,
  ArrowsClockwise,
  Gauge,
  GitMerge,
  Intersect,
  ChartBar,
} from "@phosphor-icons/react";
import { alertsApi, useAuthStore } from "@/lib/api";
import type { UserAlert, Notification as UserNotification } from "@/types/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { TickerSearch } from "@/components/TickerSearch";
import { useTranslation } from "@/lib/i18n";
import { cn, formatDate } from "@/lib/utils";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { AuthGuard } from "@/components/AuthGuard";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/GlassCard";
import { toast } from "sonner";

// ── Types ───────────────────────────────────────────────────────────────

type Alert = UserAlert;
type Notification = UserNotification;

/** Normalise an alert from the backend — maps DB field names to UI fields. */
function normaliseAlert(a: Alert) {
  return {
    id: a.id ?? a.alert_id ?? "",
    alert_type: a.alert_type ?? a.condition?.alert_type ?? "unknown",
    symbol: a.ticker ?? a.symbol ?? a.condition?.symbol ?? null,
    threshold: a.threshold ?? a.condition?.threshold ?? null,
    title: a.note ?? a.title ?? "",
    priority: a.delivery ?? a.priority ?? "in_app",
    status: a.status,
    repeat: a.repeat ?? false,
    triggered_at: a.triggered_at,
    created_at: a.created_at,
  };
}

const ALERT_TYPES = [
  { id: "price_above", label: "Price Above", icon: TrendUp, desc: "Triggers when price exceeds threshold", group: "price" },
  { id: "price_below", label: "Price Below", icon: TrendDown, desc: "Triggers when price drops below threshold", group: "price" },
  { id: "price_change_pct", label: "Price Change %", icon: Percent, desc: "Triggers on percentage price change", group: "price" },
  { id: "rsi_above", label: "RSI Overbought", icon: Gauge, desc: "Triggers when RSI exceeds threshold (e.g. 70)", group: "indicator" },
  { id: "rsi_below", label: "RSI Oversold", icon: Gauge, desc: "Triggers when RSI drops below threshold (e.g. 30)", group: "indicator" },
  { id: "macd_crossover", label: "MACD Crossover", icon: GitMerge, desc: "Triggers on bullish MACD crossover", group: "indicator" },
  { id: "sma_cross_above", label: "SMA Golden Cross", icon: Intersect, desc: "Short SMA crosses above long SMA", group: "indicator" },
  { id: "sma_cross_below", label: "SMA Death Cross", icon: Intersect, desc: "Short SMA crosses below long SMA", group: "indicator" },
  { id: "bollinger_upper", label: "Bollinger Upper", icon: ChartBar, desc: "Price breaches upper Bollinger Band", group: "indicator" },
  { id: "bollinger_lower", label: "Bollinger Lower", icon: ChartBar, desc: "Price breaches lower Bollinger Band", group: "indicator" },
  { id: "portfolio_value_change", label: "Portfolio Change", icon: ChartLineUp, desc: "Triggers on portfolio value change", group: "other" },
  { id: "rebalance_needed", label: "Rebalance Needed", icon: ArrowsClockwise, desc: "Triggers when rebalancing recommended", group: "other" },
];

/** Alert types that use technical indicators (need indicator_params). */
const INDICATOR_TYPES = new Set([
  "rsi_above", "rsi_below", "macd_crossover",
  "sma_cross_above", "sma_cross_below",
  "bollinger_upper", "bollinger_lower",
]);

/** Alert types that require a threshold value. */
const THRESHOLD_TYPES = new Set([
  "price_above", "price_below", "price_change_pct",
  "rsi_above", "rsi_below",
]);

const PRIORITIES = [
  { id: "low", label: "Low", color: "text-muted-foreground" },
  { id: "medium", label: "Medium", color: "text-blue-400" },
  { id: "high", label: "High", color: "text-amber-400" },
  { id: "critical", label: "Critical", color: "text-red-400" },
];

// ── Page ────────────────────────────────────────────────────────────────

export default function AlertsPage() {
  return (
    <AuthGuard>
      <AlertsContent />
    </AuthGuard>
  );
}

function AlertsContent() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<"alerts" | "notifications">("alerts");
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [statusFilter, setStatusFilter] = useState<string>("");

  // ── Create Form State ───────────────────────────────────────────────
  const [newAlert, setNewAlert] = useState({
    alert_type: "price_above",
    symbol: "",
    threshold: "",
    priority: "medium",
    repeat: false,
    cooldown_minutes: 60,
    // Indicator parameters
    period: 14,
    sma_short: 20,
    sma_long: 50,
    bb_window: 20,
    bb_std: 2.0,
  });

  const isIndicatorType = INDICATOR_TYPES.has(newAlert.alert_type);
  const needsThreshold = THRESHOLD_TYPES.has(newAlert.alert_type);

  // ── Queries ─────────────────────────────────────────────────────────
  const { data: alertsData, isLoading: loadingAlerts } = useQuery({
    queryKey: ["alerts", statusFilter],
    queryFn: () => alertsApi.list(statusFilter || undefined),
  });

  const { data: notificationsData, isLoading: loadingNotifs } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => alertsApi.listNotifications(),
  });

  const { data: unreadData } = useQuery({
    queryKey: ["unread-count"],
    queryFn: alertsApi.getUnreadCount,
    refetchInterval: 30000,
  });

  const alerts: Alert[] = alertsData?.alerts || [];
  const notifications: Notification[] = notificationsData?.notifications || [];
  const unreadCount = unreadData?.unread_count || 0;

  // ── Mutations ───────────────────────────────────────────────────────
  const createMutation = useMutation({
    mutationFn: () =>
      alertsApi.create({
        alert_type: newAlert.alert_type,
        ticker: newAlert.symbol || "SPY",
        threshold: newAlert.threshold ? parseFloat(newAlert.threshold) : undefined,
        delivery: newAlert.priority || "in_app",
        ...(INDICATOR_TYPES.has(newAlert.alert_type) && {
          indicator_params: {
            period: newAlert.period,
            sma_short: newAlert.sma_short,
            sma_long: newAlert.sma_long,
            bb_window: newAlert.bb_window,
            bb_std: newAlert.bb_std,
          },
        }),
      }),
    onSuccess: () => {
      toast.success("Alert created");
      queryClient.invalidateQueries({ queryKey: ["alerts"] });
      setShowCreateForm(false);
      setNewAlert({ alert_type: "price_above", symbol: "", threshold: "", priority: "medium", repeat: false, cooldown_minutes: 60, period: 14, sma_short: 20, sma_long: 50, bb_window: 20, bb_std: 2.0 });
    },
    onError: (err: any) => {
      const detail =
        err?.response?.data?.detail ||
        err?.response?.data?.message ||
        (typeof err?.message === "string" ? err.message : null) ||
        "Failed to create alert";
      toast.error(typeof detail === "string" ? detail : JSON.stringify(detail));
    },
  });

  const dismissMutation = useMutation({
    mutationFn: (id: number) => alertsApi.dismiss(id),
    onSuccess: () => {
      toast.success("Alert dismissed");
      queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => alertsApi.delete(id),
    onSuccess: () => {
      toast.success("Alert deleted");
      queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
  });

  const markReadMutation = useMutation({
    mutationFn: (id: number) => alertsApi.markRead(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      queryClient.invalidateQueries({ queryKey: ["unread-count"] });
    },
  });

  const markAllReadMutation = useMutation({
    mutationFn: alertsApi.markAllRead,
    onSuccess: () => {
      toast.success("All notifications marked as read");
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      queryClient.invalidateQueries({ queryKey: ["unread-count"] });
    },
  });

  const getPriorityBadge = (priority: string) => {
    const p = PRIORITIES.find((pr) => pr.id === priority) ?? PRIORITIES[1]!;
    return (
      <span className={cn("text-xs font-medium uppercase", p.color)}>
        {p.label}
      </span>
    );
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "active":
        return (
          <span className="glass-badge-green inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium">
            <CheckCircle size={12} weight="fill" /> Active
          </span>
        );
      case "triggered":
        return (
          <span className="glass-badge-amber inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium">
            <BellRinging size={12} weight="fill" /> Triggered
          </span>
        );
      case "dismissed":
        return (
          <span className="glass-badge-muted inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium">
            <EyeSlash size={12} /> Dismissed
          </span>
        );
      default:
        return (
          <span className="text-xs text-muted-foreground">{status}</span>
        );
    }
  };

  return (
    <AuthenticatedLayout>
      <div className="max-w-5xl mx-auto space-y-6 py-8 px-4">
        {/* Header */}
        <PageHeader
          title="Alerts & Notifications"
          subtitle="Stay informed about price movements and portfolio changes"
          actions={
            <div className="flex items-center gap-3">
              <AIProfessorButton
                concept="Alerts"
                context="Set up price alerts, portfolio alerts, and manage notifications for your investments"
              />
              <button
                onClick={() => setShowCreateForm(!showCreateForm)}
                className="btn-accent px-4 py-2 flex items-center gap-2"
              >
                <Plus size={18} /> New Alert
              </button>
            </div>
          }
        />

        {/* Create Alert Form */}
        {showCreateForm && (
          <div className="glass-card rounded-2xl p-6 space-y-4 border-primary/30">
            <h2 className="text-lg font-semibold">Create Alert</h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {/* Alert Type */}
              <div className="space-y-2">
                <label className="text-sm font-medium text-muted-foreground">Type</label>
                <select
                  data-testid="alert-type-select"
                  value={newAlert.alert_type}
                  onChange={(e) => setNewAlert({ ...newAlert, alert_type: e.target.value })}
                  className="glass-input w-full"
                >
                  <optgroup label="Price Alerts">
                    {ALERT_TYPES.filter((t) => t.group === "price").map((t) => (
                      <option key={t.id} value={t.id}>{t.label}</option>
                    ))}
                  </optgroup>
                  <optgroup label="Technical Indicators">
                    {ALERT_TYPES.filter((t) => t.group === "indicator").map((t) => (
                      <option key={t.id} value={t.id}>{t.label}</option>
                    ))}
                  </optgroup>
                  <optgroup label="Other">
                    {ALERT_TYPES.filter((t) => t.group === "other").map((t) => (
                      <option key={t.id} value={t.id}>{t.label}</option>
                    ))}
                  </optgroup>
                </select>
                <p className="text-xs text-muted-foreground">
                  {ALERT_TYPES.find((t) => t.id === newAlert.alert_type)?.desc}
                </p>
              </div>

              {/* Symbol */}
              <div className="space-y-2">
                <TickerSearch
                  onSelect={(sym) => setNewAlert({ ...newAlert, symbol: sym })}
                  value={newAlert.symbol}
                  label="Symbol"
                  placeholder="e.g. AAPL"
                  showPopular={false}
                  showFilter={false}
                  compact={true}
                />
              </div>

              {/* Threshold (only for price + RSI types) */}
              {needsThreshold && (
                <div className="space-y-2">
                  <label className="text-sm font-medium text-muted-foreground">
                    {newAlert.alert_type.startsWith("rsi") ? "RSI Level" : "Threshold"}
                  </label>
                  <input
                    type="number"
                    placeholder={newAlert.alert_type.startsWith("rsi") ? "e.g. 70" : "e.g. 200.00"}
                    value={newAlert.threshold}
                    onChange={(e) => setNewAlert({ ...newAlert, threshold: e.target.value })}
                    className="glass-input w-full"
                  />
                </div>
              )}

              {/* Priority */}
              <div className="space-y-2">
                <label className="text-sm font-medium text-muted-foreground">Priority</label>
                <select
                  value={newAlert.priority}
                  onChange={(e) => setNewAlert({ ...newAlert, priority: e.target.value })}
                  className="glass-input w-full"
                >
                  {PRIORITIES.map((p) => (
                    <option key={p.id} value={p.id}>{p.label}</option>
                  ))}
                </select>
              </div>
            </div>

            {/* Indicator Parameters (shown only for indicator types) */}
            {isIndicatorType && (
              <div data-testid="indicator-params" className="space-y-3 p-4 rounded-xl glass-card">
                <h3 className="text-sm font-semibold text-foreground">Indicator Settings</h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  {(newAlert.alert_type.startsWith("rsi") || newAlert.alert_type === "macd_crossover") && (
                    <div className="space-y-1">
                      <label className="text-xs text-muted-foreground">Period</label>
                      <input
                        type="number"
                        min={2}
                        max={200}
                        value={newAlert.period}
                        onChange={(e) => setNewAlert({ ...newAlert, period: parseInt(e.target.value) || 14 })}
                        className="glass-input w-full text-sm"
                      />
                    </div>
                  )}
                  {(newAlert.alert_type.startsWith("sma_cross")) && (
                    <>
                      <div className="space-y-1">
                        <label className="text-xs text-muted-foreground">Short SMA</label>
                        <input
                          type="number"
                          min={2}
                          max={200}
                          value={newAlert.sma_short}
                          onChange={(e) => setNewAlert({ ...newAlert, sma_short: parseInt(e.target.value) || 20 })}
                          className="glass-input w-full text-sm"
                        />
                      </div>
                      <div className="space-y-1">
                        <label className="text-xs text-muted-foreground">Long SMA</label>
                        <input
                          type="number"
                          min={2}
                          max={500}
                          value={newAlert.sma_long}
                          onChange={(e) => setNewAlert({ ...newAlert, sma_long: parseInt(e.target.value) || 50 })}
                          className="glass-input w-full text-sm"
                        />
                      </div>
                    </>
                  )}
                  {(newAlert.alert_type.startsWith("bollinger")) && (
                    <>
                      <div className="space-y-1">
                        <label className="text-xs text-muted-foreground">BB Window</label>
                        <input
                          type="number"
                          min={2}
                          max={200}
                          value={newAlert.bb_window}
                          onChange={(e) => setNewAlert({ ...newAlert, bb_window: parseInt(e.target.value) || 20 })}
                          className="glass-input w-full text-sm"
                        />
                      </div>
                      <div className="space-y-1">
                        <label className="text-xs text-muted-foreground">Std Dev</label>
                        <input
                          type="number"
                          min={0.5}
                          max={5}
                          step={0.5}
                          value={newAlert.bb_std}
                          onChange={(e) => setNewAlert({ ...newAlert, bb_std: parseFloat(e.target.value) || 2.0 })}
                          className="glass-input w-full text-sm"
                        />
                      </div>
                    </>
                  )}
                </div>
              </div>
            )}

            {/* Repeat toggle */}
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={newAlert.repeat}
                onChange={(e) => setNewAlert({ ...newAlert, repeat: e.target.checked })}
                className="rounded border-border"
              />
              <span className="text-sm">Repeat after triggering</span>
              {newAlert.repeat && (
                <span className="text-xs text-muted-foreground ml-2">
                  (cooldown: {newAlert.cooldown_minutes} min)
                </span>
              )}
            </label>

            <div className="flex gap-2">
              <button
                onClick={() => createMutation.mutate()}
                disabled={
                  createMutation.isPending ||
                  !newAlert.symbol ||
                  (needsThreshold && !newAlert.threshold)
                }
                className="btn-accent px-5 py-2 text-sm flex items-center gap-2 disabled:opacity-50"
              >
                {createMutation.isPending ? (
                  <CircleNotch size={14} className="animate-spin" />
                ) : (
                  <Plus size={14} />
                )}
                Create Alert
              </button>
              <button
                onClick={() => setShowCreateForm(false)}
                className="btn-outline px-4 py-2 text-sm"
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {/* Tab Switcher */}
        <div className="flex items-center gap-1 border-b border-border">
          <button
            onClick={() => setActiveTab("alerts")}
            className={cn(
              "px-4 py-2.5 text-sm font-medium border-b-2 transition-colors",
              activeTab === "alerts"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            )}
          >
            Price Alerts
          </button>
          <button
            onClick={() => setActiveTab("notifications")}
            className={cn(
              "px-4 py-2.5 text-sm font-medium border-b-2 transition-colors flex items-center gap-2",
              activeTab === "notifications"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            )}
          >
            Notifications
            {unreadCount > 0 && (
              <span className="glass-badge-purple flex items-center justify-center w-5 h-5 rounded-full text-[10px] font-bold">
                {unreadCount > 99 ? "99+" : unreadCount}
              </span>
            )}
          </button>
        </div>

        {/* Alerts Tab */}
        {activeTab === "alerts" && (
          <div className="glass-card rounded-2xl p-6 space-y-4">
            {/* Filters */}
            <div className="flex items-center justify-between">
              <div className="flex gap-2">
                {["", "active", "triggered", "dismissed"].map((s) => (
                  <button
                    key={s}
                    onClick={() => setStatusFilter(s)}
                    className={cn(
                      "px-3 py-1 rounded-full text-xs font-medium transition-colors",
                      statusFilter === s
                        ? "bg-primary/10 text-primary"
                        : "bg-muted text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {s || "All"}
                  </button>
                ))}
              </div>
            </div>

            {loadingAlerts ? (
              <div className="space-y-3 stagger-in">
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="h-16 rounded-lg bg-muted shimmer" />
                ))}
              </div>
            ) : alerts.length === 0 ? (
              <EmptyState
                icon={<Bell size={40} />}
                title="No alerts configured"
                description="Set up price alerts to get notified about market movements. You can track specific stocks and portfolio changes."
                actionLabel="Create Alert"
                onAction={() => setShowCreateForm(true)}
              />
            ) : (
              <div className="divide-y divide-border">
                {alerts.map((raw) => {
                  const alert = normaliseAlert(raw);
                  const TypeIcon = ALERT_TYPES.find((t) => t.id === alert.alert_type)?.icon || Bell;
                  return (
                    <div key={alert.id} className="flex items-center justify-between py-4 gap-4">
                      <div className="flex items-center gap-3 min-w-0">
                        <TypeIcon size={24} className="text-muted-foreground shrink-0" />
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <p className="font-medium text-sm">
                              {alert.symbol && (
                                <span className="text-primary font-semibold mr-1">{alert.symbol}</span>
                              )}
                              {alert.alert_type.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())}
                              {alert.threshold != null && (
                                <span className="text-muted-foreground ml-1">
                                  @ ${alert.threshold.toFixed(2)}
                                </span>
                              )}
                            </p>
                            {getPriorityBadge(alert.priority)}
                          </div>
                          <div className="flex items-center gap-2 text-xs text-muted-foreground mt-0.5">
                            <span>{formatDate(alert.created_at)}</span>
                            {alert.repeat && <span>· Repeating</span>}
                            {alert.triggered_at && (
                              <span>· Triggered {formatDate(alert.triggered_at)}</span>
                            )}
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        {getStatusBadge(alert.status)}
                        {alert.status === "triggered" && (
                          <button
                            onClick={() => dismissMutation.mutate(alert.id as number)}
                            className="btn-icon hover:bg-muted"
                            title="Dismiss"
                          >
                            <EyeSlash size={16} />
                          </button>
                        )}
                        <button
                          onClick={() => deleteMutation.mutate(alert.id as number)}
                          className="btn-icon hover:bg-destructive/10 hover:text-destructive"
                          title="Delete"
                        >
                          <Trash size={16} />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* Notifications Tab */}
        {activeTab === "notifications" && (
          <div className="glass-card rounded-2xl p-6 space-y-4">
            {unreadCount > 0 && (
              <div className="flex justify-end">
                <button
                  onClick={() => markAllReadMutation.mutate()}
                  disabled={markAllReadMutation.isPending}
                  className="text-sm text-primary hover:underline flex items-center gap-1"
                >
                  <Check size={14} /> Mark all as read
                </button>
              </div>
            )}

            {loadingNotifs ? (
              <div className="space-y-3 stagger-in">
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="h-14 rounded-lg bg-muted shimmer" />
                ))}
              </div>
            ) : notifications.length === 0 ? (
              <EmptyState
                icon={<BellRinging size={40} />}
                title="No notifications"
                description="You're all caught up! Notifications will appear here when your alerts are triggered."
              />
            ) : (
              <div className="divide-y divide-border">
                {notifications.map((notif) => (
                  <div
                    key={notif.id}
                    className={cn(
                      "flex items-start justify-between py-3 gap-4",
                      !notif.is_read && "bg-primary/5 -mx-2 px-2 rounded-lg"
                    )}
                  >
                    <div className="min-w-0">
                      <p className={cn("text-sm", !notif.is_read && "font-medium")}>
                        {notif.title}
                      </p>
                      <p className="text-xs text-muted-foreground mt-0.5">
                        {notif.message}
                      </p>
                      <p className="text-xs text-muted-foreground mt-1">
                        {formatDate(notif.created_at)}
                      </p>
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      {!notif.is_read && (
                        <button
                          onClick={() => markReadMutation.mutate(notif.id)}
                          className="btn-icon hover:bg-primary/10 hover:text-primary"
                          title="Mark as read"
                        >
                          <Eye size={16} />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </AuthenticatedLayout>
  );
}
