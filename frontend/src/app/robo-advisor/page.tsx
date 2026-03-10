/**
 * Robo-Advisor Dashboard (Phase K.7e)
 *
 * AI-powered adaptive portfolio management dashboard that:
 * - Shows the current detected market regime (bull, bear, crisis, etc.)
 * - Displays regime-adjusted allocation targets
 * - Provides one-click rebalance analysis
 * - Lets users tune risk preferences (risk scale, drift threshold, etc.)
 * - Shows historical regime transitions
 *
 * Data flow:  GET /status (lightweight) on mount,
 *             POST /analyse (heavy ML) only on user action.
 */
"use client";

import { useState, useMemo, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  CircleNotch,
  WarningCircle,
  ArrowsClockwise,
  TrendUp,
  TrendDown,
  Lightning,
  ShieldStar,
  ChartPie,
  Gauge,
  Clock,
  CheckCircle,
  ArrowRight,
  Sliders,
  CaretDown,
  CaretUp,
  Info,
} from "@phosphor-icons/react";
import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
} from "recharts";
import { toast } from "sonner";
import { roboAdvisorApi, useAuthStore } from "@/lib/api";
import type {
  RoboAdvisorAnalyseResponse,
  RoboAdvisorStatusResponse,
  RoboAdvisorHistoryResponse,
  RoboAdvisorSnapshot,
  RoboAdvisorPreferencesUpdate,
} from "@/types/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { AuthGuard } from "@/components/AuthGuard";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";
import { cn, safeNum } from "@/lib/utils";

// ── Constants ─────────────────────────────────────────────────────────────

const REGIME_COLORS: Record<string, string> = {
  bull: "#22c55e",
  bear: "#ef4444",
  recovery: "#3b82f6",
  correction: "#f59e0b",
  high_volatility: "#a855f7",
  low_volatility: "#06b6d4",
  crisis: "#dc2626",
  unknown: "#6b7280",
};

const REGIME_LABELS: Record<string, string> = {
  bull: "Bull Market",
  bear: "Bear Market",
  recovery: "Recovery",
  correction: "Correction",
  high_volatility: "High Volatility",
  low_volatility: "Low Volatility",
  crisis: "Crisis",
  unknown: "Unknown",
};

const REGIME_ICONS: Record<string, typeof TrendUp> = {
  bull: TrendUp,
  bear: TrendDown,
  recovery: TrendUp,
  correction: TrendDown,
  high_volatility: Lightning,
  low_volatility: ShieldStar,
  crisis: WarningCircle,
};

const ALLOCATION_COLORS = [
  "#3b82f6", "#22c55e", "#f59e0b", "#ef4444", "#a855f7",
  "#06b6d4", "#ec4899", "#84cc16", "#f97316", "#6366f1",
];

const FREQUENCY_OPTIONS = [
  { value: "daily", label: "Daily" },
  { value: "weekly", label: "Weekly" },
  { value: "monthly", label: "Monthly" },
  { value: "quarterly", label: "Quarterly" },
];

// ── Helpers ───────────────────────────────────────────────────────────────

function pct(v: number): string {
  return `${(safeNum(v) * 100).toFixed(1)}%`;
}

function pctRaw(v: number): string {
  return `${safeNum(v).toFixed(1)}%`;
}

function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

// ── Sub-components ────────────────────────────────────────────────────────

function RegimeCard({
  regime,
  probability,
  avgReturn,
  volatility,
  sharpe,
  maxDrawdown,
  likelyNext,
  transitionProb,
  riskAdj,
}: {
  regime: string;
  probability: number;
  avgReturn: number;
  volatility: number;
  sharpe: number;
  maxDrawdown: number;
  likelyNext: string | null;
  transitionProb: number;
  riskAdj: number;
}) {
  const color = REGIME_COLORS[regime] ?? REGIME_COLORS.unknown;
  const label = REGIME_LABELS[regime] ?? regime;
  const Icon = REGIME_ICONS[regime] ?? Gauge;

  return (
    <GlassCard
      data-testid="regime-card"
      className="p-6"
      hoverGlow={false}
    >
      <div className="flex items-center gap-3 mb-4">
        <div
          className="flex h-12 w-12 items-center justify-center rounded-full"
          style={{ backgroundColor: `${color}20` }}
        >
          <Icon size={28} weight="bold" style={{ color }} />
        </div>
        <div>
          <h3 className="text-lg font-semibold text-foreground">{label}</h3>
          <p className="text-sm text-muted-foreground">
            {pct(probability)} confidence
          </p>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 text-sm">
        <Stat label="Avg Return" value={pct(avgReturn)} positive={avgReturn > 0} />
        <Stat label="Volatility" value={pct(volatility)} />
        <Stat label="Sharpe" value={safeNum(sharpe).toFixed(2)} positive={sharpe > 0} />
        <Stat label="Max Drawdown" value={pct(maxDrawdown)} negative />
        <Stat label="Risk Adj." value={`${safeNum(riskAdj).toFixed(2)}×`} />
        {likelyNext && (
          <Stat
            label="Next Regime"
            value={`${REGIME_LABELS[likelyNext] ?? likelyNext} (${pct(transitionProb)})`}
          />
        )}
      </div>
    </GlassCard>
  );
}

function Stat({
  label,
  value,
  positive,
  negative,
}: {
  label: string;
  value: string;
  positive?: boolean;
  negative?: boolean;
}) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd
        className={cn(
          "font-medium",
          positive === true && "text-green-600 dark:text-green-400",
          negative === true && "text-red-600 dark:text-red-400",
          positive === undefined && negative === undefined && "text-foreground",
        )}
      >
        {value}
      </dd>
    </div>
  );
}

function AllocationChart({
  allocation,
  title,
}: {
  allocation: Record<string, number> | null;
  title: string;
}) {
  const data = useMemo(() => {
    if (!allocation) return [];
    return Object.entries(allocation)
      .map(([name, value]) => ({ name, value: safeNum(value) }))
      .filter(d => d.value > 0.001)
      .sort((a, b) => b.value - a.value);
  }, [allocation]);

  if (data.length === 0) {
    return (
      <div className="text-center text-muted-foreground py-8 text-sm">
        No allocation data
      </div>
    );
  }

  return (
    <div data-testid="allocation-chart">
      <h4 className="text-sm font-medium text-foreground mb-3">{title}</h4>
      <ResponsiveContainer width="100%" height={220}>
        <PieChart>
          <Pie
            data={data}
            cx="50%"
            cy="50%"
            innerRadius={50}
            outerRadius={85}
            paddingAngle={2}
            dataKey="value"
            nameKey="name"
          >
            {data.map((_, i) => (
              <Cell key={i} fill={ALLOCATION_COLORS[i % ALLOCATION_COLORS.length]} />
            ))}
          </Pie>
          <Tooltip
            formatter={(val: number) => pct(val)}
            contentStyle={{
              backgroundColor: "var(--color-card)",
              border: "1px solid var(--color-border)",
              borderRadius: "8px",
              fontSize: "12px",
            }}
          />
        </PieChart>
      </ResponsiveContainer>
      <div className="flex flex-wrap gap-2 mt-2 justify-center">
        {data.map((d, i) => (
          <span
            key={d.name}
            className="inline-flex items-center gap-1 text-xs text-muted-foreground"
          >
            <span
              className="inline-block h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: ALLOCATION_COLORS[i % ALLOCATION_COLORS.length] }}
            />
            {d.name} {pct(d.value)}
          </span>
        ))}
      </div>
    </div>
  );
}

function RebalancePlanCard({
  plan,
}: {
  plan: RoboAdvisorAnalyseResponse["rebalance_plan"];
}) {
  if (!plan) return null;

  return (
    <GlassCard
      data-testid="rebalance-plan"
      className="p-6"
      hoverGlow={false}
    >
      <div className="flex items-center gap-2 mb-4">
        <ArrowsClockwise size={20} className="text-primary" />
        <h4 className="font-semibold text-foreground">Rebalance Plan</h4>
        {plan.should_rebalance ? (
          <span className="ml-auto glass-badge-amber">
            Rebalance Needed
          </span>
        ) : (
          <span className="ml-auto glass-badge-green">
            On Target
          </span>
        )}
      </div>

      {plan.drift && Object.keys(plan.drift).length > 0 && (
        <div className="mb-4">
          <p className="text-xs font-medium text-muted-foreground mb-2">Portfolio Drift</p>
          <div className="space-y-1.5">
            {Object.entries(plan.drift).map(([asset, drift]) => (
              <div key={asset} className="flex items-center justify-between text-sm">
                <span className="text-foreground">{asset}</span>
                <span
                  className={cn(
                    "font-medium",
                    Math.abs(safeNum(drift)) > 0.05
                      ? "text-red-600 dark:text-red-400"
                      : "text-green-600 dark:text-green-400",
                  )}
                >
                  {drift > 0 ? "+" : ""}{pct(drift)}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {plan.actions && plan.actions.length > 0 && (
        <div>
          <p className="text-xs font-medium text-muted-foreground mb-2">Suggested Actions</p>
          <div className="space-y-1.5">
            {plan.actions.map((a, i) => (
              <div key={i} className="flex items-center gap-2 text-sm">
                <ArrowRight size={14} className="text-muted-foreground" />
                <span
                  className={cn(
                    "font-medium",
                    a.direction === "buy"
                      ? "text-green-600 dark:text-green-400"
                      : "text-red-600 dark:text-red-400",
                  )}
                >
                  {a.direction.toUpperCase()}
                </span>
                <span className="text-foreground">{a.asset_class}</span>
                <span className="text-muted-foreground ml-auto">{pct(a.amount)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </GlassCard>
  );
}

function HistoryTimeline({ snapshots }: { snapshots: RoboAdvisorSnapshot[] }) {
  if (snapshots.length === 0) {
    return (
      <p className="text-sm text-muted-foreground text-center py-6">
        No regime history yet. Run an analysis to start tracking.
      </p>
    );
  }

  return (
    <div data-testid="regime-history" className="space-y-3 max-h-80 overflow-y-auto pr-1">
      {snapshots.map((snap) => {
        const color = REGIME_COLORS[snap.regime] ?? REGIME_COLORS.unknown;
        return (
          <div
            key={snap.id}
            className="flex items-center gap-3 rounded-lg p-3 glass-card"
          >
            <div
              className="h-3 w-3 rounded-full flex-shrink-0"
              style={{ backgroundColor: color }}
            />
            <div className="flex-1 min-w-0">
              <span className="text-sm font-medium text-foreground">
                {REGIME_LABELS[snap.regime] ?? snap.regime}
              </span>
              <span className="text-xs text-muted-foreground ml-2">
                {pct(snap.probability)} conf.
              </span>
            </div>
            <span className="text-xs text-muted-foreground flex-shrink-0">
              {fmtDate(snap.detected_at)}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function PreferencesPanel({
  profile,
  onSave,
  isSaving,
}: {
  profile: RoboAdvisorStatusResponse["profile"];
  onSave: (data: RoboAdvisorPreferencesUpdate) => void;
  isSaving: boolean;
}) {
  const [riskScale, setRiskScale] = useState(safeNum(profile.risk_scale, 1));
  const [frequency, setFrequency] = useState(profile.rebalance_frequency ?? "monthly");
  const [driftThreshold, setDriftThreshold] = useState(safeNum(profile.drift_threshold, 0.05));
  const [autoRebalance, setAutoRebalance] = useState(profile.auto_rebalance ?? false);
  const [expanded, setExpanded] = useState(false);

  const handleSave = useCallback(() => {
    onSave({
      risk_scale: riskScale,
      rebalance_frequency: frequency,
      drift_threshold: driftThreshold,
      auto_rebalance: autoRebalance,
    });
  }, [riskScale, frequency, driftThreshold, autoRebalance, onSave]);

  return (
    <GlassCard
      data-testid="preferences-panel"
      className="p-6"
      hoverGlow={false}
    >
      <button
        onClick={() => setExpanded(e => !e)}
        className="flex items-center gap-2 w-full text-left"
        data-testid="preferences-toggle"
      >
        <Sliders size={20} className="text-primary" />
        <h4 className="font-semibold text-foreground flex-1">Preferences</h4>
        {expanded ? <CaretUp size={16} /> : <CaretDown size={16} />}
      </button>

      {expanded && (
        <div className="mt-4 space-y-4">
          {/* Risk Scale */}
          <div>
            <label className="text-sm font-medium text-foreground block mb-1">
              Risk Scale: {riskScale.toFixed(1)}×
            </label>
            <input
              type="range"
              min={0.2}
              max={2.0}
              step={0.1}
              value={riskScale}
              onChange={e => setRiskScale(Number(e.target.value))}
              className="w-full accent-primary"
              data-testid="risk-scale-slider"
            />
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Conservative (0.2×)</span>
              <span>Aggressive (2.0×)</span>
            </div>
          </div>

          {/* Rebalance Frequency */}
          <div>
            <label className="text-sm font-medium text-foreground block mb-1">
              Rebalance Frequency
            </label>
            <select
              value={frequency}
              onChange={e => setFrequency(e.target.value)}
              className="w-full glass-input"
              data-testid="frequency-select"
            >
              {FREQUENCY_OPTIONS.map(opt => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {/* Drift Threshold */}
          <div>
            <label className="text-sm font-medium text-foreground block mb-1">
              Drift Threshold: {pctRaw(driftThreshold * 100)}
            </label>
            <input
              type="range"
              min={0.01}
              max={0.50}
              step={0.01}
              value={driftThreshold}
              onChange={e => setDriftThreshold(Number(e.target.value))}
              className="w-full accent-primary"
              data-testid="drift-threshold-slider"
            />
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Tight (1%)</span>
              <span>Loose (50%)</span>
            </div>
          </div>

          {/* Auto-rebalance */}
          <div className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={autoRebalance}
              onChange={e => setAutoRebalance(e.target.checked)}
              className="accent-primary"
              data-testid="auto-rebalance-toggle"
              id="auto-rebalance"
            />
            <label htmlFor="auto-rebalance" className="text-sm text-foreground">
              Auto-rebalance when drift exceeds threshold
            </label>
          </div>

          <button
            onClick={handleSave}
            disabled={isSaving}
            className="w-full btn-accent"
            data-testid="save-preferences-btn"
          >
            {isSaving ? (
              <CircleNotch size={16} className="animate-spin mx-auto" />
            ) : (
              "Save Preferences"
            )}
          </button>
        </div>
      )}
    </GlassCard>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────

function RoboAdvisorPage() {
  const { t } = useTranslation();
  const token = useAuthStore(s => s.token);
  const queryClient = useQueryClient();
  const [showHistory, setShowHistory] = useState(false);

  // ── Queries ──────────────────────────────────────────────────────

  const statusQuery = useQuery<RoboAdvisorStatusResponse>({
    queryKey: ["robo-advisor", "status"],
    queryFn: () => roboAdvisorApi.getStatus(),
    enabled: !!token,
    staleTime: 60_000,
  });

  const historyQuery = useQuery<RoboAdvisorHistoryResponse>({
    queryKey: ["robo-advisor", "history"],
    queryFn: () => roboAdvisorApi.getHistory(20, 0),
    enabled: !!token && showHistory,
    staleTime: 120_000,
  });

  // ── Mutations ────────────────────────────────────────────────────

  const analyseMutation = useMutation({
    mutationFn: () => roboAdvisorApi.analyse({ force_refresh: true }),
    onSuccess: () => {
      toast.success("Analysis complete — regime detected");
      queryClient.invalidateQueries({ queryKey: ["robo-advisor"] });
    },
    onError: () => {
      toast.error("Analysis failed — please try again");
    },
  });

  const prefsMutation = useMutation({
    mutationFn: (data: RoboAdvisorPreferencesUpdate) =>
      roboAdvisorApi.updatePreferences(data),
    onSuccess: () => {
      toast.success("Preferences updated");
      queryClient.invalidateQueries({ queryKey: ["robo-advisor", "status"] });
    },
    onError: () => {
      toast.error("Failed to save preferences");
    },
  });

  // ── Derived state ───────────────────────────────────────────────

  const status = statusQuery.data;
  const analysis = analyseMutation.data;
  const latestSnap = status?.latest_snapshot;

  // Use analysis result if available, otherwise fall back to latest snapshot
  const regime = analysis?.regime ?? (latestSnap ? {
    regime: latestSnap.regime,
    probability: latestSnap.probability,
    avg_return: latestSnap.avg_return,
    volatility: latestSnap.volatility,
    sharpe_ratio: latestSnap.sharpe_ratio,
    max_drawdown: latestSnap.max_drawdown,
    likely_next_regime: latestSnap.likely_next_regime,
    transition_probability: latestSnap.transition_probability,
    risk_adjustment: latestSnap.risk_adjustment,
    duration_days: 0,
  } : null);

  const allocation = analysis?.allocation ?? (latestSnap ? {
    raw: latestSnap.raw_allocation ?? {},
    adjusted: latestSnap.adjusted_allocation ?? {},
  } : null);

  // ── Render ──────────────────────────────────────────────────────

  return (
    <div className="space-y-6" data-testid="robo-advisor-page">
      {/* Header */}
      <PageHeader
        title={t("nav.robo_advisor")}
        subtitle="AI-powered adaptive portfolio management"
        actions={
          <button
            onClick={() => analyseMutation.mutate()}
            disabled={analyseMutation.isPending}
            className="btn-accent inline-flex items-center gap-2"
            data-testid="analyse-btn"
          >
            {analyseMutation.isPending ? (
              <CircleNotch size={18} className="animate-spin" />
            ) : (
              <Lightning size={18} weight="bold" />
            )}
            {analyseMutation.isPending ? "Analysing..." : "Run Analysis"}
          </button>
        }
      />

      {/* Loading state */}
      {statusQuery.isLoading && (
        <div className="flex items-center justify-center py-20" data-testid="loading">
          <CircleNotch size={32} className="animate-spin text-primary" />
        </div>
      )}

      {/* Error state */}
      {statusQuery.isError && (
        <GlassCard
          className="p-6 text-center border-red-500/30"
          data-testid="error-state"
          hoverGlow={false}
        >
          <WarningCircle size={32} className="mx-auto mb-2 text-red-500" />
          <p className="text-red-700 dark:text-red-400 font-medium">
            Failed to load robo-advisor status
          </p>
          <button
            onClick={() => statusQuery.refetch()}
            className="mt-3 text-sm text-primary underline"
          >
            Retry
          </button>
        </GlassCard>
      )}

      {/* Main content */}
      {statusQuery.isSuccess && (
        <div className="grid gap-6 lg:grid-cols-3 stagger-in">
          {/* Left column — Regime + Allocation */}
          <div className="lg:col-span-2 space-y-6">
            {/* Regime card */}
            {regime ? (
              <RegimeCard
                regime={regime.regime}
                probability={regime.probability}
                avgReturn={regime.avg_return}
                volatility={regime.volatility}
                sharpe={regime.sharpe_ratio}
                maxDrawdown={regime.max_drawdown}
                likelyNext={regime.likely_next_regime}
                transitionProb={regime.transition_probability}
                riskAdj={regime.risk_adjustment}
              />
            ) : (
              <GlassCard
                className="p-8 text-center border-dashed"
                data-testid="no-regime"
                hoverGlow={false}
              >
                <Info size={32} className="mx-auto mb-3 text-muted-foreground" />
                <p className="text-muted-foreground font-medium">
                  No regime detected yet
                </p>
                <p className="text-sm text-muted-foreground mt-1">
                  Click &quot;Run Analysis&quot; to detect the current market regime
                </p>
              </GlassCard>
            )}

            {/* Allocation charts */}
            {allocation && (
              <div className="grid gap-6 sm:grid-cols-2 stagger-in">
                <GlassCard className="p-5" hoverGlow={false}>
                  <AllocationChart
                    allocation={allocation.raw}
                    title="Base Allocation"
                  />
                </GlassCard>
                <GlassCard className="p-5" hoverGlow={false}>
                  <AllocationChart
                    allocation={allocation.adjusted}
                    title="Risk-Adjusted"
                  />
                </GlassCard>
              </div>
            )}

            {/* Rebalance Plan */}
            {analysis?.rebalance_plan && (
              <RebalancePlanCard plan={analysis.rebalance_plan} />
            )}
          </div>

          {/* Right column — Preferences + History */}
          <div className="space-y-6">
            {/* Profile summary */}
            {status?.profile && (
              <GlassCard className="p-5" data-testid="profile-summary" hoverGlow={false}>
                <div className="flex items-center gap-2 mb-3">
                  <Gauge size={18} className="text-primary" />
                  <h4 className="font-semibold text-foreground text-sm">Profile</h4>
                </div>
                <dl className="space-y-2 text-sm">
                  <div className="flex justify-between">
                    <dt className="text-muted-foreground">Risk Scale</dt>
                    <dd className="font-medium text-foreground">{safeNum(status.profile.risk_scale).toFixed(1)}×</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-muted-foreground">Frequency</dt>
                    <dd className="font-medium text-foreground capitalize">{status.profile.rebalance_frequency}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-muted-foreground">Drift Threshold</dt>
                    <dd className="font-medium text-foreground">{pctRaw(safeNum(status.profile.drift_threshold) * 100)}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-muted-foreground">Auto-Rebalance</dt>
                    <dd className="font-medium text-foreground">
                      {status.profile.auto_rebalance ? (
                        <CheckCircle size={16} className="text-green-500 inline" />
                      ) : "Off"}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-muted-foreground">Benchmark</dt>
                    <dd className="font-medium text-foreground">{status.profile.benchmark_symbol ?? "SPY"}</dd>
                  </div>
                </dl>
              </GlassCard>
            )}

            {/* Preferences editor */}
            {status?.profile && (
              <PreferencesPanel
                profile={status.profile}
                onSave={prefsMutation.mutate}
                isSaving={prefsMutation.isPending}
              />
            )}

            {/* Regime History */}
            <GlassCard className="p-5" hoverGlow={false}>
              <button
                onClick={() => setShowHistory(h => !h)}
                className="flex items-center gap-2 w-full text-left"
                data-testid="history-toggle"
              >
                <Clock size={18} className="text-primary" />
                <h4 className="font-semibold text-foreground text-sm flex-1">
                  Regime History
                </h4>
                {showHistory ? <CaretUp size={14} /> : <CaretDown size={14} />}
              </button>

              {showHistory && (
                <div className="mt-4">
                  {historyQuery.isLoading ? (
                    <div className="flex justify-center py-4">
                      <CircleNotch size={20} className="animate-spin text-primary" />
                    </div>
                  ) : historyQuery.isSuccess ? (
                    <HistoryTimeline
                      snapshots={historyQuery.data.snapshots}
                    />
                  ) : (
                    <p className="text-sm text-muted-foreground text-center py-4">
                      Failed to load history
                    </p>
                  )}
                </div>
              )}
            </GlassCard>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Export with Auth ───────────────────────────────────────────────────────

export default function RoboAdvisorRoute() {
  return (
    <AuthGuard>
      <AuthenticatedLayout>
        <RoboAdvisorPage />
      </AuthenticatedLayout>
    </AuthGuard>
  );
}
