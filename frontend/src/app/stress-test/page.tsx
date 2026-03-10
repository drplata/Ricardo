"use client";

import { useState, useMemo } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import {
  ShieldWarning,
  Lightning,
  Clock,
  TrendDown,
  CurrencyDollar,
  ChartBar,
  ArrowDown,
  ArrowUp,
  CircleNotch,
  Warning,
  CaretDown,
  Faders,
  Crosshair,
  Pulse,
} from "@phosphor-icons/react";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { AuthGuard } from "@/components/AuthGuard";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { GlassCard, PageHeader, MetricCard } from "@/components/ui/GlassCard";
import { useAuthStore, portfolioApi, stressTestApi } from "@/lib/api";
import type { StressTestResult } from "@/lib/api";
import { useTranslation } from "@/lib/i18n";
import { cn, formatCurrency, formatPercent } from "@/lib/utils";
import { toast } from "sonner";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";

// ── Types ────────────────────────────────────────────────────────────────────
type ScenarioTab = "historical" | "custom" | "factor";

interface HistoricalScenario {
  id: string;
  name: string;
  description: string;
  period: string;
}

// ── Scenario card presets (icons & colors) ───────────────────────────────────
const SCENARIO_META: Record<string, { color: string; emoji: string }> = {
  "2008_financial_crisis": { color: "border-red-500/60", emoji: "🏦" },
  covid_crash: { color: "border-orange-500/60", emoji: "🦠" },
  "2022_rate_hikes": { color: "border-yellow-500/60", emoji: "📈" },
  dot_com_bust: { color: "border-purple-500/60", emoji: "💻" },
};

// ═════════════════════════════════════════════════════════════════════════════
// Page Component
// ═════════════════════════════════════════════════════════════════════════════
export default function StressTestPage() {
  const { isAuthenticated } = useAuthStore();
  const { t } = useTranslation();

  // ── State ──────────────────────────────────────────────────────────────────
  const [activeTab, setActiveTab] = useState<ScenarioTab>("historical");
  const [selectedScenarioId, setSelectedScenarioId] = useState<string | null>(
    null,
  );
  const [selectedPortfolioId, setSelectedPortfolioId] = useState<string>("");
  const [customParams, setCustomParams] = useState({
    market_decline: -0.2,
    interest_rate_change: 0.02,
    volatility_spike: 1.5,
  });
  const [selectedFactor, setSelectedFactor] = useState<string>("");
  const [factorMagnitude, setFactorMagnitude] = useState<number>(2.0);

  // ── Queries ────────────────────────────────────────────────────────────────
  const portfoliosQuery = useQuery({
    queryKey: ["portfolios"],
    queryFn: () => portfolioApi.list(),
    enabled: isAuthenticated,
    staleTime: 5 * 60 * 1000,
  });

  const scenariosQuery = useQuery({
    queryKey: ["stress-test-scenarios"],
    queryFn: () => stressTestApi.listScenarios(),
    enabled: isAuthenticated,
    staleTime: 10 * 60 * 1000,
    gcTime: 30 * 60 * 1000,
  });

  const factorsQuery = useQuery({
    queryKey: ["stress-test-factors"],
    queryFn: () => stressTestApi.listFactors(),
    enabled: isAuthenticated && activeTab === "factor",
    staleTime: 10 * 60 * 1000,
    gcTime: 30 * 60 * 1000,
  });

  // ── Mutation ───────────────────────────────────────────────────────────────
  const stressTestMutation = useMutation({
    mutationFn: (payload: {
      portfolio_id?: number;
      scenario: string;
      parameters?: Record<string, unknown>;
    }) => stressTestApi.runTest(payload),
    onSuccess: (data) => {
      toast.success(`Stress test complete: ${data.scenario_name}`);
    },
    onError: (err: Error) => {
      toast.error(err.message || "Stress test failed. Please try again.");
    },
  });

  // ── Derived ────────────────────────────────────────────────────────────────
  const portfolios = portfoliosQuery.data?.portfolios ?? [];
  const scenarios = scenariosQuery.data?.scenarios ?? [];
  const factors = factorsQuery.data?.factors ?? [];
  const result = stressTestMutation.data;
  const isRunning = stressTestMutation.isPending;

  // ── Run handler ────────────────────────────────────────────────────────────
  const handleRun = () => {
    const portfolioId = selectedPortfolioId
      ? Number(selectedPortfolioId)
      : undefined;

    let scenario = "";
    let parameters: Record<string, unknown> = {};

    if (activeTab === "historical" && selectedScenarioId) {
      scenario = "historical";
      parameters = { scenario_id: selectedScenarioId };
    } else if (activeTab === "custom") {
      scenario = "custom";
      parameters = { ...customParams };
    } else if (activeTab === "factor" && selectedFactor) {
      scenario = "factor";
      parameters = { factor: selectedFactor, magnitude: factorMagnitude };
    } else {
      return; // nothing selected
    }

    stressTestMutation.mutate({
      portfolio_id: portfolioId,
      scenario,
      parameters,
    });
  };

  const canRun =
    (activeTab === "historical" && selectedScenarioId) ||
    activeTab === "custom" ||
    (activeTab === "factor" && selectedFactor);

  // ── Sector chart data ──────────────────────────────────────────────────────
  const sectorChartData = useMemo(() => {
    if (!result?.sector_impacts) return [];
    return Object.entries(result.sector_impacts)
      .map(([sector, impact]) => ({ sector, impact: impact * 100 }))
      .sort((a, b) => a.impact - b.impact);
  }, [result]);

  // ═════════════════════════════════════════════════════════════════════════════
  // Render
  // ═════════════════════════════════════════════════════════════════════════════
  return (
    <AuthenticatedLayout>
      <AuthGuard>
        <div className="min-h-screen bg-background text-foreground">
          <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
            {/* ── Header ────────────────────────────────────────────────────── */}
            <PageHeader
              title={
                t("stress_test.title") !== "stress_test.title"
                  ? t("stress_test.title")
                  : "Stress Test & Scenario Analysis"
              }
              subtitle="Simulate how your portfolio performs under extreme market conditions"
              actions={
                <div className="rounded-xl bg-destructive/10 p-3">
                  <ShieldWarning
                    size={28}
                    weight="duotone"
                    className="text-destructive"
                  />
                </div>
              }
            />

            {/* ── Portfolio selector ─────────────────────────────────────────── */}
            <GlassCard className="mb-6 p-4" hoverGlow={false}>
              <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Portfolio
              </label>
              <div className="relative">
                <select
                  value={selectedPortfolioId}
                  onChange={(e) => setSelectedPortfolioId(e.target.value)}
                  className="glass-input w-full appearance-none pr-10"
                >
                  <option value="">Select a portfolio…</option>
                  {portfolios.map((p) => (
                    <option key={p.id} value={String(p.id)}>
                      {p.name}
                    </option>
                  ))}
                </select>
                <CaretDown
                  size={16}
                  className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground"
                />
              </div>
            </GlassCard>

            {/* ── Scenario tabs ─────────────────────────────────────────────── */}
            <div className="mb-6 flex gap-2">
              {(
                [
                  {
                    key: "historical" as const,
                    label: "Historical Scenarios",
                    icon: Clock,
                  },
                  {
                    key: "custom" as const,
                    label: "Custom Scenario",
                    icon: Faders,
                  },
                  {
                    key: "factor" as const,
                    label: "Factor Stress Test",
                    icon: Crosshair,
                  },
                ] as const
              ).map(({ key, label, icon: Icon }) => (
                <button
                  key={key}
                  onClick={() => setActiveTab(key)}
                  className={cn(
                    "flex items-center gap-2 rounded-2xl px-4 py-2.5 text-sm font-medium transition-all",
                    activeTab === key
                      ? "glass-card border-primary/60 bg-primary/10 text-primary"
                      : "glass-card text-muted-foreground hover:text-foreground",
                  )}
                >
                  <Icon size={18} />
                  {label}
                </button>
              ))}
            </div>

            {/* ── Scenario config panel ─────────────────────────────────────── */}
            <div className="glass-card mb-6 rounded-2xl p-5">
              {/* Historical */}
              {activeTab === "historical" && (
                <div>
                  <h3 className="mb-4 text-sm font-semibold text-muted-foreground">
                    Select a historical crisis scenario
                  </h3>
                  {scenariosQuery.isLoading ? (
                    <div className="flex items-center justify-center py-8">
                      <CircleNotch
                        size={24}
                        className="animate-spin text-muted-foreground"
                      />
                    </div>
                  ) : (
                    <div className="stagger-in grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                      {scenarios.map((s) => {
                        const meta = SCENARIO_META[s.id] ?? {
                          color: "border-muted-foreground/40",
                          emoji: "📊",
                        };
                        return (
                          <button
                            key={s.id}
                            onClick={() => setSelectedScenarioId(s.id)}
                            className={cn(
                              "glass-card rounded-2xl border-2 p-4 text-left transition-all",
                              selectedScenarioId === s.id
                                ? `${meta.color} bg-primary/5 ring-1 ring-primary/40`
                                : "hover:bg-muted/50",
                            )}
                          >
                            <div className="mb-2 text-2xl">{meta.emoji}</div>
                            <h4 className="font-semibold text-foreground">
                              {s.name}
                            </h4>
                            <p className="mt-1 text-xs text-muted-foreground">
                              {s.description}
                            </p>
                            <span className="glass-badge-muted mt-2 inline-block">
                              {s.period}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              {/* Custom */}
              {activeTab === "custom" && (
                <div className="space-y-5">
                  <h3 className="text-sm font-semibold text-muted-foreground">
                    Configure custom scenario parameters
                  </h3>

                  {/* Market decline */}
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="flex items-center gap-1 text-xs font-medium text-muted-foreground">
                        Market Decline
                        <AIProfessorButton
                          concept="Market Decline in Stress Testing"
                          size="sm"
                        />
                      </label>
                      <span className="text-xs font-mono text-destructive">
                        {(customParams.market_decline * 100).toFixed(0)}%
                      </span>
                    </div>
                    <input
                      type="range"
                      min={-80}
                      max={0}
                      step={1}
                      value={customParams.market_decline * 100}
                      onChange={(e) =>
                        setCustomParams((p) => ({
                          ...p,
                          market_decline: Number(e.target.value) / 100,
                        }))
                      }
                      className="w-full accent-destructive"
                    />
                    <div className="flex justify-between text-[10px] text-muted-foreground/60">
                      <span>−80%</span>
                      <span>0%</span>
                    </div>
                  </div>

                  {/* Interest rate change */}
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="flex items-center gap-1 text-xs font-medium text-muted-foreground">
                        Interest Rate Change
                        <AIProfessorButton
                          concept="Interest Rate Sensitivity"
                          size="sm"
                        />
                      </label>
                      <span className="text-xs font-mono text-yellow-400">
                        +{(customParams.interest_rate_change * 100).toFixed(0)}{" "}
                        bps
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={500}
                      step={25}
                      value={customParams.interest_rate_change * 10000}
                      onChange={(e) =>
                        setCustomParams((p) => ({
                          ...p,
                          interest_rate_change: Number(e.target.value) / 10000,
                        }))
                      }
                      className="w-full accent-yellow-500"
                    />
                    <div className="flex justify-between text-[10px] text-muted-foreground/60">
                      <span>0 bps</span>
                      <span>500 bps</span>
                    </div>
                  </div>

                  {/* Volatility spike */}
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="flex items-center gap-1 text-xs font-medium text-muted-foreground">
                        Volatility Multiplier
                        <AIProfessorButton
                          concept="Volatility Spike"
                          size="sm"
                        />
                      </label>
                      <span className="text-xs font-mono text-orange-400">
                        {customParams.volatility_spike.toFixed(1)}×
                      </span>
                    </div>
                    <input
                      type="range"
                      min={1}
                      max={5}
                      step={0.1}
                      value={customParams.volatility_spike}
                      onChange={(e) =>
                        setCustomParams((p) => ({
                          ...p,
                          volatility_spike: Number(e.target.value),
                        }))
                      }
                      className="w-full accent-orange-500"
                    />
                    <div className="flex justify-between text-[10px] text-muted-foreground/60">
                      <span>1.0×</span>
                      <span>5.0×</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Factor */}
              {activeTab === "factor" && (
                <div className="space-y-5">
                  <h3 className="text-sm font-semibold text-muted-foreground">
                    Test sensitivity to a specific risk factor
                  </h3>

                  <div>
                    <label className="mb-2 block text-xs font-medium text-muted-foreground">
                      Risk Factor
                    </label>
                    {factorsQuery.isLoading ? (
                      <CircleNotch
                        size={18}
                        className="animate-spin text-muted-foreground"
                      />
                    ) : (
                      <div className="stagger-in grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
                        {factors.map((f) => (
                          <button
                            key={f.id}
                            onClick={() => setSelectedFactor(f.id)}
                            className={cn(
                              "glass-card rounded-2xl px-3 py-2 text-left text-sm transition-all",
                              selectedFactor === f.id
                                ? "border-primary/60 bg-primary/10 text-primary"
                                : "text-muted-foreground hover:text-foreground",
                            )}
                          >
                            <span className="font-medium">{f.name}</span>
                            <p className="mt-0.5 text-[10px] text-muted-foreground">
                              {f.description}
                            </p>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-xs font-medium text-muted-foreground">
                        Reversal Magnitude (σ)
                      </label>
                      <span className="text-xs font-mono text-cyan-400">
                        {factorMagnitude.toFixed(1)}σ
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0.5}
                      max={5}
                      step={0.5}
                      value={factorMagnitude}
                      onChange={(e) =>
                        setFactorMagnitude(Number(e.target.value))
                      }
                      className="w-full accent-cyan-500"
                    />
                    <div className="flex justify-between text-[10px] text-muted-foreground/60">
                      <span>0.5σ</span>
                      <span>5.0σ</span>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* ── Run button ────────────────────────────────────────────────── */}
            <button
              onClick={handleRun}
              disabled={!canRun || isRunning}
              className={cn(
                "btn-accent mb-8 flex w-full items-center justify-center gap-2 rounded-2xl py-3 text-sm font-semibold sm:w-auto sm:px-8",
                (!canRun || isRunning) &&
                  "!bg-muted !text-muted-foreground !shadow-none cursor-not-allowed",
              )}
            >
              {isRunning ? (
                <>
                  <CircleNotch size={18} className="animate-spin" />
                  Running Stress Test…
                </>
              ) : (
                <>
                  <Lightning size={18} weight="fill" />
                  Run Stress Test
                </>
              )}
            </button>

            {/* ── Error state ───────────────────────────────────────────────── */}
            {stressTestMutation.isError && (
              <div className="mb-6 flex items-center gap-3 rounded-2xl border border-destructive/30 bg-destructive/10 px-5 py-4 text-sm text-destructive backdrop-blur-sm">
                <Warning size={20} weight="fill" />
                <span>
                  {(stressTestMutation.error as Error)?.message ??
                    "Stress test failed. Please try again."}
                </span>
              </div>
            )}

            {/* ══════════════════════════════════════════════════════════════════
                Results
            ══════════════════════════════════════════════════════════════════ */}
            {result && (
              <div className="space-y-6 animate-in fade-in duration-500">
                {/* ── Scenario banner ───────────────────────────────────────── */}
                <GlassCard className="px-5 py-3" hoverGlow={false}>
                  <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                    Results for
                  </span>
                  <h2 className="text-lg font-bold text-foreground">
                    {result.scenario_name}
                  </h2>
                </GlassCard>

                {/* ── Summary cards ─────────────────────────────────────────── */}
                <div className="stagger-in grid grid-cols-2 gap-4 lg:grid-cols-4">
                  <MetricCard
                    label="Projected Return"
                    value={formatPercent(result.projected_return * 100)}
                    delta={
                      result.projected_return >= 0 ? "Positive" : "Negative"
                    }
                    deltaPositive={result.projected_return >= 0}
                    icon={
                      result.projected_return >= 0 ? (
                        <ArrowUp size={18} className="text-green-400" />
                      ) : (
                        <ArrowDown size={18} className="text-destructive" />
                      )
                    }
                  />
                  <MetricCard
                    label="Max Drawdown"
                    value={formatPercent(result.max_drawdown * 100)}
                    deltaPositive={false}
                    icon={
                      <TrendDown size={18} className="text-destructive" />
                    }
                  />
                  <MetricCard
                    label="Recovery Time"
                    value={`${result.recovery_time_months} mo`}
                    icon={
                      <Clock size={18} className="text-yellow-400" />
                    }
                  />
                  <MetricCard
                    label="Portfolio Impact"
                    value={formatCurrency(result.portfolio_impact)}
                    delta={
                      result.portfolio_impact >= 0 ? "Gain" : "Loss"
                    }
                    deltaPositive={result.portfolio_impact >= 0}
                    icon={
                      <CurrencyDollar
                        size={18}
                        className={
                          result.portfolio_impact >= 0
                            ? "text-green-400"
                            : "text-destructive"
                        }
                      />
                    }
                  />
                </div>

                {/* ── Risk Metrics grid ─────────────────────────────────────── */}
                {result.risk_metrics &&
                  Object.keys(result.risk_metrics).length > 0 && (
                    <GlassCard className="p-5" hoverGlow={false}>
                      <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-muted-foreground">
                        <Pulse size={18} className="text-cyan-400" />
                        Risk Metrics
                        <AIProfessorButton
                          concept="Stress Test Risk Metrics"
                          size="sm"
                        />
                      </h3>
                      <div className="stagger-in grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
                        {Object.entries(result.risk_metrics).map(
                          ([key, value]) => (
                            <div
                              key={key}
                              className="glass-card rounded-2xl px-4 py-3"
                            >
                              <span className="block text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
                                {key.replace(/_/g, " ")}
                              </span>
                              <span className="mt-1 block text-lg font-bold text-foreground">
                                {typeof value === "number"
                                  ? Math.abs(value) < 1
                                    ? formatPercent(value * 100)
                                    : value.toFixed(2)
                                  : String(value)}
                              </span>
                            </div>
                          ),
                        )}
                      </div>
                    </GlassCard>
                  )}

                {/* ── Sector Impact chart ───────────────────────────────────── */}
                {sectorChartData.length > 0 && (
                  <GlassCard className="p-5" hoverGlow={false}>
                    <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-muted-foreground">
                      <ChartBar size={18} className="text-blue-400" />
                      Sector Impact
                    </h3>
                    <div className="h-[300px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={sectorChartData}
                          layout="vertical"
                          margin={{ top: 5, right: 30, left: 80, bottom: 5 }}
                        >
                          <CartesianGrid
                            strokeDasharray="3 3"
                            stroke="hsl(var(--border))"
                          />
                          <XAxis
                            type="number"
                            tickFormatter={(v: number) => `${v.toFixed(0)}%`}
                            stroke="hsl(var(--muted-foreground))"
                            fontSize={11}
                          />
                          <YAxis
                            type="category"
                            dataKey="sector"
                            stroke="hsl(var(--muted-foreground))"
                            fontSize={11}
                            width={75}
                          />
                          <Tooltip
                            formatter={(v: number) => [
                              `${v.toFixed(2)}%`,
                              "Impact",
                            ]}
                            contentStyle={{
                              backgroundColor: "hsl(var(--card))",
                              border: "1px solid hsl(var(--border))",
                              borderRadius: "0.5rem",
                              color: "hsl(var(--foreground))",
                              fontSize: 12,
                            }}
                          />
                          <Bar dataKey="impact" radius={[0, 4, 4, 0]}>
                            {sectorChartData.map((entry, i) => (
                              <Cell
                                key={`cell-${i}`}
                                fill={
                                  entry.impact >= 0
                                    ? "#22c55e"
                                    : "hsl(var(--destructive))"
                                }
                              />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </GlassCard>
                )}

                {/* ── Holdings Impact table ─────────────────────────────────── */}
                {result.holdings_impact &&
                  result.holdings_impact.length > 0 && (
                    <GlassCard className="p-5" hoverGlow={false}>
                      <h3 className="mb-4 flex items-center gap-2 text-sm font-semibold text-muted-foreground">
                        <CurrencyDollar size={18} className="text-green-400" />
                        Holdings Impact
                      </h3>
                      <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                          <thead>
                            <tr className="border-b border-border text-left text-xs font-medium uppercase tracking-wider text-muted-foreground">
                              <th className="px-4 py-3">Ticker</th>
                              <th className="px-4 py-3">Sector</th>
                              <th className="px-4 py-3 text-right">Weight</th>
                              <th className="px-4 py-3 text-right">
                                Projected Return
                              </th>
                              <th className="px-4 py-3 text-right">
                                Dollar Impact
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-white/5">
                            {result.holdings_impact.map((h) => (
                              <tr
                                key={h.ticker}
                                className="glass-table-row"
                              >
                                <td className="px-4 py-3 font-mono font-semibold text-foreground">
                                  {h.ticker}
                                </td>
                                <td className="px-4 py-3 text-muted-foreground">
                                  {h.sector}
                                </td>
                                <td className="px-4 py-3 text-right text-muted-foreground">
                                  {formatPercent(h.weight * 100)}
                                </td>
                                <td
                                  className={cn(
                                    "px-4 py-3 text-right font-mono font-medium",
                                    h.projected_return >= 0
                                      ? "text-green-400"
                                      : "text-destructive",
                                  )}
                                >
                                  {formatPercent(h.projected_return * 100)}
                                </td>
                                <td
                                  className={cn(
                                    "px-4 py-3 text-right font-mono font-medium",
                                    h.impact >= 0
                                      ? "text-green-400"
                                      : "text-destructive",
                                  )}
                                >
                                  {formatCurrency(h.impact)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </GlassCard>
                  )}
              </div>
            )}
          </div>
        </div>
      </AuthGuard>
    </AuthenticatedLayout>
  );
}
