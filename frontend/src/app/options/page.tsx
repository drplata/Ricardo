"use client";

import { useState, useCallback, useEffect } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import Link from "next/link";
import {
  ArrowRight,
  Calculator,
  ChartLine,
  CaretDown,
  Question,
  Info,
  CircleNotch,
  TrendUp,
  Lightning,
  MagnifyingGlass,
  ArrowsClockwise,
} from "@phosphor-icons/react";
import { optionsApi, marketApi } from "@/lib/api";
import { AuthGuard } from "@/components/AuthGuard";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { TickerSearch } from "@/components/TickerSearch";
import { useTranslation } from "@/lib/i18n";
import { formatCurrency, cn } from "@/lib/utils";
import { toast } from "sonner";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { JurisdictionDisclaimer } from "@/components/JurisdictionDisclaimer";

interface GreekExplain {
  name: string;
  symbol: string;
  description: string;
  range: string;
}

const strategyTypes = [
  { value: "long_call", label: "Long Call" },
  { value: "long_put", label: "Long Put" },
  { value: "covered_call", label: "Covered Call" },
  { value: "protective_put", label: "Protective Put" },
  { value: "bull_call_spread", label: "Bull Call Spread" },
  { value: "bear_put_spread", label: "Bear Put Spread" },
  { value: "long_straddle", label: "Long Straddle" },
  { value: "iron_condor", label: "Iron Condor" },
];

export default function OptionsPage() {
  return (
    <AuthGuard>
      <OptionsContent />
    </AuthGuard>
  );
}

function OptionsContent() {
  const { t } = useTranslation();

  // ─── Ticker search state ───
  const [selectedSymbol, setSelectedSymbol] = useState<string | null>(null);

  // Fetch live quote when a ticker is selected
  const { data: liveQuote, isLoading: isQuoteLoading, isError: isQuoteError } = useQuery({
    queryKey: ["optionsQuote", selectedSymbol],
    queryFn: () => marketApi.quote(selectedSymbol!),
    enabled: !!selectedSymbol,
    staleTime: 30000,
    retry: 2,
  });

  // ─── Pricing Calculator State ───
  const [priceForm, setPriceForm] = useState({
    option_type: "call" as "call" | "put",
    stock_price: 100,
    strike: 100,
    days_to_expiry: 30,
    volatility: 0.25,
  });

  // ─── Strategy Builder State ───
  const [strategyForm, setStrategyForm] = useState({
    strategy_type: "long_call",
    underlying_symbol: "",
    underlying_price: 0,
    volatility: 0.30,
    expiration_days: 30,
    strike: 0,
    width: 5,
  });

  // When live quote arrives, update both forms
  useEffect(() => {
    if (liveQuote && selectedSymbol) {
      const price = Number(liveQuote.price || liveQuote.latestPrice || liveQuote.close || 0);
      if (price > 0) {
        setPriceForm((prev) => ({
          ...prev,
          stock_price: price,
          strike: Math.round(price),
        }));
        setStrategyForm((prev) => ({
          ...prev,
          underlying_symbol: selectedSymbol,
          underlying_price: price,
          strike: Math.round(price),
        }));
      } else {
        // Still set the symbol even if price is unavailable
        setStrategyForm((prev) => ({
          ...prev,
          underlying_symbol: selectedSymbol,
        }));
        toast.error("Could not fetch live price for " + selectedSymbol + ". Enter price manually.");
      }
    }
  }, [liveQuote, selectedSymbol]);

  // Handle stock selection
  const handleSelectStock = useCallback((symbol: string) => {
    setSelectedSymbol(symbol);
  }, []);

  // ─── API queries / mutations ───
  const { data: greeksExplain } = useQuery({
    queryKey: ["greeks-explain"],
    queryFn: optionsApi.greeksExplain,
  });

  const { data: strategies } = useQuery({
    queryKey: ["options-strategies"],
    queryFn: optionsApi.strategies,
  });

  const priceMutation = useMutation({
    mutationFn: () => optionsApi.price(priceForm),
    onError: () => toast.error("Failed to calculate option price"),
  });

  const analyzeMutation = useMutation({
    mutationFn: () => optionsApi.analyzeStrategy(strategyForm),
    onError: () => toast.error("Failed to analyze strategy"),
  });

  return (
    <AuthenticatedLayout titleKey="options_page.title">
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="border-b border-border/50 glass-card rounded-none sticky top-0 z-40">
        <div className="container mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center space-x-4">
            <Link href="/dashboard" className="flex items-center space-x-2">
              <TrendUp size={24} weight="regular" className="text-primary" />
              <span className="font-bold">Strategy Investor</span>
            </Link>
            <span className="text-muted-foreground">/</span>
            <h1 className="font-semibold">{t("options_page.title")}</h1>
            <AIProfessorButton concept="Options Trading" context="Stock options, calls, puts, and options strategies like spreads, straddles, and iron condors" />
          </div>
        </div>
      </header>

      <main className="container mx-auto px-4 py-8 space-y-8">
        {/* Jurisdiction disclaimer */}
        <JurisdictionDisclaimer type="not_financial_advice" className="mb-2" />

        {/* ─── Ticker Search (same UX as Deep Analysis) ─── */}
        <div className="glass-card rounded-2xl p-6">
          <div className="max-w-xl mx-auto">
            <TickerSearch
              onSelect={handleSelectStock}
              label="Select Underlying Stock"
              placeholder="Search ticker (e.g., AAPL) or company name..."
              selectedSymbol={selectedSymbol}
            />

            {/* Selected ticker info */}
            {selectedSymbol && (
              <div className="mt-4 p-3 glass-card rounded-xl flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <span className="text-lg font-bold text-foreground">{selectedSymbol}</span>
                  {isQuoteLoading ? (
                    <ArrowsClockwise size={16} weight="regular" className="text-muted-foreground animate-spin" />
                  ) : liveQuote?.price ? (
                    <>
                      <span className="text-lg font-semibold">${Number(liveQuote.price).toFixed(2)}</span>
                      {liveQuote.change != null && (
                        <span className={cn(
                          "text-sm font-medium",
                          Number(liveQuote.change) >= 0 ? "text-green-600" : "text-red-600"
                        )}>
                          {Number(liveQuote.change) >= 0 ? "+" : ""}{Number(liveQuote.change).toFixed(2)}
                          {liveQuote.change_percent != null && ` (${Number(liveQuote.change_percent) >= 0 ? "+" : ""}${Number(liveQuote.change_percent).toFixed(2)}%)`}
                        </span>
                      )}
                    </>
                  ) : (
                    <span className="text-sm text-muted-foreground">Quote unavailable</span>
                  )}
                </div>
                <span className="text-xs text-muted-foreground">
                  Prices auto-filled below
                </span>
              </div>
            )}
          </div>
        </div>

        {/* ─── Calculator + Strategy Builder Grid ─── */}
        <div className="grid lg:grid-cols-2 gap-8 stagger-in">
          {/* Options Pricing Calculator */}
          <div className="glass-card rounded-2xl">
            <div className="p-6 border-b">
              <div className="flex items-center space-x-3">
                <Calculator size={24} weight="regular" className="text-primary" />
                <div>
                  <h2 className="text-lg font-semibold">Options Pricing Calculator</h2>
                  <p className="text-sm text-muted-foreground">
                    Black-Scholes model with Greeks
                  </p>
                </div>
              </div>
            </div>
            <div className="p-6 space-y-4">
              {/* Option Type */}
              <div className="grid grid-cols-2 gap-2" role="group" aria-label="Option type">
                <button
                  aria-pressed={priceForm.option_type === "call"}
                  className={cn(
                    "py-2 rounded-lg border transition-colors",
                    priceForm.option_type === "call"
                      ? "btn-accent border-primary"
                      : "glass-input hover:bg-muted/50"
                  )}
                  onClick={() => setPriceForm({ ...priceForm, option_type: "call" })}
                >
                  Call
                </button>
                <button
                  aria-pressed={priceForm.option_type === "put"}
                  className={cn(
                    "py-2 rounded-lg border transition-colors",
                    priceForm.option_type === "put"
                      ? "btn-accent border-primary"
                      : "glass-input hover:bg-muted/50"
                  )}
                  onClick={() => setPriceForm({ ...priceForm, option_type: "put" })}
                >
                  Put
                </button>
              </div>

              {/* Stock Price */}
              <div>
                <label className="block text-sm font-medium mb-2">
                  Stock Price ($)
                  {selectedSymbol && <span className="text-xs text-muted-foreground ml-1">— {selectedSymbol} live</span>}
                </label>
                <input
                  type="number"
                  className="input"
                  value={priceForm.stock_price}
                  onChange={(e) =>
                    setPriceForm({ ...priceForm, stock_price: Number(e.target.value) })
                  }
                />
                <p className="text-xs text-muted-foreground mt-1">Current market price of the underlying stock</p>
              </div>

              {/* Strike */}
              <div>
                <label className="block text-sm font-medium mb-2">Strike Price ($)</label>
                <input
                  type="number"
                  className="input"
                  value={priceForm.strike}
                  onChange={(e) =>
                    setPriceForm({ ...priceForm, strike: Number(e.target.value) })
                  }
                />
                <p className="text-xs text-muted-foreground mt-1">Price at which the option can be exercised</p>
              </div>

              {/* Days to Expiry */}
              <div>
                <label className="block text-sm font-medium mb-2">Days to Expiry</label>
                <input
                  type="number"
                  className="input"
                  value={priceForm.days_to_expiry}
                  onChange={(e) =>
                    setPriceForm({ ...priceForm, days_to_expiry: Number(e.target.value) })
                  }
                />
                <p className="text-xs text-muted-foreground mt-1">Calendar days until the option contract expires</p>
              </div>

              {/* Volatility */}
              <div>
                <label className="block text-sm font-medium mb-2">
                  Implied Volatility ({(priceForm.volatility * 100).toFixed(0)}%)
                </label>
                <input
                  type="range"
                  className="w-full"
                  min="0.05"
                  max="1.0"
                  step="0.01"
                  value={priceForm.volatility}
                  onChange={(e) =>
                    setPriceForm({ ...priceForm, volatility: Number(e.target.value) })
                  }
                />
              </div>

              <button
                className="btn-accent w-full"
                onClick={() => priceMutation.mutate()}
                disabled={priceMutation.isPending}
              >
                {priceMutation.isPending ? (
                  <>
                    <CircleNotch size={16} weight="bold" className="mr-2 animate-spin" />
                    Calculating...
                  </>
                ) : (
                  "Calculate Price"
                )}
              </button>

              {/* Results */}
              {priceMutation.data && (
                <div className="mt-6 p-4 rounded-xl glass-card space-y-4">
                  <div className="text-center">
                    <p className="text-sm text-muted-foreground">Theoretical Price</p>
                    <p className="text-3xl font-bold text-primary">
                      {formatCurrency(priceMutation.data.theoretical_price ?? priceMutation.data.option_price ?? 0)}
                    </p>
                  </div>
                  <div className="grid grid-cols-2 gap-4 text-sm">
                    <div>
                      <p className="text-muted-foreground">Intrinsic Value</p>
                      <p className="font-medium">
                        {formatCurrency(priceMutation.data.intrinsic_value ?? 0)}
                      </p>
                    </div>
                    <div>
                      <p className="text-muted-foreground">Time Value</p>
                      <p className="font-medium">
                        {formatCurrency(priceMutation.data.time_value ?? 0)}
                      </p>
                    </div>
                  </div>
                  <div className="border-t pt-4">
                    <p className="text-sm font-medium mb-2">Greeks</p>
                    <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2 text-center text-sm">
                      <div>
                        <p className="text-muted-foreground">Delta</p>
                        <p className="font-mono">
                          {priceMutation.data.greeks.delta.toFixed(3)}
                        </p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Gamma</p>
                        <p className="font-mono">
                          {priceMutation.data.greeks.gamma.toFixed(4)}
                        </p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Theta</p>
                        <p className="font-mono">
                          {priceMutation.data.greeks.theta.toFixed(4)}
                        </p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Vega</p>
                        <p className="font-mono">
                          {priceMutation.data.greeks.vega.toFixed(4)}
                        </p>
                      </div>
                      <div>
                        <p className="text-muted-foreground">Rho</p>
                        <p className="font-mono">
                          {priceMutation.data.greeks.rho.toFixed(4)}
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Strategy Builder */}
          <div className="glass-card rounded-2xl">
            <div className="p-6 border-b">
              <div className="flex items-center space-x-3">
                <ChartLine size={24} weight="regular" className="text-primary" />
                <div>
                  <h2 className="text-lg font-semibold">Strategy Builder</h2>
                  <p className="text-sm text-muted-foreground">
                    Build and analyze options strategies
                  </p>
                </div>
              </div>
            </div>
            <div className="p-6 space-y-4">
              {/* Strategy Type */}
              <div>
                <label className="block text-sm font-medium mb-2">Strategy Type</label>
                <select
                  className="input"
                  value={strategyForm.strategy_type}
                  onChange={(e) =>
                    setStrategyForm({ ...strategyForm, strategy_type: e.target.value })
                  }
                >
                  {strategyTypes.map((strategy) => (
                    <option key={strategy.value} value={strategy.value}>
                      {strategy.label}
                    </option>
                  ))}
                </select>
              </div>

              {/* Symbol (read-only, driven by search) */}
              <div>
                <label className="block text-sm font-medium mb-2">Symbol</label>
                <div className="glass-input flex items-center gap-2">
                  <span className="font-semibold text-foreground">
                    {strategyForm.underlying_symbol || "—"}
                  </span>
                  {!selectedSymbol && (
                    <span className="text-xs text-muted-foreground">← Search a ticker above</span>
                  )}
                </div>
              </div>

              {/* Underlying Price */}
              <div>
                <label className="block text-sm font-medium mb-2">
                  Underlying Price ($)
                  {selectedSymbol && <span className="text-xs text-muted-foreground ml-1">— live</span>}
                </label>
                <input
                  type="number"
                  className="input"
                  value={strategyForm.underlying_price}
                  onChange={(e) =>
                    setStrategyForm({
                      ...strategyForm,
                      underlying_price: Number(e.target.value),
                    })
                  }
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                {/* Strike */}
                <div>
                  <label className="block text-sm font-medium mb-2">Strike ($)</label>
                  <input
                    type="number"
                    className="input"
                    value={strategyForm.strike}
                    onChange={(e) =>
                      setStrategyForm({ ...strategyForm, strike: Number(e.target.value) })
                    }
                  />
                </div>

                {/* Width (for spreads) */}
                <div>
                  <label className="block text-sm font-medium mb-2">
                    Width ($)
                  </label>
                  <input
                    type="number"
                    className="input"
                    value={strategyForm.width}
                    onChange={(e) =>
                      setStrategyForm({ ...strategyForm, width: Number(e.target.value) })
                    }
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                {/* Days to Expiry */}
                <div>
                  <label className="block text-sm font-medium mb-2">Days to Expiry</label>
                  <input
                    type="number"
                    className="input"
                    value={strategyForm.expiration_days}
                    onChange={(e) =>
                      setStrategyForm({
                        ...strategyForm,
                        expiration_days: Number(e.target.value),
                      })
                    }
                  />
                </div>

                {/* Volatility */}
                <div>
                  <label className="block text-sm font-medium mb-2">
                    IV ({(strategyForm.volatility * 100).toFixed(0)}%)
                  </label>
                  <input
                    type="number"
                    className="input"
                    value={strategyForm.volatility}
                    step="0.01"
                    onChange={(e) =>
                      setStrategyForm({
                        ...strategyForm,
                        volatility: Number(e.target.value),
                      })
                    }
                  />
                </div>
              </div>

              <button
                className="btn-accent w-full"
                onClick={() => analyzeMutation.mutate()}
                disabled={analyzeMutation.isPending || !strategyForm.underlying_symbol}
              >
                {analyzeMutation.isPending ? (
                  <>
                    <CircleNotch size={16} weight="bold" className="mr-2 animate-spin" />
                    Analyzing...
                  </>
                ) : (
                  "Analyze Strategy"
                )}
              </button>

              {/* Results */}
              {analyzeMutation.data && (
                <div className="mt-6 p-4 rounded-xl glass-card space-y-4">
                  <div className="grid grid-cols-2 gap-4">
                    <div className="text-center p-4 rounded-xl glass-card">
                      <p className="text-sm text-muted-foreground">Max Profit</p>
                      <p className="text-xl font-bold text-green-500">
                        {typeof analyzeMutation.data.max_profit === "number"
                          ? formatCurrency(analyzeMutation.data.max_profit)
                          : analyzeMutation.data.max_profit}
                      </p>
                    </div>
                    <div className="text-center p-4 rounded-xl glass-card">
                      <p className="text-sm text-muted-foreground">Max Loss</p>
                      <p className="text-xl font-bold text-red-500">
                        {typeof analyzeMutation.data.max_loss === "number"
                          ? formatCurrency(Math.abs(analyzeMutation.data.max_loss))
                          : analyzeMutation.data.max_loss}
                      </p>
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-4 text-sm">
                    <div>
                      <p className="text-muted-foreground">Strategy Cost</p>
                      <p className="font-medium">
                        {formatCurrency(Math.abs(analyzeMutation.data.cost ?? 0))}
                        {(analyzeMutation.data.cost ?? 0) < 0 ? " (credit)" : " (debit)"}
                      </p>
                    </div>
                    <div>
                      <p className="text-muted-foreground">Risk/Reward</p>
                      <p className="font-medium">
                        {(analyzeMutation.data.risk_reward_ratio ?? 0).toFixed(2)}:1
                      </p>
                    </div>
                  </div>
                  {(analyzeMutation.data.breakeven_points?.length ?? 0) > 0 && (
                    <div>
                      <p className="text-sm text-muted-foreground mb-1">Breakeven Points</p>
                      <p className="font-medium">
                        {analyzeMutation.data.breakeven_points
                          ?.map((bp: number) => formatCurrency(bp))
                          .join(" / ")}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Greeks Explanation */}
        {greeksExplain && (
          <div className="glass-card rounded-2xl">
            <div className="p-6 border-b">
              <div className="flex items-center space-x-3">
                <Question size={24} weight="regular" className="text-primary" />
                <h2 className="text-lg font-semibold">Understanding the Greeks</h2>
              </div>
            </div>
            <div className="p-6 grid md:grid-cols-2 lg:grid-cols-5 gap-6 stagger-in">
              {greeksExplain.greeks?.map((greek: GreekExplain) => (
                <div key={greek.name}>
                  <div className="flex items-center space-x-2 mb-2">
                    <span className="text-2xl font-bold text-primary">{greek.symbol}</span>
                    <span className="font-semibold">{greek.name}</span>
                  </div>
                  <p className="text-sm text-muted-foreground mb-2">{greek.description}</p>
                  <p className="text-xs text-muted-foreground">
                    <strong>Range:</strong> {greek.range}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Available Strategies */}
        {strategies && (
          <div className="glass-card rounded-2xl">
            <div className="p-6 border-b">
              <h2 className="text-lg font-semibold">Available Strategies</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="table">
                <thead className="table-header">
                  <tr>
                    <th className="table-head">Strategy</th>
                    <th className="table-head">Legs</th>
                    <th className="table-head">Outlook</th>
                    <th className="table-head">Max Risk</th>
                    <th className="table-head">Max Reward</th>
                  </tr>
                </thead>
                <tbody className="table-body">
                  {strategies.strategies?.map((strategy) => (
                    <tr key={strategy.type} className="table-row glass-table-row">
                      <td className="table-cell font-medium">{strategy.name}</td>
                      <td className="table-cell">{strategy.legs}</td>
                      <td className="table-cell">{strategy.outlook}</td>
                      <td className="table-cell text-red-500">{strategy.risk}</td>
                      <td className="table-cell text-green-500">{strategy.reward}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Disclaimer */}
        <div className="p-4 rounded-xl glass-card flex items-start space-x-3">
          <Info size={20} weight="regular" className="text-muted-foreground flex-shrink-0 mt-0.5" />
          <p className="text-sm text-muted-foreground">
            <strong>Disclaimer:</strong> Options trading involves significant risk and is not
            suitable for all investors. The calculations shown are theoretical values based on the
            Black-Scholes model and may differ from actual market prices. Past performance is not
            indicative of future results.
          </p>
        </div>
      </main>
    </div>
    </AuthenticatedLayout>
  );
}
