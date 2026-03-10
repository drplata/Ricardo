"use client";

import { useState, useEffect } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  MagnifyingGlass,
  Plus,
  Trash,
  Info,
  Funnel,
  Lightning,
  Users,
  Eye,
  EyeSlash,
  PencilSimple,
  Globe,
  ChartLine,
  TrendUp,
  TrendDown,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import { kpiApi, customStrategyApi, useAuthStore } from "@/lib/api";
import { useTranslation } from "@/lib/i18n";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { ConfirmDialog } from "@/components/LazyConfirmDialog";
import { PageHeader, GlassCard } from "@/components/ui/GlassCard";

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

interface KPI {
  id: number;
  name: string;
  key: string;
  category: string;
  description: string;
  unit: string;
  default_operator: string;
  default_threshold: number;
  min_value: number | null;
  max_value: number | null;
}

interface KPISelection {
  kpi: KPI;
  operator: string;
  threshold_value: number;
  threshold_value_upper?: number;
  priority: number;
}

interface CustomStrategy {
  id: number;
  name: string;
  slug: string;
  description: string;
  risk_level: number;
  time_horizon: string;
  investment_category: string;
  is_published: boolean;
  used_count: number;
  kpi_selections: Array<{
    kpi_name: string;
    kpi_key: string;
    kpi_category: string;
    operator: string;
    threshold_value: number;
    threshold_value_upper?: number;
    priority: number;
  }>;
  created_at: string;
}

/* ------------------------------------------------------------------ */
/*  Constants                                                          */
/* ------------------------------------------------------------------ */

const OPERATORS = [
  { value: ">", label: ">" },
  { value: "<", label: "<" },
  { value: ">=", label: "≥" },
  { value: "<=", label: "≤" },
  { value: "between", label: "Between" },
  { value: "==", label: "=" },
];

const RISK_LEVELS = Array.from({ length: 10 }, (_, i) => i + 1);

const TIME_HORIZONS = [
  { value: "short", label: "Short-term (days–weeks)" },
  { value: "medium", label: "Medium-term (weeks–months)" },
  { value: "long", label: "Long-term (months–years)" },
];

const CATEGORIES = [
  "value", "growth", "income", "momentum", "quality", "dividend",
  "defensive", "tech", "quantitative", "custom",
];

const CATEGORY_COLORS: Record<string, string> = {
  fundamental: "bg-blue-500/20 text-blue-400",
  technical: "bg-primary/20 text-primary",
  risk: "bg-red-500/20 text-red-400",
  sentiment: "bg-amber-500/20 text-amber-400",
  growth: "bg-green-500/20 text-green-400",
  valuation: "bg-cyan-500/20 text-cyan-400",
};

/* ------------------------------------------------------------------ */
/*  Page                                                               */
/* ------------------------------------------------------------------ */

export default function CreateStrategyPage() {
  const { t } = useTranslation();
  const router = useRouter();
  const { isAuthenticated, user } = useAuthStore();
  const [step, setStep] = useState(1);

  // Step 1 fields
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [riskLevel, setRiskLevel] = useState(5);
  const [timeHorizon, setTimeHorizon] = useState("medium");
  const [investmentCategory, setInvestmentCategory] = useState("growth");

  // Step 2 fields
  const [searchQuery, setSearchQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState<string | null>(null);
  const [selections, setSelections] = useState<KPISelection[]>([]);

  // Step 3 — review + preview
  const [isPublished, setIsPublished] = useState(false);
  const [previewData, setPreviewData] = useState<Record<string, unknown> | null>(null);

  // My strategies tab
  const [showMyStrategies, setShowMyStrategies] = useState(false);
  const [deleteStrategyTarget, setDeleteStrategyTarget] = useState<number | null>(null);

  // Fetch KPIs
  const { data: kpiData } = useQuery({
    queryKey: ["kpis", categoryFilter, searchQuery],
    queryFn: () => kpiApi.list(categoryFilter || undefined, searchQuery || undefined),
    enabled: step === 2,
  });

  // Fetch my strategies
  const { data: myStrategiesData, refetch: refetchMyStrategies } = useQuery({
    queryKey: ["my-custom-strategies"],
    queryFn: () => customStrategyApi.list(),
    enabled: isAuthenticated && showMyStrategies,
  });

  // Create mutation
  const createMutation = useMutation({
    mutationFn: customStrategyApi.create,
    onSuccess: () => {
      toast.success("Strategy created successfully!");
      router.push("/strategies");
    },
    onError: (err: { response?: { data?: { detail?: string } }; message?: string }) => {
      toast.error(err.response?.data?.detail || "Failed to create strategy");
    },
  });

  // Delete mutation
  const deleteMutation = useMutation({
    mutationFn: (id: number) => customStrategyApi.delete(id),
    onSuccess: () => {
      toast.success("Strategy deleted");
      refetchMyStrategies();
    },
  });

  // Toggle publish
  const togglePublishMutation = useMutation({
    mutationFn: (id: number) => customStrategyApi.togglePublish(id),
    onSuccess: () => {
      refetchMyStrategies();
    },
  });

  // Preview backtest mutation
  const previewMutation = useMutation({
    mutationFn: () =>
      customStrategyApi.previewBacktest({
        name,
        investment_category: investmentCategory,
        kpi_selections: selections.map((s) => ({
          kpi_id: s.kpi.id,
          operator: s.operator,
          threshold_value: s.threshold_value,
          threshold_value_upper: s.threshold_value_upper,
          priority: s.priority,
        })),
      }),
    onSuccess: (data) => {
      setPreviewData(data as unknown as Record<string, unknown>);
      toast.success("Backtest preview ready!");
    },
    onError: (err: { response?: { data?: { detail?: string } }; message?: string }) => {
      toast.error(err.response?.data?.detail || "Preview failed");
    },
  });

  const kpis = kpiData?.kpis || [];
  const myStrategies = myStrategiesData?.strategies || [];

  // KPI selection helpers
  const isSelected = (kpiId: number) => selections.some((s) => s.kpi.id === kpiId);

  const addKPI = (kpi: KPI | { id: number; name: string; key?: string; category: string; description: string; unit: string | null; default_operator?: string; default_threshold?: number; min_value?: number | null; max_value?: number | null }) => {
    if (selections.length >= 4) {
      toast.error("Maximum 4 KPIs allowed");
      return;
    }
    if (isSelected(kpi.id)) return;
    const fullKpi: KPI = {
      ...kpi,
      key: kpi.key || kpi.name.toLowerCase().replace(/\s+/g, "_"),
      unit: kpi.unit || "",
      default_operator: kpi.default_operator || ">",
      default_threshold: kpi.default_threshold || 0,
      min_value: kpi.min_value ?? null,
      max_value: kpi.max_value ?? null,
    };
    setSelections([
      ...selections,
      {
        kpi: fullKpi,
        operator: fullKpi.default_operator,
        threshold_value: fullKpi.default_threshold,
        priority: selections.length + 1,
      },
    ]);
  };

  const removeKPI = (kpiId: number) => {
    const updated = selections
      .filter((s) => s.kpi.id !== kpiId)
      .map((s, i) => ({ ...s, priority: i + 1 }));
    setSelections(updated);
  };

  const updateSelection = (kpiId: number, field: string, value: string | number | boolean) => {
    setSelections(
      selections.map((s) =>
        s.kpi.id === kpiId ? { ...s, [field]: value } : s
      )
    );
  };

  // Redirect if not authenticated
  useEffect(() => {
    const timer = setTimeout(() => {
      if (!isAuthenticated) router.push("/login");
    }, 1000);
    return () => clearTimeout(timer);
  }, [isAuthenticated, router]);

  const handleSubmit = () => {
    createMutation.mutate({
      name,
      description: description || undefined,
      risk_level: riskLevel,
      time_horizon: timeHorizon,
      investment_category: investmentCategory,
      kpi_selections: selections.map((s) => ({
        kpi_id: s.kpi.id,
        operator: s.operator,
        threshold_value: s.threshold_value,
        threshold_value_upper: s.threshold_value_upper,
        priority: s.priority,
      })),
      is_published: isPublished,
    });
  };

  const canProceedStep1 = name.trim().length > 0;
  const canProceedStep2 = selections.length >= 1;

  /* ---------------------------------------------------------------- */
  /*  Render                                                           */
  /* ---------------------------------------------------------------- */

  return (
    <AuthenticatedLayout titleKey="strategy_create.title">
    <div className="min-h-screen bg-background text-foreground">
      {/* Header */}
      <div className="border-b border-border bg-background/80 backdrop-blur-sm px-6 py-4">
        <div className="mx-auto flex max-w-5xl items-center justify-between">
          <div className="flex items-center gap-3">
            <Link href="/strategies" className="text-muted-foreground hover:text-foreground transition-colors">
              <ArrowLeft size={20} />
            </Link>
            <h1 className="text-xl font-bold text-foreground">
              {showMyStrategies ? "My Custom Strategies" : t("strategy_create.title")}
            </h1>
          </div>
          <button
            onClick={() => setShowMyStrategies(!showMyStrategies)}
            className="flex items-center gap-2 rounded-lg glass-card px-4 py-2 text-sm hover:bg-white/5 transition-colors"
          >
            {showMyStrategies ? <Plus size={16} /> : <Funnel size={16} />}
            {showMyStrategies ? "Create New" : "My Strategies"}
          </button>
        </div>
      </div>

      <div className="mx-auto max-w-5xl px-6 py-8">
        {showMyStrategies ? (
          /* ────── My Strategies List ────── */
          <div className="space-y-4 stagger-in">
            {myStrategies.length === 0 ? (
              <GlassCard className="p-12 text-center" hoverGlow={false}>
                <Lightning size={48} className="mx-auto mb-4 text-amber-400" />
                <p className="text-lg font-medium text-foreground">No custom strategies yet</p>
                <p className="mt-1 text-sm text-muted-foreground">Create your first strategy to get started!</p>
                <button
                  onClick={() => setShowMyStrategies(false)}
                  className="btn-accent mt-4 px-6 py-2 text-sm font-medium"
                >
                  Create Strategy
                </button>
              </GlassCard>
            ) : (
              myStrategies.map((s) => (
                <GlassCard
                  key={s.id}
                  className="flex items-center justify-between p-5"
                  hoverGlow={false}
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-semibold text-foreground">{s.name}</h3>
                      <span className="glass-badge-muted text-xs capitalize">
                        {s.investment_category}
                      </span>
                      {s.is_published && (
                        <span className="glass-badge-green flex items-center gap-1 text-xs">
                          <Globe size={10} /> Published
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-sm text-muted-foreground">{s.description || "No description"}</p>
                    <div className="mt-2 flex gap-4 text-xs text-muted-foreground">
                      <span>Risk: {s.risk_level}/10</span>
                      <span className="capitalize">{s.time_horizon}</span>
                      <span>{s.kpi_selections?.length || 0} KPIs</span>
                      <span>
                        <Users size={12} className="inline" /> {s.used_count} users
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => togglePublishMutation.mutate(s.id)}
                      className="rounded-lg p-2 hover:bg-white/5 transition-colors"
                      title={s.is_published ? "Unpublish" : "Publish"}
                    >
                      {s.is_published ? <EyeSlash size={18} /> : <Eye size={18} />}
                    </button>
                    <button
                      onClick={() => setDeleteStrategyTarget(s.id)}
                      className="rounded-lg p-2 text-red-400 hover:bg-red-500/10 transition-colors"
                      title="Delete"
                    >
                      <Trash size={18} />
                    </button>
                  </div>
                </GlassCard>
              ))
            )}
          </div>
        ) : (
          <>
            {/* ────── Step Indicator ────── */}
            <div className="mb-8 flex items-center justify-center gap-2">
              {[1, 2, 3].map((s) => (
                <div key={s} className="flex items-center gap-2">
                  <div
                    className={`flex h-8 w-8 items-center justify-center rounded-full text-sm font-bold transition-colors ${
                      step === s
                        ? "bg-primary text-primary-foreground"
                        : step > s
                        ? "bg-green-600 text-primary-foreground"
                        : "bg-muted/50 text-muted-foreground"
                    }`}
                  >
                    {step > s ? <Check size={16} /> : s}
                  </div>
                  {s < 3 && (
                    <div
                      className={`h-0.5 w-16 transition-colors ${
                        step > s ? "bg-green-600" : "bg-muted/50"
                      }`}
                    />
                  )}
                </div>
              ))}
            </div>

            {/* ────── Step 1: Name & Describe ────── */}
            {step === 1 && (
              <div className="mx-auto max-w-2xl space-y-6">
                <div>
                  <h2 className="text-2xl font-bold">Name & Describe Your Strategy</h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Give your strategy a clear name and set your investment profile.
                  </p>
                </div>

                <div>
                  <label className="mb-1 block text-sm font-medium text-muted-foreground">
                    Strategy Name <span className="text-red-400">*</span>
                  </label>
                  <input
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value.slice(0, 100))}
                    placeholder="e.g., My Value Hunter"
                    className="glass-input w-full px-4 py-3"
                  />
                  <p className="mt-1 text-xs text-muted-foreground">{name.length}/100</p>
                </div>

                <div>
                  <label className="mb-1 block text-sm font-medium text-muted-foreground">Description</label>
                  <textarea
                    value={description}
                    onChange={(e) => setDescription(e.target.value.slice(0, 500))}
                    placeholder="Describe your investment approach..."
                    rows={3}
                    className="glass-input w-full px-4 py-3"
                  />
                  <p className="mt-1 text-xs text-muted-foreground">{description.length}/500</p>
                </div>

                <div className="grid grid-cols-3 gap-4">
                  <div>
                    <label className="mb-1 block text-sm font-medium text-muted-foreground">Risk Level</label>
                    <select
                      value={riskLevel}
                      onChange={(e) => setRiskLevel(Number(e.target.value))}
                      className="glass-input w-full px-4 py-3"
                    >
                      {RISK_LEVELS.map((r) => (
                        <option key={r} value={r} className="bg-card">
                          {r} — {r <= 3 ? "Conservative" : r <= 6 ? "Moderate" : "Aggressive"}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-sm font-medium text-muted-foreground">Time Horizon</label>
                    <select
                      value={timeHorizon}
                      onChange={(e) => setTimeHorizon(e.target.value)}
                      className="glass-input w-full px-4 py-3"
                    >
                      {TIME_HORIZONS.map((h) => (
                        <option key={h.value} value={h.value} className="bg-card">
                          {h.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-sm font-medium text-muted-foreground">Category</label>
                    <select
                      value={investmentCategory}
                      onChange={(e) => setInvestmentCategory(e.target.value)}
                      className="glass-input w-full px-4 py-3 capitalize"
                    >
                      {CATEGORIES.map((c) => (
                        <option key={c} value={c} className="bg-card capitalize">
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="flex justify-end pt-4">
                  <button
                    onClick={() => setStep(2)}
                    disabled={!canProceedStep1}
                    className="btn-accent flex items-center gap-2 px-6 py-3 font-medium disabled:opacity-40"
                  >
                    Next: Select KPIs <ArrowRight size={18} />
                  </button>
                </div>
              </div>
            )}

            {/* ────── Step 2: Select KPIs ────── */}
            {step === 2 && (
              <div className="space-y-6">
                <div>
                  <h2 className="text-2xl font-bold">Select KPIs (max 4)</h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Choose up to 4 Key Performance Indicators and set thresholds for each.
                  </p>
                </div>

                {/* Search + filter */}
                <div className="flex gap-3">
                  <div className="relative flex-1">
                    <MagnifyingGlass
                      size={18}
                      className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
                    />
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Search KPIs..."
                      className="glass-input w-full py-2.5 pl-10 pr-4"
                    />
                  </div>
                  <div className="flex gap-1 overflow-x-auto">
                    <button
                      onClick={() => setCategoryFilter(null)}
                      className={`whitespace-nowrap rounded-lg px-3 py-2 text-xs font-medium transition-colors ${
                        !categoryFilter ? "bg-primary" : "bg-muted/30 hover:bg-muted/50"
                      }`}
                    >
                      All
                    </button>
                    {Object.keys(CATEGORY_COLORS).map((cat) => (
                      <button
                        key={cat}
                        onClick={() => setCategoryFilter(cat)}
                        className={`whitespace-nowrap rounded-lg px-3 py-2 text-xs font-medium capitalize transition-colors ${
                          categoryFilter === cat ? "bg-primary" : "bg-muted/30 hover:bg-muted/50"
                        }`}
                      >
                        {cat}
                      </button>
                    ))}
                  </div>
                </div>

                {/* KPI Grid */}
                <div className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-3 stagger-in">
                  {kpis.map((kpi) => {
                    const selected = isSelected(kpi.id);
                    return (
                      <button
                        key={kpi.id}
                        onClick={() => (selected ? removeKPI(kpi.id) : addKPI(kpi))}
                        disabled={!selected && selections.length >= 4}
                        className={`group glass-card rounded-2xl p-3 text-left transition-all ${
                          selected
                            ? "border-primary bg-primary/10"
                            : "hover:bg-white/5 disabled:opacity-30"
                        }`}
                      >
                        <div className="flex items-start justify-between">
                          <span className="text-sm font-medium">{kpi.name}</span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-medium capitalize ${
                              CATEGORY_COLORS[kpi.category] || "bg-muted text-muted-foreground"
                            }`}
                          >
                            {kpi.category}
                          </span>
                        </div>
                        <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                          {kpi.description}
                        </p>
                        <p className="mt-1 text-xs text-muted-foreground">
                          Default: {kpi.default_operator} {kpi.default_threshold} ({kpi.unit})
                        </p>
                      </button>
                    );
                  })}
                </div>

                {/* Selected KPIs with threshold controls */}
                {selections.length > 0 && (
                  <div className="glass-card rounded-2xl border-primary/30 bg-primary/5 p-5">
                    <h3 className="mb-3 font-semibold text-primary">
                      Selected ({selections.length}/4)
                    </h3>
                    <div className="space-y-3">
                      {selections.map((sel) => (
                        <div
                          key={sel.kpi.id}
                          className="flex flex-wrap items-center gap-3 glass-card rounded-2xl p-3"
                        >
                          <span className="min-w-[40px] text-center text-sm font-bold text-primary">
                            #{sel.priority}
                          </span>
                          <span className="min-w-[140px] text-sm font-medium text-foreground">{sel.kpi.name}</span>
                          <select
                            value={sel.operator}
                            onChange={(e) => updateSelection(sel.kpi.id, "operator", e.target.value)}
                            className="glass-input rounded-lg px-2 py-1 text-sm"
                          >
                            {OPERATORS.map((op) => (
                              <option key={op.value} value={op.value} className="bg-card">
                                {op.label}
                              </option>
                            ))}
                          </select>
                          <input
                            type="number"
                            value={sel.threshold_value}
                            onChange={(e) =>
                              updateSelection(sel.kpi.id, "threshold_value", Number(e.target.value))
                            }
                            className="glass-input w-24 rounded-lg px-2 py-1 text-sm"
                          />
                          {sel.operator === "between" && (
                            <>
                              <span className="text-xs text-muted-foreground">to</span>
                              <input
                                type="number"
                                value={sel.threshold_value_upper || ""}
                                onChange={(e) =>
                                  updateSelection(
                                    sel.kpi.id,
                                    "threshold_value_upper",
                                    Number(e.target.value)
                                  )
                                }
                                className="glass-input w-24 rounded-lg px-2 py-1 text-sm"
                              />
                            </>
                          )}
                          <span className="text-xs text-muted-foreground">({sel.kpi.unit})</span>
                          <button
                            onClick={() => removeKPI(sel.kpi.id)}
                            className="ml-auto text-red-400 hover:text-red-300 transition-colors"
                          >
                            <Trash size={16} />
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="flex justify-between pt-4">
                  <button
                    onClick={() => setStep(1)}
                    className="flex items-center gap-2 glass-card rounded-2xl px-6 py-3 font-medium hover:bg-white/5 transition-colors"
                  >
                    <ArrowLeft size={18} /> Back
                  </button>
                  <button
                    onClick={() => setStep(3)}
                    disabled={!canProceedStep2}
                    className="btn-accent flex items-center gap-2 px-6 py-3 font-medium disabled:opacity-40"
                  >
                    Next: Review <ArrowRight size={18} />
                  </button>
                </div>
              </div>
            )}

            {/* ────── Step 3: Review & Save ────── */}
            {step === 3 && (
              <div className="mx-auto max-w-2xl space-y-6">
                <div>
                  <h2 className="text-2xl font-bold">Review & Save</h2>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Review your strategy before saving. You can go back to make changes.
                  </p>
                </div>

                <GlassCard className="p-6" hoverGlow={false}>
                  <h3 className="text-xl font-bold text-foreground">{name}</h3>
                  {description && <p className="mt-2 text-sm text-muted-foreground">{description}</p>}
                  <div className="mt-4 flex flex-wrap gap-3">
                    <span className="glass-badge-muted text-xs">
                      Risk: {riskLevel}/10
                    </span>
                    <span className="glass-badge-muted text-xs capitalize">
                      {timeHorizon}
                    </span>
                    <span className="glass-badge-purple text-xs capitalize">
                      {investmentCategory}
                    </span>
                  </div>

                  <div className="mt-6">
                    <h4 className="mb-3 text-sm font-semibold text-muted-foreground">KPI Criteria</h4>
                    <div className="space-y-2">
                      {selections.map((sel) => (
                        <div
                          key={sel.kpi.id}
                          className="flex items-center gap-3 glass-card rounded-2xl px-4 py-2"
                        >
                          <span className="text-sm font-medium text-primary">
                            #{sel.priority}
                          </span>
                          <span className="text-sm">{sel.kpi.name}</span>
                          <span className="text-sm font-mono text-amber-400">
                            {sel.operator === "between"
                              ? `${sel.threshold_value} – ${sel.threshold_value_upper}`
                              : `${sel.operator} ${sel.threshold_value}`}
                          </span>
                          <span className="text-xs text-muted-foreground">({sel.kpi.unit})</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </GlassCard>

                {/* Visibility toggle */}
                <GlassCard className="flex items-center gap-4 p-4" hoverGlow={false}>
                  <span className="text-sm font-medium text-muted-foreground">Visibility:</span>
                  <button
                    onClick={() => setIsPublished(false)}
                    className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm transition-colors ${
                      !isPublished ? "bg-muted text-foreground" : "bg-muted/30 text-muted-foreground"
                    }`}
                  >
                    <EyeSlash size={16} /> Private
                  </button>
                  <button
                    onClick={() => setIsPublished(true)}
                    className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm transition-colors ${
                      isPublished ? "bg-green-600 text-primary-foreground" : "bg-muted/30 text-muted-foreground"
                    }`}
                  >
                    <Globe size={16} /> Published
                  </button>
                </GlassCard>

                {/* Preview Backtest */}
                <GlassCard className="p-5" hoverGlow={false}>
                  <div className="flex items-center justify-between">
                    <div>
                      <h4 className="text-sm font-semibold text-foreground flex items-center gap-2">
                        <ChartLine size={16} className="text-primary" />
                        Preview Backtest
                      </h4>
                      <p className="text-xs text-muted-foreground mt-1">
                        Run a quick backtest to preview how this strategy might perform before saving.
                      </p>
                    </div>
                    <button
                      onClick={() => previewMutation.mutate()}
                      disabled={previewMutation.isPending}
                      className="flex items-center gap-2 rounded-lg bg-primary/20 text-primary px-4 py-2 text-sm font-medium hover:bg-primary/30 transition-colors disabled:opacity-50"
                      data-testid="preview-backtest-btn"
                    >
                      {previewMutation.isPending ? (
                        <span className="flex items-center gap-2">
                          <span className="animate-spin h-4 w-4 border-2 border-primary border-t-transparent rounded-full" />
                          Running...
                        </span>
                      ) : (
                        <>
                          <ChartLine size={16} /> Run Preview
                        </>
                      )}
                    </button>
                  </div>

                  {previewData && !previewData.error && (
                    <div className="mt-4 space-y-3 border-t border-border pt-4" data-testid="preview-results">
                      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                        <div className="rounded-lg bg-muted/30 p-3 text-center">
                          <p className="text-xs text-muted-foreground">Total Return</p>
                          <p className={`text-lg font-bold ${
                            Number((previewData.results as Record<string, unknown>)?.total_return_percent ?? 0) >= 0
                              ? "text-green-400" : "text-red-400"
                          }`}>
                            {Number((previewData.results as Record<string, unknown>)?.total_return_percent ?? 0).toFixed(1)}%
                          </p>
                        </div>
                        <div className="rounded-lg bg-muted/30 p-3 text-center">
                          <p className="text-xs text-muted-foreground">Sharpe Ratio</p>
                          <p className="text-lg font-bold text-foreground">
                            {Number((previewData.results as Record<string, unknown>)?.sharpe_ratio ?? 0).toFixed(2)}
                          </p>
                        </div>
                        <div className="rounded-lg bg-muted/30 p-3 text-center">
                          <p className="text-xs text-muted-foreground">Max Drawdown</p>
                          <p className="text-lg font-bold text-red-400">
                            {Number((previewData.results as Record<string, unknown>)?.max_drawdown ?? 0).toFixed(1)}%
                          </p>
                        </div>
                        <div className="rounded-lg bg-muted/30 p-3 text-center">
                          <p className="text-xs text-muted-foreground">Volatility</p>
                          <p className="text-lg font-bold text-foreground">
                            {Number((previewData.results as Record<string, unknown>)?.volatility ?? 0).toFixed(1)}%
                          </p>
                        </div>
                      </div>
                      <p className="text-xs text-muted-foreground text-center">
                        Preview based on {investmentCategory} category tickers over default 1-year period.
                        Actual results may vary.
                      </p>
                    </div>
                  )}

                  {!!previewData?.error && (
                    <p className="mt-3 text-sm text-red-400" data-testid="preview-error">
                      {String(previewData.error)}
                    </p>
                  )}
                </GlassCard>

                <p className="text-xs text-muted-foreground">
                  Creating a custom strategy costs <span className="font-bold text-amber-400">5 credits</span>.
                </p>

                <div className="flex justify-between pt-4">
                  <button
                    onClick={() => setStep(2)}
                    className="flex items-center gap-2 glass-card rounded-2xl px-6 py-3 font-medium hover:bg-white/5 transition-colors"
                  >
                    <ArrowLeft size={18} /> Back
                  </button>
                  <button
                    onClick={handleSubmit}
                    disabled={createMutation.isPending}
                    className="btn-accent flex items-center gap-2 px-8 py-3 font-medium disabled:opacity-50"
                  >
                    {createMutation.isPending ? (
                      "Saving..."
                    ) : (
                      <>
                        <Check size={18} /> Save Strategy
                      </>
                    )}
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>

      <ConfirmDialog
        open={deleteStrategyTarget !== null}
        onConfirm={() => {
          if (deleteStrategyTarget !== null) deleteMutation.mutate(deleteStrategyTarget);
          setDeleteStrategyTarget(null);
        }}
        onCancel={() => setDeleteStrategyTarget(null)}
        title="Delete Strategy"
        description="This will permanently delete this custom strategy. Users who applied it will keep their current settings, but the strategy will no longer be available."
        confirmLabel="Delete"
        variant="danger"
        isPending={deleteMutation.isPending}
      />
    </div>
    </AuthenticatedLayout>
  );
}
