"use client";

// Strategy Detail Client Component
import { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  TrendUp,
  TrendDown,
  Shield,
  Clock,
  Target,
  ChartBar,
  Warning,
  CheckCircle,
  XCircle,
  BookOpen,
  Star,
  CurrencyDollar,
  Pulse,
  ArrowRight,
  Info,
  Lightning,
  ArrowSquareOut,
  GitFork,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import BacktestWidget from "@/components/BacktestWidget";
import { useAuthStore, customStrategyApi } from "@/lib/api";

interface Strategy {
  strategy_id: number;
  name: string;
  slug: string;
  category: string;
  sub_category?: string;
  description: string;
  detailed_description?: string;
  risk_level: string;
  time_horizon: string;
  best_market_condition: string;
  expected_annual_return: number;
  expected_volatility: number;
  expected_sharpe_ratio: number;
  expected_max_drawdown: number;
  expected_sortino_ratio?: number;
  minimum_capital: number;
  suitable_for_beginners: boolean;
  requires_active_management: boolean;
  rebalance_frequency?: string;
  tax_efficiency?: string;
  author?: string;
  source?: string;
  origin_paragraph?: string;
  factors?: string[];
  asset_classes?: string[];
  is_active: boolean;
}

interface AlignedStock {
  ticker: string;
  company_name: string;
  alignment_score: number;
  alignment_strength: string;
  reasons: string[];
  current_price?: number;
  change_percent?: number;
}

interface BookRecommendation {
  id: number;
  title: string;
  author: string;
  description?: string;
  cover_image_url?: string;
  amazon_affiliate_url?: string;
  amazon_asin?: string;
  display_order: number;
  click_count: number;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL || "https://api.strategy-investor.com";

function RiskBadge({ level }: { level: string }) {
  const config: Record<string, { color: string; label: string }> = {
    low: { color: "glass-badge-green", label: "Low Risk" },
    moderate: { color: "glass-badge-amber", label: "Moderate Risk" },
    high: { color: "glass-badge-amber", label: "High Risk" },
    very_high: { color: "glass-badge-red", label: "Very High Risk" },
  };
  const { color, label } = config[level] ?? config.moderate!;
  return (
    <span className={`px-3 py-1 rounded-full text-sm font-medium ${color}`}>
      {label}
    </span>
  );
}

function LocalMetricCard({
  label,
  value,
  subtext,
  icon: Icon,
  color = "text-foreground",
}: {
  label: string;
  value: string;
  subtext?: string;
  icon: React.ElementType;
  color?: string;
}) {
  return (
    <div className="glass-card p-4">
      <div className="flex items-center gap-2 text-muted-foreground mb-2">
        <Icon className="w-4 h-4" />
        <span className="text-sm">{label}</span>
      </div>
      <p className={`text-2xl font-bold ${color}`}>{value}</p>
      {subtext && <p className="text-xs text-muted-foreground mt-1">{subtext}</p>}
    </div>
  );
}

export default function StrategyDetailClient({ slug }: { slug: string }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const router = useRouter();
  const [strategy, setStrategy] = useState<Strategy | null>(null);
  const [alignedStocks, setAlignedStocks] = useState<AlignedStock[]>([]);
  const [alignedStocksLoading, setAlignedStocksLoading] = useState(false);
  const [books, setBooks] = useState<BookRecommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [forking, setForking] = useState(false);

  const handleFork = async () => {
    if (!strategy) return;
    setForking(true);
    try {
      const result = await customStrategyApi.forkStrategy(slug);
      toast.success(`Forked "${result.source_name}" as your custom strategy!`);
      router.push("/strategies/create");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || "Failed to fork strategy");
    } finally {
      setForking(false);
    }
  };

  useEffect(() => {
    async function fetchStrategy() {
      try {
        const res = await fetch(`${API_URL}/api/v1/strategies/${slug}`);
        if (!res.ok) throw new Error("Strategy not found");
        const raw = await res.json();

        // Normalize API response: the detail endpoint returns nested
        // fields (metrics, constraints, suitability) while the component
        // expects flat fields matching the list endpoint shape.
        const normalized: Strategy = {
          strategy_id: raw.strategy_id ?? raw.id ?? 0,
          name: raw.name,
          slug: raw.slug,
          category: raw.category,
          sub_category: raw.sub_category,
          description: raw.description,
          detailed_description: raw.detailed_description,
          risk_level: raw.risk_level,
          time_horizon: raw.time_horizon,
          best_market_condition: raw.best_market_condition,
          // Flat fields (list endpoint) or nested (detail endpoint)
          expected_annual_return: raw.expected_annual_return ?? raw.metrics?.expected_annual_return ?? 0,
          expected_volatility: raw.expected_volatility ?? raw.metrics?.expected_volatility ?? 0,
          expected_sharpe_ratio: raw.expected_sharpe_ratio ?? raw.metrics?.expected_sharpe_ratio ?? 0,
          expected_max_drawdown: raw.expected_max_drawdown ?? raw.metrics?.expected_max_drawdown ?? 0,
          expected_sortino_ratio: raw.expected_sortino_ratio ?? raw.metrics?.expected_sortino_ratio,
          minimum_capital: raw.minimum_capital ?? raw.constraints?.minimum_capital ?? 1000,
          suitable_for_beginners: raw.suitable_for_beginners ?? raw.suitability?.suitable_for_beginners ?? false,
          requires_active_management: raw.requires_active_management ?? raw.suitability?.requires_active_management ?? false,
          rebalance_frequency: raw.rebalance_frequency,
          tax_efficiency: raw.tax_efficiency ?? (raw.suitability?.tax_efficient ? "tax_efficient" : undefined),
          author: raw.author,
          source: raw.source,
          origin_paragraph: raw.origin_paragraph,
          factors: raw.factors,
          asset_classes: raw.asset_classes,
          is_active: raw.is_active ?? true,
        };

        setStrategy(normalized);
        setLoading(false);

        // Also fetch aligned stocks and books
        fetchAlignedStocks();
        fetchBooks(normalized.strategy_id);
      } catch (err) {
        console.error("Error fetching strategy:", err);
        setError("Unable to load this strategy. Please check your connection and try again.");
        setLoading(false);
      }
    }

    async function fetchAlignedStocks() {
      setAlignedStocksLoading(true);
      try {
        const res = await fetch(`${API_URL}/api/v1/strategies/${slug}/aligned-stocks?limit=10&min_alignment=50`);
        if (res.ok) {
          const data = await res.json();
          setAlignedStocks(data.aligned_stocks || []);
        }
      } catch (err) {
        console.error("Error fetching aligned stocks:", err);
      }
      setAlignedStocksLoading(false);
    }

    async function fetchBooks(strategyId: number) {
      try {
        const res = await fetch(`${API_URL}/api/v1/strategies/${strategyId}/books?strategy_type=system`);
        if (res.ok) {
          const data = await res.json();
          setBooks(data || []);
        }
      } catch (err) {
        console.error("Error fetching book recommendations:", err);
      }
    }

    if (slug) fetchStrategy();
  }, [slug]);

  async function handleBookClick(bookId: number) {
    if (!strategy) return;
    try {
      await fetch(`${API_URL}/api/v1/strategies/${strategy.strategy_id}/books/${bookId}/click`, {
        method: "POST",
      });
    } catch {
      // Silent fail for click tracking
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-background">
        <nav className="border-b border-border bg-background/95 backdrop-blur sticky top-0 z-50">
          <div className="container mx-auto px-4 h-16 flex items-center">
            <div className="h-6 w-48 shimmer rounded"></div>
          </div>
        </nav>
        <div className="container mx-auto px-4 py-12">
          <div className="max-w-4xl mx-auto">
            <div className="h-8 w-64 shimmer rounded mb-4"></div>
            <div className="h-4 w-full shimmer rounded mb-8"></div>
            <div className="grid md:grid-cols-4 gap-4 stagger-in">
              {[...Array(4)].map((_, i) => (
                <div key={i} className="h-24 shimmer rounded-xl"></div>
              ))}
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (error || !strategy) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <h1 className="text-2xl font-bold mb-4">Strategy Not Found</h1>
          <p className="text-muted-foreground mb-6">
            The strategy you&apos;re looking for doesn&apos;t exist or has been removed.
          </p>
          <Link href="/strategies" className="btn-accent">
            <ArrowLeft className="w-4 h-4 mr-2" />
            Back to Strategies
          </Link>
        </div>
      </div>
    );
  }

  const returnPct = (strategy.expected_annual_return * 100).toFixed(1);
  const volatilityPct = (strategy.expected_volatility * 100).toFixed(1);
  const drawdownPct = (strategy.expected_max_drawdown * 100).toFixed(1);
  const sharpePct = strategy.expected_sharpe_ratio.toFixed(2);

  return (
    <div className="min-h-screen bg-background">
      {/* Navigation */}
      <nav className="border-b border-border bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60 sticky top-0 z-50">
        <div className="container mx-auto px-4 h-16 flex items-center justify-between">
          <Link href="/" className="flex items-center space-x-2">
            <TrendUp className="h-8 w-8 text-primary" />
            <span className="font-bold text-xl">Strategy Investor</span>
          </Link>
          <div className="hidden md:flex items-center space-x-6">
            <Link href="/features" className="text-muted-foreground hover:text-foreground transition-colors">
              Features
            </Link>
            <Link href="/strategies" className="text-foreground font-medium">
              Strategies
            </Link>
            <Link href="/pricing" className="text-muted-foreground hover:text-foreground transition-colors">
              Pricing
            </Link>
          </div>
          <div className="flex items-center space-x-4">
            <Link href="/login" className="text-muted-foreground hover:text-foreground transition-colors">
              Log in
            </Link>
            <Link href="/register" className="btn-accent">
              Get Started
            </Link>
          </div>
        </div>
      </nav>

      {/* Breadcrumb */}
      <div className="border-b border-border">
        <div className="container mx-auto px-4 py-3">
          <nav className="flex items-center space-x-2 text-sm">
            <Link href="/" className="text-muted-foreground hover:text-foreground">
              Home
            </Link>
            <span className="text-muted-foreground">/</span>
            <Link href="/strategies" className="text-muted-foreground hover:text-foreground">
              Strategies
            </Link>
            <span className="text-muted-foreground">/</span>
            <span className="text-foreground">{strategy.name}</span>
          </nav>
        </div>
      </div>

      {/* Header */}
      <section className="py-8 bg-gradient-to-b from-primary/5 to-background">
        <div className="container mx-auto px-4">
          <div className="max-w-4xl mx-auto">
            <Link href="/strategies" className="inline-flex items-center text-muted-foreground hover:text-foreground mb-4">
              <ArrowLeft className="w-4 h-4 mr-2" />
              Back to Strategies
            </Link>

            <div className="flex flex-wrap items-start justify-between gap-4 mb-4">
              <div>
                <h1 className="text-3xl md:text-4xl font-bold mb-2">{strategy.name}</h1>
                <p className="text-muted-foreground capitalize">
                  {strategy.category.replace("_", " ")}
                  {strategy.sub_category && ` • ${strategy.sub_category}`}
                </p>
              </div>
              <div className="flex items-center gap-3">
                {isAuthenticated && (
                  <button
                    onClick={handleFork}
                    disabled={forking}
                    className="flex items-center gap-2 rounded-lg bg-primary/20 text-primary px-4 py-2 text-sm font-medium hover:bg-primary/30 transition-colors disabled:opacity-50"
                    data-testid="fork-strategy-btn"
                  >
                    {forking ? (
                      <span className="flex items-center gap-2">
                        <span className="animate-spin h-4 w-4 border-2 border-primary border-t-transparent rounded-full" />
                        Forking...
                      </span>
                    ) : (
                      <>
                        <GitFork className="w-4 h-4" /> Fork Strategy
                      </>
                    )}
                  </button>
                )}
                <RiskBadge level={strategy.risk_level ?? "moderate"} />
              </div>
            </div>

            <p className="text-lg text-muted-foreground mb-6">{strategy.description}</p>

            {/* Quick tags */}
            <div className="flex flex-wrap gap-2">
              <span className="glass-badge-muted flex items-center gap-1">
                <Clock className="w-3 h-3" />
                {strategy.time_horizon.replace("_", " ")}
              </span>
              {strategy.suitable_for_beginners && (
                <span className="glass-badge-green flex items-center gap-1">
                  <Star className="w-3 h-3" />
                  Beginner Friendly
                </span>
              )}
              {strategy.requires_active_management && (
                <span className="glass-badge-amber flex items-center gap-1">
                  <Pulse className="w-3 h-3" />
                  Active Management Required
                </span>
              )}
              <span className="glass-badge-muted flex items-center gap-1">
                <CurrencyDollar className="w-3 h-3" />
                Min ${strategy.minimum_capital?.toLocaleString() || "1,000"}
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* Key Metrics */}
      <section className="py-8">
        <div className="container mx-auto px-4">
          <div className="max-w-4xl mx-auto">
            <h2 className="text-xl font-semibold mb-4">Key Metrics</h2>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 stagger-in">
              <LocalMetricCard
                label="Expected Annual Return"
                value={`${returnPct}%`}
                subtext="Based on historical backtests"
                icon={TrendUp}
                color="text-green-600"
              />
              <LocalMetricCard
                label="Expected Volatility"
                value={`${volatilityPct}%`}
                subtext="Annualized standard deviation"
                icon={Pulse}
                color="text-blue-600"
              />
              <LocalMetricCard
                label="Max Drawdown"
                value={`${drawdownPct}%`}
                subtext="Worst peak-to-trough decline"
                icon={TrendDown}
                color="text-red-600"
              />
              <LocalMetricCard
                label="Sharpe Ratio"
                value={sharpePct}
                subtext="Risk-adjusted return"
                icon={ChartBar}
                color="text-purple-600"
              />
            </div>
          </div>
        </div>
      </section>

      {/* Strategy Details */}
      <section className="py-8 border-t border-border">
        <div className="container mx-auto px-4">
          <div className="max-w-4xl mx-auto">
            <div className="grid md:grid-cols-2 gap-8">
              {/* Left Column */}
              <div>
                <h2 className="text-xl font-semibold mb-4">Strategy Overview</h2>
                <div className="glass-card p-6">
                  {strategy.detailed_description ? (
                    <p className="text-muted-foreground whitespace-pre-line">
                      {strategy.detailed_description}
                    </p>
                  ) : (
                    <p className="text-muted-foreground">{strategy.description}</p>
                  )}

                  {strategy.origin_paragraph && (
                    <div className="mt-4 pt-4 border-t">
                      <h4 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider mb-2">
                        Origin &amp; History
                      </h4>
                      <p className="text-sm text-muted-foreground leading-relaxed">
                        {strategy.origin_paragraph}
                      </p>
                    </div>
                  )}

                  {strategy.author && (
                    <div className={strategy.origin_paragraph ? "mt-3" : "mt-4 pt-4 border-t"}>
                      <p className="text-sm text-muted-foreground">
                        <BookOpen className="w-4 h-4 inline mr-1" />
                        Originally developed by <strong>{strategy.author}</strong>
                      </p>
                    </div>
                  )}

                  {strategy.source && (
                    <p className="text-sm text-muted-foreground mt-2">
                      Source: {strategy.source}
                    </p>
                  )}
                </div>

                {/* Suitability */}
                <h3 className="text-lg font-semibold mt-6 mb-3">Suitability</h3>
                <div className="glass-card p-6 space-y-3">
                  <div className="flex items-center gap-3">
                    {strategy.suitable_for_beginners ? (
                      <CheckCircle className="w-5 h-5 text-green-500" />
                    ) : (
                      <XCircle className="w-5 h-5 text-red-500" />
                    )}
                    <span>
                      {strategy.suitable_for_beginners
                        ? "Suitable for beginners"
                        : "Recommended for experienced investors"}
                    </span>
                  </div>
                  <div className="flex items-center gap-3">
                    {strategy.requires_active_management ? (
                      <Warning className="w-5 h-5 text-orange-500" />
                    ) : (
                      <CheckCircle className="w-5 h-5 text-green-500" />
                    )}
                    <span>
                      {strategy.requires_active_management
                        ? "Requires active management and monitoring"
                        : "Passive, low-maintenance approach"}
                    </span>
                  </div>
                  <div className="flex items-center gap-3">
                    <Target className="w-5 h-5 text-blue-500" />
                    <span>
                      Best in {strategy.best_market_condition?.replace("_", " ") || "all"} market conditions
                    </span>
                  </div>
                </div>
              </div>

              {/* Right Column */}
              <div>
                <h2 className="text-xl font-semibold mb-4">Strategy Parameters</h2>
                <div className="glass-card p-6">
                  <dl className="space-y-4">
                    <div className="flex justify-between">
                      <dt className="text-muted-foreground">Category</dt>
                      <dd className="font-medium capitalize">{strategy.category.replace("_", " ")}</dd>
                    </div>
                    {strategy.sub_category && (
                      <div className="flex justify-between">
                        <dt className="text-muted-foreground">Sub-Category</dt>
                        <dd className="font-medium">{strategy.sub_category}</dd>
                      </div>
                    )}
                    <div className="flex justify-between">
                      <dt className="text-muted-foreground">Risk Level</dt>
                      <dd className="font-medium capitalize">{strategy.risk_level.replace("_", " ")}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-muted-foreground">Time Horizon</dt>
                      <dd className="font-medium capitalize">{strategy.time_horizon.replace("_", " ")}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-muted-foreground">Minimum Capital</dt>
                      <dd className="font-medium">${strategy.minimum_capital?.toLocaleString() || "1,000"}</dd>
                    </div>
                    {strategy.rebalance_frequency && (
                      <div className="flex justify-between">
                        <dt className="text-muted-foreground">Rebalance Frequency</dt>
                        <dd className="font-medium capitalize">{strategy.rebalance_frequency}</dd>
                      </div>
                    )}
                    {strategy.tax_efficiency && (
                      <div className="flex justify-between">
                        <dt className="text-muted-foreground">Tax Efficiency</dt>
                        <dd className="font-medium capitalize">{strategy.tax_efficiency}</dd>
                      </div>
                    )}
                  </dl>
                </div>

                {/* Risk Profile */}
                <h3 className="text-lg font-semibold mt-6 mb-3">Risk Profile</h3>
                <div className="glass-card p-6">
                  <div className="mb-4">
                    <div className="flex justify-between text-sm mb-1">
                      <span className="text-muted-foreground">Risk Level</span>
                      <span className="capitalize">{strategy.risk_level.replace("_", " ")}</span>
                    </div>
                    <div className="h-2 bg-muted rounded-full overflow-hidden">
                      <div
                        className={`h-full ${
                          strategy.risk_level === "low"
                            ? "w-1/4 bg-green-500"
                            : strategy.risk_level === "moderate"
                            ? "w-2/4 bg-yellow-500"
                            : strategy.risk_level === "high"
                            ? "w-3/4 bg-orange-500"
                            : "w-full bg-red-500"
                        }`}
                      />
                    </div>
                  </div>
                  <div className="flex items-start gap-2 p-3 bg-muted/50 rounded-lg">
                    <Info className="w-4 h-4 text-muted-foreground mt-0.5" />
                    <p className="text-sm text-muted-foreground">
                      This strategy has {strategy.risk_level === "low" ? "lower" : strategy.risk_level === "moderate" ? "moderate" : "higher"} risk.
                      Consider your risk tolerance before investing.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Aligned Stocks Section */}
      <section className="py-12 bg-muted/30">
        <div className="container mx-auto px-4">
          <div className="max-w-4xl mx-auto">
            <div className="flex items-center gap-3 mb-6">
              <Lightning className="w-6 h-6 text-primary" />
              <h2 className="text-2xl font-bold">Aligned Stocks</h2>
            </div>
            <p className="text-muted-foreground mb-6">
              These S&P 500 stocks have been analyzed and found to align well with this strategy&apos;s criteria.
            </p>

            {alignedStocksLoading ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 stagger-in">
                {[...Array(4)].map((_, i) => (
                  <div key={i} className="glass-card p-4">
                    <div className="flex justify-between items-center">
                      <div>
                        <div className="h-5 w-16 shimmer rounded mb-2"></div>
                        <div className="h-4 w-32 shimmer rounded"></div>
                      </div>
                      <div className="h-8 w-16 shimmer rounded"></div>
                    </div>
                  </div>
                ))}
              </div>
            ) : alignedStocks.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 stagger-in">
                {alignedStocks.map((stock) => (
                  <div key={stock.ticker} className="glass-card glass-card-hover p-4 transition-shadow">
                    <div className="flex justify-between items-start">
                      <div className="flex-1">
                        <div className="flex items-center gap-2 mb-1">
                          <span className="font-bold text-lg">{stock.ticker}</span>
                          <span className={`text-xs px-2 py-0.5 rounded-full ${
                            stock.alignment_strength === 'strong'
                              ? 'glass-badge-green'
                              : stock.alignment_strength === 'moderate'
                              ? 'glass-badge-amber'
                              : 'glass-badge-purple'
                          }`}>
                            {stock.alignment_strength}
                          </span>
                        </div>
                        <p className="text-sm text-muted-foreground line-clamp-1">
                          {stock.company_name}
                        </p>
                        {stock.reasons && stock.reasons.length > 0 && (
                          <p className="text-xs text-muted-foreground mt-2 line-clamp-2">
                            {stock.reasons.slice(0, 2).join(" • ")}
                          </p>
                        )}
                      </div>
                      <div className="text-right ml-4">
                        <div className="text-lg font-semibold text-primary">
                          {stock.alignment_score.toFixed(0)}%
                        </div>
                        <div className="text-xs text-muted-foreground">alignment</div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="glass-card p-8 text-center">
                <Target className="w-12 h-12 mx-auto text-muted-foreground mb-4" />
                <h3 className="font-medium mb-2">No Aligned Stocks Yet</h3>
                <p className="text-sm text-muted-foreground">
                  Stock alignment analysis is updated weekly. Check back soon for matching stocks.
                </p>
              </div>
            )}

            {alignedStocks.length > 0 && !isAuthenticated && (
              <div className="mt-4 text-center">
                <Link
                  href="/register"
                  className="text-primary hover:underline text-sm inline-flex items-center gap-1"
                >
                  Sign in to see full analysis and trade recommendations
                  <ArrowRight className="w-4 h-4" />
                </Link>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Backtest Widget */}
      <section className="py-8 border-t border-border">
        <div className="container mx-auto px-4">
          <div className="max-w-4xl mx-auto">
            <BacktestWidget
              strategyId={strategy.slug}
              strategyName={strategy.name}
            />
          </div>
        </div>
      </section>

      {/* Book Recommendations */}
      {books.length > 0 && (
        <section className="py-12 border-t border-border bg-muted/30">
          <div className="container mx-auto px-4">
            <div className="max-w-4xl mx-auto">
              <div className="flex items-center gap-3 mb-6">
                <BookOpen className="w-6 h-6 text-primary" />
                <h2 className="text-2xl font-bold">Recommended Reading</h2>
              </div>
              <p className="text-muted-foreground mb-8">
                Deepen your understanding of this strategy with these hand-picked books.
              </p>
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6 stagger-in">
                {books.map((book) => (
                  <div key={book.id} className="glass-card p-0 overflow-hidden flex flex-col">
                    {book.cover_image_url && (
                      <div className="bg-muted/30 flex items-center justify-center h-48 overflow-hidden">
                        <img
                          src={book.cover_image_url}
                          alt={`Cover of ${book.title}`}
                          className="h-full w-auto object-contain"
                          loading="lazy"
                        />
                      </div>
                    )}
                    {!book.cover_image_url && (
                      <div className="bg-muted/30 flex items-center justify-center h-48">
                        <BookOpen className="w-12 h-12 text-muted-foreground" />
                      </div>
                    )}
                    <div className="p-4 flex flex-col flex-1">
                      <h3 className="font-semibold text-base mb-1 line-clamp-2">{book.title}</h3>
                      <p className="text-sm text-muted-foreground mb-2">by {book.author}</p>
                      {book.description && (
                        <p className="text-sm text-muted-foreground mb-4 line-clamp-3 flex-1">
                          {book.description}
                        </p>
                      )}
                      {book.amazon_affiliate_url && (
                        <a
                          href={book.amazon_affiliate_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={() => handleBookClick(book.id)}
                          className="mt-auto btn-accent inline-flex items-center justify-center gap-2 text-sm"
                        >
                          View on Amazon
                          <ArrowSquareOut className="w-4 h-4" />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
              <p className="text-xs text-muted-foreground mt-4">
                As an Amazon Associate, we may earn from qualifying purchases. This does not affect our recommendations.
              </p>
            </div>
          </div>
        </section>
      )}

      {/* CTA */}
      <section className="py-16 bg-primary text-primary-foreground">
        <div className="container mx-auto px-4">
          <div className="max-w-3xl mx-auto text-center">
            <h2 className="text-3xl font-bold mb-4">
              Ready to Implement This Strategy?
            </h2>
            <p className="text-xl opacity-90 mb-8">
              Sign up for Strategy Investor to get personalized portfolio recommendations,
              automated rebalancing, and real-time market insights.
            </p>
            <div className="flex flex-col sm:flex-row gap-4 justify-center">
              <Link
                href="/register"
                className="btn bg-white text-primary hover:bg-white/90 text-lg px-8 py-3"
              >
                Start Free Trial
                <ArrowRight className="ml-2 h-5 w-5 inline" />
              </Link>
              <Link
                href="/strategies"
                className="btn bg-muted/40 hover:bg-muted/60 text-lg px-8 py-3"
              >
                Explore More Strategies
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Disclaimer */}
      <section className="py-8 bg-muted/50">
        <div className="container mx-auto px-4">
          <div className="max-w-4xl mx-auto">
            <div className="flex items-start gap-3 text-sm text-muted-foreground">
              <Warning className="w-5 h-5 mt-0.5 shrink-0" />
              <div>
                <p className="font-medium mb-1">Investment Disclaimer</p>
                <p>
                  Past performance is not indicative of future results. The expected returns and metrics shown
                  are based on historical backtests and model projections. Actual results may vary significantly.
                  This is not financial advice. Please consult with a qualified financial advisor before making
                  investment decisions.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-border py-8">
        <div className="container mx-auto px-4 text-center text-sm text-muted-foreground">
          <p>© {new Date().getFullYear()} Strategy Investor. All rights reserved.</p>
          <p className="mt-2">
            Investment information provided is for educational purposes only and does not constitute financial advice.
            Past performance is not indicative of future results.
          </p>
        </div>
      </footer>
    </div>
  );
}
