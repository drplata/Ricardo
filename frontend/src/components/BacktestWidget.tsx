"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import { useMutation } from "@tanstack/react-query";

interface ApiError {
  response?: {
    status?: number;
    data?: { detail?: string | { message?: string } };
  };
  message?: string;
}
import { strategyApi, useAuthStore } from "@/lib/api";
import { formatCurrency, formatPercent, cn } from "@/lib/utils";
import type { BacktestResponse, BacktestPosition, BacktestTrade } from "@/types/api";
import {
  ChartBar,
  TrendUp,
  TrendDown,
  CurrencyDollar,
  Warning,
  ArrowsClockwise,
  Pulse,
  CaretDown,
  CaretUp,
  SignIn,
  DownloadSimple,
  Info,
  Table,
} from "@phosphor-icons/react";

// ─── Constants ───────────────────────────────────────────────────────────────

interface BacktestWidgetProps {
  strategyId: string;
  strategyName: string;
  className?: string;
}

const DATE_PRESETS = [
  { label: "1Y", years: 1 },
  { label: "3Y", years: 3 },
  { label: "5Y", years: 5 },
  { label: "10Y", years: 10 },
];

const BENCHMARKS = [
  { value: "SPY", label: "S&P 500 (SPY)" },
  { value: "QQQ", label: "NASDAQ 100 (QQQ)" },
  { value: "IWM", label: "Russell 2000 (IWM)" },
  { value: "DIA", label: "Dow Jones (DIA)" },
  { value: "VTI", label: "Total Market (VTI)" },
];

const MODES = [
  { value: "buy_and_hold", label: "Buy & Hold" },
  { value: "momentum", label: "Momentum" },
  { value: "sma_crossover", label: "SMA Cross" },
  { value: "rsi", label: "RSI" },
];

/** Metric tooltip descriptions */
const METRIC_TIPS: Record<string, string> = {
  sharpe: "Risk-adjusted return per unit of total volatility. >1 is good, >2 is excellent.",
  sortino: "Like Sharpe but only penalises downside volatility. Higher is better.",
  calmar: "Annualised return ÷ max drawdown. Higher means better return per drawdown risk.",
  volatility: "Annualised standard deviation of returns. Lower is less risky.",
  downside_vol: "Volatility of negative returns only. Used in Sortino ratio.",
  max_dd: "Largest peak-to-trough decline. Smaller is better.",
  avg_dd: "Average of all drawdown periods. Shows typical loss experience.",
  recovery: "Trading days to recover from the worst drawdown.",
  var95: "Value at Risk: worst expected daily loss at 95% confidence.",
  cvar95: "Conditional VaR: average loss beyond the VaR threshold (tail risk).",
  pvar95: "Parametric VaR assuming normal distribution at 95% confidence.",
  pvar99: "Parametric VaR at 99% confidence — captures extreme tail events.",
  alpha: "Excess return over the benchmark after adjusting for beta.",
  beta: "Sensitivity to benchmark moves. 1.0 = moves with market.",
  r_squared: "How much of the strategy variance is explained by the benchmark (0-1).",
  treynor: "Excess return per unit of systematic (beta) risk.",
  info_ratio: "Alpha per unit of tracking error. Measures consistency of outperformance.",
  profit_factor: "Gross profits ÷ gross losses. >1 is profitable, >2 is strong.",
  win_rate: "Percentage of trades that were profitable.",
  avg_hold: "Average number of days positions were held.",
};

// ─── Main Component ──────────────────────────────────────────────────────────

export default function BacktestWidget({
  strategyId,
  strategyName,
  className,
}: BacktestWidgetProps) {
  const [isExpanded, setIsExpanded] = useState(false);
  const [initialCapital, setInitialCapital] = useState(10000);
  const [selectedYears, setSelectedYears] = useState(5);
  const [benchmark, setBenchmark] = useState("SPY");
  const [weighting, setWeighting] = useState<"equal" | "score">("equal");
  const [mode, setMode] = useState("buy_and_hold");
  const [authExpired, setAuthExpired] = useState(false);
  const [showRiskMetrics, setShowRiskMetrics] = useState(false);
  const [showTrades, setShowTrades] = useState(false);
  const [csvLoading, setCsvLoading] = useState(false);
  const [pendingRerun, setPendingRerun] = useState(false);
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);

  // Calculate dates
  const endDate = new Date().toISOString().split("T")[0]!;
  const startDate = new Date(
    new Date().setFullYear(new Date().getFullYear() - selectedYears),
  )
    .toISOString()
    .split("T")[0]!;

  // Backtest mutation
  const backtestMutation = useMutation({
    mutationFn: () =>
      strategyApi.backtest(
        {
          strategy_id: strategyId,
          start_date: startDate,
          end_date: endDate,
          initial_capital: initialCapital,
          benchmark: benchmark,
          mode: mode,
          weighting: weighting,
        },
        { skipAuthRedirect: true },
      ),
    onError: (error: ApiError) => {
      const status = error?.response?.status;
      if (status === 401 || status === 403) {
        setAuthExpired(true);
      }
    },
    onSuccess: () => {
      setPendingRerun(false);
    },
  });

  const runBacktest = useCallback(() => {
    setAuthExpired(false);
    setPendingRerun(false);
    backtestMutation.mutate();
  }, [backtestMutation]);

  const result = backtestMutation.data as BacktestResponse | undefined;
  const isBuyHold = result?.mode === "buy_and_hold";

  // Auto-rerun with credit confirmation when config changes
  const hasResult = useRef(false);
  useEffect(() => {
    if (result) hasResult.current = true;
  }, [result]);

  useEffect(() => {
    if (hasResult.current && !backtestMutation.isPending) {
      // Show confirmation instead of auto-running
      setPendingRerun(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [benchmark, selectedYears, initialCapital, weighting, mode]);

  // CSV export handler
  const handleCsvExport = useCallback(async () => {
    setCsvLoading(true);
    try {
      const blob = await strategyApi.exportCsv({
        strategy_id: strategyId,
        start_date: startDate,
        end_date: endDate,
        initial_capital: initialCapital,
        benchmark: benchmark,
        mode: mode,
        weighting: weighting,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `backtest_${strategyId}_${mode}_${startDate}_${endDate}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      // Silently fail — not critical
    } finally {
      setCsvLoading(false);
    }
  }, [strategyId, startDate, endDate, initialCapital, benchmark, mode, weighting]);

  return (
    <div
      className={cn(
        "bg-card border border-border rounded-xl overflow-hidden",
        className,
      )}
    >
      {/* Header — Always visible */}
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="w-full p-4 flex items-center justify-between hover:bg-muted/50 transition-colors"
      >
        <div className="flex items-center gap-3">
          <div className="p-2 bg-purple-100 dark:bg-purple-900/30 rounded-lg">
            <ChartBar className="w-5 h-5 text-purple-600 dark:text-purple-400" />
          </div>
          <div className="text-left">
            <h3 className="font-semibold">Strategy Backtest</h3>
            <p className="text-sm text-muted-foreground">
              Test historical performance
            </p>
          </div>
        </div>
        {isExpanded ? (
          <CaretUp className="w-5 h-5 text-muted-foreground" />
        ) : (
          <CaretDown className="w-5 h-5 text-muted-foreground" />
        )}
      </button>

      {/* Expanded Content */}
      {isExpanded && (
        <div className="border-t border-border p-4 space-y-4">
          {/* Configuration Row 1 — Capital, Period, Benchmark */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-sm font-medium text-muted-foreground mb-1">
                Initial Capital
              </label>
              <div className="relative">
                <CurrencyDollar className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
                <input
                  type="number"
                  value={initialCapital}
                  onChange={(e) => setInitialCapital(Number(e.target.value))}
                  min={1000}
                  max={10000000}
                  className="w-full pl-9 pr-4 py-2 border border-border rounded-lg focus-visible:ring-2 focus-visible:ring-primary focus-visible:border-primary bg-background"
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-muted-foreground mb-1">
                Time Period
              </label>
              <div className="flex gap-1">
                {DATE_PRESETS.map((preset) => (
                  <button
                    key={preset.years}
                    onClick={() => setSelectedYears(preset.years)}
                    className={cn(
                      "flex-1 py-2 px-2 text-sm rounded-lg transition-colors",
                      selectedYears === preset.years
                        ? "bg-primary text-primary-foreground"
                        : "bg-muted hover:bg-muted/80",
                    )}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-muted-foreground mb-1">
                Benchmark
              </label>
              <select
                value={benchmark}
                onChange={(e) => setBenchmark(e.target.value)}
                className="w-full px-3 py-2 border border-border rounded-lg focus-visible:ring-2 focus-visible:ring-primary focus-visible:border-primary bg-background"
              >
                {BENCHMARKS.map((b) => (
                  <option key={b.value} value={b.value}>
                    {b.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Configuration Row 2 — Mode + Weighting */}
          <div className="flex flex-wrap items-center gap-4">
            {/* Mode selector */}
            <div className="flex items-center gap-2">
              <span className="text-sm text-muted-foreground">Mode:</span>
              <div className="inline-flex rounded-lg border border-border overflow-hidden">
                {MODES.map((m, idx) => (
                  <button
                    key={m.value}
                    onClick={() => setMode(m.value)}
                    className={cn(
                      "px-3 py-1.5 text-sm transition-colors",
                      idx > 0 && "border-l border-border",
                      mode === m.value
                        ? "bg-primary text-primary-foreground"
                        : "bg-muted/50 hover:bg-muted",
                    )}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Weighting toggle (only for buy_and_hold) */}
            {mode === "buy_and_hold" && (
              <div className="flex items-center gap-2">
                <span className="text-sm text-muted-foreground">
                  Allocation:
                </span>
                <div className="inline-flex rounded-lg border border-border overflow-hidden">
                  <button
                    onClick={() => setWeighting("equal")}
                    className={cn(
                      "px-3 py-1.5 text-sm transition-colors",
                      weighting === "equal"
                        ? "bg-primary text-primary-foreground"
                        : "bg-muted/50 hover:bg-muted",
                    )}
                  >
                    Equal Weight
                  </button>
                  <button
                    onClick={() => setWeighting("score")}
                    className={cn(
                      "px-3 py-1.5 text-sm transition-colors border-l border-border",
                      weighting === "score"
                        ? "bg-primary text-primary-foreground"
                        : "bg-muted/50 hover:bg-muted",
                    )}
                  >
                    Score Weighted
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Pending rerun confirmation */}
          {pendingRerun && !backtestMutation.isPending && (
            <div
              className="flex items-center justify-between p-3 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg"
              data-testid="rerun-confirmation"
            >
              <p className="text-sm text-amber-700 dark:text-amber-400">
                Configuration changed — re-run backtest? (uses credits)
              </p>
              <div className="flex gap-2">
                <button
                  onClick={() => setPendingRerun(false)}
                  className="px-3 py-1 text-sm rounded-lg bg-muted hover:bg-muted/80"
                >
                  Dismiss
                </button>
                <button
                  onClick={runBacktest}
                  className="px-3 py-1 text-sm rounded-lg bg-primary text-primary-foreground hover:bg-primary/90"
                >
                  Re-run
                </button>
              </div>
            </div>
          )}

          {/* Run Button */}
          <button
            onClick={runBacktest}
            disabled={backtestMutation.isPending}
            className="w-full py-3 bg-primary text-primary-foreground rounded-lg font-medium hover:bg-primary/90 disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {backtestMutation.isPending ? (
              <>
                <ArrowsClockwise className="w-4 h-4 animate-spin" />
                Running Backtest...
              </>
            ) : (
              <>
                <ChartBar className="w-4 h-4" />
                Run Backtest
              </>
            )}
          </button>

          {/* Error */}
          {backtestMutation.isError && !authExpired && (
            <div className="p-4 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg">
              <div className="flex items-center gap-2 text-red-600 dark:text-red-400">
                <Warning className="w-4 h-4" />
                <span className="font-medium">Backtest Failed</span>
              </div>
              <p className="text-sm text-red-600/80 dark:text-red-400/80 mt-1">
                {(() => {
                  const detail = (backtestMutation.error as ApiError)?.response
                    ?.data?.detail;
                  if (typeof detail === "string") return detail;
                  if (detail && typeof detail === "object" && "message" in detail)
                    return detail.message;
                  return "Unable to run backtest. Please try again.";
                })()}
              </p>
            </div>
          )}

          {/* Auth expired */}
          {authExpired && (
            <div className="p-4 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg">
              <div className="flex items-center gap-2 text-amber-700 dark:text-amber-400">
                <SignIn className="w-4 h-4" />
                <span className="font-medium">Session Expired</span>
              </div>
              <p className="text-sm text-amber-600/80 dark:text-amber-400/80 mt-1">
                Your session has expired. Please log in again to run
                backtests.
              </p>
              <a
                href="/login/"
                className="inline-flex items-center gap-2 mt-2 px-4 py-2 text-sm font-medium bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors"
              >
                <SignIn className="w-4 h-4" />
                Log In
              </a>
            </div>
          )}

          {/* ═══ Results ═══ */}
          {result && (
            <div className="space-y-4 pt-4 border-t border-border">
              {/* Results Header — mode badge + CSV button */}
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium px-2 py-0.5 rounded bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-300">
                    {MODES.find((m) => m.value === result.mode)?.label ??
                      result.mode}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {result.period.days} days •{" "}
                    {result.weighting === "score"
                      ? "Score Weighted"
                      : "Equal Weight"}
                  </span>
                </div>
                <button
                  onClick={handleCsvExport}
                  disabled={csvLoading}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm border border-border rounded-lg hover:bg-muted/50 disabled:opacity-50 transition-colors"
                  title="Download results as CSV"
                >
                  {csvLoading ? (
                    <ArrowsClockwise className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <DownloadSimple className="w-3.5 h-3.5" />
                  )}
                  CSV
                </button>
              </div>

              {/* ── Core Metrics ── */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <MetricCard
                  label="Final Value"
                  value={formatCurrency(result.results.final_value)}
                  icon={CurrencyDollar}
                  color="blue"
                />
                <MetricCard
                  label="Total Return"
                  value={formatPercent(result.results.total_return_percent)}
                  icon={
                    result.results.total_return_percent >= 0
                      ? TrendUp
                      : TrendDown
                  }
                  color={
                    result.results.total_return_percent >= 0
                      ? "green"
                      : "red"
                  }
                />
                <MetricCard
                  label="Sharpe Ratio"
                  value={result.results.sharpe_ratio?.toFixed(2) ?? "N/A"}
                  icon={Pulse}
                  color="purple"
                  tooltip={METRIC_TIPS.sharpe}
                />
                <MetricCard
                  label="Max Drawdown"
                  value={formatPercent(
                    Math.abs(result.results.max_drawdown ?? 0),
                  )}
                  icon={TrendDown}
                  color="red"
                  tooltip={METRIC_TIPS.max_dd}
                />
              </div>

              {/* ── Detailed Metrics Row ── */}
              <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
                <SmallMetric
                  label="CAGR"
                  value={formatPercent(result.results.annualized_return ?? 0)}
                />
                <SmallMetric
                  label="Volatility"
                  value={formatPercent(result.results.volatility ?? 0)}
                  tooltip={METRIC_TIPS.volatility}
                />
                <SmallMetric
                  label="Sortino"
                  value={result.results.sortino_ratio?.toFixed(2) ?? "N/A"}
                  tooltip={METRIC_TIPS.sortino}
                />
                <SmallMetric
                  label="Calmar"
                  value={result.results.calmar_ratio?.toFixed(2) ?? "N/A"}
                  tooltip={METRIC_TIPS.calmar}
                />
                <SmallMetric
                  label="Alpha"
                  value={formatPercent(
                    result.benchmark_comparison.alpha ?? 0,
                  )}
                  tooltip={METRIC_TIPS.alpha}
                />
                <SmallMetric
                  label="Beta"
                  value={
                    result.benchmark_comparison.beta?.toFixed(2) ?? "N/A"
                  }
                  tooltip={METRIC_TIPS.beta}
                />
              </div>

              {/* ── Mode-specific metrics ── */}
              {isBuyHold ? (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  <SmallMetric
                    label="Positions"
                    value={result.positions?.length?.toString() ?? "0"}
                  />
                  <SmallMetric
                    label="Idle Cash"
                    value={formatCurrency(result.idle_cash ?? 0)}
                  />
                  <SmallMetric
                    label="Profit Factor"
                    value={
                      result.results.profit_factor?.toFixed(2) ?? "N/A"
                    }
                    tooltip={METRIC_TIPS.profit_factor}
                  />
                  <SmallMetric
                    label="Avg Hold"
                    value={
                      result.results.avg_holding_period
                        ? `${Math.round(result.results.avg_holding_period)}d`
                        : "N/A"
                    }
                    tooltip={METRIC_TIPS.avg_hold}
                  />
                </div>
              ) : (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  <SmallMetric
                    label="Win Rate"
                    value={formatPercent(result.results.win_rate ?? 0)}
                    tooltip={METRIC_TIPS.win_rate}
                  />
                  <SmallMetric
                    label="Trades"
                    value={result.results.trade_count?.toString() ?? "0"}
                  />
                  <SmallMetric
                    label="Profit Factor"
                    value={
                      result.results.profit_factor?.toFixed(2) ?? "N/A"
                    }
                    tooltip={METRIC_TIPS.profit_factor}
                  />
                  <SmallMetric
                    label="Avg Hold"
                    value={
                      result.results.avg_holding_period
                        ? `${Math.round(result.results.avg_holding_period)}d`
                        : "N/A"
                    }
                    tooltip={METRIC_TIPS.avg_hold}
                  />
                </div>
              )}

              {/* ── Expandable Risk Metrics ── */}
              <button
                onClick={() => setShowRiskMetrics(!showRiskMetrics)}
                className="w-full flex items-center justify-between p-3 bg-muted/30 rounded-lg hover:bg-muted/50 transition-colors"
              >
                <span className="text-sm font-medium">
                  Risk & Benchmark Metrics
                </span>
                {showRiskMetrics ? (
                  <CaretUp className="w-4 h-4 text-muted-foreground" />
                ) : (
                  <CaretDown className="w-4 h-4 text-muted-foreground" />
                )}
              </button>

              {showRiskMetrics && (
                <div className="space-y-3 pl-1">
                  {/* Risk metrics */}
                  <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                    Risk
                  </p>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    <SmallMetric
                      label="VaR (95%)"
                      value={formatPercent(result.results.var_95 ?? 0)}
                      tooltip={METRIC_TIPS.var95}
                    />
                    <SmallMetric
                      label="CVaR (95%)"
                      value={formatPercent(result.results.cvar_95 ?? 0)}
                      tooltip={METRIC_TIPS.cvar95}
                    />
                    <SmallMetric
                      label="Param VaR 95"
                      value={formatPercent(
                        result.results.parametric_var_95 ?? 0,
                      )}
                      tooltip={METRIC_TIPS.pvar95}
                    />
                    <SmallMetric
                      label="Param VaR 99"
                      value={formatPercent(
                        result.results.parametric_var_99 ?? 0,
                      )}
                      tooltip={METRIC_TIPS.pvar99}
                    />
                  </div>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    <SmallMetric
                      label="Downside Vol"
                      value={formatPercent(
                        result.results.downside_volatility ?? 0,
                      )}
                      tooltip={METRIC_TIPS.downside_vol}
                    />
                    <SmallMetric
                      label="Avg Drawdown"
                      value={formatPercent(
                        Math.abs(result.results.avg_drawdown ?? 0),
                      )}
                      tooltip={METRIC_TIPS.avg_dd}
                    />
                    <SmallMetric
                      label="Recovery"
                      value={
                        result.results.recovery_time_days != null
                          ? `${result.results.recovery_time_days}d`
                          : "N/A"
                      }
                      tooltip={METRIC_TIPS.recovery}
                    />
                  </div>

                  {/* Benchmark metrics */}
                  <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mt-2">
                    Benchmark
                  </p>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    <SmallMetric
                      label="R²"
                      value={
                        result.benchmark_comparison.r_squared?.toFixed(3) ??
                        "N/A"
                      }
                      tooltip={METRIC_TIPS.r_squared}
                    />
                    <SmallMetric
                      label="Treynor"
                      value={
                        result.benchmark_comparison.treynor_ratio?.toFixed(
                          3,
                        ) ?? "N/A"
                      }
                      tooltip={METRIC_TIPS.treynor}
                    />
                    <SmallMetric
                      label="Info Ratio"
                      value={
                        result.benchmark_comparison.information_ratio?.toFixed(
                          3,
                        ) ?? "N/A"
                      }
                      tooltip={METRIC_TIPS.info_ratio}
                    />
                  </div>
                </div>
              )}

              {/* ── Positions Table (buy-and-hold) ── */}
              {isBuyHold &&
                result.positions &&
                result.positions.length > 0 && (
                  <PositionsTable
                    positions={result.positions}
                    idleCash={result.idle_cash ?? 0}
                  />
                )}

              {/* ── Trades Table (trading modes) ── */}
              {!isBuyHold &&
                result.trades &&
                result.trades.length > 0 && (
                  <div>
                    <button
                      onClick={() => setShowTrades(!showTrades)}
                      className="w-full flex items-center justify-between p-3 bg-muted/30 rounded-lg hover:bg-muted/50 transition-colors"
                    >
                      <span className="text-sm font-medium flex items-center gap-2">
                        <Table className="w-4 h-4" />
                        Trade Log ({result.trades.length} trades)
                      </span>
                      {showTrades ? (
                        <CaretUp className="w-4 h-4 text-muted-foreground" />
                      ) : (
                        <CaretDown className="w-4 h-4 text-muted-foreground" />
                      )}
                    </button>
                    {showTrades && (
                      <TradesTable trades={result.trades} />
                    )}
                  </div>
                )}

              {/* ── Benchmark Comparison ── */}
              <div className="bg-muted/50 rounded-lg p-4">
                <h4 className="font-medium">
                  vs{" "}
                  {result.benchmark_comparison.benchmark || benchmark}{" "}
                  Benchmark
                </h4>
                <div className="flex items-center gap-8">
                  <div>
                    <p className="text-sm text-muted-foreground">
                      Strategy Return
                    </p>
                    <p
                      className={cn(
                        "text-lg font-bold",
                        result.results.total_return_percent >= 0
                          ? "text-green-600"
                          : "text-red-600",
                      )}
                    >
                      {formatPercent(result.results.total_return_percent)}
                    </p>
                  </div>
                  <div className="text-2xl text-muted-foreground">vs</div>
                  <div>
                    <p className="text-sm text-muted-foreground">
                      Benchmark Return
                    </p>
                    <p
                      className={cn(
                        "text-lg font-bold",
                        (result.benchmark_comparison.benchmark_return ??
                          0) >= 0
                          ? "text-green-600"
                          : "text-red-600",
                      )}
                    >
                      {formatPercent(
                        result.benchmark_comparison.benchmark_return ?? 0,
                      )}
                    </p>
                  </div>
                  <div className="flex-1" />
                  <div
                    className={cn(
                      "px-4 py-2 rounded-lg font-medium",
                      result.results.total_return_percent >
                        (result.benchmark_comparison.benchmark_return ?? 0)
                        ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                        : "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
                    )}
                  >
                    {result.results.total_return_percent >
                    (result.benchmark_comparison.benchmark_return ?? 0)
                      ? "Outperformed"
                      : "Underperformed"}
                  </div>
                </div>
              </div>

              {/* ── Equity Curve ── */}
              {result.equity_curve && result.equity_curve.length > 0 && (
                <div className="bg-muted/30 rounded-lg p-4">
                  <div className="flex items-center justify-between mb-3">
                    <h4 className="font-medium">Equity Curve</h4>
                    <div className="flex items-center gap-4 text-xs">
                      <span className="flex items-center gap-1.5">
                        <span className="inline-block w-4 h-0.5 bg-blue-500 rounded" />
                        Strategy
                      </span>
                      {result.benchmark_curve &&
                        result.benchmark_curve.length > 0 && (
                          <span className="flex items-center gap-1.5">
                            <span className="inline-block w-4 h-0.5 bg-gray-400 rounded" />
                            {result.benchmark_comparison.benchmark ||
                              benchmark}
                          </span>
                        )}
                    </div>
                  </div>
                  <EquityCurveChart
                    strategyCurve={result.equity_curve}
                    benchmarkCurve={result.benchmark_curve}
                    initialCapital={initialCapital}
                  />
                  <div className="flex justify-between mt-2 text-xs text-muted-foreground">
                    <span>{result.period.start}</span>
                    <span>{result.period.end}</span>
                  </div>
                </div>
              )}

              {/* Credit usage */}
              {(result.credits_used > 0 ||
                result.credits_remaining != null) && (
                <p className="text-xs text-muted-foreground text-right">
                  Credits used: {result.credits_used} • Remaining:{" "}
                  {result.credits_remaining}
                </p>
              )}

              {/* Disclaimer */}
              <p className="text-xs text-muted-foreground flex items-start gap-1">
                <Warning className="w-3 h-3 mt-0.5 flex-shrink-0" />
                {result.disclaimer}
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ─── Positions Table (Buy-and-Hold) ──────────────────────────────────────────

function PositionsTable({
  positions,
  idleCash,
}: {
  positions: BacktestPosition[];
  idleCash: number;
}) {
  return (
    <div className="bg-muted/30 rounded-lg overflow-hidden">
      <div className="p-3 border-b border-border">
        <h4 className="font-medium text-sm">Portfolio Holdings</h4>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border text-muted-foreground">
              <th className="text-left p-2 pl-3 font-medium">Ticker</th>
              <th className="text-right p-2 font-medium">Shares</th>
              <th className="text-right p-2 font-medium">Weight</th>
              <th className="text-right p-2 font-medium">Entry</th>
              <th className="text-right p-2 font-medium">Current</th>
              <th className="text-right p-2 font-medium">Value</th>
              <th className="text-right p-2 pr-3 font-medium">Gain</th>
            </tr>
          </thead>
          <tbody>
            {positions.map((pos) => (
              <tr
                key={pos.ticker}
                className="border-b border-border/50 hover:bg-muted/50"
              >
                <td className="p-2 pl-3 font-semibold">{pos.ticker}</td>
                <td className="text-right p-2">{pos.shares}</td>
                <td className="text-right p-2">
                  {(pos.weight ?? 0).toFixed(1)}%
                </td>
                <td className="text-right p-2">
                  ${(pos.entry_price ?? 0).toFixed(2)}
                </td>
                <td className="text-right p-2">
                  ${(pos.current_price ?? 0).toFixed(2)}
                </td>
                <td className="text-right p-2">
                  {formatCurrency(pos.current_value ?? 0)}
                </td>
                <td
                  className={cn(
                    "text-right p-2 pr-3 font-medium",
                    (pos.gain_pct ?? 0) >= 0
                      ? "text-green-600 dark:text-green-400"
                      : "text-red-600 dark:text-red-400",
                  )}
                >
                  {(pos.gain_pct ?? 0) >= 0 ? "+" : ""}
                  {(pos.gain_pct ?? 0).toFixed(1)}%
                </td>
              </tr>
            ))}
            {idleCash > 0.01 && (
              <tr className="bg-muted/30">
                <td
                  className="p-2 pl-3 text-muted-foreground italic"
                  colSpan={5}
                >
                  Idle Cash (not invested)
                </td>
                <td className="text-right p-2 font-medium">
                  {formatCurrency(idleCash)}
                </td>
                <td className="p-2 pr-3" />
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ─── Trades Table (Trading Modes) ────────────────────────────────────────────

function TradesTable({ trades }: { trades: BacktestTrade[] }) {
  const [sortField, setSortField] = useState<"entry_date" | "pnl">(
    "entry_date",
  );
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const sorted = [...trades].sort((a, b) => {
    const mul = sortDir === "asc" ? 1 : -1;
    if (sortField === "pnl") return (a.pnl - b.pnl) * mul;
    return a.entry_date.localeCompare(b.entry_date) * mul;
  });

  const toggleSort = (field: "entry_date" | "pnl") => {
    if (sortField === field) setSortDir(sortDir === "asc" ? "desc" : "asc");
    else {
      setSortField(field);
      setSortDir("desc");
    }
  };

  return (
    <div className="bg-muted/30 rounded-lg overflow-hidden mt-1">
      <div className="overflow-x-auto max-h-80">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-muted/70 backdrop-blur-sm">
            <tr className="border-b border-border text-muted-foreground">
              <th className="text-left p-2 pl-3 font-medium">Ticker</th>
              <th className="text-left p-2 font-medium">Side</th>
              <th
                className="text-left p-2 font-medium cursor-pointer select-none"
                onClick={() => toggleSort("entry_date")}
              >
                Entry{" "}
                {sortField === "entry_date" &&
                  (sortDir === "asc" ? "↑" : "↓")}
              </th>
              <th className="text-left p-2 font-medium">Exit</th>
              <th className="text-right p-2 font-medium">Entry $</th>
              <th className="text-right p-2 font-medium">Exit $</th>
              <th className="text-right p-2 font-medium">Shares</th>
              <th
                className="text-right p-2 pr-3 font-medium cursor-pointer select-none"
                onClick={() => toggleSort("pnl")}
              >
                P/L{" "}
                {sortField === "pnl" && (sortDir === "asc" ? "↑" : "↓")}
              </th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((trade, idx) => (
              <tr
                key={`${trade.ticker}-${trade.entry_date}-${idx}`}
                className="border-b border-border/50 hover:bg-muted/50"
              >
                <td className="p-2 pl-3 font-semibold">{trade.ticker}</td>
                <td className="p-2">
                  <span
                    className={cn(
                      "px-1.5 py-0.5 rounded text-xs font-medium",
                      trade.side === "buy"
                        ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                        : "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
                    )}
                  >
                    {trade.side?.toUpperCase()}
                  </span>
                </td>
                <td className="p-2 text-xs">{trade.entry_date}</td>
                <td className="p-2 text-xs">{trade.exit_date}</td>
                <td className="text-right p-2">
                  ${trade.entry_price?.toFixed(2)}
                </td>
                <td className="text-right p-2">
                  ${trade.exit_price?.toFixed(2)}
                </td>
                <td className="text-right p-2">{trade.shares}</td>
                <td
                  className={cn(
                    "text-right p-2 pr-3 font-medium",
                    trade.pnl >= 0
                      ? "text-green-600 dark:text-green-400"
                      : "text-red-600 dark:text-red-400",
                  )}
                >
                  {trade.pnl >= 0 ? "+" : ""}
                  {formatPercent(trade.pnl_percent ?? 0)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ─── SVG Equity-Curve Chart ──────────────────────────────────────────────────

function EquityCurveChart({
  strategyCurve,
  benchmarkCurve,
  initialCapital,
}: {
  strategyCurve: Array<{ date: string; value: number }>;
  benchmarkCurve?: Array<{ date: string; value: number }>;
  initialCapital: number;
}) {
  const WIDTH = 700;
  const HEIGHT = 440;
  const PAD = { top: 24, right: 12, bottom: 24, left: 56 };
  const innerW = WIDTH - PAD.left - PAD.right;
  const innerH = HEIGHT - PAD.top - PAD.bottom;

  const sData = strategyCurve.filter(
    (p) => p && typeof p.value === "number" && isFinite(p.value),
  );
  const bData = (benchmarkCurve ?? []).filter(
    (p) => p && typeof p.value === "number" && isFinite(p.value),
  );

  if (sData.length === 0) return null;

  const hasBenchmark = bData.length > 1;
  const benchByDate = new Map(bData.map((p) => [p.date, p.value]));

  const allValues = [
    ...sData.map((p) => p.value),
    ...bData.map((p) => p.value),
    initialCapital,
  ];
  const minVal = Math.min(...allValues);
  const maxVal = Math.max(...allValues);
  const range = maxVal - minVal || 1;

  const xScale = (i: number, total: number) =>
    PAD.left + (i / Math.max(total - 1, 1)) * innerW;
  const yScale = (v: number) =>
    PAD.top + innerH - ((v - minVal) / range) * innerH;

  const buildPath = (data: typeof sData) =>
    data
      .map(
        (p, i) =>
          `${i === 0 ? "M" : "L"}${xScale(i, data.length).toFixed(1)},${yScale(p.value).toFixed(1)}`,
      )
      .join(" ");

  const strategyPath = buildPath(sData);

  // Align benchmark to strategy x-coordinates via date interpolation
  const aligned: Array<{
    sx: number;
    sy: number;
    by: number;
    outperforms: boolean;
  }> = [];

  if (hasBenchmark) {
    const bDates = bData.map((p) => new Date(p.date).getTime());
    const bValues = bData.map((p) => p.value);

    for (let i = 0; i < sData.length; i++) {
      const sDate = new Date(sData[i]!.date).getTime();
      const sVal = sData[i]!.value;
      const px = xScale(i, sData.length);
      const py = yScale(sVal);

      let bVal: number | null = null;
      const exact = benchByDate.get(sData[i]!.date);
      if (exact !== undefined) {
        bVal = exact;
      } else if (bDates.length > 0) {
        if (sDate <= bDates[0]!) bVal = bValues[0]!;
        else if (sDate >= bDates[bDates.length - 1]!)
          bVal = bValues[bValues.length - 1]!;
        else {
          for (let j = 0; j < bDates.length - 1; j++) {
            if (sDate >= bDates[j]! && sDate <= bDates[j + 1]!) {
              const t =
                (sDate - bDates[j]!) / (bDates[j + 1]! - bDates[j]!);
              bVal =
                bValues[j]! + t * (bValues[j + 1]! - bValues[j]!);
              break;
            }
          }
        }
      }

      if (bVal !== null) {
        aligned.push({
          sx: px,
          sy: py,
          by: yScale(bVal),
          outperforms: sVal >= bVal,
        });
      }
    }
  }

  const benchmarkPath =
    aligned.length > 1
      ? aligned
          .map(
            (p, i) =>
              `${i === 0 ? "M" : "L"}${p.sx.toFixed(1)},${p.by.toFixed(1)}`,
          )
          .join(" ")
      : null;

  // Build green/red fill regions
  const fillSegments: Array<{ path: string; outperforms: boolean }> = [];
  if (aligned.length > 1) {
    let segStart = 0;
    for (let i = 1; i <= aligned.length; i++) {
      const switchSide =
        i === aligned.length ||
        aligned[i]!.outperforms !== aligned[segStart]!.outperforms;

      if (switchSide) {
        const pts = aligned.slice(segStart, i);
        if (pts.length >= 2) {
          let path = pts
            .map(
              (p, idx) =>
                `${idx === 0 ? "M" : "L"}${p.sx.toFixed(1)},${p.sy.toFixed(1)}`,
            )
            .join(" ");
          for (let j = pts.length - 1; j >= 0; j--) {
            path += ` L${pts[j]!.sx.toFixed(1)},${pts[j]!.by.toFixed(1)}`;
          }
          path += " Z";
          fillSegments.push({ path, outperforms: pts[0]!.outperforms });
        }
        segStart = Math.max(i - 1, segStart + 1);
      }
    }
  }

  const yTicks = Array.from({ length: 6 }, (_, i) => {
    const val = minVal + (range * i) / 5;
    return { val, yPos: yScale(val) };
  });

  const capY = yScale(initialCapital);
  const capInRange = capY >= PAD.top && capY <= PAD.top + innerH;

  return (
    <svg
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      className="w-full h-[30rem]"
      preserveAspectRatio="xMidYMid meet"
    >
      <defs>
        <linearGradient id="strategyGrad" x1="0" y1="0" x2="0" y2="1">
          <stop
            offset="0%"
            stopColor="rgb(59,130,246)"
            stopOpacity={0.15}
          />
          <stop
            offset="100%"
            stopColor="rgb(59,130,246)"
            stopOpacity={0.01}
          />
        </linearGradient>
      </defs>

      {yTicks.map(({ yPos }, i) => (
        <line
          key={i}
          x1={PAD.left}
          x2={WIDTH - PAD.right}
          y1={yPos}
          y2={yPos}
          className="stroke-border"
          strokeWidth={0.5}
        />
      ))}

      {yTicks.map(({ val, yPos }, i) => (
        <text
          key={i}
          x={PAD.left - 6}
          y={yPos + 3}
          textAnchor="end"
          className="fill-muted-foreground"
          fontSize={9}
        >
          {val >= 1000
            ? `$${(val / 1000).toFixed(1)}k`
            : `$${val.toFixed(0)}`}
        </text>
      ))}

      {capInRange && (
        <>
          <line
            x1={PAD.left}
            x2={WIDTH - PAD.right}
            y1={capY}
            y2={capY}
            stroke="rgb(156,163,175)"
            strokeWidth={0.7}
            strokeDasharray="4 3"
          />
          <text
            x={WIDTH - PAD.right + 2}
            y={capY + 3}
            className="fill-muted-foreground"
            fontSize={7}
          >
            start
          </text>
        </>
      )}

      {fillSegments.map((seg, i) => (
        <path
          key={`fill-${i}`}
          d={seg.path}
          fill={
            seg.outperforms
              ? "rgba(34,197,94,0.18)"
              : "rgba(239,68,68,0.18)"
          }
          stroke="none"
        />
      ))}

      {benchmarkPath && (
        <path
          d={benchmarkPath}
          fill="none"
          stroke="rgb(156,163,175)"
          strokeWidth={1.5}
        />
      )}

      <path
        d={strategyPath}
        fill="none"
        stroke="rgb(59,130,246)"
        strokeWidth={2}
      />

      {sData.length > 0 && (
        <circle
          cx={xScale(sData.length - 1, sData.length)}
          cy={yScale(sData[sData.length - 1]!.value)}
          r={3}
          fill="rgb(59,130,246)"
        />
      )}
      {aligned.length > 0 && (
        <circle
          cx={aligned[aligned.length - 1]!.sx}
          cy={aligned[aligned.length - 1]!.by}
          r={3}
          fill="rgb(156,163,175)"
        />
      )}

      {hasBenchmark && fillSegments.length > 0 && (
        <g
          transform={`translate(${PAD.left + 8}, ${HEIGHT - 10})`}
        >
          <rect
            x={0}
            y={-4}
            width={10}
            height={8}
            fill="rgba(34,197,94,0.35)"
            rx={1}
          />
          <text
            x={14}
            y={4}
            fontSize={9}
            className="fill-muted-foreground"
          >
            Outperforms
          </text>
          <rect
            x={90}
            y={-4}
            width={10}
            height={8}
            fill="rgba(239,68,68,0.35)"
            rx={1}
          />
          <text
            x={104}
            y={4}
            fontSize={9}
            className="fill-muted-foreground"
          >
            Underperforms
          </text>
        </g>
      )}
    </svg>
  );
}

// ─── Helper Components ───────────────────────────────────────────────────────

function MetricCard({
  label,
  value,
  icon: Icon,
  color,
  tooltip,
}: {
  label: string;
  value: string;
  icon: React.ComponentType<{ className?: string }>;
  color: "blue" | "green" | "red" | "purple";
  tooltip?: string;
}) {
  const colorClasses = {
    blue: "bg-blue-100 text-blue-600 dark:bg-blue-900/30 dark:text-blue-400",
    green:
      "bg-green-100 text-green-600 dark:bg-green-900/30 dark:text-green-400",
    red: "bg-red-100 text-red-600 dark:bg-red-900/30 dark:text-red-400",
    purple:
      "bg-purple-100 text-purple-600 dark:bg-purple-900/30 dark:text-purple-400",
  };

  return (
    <div className="bg-muted/50 rounded-lg p-3 group relative">
      <div className="flex items-center gap-2 mb-1">
        <div className={cn("p-1 rounded", colorClasses[color])}>
          <Icon className="w-3 h-3" />
        </div>
        <span className="text-xs text-muted-foreground">{label}</span>
        {tooltip && (
          <Info className="w-3 h-3 text-muted-foreground/50 cursor-help" />
        )}
      </div>
      <p className="text-lg font-bold">{value}</p>
      {tooltip && (
        <div className="absolute left-0 right-0 bottom-full mb-1 px-2 py-1 bg-popover text-popover-foreground text-xs rounded shadow-lg border border-border opacity-0 group-hover:opacity-100 pointer-events-none transition-opacity z-10">
          {tooltip}
        </div>
      )}
    </div>
  );
}

function SmallMetric({
  label,
  value,
  tooltip,
}: {
  label: string;
  value: string;
  tooltip?: string;
}) {
  return (
    <div className="text-center p-2 bg-muted/30 rounded-lg group relative">
      <p className="text-xs text-muted-foreground flex items-center justify-center gap-1">
        {label}
        {tooltip && (
          <Info className="w-2.5 h-2.5 text-muted-foreground/50 cursor-help" />
        )}
      </p>
      <p className="font-semibold">{value}</p>
      {tooltip && (
        <div className="absolute left-0 right-0 bottom-full mb-1 px-2 py-1 bg-popover text-popover-foreground text-xs rounded shadow-lg border border-border opacity-0 group-hover:opacity-100 pointer-events-none transition-opacity z-10">
          {tooltip}
        </div>
      )}
    </div>
  );
}
