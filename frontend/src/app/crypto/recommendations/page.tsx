"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import {
  ArrowLeft,
  ChartPie,
  CircleNotch,
  Coins,
  CurrencyBtc,
  Info,
  Scales,
  ShieldCheck,
  TrendUp,
  WarningCircle,
} from "@phosphor-icons/react";
import { cryptoApi } from "@/lib/api";
import { AuthGuard } from "@/components/AuthGuard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { formatCurrency, cn, safeNum } from "@/lib/utils";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { PageHeader, SectionHeader } from "@/components/ui/GlassCard";
import type { CryptoRecommendation, CryptoRecommendationsResponse } from "@/types/api";

/* ── Risk-tolerance presets ────────────────────────────────────────────── */

const RISK_PROFILES = [
  {
    value: "conservative",
    label: "Conservative",
    icon: ShieldCheck,
    description: "Heavy BTC/ETH with stablecoins. Lower volatility, steadier growth.",
    color: "text-blue-500",
    border: "border-blue-500/40 bg-blue-500/5",
  },
  {
    value: "moderate",
    label: "Moderate",
    icon: Scales,
    label2: "(Recommended)",
    description: "Balanced across large-caps with some altcoin exposure.",
    color: "text-primary",
    border: "border-primary/40 bg-primary/5",
  },
  {
    value: "aggressive",
    label: "Aggressive",
    icon: TrendUp,
    description: "Higher altcoin allocation. More risk, more potential upside.",
    color: "text-orange-500",
    border: "border-orange-500/40 bg-orange-500/5",
  },
] as const;

const PRESET_AMOUNTS = [1000, 5000, 10000, 25000, 50000, 100000];

/* ── Allocation bar colours per symbol ────────────────────────────────── */

const SYMBOL_COLORS: Record<string, string> = {
  BTC: "bg-amber-500",
  ETH: "bg-indigo-500",
  SOL: "bg-violet-500",
  LINK: "bg-blue-400",
  AVAX: "bg-red-500",
  ARB: "bg-sky-400",
  UNI: "bg-pink-500",
  AAVE: "bg-purple-500",
  USDC: "bg-emerald-500",
};

function symbolColor(symbol: string): string {
  return SYMBOL_COLORS[symbol] ?? "bg-muted-foreground";
}

/* ── Main page ────────────────────────────────────────────────────────── */

export default function CryptoRecommendationsPage() {
  return (
    <AuthGuard>
      <RecommendationsContent />
    </AuthGuard>
  );
}

function RecommendationsContent() {
  const [riskTolerance, setRiskTolerance] = useState("moderate");
  const [amount, setAmount] = useState<string>("10000");
  const [result, setResult] = useState<CryptoRecommendationsResponse | null>(null);

  const mutation = useMutation({
    mutationFn: () => cryptoApi.recommendations(riskTolerance, safeNum(amount, 10000)),
    onSuccess: (data) => setResult(data),
  });

  const parsedAmount = safeNum(amount);
  const canSubmit = parsedAmount > 0 && !mutation.isPending;

  return (
    <AuthenticatedLayout titleKey="crypto.title">
      <div className="min-h-screen bg-background">
        {/* Header */}
        <header className="border-b border-border/50 bg-background/60 backdrop-blur-xl sticky top-0 z-40">
          <div className="container mx-auto px-4 h-16 flex items-center justify-between">
            <div className="flex items-center space-x-4">
              <Link href="/crypto" className="flex items-center space-x-2 text-muted-foreground hover:text-foreground transition-colors">
                <ArrowLeft size={20} weight="regular" />
                <span className="text-sm">Back to Crypto</span>
              </Link>
              <span className="text-muted-foreground">/</span>
              <h1 className="font-semibold">Portfolio Recommendations</h1>
              <AIProfessorButton concept="Crypto Portfolio Allocation" context="Risk-based crypto allocation strategies using Bitcoin, Ethereum, altcoins, and stablecoins" />
            </div>
          </div>
        </header>

        <main className="container mx-auto px-4 py-8 max-w-4xl">
          <PageHeader
            title="Portfolio Recommendations"
            subtitle="AI-powered crypto allocation based on your risk profile"
          />

          {/* Step 1: Risk Profile */}
          <section className="mb-8">
            <h2 className="text-lg font-semibold mb-4 flex items-center gap-2">
              <span className="w-7 h-7 rounded-full bg-primary/10 text-primary flex items-center justify-center text-sm font-bold">1</span>
              Choose Your Risk Profile
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 stagger-in">
              {RISK_PROFILES.map((profile) => {
                const Icon = profile.icon;
                const selected = riskTolerance === profile.value;
                return (
                  <button
                    key={profile.value}
                    onClick={() => { setRiskTolerance(profile.value); setResult(null); }}
                    className={cn(
                      "glass-card rounded-2xl border-2 p-5 text-left transition-all",
                      selected ? profile.border : "border-border/50 hover:border-muted-foreground/30"
                    )}
                  >
                    <div className="flex items-center gap-2 mb-2">
                      <Icon size={22} weight={selected ? "fill" : "regular"} className={selected ? profile.color : "text-muted-foreground"} />
                      <span className="font-semibold">{profile.label}</span>
                      {"label2" in profile && (
                        <span className="text-xs text-primary font-medium">{profile.label2}</span>
                      )}
                    </div>
                    <p className="text-sm text-muted-foreground">{profile.description}</p>
                  </button>
                );
              })}
            </div>
          </section>

          {/* Step 2: Investment Amount */}
          <section className="mb-8">
            <h2 className="text-lg font-semibold mb-4 flex items-center gap-2">
              <span className="w-7 h-7 rounded-full bg-primary/10 text-primary flex items-center justify-center text-sm font-bold">2</span>
              Investment Amount
            </h2>
            <div className="glass-card rounded-2xl p-6 space-y-4">
              <div>
                <label htmlFor="amount" className="block text-sm font-medium mb-2 text-muted-foreground">
                  How much would you like to invest? (USD)
                </label>
                <div className="relative">
                  <span className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground font-medium">$</span>
                  <input
                    id="amount"
                    type="number"
                    min={1}
                    step={100}
                    className="glass-input pl-7 text-lg font-semibold"
                    value={amount}
                    onChange={(e) => { setAmount(e.target.value); setResult(null); }}
                    placeholder="10,000"
                  />
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {PRESET_AMOUNTS.map((preset) => (
                  <button
                    key={preset}
                    onClick={() => { setAmount(String(preset)); setResult(null); }}
                    className={cn(
                      "px-3 py-1.5 rounded-full text-sm font-medium transition-colors",
                      safeNum(amount) === preset
                        ? "btn-accent"
                        : "glass-badge-muted hover:bg-muted-foreground/10"
                    )}
                  >
                    ${preset.toLocaleString()}
                  </button>
                ))}
              </div>
            </div>
          </section>

          {/* Step 3: Generate */}
          <section className="mb-8">
            <button
              disabled={!canSubmit}
              onClick={() => mutation.mutate()}
              className="btn-accent w-full py-3 text-base font-semibold flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {mutation.isPending ? (
                <>
                  <CircleNotch size={20} weight="regular" className="shimmer" />
                  Generating Recommendations...
                </>
              ) : (
                <>
                  <ChartPie size={20} weight="fill" />
                  Get Recommendations
                </>
              )}
            </button>
          </section>

          {/* Error */}
          {mutation.isError && (
            <div className="mb-8 p-4 rounded-2xl glass-card border-red-500/30 flex items-start space-x-3">
              <WarningCircle size={20} className="text-red-500 mt-0.5 shrink-0" />
              <div>
                <p className="font-medium text-red-800 dark:text-red-300">Unable to generate recommendations</p>
                <p className="text-sm text-red-600 dark:text-red-400 mt-1">
                  {(mutation.error as Error)?.message || "Please try again later."}
                </p>
              </div>
            </div>
          )}

          {/* Results */}
          {result && result.recommendations.length > 0 && (
            <section className="space-y-6 animate-in fade-in duration-500">
              {/* Summary Header */}
              <div className="glass-card rounded-2xl p-6">
                <div className="flex items-center justify-between mb-4">
                  <h2 className="text-lg font-semibold flex items-center gap-2">
                    <ChartPie size={22} weight="fill" className="text-primary" />
                    Recommended Allocation
                  </h2>
                  <span className="text-sm capitalize glass-badge-purple">
                    {result.risk_tolerance} profile
                  </span>
                </div>

                {/* Allocation Bar */}
                <div className="h-8 rounded-full overflow-hidden flex mb-6">
                  {result.recommendations.map((rec) => (
                    <div
                      key={rec.symbol}
                      className={cn("h-full transition-all", symbolColor(rec.symbol))}
                      style={{ width: `${safeNum(rec.allocation_percent)}%` }}
                      title={`${rec.name} — ${safeNum(rec.allocation_percent).toFixed(0)}%`}
                    />
                  ))}
                </div>

                {/* Legend */}
                <div className="flex flex-wrap gap-x-5 gap-y-2">
                  {result.recommendations.map((rec) => (
                    <div key={rec.symbol} className="flex items-center gap-2 text-sm">
                      <span className={cn("w-3 h-3 rounded-full", symbolColor(rec.symbol))} />
                      <span className="font-medium">{rec.symbol}</span>
                      <span className="text-muted-foreground">{safeNum(rec.allocation_percent).toFixed(0)}%</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Individual Cards */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 stagger-in">
                {result.recommendations.map((rec) => (
                  <RecommendationCard key={rec.symbol} rec={rec} totalInvestment={result.investment_amount} />
                ))}
              </div>

              {/* Notes */}
              {result.notes && result.notes.length > 0 && (
                <div className="p-4 rounded-2xl glass-card space-y-2">
                  <div className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
                    <Info size={16} weight="regular" />
                    Important Notes
                  </div>
                  <ul className="list-disc list-inside text-sm text-muted-foreground space-y-1">
                    {result.notes.map((note, i) => (
                      <li key={i}>{note}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          )}

          {/* Empty result state */}
          {result && result.recommendations.length === 0 && (
            <div className="glass-card rounded-2xl p-12 text-center">
              <Coins size={48} weight="regular" className="mx-auto mb-4 text-muted-foreground" />
              <p className="font-medium text-lg">No recommendations available</p>
              <p className="text-sm text-muted-foreground mt-1">
                Try adjusting your risk profile or investment amount.
              </p>
            </div>
          )}

          {/* Disclaimer */}
          <div className="mt-8 p-4 rounded-2xl glass-card flex items-start space-x-3">
            <Info size={20} weight="regular" className="text-muted-foreground flex-shrink-0 mt-0.5" />
            <p className="text-sm text-muted-foreground">
              <strong>Disclaimer:</strong> These recommendations are for educational purposes only and
              do not constitute financial advice. Cryptocurrency investments are highly volatile and you
              may lose your entire investment. Always do your own research and consult a qualified
              financial advisor before making investment decisions.
            </p>
          </div>
        </main>
      </div>
    </AuthenticatedLayout>
  );
}

/* ── Recommendation Card ──────────────────────────────────────────────── */

function RecommendationCard({
  rec,
  totalInvestment,
}: {
  rec: CryptoRecommendation;
  totalInvestment: number;
}) {
  const pct = safeNum(rec.allocation_percent);
  const amountUsd = safeNum(rec.amount_usd);
  const price = safeNum(rec.current_price);
  const qty = safeNum(rec.quantity);
  const isBTC = rec.symbol === "BTC";

  return (
    <div className="glass-card rounded-2xl p-5 hover:border-primary/30 transition-colors">
      <div className="flex items-start justify-between mb-3">
        <div className="flex items-center gap-3">
          <div className={cn("w-10 h-10 rounded-lg flex items-center justify-center", symbolColor(rec.symbol).replace("bg-", "bg-") + "/15")}>
            {isBTC ? (
              <CurrencyBtc size={22} weight="fill" className={symbolColor(rec.symbol).replace("bg-", "text-")} />
            ) : (
              <span className={cn("text-sm font-bold", symbolColor(rec.symbol).replace("bg-", "text-"))}>
                {rec.symbol.slice(0, 2)}
              </span>
            )}
          </div>
          <div>
            <h3 className="font-semibold">{rec.name}</h3>
            <span className="text-sm text-muted-foreground">{rec.symbol}</span>
          </div>
        </div>
        <span className="text-lg font-bold">{pct.toFixed(0)}%</span>
      </div>

      <div className="space-y-2 text-sm">
        <div className="flex justify-between">
          <span className="text-muted-foreground">Amount</span>
          <span className="font-medium">{formatCurrency(amountUsd)}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted-foreground">Current Price</span>
          <span className="font-medium">
            {price < 1 ? `$${price.toFixed(6)}` : formatCurrency(price)}
          </span>
        </div>
        <div className="flex justify-between">
          <span className="text-muted-foreground">Quantity</span>
          <span className="font-medium">{qty < 0.01 ? qty.toFixed(8) : qty.toFixed(4)}</span>
        </div>
      </div>

      {/* Mini allocation bar */}
      <div className="mt-3 h-1.5 bg-muted rounded-full overflow-hidden">
        <div
          className={cn("h-full rounded-full transition-all", symbolColor(rec.symbol))}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
