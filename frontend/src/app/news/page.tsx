"use client";

import { useState, useEffect, useCallback } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Newspaper,
  TrendUp,
  TrendDown,
  Minus,
  Clock,
  MagnifyingGlass,
  ArrowSquareOut,
  Sparkle,
  CircleNotch,
  ChartLineUp,
  Warning,
  Lightning,
  Bell,
  BellRinging,
  Trash,
  Brain,
  Scales,
  Target,
} from "@phosphor-icons/react";
import { newsApi, newsSignalApi, marketApi, useAuthStore } from "@/lib/api";
import { cn } from "@/lib/utils";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { PageHeader } from "@/components/ui/GlassCard";
import { TickerSearch } from "@/components/TickerSearch";
import { useTranslation } from "@/lib/i18n";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { toast } from "sonner";
import { useModalAccessibility } from "@/hooks/useModalAccessibility";
import { ConfirmDialog } from "@/components/LazyConfirmDialog";
import type { NewsArticle, NewsAlert } from "@/types/api";

// ── Interfaces ──────────────────────────────────────────────────────────

const CATEGORIES = ["all", "macro", "earnings", "sector", "crypto", "commodities"] as const;

const SENTIMENT_ICON: Record<string, React.ElementType> = {
  bullish: TrendUp,
  bearish: TrendDown,
  neutral: Minus,
};
const SENTIMENT_COLOR: Record<string, string> = {
  bullish: "glass-badge-green",
  bearish: "glass-badge-red",
  neutral: "glass-badge-muted",
};
const SENTIMENT_TEXT_COLOR: Record<string, string> = {
  bullish: "text-green-500",
  bearish: "text-red-500",
  neutral: "text-muted-foreground",
};
const SIGNAL_COLORS: Record<string, string> = {
  strong_buy: "text-green-600 bg-green-500/15 border-green-500/30",
  buy: "text-green-500 bg-green-500/10 border-green-500/20",
  hold: "text-amber-500 bg-amber-500/10 border-amber-500/20",
  sell: "text-red-500 bg-red-500/10 border-red-500/20",
  strong_sell: "text-red-600 bg-red-500/15 border-red-500/30",
};

export default function NewsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { isAuthenticated, _hasHydrated } = useAuthStore();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<string>("all");
  const [signalTicker, setSignalTicker] = useState("");
  const [activeSignalTicker, setActiveSignalTicker] = useState("");
  const [showAlertModal, setShowAlertModal] = useState(false);
  const closeAlertModal = useCallback(() => setShowAlertModal(false), []);
  const alertModalRef = useModalAccessibility(showAlertModal, closeAlertModal);
  const [alertTicker, setAlertTicker] = useState("");
  const [alertCondition, setAlertCondition] = useState("any_signal");
  const [tab, setTab] = useState<"news" | "signals" | "alerts">("news");
  const [deleteAlertTarget, setDeleteAlertTarget] = useState<number | null>(null);
  const { t } = useTranslation();

  useEffect(() => {
    if (_hasHydrated && !isAuthenticated) router.push("/login");
  }, [isAuthenticated, _hasHydrated, router]);

  // Market news
  const { data: newsData, isLoading } = useQuery({
    queryKey: ["market-news", category],
    queryFn: () => newsApi.market(50, category),
    enabled: isAuthenticated,
    refetchInterval: 300_000,
  });

  const { data: marketOverview } = useQuery({
    queryKey: ["market-overview-news"],
    queryFn: marketApi.marketOverview,
    enabled: isAuthenticated,
  });

  // AI Signal
  const signalMutation = useMutation({
    mutationFn: (ticker: string) => newsSignalApi.generateSignal(ticker),
    onSuccess: () => toast.success("AI signal generated"),
    onError: () => toast.error("Failed to generate signal"),
  });

  // Cached signal
  const { data: cachedSignal } = useQuery({
    queryKey: ["news-signal", activeSignalTicker],
    queryFn: () => newsSignalApi.getCachedSignal(activeSignalTicker),
    enabled: isAuthenticated && !!activeSignalTicker,
    staleTime: 60_000,
  });

  // Sentiment comparison
  const compareMutation = useMutation({
    mutationFn: (ticker: string) => newsSignalApi.compareWithSentiment(ticker, 0),
  });

  // Alerts
  const { data: alertsData } = useQuery({
    queryKey: ["news-alerts"],
    queryFn: () => newsSignalApi.listAlerts(),
    enabled: isAuthenticated && tab === "alerts",
  });

  const createAlertMutation = useMutation({
    mutationFn: () => newsSignalApi.createAlert(alertTicker.toUpperCase(), alertCondition),
    onSuccess: () => {
      toast.success("Alert created");
      queryClient.invalidateQueries({ queryKey: ["news-alerts"] });
      setShowAlertModal(false);
      setAlertTicker("");
    },
    onError: () => toast.error("Failed to create alert. Please try again."),
  });

  const deleteAlertMutation = useMutation({
    mutationFn: (id: number) => newsSignalApi.removeAlert(id),
    onSuccess: () => {
      toast.success("Alert deleted");
      queryClient.invalidateQueries({ queryKey: ["news-alerts"] });
    },
    onError: () => toast.error("Failed to delete alert. Please try again."),
  });

  // Stock-specific news
  const { data: stockNews } = useQuery({
    queryKey: ["stock-news", activeSignalTicker],
    queryFn: () => newsSignalApi.getNews(activeSignalTicker, 20),
    enabled: isAuthenticated && !!activeSignalTicker,
  });

  const handleSelectSignalTicker = (symbol: string) => {
    setSignalTicker(symbol);
    setActiveSignalTicker(symbol);
    signalMutation.mutate(symbol);
    compareMutation.mutate(symbol);
  };

  // Filter articles by search & category
  // Backend returns { news: [...] }, normalize to array
  const rawArticles: NewsArticle[] = Array.isArray(newsData)
    ? newsData
    : newsData?.articles ?? newsData?.news ?? [];
  const articles = rawArticles.filter((a: NewsArticle) => {
    const matchesSearch = !search ||
      a.title?.toLowerCase().includes(search.toLowerCase()) ||
      a.summary?.toLowerCase().includes(search.toLowerCase());
    return matchesSearch;
  });

  const signal = signalMutation.data || cachedSignal;
  const comparison = compareMutation.data;

  return (
    <AuthenticatedLayout titleKey="news.title">
        <div className="max-w-6xl mx-auto">
          {/* Header */}
          <PageHeader
            title={t("news.title")}
            subtitle="Market news with AI-powered signal discovery"
            actions={
              <AIProfessorButton concept="News Signals" context="stock news AI signal discovery and sentiment analysis" />
            }
          />

          {/* Market Quick Bar */}
          {marketOverview?.indices && (
            <div className="flex flex-wrap gap-3 mb-6">
              {Object.entries(marketOverview.indices).slice(0, 4).map(([name, data]: [string, any]) => (
                <div key={name} className="glass-card px-4 py-2 flex items-center gap-2 text-sm">
                  <span className="font-medium">{name}</span>
                  <span className={cn(
                    "font-bold",
                    (data.change_percent || 0) >= 0 ? "text-green-500" : "text-red-500"
                  )}>
                    {(data.change_percent || 0) >= 0 ? "+" : ""}{(data.change_percent || 0).toFixed(2)}%
                  </span>
                </div>
              ))}
            </div>
          )}

          {/* Tabs */}
          <div className="flex gap-1 glass-card p-1 mb-6 w-fit">
            {([
              { key: "news", label: "Market News", icon: Newspaper },
              { key: "signals", label: "AI Signals", icon: Lightning },
              { key: "alerts", label: "Alerts", icon: Bell },
            ] as const).map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className={cn(
                  "flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition",
                  tab === key ? "bg-background/80 shadow-sm text-foreground" : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Icon size={16} /> {label}
              </button>
            ))}
          </div>

          {/* === NEWS TAB === */}
          {tab === "news" && (
            <>
              <div className="flex flex-col md:flex-row gap-3 mb-6">
                <div className="relative flex-1">
                  <MagnifyingGlass size={18} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                  <input
                    type="text"
                    placeholder="Search news..."
                    className="glass-input w-full pl-10"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </div>
                <div className="flex gap-2 flex-wrap">
                  {CATEGORIES.map((c) => (
                    <button
                      key={c}
                      onClick={() => setCategory(c)}
                      className={cn(
                        "px-3 py-2 rounded-lg text-sm font-medium capitalize transition-colors min-h-[36px]",
                        category === c ? "btn-accent" : "glass-card hover:bg-muted/50"
                      )}
                    >
                      {c}
                    </button>
                  ))}
                </div>
              </div>

              {isLoading ? (
                <div className="flex items-center justify-center py-20">
                  <CircleNotch size={32} weight="bold" className="animate-spin text-primary" />
                </div>
              ) : articles.length === 0 ? (
                <div className="text-center py-20">
                  <Newspaper size={48} className="mx-auto text-muted-foreground/50 mb-4" />
                  <h3 className="font-heading font-semibold text-lg mb-1">No news found</h3>
                  <p className="text-muted-foreground text-sm">Try adjusting your search or check back later</p>
                </div>
              ) : (
                <div className="grid gap-4 stagger-in">
                  {articles.map((article: NewsArticle, i: number) => (
                    <NewsCard key={article.url || i} article={article} />
                  ))}
                </div>
              )}
            </>
          )}

          {/* === AI SIGNALS TAB === */}
          {tab === "signals" && (
            <div className="space-y-6">
              {/* Signal Search */}
              <div className="flex gap-2 items-end">
                <TickerSearch
                  onSelect={handleSelectSignalTicker}
                  value={signalTicker}
                  placeholder="Enter ticker (e.g. AAPL) or company name..."
                  showPopular={true}
                  showFilter={true}
                  className="flex-1 max-w-sm"
                />
                <button
                  onClick={() => signalTicker.trim() && handleSelectSignalTicker(signalTicker.trim().toUpperCase())}
                  disabled={signalMutation.isPending || !signalTicker.trim()}
                  className="btn-accent px-5 py-3 rounded-xl text-sm disabled:opacity-50 flex items-center gap-2 shrink-0"
                >
                  {signalMutation.isPending ? <CircleNotch size={16} className="animate-spin" /> : <Lightning size={16} />}
                  Generate Signal
                </button>
              </div>

              {/* Signal Results */}
              {signal && (
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                  {/* Signal Card */}
                  <div className="glass-card p-5 space-y-4">
                    <div className="flex items-center gap-3">
                      <Brain size={22} className="text-primary" />
                      <h3 className="font-semibold">AI Signal</h3>
                    </div>
                    <div className={cn("text-center py-4 rounded-xl border font-bold text-lg uppercase", SIGNAL_COLORS[signal.signal] || SIGNAL_COLORS.hold)}>
                      {signal.signal?.replace("_", " ")}
                    </div>
                    <div className="space-y-2">
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Confidence</span>
                        <span className="font-bold">{((signal.confidence || 0) * 100).toFixed(0)}%</span>
                      </div>
                      <div className="w-full bg-muted rounded-full h-2">
                        <div className="bg-primary h-2 rounded-full transition-all" style={{ width: `${(signal.confidence || 0) * 100}%` }} />
                      </div>
                    </div>
                  </div>

                  {/* Reasoning Card */}
                  <div className="glass-card p-5 lg:col-span-2 space-y-3">
                    <h3 className="font-semibold flex items-center gap-2">
                      <Target size={18} /> Analysis & Key Factors
                    </h3>
                    {signal.reasoning && (
                      <p className="text-sm text-muted-foreground leading-relaxed">{signal.reasoning}</p>
                    )}
                    {(signal.key_factors?.length ?? 0) > 0 && (
                      <div className="flex flex-wrap gap-2">
                        {signal.key_factors?.map((f, i) => {
                          const label = typeof f === "string" ? f : `${f.emoji ?? ""} ${f.factor}`.trim();
                          return (
                            <span key={i} className="glass-badge-purple">{label}</span>
                          );
                        })}
                      </div>
                    )}
                    {signal.analyzed_at && (
                      <p className="text-xs text-muted-foreground flex items-center gap-1">
                        <Clock size={12} /> Analyzed {new Date(signal.analyzed_at).toLocaleString()}
                      </p>
                    )}
                  </div>
                </div>
              )}

              {/* Sentiment Comparison */}
              {comparison && (
                <div className="glass-card p-5 space-y-3">
                  <h3 className="font-semibold flex items-center gap-2">
                    <Scales size={18} /> Sentiment Comparison
                  </h3>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-center">
                    <div className="glass-card p-4">
                      <p className="text-xs text-muted-foreground mb-1">News Sentiment</p>
                      <p className={cn("font-bold text-lg capitalize", SENTIMENT_TEXT_COLOR[comparison.news_sentiment || ""])}>
                        {comparison.news_sentiment || "N/A"}
                      </p>
                    </div>
                    <div className="glass-card p-4">
                      <p className="text-xs text-muted-foreground mb-1">AI Signal</p>
                      <p className="font-bold text-lg capitalize">{comparison.ai_signal?.replace("_", " ") || "N/A"}</p>
                    </div>
                    <div className={cn("rounded-xl p-4 border", comparison.alignment === "aligned" ? "bg-green-500/10 border-green-500/30" : comparison.alignment === "diverged" ? "bg-red-500/10 border-red-500/30" : "bg-amber-500/10 border-amber-500/30")}>
                      <p className="text-xs text-muted-foreground mb-1">Alignment</p>
                      <p className="font-bold text-lg capitalize">{comparison.alignment || "N/A"}</p>
                    </div>
                  </div>
                  {comparison.interpretation && (
                    <p className="text-sm text-muted-foreground">{comparison.interpretation}</p>
                  )}
                </div>
              )}

              {/* Stock-specific news */}
              {activeSignalTicker && (stockNews?.articles?.length ?? 0) > 0 && (
                <div className="space-y-3">
                  <h3 className="font-semibold flex items-center gap-2">
                    <Newspaper size={18} /> Recent News for {activeSignalTicker}
                  </h3>
                  <div className="grid gap-3 stagger-in">
                    {stockNews?.articles?.slice(0, 10).map((article: NewsArticle, i: number) => (
                      <NewsCard key={article.url || i} article={article} />
                    ))}
                  </div>
                </div>
              )}

              {!signal && !signalMutation.isPending && (
                <div className="text-center py-16">
                  <Lightning size={48} className="mx-auto text-muted-foreground/50 mb-4" />
                  <h3 className="font-heading font-semibold text-lg mb-1">AI Signal Discovery</h3>
                  <p className="text-muted-foreground text-sm max-w-md mx-auto">Enter a stock ticker above to generate an AI-powered trading signal based on recent news, sentiment, and market data.</p>
                </div>
              )}
            </div>
          )}

          {/* === ALERTS TAB === */}
          {tab === "alerts" && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold">Your Alerts</h3>
                <button
                  onClick={() => setShowAlertModal(true)}
                  className="btn-accent px-4 py-2 rounded-xl text-sm flex items-center gap-2"
                >
                  <BellRinging size={16} /> Create Alert
                </button>
              </div>

              {(alertsData?.alerts?.length ?? 0) > 0 ? (
                <div className="grid gap-3 stagger-in">
                  {alertsData?.alerts?.map((alert: NewsAlert) => (
                    <div key={alert.id} className="glass-card glass-table-row p-4 flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        <Bell size={18} className="text-primary" />
                        <div>
                          <span className="font-bold text-sm">{alert.ticker}</span>
                          <span className="text-xs text-muted-foreground ml-2 capitalize">{alert.alert_type?.replace("_", " ")}</span>
                        </div>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className={alert.is_active ? "glass-badge-green" : "glass-badge-muted"}>
                          {alert.is_active ? "Active" : "Inactive"}
                        </span>
                        <button onClick={() => setDeleteAlertTarget(alert.id)} className="p-2 rounded-lg text-muted-foreground hover:text-red-500 hover:bg-red-500/10" aria-label="Delete alert">
                          <Trash size={16} />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-center py-16">
                  <Bell size={48} className="mx-auto text-muted-foreground/50 mb-4" />
                  <h3 className="font-heading font-semibold text-lg mb-1">No alerts yet</h3>
                  <p className="text-muted-foreground text-sm">Create alerts to get notified about AI signal changes.</p>
                </div>
              )}
            </div>
          )}
        </div>

      {/* Alert Modal */}
      {showAlertModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => setShowAlertModal(false)}>
          <div ref={alertModalRef} role="dialog" aria-modal="true" aria-label="Create Alert" className="glass-card p-6 max-w-sm w-full space-y-4" onClick={(e) => e.stopPropagation()}>
            <h3 className="text-lg font-semibold">Create Alert</h3>
            <div>
              <TickerSearch
                onSelect={(sym) => setAlertTicker(sym)}
                value={alertTicker}
                label="Ticker"
                placeholder="AAPL"
                showPopular={false}
                showFilter={false}
                compact={true}
              />
            </div>
            <div>
              <label className="text-sm font-medium mb-1 block">Condition</label>
              <select value={alertCondition} onChange={(e) => setAlertCondition(e.target.value)} className="glass-input w-full">
                <option value="any_signal">Any Signal Change</option>
                <option value="strong_signal">Strong Signal (Buy or Sell)</option>
                <option value="divergence">Sentiment Divergence</option>
              </select>
            </div>
            <div className="flex gap-2">
              <button onClick={() => setShowAlertModal(false)} className="flex-1 py-2 rounded-xl glass-card text-sm font-medium hover:bg-muted/50">Cancel</button>
              <button
                onClick={() => createAlertMutation.mutate()}
                disabled={!alertTicker.trim() || createAlertMutation.isPending}
                className="flex-1 py-2 btn-accent rounded-xl text-sm disabled:opacity-50"
              >
                {createAlertMutation.isPending ? <CircleNotch size={14} className="animate-spin mx-auto" /> : "Create"}
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={deleteAlertTarget !== null}
        onConfirm={() => {
          if (deleteAlertTarget) deleteAlertMutation.mutate(deleteAlertTarget);
          setDeleteAlertTarget(null);
        }}
        onCancel={() => setDeleteAlertTarget(null)}
        title="Delete Alert"
        description="This alert will be permanently removed. You can always create a new one."
        confirmLabel="Delete"
        variant="danger"
        isPending={deleteAlertMutation.isPending}
      />
    </AuthenticatedLayout>
  );
}

function NewsCard({ article }: { article: NewsArticle }) {
  const sentiment = article.sentiment || article.ai_sentiment || "neutral";
  const SentimentIcon = SENTIMENT_ICON[sentiment] || Minus;
  const sentimentStyle = SENTIMENT_COLOR[sentiment] || SENTIMENT_COLOR.neutral;

  return (
    <article className="glass-card glass-card-hover p-5 transition-all">
      <div className="flex items-start gap-4">
        <div className={cn("flex-shrink-0 p-2.5 rounded-xl", sentimentStyle)}>
          <SentimentIcon size={20} weight="bold" />
        </div>

        <div className="flex-1 min-w-0">
          <a
            href={article.url || article.link || "#"}
            target="_blank"
            rel="noopener noreferrer"
            className="group"
          >
            <h3 className="font-semibold text-base leading-snug group-hover:text-primary transition-colors line-clamp-2">
              {article.title}
              <ArrowSquareOut size={14} weight="bold" className="inline ml-1 opacity-0 group-hover:opacity-100 transition-opacity" />
            </h3>
          </a>

          {article.summary && (
            <p className="text-sm text-muted-foreground mt-1 line-clamp-2">{article.summary}</p>
          )}

          <div className="flex items-center gap-3 mt-2 text-xs text-muted-foreground">
            {article.source && <span className="font-medium">{article.source}</span>}
            {article.published_at && (
              <span className="flex items-center gap-1">
                <Clock size={12} />
                {new Date(article.published_at).toLocaleDateString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}
              </span>
            )}
            {(article.symbols?.length ?? 0) > 0 && (
              <div className="flex gap-1">
                {article.symbols?.slice(0, 4).map((s: string) => (
                  <span key={s} className="px-1.5 py-0.5 bg-primary/10 text-primary rounded text-[10px] font-bold">{s}</span>
                ))}
              </div>
            )}
            {sentiment && sentiment !== "neutral" && (
              <span className={cn("uppercase", sentimentStyle)}>
                {sentiment}
              </span>
            )}
            {article.ai_confidence && (
              <span className="flex items-center gap-0.5">
                <Sparkle size={10} weight="fill" className="text-amber-500" />
                AI {(article.ai_confidence * 100).toFixed(0)}%
              </span>
            )}
            {article.relevance_score && (
              <span className="glass-badge-muted">
                Relevance: {(article.relevance_score * 100).toFixed(0)}%
              </span>
            )}
          </div>
        </div>
      </div>
    </article>
  );
}
