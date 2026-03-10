"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { useAuthStore, analysisApi, marketApi } from "@/lib/api";
import { useRouter, useSearchParams } from "next/navigation";
import { useDeepAnalysisWS } from "@/hooks/useDeepAnalysisWS";
import { useAnnounce } from "@/hooks/useAnnounce";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { TickerSearch } from "@/components/TickerSearch";
import { JurisdictionDisclaimer } from "@/components/JurisdictionDisclaimer";
import { WACCSettings } from "@/components/WACCSettings";
import { toast } from "sonner";
import { useTranslation } from "@/lib/i18n";
import type { WACCInput } from "@/types/api";

// Icons still used in the main page shell
import {
  MagnifyingGlass,
  ChartBar,
  ChartPie,
  ChatCircle,
  Target,
  Warning,
  ArrowsClockwise,
  Star,
  Sparkle,
  ArrowLeft,
  Pulse,
  CheckCircle,
  XCircle,
  Briefcase,
} from "@phosphor-icons/react";

// ─── Shared types & extracted tab components ─────────────────────────
import type { AnalysisTab, WatchlistItem, OHLCDataPoint, FundamentalData, TechnicalData, SentimentData, ApiError } from "./types";
import { VERDICT_COLORS } from "./types";
import { AnalysisTabs, OverviewTab, ChartTab, FundamentalTab, TechnicalTab, SentimentTab, CommitteeTab } from "./tabs";

// ─── Main Page ───────────────────────────────────────────────────────

export default function AnalysisPage() {
  const { t } = useTranslation();
  const router = useRouter();
  const { isAuthenticated, user, _hasHydrated } = useAuthStore();
  const searchParams = useSearchParams();
  const [selectedSymbol, setSelectedSymbol] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<AnalysisTab>("overview");
  const [isInWatchlist, setIsInWatchlist] = useState(false);
  const [waccConfig, setWaccConfig] = useState<WACCInput | null>(null);
  const deepLinkTriggeredRef = useRef(false);

  // ── Watchlist ──────────────────────────────────────────────────────
  useEffect(() => {
    if (selectedSymbol) {
      try {
        const saved = localStorage.getItem("watchlist");
        if (saved) {
          const items = JSON.parse(saved);
          setIsInWatchlist(items.some((item: WatchlistItem) => item.symbol === selectedSymbol));
        }
      } catch {
        setIsInWatchlist(false);
      }
    }
  }, [selectedSymbol]);

  const toggleWatchlist = useCallback(() => {
    if (!selectedSymbol) return;
    try {
      const saved = localStorage.getItem("watchlist");
      let items = saved ? JSON.parse(saved) : [];
      if (isInWatchlist) {
        items = items.filter((item: WatchlistItem) => item.symbol !== selectedSymbol);
      } else {
        items.push({ id: Date.now().toString(), symbol: selectedSymbol, name: selectedSymbol, addedAt: new Date().toISOString() });
        toast.success("Added to watchlist!");
      }
      localStorage.setItem("watchlist", JSON.stringify(items));
      setIsInWatchlist(!isInWatchlist);
    } catch {
      // Non-critical — silently ignore
    }
  }, [selectedSymbol, isInWatchlist]);

  // ── Price history (1Y for client-side range switching) ─────────────
  const { data: priceHistory } = useQuery({
    queryKey: ["priceHistory", selectedSymbol],
    queryFn: async () => {
      if (!selectedSymbol) return null;
      const [historyResponse, quote] = await Promise.all([
        marketApi.history(selectedSymbol, "1Y"),
        marketApi.quote(selectedSymbol),
      ]);
      const prices = historyResponse?.data || historyResponse?.prices || historyResponse || [];
      const history = Array.isArray(prices)
        ? prices.map((p: { date?: string; timestamp?: string; open?: number; high?: number; low?: number; close?: number; price?: number; volume?: number }) => ({
            date: p.date || p.timestamp || "",
            open: p.open ?? p.close ?? p.price ?? 0,
            high: p.high ?? p.close ?? p.price ?? 0,
            low: p.low ?? p.close ?? p.price ?? 0,
            close: p.close ?? p.price ?? 0,
            volume: p.volume ?? 0,
          }))
        : [];
      return { history, quote };
    },
    enabled: !!selectedSymbol,
    staleTime: 60000,
  });

  // ── Deep analysis (REST fallback) ─────────────────────────────────
  const analysisMutation = useMutation({
    mutationFn: ({ symbol, forceRefresh, wacc }: { symbol: string; forceRefresh?: boolean; wacc?: WACCInput }) =>
      analysisApi.deep(symbol, forceRefresh, wacc || undefined),
  });

  const restFallbackTriedRef = useRef(false);

  // ── WebSocket-powered deep analysis with live progress ────────────
  const wsAnalysis = useDeepAnalysisWS({
    onComplete: () => {
      analysisMutation.reset();
      restFallbackTriedRef.current = false;
    },
    onError: (errorMsg) => {
      if (!restFallbackTriedRef.current && selectedSymbol) {
        restFallbackTriedRef.current = true;
        console.warn("WS analysis failed, falling back to REST:", errorMsg);
        analysisMutation.mutate({ symbol: selectedSymbol, wacc: waccConfig || undefined });
      }
    },
  });

  // Derived state
  const analysis = wsAnalysis.result ?? analysisMutation.data;
  const analysisData = analysis?.analysis;
  const isAnalyzing = wsAnalysis.status === "analyzing" || wsAnalysis.status === "connecting" || wsAnalysis.status === "connected" || analysisMutation.isPending;
  const isAnalysisError = (wsAnalysis.status === "error" && !analysisMutation.isPending && !analysisMutation.data) || analysisMutation.isError;
  const analysisError = (analysisMutation.error as ApiError)?.message || wsAnalysis.error || "Unable to complete analysis";

  // ── Screen reader announcements ───────────────────────────────────
  const announce = useAnnounce();
  const prevAnalyzingRef = useRef(false);

  useEffect(() => {
    const wasAnalyzing = prevAnalyzingRef.current;
    prevAnalyzingRef.current = isAnalyzing;
    if (isAnalyzing && !wasAnalyzing && selectedSymbol) {
      announce(`Starting analysis for ${selectedSymbol}`);
    } else if (!isAnalyzing && wasAnalyzing && selectedSymbol) {
      if (isAnalysisError) {
        announce(`Analysis failed for ${selectedSymbol}: ${analysisError}`);
      } else if (analysis) {
        const verdict = analysis.action ? analysis.action.replace("_", " ") : "complete";
        announce(`Analysis complete for ${selectedSymbol}. Verdict: ${verdict}`);
      }
    }
  }, [isAnalyzing, isAnalysisError, selectedSymbol, analysis, analysisError, announce]);

  // ── Resolve WACC for the WS path ─────────────────────────────────
  const resolveWsWacc = useCallback((wacc: WACCInput | null): number | null => {
    if (!wacc) return null;
    if (wacc.wacc_override != null) return wacc.wacc_override;
    if (wacc.risk_free_rate != null && wacc.beta != null && wacc.equity_risk_premium != null) {
      const ke = wacc.risk_free_rate + wacc.beta * wacc.equity_risk_premium;
      const kd = wacc.cost_of_debt ?? 0;
      const tax = wacc.tax_rate ?? 0;
      const wd = wacc.debt_ratio ?? 0;
      return (1 - wd) * ke + wd * kd * (1 - tax);
    }
    return null;
  }, []);

  // ── Stock selection ───────────────────────────────────────────────
  const handleSelectStock = useCallback((symbol: string) => {
    setSelectedSymbol(symbol);
    restFallbackTriedRef.current = false;
    wsAnalysis.analyze(symbol, false, resolveWsWacc(waccConfig));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wsAnalysis.analyze, waccConfig, resolveWsWacc]);

  const handleRefresh = useCallback(() => {
    if (selectedSymbol) {
      restFallbackTriedRef.current = false;
      wsAnalysis.analyze(selectedSymbol, true, resolveWsWacc(waccConfig));
    }
  }, [selectedSymbol, wsAnalysis.analyze, waccConfig, resolveWsWacc]);

  // ── Deep-link: ?ticker=AAPL auto-triggers analysis ────────────────
  useEffect(() => {
    const tickerParam = searchParams.get("ticker");
    if (tickerParam && !deepLinkTriggeredRef.current) {
      deepLinkTriggeredRef.current = true;
      const symbol = tickerParam.toUpperCase().trim();
      handleSelectStock(symbol);
    }
  }, [searchParams, handleSelectStock]);

  // ── Auth gate ─────────────────────────────────────────────────────
  if (!isAuthenticated) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <h1 className="text-2xl font-bold text-foreground mb-4">{t("analysis.title")}</h1>
          <p className="text-muted-foreground mb-6">Please log in to access AI-powered stock analysis.</p>
          <button onClick={() => router.push("/login")} className="btn-accent px-6 py-3 rounded-lg font-medium">
            Log In
          </button>
        </div>
      </div>
    );
  }

  // ── Render ────────────────────────────────────────────────────────
  return (
    <AuthenticatedLayout titleKey="analysis.title">
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="glass-card border-b border-border sticky top-0 z-10 rounded-none">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <button onClick={() => router.push("/dashboard")} className="p-2 hover:bg-muted rounded-lg" aria-label="Back to dashboard">
                <ArrowLeft size={20} weight="regular" className="text-muted-foreground" />
              </button>
              <div>
                <h2 className="text-2xl font-bold text-foreground flex items-center gap-2">
                  <Sparkle size={24} weight="fill" className="text-purple-600" />
                  Deep Stock Analysis
                </h2>
                <p className="text-sm text-muted-foreground">AI-powered fundamental, technical &amp; sentiment analysis</p>
              </div>
            </div>
            {selectedSymbol && (
              <button onClick={handleRefresh} disabled={isAnalyzing} className="flex items-center gap-2 px-4 py-2 text-primary hover:bg-primary/5 rounded-lg disabled:opacity-50">
                <ArrowsClockwise size={16} weight="bold" className={isAnalyzing ? "animate-spin" : ""} />
                Refresh Analysis
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Jurisdiction disclaimer */}
        <JurisdictionDisclaimer type="ai_disclaimer" className="mb-4" />

        {/* Search */}
        <div className="glass-card rounded-2xl p-6 mb-6">
          <div className="max-w-xl mx-auto">
            <TickerSearch onSelect={handleSelectStock} label="Search Stock or Company" placeholder="Enter ticker (e.g., AAPL) or company name..." selectedSymbol={selectedSymbol} />
          </div>
        </div>

        {/* Loading State — Progressive Phase Indicators */}
        {isAnalyzing && (
          <div className="glass-card rounded-2xl p-8">
            <div className="text-center mb-6">
              <Sparkle size={40} weight="fill" className="text-purple-600 mx-auto mb-3 animate-pulse" />
              <h3 className="text-lg font-semibold text-foreground mb-1">Analyzing {selectedSymbol}...</h3>
              <p className="text-sm text-muted-foreground">AI agents are running fundamental, technical &amp; sentiment analysis</p>
            </div>
            <div className="max-w-md mx-auto mb-6">
              <div className="flex justify-between text-xs text-muted-foreground mb-1">
                <span>Progress</span>
                <span>{wsAnalysis.progress}%</span>
              </div>
              <div className="h-2 bg-muted rounded-full overflow-hidden">
                <div className="h-full bg-gradient-to-r from-purple-500 to-blue-500 rounded-full transition-all duration-700 ease-out" style={{ width: `${wsAnalysis.progress}%` }} />
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 max-w-2xl mx-auto stagger-in">
              {[
                { key: "fundamental", label: "Fundamental", icon: ChartPie, color: "blue" },
                { key: "technical", label: "Technical", icon: ChartBar, color: "green" },
                { key: "sentiment", label: "Sentiment", icon: ChatCircle, color: "purple" },
                { key: "scoring", label: "Verdict", icon: Target, color: "amber" },
              ].map((phase) => {
                const completed = wsAnalysis.phases.find((p) => p.phase === phase.key);
                const isCurrent = wsAnalysis.currentPhase === phase.key;
                const Icon = phase.icon;
                return (
                  <div
                    key={phase.key}
                    className={`relative p-4 rounded-lg border text-center transition-all duration-300 ${
                      completed
                        ? "border-green-300 dark:border-green-700 bg-green-50 dark:bg-green-500/10"
                        : isCurrent
                          ? "border-blue-300 dark:border-blue-700 bg-blue-50 dark:bg-blue-500/10 ring-2 ring-blue-200 dark:ring-blue-800"
                          : "border-border bg-background"
                    }`}
                  >
                    {completed ? (
                      <CheckCircle size={24} weight="fill" className="text-green-500 mx-auto mb-1" />
                    ) : isCurrent ? (
                      <ArrowsClockwise size={24} weight="bold" className="text-blue-500 mx-auto mb-1 animate-spin" />
                    ) : (
                      <Icon size={24} weight="regular" className="text-muted-foreground mx-auto mb-1" />
                    )}
                    <p className={`text-xs font-medium ${completed ? "text-green-700 dark:text-green-400" : isCurrent ? "text-blue-700 dark:text-blue-400" : "text-muted-foreground"}`}>
                      {phase.label}
                    </p>
                    {completed?.partial_data && (
                      <div className="mt-1.5 text-[10px] text-muted-foreground leading-tight">
                        {phase.key === "fundamental" && completed.partial_data.verdict && <span className="block font-medium">{completed.partial_data.verdict}</span>}
                        {phase.key === "technical" && completed.partial_data.signal && <span className="block font-medium">{completed.partial_data.signal}</span>}
                        {phase.key === "sentiment" && completed.partial_data.news_count != null && <span className="block">{completed.partial_data.news_count} articles</span>}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Error State */}
        {isAnalysisError && !isAnalyzing && (
          <div className="glass-card rounded-2xl border border-red-200 dark:border-red-800 p-6 text-center">
            <Warning size={48} weight="regular" className="text-red-500 mx-auto mb-4" />
            <h3 className="text-lg font-semibold text-red-900 dark:text-red-400 mb-2">Analysis Failed</h3>
            <p className="text-red-600 dark:text-red-400">{analysisError}</p>
            <button onClick={handleRefresh} className="mt-4 px-4 py-2 glass-badge-red rounded-lg font-medium hover:opacity-80">
              Try Again
            </button>
          </div>
        )}

        {/* ── Analysis Results ── */}
        {analysis && !isAnalyzing && (
          <div className="space-y-6">
            {/* AI Verdict Banner */}
            <div className={`rounded-xl border-2 p-6 ${VERDICT_COLORS[analysis.action ?? ""]?.bg || "bg-background"} ${VERDICT_COLORS[analysis.action ?? ""]?.border || "border-border"}`}>
              <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
                <div>
                  <p className="text-sm text-muted-foreground uppercase tracking-wider mb-1">AI Verdict</p>
                  <h2 className={`text-4xl font-bold ${VERDICT_COLORS[analysis.action ?? ""]?.text || "text-foreground"}`}>
                    {(analysis.action ?? "HOLD").replace("_", " ")}
                  </h2>
                  <p className="text-muted-foreground mt-1">
                    Confidence: {typeof analysis.overall_confidence === "number" ? analysis.overall_confidence.toFixed(1) : "0"}%
                    {analysis.from_cache && (
                      <span className="ml-2 text-xs glass-badge-muted">Cached ({analysis.analysis_duration_ms}ms)</span>
                    )}
                  </p>
                </div>
                <div className="flex gap-6">
                  {typeof analysis.target_price === "number" && analysis.target_price > 0 && (
                    <div className="text-center">
                      <p className="text-sm text-muted-foreground">Target Price</p>
                      <p className="text-2xl font-bold text-green-600 dark:text-green-400">${analysis.target_price.toFixed(2)}</p>
                    </div>
                  )}
                  {typeof analysis.stop_loss_price === "number" && analysis.stop_loss_price > 0 && (
                    <div className="text-center">
                      <p className="text-sm text-muted-foreground">Stop Loss</p>
                      <p className="text-2xl font-bold text-red-600 dark:text-red-400">${analysis.stop_loss_price.toFixed(2)}</p>
                    </div>
                  )}
                </div>
              </div>

              {/* Overall Score Bar */}
              {(() => {
                const raw = Number(analysis.overall_score) || 0;
                const score = Math.abs(raw) > 1.5 ? raw / 100 : raw;
                const display = Math.max(0, Math.min(100, (score + 1) * 50));
                return (
                  <div className="mt-4">
                    <div className="flex justify-between text-sm mb-1">
                      <span className="text-muted-foreground">Overall Score</span>
                      <span className="font-medium text-foreground">{display.toFixed(0)}/100</span>
                    </div>
                    <div className="h-3 bg-muted rounded-full overflow-hidden">
                      <div className={`h-full rounded-full ${score > 0.3 ? "bg-green-500" : score > -0.3 ? "bg-yellow-500" : "bg-red-500"}`} style={{ width: `${display}%` }} />
                    </div>
                  </div>
                );
              })()}

              {/* Quick Actions */}
              <div className="mt-4 flex gap-3">
                <button onClick={toggleWatchlist} className={`flex items-center gap-2 px-4 py-2 rounded-lg font-medium transition-colors ${isInWatchlist ? "glass-badge-amber" : "glass-badge-muted"}`}>
                  <Star size={16} weight={isInWatchlist ? "fill" : "regular"} />
                  {isInWatchlist ? "In Watchlist" : "Add to Watchlist"}
                </button>
                <button onClick={() => router.push(`/trading?symbol=${selectedSymbol}`)} className="flex items-center gap-2 px-4 py-2 btn-accent rounded-lg font-medium">
                  <Briefcase size={16} weight="regular" />
                  Trade {selectedSymbol}
                </button>
              </div>
            </div>

            {/* ── Tabbed Analysis ── */}
            <div className="glass-card rounded-2xl">
              <AnalysisTabs activeTab={activeTab} onChange={setActiveTab} />

              <div className="p-6">
                {activeTab === "overview" && (
                  <OverviewTab
                    symbol={selectedSymbol || ""}
                    analysisData={analysisData ? {
                      fundamental: analysisData.fundamental as import("./types").FundamentalData ?? undefined,
                      technical: analysisData.technical as import("./types").TechnicalData ?? undefined,
                      sentiment: analysisData.sentiment as import("./types").SentimentData ?? undefined,
                    } : null}
                    quote={priceHistory?.quote}
                  />
                )}

                {activeTab === "fundamental" && (
                  <>
                    <div className="mb-6">
                      <WACCSettings onChange={setWaccConfig} />
                    </div>
                    <FundamentalTab
                      data={(analysisData?.fundamental as FundamentalData) ?? null}
                      symbol={selectedSymbol}
                      onReanalyze={(wacc) => {
                        if (selectedSymbol) {
                          setWaccConfig(wacc);
                          restFallbackTriedRef.current = false;
                          const _ke = (wacc.risk_free_rate ?? 0) + (wacc.beta ?? 1) * (wacc.equity_risk_premium ?? 0);
                          const _wd = wacc.debt_ratio ?? 0;
                          const wsWacc = (1 - _wd) * _ke + _wd * (wacc.cost_of_debt ?? 0) * (1 - (wacc.tax_rate ?? 0));
                          wsAnalysis.analyze(selectedSymbol, true, wsWacc);
                        }
                      }}
                    />
                  </>
                )}

                {activeTab === "technical" && (
                  <div className="space-y-6">
                    <ChartTab symbol={selectedSymbol || ""} history={priceHistory?.history || []} />
                    <TechnicalTab data={(analysisData?.technical as TechnicalData) ?? null} symbol={selectedSymbol} />
                  </div>
                )}

                {activeTab === "sentiment" && (
                  <SentimentTab data={(analysisData?.sentiment as SentimentData) ?? null} />
                )}

                {activeTab === "committee" && (
                  <CommitteeTab symbol={selectedSymbol || ""} analysisAction={analysis?.action} />
                )}
              </div>
            </div>

            {/* Live Technical Indicators (near-real-time via WebSocket) */}
            {wsAnalysis.technicalData && (
              <div className="glass-card rounded-2xl p-5">
                <div className="flex items-center justify-between mb-4">
                  <div className="flex items-center gap-2">
                    <Pulse size={20} weight="fill" className="text-green-500" />
                    <h3 className="text-sm font-semibold text-foreground">Live Technical Indicators</h3>
                    <span className="relative flex h-2 w-2">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-green-400 opacity-75" />
                      <span className="relative inline-flex rounded-full h-2 w-2 bg-green-500" />
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] text-muted-foreground">
                      {wsAnalysis.technicalData.timestamp ? new Date(wsAnalysis.technicalData.timestamp).toLocaleTimeString() : ""}
                    </span>
                    <button onClick={() => wsAnalysis.unsubscribeTechnical()} className="text-xs text-muted-foreground hover:text-red-500 transition-colors" title="Stop live updates">
                      <XCircle size={14} weight="regular" />
                    </button>
                  </div>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 stagger-in">
                  {[
                    { label: "Signal", value: wsAnalysis.technicalData.signal, color: wsAnalysis.technicalData.signal === "BUY" ? "text-green-600 dark:text-green-400" : wsAnalysis.technicalData.signal === "SELL" ? "text-red-600 dark:text-red-400" : "text-yellow-600 dark:text-yellow-400" },
                    { label: "RSI", value: wsAnalysis.technicalData.rsi?.toFixed(1), color: (wsAnalysis.technicalData.rsi ?? 50) > 70 ? "text-red-600 dark:text-red-400" : (wsAnalysis.technicalData.rsi ?? 50) < 30 ? "text-green-600 dark:text-green-400" : "text-foreground" },
                    { label: "MACD", value: wsAnalysis.technicalData.macd?.toFixed(3), color: (wsAnalysis.technicalData.macd ?? 0) > 0 ? "text-green-600 dark:text-green-400" : "text-red-600 dark:text-red-400" },
                    { label: "Trend", value: wsAnalysis.technicalData.trend, color: wsAnalysis.technicalData.trend === "UPTREND" ? "text-green-600 dark:text-green-400" : wsAnalysis.technicalData.trend === "DOWNTREND" ? "text-red-600 dark:text-red-400" : "text-yellow-600 dark:text-yellow-400" },
                    { label: "SMA 20", value: wsAnalysis.technicalData.sma_20 ? `$${wsAnalysis.technicalData.sma_20.toFixed(2)}` : null },
                    { label: "SMA 50", value: wsAnalysis.technicalData.sma_50 ? `$${wsAnalysis.technicalData.sma_50.toFixed(2)}` : null },
                    { label: "SMA 200", value: wsAnalysis.technicalData.sma_200 ? `$${wsAnalysis.technicalData.sma_200.toFixed(2)}` : null },
                  ].map((item) => (
                    <div key={item.label} className="text-center p-2 glass-card rounded-xl">
                      <p className="text-[10px] text-muted-foreground uppercase tracking-wider">{item.label}</p>
                      <p className={`text-sm font-semibold ${item.color || "text-foreground"}`}>{item.value ?? "—"}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Disclaimer */}
            <div className="glass-badge-amber rounded-lg p-4">
              <p className="text-sm">
                <Warning size={16} weight="regular" className="inline-block mr-2" />
                <strong>Disclaimer:</strong> {analysis.disclaimer}
              </p>
            </div>
          </div>
        )}

        {/* Empty State */}
        {!selectedSymbol && !isAnalyzing && (
          <div className="glass-card rounded-2xl p-12 text-center">
            <MagnifyingGlass size={64} weight="regular" className="text-muted-foreground mx-auto mb-4" />
            <h3 className="text-xl font-semibold text-foreground mb-2">Search for a Stock</h3>
            <p className="text-muted-foreground max-w-md mx-auto">
              Enter a stock ticker or company name above to get comprehensive AI-powered analysis
              including fundamental valuation, technical indicators, and market sentiment.
            </p>
            <div className="mt-8 grid grid-cols-1 sm:grid-cols-3 gap-4 max-w-lg mx-auto stagger-in">
              <div className="p-4 glass-card rounded-xl">
                <ChartPie size={32} weight="regular" className="text-primary mx-auto mb-2" />
                <p className="text-sm font-medium text-foreground">Fundamental</p>
                <p className="text-xs text-muted-foreground">DCF, DDM, ratios</p>
              </div>
              <div className="p-4 glass-card rounded-xl">
                <ChartBar size={32} weight="regular" className="text-green-600 mx-auto mb-2" />
                <p className="text-sm font-medium text-foreground">Technical</p>
                <p className="text-xs text-muted-foreground">RSI, MACD, trends</p>
              </div>
              <div className="p-4 glass-card rounded-xl">
                <ChatCircle size={32} weight="regular" className="text-purple-600 mx-auto mb-2" />
                <p className="text-sm font-medium text-foreground">Sentiment</p>
                <p className="text-xs text-muted-foreground">News, social media</p>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
    </AuthenticatedLayout>
  );
}
