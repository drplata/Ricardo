"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import {
  MagnifyingGlass,
  Funnel,
  TrendUp,
  ArrowRight,
  Shield,
  Sparkle,
  Target,
  Clock,
  ChartBar,
  CaretDown,
  Star,
  BookOpen,
  Lightning,
  Warning,
} from "@phosphor-icons/react";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { PageHeader } from "@/components/ui/GlassCard";
import { strategyApi } from "@/lib/api";
import { StrategyResponse } from "@/types/api";
import { useTranslation } from "@/lib/i18n";

type Strategy = StrategyResponse;

const CATEGORIES = [
  { value: "all", label: "All Categories", icon: ChartBar },
  { value: "value", label: "Value Investing", icon: Target },
  { value: "growth", label: "Growth", icon: TrendUp },
  { value: "momentum", label: "Momentum", icon: Lightning },
  { value: "income", label: "Income/Dividend", icon: Star },
  { value: "quality", label: "Quality", icon: Shield },
  { value: "volatility", label: "Volatility", icon: Warning },
  { value: "quantitative", label: "Quantitative", icon: ChartBar },
  { value: "multi_factor", label: "Multi-Factor", icon: Sparkle },
  { value: "thematic", label: "Thematic", icon: BookOpen },
  { value: "esg", label: "ESG", icon: Shield },
];

const RISK_LEVELS = [
  { value: "all", label: "All Risk Levels", color: "bg-muted-foreground" },
  { value: "low", label: "Low Risk", color: "bg-green-500" },
  { value: "moderate", label: "Moderate Risk", color: "bg-yellow-500" },
  { value: "high", label: "High Risk", color: "bg-orange-500" },
  { value: "very_high", label: "Very High Risk", color: "bg-red-500" },
];

const TIME_HORIZONS = [
  { value: "all", label: "All Horizons" },
  { value: "short_term", label: "Short Term (< 1 year)" },
  { value: "medium_term", label: "Medium Term (1-3 years)" },
  { value: "long_term", label: "Long Term (3+ years)" },
];

function RiskBadge({ level }: { level: string }) {
  const colors: Record<string, string> = {
    low: "glass-badge-green",
    moderate: "glass-badge-amber",
    high: "glass-badge-red",
    very_high: "glass-badge-red",
  };
  return (
    <span className={`glass-badge ${colors[level ?? "moderate"] || colors.moderate} px-2 py-1 rounded-full text-xs font-medium`}>
      {(level ?? "moderate").replace("_", " ").toUpperCase()}
    </span>
  );
}

function StrategyCard({ strategy }: { strategy: Strategy }) {
  const returnPct = ((strategy.expected_annual_return ?? 0) * 100).toFixed(1);
  const volatilityPct = ((strategy.expected_volatility ?? 0) * 100).toFixed(1);
  const drawdownPct = ((strategy.expected_max_drawdown ?? 0) * 100).toFixed(1);

  return (
    <div className="glass-card glass-card-hover p-6 rounded-2xl transition-all duration-300 group">
      <div className="flex justify-between items-start mb-4">
        <div>
          <h3 className="text-lg font-semibold group-hover:text-primary transition-colors">
            {strategy.name}
          </h3>
          <p className="text-sm text-muted-foreground capitalize">
            {(strategy.category || "uncategorized").replace("_", " ")}
            {strategy.sub_category && ` • ${strategy.sub_category}`}
          </p>
        </div>
        <RiskBadge level={strategy.risk_level ?? "moderate"} />
      </div>

      <p className="text-muted-foreground text-sm mb-4 line-clamp-2">
        {strategy.description}
      </p>

      <div className="grid grid-cols-3 gap-4 mb-4 text-center">
        <div>
          <p className="text-2xl font-bold text-green-600">{returnPct}%</p>
          <p className="text-xs text-muted-foreground">Expected Return<AIProfessorButton concept="Expected Annual Return" context="The anticipated yearly percentage gain from an investment strategy" size="sm" /></p>
        </div>
        <div>
          <p className="text-2xl font-bold text-blue-600">{volatilityPct}%</p>
          <p className="text-xs text-muted-foreground">Volatility<AIProfessorButton concept="Volatility" context="A measure of how much a strategy's returns fluctuate over time" size="sm" /></p>
        </div>
        <div>
          <p className="text-2xl font-bold text-red-600">{drawdownPct}%</p>
          <p className="text-xs text-muted-foreground">Max Drawdown<AIProfessorButton concept="Maximum Drawdown" context="The largest peak-to-trough decline in portfolio value" size="sm" /></p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 mb-4">
        <span className="glass-badge glass-badge-muted px-2 py-1 rounded text-xs">
          <Clock size={12} weight="regular" className="inline mr-1" />
          {(strategy.time_horizon ?? "").replace("_", " ")}
        </span>
        {strategy.region && (
          <span className="glass-badge glass-badge-purple px-2 py-1 rounded text-xs">
            🌍 {strategy.region}
          </span>
        )}
        {strategy.suitable_for_beginners && (
          <span className="glass-badge glass-badge-green px-2 py-1 rounded text-xs">
            <Star size={12} weight="fill" className="inline mr-1" />
            Beginner Friendly
          </span>
        )}
        <span className="glass-badge glass-badge-muted px-2 py-1 rounded text-xs">
          Min ${strategy.minimum_capital?.toLocaleString() || "1,000"}
        </span>
      </div>

      <Link
        href={`/strategies/${strategy.slug}`}
        className="btn-accent w-full text-center transition-colors"
      >
        View Strategy
        <ArrowRight size={16} className="ml-2 inline" />
      </Link>
    </div>
  );
}

export default function StrategiesPage() {
  const { t } = useTranslation();
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [filteredStrategies, setFilteredStrategies] = useState<Strategy[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("all");
  const [selectedRisk, setSelectedRisk] = useState("all");
  const [selectedHorizon, setSelectedHorizon] = useState("all");
  const [beginnerOnly, setBeginnerOnly] = useState(false);
  const [sortBy, setSortBy] = useState<"name" | "return" | "risk" | "sharpe">("name");

  // Fetch strategies from API
  useEffect(() => {
    async function fetchStrategies() {
      try {
        const data = await strategyApi.list();
        setStrategies(data.strategies || data);
        setLoading(false);
      } catch (err) {
        console.error("Error fetching strategies:", err);
        setError("Unable to load strategies. Please try again.");
        setLoading(false);
      }
    }
    fetchStrategies();
  }, []);

  // Filter and sort strategies
  useEffect(() => {
    let result = [...strategies];

    // Search filter
    if (searchQuery) {
      const query = searchQuery.toLowerCase();
      result = result.filter(
        (s) =>
          s.name.toLowerCase().includes(query) ||
          (s.description || "").toLowerCase().includes(query) ||
          (s.category || "").toLowerCase().includes(query)
      );
    }

    // Category filter
    if (selectedCategory !== "all") {
      result = result.filter((s) => (s.category || "").toLowerCase() === selectedCategory);
    }

    // Risk filter
    if (selectedRisk !== "all") {
      result = result.filter((s) => (s.risk_level || "").toLowerCase() === selectedRisk);
    }

    // Time horizon filter
    if (selectedHorizon !== "all") {
      result = result.filter((s) => (s.time_horizon || "").toLowerCase() === selectedHorizon);
    }

    // Beginner filter
    if (beginnerOnly) {
      result = result.filter((s) => s.suitable_for_beginners);
    }

    // Sort
    result.sort((a, b) => {
      switch (sortBy) {
        case "return":
          return (b.expected_annual_return ?? 0) - (a.expected_annual_return ?? 0);
        case "risk":
          const riskOrder = { low: 1, moderate: 2, high: 3, very_high: 4 };
          return (riskOrder[a.risk_level as keyof typeof riskOrder] || 2) -
                 (riskOrder[b.risk_level as keyof typeof riskOrder] || 2);
        case "sharpe":
          return (b.expected_sharpe_ratio ?? 0) - (a.expected_sharpe_ratio ?? 0);
        default:
          return a.name.localeCompare(b.name);
      }
    });

    setFilteredStrategies(result);
  }, [strategies, searchQuery, selectedCategory, selectedRisk, selectedHorizon, beginnerOnly, sortBy]);

  return (
    <AuthenticatedLayout titleKey="strategies.title">
    <div className="min-h-screen bg-background">
      {/* Navigation */}
      <nav className="border-b border-border/50 glass-card sticky top-0 z-50">
        <div className="container mx-auto px-4 h-16 flex items-center justify-between">
          <Link href="/" className="flex items-center space-x-2">
            <TrendUp size={32} weight="bold" className="text-primary" />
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

      {/* Hero */}
      <section className="py-12">
        <div className="container mx-auto px-4">
          <div className="text-center max-w-3xl mx-auto">
            <PageHeader
              title={t("strategies.title")}
              subtitle="Explore our professionally designed investment strategies. From value investing to momentum trading, find the perfect approach for your goals."
              className="justify-center text-center [&>div]:text-center [&_h1]:text-4xl [&_h1]:md:text-5xl"
            />

            {/* Search */}
            <div className="relative max-w-xl mx-auto mt-8">
              <MagnifyingGlass size={20} className="absolute left-4 top-1/2 -translate-y-1/2 text-muted-foreground" />
              <input
                type="text"
                placeholder="Search strategies..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="glass-input w-full pl-12 pr-4 py-3 rounded-lg"
                aria-label="Search strategies"
              />
            </div>
          </div>
        </div>
      </section>

      {/* Filters */}
      <section className="py-6 border-b border-border/50">
        <div className="container mx-auto px-4">
          <div className="flex flex-wrap items-center gap-4">
            <div className="flex items-center gap-2">
              <Funnel size={16} className="text-muted-foreground" />
              <span className="text-sm font-medium">Filters:</span>
            </div>

            {/* Category */}
            <select
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value)}
              className="glass-input px-3 py-2 rounded-lg text-sm"
              aria-label="Filter by category"
            >
              {CATEGORIES.map((cat) => (
                <option key={cat.value} value={cat.value}>
                  {cat.label}
                </option>
              ))}
            </select>

            {/* Risk Level */}
            <select
              value={selectedRisk}
              onChange={(e) => setSelectedRisk(e.target.value)}
              className="glass-input px-3 py-2 rounded-lg text-sm"
              aria-label="Filter by risk level"
            >
              {RISK_LEVELS.map((risk) => (
                <option key={risk.value} value={risk.value}>
                  {risk.label}
                </option>
              ))}
            </select>

            {/* Time Horizon */}
            <select
              value={selectedHorizon}
              onChange={(e) => setSelectedHorizon(e.target.value)}
              className="glass-input px-3 py-2 rounded-lg text-sm"
              aria-label="Filter by time horizon"
            >
              {TIME_HORIZONS.map((h) => (
                <option key={h.value} value={h.value}>
                  {h.label}
                </option>
              ))}
            </select>

            {/* Beginner Toggle */}
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={beginnerOnly}
                onChange={(e) => setBeginnerOnly(e.target.checked)}
                className="rounded border-border"
              />
              <span className="text-sm">Beginner Friendly</span>
            </label>

            <div className="ml-auto flex items-center gap-2">
              <span className="text-sm text-muted-foreground">Sort by:</span>
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
                className="glass-input px-3 py-2 rounded-lg text-sm"
                aria-label="Sort strategies by"
              >
                <option value="name">Name</option>
                <option value="return">Expected Return</option>
                <option value="risk">Risk Level</option>
                <option value="sharpe">Sharpe Ratio</option>
              </select>
            </div>
          </div>
        </div>
      </section>

      {/* Results */}
      <section className="py-12">
        <div className="container mx-auto px-4">
          <div className="flex items-center justify-between mb-6">
            <p className="text-muted-foreground">
              Showing <strong>{filteredStrategies.length}</strong> strategies
            </p>
          </div>

          {loading ? (
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6 stagger-in">
              {[...Array(6)].map((_, i) => (
                <div key={i} className="glass-card p-6 rounded-2xl animate-pulse">
                  <div className="h-6 shimmer rounded w-3/4 mb-4"></div>
                  <div className="h-4 shimmer rounded w-1/2 mb-4"></div>
                  <div className="h-20 shimmer rounded mb-4"></div>
                  <div className="h-10 shimmer rounded"></div>
                </div>
              ))}
            </div>
          ) : error ? (
            <div className="glass-card p-12 rounded-2xl text-center">
              <Warning size={48} className="mx-auto mb-4 text-destructive opacity-70" />
              <h3 className="text-lg font-semibold mb-2">Failed to load strategies</h3>
              <p className="text-muted-foreground mb-6">{error}</p>
              <button
                onClick={() => { setError(null); setLoading(true); window.location.reload(); }}
                className="btn-accent"
              >
                Try Again
              </button>
            </div>
          ) : filteredStrategies.length === 0 ? (
            <div className="text-center py-12">
              <p className="text-muted-foreground text-lg">No strategies match your filters.</p>
              <button
                onClick={() => {
                  setSearchQuery("");
                  setSelectedCategory("all");
                  setSelectedRisk("all");
                  setSelectedHorizon("all");
                  setBeginnerOnly(false);
                }}
                className="btn-outline mt-4"
              >
                Clear Filters
              </button>
            </div>
          ) : (
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6 stagger-in">
              {filteredStrategies.map((strategy) => (
                <StrategyCard key={strategy.strategy_id || strategy.slug} strategy={strategy} />
              ))}
            </div>
          )}
        </div>
      </section>

      {/* CTA */}
      <section className="py-16">
        <div className="container mx-auto px-4">
          <div className="glass-card rounded-2xl p-12 text-center bg-gradient-to-br from-primary/10 to-primary/5">
            <h2 className="text-3xl font-bold mb-4 text-foreground">Ready to Start Investing?</h2>
            <p className="text-xl text-muted-foreground mb-8">
              Get personalized strategy recommendations based on your goals.
            </p>
            <Link href="/register" className="btn-accent text-lg px-8 py-3 inline-flex items-center">
              Start Free Trial
              <ArrowRight size={20} className="ml-2 inline" />
            </Link>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-border/50 py-8">
        <div className="container mx-auto px-4 text-center text-sm text-muted-foreground">
          <p>© {new Date().getFullYear()} Strategy Investor. All rights reserved.</p>
          <p className="mt-2">
            Investment information provided is for educational purposes only and does not constitute financial advice.
            Past performance is not indicative of future results.
          </p>
        </div>
      </footer>
    </div>
    </AuthenticatedLayout>
  );
}
