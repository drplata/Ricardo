/**
 * RL Lab Dashboard (Phase 3)
 *
 * AI-powered reinforcement learning portfolio optimization lab:
 * - Create RL models with configurable reward functions & hyperparameters
 * - Monitor training progress with real-time polling
 * - View train/val/test performance metrics
 * - Deploy trained models to live portfolios
 * - Get allocation recommendations from trained models
 *
 * Data flow:  GET /rl/models on mount,
 *             GET /rl/models/{id}/status polled every 5s while training,
 *             POST /rl/models to create, POST .../deploy|predict on action.
 */
"use client";

import { useState, useMemo, useCallback } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  CircleNotch,
  WarningCircle,
  Flask,
  Trash,
  Rocket,
  ChartBar,
  Plus,
  CaretDown,
  CaretUp,
  CheckCircle,
  XCircle,
  Clock,
  Eye,
  ArrowRight,
  X,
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
  Legend,
} from "recharts";
import { toast } from "sonner";
import { rlLabApi, useAuthStore } from "@/lib/api";
import type {
  RLModel,
  RLModelMetrics,
  RLModelCreateRequest,
  RLPredictResponse,
  RLDeployResponse,
} from "@/types/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { AuthGuard } from "@/components/AuthGuard";
import { GlassCard, PageHeader } from "@/components/ui/GlassCard";
import { useTranslation } from "@/lib/i18n";
import { cn, safeNum } from "@/lib/utils";

// ── Constants ─────────────────────────────────────────────────────────────

const STATUS_CONFIG: Record<string, { color: string; bg: string; label: string }> = {
  pending: { color: "text-gray-500", bg: "bg-gray-500/10", label: "Pending" },
  training: { color: "text-blue-500", bg: "bg-blue-500/10", label: "Training" },
  validating: { color: "text-amber-500", bg: "bg-amber-500/10", label: "Validating" },
  ready: { color: "text-green-500", bg: "bg-green-500/10", label: "Ready" },
  deployed: { color: "text-purple-500", bg: "bg-purple-500/10", label: "Deployed" },
  failed: { color: "text-red-500", bg: "bg-red-500/10", label: "Failed" },
  archived: { color: "text-gray-400", bg: "bg-gray-400/10", label: "Archived" },
};

const ALLOCATION_COLORS = [
  "#3b82f6", "#22c55e", "#f59e0b", "#ef4444", "#a855f7",
  "#06b6d4", "#ec4899", "#84cc16", "#f97316", "#6366f1",
  "#14b8a6", "#f43f5e", "#8b5cf6", "#0ea5e9", "#d946ef",
  "#facc15", "#2dd4bf", "#fb923c", "#818cf8", "#4ade80",
];

const DEFAULT_REWARD: Record<string, number> = {
  sharpe: 0.4,
  sortino: 0.3,
  max_drawdown: 0.2,
  txn_cost: 0.1,
};

const DEFAULT_TRAINING_PARAMS = {
  total_timesteps: 100_000,
  learning_rate: 0.0003,
  lookback: 60,
};

// ── Helpers ───────────────────────────────────────────────────────────────

function pctStr(v: number | null | undefined): string {
  if (v == null) return "—";
  return `${(safeNum(v) * 100).toFixed(2)}%`;
}

function numStr(v: number | null | undefined, decimals = 2): string {
  if (v == null) return "—";
  return safeNum(v).toFixed(decimals);
}

function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

// ── Status Badge ──────────────────────────────────────────────────────────

function StatusBadge({ status }: { status: string }) {
  const cfg = STATUS_CONFIG[status] ?? { color: "text-gray-500", bg: "bg-gray-500/10", label: "Pending" };
  const isTraining = status === "training" || status === "validating";

  return (
    <span
      data-testid="status-badge"
      className={cn(
        "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium",
        cfg.bg,
        cfg.color,
      )}
    >
      {isTraining && <CircleNotch size={12} className="animate-spin" />}
      {status === "ready" && <CheckCircle size={12} />}
      {status === "failed" && <XCircle size={12} />}
      {status === "deployed" && <Rocket size={12} />}
      {cfg.label}
    </span>
  );
}

// ── Metrics Display ───────────────────────────────────────────────────────

function MetricsColumn({
  title,
  metrics,
  highlight,
}: {
  title: string;
  metrics: RLModelMetrics | null | undefined;
  highlight?: boolean;
}) {
  if (!metrics) {
    return (
      <div className="text-center py-6">
        <p className="text-sm text-muted-foreground">No {title.toLowerCase()} data</p>
      </div>
    );
  }

  const rows = [
    { label: "Total Return", value: pctStr(metrics.total_return), positive: (metrics.total_return ?? 0) > 0 },
    { label: "Ann. Return", value: pctStr(metrics.annualised_return), positive: (metrics.annualised_return ?? 0) > 0 },
    { label: "Ann. Volatility", value: pctStr(metrics.annualised_volatility) },
    { label: "Sharpe Ratio", value: numStr(metrics.sharpe_ratio), positive: (metrics.sharpe_ratio ?? 0) > 0 },
    { label: "Max Drawdown", value: pctStr(metrics.max_drawdown), negative: true },
    { label: "Calmar Ratio", value: numStr(metrics.calmar_ratio), positive: (metrics.calmar_ratio ?? 0) > 0 },
  ];

  return (
    <div className={cn("rounded-xl p-4", highlight ? "bg-primary/5 ring-1 ring-primary/20" : "bg-muted/30")}>
      <h4 className="text-sm font-semibold text-foreground mb-3 text-center">{title}</h4>
      <dl className="space-y-2">
        {rows.map((r) => (
          <div key={r.label} className="flex justify-between text-sm">
            <dt className="text-muted-foreground">{r.label}</dt>
            <dd
              className={cn(
                "font-medium tabular-nums",
                r.positive === true && "text-green-600 dark:text-green-400",
                r.negative === true && "text-red-600 dark:text-red-400",
                r.positive === undefined && r.negative === undefined && "text-foreground",
              )}
            >
              {r.value}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

// ── Allocation Weights Chart ──────────────────────────────────────────────

function WeightsChart({ weights }: { weights: Record<string, number> }) {
  const data = useMemo(
    () =>
      Object.entries(weights)
        .map(([name, value]) => ({ name, value: safeNum(value) }))
        .filter((d) => d.value > 0.001)
        .sort((a, b) => b.value - a.value),
    [weights],
  );

  if (data.length === 0) return null;

  return (
    <div data-testid="weights-chart">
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
            formatter={(val: number) => `${(val * 100).toFixed(1)}%`}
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
            {d.name} {(d.value * 100).toFixed(1)}%
          </span>
        ))}
      </div>
    </div>
  );
}

// ── Metrics Comparison Bar Chart ──────────────────────────────────────────

function MetricsComparisonChart({ model }: { model: RLModel }) {
  const data = useMemo(() => {
    const metrics: { name: string; Train: number; Validation: number; Test: number }[] = [];
    const keys: { key: keyof RLModelMetrics; label: string; mult: number }[] = [
      { key: "annualised_return", label: "Ann. Return", mult: 100 },
      { key: "annualised_volatility", label: "Volatility", mult: 100 },
      { key: "sharpe_ratio", label: "Sharpe", mult: 1 },
      { key: "max_drawdown", label: "Max DD", mult: 100 },
      { key: "calmar_ratio", label: "Calmar", mult: 1 },
    ];

    for (const { key, label, mult } of keys) {
      metrics.push({
        name: label,
        Train: safeNum(model.train_metrics?.[key] as number) * mult,
        Validation: safeNum(model.val_metrics?.[key] as number) * mult,
        Test: safeNum(model.test_metrics?.[key] as number) * mult,
      });
    }
    return metrics;
  }, [model]);

  if (!model.train_metrics && !model.val_metrics && !model.test_metrics) return null;

  return (
    <div data-testid="metrics-comparison-chart">
      <h4 className="text-sm font-semibold text-foreground mb-3">Performance Comparison</h4>
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={data} margin={{ top: 5, right: 10, left: 10, bottom: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis dataKey="name" tick={{ fontSize: 11, fill: "var(--color-muted-foreground)" }} />
          <YAxis tick={{ fontSize: 11, fill: "var(--color-muted-foreground)" }} />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-card)",
              border: "1px solid var(--color-border)",
              borderRadius: "8px",
              fontSize: "12px",
            }}
          />
          <Legend wrapperStyle={{ fontSize: "12px" }} />
          <Bar dataKey="Train" fill="#3b82f6" radius={[2, 2, 0, 0]} />
          <Bar dataKey="Validation" fill="#22c55e" radius={[2, 2, 0, 0]} />
          <Bar dataKey="Test" fill="#f59e0b" radius={[2, 2, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

// ── Create Model Form ─────────────────────────────────────────────────────

function CreateModelForm({ onCreated }: { onCreated: () => void }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [symbolInput, setSymbolInput] = useState("");
  const [symbols, setSymbols] = useState<string[]>([]);
  const [reward, setReward] = useState<Record<string, number>>({ ...DEFAULT_REWARD });
  const [params, setParams] = useState({ ...DEFAULT_TRAINING_PARAMS });

  const createMutation = useMutation({
    mutationFn: (data: RLModelCreateRequest) => rlLabApi.create(data),
    onSuccess: (resp) => {
      toast.success(`Model created! Training started (ID: ${resp.id})`);
      // Reset form
      setName("");
      setDescription("");
      setSymbols([]);
      setSymbolInput("");
      setReward({ ...DEFAULT_REWARD });
      setParams({ ...DEFAULT_TRAINING_PARAMS });
      setOpen(false);
      onCreated();
    },
    onError: (err: Error & { response?: { data?: { detail?: string } } }) => {
      toast.error(err.response?.data?.detail || "Failed to create model");
    },
  });

  const addSymbol = useCallback(() => {
    const ticker = symbolInput.trim().toUpperCase();
    if (ticker && !symbols.includes(ticker) && symbols.length < 20) {
      setSymbols((prev) => [...prev, ticker]);
      setSymbolInput("");
    }
  }, [symbolInput, symbols]);

  const removeSymbol = useCallback((sym: string) => {
    setSymbols((prev) => prev.filter((s) => s !== sym));
  }, []);

  const handleSubmit = useCallback(() => {
    if (!name.trim()) {
      toast.error("Model name is required");
      return;
    }
    if (symbols.length < 2) {
      toast.error("At least 2 symbols required");
      return;
    }
    createMutation.mutate({
      name: name.trim(),
      description: description.trim() || undefined,
      symbols,
      reward_config: reward,
      training_params: params,
    });
  }, [name, description, symbols, reward, params, createMutation]);

  const updateReward = useCallback((key: string, value: number) => {
    setReward((prev) => ({ ...prev, [key]: value }));
  }, []);

  return (
    <GlassCard className="p-6 mb-6" hoverGlow={false} data-testid="create-model-form">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="flex items-center justify-between w-full text-left"
      >
        <div className="flex items-center gap-2">
          <Plus size={20} className="text-primary" />
          <h3 className="text-lg font-semibold text-foreground">
            {t("rl_lab.create_model")}
          </h3>
        </div>
        {open ? (
          <CaretUp size={20} className="text-muted-foreground" />
        ) : (
          <CaretDown size={20} className="text-muted-foreground" />
        )}
      </button>

      {open && (
        <div className="mt-6 space-y-6">
          {/* Name & Description */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-foreground mb-1">
                {t("rl_lab.model_name")}
              </label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="My RL Strategy"
                maxLength={100}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                data-testid="model-name-input"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-foreground mb-1">
                {t("rl_lab.description")}
              </label>
              <input
                type="text"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Optional description"
                maxLength={500}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                data-testid="model-description-input"
              />
            </div>
          </div>

          {/* Symbols */}
          <div>
            <label className="block text-sm font-medium text-foreground mb-1">
              {t("rl_lab.symbols")} ({symbols.length}/20)
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={symbolInput}
                onChange={(e) => setSymbolInput(e.target.value.toUpperCase())}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addSymbol();
                  }
                }}
                placeholder="AAPL"
                maxLength={10}
                className="flex-1 rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                data-testid="symbol-input"
              />
              <button
                type="button"
                onClick={addSymbol}
                disabled={!symbolInput.trim() || symbols.length >= 20}
                className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                Add
              </button>
            </div>
            {symbols.length > 0 && (
              <div className="flex flex-wrap gap-2 mt-2">
                {symbols.map((sym) => (
                  <span
                    key={sym}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-primary/10 text-primary text-xs font-medium"
                  >
                    {sym}
                    <button
                      type="button"
                      onClick={() => removeSymbol(sym)}
                      className="hover:text-red-500 transition-colors"
                    >
                      <X size={12} />
                    </button>
                  </span>
                ))}
              </div>
            )}
            {symbols.length > 0 && symbols.length < 2 && (
              <p className="text-xs text-amber-500 mt-1">Add at least 2 symbols</p>
            )}
          </div>

          {/* Reward Configuration */}
          <div>
            <label className="block text-sm font-medium text-foreground mb-3">
              {t("rl_lab.reward_config")}
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {Object.entries(reward).map(([key, value]) => (
                <div key={key}>
                  <div className="flex justify-between text-xs text-muted-foreground mb-1">
                    <span className="capitalize">{key.replace("_", " ")}</span>
                    <span className="tabular-nums font-medium">{value.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={value}
                    onChange={(e) => updateReward(key, parseFloat(e.target.value))}
                    className="w-full accent-primary"
                    data-testid={`reward-slider-${key}`}
                  />
                </div>
              ))}
            </div>
          </div>

          {/* Training Parameters */}
          <div>
            <label className="block text-sm font-medium text-foreground mb-3">
              {t("rl_lab.training_params")}
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <div className="flex justify-between text-xs text-muted-foreground mb-1">
                  <span>{t("rl_lab.total_timesteps")}</span>
                  <span className="tabular-nums font-medium">
                    {(params.total_timesteps / 1000).toFixed(0)}k
                  </span>
                </div>
                <input
                  type="range"
                  min={50000}
                  max={500000}
                  step={10000}
                  value={params.total_timesteps}
                  onChange={(e) =>
                    setParams((p) => ({ ...p, total_timesteps: parseInt(e.target.value) }))
                  }
                  className="w-full accent-primary"
                  data-testid="timesteps-slider"
                />
              </div>
              <div>
                <div className="flex justify-between text-xs text-muted-foreground mb-1">
                  <span>{t("rl_lab.learning_rate")}</span>
                  <span className="tabular-nums font-medium">{params.learning_rate.toExponential(1)}</span>
                </div>
                <input
                  type="range"
                  min={-4}
                  max={-2}
                  step={0.1}
                  value={Math.log10(params.learning_rate)}
                  onChange={(e) =>
                    setParams((p) => ({
                      ...p,
                      learning_rate: Math.pow(10, parseFloat(e.target.value)),
                    }))
                  }
                  className="w-full accent-primary"
                  data-testid="learning-rate-slider"
                />
              </div>
              <div>
                <div className="flex justify-between text-xs text-muted-foreground mb-1">
                  <span>{t("rl_lab.lookback")}</span>
                  <span className="tabular-nums font-medium">{params.lookback}d</span>
                </div>
                <input
                  type="range"
                  min={30}
                  max={120}
                  step={5}
                  value={params.lookback}
                  onChange={(e) =>
                    setParams((p) => ({ ...p, lookback: parseInt(e.target.value) }))
                  }
                  className="w-full accent-primary"
                  data-testid="lookback-slider"
                />
              </div>
            </div>
          </div>

          {/* Submit */}
          <div className="flex justify-end">
            <button
              type="button"
              onClick={handleSubmit}
              disabled={createMutation.isPending || symbols.length < 2 || !name.trim()}
              className="flex items-center gap-2 rounded-lg bg-primary px-6 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              data-testid="train-button"
            >
              {createMutation.isPending ? (
                <CircleNotch size={16} className="animate-spin" />
              ) : (
                <Flask size={16} />
              )}
              {t("rl_lab.train")}
            </button>
          </div>
        </div>
      )}
    </GlassCard>
  );
}

// ── Training Progress Bar ─────────────────────────────────────────────────

function TrainingProgress({ model }: { model: RLModel }) {
  const isActive = model.status === "training" || model.status === "validating";

  // Poll status every 5 seconds while training
  const { data: statusData } = useQuery({
    queryKey: ["rl-model-status", model.id],
    queryFn: () => rlLabApi.getStatus(model.id),
    refetchInterval: isActive ? 5000 : false,
    enabled: isActive,
  });

  const progress = statusData?.progress_pct ?? model.progress_pct ?? 0;
  const status = statusData?.status ?? model.status;

  if (!isActive && status !== "pending") return null;

  return (
    <div data-testid="training-progress" className="mt-3">
      <div className="flex justify-between text-xs text-muted-foreground mb-1">
        <span className="capitalize">{status === "pending" ? "Queued" : status}...</span>
        <span className="tabular-nums font-medium">{progress}%</span>
      </div>
      <div className="h-2 rounded-full bg-muted overflow-hidden">
        <div
          className={cn(
            "h-full rounded-full transition-all duration-500",
            status === "training" && "bg-blue-500",
            status === "validating" && "bg-amber-500",
            status === "pending" && "bg-gray-400",
          )}
          style={{ width: `${Math.min(progress, 100)}%` }}
        />
      </div>
      {statusData?.error_message && (
        <p className="text-xs text-red-500 mt-1">{statusData.error_message}</p>
      )}
    </div>
  );
}

// ── Model Detail Panel ────────────────────────────────────────────────────

function ModelDetail({
  model,
  onClose,
  onDeploy,
  onPredict,
}: {
  model: RLModel;
  onClose: () => void;
  onDeploy: (id: number) => void;
  onPredict: (id: number) => void;
}) {
  const { t } = useTranslation();

  return (
    <GlassCard className="p-6 mb-6" hoverGlow={false} data-testid="model-detail">
      {/* Header */}
      <div className="flex items-start justify-between mb-6">
        <div>
          <h3 className="text-lg font-semibold text-foreground">{model.name}</h3>
          {model.description && (
            <p className="text-sm text-muted-foreground mt-1">{model.description}</p>
          )}
          <div className="flex items-center gap-3 mt-2">
            <StatusBadge status={model.status} />
            <span className="text-xs text-muted-foreground">
              Created {fmtDate(model.created_at)}
            </span>
            {model.trained_at && (
              <span className="text-xs text-muted-foreground">
                Trained {fmtDate(model.trained_at)}
              </span>
            )}
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="text-muted-foreground hover:text-foreground transition-colors"
        >
          <X size={20} />
        </button>
      </div>

      {/* Config Summary */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        <div className="rounded-xl bg-muted/30 p-4">
          <h4 className="text-sm font-semibold text-foreground mb-2">Symbols</h4>
          <div className="flex flex-wrap gap-1.5">
            {model.symbols.map((sym) => (
              <span
                key={sym}
                className="px-2 py-0.5 rounded bg-primary/10 text-primary text-xs font-medium"
              >
                {sym}
              </span>
            ))}
          </div>
        </div>
        <div className="rounded-xl bg-muted/30 p-4">
          <h4 className="text-sm font-semibold text-foreground mb-2">Configuration</h4>
          <div className="grid grid-cols-2 gap-2 text-xs">
            {Object.entries(model.reward_config || {}).map(([k, v]) => (
              <div key={k} className="flex justify-between">
                <span className="text-muted-foreground capitalize">{k.replace("_", " ")}</span>
                <span className="font-medium text-foreground tabular-nums">{Number(v).toFixed(2)}</span>
              </div>
            ))}
            {Object.entries(model.training_params || {}).map(([k, v]) => (
              <div key={k} className="flex justify-between">
                <span className="text-muted-foreground capitalize">{k.replace("_", " ")}</span>
                <span className="font-medium text-foreground tabular-nums">
                  {k === "learning_rate" ? Number(v).toExponential(1) : String(v)}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Training Progress (if still training) */}
      <TrainingProgress model={model} />

      {/* Metrics Comparison */}
      {(model.train_metrics || model.val_metrics || model.test_metrics) && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6 mt-6">
            <MetricsColumn title="Train" metrics={model.train_metrics} />
            <MetricsColumn title="Validation" metrics={model.val_metrics} highlight />
            <MetricsColumn title="Test" metrics={model.test_metrics} />
          </div>
          <MetricsComparisonChart model={model} />
        </>
      )}

      {/* Error Message */}
      {model.error_message && (
        <div className="mt-4 p-3 rounded-lg bg-red-500/10 text-red-500 text-sm">
          <div className="flex items-start gap-2">
            <WarningCircle size={16} className="mt-0.5 flex-shrink-0" />
            <span>{model.error_message}</span>
          </div>
        </div>
      )}

      {/* Actions */}
      <div className="flex items-center gap-3 mt-6">
        {model.status === "ready" && (
          <button
            type="button"
            onClick={() => onDeploy(model.id)}
            className="flex items-center gap-2 rounded-lg bg-purple-600 px-4 py-2 text-sm font-medium text-white hover:bg-purple-700 transition-colors"
            data-testid="deploy-button"
          >
            <Rocket size={16} />
            {t("rl_lab.deploy")}
          </button>
        )}
        {(model.status === "ready" || model.status === "deployed") && (
          <button
            type="button"
            onClick={() => onPredict(model.id)}
            className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 transition-colors"
            data-testid="predict-button"
          >
            <ChartBar size={16} />
            {t("rl_lab.predict")}
          </button>
        )}
        {model.deployed_portfolio_id && (
          <a
            href={`/portfolios/${model.deployed_portfolio_id}`}
            className="flex items-center gap-1.5 text-sm text-primary hover:underline"
          >
            View Portfolio <ArrowRight size={14} />
          </a>
        )}
      </div>
    </GlassCard>
  );
}

// ── Prediction Result Modal ───────────────────────────────────────────────

function PredictionResult({
  data,
  onClose,
}: {
  data: RLPredictResponse;
  onClose: () => void;
}) {
  return (
    <GlassCard className="p-6 mb-6" hoverGlow={false} data-testid="prediction-result">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold text-foreground">Allocation Recommendation</h3>
        <button
          type="button"
          onClick={onClose}
          className="text-muted-foreground hover:text-foreground transition-colors"
        >
          <X size={20} />
        </button>
      </div>
      <p className="text-sm text-muted-foreground mb-4">
        Method: <span className="font-medium text-foreground">{data.method}</span>
      </p>
      <WeightsChart weights={data.weights} />
    </GlassCard>
  );
}

// ── Models Table ──────────────────────────────────────────────────────────

function ModelsTable({
  models,
  onView,
  onDeploy,
  onPredict,
  onDelete,
}: {
  models: RLModel[];
  onView: (model: RLModel) => void;
  onDeploy: (id: number) => void;
  onPredict: (id: number) => void;
  onDelete: (id: number) => void;
}) {
  const { t } = useTranslation();

  if (models.length === 0) {
    return (
      <GlassCard className="p-12 text-center" hoverGlow={false} data-testid="empty-state">
        <Flask size={48} className="mx-auto text-muted-foreground mb-4" />
        <p className="text-muted-foreground">{t("rl_lab.no_models")}</p>
      </GlassCard>
    );
  }

  return (
    <GlassCard className="overflow-hidden" hoverGlow={false} data-testid="models-table">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border">
              <th className="text-left px-4 py-3 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                Name
              </th>
              <th className="text-left px-4 py-3 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                {t("rl_lab.status")}
              </th>
              <th className="text-left px-4 py-3 text-xs font-semibold text-muted-foreground uppercase tracking-wider hidden md:table-cell">
                {t("rl_lab.symbols")}
              </th>
              <th className="text-right px-4 py-3 text-xs font-semibold text-muted-foreground uppercase tracking-wider hidden lg:table-cell">
                {t("rl_lab.sharpe_val")}
              </th>
              <th className="text-right px-4 py-3 text-xs font-semibold text-muted-foreground uppercase tracking-wider hidden lg:table-cell">
                Created
              </th>
              <th className="text-right px-4 py-3 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                Actions
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {models.map((model) => (
              <tr
                key={model.id}
                className="hover:bg-muted/30 transition-colors"
                data-testid={`model-row-${model.id}`}
              >
                <td className="px-4 py-3">
                  <div className="font-medium text-foreground">{model.name}</div>
                  {model.description && (
                    <div className="text-xs text-muted-foreground truncate max-w-[200px]">
                      {model.description}
                    </div>
                  )}
                  <TrainingProgress model={model} />
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={model.status} />
                </td>
                <td className="px-4 py-3 hidden md:table-cell">
                  <div className="flex flex-wrap gap-1 max-w-[200px]">
                    {model.symbols.slice(0, 5).map((s) => (
                      <span
                        key={s}
                        className="px-1.5 py-0.5 rounded bg-muted text-xs text-muted-foreground"
                      >
                        {s}
                      </span>
                    ))}
                    {model.symbols.length > 5 && (
                      <span className="text-xs text-muted-foreground">
                        +{model.symbols.length - 5}
                      </span>
                    )}
                  </div>
                </td>
                <td className="px-4 py-3 text-right hidden lg:table-cell">
                  <span className="tabular-nums text-foreground font-medium">
                    {model.val_metrics?.sharpe_ratio != null
                      ? numStr(model.val_metrics.sharpe_ratio)
                      : "—"}
                  </span>
                </td>
                <td className="px-4 py-3 text-right text-xs text-muted-foreground hidden lg:table-cell">
                  {fmtDate(model.created_at)}
                </td>
                <td className="px-4 py-3">
                  <div className="flex items-center justify-end gap-1">
                    <button
                      type="button"
                      onClick={() => onView(model)}
                      className="p-1.5 rounded-lg hover:bg-muted transition-colors text-muted-foreground hover:text-foreground"
                      title="View details"
                      data-testid={`view-btn-${model.id}`}
                    >
                      <Eye size={16} />
                    </button>
                    {model.status === "ready" && (
                      <button
                        type="button"
                        onClick={() => onDeploy(model.id)}
                        className="p-1.5 rounded-lg hover:bg-purple-500/10 transition-colors text-muted-foreground hover:text-purple-500"
                        title="Deploy to portfolio"
                        data-testid={`deploy-btn-${model.id}`}
                      >
                        <Rocket size={16} />
                      </button>
                    )}
                    {(model.status === "ready" || model.status === "deployed") && (
                      <button
                        type="button"
                        onClick={() => onPredict(model.id)}
                        className="p-1.5 rounded-lg hover:bg-blue-500/10 transition-colors text-muted-foreground hover:text-blue-500"
                        title="Get allocation"
                        data-testid={`predict-btn-${model.id}`}
                      >
                        <ChartBar size={16} />
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => onDelete(model.id)}
                      className="p-1.5 rounded-lg hover:bg-red-500/10 transition-colors text-muted-foreground hover:text-red-500"
                      title="Archive model"
                      data-testid={`delete-btn-${model.id}`}
                    >
                      <Trash size={16} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </GlassCard>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────

function RLLabContent() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [selectedModel, setSelectedModel] = useState<RLModel | null>(null);
  const [prediction, setPrediction] = useState<RLPredictResponse | null>(null);

  // Fetch all models
  const {
    data: models,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["rl-models"],
    queryFn: () => rlLabApi.list(),
  });

  // Deploy mutation
  const deployMutation = useMutation({
    mutationFn: (id: number) => rlLabApi.deploy(id),
    onSuccess: (resp: RLDeployResponse) => {
      toast.success(`Deployed to portfolio "${resp.portfolio_name}"`);
      queryClient.invalidateQueries({ queryKey: ["rl-models"] });
      setSelectedModel(null);
    },
    onError: (err: Error & { response?: { data?: { detail?: string } } }) => {
      toast.error(err.response?.data?.detail || "Failed to deploy model");
    },
  });

  // Predict mutation
  const predictMutation = useMutation({
    mutationFn: (id: number) => rlLabApi.predict(id),
    onSuccess: (resp: RLPredictResponse) => {
      setPrediction(resp);
    },
    onError: (err: Error & { response?: { data?: { detail?: string } } }) => {
      toast.error(err.response?.data?.detail || "Failed to get prediction");
    },
  });

  // Delete mutation
  const deleteMutation = useMutation({
    mutationFn: (id: number) => rlLabApi.delete(id),
    onSuccess: () => {
      toast.success("Model archived");
      queryClient.invalidateQueries({ queryKey: ["rl-models"] });
      if (selectedModel) setSelectedModel(null);
    },
    onError: (err: Error & { response?: { data?: { detail?: string } } }) => {
      toast.error(err.response?.data?.detail || "Failed to archive model");
    },
  });

  const handleCreated = useCallback(() => {
    queryClient.invalidateQueries({ queryKey: ["rl-models"] });
  }, [queryClient]);

  const handleDeploy = useCallback(
    (id: number) => {
      if (deployMutation.isPending) return;
      deployMutation.mutate(id);
    },
    [deployMutation],
  );

  const handlePredict = useCallback(
    (id: number) => {
      if (predictMutation.isPending) return;
      predictMutation.mutate(id);
    },
    [predictMutation],
  );

  const handleDelete = useCallback(
    (id: number) => {
      if (deleteMutation.isPending) return;
      deleteMutation.mutate(id);
    },
    [deleteMutation],
  );

  // Sort models: active first, then by created_at descending
  const sortedModels = useMemo(() => {
    if (!models) return [];
    const statusOrder: Record<string, number> = {
      training: 0,
      validating: 1,
      pending: 2,
      ready: 3,
      deployed: 4,
      failed: 5,
      archived: 6,
    };
    return [...models].sort((a, b) => {
      const oa = statusOrder[a.status] ?? 9;
      const ob = statusOrder[b.status] ?? 9;
      if (oa !== ob) return oa - ob;
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
    });
  }, [models]);

  return (
    <>
      <PageHeader
        title={t("rl_lab.title")}
        subtitle={t("rl_lab.subtitle")}
        actions={
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-secondary/10 text-secondary text-xs font-medium">
            <Flask size={14} />
            AI
          </span>
        }
      />

      {/* Prediction Result */}
      {prediction && (
        <PredictionResult data={prediction} onClose={() => setPrediction(null)} />
      )}

      {/* Model Detail */}
      {selectedModel && (
        <ModelDetail
          model={selectedModel}
          onClose={() => setSelectedModel(null)}
          onDeploy={handleDeploy}
          onPredict={handlePredict}
        />
      )}

      {/* Create Form */}
      <CreateModelForm onCreated={handleCreated} />

      {/* Loading / Error States */}
      {isLoading && (
        <div className="flex items-center justify-center py-16" data-testid="loading-state">
          <CircleNotch size={32} className="animate-spin text-primary" />
        </div>
      )}
      {error && (
        <GlassCard className="p-8 text-center" hoverGlow={false} data-testid="error-state">
          <WarningCircle size={32} className="mx-auto text-red-500 mb-2" />
          <p className="text-sm text-red-500">Failed to load models. Please try again.</p>
        </GlassCard>
      )}

      {/* Models Table */}
      {!isLoading && !error && (
        <ModelsTable
          models={sortedModels}
          onView={setSelectedModel}
          onDeploy={handleDeploy}
          onPredict={handlePredict}
          onDelete={handleDelete}
        />
      )}
    </>
  );
}

export default function RLLabPage() {
  return (
    <AuthGuard>
      <AuthenticatedLayout>
        <div className="container max-w-7xl mx-auto px-4 py-8">
          <RLLabContent />
        </div>
      </AuthenticatedLayout>
    </AuthGuard>
  );
}
