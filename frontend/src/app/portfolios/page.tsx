"use client";

import { useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Plus,
  TrendUp,
  TrendDown,
  Wallet,
  ChartPie,
  Trash,
  CircleNotch,
  ArrowLeft,
  Pulse,
  CaretDown,
  CaretUp,
  ChartLineUp,
  Brain,
  ShieldCheck,
  Lightning,
  Warning,
  CheckCircle,
  MagnifyingGlass,
  ArrowsClockwise,
  FilePdf,
  FileXls,
  FileCsv,
  FileJs,
  DownloadSimple,
  PencilSimple,
  FloppyDisk,
  X,
  GearSix,
  Scales,
} from "@phosphor-icons/react";
import { portfolioApi, analysisApi, brokerApi, useAuthStore } from "@/lib/api";
import { PortfolioPosition, PortfolioResponse, RebalanceAnalysisResponse } from "@/types/api";
import { formatCurrency, formatPercent, cn } from "@/lib/utils";
import { AuthGuard } from "@/components/AuthGuard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useTranslation } from "@/lib/i18n";
import { toast } from "sonner";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { ConfirmDialog } from "@/components/LazyConfirmDialog";
import { EmptyState } from "@/components/ui/EmptyState";
import { PageHeader } from "@/components/ui/GlassCard";
import { useFocusTrap } from "@/hooks/useFocusTrap";

// ─── Types ───────────────────────────────────────────────────────────────────

type Position = PortfolioPosition;

interface PlanAction {
  symbol: string;
  action?: string;
  action_type?: string;
  side?: string;
  quantity?: number;
  qty?: number;
  shares?: number;
  shares_traded?: number;
  weight?: number;
  current_weight?: number;
  target_weight?: number;
  new_weight?: number;
  old_weight?: number;
  new_ticker?: string;
  old_ticker?: string;
  drift_amount?: number;
  price?: number;
  reason?: string;
  trade_value?: number;
}

// Expandable Position Row Component
function PositionRow({ pos, portfolioId }: { pos: Position; portfolioId: number | string }) {
  const [isExpanded, setIsExpanded] = useState(false);
  const posReturn = pos.unrealized_pnl_percent || 0;
  const isPosPositive = posReturn >= 0;

  // Fetch analysis when expanded
  const { data: analysisData, isLoading: analysisLoading } = useQuery({
    queryKey: ["position-analysis", pos.symbol],
    queryFn: () => analysisApi.fundamental(pos.symbol),
    enabled: isExpanded,
    staleTime: 5 * 60 * 1000, // Cache for 5 minutes
  });

  const analysis = analysisData?.analysis;

  return (
    <>
      <tr
        className={cn(
          "border-b border-border/50 cursor-pointer transition-colors",
          isExpanded ? "bg-primary/5" : "glass-table-row"
        )}
        onClick={() => setIsExpanded(!isExpanded)}
      >
        <td className="py-3 px-4">
          <div className="flex items-center gap-2">
            {isExpanded ? (
              <CaretUp size={16} weight="bold" className="text-primary" />
            ) : (
              <CaretDown size={16} weight="bold" className="text-muted-foreground" />
            )}
            <span className="font-bold">{pos.symbol}</span>
          </div>
        </td>
        <td className="text-right py-3 px-4">{pos.quantity}</td>
        <td className="text-right py-3 px-4">{formatCurrency(pos.entry_price)}</td>
        <td className="text-right py-3 px-4">{formatCurrency(pos.current_price)}</td>
        <td className="text-right py-3 px-4">{formatCurrency(pos.market_value)}</td>
        <td className={cn(
          "text-right py-3 px-4 font-medium",
          isPosPositive ? "text-green-500" : "text-red-500"
        )}>
          {isPosPositive ? "+" : ""}{formatPercent(posReturn)}
        </td>
      </tr>

      {/* Expanded Analysis Row */}
      {isExpanded && (
        <tr className="bg-card/50">
          <td colSpan={6} className="p-4">
            {analysisLoading ? (
              <div className="flex items-center justify-center py-8">
                <CircleNotch size={24} weight="bold" className="animate-spin text-primary mr-2" />
                <span className="text-muted-foreground">Loading analysis for {pos.symbol}...</span>
              </div>
            ) : analysis ? (
              <div className="space-y-4">
                {/* Quick Stats */}
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                  <div className="glass-card rounded-xl p-4">
                    <div className="flex items-center gap-2 mb-1">
                      <ChartLineUp size={16} weight="fill" className="text-primary" />
                      <span className="text-xs text-muted-foreground">P/E Ratio</span>
                    </div>
                    <p className="text-lg font-bold">{analysis.pe_ratio?.toFixed(1) || "N/A"}</p>
                  </div>
                  <div className="glass-card rounded-xl p-4">
                    <div className="flex items-center gap-2 mb-1">
                      <TrendUp size={16} weight="fill" className="text-green-500" />
                      <span className="text-xs text-muted-foreground">Revenue Growth</span>
                    </div>
                    <p className="text-lg font-bold">{analysis.revenue_growth ? formatPercent(analysis.revenue_growth) : "N/A"}</p>
                  </div>
                  <div className="glass-card rounded-xl p-4">
                    <div className="flex items-center gap-2 mb-1">
                      <Wallet size={16} weight="fill" className="text-blue-500" />
                      <span className="text-xs text-muted-foreground">Profit Margin</span>
                    </div>
                    <p className="text-lg font-bold">{analysis.profit_margin ? formatPercent(analysis.profit_margin) : "N/A"}</p>
                  </div>
                  <div className="glass-card rounded-xl p-4">
                    <div className="flex items-center gap-2 mb-1">
                      <ShieldCheck size={16} weight="fill" className="text-purple-500" />
                      <span className="text-xs text-muted-foreground">Debt/Equity</span>
                    </div>
                    <p className="text-lg font-bold">{analysis.debt_to_equity?.toFixed(2) || "N/A"}</p>
                  </div>
                </div>

                {/* AI Summary */}
                {analysis.summary && (
                  <div className="glass-card rounded-xl p-4">
                    <div className="flex items-center gap-2 mb-2">
                      <Brain size={20} weight="fill" className="text-primary" />
                      <h4 className="font-heading font-semibold">AI Analysis</h4>
                    </div>
                    <p className="text-sm text-muted-foreground leading-relaxed">{analysis.summary}</p>
                  </div>
                )}

                {/* Strengths & Risks */}
                <div className="grid md:grid-cols-2 gap-4">
                  {analysis.strengths && analysis.strengths.length > 0 && (
                    <div className="glass-card rounded-xl p-4">
                      <div className="flex items-center gap-2 mb-2">
                        <CheckCircle size={18} weight="fill" className="text-green-500" />
                        <h4 className="font-semibold text-green-600 dark:text-green-400">Strengths</h4>
                      </div>
                      <ul className="space-y-1">
                        {analysis.strengths.slice(0, 3).map((s: string, i: number) => (
                          <li key={i} className="text-sm text-muted-foreground flex items-start gap-2">
                            <span className="text-green-500 mt-1">•</span>
                            {s}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {analysis.risks && analysis.risks.length > 0 && (
                    <div className="glass-card rounded-xl p-4">
                      <div className="flex items-center gap-2 mb-2">
                        <Warning size={18} weight="fill" className="text-amber-500" />
                        <h4 className="font-semibold text-amber-600 dark:text-amber-400">Risks</h4>
                      </div>
                      <ul className="space-y-1">
                        {analysis.risks.slice(0, 3).map((r: string, i: number) => (
                          <li key={i} className="text-sm text-muted-foreground flex items-start gap-2">
                            <span className="text-amber-500 mt-1">•</span>
                            {r}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>

                {/* Full Analysis Link */}
                <div className="flex justify-end">
                  <Link
                    href={`/analysis?symbol=${pos.symbol}`}
                    className="inline-flex items-center gap-2 text-sm text-primary hover:underline"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <MagnifyingGlass size={16} weight="bold" />
                    View Full Analysis
                  </Link>
                </div>
              </div>
            ) : (
              <div className="text-center py-8 text-muted-foreground">
                <p>No analysis available for {pos.symbol}</p>
                <Link
                  href={`/analysis?symbol=${pos.symbol}`}
                  className="text-primary hover:underline text-sm mt-2 inline-block"
                  onClick={(e) => e.stopPropagation()}
                >
                  Run Analysis
                </Link>
              </div>
            )}
          </td>
        </tr>
      )}
    </>
  );
}

export default function PortfoliosPage() {
  return (
    <AuthGuard>
      <PortfoliosContent />
    </AuthGuard>
  );
}

function PortfoliosContent() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t } = useTranslation();
  const { isAuthenticated } = useAuthStore();
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [analyzeId, setAnalyzeId] = useState<number | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<number | null>(null);
  const [applyStrategyId, setApplyStrategyId] = useState<number | null>(null);
  const [strategyPlan, setStrategyPlan] = useState<RebalanceAnalysisResponse | null>(null);
  const [loadingStrategy, setLoadingStrategy] = useState(false);
  const [executingStrategy, setExecutingStrategy] = useState(false);
  const [editTarget, setEditTarget] = useState<PortfolioResponse | null>(null);
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");

  const closeEditModal = useCallback(() => setEditTarget(null), []);
  const editDialogRef = useFocusTrap(!!editTarget, closeEditModal);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["portfolios"],
    queryFn: portfolioApi.list,
    enabled: isAuthenticated,
  });

  const deleteMutation = useMutation({
    mutationFn: portfolioApi.delete,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["portfolios"] });
      toast.success("Portfolio deleted");
      setExpandedId(null);
    },
    onError: () => {
      toast.error("Failed to delete portfolio");
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: { name?: string; description?: string } }) =>
      portfolioApi.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["portfolios"] });
      toast.success("Portfolio updated");
      setEditTarget(null);
    },
    onError: () => {
      toast.error("Failed to update portfolio");
    },
  });

  // Fetch positions for expanded portfolio
  const { data: positionsData, isLoading: loadingPositions } = useQuery({
    queryKey: ["portfolio-positions", expandedId],
    queryFn: () => portfolioApi.positions(String(expandedId!)),
    enabled: isAuthenticated && !!expandedId,
  });

  // Fetch risk analysis when requested (costs 5 credits)
  const { data: riskData, isLoading: loadingRisk, isFetched: riskFetched } = useQuery({
    queryKey: ["portfolio-risk", analyzeId],
    queryFn: () => portfolioApi.analyze(String(analyzeId!)),
    enabled: isAuthenticated && !!analyzeId,
    staleTime: 10 * 60 * 1000,
    retry: false,
  });

  if (!isAuthenticated) {
    return null;
  }

  const portfolios = data?.portfolios || [];
  const totalValue = portfolios.reduce((sum: number, p) => sum + (p.current_value || 0), 0);
  const totalGainLoss = portfolios.reduce((sum: number, p) => sum + (p.total_gain_loss || 0), 0);
  const positions = positionsData?.positions || [];

  return (
    <AuthenticatedLayout titleKey="portfolios.title">
    <div className="min-h-screen bg-background p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <PageHeader
          title={t("portfolios.title")}
          subtitle="Manage your investment portfolios"
          actions={
            <div className="flex items-center gap-2">
              <Link href="/dashboard" className="btn-outline p-2" aria-label="Back to dashboard">
                <ArrowLeft size={20} weight="bold" />
              </Link>
              <Link href="/portfolios/compare/" className="btn-outline flex items-center gap-2 px-3 py-2 text-sm">
                <Scales size={18} weight="bold" />
                Compare
              </Link>
              <Link href="/portfolios/new" className="btn-accent">
                <Plus size={20} weight="bold" className="mr-2" />
                New Portfolio
              </Link>
              <Link href="/portfolios/settings" className="btn-outline p-2" aria-label="Portfolio settings">
                <GearSix size={20} weight="bold" />
              </Link>
            </div>
          }
        />

        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8 stagger-in">
          <div className="glass-card p-6">
            <div className="flex items-center space-x-3">
              <div className="p-3 bg-accent rounded-2xl">
                <Wallet size={24} weight="fill" className="text-primary" />
              </div>
              <div>
                <p className="text-sm text-muted-foreground">Total Value</p>
                <p className="text-2xl font-heading font-bold">{formatCurrency(totalValue)}</p>
              </div>
            </div>
          </div>
          <div className="glass-card p-6">
            <div className="flex items-center space-x-3">
              <div className={cn(
                "p-3 rounded-2xl",
                totalGainLoss >= 0 ? "bg-green-500/10" : "bg-red-500/10"
              )}>
                {totalGainLoss >= 0 ? (
                  <TrendUp size={24} weight="fill" className="text-green-500" />
                ) : (
                  <TrendDown size={24} weight="fill" className="text-red-500" />
                )}
              </div>
              <div>
                <p className="text-sm text-muted-foreground">Total Gain/Loss</p>
                <p className={cn(
                  "text-2xl font-heading font-bold",
                  totalGainLoss >= 0 ? "text-green-500" : "text-red-500"
                )}>
                  {totalGainLoss >= 0 ? "+" : ""}{formatCurrency(totalGainLoss)}
                </p>
              </div>
            </div>
          </div>
          <div className="glass-card p-6">
            <div className="flex items-center space-x-3">
              <div className="p-3 bg-blue-500/10 rounded-2xl">
                <ChartPie size={24} weight="fill" className="text-blue-500" />
              </div>
              <div>
                <p className="text-sm text-muted-foreground">Portfolios</p>
                <p className="text-2xl font-heading font-bold">{portfolios.length}</p>
              </div>
            </div>
          </div>
        </div>

        {/* Portfolio List */}
        {isLoading ? (
          <div className="flex items-center justify-center py-20">
            <CircleNotch size={32} weight="bold" className="animate-spin text-primary" />
          </div>
        ) : isError ? (
          <div className="glass-card p-12 text-center">
            <Warning size={48} weight="light" className="mx-auto text-destructive mb-4" />
            <h2 className="text-xl font-heading font-semibold mb-2">Unable to load portfolios</h2>
            <p className="text-muted-foreground mb-6">
              Something went wrong while fetching your portfolios. Please try again.
            </p>
            <button onClick={() => refetch()} className="btn-accent">
              <ArrowsClockwise size={20} weight="bold" className="mr-2" />
              Retry
            </button>
          </div>
        ) : portfolios.length === 0 ? (
          <div className="glass-card overflow-hidden">
            <EmptyState
              icon={<ChartPie size={40} weight="light" />}
              title="No portfolios yet"
              description="Create your first portfolio to start tracking your investments and monitoring performance."
              actionLabel="Create Portfolio"
              actionHref="/portfolios/new"
            />
          </div>
        ) : (
          <div className="space-y-4 stagger-in">
            {portfolios.map((portfolio) => {
              const returnPct = portfolio.total_return || 0;
              const isPositive = returnPct >= 0;
              const isExpanded = expandedId === portfolio.id;

              return (
                <div key={portfolio.id} className="glass-card overflow-hidden">
                  {/* Portfolio Summary Row */}
                  <div
                    className="p-6 cursor-pointer glass-table-row transition-colors"
                    role="button"
                    tabIndex={0}
                    aria-expanded={isExpanded}
                    aria-label={`${portfolio.name} portfolio — click to ${isExpanded ? "collapse" : "expand"}`}
                    onClick={() => setExpandedId(isExpanded ? null : portfolio.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        setExpandedId(isExpanded ? null : portfolio.id);
                      }
                    }}
                    onMouseEnter={() => {
                      // Prefetch positions on hover so expansion feels instant
                      if (!isExpanded) {
                        queryClient.prefetchQuery({
                          queryKey: ["portfolio-positions", portfolio.id],
                          queryFn: () => portfolioApi.positions(String(portfolio.id)),
                          staleTime: 60_000,
                        });
                      }
                    }}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-4 min-w-0">
                        <div className="p-3 bg-accent rounded-2xl shrink-0">
                          <ChartPie size={24} weight="fill" className="text-primary" />
                        </div>
                        <div className="min-w-0">
                          <h3 className="text-lg font-heading font-semibold truncate">{portfolio.name}</h3>
                          <p className="text-sm text-muted-foreground truncate">
                            {portfolio.description || "Investment Portfolio"}
                          </p>
                        </div>
                      </div>

                      <div className="flex items-center space-x-6 shrink-0">
                        <div className="text-right hidden md:block">
                          <p className="text-sm text-muted-foreground">Value</p>
                          <p className="text-xl font-bold">
                            {formatCurrency(portfolio.current_value || portfolio.capital || 0)}
                          </p>
                        </div>
                        <div className="text-right hidden md:block">
                          <p className="text-sm text-muted-foreground">Return</p>
                          <p className={cn(
                            "text-xl font-bold",
                            isPositive ? "text-green-500" : "text-red-500"
                          )}>
                            {isPositive ? "+" : ""}{formatPercent(returnPct)}
                          </p>
                        </div>
                        <div className="flex items-center space-x-2">
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              setEditTarget(portfolio);
                              setEditName(portfolio.name || "");
                              setEditDescription(portfolio.description || "");
                            }}
                            className="btn-outline p-2 text-primary hover:bg-primary/10"
                            aria-label="Edit portfolio"
                          >
                            <PencilSimple size={16} weight="bold" />
                          </button>
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              setDeleteTarget(portfolio.id);
                            }}
                            className="btn-outline p-2 text-red-500 hover:bg-red-50"
                            aria-label="Delete portfolio"
                          >
                            <Trash size={16} weight="bold" />
                          </button>
                          {isExpanded ? (
                            <CaretUp size={20} weight="bold" className="text-muted-foreground" />
                          ) : (
                            <CaretDown size={20} weight="bold" className="text-muted-foreground" />
                          )}
                        </div>
                      </div>
                    </div>
                    {/* Mobile-only value & return row */}
                    <div className="flex items-center gap-4 mt-3 md:hidden pl-16">
                      <div>
                        <span className="text-xs text-muted-foreground">Value</span>
                        <p className="text-sm font-bold">
                          {formatCurrency(portfolio.current_value || portfolio.capital || 0)}
                        </p>
                      </div>
                      <div>
                        <span className="text-xs text-muted-foreground">Return</span>
                        <p className={cn(
                          "text-sm font-bold",
                          isPositive ? "text-green-500" : "text-red-500"
                        )}>
                          {isPositive ? "+" : ""}{formatPercent(returnPct)}
                        </p>
                      </div>
                    </div>
                  </div>

                  {/* Expanded Details */}
                  {isExpanded && (
                    <div className="border-t border-border/50 p-6 bg-card/50">
                      {/* Stats Row */}
                      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6 stagger-in">
                        <div className="p-4 glass-card rounded-xl">
                          <p className="text-sm text-muted-foreground">Cost Basis</p>
                          <p className="text-lg font-semibold">
                            {formatCurrency(portfolio.capital || 0)}
                          </p>
                        </div>
                        <div className="p-4 glass-card rounded-xl">
                          <p className="text-sm text-muted-foreground">Current Value</p>
                          <p className="text-lg font-semibold">
                            {formatCurrency(portfolio.current_value || portfolio.capital || 0)}
                          </p>
                        </div>
                        <div className="p-4 glass-card rounded-xl">
                          <p className="text-sm text-muted-foreground">Gain/Loss</p>
                          <p className={cn(
                            "text-lg font-semibold",
                            isPositive ? "text-green-500" : "text-red-500"
                          )}>
                            {isPositive ? "+" : ""}{formatCurrency(portfolio.total_gain_loss || 0)}
                          </p>
                        </div>
                        <div className="p-4 glass-card rounded-xl">
                          <p className="text-sm text-muted-foreground">Positions</p>
                          <p className="text-lg font-semibold">
                            {positions.length}
                          </p>
                        </div>
                      </div>

                      {/* Risk Analysis */}
                      <div className="mb-6">
                        {analyzeId === portfolio.id && loadingRisk ? (
                          <div className="flex items-center justify-center py-6 glass-card rounded-xl">
                            <CircleNotch size={24} weight="bold" className="animate-spin text-primary mr-2" />
                            <span className="text-muted-foreground">Running risk analysis...</span>
                          </div>
                        ) : analyzeId === portfolio.id && riskData?.risk_metrics ? (
                          <div className="space-y-4">
                            <div className="flex items-center justify-between">
                              <div className="flex items-center gap-2">
                                <ShieldCheck size={20} weight="fill" className="text-purple-500" />
                                <h4 className="font-heading font-semibold">Risk Analysis</h4>
                              </div>
                              <span className={cn(
                                "glass-badge",
                                (riskData.risk_metrics.risk_score || 0) <= 3 ? "glass-badge-green" :
                                (riskData.risk_metrics.risk_score || 0) <= 6 ? "glass-badge-amber" :
                                "glass-badge-red"
                              )}>
                                Risk Score: {riskData.risk_metrics.risk_score?.toFixed(1) || "N/A"} / 10
                              </span>
                            </div>
                            {riskData.risk_metrics.recommendation && (
                              <p className="text-sm text-muted-foreground glass-card rounded-xl p-3">
                                <Brain size={14} weight="fill" className="inline mr-1 text-primary" />
                                {riskData.risk_metrics.recommendation}
                              </p>
                            )}
                            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-3 stagger-in">
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">VaR 95%<AIProfessorButton concept="Value at Risk (VaR)" context="The maximum expected loss at a 95% confidence level over a given period" /></p>
                                <p className="text-sm font-semibold">{formatPercent(riskData.risk_metrics.var_95 || 0)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">Parametric VaR 95%</p>
                                <p className="text-sm font-semibold">{formatPercent(riskData.risk_metrics.parametric_var_95 || 0)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">CVaR 95%</p>
                                <p className="text-sm font-semibold">{formatPercent(riskData.risk_metrics.cvar_95 || 0)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">Max Drawdown<AIProfessorButton concept="Maximum Drawdown" context="The largest peak-to-trough decline in portfolio value" /></p>
                                <p className="text-sm font-semibold text-red-500">{formatPercent(riskData.risk_metrics.max_drawdown || 0)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">Avg Drawdown</p>
                                <p className="text-sm font-semibold text-red-500">{formatPercent(riskData.risk_metrics.avg_drawdown || 0)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">Volatility</p>
                                <p className="text-sm font-semibold">{formatPercent(riskData.risk_metrics.portfolio_volatility || 0)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">Beta<AIProfessorButton concept="Beta" context="A measure of a portfolio's sensitivity to market movements" /></p>
                                <p className="text-sm font-semibold">{(riskData.risk_metrics.portfolio_beta || 0).toFixed(2)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">Sharpe Ratio<AIProfessorButton concept="Sharpe Ratio" context="A measure of risk-adjusted return, comparing excess return to portfolio volatility" /></p>
                                <p className="text-sm font-semibold">{(riskData.risk_metrics.sharpe_ratio || 0).toFixed(2)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">Sortino Ratio</p>
                                <p className="text-sm font-semibold">{(riskData.risk_metrics.sortino_ratio || 0).toFixed(2)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">Treynor Ratio</p>
                                <p className="text-sm font-semibold">{(riskData.risk_metrics.treynor_ratio || 0).toFixed(2)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">Calmar Ratio</p>
                                <p className="text-sm font-semibold">{(riskData.risk_metrics.calmar_ratio || 0).toFixed(2)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">R-squared</p>
                                <p className="text-sm font-semibold">{(riskData.risk_metrics.r_squared || 0).toFixed(3)}</p>
                              </div>
                              <div className="p-3 glass-card rounded-xl">
                                <p className="text-xs text-muted-foreground">Recovery Time</p>
                                <p className="text-sm font-semibold">{(riskData.risk_metrics.recovery_time_days || 0).toFixed(0)} days</p>
                              </div>
                            </div>
                            {/* Stress Tests */}
                            {riskData.stress_tests && Object.keys(riskData.stress_tests).length > 0 && (
                              <div>
                                <h5 className="text-sm font-semibold mb-2 flex items-center gap-1">
                                  <Lightning size={14} weight="fill" className="text-amber-500" />
                                  Stress Tests
                                </h5>
                                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 stagger-in">
                                  {Object.entries(riskData.stress_tests).map(([scenario, impact]: [string, any]) => (
                                    <div key={scenario} className="p-3 bg-background rounded-lg">
                                      <p className="text-xs text-muted-foreground capitalize">{scenario.replace(/_/g, " ")}</p>
                                      <p className={cn(
                                        "text-sm font-semibold",
                                        typeof impact === "number" && impact < 0 ? "text-red-500" : "text-green-500"
                                      )}>
                                        {typeof impact === "number" ? formatPercent(impact) : String(impact)}
                                      </p>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>
                        ) : (
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              setAnalyzeId(portfolio.id);
                            }}
                            className="w-full flex items-center justify-center gap-2 p-3 glass-card rounded-xl border border-dashed border-primary/30 hover:border-primary/60 hover:bg-primary/5 transition-colors text-sm text-primary"
                          >
                            <ShieldCheck size={18} weight="fill" />
                            Run Risk Analysis
                            <span className="text-xs opacity-70">(5 credits)</span>
                          </button>
                        )}
                      </div>

                      {/* Positions */}
                      <div className="mb-4">
                        <div className="flex justify-between items-center mb-4">
                          <h4 className="font-heading font-semibold">Positions</h4>
                          <div className="flex gap-2">
                            {(() => {
                              // Build positions string from actual positions or target_allocation
                              const targetAlloc = portfolio.target_allocation || {};
                              const hasPositions = positions.length > 0;
                              const hasTargetAlloc = Object.keys(targetAlloc).length > 0;
                              if (!hasPositions && !hasTargetAlloc) return null;
                              return (
                                <button
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    const params = new URLSearchParams();
                                    params.set("strategy", portfolio.name || "Portfolio");
                                    const principal = portfolio.capital || portfolio.current_value || 10000;
                                    params.set("principal", String(principal));
                                    let posStr = "";
                                    if (hasPositions) {
                                      const totalMv = positions.reduce((s: number, p: Position) => s + (p.market_value || 0), 0);
                                      posStr = positions
                                        .filter((p: Position) => p.symbol)
                                        .map((p: Position) => {
                                          const pct = (p.weight ?? 0) > 0
                                            ? Math.round((p.weight ?? 0) * 100)
                                            : totalMv > 0
                                              ? Math.round(((p.market_value || 0) / totalMv) * 100)
                                              : Math.round(100 / positions.length);
                                          return `${p.symbol}:${pct}`;
                                        })
                                        .join(",");
                                    } else {
                                      // Use target_allocation from strategy creation
                                      posStr = Object.entries(targetAlloc)
                                        .filter(([, pct]) => (pct as number) > 0)
                                        .map(([symbol, pct]) => `${symbol}:${Math.round(pct as number)}`)
                                        .join(",");
                                    }
                                    if (posStr) {
                                      params.set("positions", posStr);
                                    }
                                    params.set("portfolio_id", String(portfolio.id));
                                    router.push(`/trading?${params.toString()}`);
                                  }}
                                  className="btn-outline text-sm flex items-center gap-1"
                                >
                                  <Lightning size={16} weight="fill" />
                                  Execute Trades
                                </button>
                              );
                            })()}
                            <button
                              onClick={async (e) => {
                                e.stopPropagation();
                                setApplyStrategyId(portfolio.id);
                                setLoadingStrategy(true);
                                try {
                                  const plan = await brokerApi.rebalanceAnalysis(Number(portfolio.id));
                                  setStrategyPlan(plan);
                                } catch {
                                  toast.error("Failed to generate strategy plan");
                                  setApplyStrategyId(null);
                                } finally {
                                  setLoadingStrategy(false);
                                }
                              }}
                              className="btn-outline text-sm flex items-center gap-1"
                            >
                              <ArrowsClockwise size={16} weight="bold" />
                              Apply Strategy
                            </button>
                            <Link href="/trading" className="btn-accent text-sm">
                              <Plus size={16} weight="bold" className="mr-1" />
                              Add Position
                            </Link>
                          </div>
                        </div>

                        {loadingPositions ? (
                          <div className="flex justify-center py-8">
                            <CircleNotch size={24} weight="bold" className="animate-spin text-primary" />
                          </div>
                        ) : positions.length === 0 ? (
                          <div className="text-center py-8 glass-card rounded-xl">
                            <Pulse size={40} weight="light" className="mx-auto text-muted-foreground mb-2" />
                            <p className="text-muted-foreground">No positions yet</p>
                            <Link href="/trading" className="text-primary hover:underline text-sm">
                              Start trading
                            </Link>
                          </div>
                        ) : (
                          <div className="overflow-x-auto">
                            <p className="text-xs text-muted-foreground mb-3 flex items-center gap-1">
                              <CaretDown size={12} />
                              Click on a position to view detailed analysis
                            </p>
                            <table className="w-full">
                              <thead>
                                <tr className="border-b border-border/50 bg-card/30">
                                  <th className="text-left py-3 px-4 font-medium text-sm text-muted-foreground">Symbol</th>
                                  <th className="text-right py-3 px-4 font-medium text-sm text-muted-foreground">Qty</th>
                                  <th className="text-right py-3 px-4 font-medium text-sm text-muted-foreground">Entry Price</th>
                                  <th className="text-right py-3 px-4 font-medium text-sm text-muted-foreground">Price</th>
                                  <th className="text-right py-3 px-4 font-medium text-sm text-muted-foreground">Value</th>
                                  <th className="text-right py-3 px-4 font-medium text-sm text-muted-foreground">Return</th>
                                </tr>
                              </thead>
                              <tbody>
                                {positions.map((pos: Position) => (
                                  <PositionRow key={pos.symbol} pos={pos} portfolioId={portfolio.id} />
                                ))}
                              </tbody>
                            </table>
                          </div>
                        )}
                      </div>

                      {/* Export Buttons */}
                      <div className="flex items-center gap-3 pt-4 border-t border-border/50">
                        <span className="text-sm text-muted-foreground flex items-center gap-1">
                          <DownloadSimple size={16} weight="bold" />
                          Export:
                        </span>
                        <button
                          onClick={async (e) => {
                            e.stopPropagation();
                            try {
                              const blob = await portfolioApi.exportPortfolio(String(portfolio.id), "pdf");
                              const url = window.URL.createObjectURL(blob);
                              const a = document.createElement("a");
                              a.href = url;
                              a.download = `${portfolio.name || "portfolio"}.pdf`;
                              a.click();
                              window.URL.revokeObjectURL(url);
                              toast.success("PDF downloaded");
                            } catch { toast.error("PDF export failed"); }
                          }}
                          className="btn-outline text-xs px-3 py-1.5 flex items-center gap-1"
                        >
                          <FilePdf size={16} weight="fill" className="text-red-500" />
                          PDF
                        </button>
                        <button
                          onClick={async (e) => {
                            e.stopPropagation();
                            try {
                              const blob = await portfolioApi.exportPortfolio(String(portfolio.id), "excel");
                              const url = window.URL.createObjectURL(blob);
                              const a = document.createElement("a");
                              a.href = url;
                              a.download = `${portfolio.name || "portfolio"}.xlsx`;
                              a.click();
                              window.URL.revokeObjectURL(url);
                              toast.success("Excel downloaded");
                            } catch { toast.error("Excel export failed"); }
                          }}
                          className="btn-outline text-xs px-3 py-1.5 flex items-center gap-1"
                        >
                          <FileXls size={16} weight="fill" className="text-green-600" />
                          Excel
                        </button>
                        <button
                          onClick={async (e) => {
                            e.stopPropagation();
                            try {
                              const blob = await portfolioApi.exportPortfolio(String(portfolio.id), "csv");
                              const url = window.URL.createObjectURL(blob);
                              const a = document.createElement("a");
                              a.href = url;
                              a.download = `${portfolio.name || "portfolio"}.csv`;
                              a.click();
                              window.URL.revokeObjectURL(url);
                              toast.success("CSV downloaded");
                            } catch { toast.error("CSV export failed"); }
                          }}
                          className="btn-outline text-xs px-3 py-1.5 flex items-center gap-1"
                        >
                          <FileCsv size={16} weight="fill" className="text-blue-500" />
                          CSV
                        </button>
                        <button
                          onClick={async (e) => {
                            e.stopPropagation();
                            try {
                              const blob = await portfolioApi.exportPortfolio(String(portfolio.id), "json");
                              const url = window.URL.createObjectURL(blob);
                              const a = document.createElement("a");
                              a.href = url;
                              a.download = `${portfolio.name || "portfolio"}.json`;
                              a.click();
                              window.URL.revokeObjectURL(url);
                              toast.success("JSON downloaded");
                            } catch { toast.error("JSON export failed"); }
                          }}
                          className="btn-outline text-xs px-3 py-1.5 flex items-center gap-1"
                        >
                          <FileJs size={16} weight="fill" className="text-amber-500" />
                          JSON
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Investment Disclaimer */}
      <div className="mt-8 pt-6 border-t border-border/50">
        <p className="text-xs text-muted-foreground text-center">
          Portfolio values and returns shown are based on market data and may be delayed.
          This does not constitute financial advice. Past performance is not indicative of future results.
        </p>
      </div>

      <ConfirmDialog
        open={!!deleteTarget}
        onConfirm={() => {
          if (deleteTarget) deleteMutation.mutate(String(deleteTarget));
          setDeleteTarget(null);
        }}
        onCancel={() => setDeleteTarget(null)}
        title="Delete Portfolio"
        description="This will permanently delete the portfolio and all its positions. This action cannot be undone."
        confirmLabel="Delete"
        variant="danger"
        isPending={deleteMutation.isPending}
      />

      {/* Edit Portfolio Modal */}
      {editTarget && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" role="presentation" onClick={closeEditModal}>
          <div
            ref={editDialogRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="edit-portfolio-title"
            className="glass-card rounded-2xl shadow-xl max-w-md w-full p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between mb-6">
              <h3 id="edit-portfolio-title" className="text-lg font-semibold flex items-center gap-2">
                <PencilSimple size={20} weight="fill" className="text-primary" />
                Edit Portfolio
              </h3>
              <button onClick={closeEditModal} className="btn-outline p-1.5" aria-label="Close">
                <X size={16} weight="bold" />
              </button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!editName.trim()) { toast.error("Name is required"); return; }
                updateMutation.mutate({
                  id: String(editTarget.id),
                  data: { name: editName.trim(), description: editDescription.trim() },
                });
              }}
              className="space-y-4"
            >
              <div>
                <label className="block text-sm font-medium mb-1.5">Portfolio Name</label>
                <input
                  type="text"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  className="w-full glass-input"
                  placeholder="My Portfolio"
                  autoFocus
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1.5">Description</label>
                <textarea
                  value={editDescription}
                  onChange={(e) => setEditDescription(e.target.value)}
                  className="w-full glass-input resize-none"
                  rows={3}
                  placeholder="Optional description..."
                />
              </div>
              <div className="flex gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setEditTarget(null)}
                  className="flex-1 btn-outline"
                  disabled={updateMutation.isPending}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="flex-1 btn-accent flex items-center justify-center gap-2"
                  disabled={updateMutation.isPending}
                >
                  {updateMutation.isPending ? (
                    <CircleNotch size={16} weight="bold" className="animate-spin" />
                  ) : (
                    <FloppyDisk size={16} weight="bold" />
                  )}
                  {updateMutation.isPending ? "Saving…" : "Save Changes"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Apply Strategy Modal */}
      {applyStrategyId && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="glass-card rounded-2xl shadow-xl max-w-lg w-full max-h-[80vh] overflow-y-auto p-6">
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
              <Lightning size={20} weight="fill" className="text-primary" />
              Apply Strategy – Batch Orders
            </h3>
            {loadingStrategy ? (
              <div className="flex items-center justify-center py-8">
                <CircleNotch size={24} weight="bold" className="animate-spin mr-2" />
                Generating rebalance plan…
              </div>
            ) : strategyPlan ? (
              (() => {
                // Map backend actions → order rows
                const planOrders = (strategyPlan.actions || strategyPlan.orders || strategyPlan.trades || [] as Array<Record<string, unknown>>).map((a) => {
                  const act = a as unknown as PlanAction;
                  const symbol = act.symbol || act.new_ticker || act.old_ticker || "???";
                  let side: "buy" | "sell" = "buy";
                  if (act.side) {
                    side = act.side as "buy" | "sell";
                  } else if (act.action_type === "close_to_cash") {
                    side = "sell";
                  } else if (act.action_type === "resize") {
                    // positive drift = overweight → sell; negative drift = underweight → buy
                    side = (act.drift_amount ?? 0) > 0 || ((act.new_weight ?? 0) < (act.old_weight ?? 0)) ? "sell" : "buy";
                  } else if (act.action_type === "add_position") {
                    side = "buy";
                  }
                  const quantity = act.quantity || act.shares_traded || 0;
                  return { symbol, side, quantity: Math.abs(quantity), trade_value: act.trade_value };
                }).filter((o) => o.quantity > 0);

                if (!strategyPlan.needs_rebalance || planOrders.length === 0) {
                  return (
                    <div className="text-center py-8">
                      <CheckCircle size={40} weight="fill" className="text-green-500 mx-auto mb-3" />
                      <p className="font-medium mb-1">Portfolio is already aligned</p>
                      <p className="text-sm text-muted-foreground mb-4">No trades are needed at this time.</p>
                      <button onClick={() => { setApplyStrategyId(null); setStrategyPlan(null); }} className="btn-outline">Close</button>
                    </div>
                  );
                }

                return (
                  <>
                    <p className="text-sm text-muted-foreground mb-4">
                      The following {planOrders.length} order{planOrders.length !== 1 ? "s" : ""} will be placed to align this portfolio with its target strategy:
                    </p>
                    <div className="border border-border/50 rounded-xl overflow-x-auto mb-4">
                      <table className="w-full text-sm">
                        <thead>
                          <tr className="bg-card/30 border-b border-border/50">
                            <th className="text-left py-2 px-3 font-medium">Symbol</th>
                            <th className="text-left py-2 px-3 font-medium">Side</th>
                            <th className="text-right py-2 px-3 font-medium">Qty</th>
                          </tr>
                        </thead>
                        <tbody>
                          {planOrders.map((order: { symbol: string; side: "buy" | "sell"; quantity: number; trade_value?: number }, i: number) => (
                            <tr key={i} className="border-b border-border/50 last:border-0 glass-table-row">
                              <td className="py-2 px-3 font-mono">{order.symbol}</td>
                              <td className="py-2 px-3">
                                <span className={cn(
                                  "glass-badge",
                                  order.side === "buy" ? "glass-badge-green" : "glass-badge-red"
                                )}>
                                  {order.side?.toUpperCase()}
                                </span>
                              </td>
                              <td className="py-2 px-3 text-right">{order.quantity.toFixed(2)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="text-xs text-muted-foreground mb-4 flex items-center gap-1">
                      <Warning size={14} />
                      Orders execute sequentially with a 1s rate limit. Market orders execute at current price.
                    </p>
                    <div className="flex gap-3">
                      <button
                        onClick={() => {
                          setApplyStrategyId(null);
                          setStrategyPlan(null);
                        }}
                        className="flex-1 btn-outline"
                        disabled={executingStrategy}
                      >
                        Cancel
                      </button>
                      <button
                        onClick={async () => {
                          setExecutingStrategy(true);
                          try {
                            const orders = planOrders.map((o: { symbol: string; side: "buy" | "sell"; quantity: number; trade_value?: number }) => ({
                              symbol: o.symbol,
                              side: o.side,
                              quantity: o.quantity,
                              order_type: "market",
                            }));
                            await brokerApi.batchOrders(Number(applyStrategyId), orders);
                            toast.success(`${orders.length} order${orders.length !== 1 ? "s" : ""} placed successfully`);
                            queryClient.invalidateQueries({ queryKey: ["portfolios"] });
                            setApplyStrategyId(null);
                            setStrategyPlan(null);
                          } catch (err: unknown) {
                            const detail = (err as { response?: { data?: { detail?: string | Array<{ msg?: string; message?: string }> } } })?.response?.data?.detail;
                            const msg = typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((d: { msg?: string; message?: string }) => d.msg || d.message || JSON.stringify(d)).join("; ") : "Batch order failed";
                            toast.error(msg);
                          } finally {
                            setExecutingStrategy(false);
                          }
                        }}
                        disabled={executingStrategy}
                        className="flex-1 btn-accent flex items-center justify-center gap-2"
                      >
                        {executingStrategy && <CircleNotch size={16} weight="bold" className="animate-spin" />}
                        {executingStrategy ? "Executing…" : `Execute ${planOrders.length} Order${planOrders.length !== 1 ? "s" : ""}`}
                      </button>
                    </div>
                  </>
                );
              })()
            ) : (
              <div className="text-center py-6">
                <p className="text-muted-foreground">No rebalance plan available.</p>
                <button
                  onClick={() => {
                    setApplyStrategyId(null);
                    setStrategyPlan(null);
                  }}
                  className="btn-outline mt-4"
                >
                  Close
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
    </AuthenticatedLayout>
  );
}
