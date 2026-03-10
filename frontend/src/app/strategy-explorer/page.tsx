"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  Target,
  Shield,
  CurrencyDollar,
  TrendUp,
  CaretDown,
  CaretRight,
  ChartBar,
  CircleNotch,
  CheckCircle,
  Sparkle,
  Warning,
  Info,
  ChartPie,
  Lightning,
  Briefcase,
  MagnifyingGlass,
  ArrowSquareOut,
  Brain,
  Pulse,
  UsersThree,
  CaretUp,
} from "@phosphor-icons/react";
import { strategyApi, portfolioApi, analysisApi, useAuthStore } from "@/lib/api";
import type { StrategyRecommendation } from "@/types/api";
import { formatCurrency, formatPercent, cn } from "@/lib/utils";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useTranslation } from "@/lib/i18n";
import { toast } from "sonner";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import BacktestWidget from "@/components/BacktestWidget";
import RiskPreviewPanel from "@/components/RiskPreviewPanel";

// Expandable Allocation Card with Analysis
function AllocationCard({
  ticker,
  companyName,
  allocation,
  dollarAmount,
  onAllocationChange,
  allocations,
}: {
  ticker: string;
  companyName?: string;
  allocation: number;
  dollarAmount: number;
  onAllocationChange: (ticker: string, value: number) => void;
  allocations: Record<string, number>;
}) {
  const [isExpanded, setIsExpanded] = useState(false);

  // Fetch real fundamental analysis when expanded
  const { data: fundamentalResponse, isLoading: fundamentalLoading } = useQuery({
    queryKey: ["fundamental-analysis", ticker],
    queryFn: () => analysisApi.fundamental(ticker),
    enabled: isExpanded,
    staleTime: 5 * 60 * 1000, // 5 minutes
    retry: 1,
  });

  const fundamental = fundamentalResponse?.analysis ?? null;

  return (
    <div className="glass-card overflow-hidden">
      {/* Header - Always Visible */}
      <div
        className="p-4 cursor-pointer glass-table-row transition-colors"
        onClick={() => setIsExpanded(!isExpanded)}
      >
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-3">
            {isExpanded ? (
              <CaretUp className="h-5 w-5 text-primary" />
            ) : (
              <CaretDown className="h-5 w-5 text-muted-foreground" />
            )}
            <div>
              <span className="font-bold text-lg">{ticker}</span>
              <span className="text-muted-foreground ml-2 text-sm">{companyName}</span>
            </div>
          </div>
          <div className="text-right">
            <span className="font-semibold text-primary text-lg">{allocation}%</span>
            <span className="text-muted-foreground ml-2">({formatCurrency(dollarAmount)})</span>
          </div>
        </div>
        <input
          type="range"
          min="0"
          max="100"
          value={allocation}
          onClick={(e) => e.stopPropagation()}
          onChange={(e) => {
            e.stopPropagation();
            const newValue = Number(e.target.value);
            const otherAllocations = Object.entries(allocations)
              .filter(([t]) => t !== ticker)
              .reduce((sum, [, v]) => sum + v, 0);

            if (newValue + otherAllocations <= 100) {
              onAllocationChange(ticker, newValue);
            }
          }}
          className="w-full h-2 bg-muted rounded-lg appearance-none cursor-pointer accent-primary"
        />
      </div>

      {/* Expanded Analysis Section */}
      {isExpanded && (
        <div className="border-t border-border bg-muted/30 p-4">
          <div className="space-y-4">
              {/* Analysis Tabs Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 stagger-in">
                {/* Fundamental Analysis */}
                <div className="glass-card p-4">
                  <div className="flex items-center gap-2 mb-3">
                    <div className="p-1.5 bg-blue-100 dark:bg-blue-900/30 rounded-lg">
                      <ChartBar className="h-4 w-4 text-blue-600 dark:text-blue-400" />
                    </div>
                    <h4 className="font-semibold text-sm">Fundamental</h4>
                  </div>
                  {fundamentalLoading ? (
                    <div className="flex items-center justify-center py-4">
                      <CircleNotch className="h-5 w-5 animate-spin text-primary" />
                      <span className="ml-2 text-xs text-muted-foreground">Loading real data…</span>
                    </div>
                  ) : fundamental ? (
                    <div className="space-y-2 text-sm">
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">P/E Ratio</span>
                        <span className="font-medium">{typeof fundamental.pe_ratio === 'number' ? fundamental.pe_ratio.toFixed(1) : "N/A"}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">Revenue Growth</span>
                        <span className={cn("font-medium", (fundamental.revenue_growth ?? 0) > 0 ? "text-green-500" : "text-red-500")}>
                          {typeof fundamental.revenue_growth === 'number' ? formatPercent(fundamental.revenue_growth) : "N/A"}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">Profit Margin</span>
                        <span className="font-medium">{typeof fundamental.profit_margin === 'number' ? formatPercent(fundamental.profit_margin) : "N/A"}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">Debt/Equity</span>
                        <span className="font-medium">{typeof fundamental.debt_to_equity === 'number' ? fundamental.debt_to_equity.toFixed(2) : "N/A"}</span>
                      </div>
                      {fundamental.recommendation && (
                        <div className="pt-2 border-t border-border">
                          <span className={cn(
                            "px-2 py-1 rounded-full text-xs font-medium",
                            fundamental.recommendation.toLowerCase() === "buy" && "glass-badge-green",
                            fundamental.recommendation.toLowerCase() === "hold" && "glass-badge-amber",
                            fundamental.recommendation.toLowerCase() === "sell" && "glass-badge-red"
                          )}>
                            {fundamental.recommendation.toUpperCase()}
                          </span>
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="text-sm text-muted-foreground">No data available</p>
                  )}
                </div>

                {/* Technical Analysis */}
                <div className="glass-card p-4">
                  <div className="flex items-center gap-2 mb-3">
                    <div className="p-1.5 bg-purple-100 dark:bg-purple-900/30 rounded-lg">
                      <Pulse className="h-4 w-4 text-purple-600 dark:text-purple-400" />
                    </div>
                    <h4 className="font-semibold text-sm">Technical</h4>
                  </div>
                  <div className="flex flex-col items-center justify-center py-4 text-center">
                    <Pulse className="h-6 w-6 text-muted-foreground/40 mb-2" />
                    <p className="text-xs text-muted-foreground">Available in full analysis</p>
                    <Link
                      href={`/analysis?symbol=${ticker}`}
                      className="text-xs text-primary hover:underline mt-1"
                      onClick={(e) => e.stopPropagation()}
                    >
                      View Technical →
                    </Link>
                  </div>
                </div>

                {/* Sentiment Analysis */}
                <div className="glass-card p-4">
                  <div className="flex items-center gap-2 mb-3">
                    <div className="p-1.5 bg-amber-100 dark:bg-amber-900/30 rounded-lg">
                      <UsersThree className="h-4 w-4 text-amber-600 dark:text-amber-400" />
                    </div>
                    <h4 className="font-semibold text-sm">Sentiment</h4>
                  </div>
                  <div className="flex flex-col items-center justify-center py-4 text-center">
                    <UsersThree className="h-6 w-6 text-muted-foreground/40 mb-2" />
                    <p className="text-xs text-muted-foreground">Available in full analysis</p>
                    <Link
                      href={`/analysis?symbol=${ticker}`}
                      className="text-xs text-primary hover:underline mt-1"
                      onClick={(e) => e.stopPropagation()}
                    >
                      View Sentiment →
                    </Link>
                  </div>
                </div>

                {/* AI Committee */}
                <div className="glass-card p-4">
                  <div className="flex items-center gap-2 mb-3">
                    <div className="p-1.5 bg-primary/10 rounded-lg">
                      <Brain className="h-4 w-4 text-primary" />
                    </div>
                    <h4 className="font-semibold text-sm">AI Committee</h4>
                  </div>
                  {fundamentalLoading ? (
                    <div className="flex items-center justify-center py-4">
                      <CircleNotch className="h-5 w-5 animate-spin text-primary" />
                      <span className="ml-2 text-xs text-muted-foreground">Analyzing…</span>
                    </div>
                  ) : fundamental?.summary ? (
                    <div className="space-y-2">
                      <p className="text-xs text-muted-foreground leading-relaxed line-clamp-4">
                        {fundamental.summary}
                      </p>
                      {((fundamental.strengths?.length ?? 0) > 0 || (fundamental.risks?.length ?? 0) > 0) && (
                        <div className="pt-2 border-t space-y-1">
                          {fundamental.strengths?.slice(0, 2).map((s: string, i: number) => (
                            <div key={i} className="flex items-start gap-1 text-xs">
                              <TrendUp className="h-3 w-3 text-green-500 shrink-0 mt-0.5" />
                              <span className="text-muted-foreground line-clamp-1">{s}</span>
                            </div>
                          ))}
                          {fundamental.risks?.slice(0, 1).map((r: string, i: number) => (
                            <div key={i} className="flex items-start gap-1 text-xs">
                              <Warning className="h-3 w-3 text-amber-500 shrink-0 mt-0.5" />
                              <span className="text-muted-foreground line-clamp-1">{r}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="text-sm text-muted-foreground">No AI analysis available</p>
                  )}
                </div>
              </div>

              {/* View Full Analysis Link */}
              <div className="flex justify-end">
                <Link
                  href={`/analysis?symbol=${ticker}`}
                  className="inline-flex items-center gap-2 text-sm text-primary hover:underline"
                  onClick={(e) => e.stopPropagation()}
                >
                  <MagnifyingGlass className="h-4 w-4" />
                  View Full Analysis
                  <ArrowSquareOut className="h-3 w-3" />
                </Link>
              </div>
            </div>
        </div>
      )}
    </div>
  );
}

interface AlignedStock {
  ticker: string;
  company_name: string;
  sector: string;
  alignment_score: number;
  alignment_strength: string;
}

const TIME_HORIZONS = [
  { value: "short", label: "Short-term (< 1 year)", icon: "⚡" },
  { value: "medium", label: "Medium-term (1-3 years)", icon: "📅" },
  { value: "long", label: "Long-term (3-10 years)", icon: "📈" },
  { value: "multi_year", label: "Multi-year (10+ years)", icon: "🏦" },
];

const RISK_LEVELS = [
  { value: "conservative", label: "Conservative", color: "bg-green-500", description: "Lower risk, steadier returns" },
  { value: "moderate", label: "Moderate", color: "bg-yellow-500", description: "Balanced risk and reward" },
  { value: "aggressive", label: "Aggressive", color: "bg-red-500", description: "Higher risk, higher potential returns" },
];

const INVESTMENT_GOALS = [
  { value: "growth", label: "Growth", icon: TrendUp, description: "Capital appreciation" },
  { value: "income", label: "Income", icon: CurrencyDollar, description: "Regular dividends" },
  { value: "preservation", label: "Preservation", icon: Shield, description: "Protect capital" },
  { value: "balanced", label: "Balanced", icon: ChartPie, description: "Mix of growth & income" },
];

const MARKET_REGIONS = [
  { value: "us", label: "🇺🇸 United States", description: "NYSE/NASDAQ" },
  { value: "europe", label: "🇪🇺 Europe", description: "LSE/Euronext" },
  { value: "asia", label: "🌏 Asia", description: "TSE/HKEX" },
  { value: "emerging", label: "🌐 Emerging", description: "Emerging Markets" },
  { value: "global", label: "🌎 Global", description: "All Markets" },
];

export default function StrategyExplorerPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { isAuthenticated, _hasHydrated } = useAuthStore();
  const { t } = useTranslation();

  // Step state
  const [currentStep, setCurrentStep] = useState(1);

  // Form state
  const [principal, setPrincipal] = useState(10000);
  const [timeHorizon, setTimeHorizon] = useState("long");
  const [riskLevel, setRiskLevel] = useState("moderate");
  const [investmentGoal, setInvestmentGoal] = useState("growth");
  const [marketRegion, setMarketRegion] = useState("us");

  // Selection state
  const [selectedStrategy, setSelectedStrategy] = useState<StrategyRecommendation | null>(null);
  const [selectedStocks, setSelectedStocks] = useState<string[]>([]);
  const [allocations, setAllocations] = useState<Record<string, number>>({});

  useEffect(() => {
    if (_hasHydrated && !isAuthenticated) {
      router.push("/login");
    }
  }, [isAuthenticated, _hasHydrated, router]);

  // Create portfolio mutation
  const createPortfolioMutation = useMutation({
    mutationFn: async () => {
      const baseName = `${selectedStrategy?.name} Portfolio`;
      const timestamp = new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD
      // Build target allocation from selected stocks
      const targetAlloc: Record<string, number> = {};
      selectedStocks.forEach((ticker) => {
        if ((allocations[ticker] ?? 0) > 0) {
          targetAlloc[ticker] = allocations[ticker]!;
        }
      });
      // Try with base name first, append date if duplicate
      try {
        return await portfolioApi.create({
          name: baseName,
          description: `Portfolio based on ${selectedStrategy?.name} strategy with ${selectedStocks.length} positions`,
          capital: principal,
          target_allocation: targetAlloc,
        });
      } catch (err: unknown) {
        const axiosErr = err as { response?: { status?: number } };
        if (axiosErr?.response?.status === 409) {
          return await portfolioApi.create({
            name: `${baseName} (${timestamp})`,
            description: `Portfolio based on ${selectedStrategy?.name} strategy with ${selectedStocks.length} positions`,
            capital: principal,
            target_allocation: targetAlloc,
          });
        }
        throw err;
      }
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["portfolios"] });
      toast.success("Portfolio created successfully!");
      router.push(`/portfolios`);
    },
    onError: (error: { response?: { data?: { detail?: string } }; message?: string }) => {
      toast.error(error?.response?.data?.detail || "Failed to create portfolio");
    },
  });

  // Fetch recommendations
  const {
    data: recommendationsData,
    isPending: recommendationsLoading,
    mutate: fetchRecommendations
  } = useMutation({
    mutationFn: () => strategyApi.recommendations({
      principal,
      time_horizon: timeHorizon,
      risk_level: riskLevel,
      investment_goal: investmentGoal,
      market_region: marketRegion,
    }),
    onSuccess: (data) => {
      if ((data.recommendations?.length ?? 0) > 0) {
        setCurrentStep(2);
        toast.success(`Found ${data.recommendations!.length} matching strategies!`);
      } else {
        toast.error("No strategies found. Try adjusting your criteria.");
      }
    },
    onError: () => {
      toast.error("Failed to fetch recommendations. Please try again.");
    },
  });

  // Fetch aligned stocks for selected strategy
  const { data: alignedStocksData, isLoading: stocksLoading } = useQuery({
    queryKey: ["aligned-stocks", selectedStrategy?.slug],
    queryFn: () => strategyApi.alignedStocks(selectedStrategy!.slug, 20, 50),
    enabled: !!selectedStrategy,
  });

  const recommendations = recommendationsData?.recommendations ?? [];
  const alignedStocks = (alignedStocksData?.aligned_stocks ?? []) as unknown as AlignedStock[];

  // Calculate total allocation
  const totalAllocation = Object.values(allocations).reduce((sum, val) => sum + val, 0);
  const remainingAllocation = 100 - totalAllocation;

  if (!isAuthenticated) {
    return null;
  }

  return (
    <AuthenticatedLayout titleKey="strategy_explorer.title">
      <div className="max-w-6xl mx-auto">
        {/* Header */}
        <div className="flex items-center space-x-4 mb-8">
          <Link href="/dashboard" className="btn-outline p-2" aria-label="Back to dashboard">
            <ArrowLeft className="h-5 w-5" />
          </Link>
          <div>
            <h1 className="text-3xl font-bold">{t("strategy_explorer.title")}<AIProfessorButton concept="Investment Strategy Selection" context="How to choose an investment strategy based on risk tolerance, time horizon, and financial goals" /></h1>
            <p className="text-muted-foreground">Find the perfect investment strategy for your goals</p>
          </div>
        </div>

        {/* Progress Steps */}
        <div className="flex items-center justify-center mb-8">
          {[1, 2, 3, 4].map((step) => (
            <div key={step} className="flex items-center">
              <div
                className={cn(
                  "w-10 h-10 rounded-full flex items-center justify-center font-semibold",
                  currentStep >= step
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted text-muted-foreground"
                )}
              >
                {currentStep > step ? <CheckCircle className="h-5 w-5" /> : step}
              </div>
              {step < 4 && (
                <div
                  className={cn(
                    "w-20 h-1 mx-2",
                    currentStep > step ? "bg-primary" : "bg-muted"
                  )}
                />
              )}
            </div>
          ))}
        </div>

        {/* Step Labels */}
        <div className="flex justify-center mb-8 text-sm text-muted-foreground">
          <span className={cn("w-32 text-center", currentStep === 1 && "text-primary font-medium")}>
            Parameters
          </span>
          <span className={cn("w-32 text-center", currentStep === 2 && "text-primary font-medium")}>
            Strategy
          </span>
          <span className={cn("w-32 text-center", currentStep === 3 && "text-primary font-medium")}>
            Stocks
          </span>
          <span className={cn("w-32 text-center", currentStep === 4 && "text-primary font-medium")}>
            Allocate
          </span>
        </div>

        {/* Step 1: Investment Parameters */}
        {currentStep === 1 && (
          <div className="glass-card p-8 max-w-3xl mx-auto">
            <h2 className="text-2xl font-bold mb-6 flex items-center gap-2">
              <Target className="h-6 w-6 text-primary" />
              Define Your Investment Parameters
            </h2>

            <div className="space-y-6">
              {/* Principal Amount */}
              <div>
                <label className="block text-sm font-medium mb-2">
                  💵 Principal Amount
                </label>
                <div className="relative">
                  <CurrencyDollar className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
                  <input
                    type="number"
                    value={principal}
                    onChange={(e) => setPrincipal(Number(e.target.value))}
                    min={1000}
                    max={10000000}
                    step={1000}
                    className="glass-input pl-10 w-full"
                  />
                </div>
                <p className="text-xs text-muted-foreground mt-1">
                  How much do you want to invest?
                </p>
              </div>

              {/* Time Horizon */}
              <div>
                <label className="block text-sm font-medium mb-2">
                  ⏱️ Time Horizon
                </label>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                  {TIME_HORIZONS.map((th) => (
                    <button
                      key={th.value}
                      onClick={() => setTimeHorizon(th.value)}
                      className={cn(
                        "p-3 rounded-xl text-left transition-all",
                        timeHorizon === th.value
                          ? "glass-card border-primary/50 bg-primary/10 shadow-[0_0_15px_rgba(114,8,134,0.1)]"
                          : "glass-card glass-card-hover"
                      )}
                    >
                      <span className="text-lg">{th.icon}</span>
                      <p className="text-sm font-medium mt-1">{th.label.split(" ")[0]}</p>
                    </button>
                  ))}
                </div>
              </div>

              {/* Risk Level */}
              <div>
                <label className="block text-sm font-medium mb-2">
                  📊 Risk Tolerance
                </label>
                <div className="grid grid-cols-3 gap-3">
                  {RISK_LEVELS.map((rl) => (
                    <button
                      key={rl.value}
                      onClick={() => setRiskLevel(rl.value)}
                      className={cn(
                        "p-4 rounded-xl text-center transition-all",
                        riskLevel === rl.value
                          ? "glass-card border-primary/50 bg-primary/10 shadow-[0_0_15px_rgba(114,8,134,0.1)]"
                          : "glass-card glass-card-hover"
                      )}
                    >
                      <div className={cn("w-3 h-3 rounded-full mx-auto mb-2", rl.color)} />
                      <p className="font-medium">{rl.label}</p>
                      <p className="text-xs text-muted-foreground mt-1">{rl.description}</p>
                    </button>
                  ))}
                </div>
              </div>

              {/* Investment Goal */}
              <div>
                <label className="block text-sm font-medium mb-2">
                  🎯 Investment Goal
                </label>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  {INVESTMENT_GOALS.map((ig) => {
                    const Icon = ig.icon;
                    return (
                      <button
                        key={ig.value}
                        onClick={() => setInvestmentGoal(ig.value)}
                        className={cn(
                          "p-4 rounded-xl text-center transition-all",
                          investmentGoal === ig.value
                            ? "glass-card border-primary/50 bg-primary/10 shadow-[0_0_15px_rgba(114,8,134,0.1)]"
                            : "glass-card glass-card-hover"
                        )}
                      >
                        <Icon className="h-5 w-5 mx-auto mb-2 text-primary" />
                        <p className="font-medium text-sm">{ig.label}</p>
                        <p className="text-xs text-muted-foreground mt-1">{ig.description}</p>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Market Region */}
              <div>
                <label className="block text-sm font-medium mb-2">
                  🌍 Market Region
                </label>
                <div className="grid grid-cols-2 md:grid-cols-5 gap-2">
                  {MARKET_REGIONS.map((mr) => (
                    <button
                      key={mr.value}
                      onClick={() => setMarketRegion(mr.value)}
                      className={cn(
                        "p-3 rounded-xl text-center transition-all",
                        marketRegion === mr.value
                          ? "glass-card border-primary/50 bg-primary/10 shadow-[0_0_15px_rgba(114,8,134,0.1)]"
                          : "glass-card glass-card-hover"
                      )}
                    >
                      <p className="font-medium text-sm">{mr.label}</p>
                      <p className="text-xs text-muted-foreground">{mr.description}</p>
                    </button>
                  ))}
                </div>
              </div>

              {/* Submit Button */}
              <button
                onClick={() => fetchRecommendations()}
                disabled={recommendationsLoading}
                className="btn-accent w-full py-4 text-lg"
              >
                {recommendationsLoading ? (
                  <>
                    <CircleNotch className="h-5 w-5 mr-2 animate-spin" />
                    Finding Strategies...
                  </>
                ) : (
                  <>
                    <Sparkle className="h-5 w-5 mr-2" />
                    Find Matching Strategies
                  </>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Step 2: Strategy Selection */}
        {currentStep === 2 && (
          <div className="space-y-6">
            <div className="flex items-center justify-between">
              <h2 className="text-2xl font-bold flex items-center gap-2">
                <Target className="h-6 w-6 text-primary" />
                Recommended Strategies ({recommendations.length})
              </h2>
              <button
                onClick={() => setCurrentStep(1)}
                className="btn-outline"
              >
                <ArrowLeft className="h-4 w-4 mr-2" />
                Back
              </button>
            </div>

            <p className="text-muted-foreground">
              Select a strategy that matches your investment goals:
            </p>

            <div className="grid gap-4 stagger-in">
              {recommendations.map((strategy: StrategyRecommendation) => (
                <div
                  key={strategy.strategy_id}
                  onClick={() => {
                    setSelectedStrategy(strategy);
                    setCurrentStep(3);
                    setSelectedStocks([]);
                    setAllocations({});
                  }}
                  className={cn(
                    "glass-card glass-card-hover p-6 cursor-pointer transition-all",
                    selectedStrategy?.strategy_id === strategy.strategy_id && "ring-2 ring-primary"
                  )}
                >
                  <div className="flex items-start justify-between">
                    <div className="flex-1">
                      <div className="flex items-center gap-3 mb-2">
                        <h3 className="text-xl font-semibold">{strategy.name}</h3>
                        <span
                          className={cn(
                            "px-2 py-1 rounded-full text-xs font-medium",
                            (strategy.risk_level === "very_low" || strategy.risk_level === "low") && "glass-badge-green",
                            strategy.risk_level === "moderate" && "glass-badge-amber",
                            (strategy.risk_level === "high" || strategy.risk_level === "very_high") && "glass-badge-red"
                          )}
                        >
                          {(strategy.risk_level ?? "").replace("_", " ")}
                        </span>
                      </div>
                      <p className="text-muted-foreground mb-3">{strategy.description}</p>

                      {/* Match Reasons */}
                      <div className="flex flex-wrap gap-2 mb-3">
                        {(strategy.match_reasons ?? []).slice(0, 3).map((reason, i) => (
                          <span key={i} className="text-xs text-green-600 dark:text-green-400">
                            ✓ {reason}
                          </span>
                        ))}
                      </div>

                      {/* Aligned Stocks Info */}
                      {(strategy.aligned_stocks_count ?? 0) > 0 && (
                        <div className="flex items-center gap-2 text-sm text-muted-foreground">
                          <ChartBar className="h-4 w-4" />
                          <span>
                            <strong>{strategy.aligned_stocks_count}</strong> aligned stocks
                            {(strategy.top_aligned_tickers?.length ?? 0) > 0 && (
                              <> • Top: {strategy.top_aligned_tickers!.slice(0, 3).join(", ")}</>
                            )}
                          </span>
                        </div>
                      )}
                    </div>

                    <div className="text-right ml-6">
                      <div className="text-3xl font-bold text-primary mb-1">
                        {(strategy.suitability_score ?? 0).toFixed(0)}%
                      </div>
                      <p className="text-xs text-muted-foreground mb-3">Match Score</p>

                      <div className="space-y-1 text-sm">
                        <div className="flex justify-between gap-4">
                          <span className="text-muted-foreground">Expected Return:</span>
                          <span className="font-medium text-green-600">
                            {(strategy.dynamic_expected_return ?? (strategy.expected_return ?? 0) * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="flex justify-between gap-4">
                          <span className="text-muted-foreground">Volatility:</span>
                          <span className="font-medium">
                            {((strategy.expected_volatility ?? 0) * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="flex justify-between gap-4">
                          <span className="text-muted-foreground">Sharpe:</span>
                          <span className="font-medium">{(strategy.expected_sharpe ?? 0).toFixed(2)}</span>
                        </div>
                      </div>

                      <button className="btn-accent mt-4">
                        Select
                        <CaretRight className="h-4 w-4 ml-1" />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Step 3: Stock Selection */}
        {currentStep === 3 && selectedStrategy && (
          <div className="space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-2xl font-bold flex items-center gap-2">
                  <ChartBar className="h-6 w-6 text-primary" />
                  Aligned Stocks for {selectedStrategy.name}
                </h2>
                <p className="text-muted-foreground">
                  Select stocks to include in your portfolio
                </p>
              </div>
              <button onClick={() => setCurrentStep(2)} className="btn-outline">
                <ArrowLeft className="h-4 w-4 mr-2" />
                Back
              </button>
            </div>

            {stocksLoading ? (
              <div className="flex items-center justify-center py-12">
                <CircleNotch className="h-8 w-8 animate-spin text-primary" />
                <span className="ml-3">Loading aligned stocks...</span>
              </div>
            ) : alignedStocks.length > 0 ? (
              <>
                <div className="glass-card overflow-x-auto">
                  <table className="w-full min-w-[640px]">
                    <thead className="bg-white/5">
                      <tr>
                        <th className="p-4 text-left">
                          <div
                            className="w-6 h-6 rounded-md border-2 border-primary flex items-center justify-center cursor-pointer hover:bg-primary/10 transition-colors"
                            onClick={() => {
                              if (selectedStocks.length === alignedStocks.length) {
                                setSelectedStocks([]);
                              } else {
                                setSelectedStocks(alignedStocks.map((s: AlignedStock) => s.ticker));
                              }
                            }}
                          >
                            {selectedStocks.length === alignedStocks.length && (
                              <CheckCircle className="h-5 w-5 text-primary" />
                            )}
                          </div>
                        </th>
                        <th className="p-4 text-left">Ticker</th>
                        <th className="p-4 text-left">Company</th>
                        <th className="p-4 text-left">Sector</th>
                        <th className="p-4 text-right">Alignment</th>
                        <th className="p-4 text-center">Strength</th>
                      </tr>
                    </thead>
                    <tbody>
                      {alignedStocks.map((stock: AlignedStock) => (
                        <tr
                          key={stock.ticker}
                          onClick={() => {
                            if (selectedStocks.includes(stock.ticker)) {
                              setSelectedStocks(selectedStocks.filter((s) => s !== stock.ticker));
                            } else {
                              setSelectedStocks([...selectedStocks, stock.ticker]);
                            }
                          }}
                          className={cn(
                            "border-t border-border cursor-pointer transition-colors",
                            selectedStocks.includes(stock.ticker)
                              ? "bg-primary/10 hover:bg-primary/15"
                              : "glass-table-row"
                          )}
                        >
                          <td className="p-4">
                            <div
                              className={cn(
                                "w-6 h-6 rounded-md border-2 flex items-center justify-center transition-colors",
                                selectedStocks.includes(stock.ticker)
                                  ? "border-primary bg-primary"
                                  : "border-muted-foreground/30 hover:border-primary"
                              )}
                            >
                              {selectedStocks.includes(stock.ticker) && (
                                <CheckCircle className="h-5 w-5 text-white" />
                              )}
                            </div>
                          </td>
                          <td className="p-4 font-bold">{stock.ticker}</td>
                          <td className="p-4">{stock.company_name}</td>
                          <td className="p-4 text-muted-foreground">{stock.sector}</td>
                          <td className="p-4 text-right font-semibold text-primary">
                            {(stock.alignment_score ?? 0).toFixed(0)}%
                          </td>
                          <td className="p-4 text-center">
                            <span
                              className={cn(
                                "px-2 py-1 rounded-full text-xs font-medium",
                                stock.alignment_strength === "strong" && "glass-badge-green",
                                stock.alignment_strength === "moderate" && "glass-badge-amber",
                                stock.alignment_strength === "loose" && "glass-badge-purple"
                              )}
                            >
                              {stock.alignment_strength}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="flex items-center justify-between">
                  <p className="text-muted-foreground">
                    {selectedStocks.length} of {alignedStocks.length} stocks selected
                  </p>
                  <button
                    onClick={() => {
                      if (selectedStocks.length === 0) {
                        toast.error("Please select at least one stock");
                        return;
                      }
                      // Initialize equal allocation
                      const equalWeight = Math.floor(100 / selectedStocks.length);
                      const newAllocations: Record<string, number> = {};
                      selectedStocks.forEach((ticker, i) => {
                        newAllocations[ticker] = i === 0
                          ? 100 - (equalWeight * (selectedStocks.length - 1))
                          : equalWeight;
                      });
                      setAllocations(newAllocations);
                      setCurrentStep(4);
                    }}
                    disabled={selectedStocks.length === 0}
                    className="btn-accent"
                  >
                    Continue to Allocation
                    <ArrowRight className="h-4 w-4 ml-2" />
                  </button>
                </div>
              </>
            ) : (
              <div className="glass-card p-12 text-center">
                <Warning className="h-12 w-12 mx-auto text-muted-foreground mb-4" />
                <h3 className="font-medium mb-2">No Aligned Stocks Found</h3>
                <p className="text-muted-foreground mb-4">
                  Stock alignment analysis is updated weekly. Check back soon.
                </p>
                <button onClick={() => setCurrentStep(2)} className="btn-outline">
                  Choose Another Strategy
                </button>
              </div>
            )}
          </div>
        )}

        {/* Step 4: Allocation */}
        {currentStep === 4 && (
          <div className="space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-2xl font-bold flex items-center gap-2">
                  <ChartPie className="h-6 w-6 text-primary" />
                  Allocate Your Investment
                </h2>
                <p className="text-muted-foreground">
                  Distribute {formatCurrency(principal)} across selected stocks
                </p>
              </div>
              <button onClick={() => setCurrentStep(3)} className="btn-outline">
                <ArrowLeft className="h-4 w-4 mr-2" />
                Back
              </button>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* Allocation Cards */}
              <div className="lg:col-span-2 space-y-4">
                <p className="text-xs text-muted-foreground flex items-center gap-1 mb-2">
                  <CaretDown className="h-3 w-3" />
                  Click on any asset to view detailed analysis
                </p>
                {selectedStocks.map((ticker) => {
                  const stock = alignedStocks.find((s: AlignedStock) => s.ticker === ticker);
                  const allocation = allocations[ticker] || 0;
                  const dollarAmount = (allocation / 100) * principal;

                  return (
                    <AllocationCard
                      key={ticker}
                      ticker={ticker}
                      companyName={stock?.company_name}
                      allocation={allocation}
                      dollarAmount={dollarAmount}
                      allocations={allocations}
                      onAllocationChange={(t, v) => setAllocations({ ...allocations, [t]: v })}
                    />
                  );
                })}

                {/* Cash Allocation */}
                <div className="glass-card p-4 bg-muted/30">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="font-bold">Cash Reserve</span>
                      <span className="text-muted-foreground ml-2 text-sm">
                        Unallocated funds
                      </span>
                    </div>
                    <div className="text-right">
                      <span className="font-semibold">{remainingAllocation}%</span>
                      <span className="text-muted-foreground ml-2">
                        ({formatCurrency((remainingAllocation / 100) * principal)})
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Summary Panel */}
              <div className="glass-card p-6 h-fit">
                <h3 className="font-semibold mb-4">Portfolio Summary</h3>

                <div className="space-y-3 mb-6">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Strategy</span>
                    <span className="font-medium">{selectedStrategy?.name}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Total Investment</span>
                    <span className="font-medium">{formatCurrency(principal)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Positions</span>
                    <span className="font-medium">{selectedStocks.length}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Allocated</span>
                    <span className="font-medium text-primary">{totalAllocation}%</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Cash</span>
                    <span className="font-medium">{remainingAllocation}%</span>
                  </div>
                </div>

                <div className="border-t pt-4 space-y-2">
                  <button
                    onClick={() => createPortfolioMutation.mutate()}
                    disabled={createPortfolioMutation.isPending || totalAllocation === 0}
                    className="btn-accent w-full"
                  >
                    {createPortfolioMutation.isPending ? (
                      <>
                        <CircleNotch className="h-4 w-4 mr-2 animate-spin" />
                        Creating Portfolio...
                      </>
                    ) : (
                      <>
                        <Briefcase className="h-4 w-4 mr-2" />
                        Create Portfolio
                      </>
                    )}
                  </button>
                  <button
                    onClick={() => {
                      // Build URL with allocation data for the trading page
                      const params = new URLSearchParams();
                      params.set("strategy", selectedStrategy?.name || "");
                      params.set("principal", principal.toString());
                      const positions = selectedStocks
                        .filter((t) => (allocations[t] ?? 0) > 0)
                        .map((t) => `${t}:${allocations[t]}`)
                        .join(",");
                      params.set("positions", positions);
                      router.push(`/trading?${params.toString()}`);
                    }}
                    disabled={totalAllocation === 0}
                    className="btn-outline w-full"
                  >
                    <Lightning className="h-4 w-4 mr-2 inline" />
                    Execute Trades
                  </button>
                </div>

                {/* Disclaimer */}
                <div className="mt-4 p-3 bg-muted/50 rounded-lg">
                  <div className="flex items-start gap-2 text-xs text-muted-foreground">
                    <Info className="h-4 w-4 shrink-0 mt-0.5" />
                    <p>
                      Past performance does not guarantee future results.
                      Consider consulting a financial advisor before investing.
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* Risk Agent Assessment */}
            <RiskPreviewPanel
              allocations={allocations}
              capital={principal}
              strategyName={selectedStrategy?.name}
              className="mt-6"
            />

            {/* Backtest Widget */}
            {selectedStrategy && (
              <BacktestWidget
                strategyId={selectedStrategy.slug}
                strategyName={selectedStrategy.name}
                className="mt-6"
              />
            )}
          </div>
        )}
      </div>
    </AuthenticatedLayout>
  );
}
