"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  Calculator,
  FileText,
  TrendDown,
  TrendUp,
  WarningCircle,
  CurrencyDollar,
  CircleNotch,
  CheckCircle,
  Info,
} from "@phosphor-icons/react";
import { portfolioApi, taxApi, useAuthStore } from "@/lib/api";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { useTranslation } from "@/lib/i18n";
import { formatCurrency, cn, formatDate } from "@/lib/utils";
import { AIProfessorButton } from "@/components/AIProfessorButton";
import { PageHeader, SectionHeader } from "@/components/ui/GlassCard";
import type { WashSaleEvent } from "@/types/api";

interface PortfolioPosition {
  quantity?: number;
  entry_price?: number;
  avg_entry_price?: number;
  added_at?: string;
  current_price?: number;
}

interface Portfolio {
  id: number;
  name: string;
  positions?: Record<string, PortfolioPosition>;
  total_gain_loss?: number;
}

interface TaxOpportunity {
  symbol: string;
  total_loss?: number;
  loss_amount?: number;
  total_shares?: number;
  shares?: number;
  average_cost_basis?: number;
  cost_basis?: number;
  holding_period?: string;
  tax_savings?: number;
}

export default function TaxPage() {
  const router = useRouter();
  const { isAuthenticated, _hasHydrated } = useAuthStore();
  const { t } = useTranslation();
  const [selectedYear, setSelectedYear] = useState(new Date().getFullYear());
  const [selectedBracket, setSelectedBracket] = useState<"0" | "15" | "20">("15");

  useEffect(() => {
    if (_hasHydrated && !isAuthenticated) {
      router.push("/login");
    }
  }, [isAuthenticated, _hasHydrated, router]);

  // ── Fetch portfolios with positions ───────────────────────────────────
  const { data: portfoliosData, isLoading: loadingPortfolios } = useQuery({
    queryKey: ["portfolios"],
    queryFn: portfolioApi.list,
    enabled: isAuthenticated,
  });

  const portfolios = portfoliosData?.portfolios || [];

  // Build tax lots from portfolio positions for the real API
  const taxLots = portfolios.flatMap((p: Portfolio) => {
    const positions = p.positions || {};
    return Object.entries(positions).map(([symbol, pos]: [string, PortfolioPosition]) => ({
      lot_id: `${p.id}-${symbol}`,
      symbol,
      shares: pos.quantity || 0,
      cost_basis: pos.entry_price || pos.avg_entry_price || 0,
      purchase_date: pos.added_at || new Date(Date.now() - 180 * 86400000).toISOString(),
      current_price: pos.current_price || pos.entry_price || 0,
    }));
  });

  // ── Real API: Tax-loss harvesting opportunities ───────────────────────
  const { data: opportunitiesData, isLoading: loadingOpportunities } = useQuery({
    queryKey: ["tax-opportunities", taxLots.length, selectedBracket],
    queryFn: () =>
      taxApi.opportunities({
        tax_lots: taxLots,
        tax_bracket: selectedBracket,
        min_loss_threshold: 50,
        exclude_long_term: false,
      }),
    enabled: isAuthenticated && taxLots.length > 0,
    staleTime: 120_000,
  });

  // ── Real API: Wash sale calendar ──────────────────────────────────────
  const { data: calendarData, isLoading: loadingCalendar } = useQuery({
    queryKey: ["wash-sale-calendar"],
    queryFn: () => taxApi.calendar(90, 90),
    enabled: isAuthenticated,
    staleTime: 300_000,
  });

  // ── Real API: Tax rules reference (cached) ────────────────────────────
  const { data: rulesData } = useQuery({
    queryKey: ["tax-rules"],
    queryFn: taxApi.rules,
    enabled: isAuthenticated,
    staleTime: Infinity,
  });

  if (!isAuthenticated) {
    return null;
  }

  const isLoading = loadingPortfolios || loadingOpportunities;
  const plan = opportunitiesData || null;
  const calendar = calendarData || null;
  const rules = rulesData || null;

  // Derive summary numbers from real API response
  const totalHarvestable = plan?.total_harvestable_loss || 0;
  const estimatedSavings = plan?.estimated_tax_savings || 0;
  const opportunities: TaxOpportunity[] = plan?.opportunities || [];
  const annualLossLimit = plan?.annual_loss_limit || 3000;
  const excessCarryforward = plan?.excess_carryforward || 0;

  // Gain/loss from portfolio aggregates
  let totalRealizedGains = 0;
  let totalRealizedLosses = 0;
  portfolios.forEach((p: Portfolio) => {
    const gainLoss = p.total_gain_loss || 0;
    if (gainLoss > 0) totalRealizedGains += gainLoss;
    else totalRealizedLosses += Math.abs(gainLoss);
  });
  const netGainLoss = totalRealizedGains - totalRealizedLosses;

  const years = [2026, 2025, 2024, 2023];

  return (
    <AuthenticatedLayout titleKey="tax.title">
    <div className="min-h-screen bg-background p-6">
      <div className="max-w-6xl mx-auto">
        {/* Header */}
        <PageHeader
          title={t("tax.title")}
          subtitle="Tax reporting, loss harvesting & wash sale tracking"
          actions={
            <div className="flex items-center gap-3">
              <AIProfessorButton concept="Investment Tax Planning" context="Capital gains taxes, tax-loss harvesting, wash sale rules, short-term vs long-term gains, and tax reporting" />
              <Link href="/dashboard" className="btn-outline p-2" aria-label="Back to dashboard">
                <ArrowLeft size={20} weight="regular" />
              </Link>
              <select
                value={selectedBracket}
                onChange={(e) => setSelectedBracket(e.target.value as "0" | "15" | "20")}
                className="glass-input"
                aria-label="Tax bracket"
              >
                <option value="0">0% Bracket</option>
                <option value="15">15% Bracket</option>
                <option value="20">20% Bracket</option>
              </select>
              <select
                value={selectedYear}
                onChange={(e) => setSelectedYear(parseInt(e.target.value))}
                className="glass-input"
                aria-label="Tax year"
              >
                {years.map((year) => (
                  <option key={year} value={year}>
                    Tax Year {year}
                  </option>
                ))}
              </select>
            </div>
          }
        />

        {isLoading ? (
          <div className="flex justify-center py-20">
            <CircleNotch size={32} weight="regular" className="animate-spin text-primary" />
          </div>
        ) : (
          <>
            {/* Summary Cards */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8 stagger-in">
              <div className="glass-card rounded-2xl p-6">
                <div className="flex items-center space-x-3">
                  <div className="p-3 bg-green-500/10 rounded-lg">
                    <TrendUp size={24} weight="regular" className="text-green-500" />
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Realized Gains</p>
                    <p className="text-2xl font-bold text-green-500">
                      +{formatCurrency(totalRealizedGains)}
                    </p>
                  </div>
                </div>
              </div>

              <div className="glass-card rounded-2xl p-6">
                <div className="flex items-center space-x-3">
                  <div className="p-3 bg-red-500/10 rounded-lg">
                    <TrendDown size={24} weight="regular" className="text-red-500" />
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Harvestable Losses</p>
                    <p className="text-2xl font-bold text-red-500">
                      -{formatCurrency(totalHarvestable)}
                    </p>
                  </div>
                </div>
              </div>

              <div className="glass-card rounded-2xl p-6">
                <div className="flex items-center space-x-3">
                  <div className={cn(
                    "p-3 rounded-lg",
                    netGainLoss >= 0 ? "bg-green-500/10" : "bg-red-500/10"
                  )}>
                    <CurrencyDollar size={24} weight="regular" className={cn(
                      netGainLoss >= 0 ? "text-green-500" : "text-red-500"
                    )} />
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Net Gain/Loss</p>
                    <p className={cn(
                      "text-2xl font-bold",
                      netGainLoss >= 0 ? "text-green-500" : "text-red-500"
                    )}>
                      {netGainLoss >= 0 ? "+" : ""}{formatCurrency(netGainLoss)}
                    </p>
                  </div>
                </div>
              </div>

              <div className="glass-card rounded-2xl p-6">
                <div className="flex items-center space-x-3">
                  <div className="p-3 bg-blue-500/10 rounded-lg">
                    <Calculator size={24} weight="regular" className="text-blue-500" />
                  </div>
                  <div>
                    <p className="text-sm text-muted-foreground">Est. Tax Savings</p>
                    <p className="text-2xl font-bold text-blue-600">
                      {formatCurrency(estimatedSavings)}
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* Harvesting Opportunities + Wash Sale Calendar */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8">
              <div className="glass-card rounded-2xl p-6">
                <SectionHeader title="Harvesting Opportunities" />
                {opportunities.length === 0 ? (
                  <div className="p-6 text-center text-muted-foreground">
                    <CheckCircle size={40} className="mx-auto mb-3 text-green-400" />
                    <p className="font-medium">No harvesting opportunities</p>
                    <p className="text-sm mt-1">
                      All positions are above cost basis or losses are below threshold.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-3 max-h-80 overflow-y-auto">
                    {opportunities.map((opp: TaxOpportunity, i: number) => (
                      <div key={i} className="glass-table-row p-4 rounded-xl">
                        <div className="flex justify-between items-center mb-1">
                          <span className="font-semibold">{opp.symbol}</span>
                          <span className="text-red-500 font-bold">
                            -{formatCurrency(Math.abs(opp.total_loss || opp.loss_amount || 0))}
                          </span>
                        </div>
                        <div className="flex justify-between text-sm text-muted-foreground">
                          <span>
                            {opp.total_shares || opp.shares || 0} shares ·
                            Avg cost {formatCurrency(opp.average_cost_basis || opp.cost_basis || 0)}
                          </span>
                          <span className={cn(
                            opp.holding_period === "long_term"
                              ? "glass-badge-green"
                              : "glass-badge-amber"
                          )}>
                            {opp.holding_period === "long_term" ? "Long-term" : "Short-term"}
                          </span>
                        </div>
                        {opp.tax_savings && (
                          <p className="text-sm text-blue-600 dark:text-blue-400 mt-1">
                            Est. savings: {formatCurrency(opp.tax_savings)}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                {excessCarryforward > 0 && (
                  <div className="mt-4 p-3 glass-card rounded-xl text-sm">
                    <p className="font-medium text-blue-700 dark:text-blue-400">
                      ${annualLossLimit.toLocaleString()} annual deduction limit reached
                    </p>
                    <p className="text-blue-600 dark:text-blue-300 mt-1">
                      {formatCurrency(excessCarryforward)} in excess losses carry forward to next year.
                    </p>
                  </div>
                )}
              </div>

              <div className="glass-card rounded-2xl p-6">
                <SectionHeader title="Wash Sale Windows" />
                {loadingCalendar ? (
                  <div className="flex justify-center py-8">
                    <CircleNotch size={24} className="animate-spin text-muted-foreground" />
                  </div>
                ) : (calendar?.events?.length || 0) === 0 ? (
                  <div className="p-6 text-center text-muted-foreground">
                    <CheckCircle size={40} className="mx-auto mb-3 text-green-400" />
                    <p className="font-medium">No wash sale windows</p>
                    <p className="text-sm mt-1">
                      You can freely trade any position without wash sale risk.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-3 max-h-80 overflow-y-auto">
                    {calendar?.events?.map((event: WashSaleEvent, i: number) => (
                      <div
                        key={i}
                        className={cn(
                          "glass-table-row p-4 rounded-xl",
                          event.is_active && "border-red-500/30"
                        )}
                      >
                        <div className="flex justify-between items-center mb-1">
                          <span className="font-semibold flex items-center gap-2">
                            {event.symbol}
                            {event.is_active && (
                              <span className="glass-badge-red">
                                ACTIVE
                              </span>
                            )}
                          </span>
                          <span className="text-sm text-muted-foreground">
                            {event.loss_amount ? `-${formatCurrency(event.loss_amount)}` : ""}
                          </span>
                        </div>
                        <p className="text-sm text-muted-foreground">
                          Window: {event.sale_date ? formatDate(event.sale_date) : "N/A"} →{" "}
                          {event.window_end ? formatDate(event.window_end) : "N/A"}
                        </p>
                      </div>
                    ))}
                    <p className="text-xs text-muted-foreground mt-2">
                      {calendar?.active_count || 0} active window(s) out of {calendar?.events?.length || 0} total
                    </p>
                  </div>
                )}
              </div>
            </div>

            {/* Tax Rules Reference */}
            {rules && (
              <div className="glass-card rounded-2xl p-6 mb-8">
                <SectionHeader title="Tax-Loss Harvesting Rules" />
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                  <div>
                    <h3 className="font-medium mb-2 text-sm uppercase tracking-wider text-muted-foreground">
                      Wash Sale Rule
                    </h3>
                    <p className="text-sm">{rules.wash_sale_rule?.description}</p>
                    <p className="text-xs text-muted-foreground mt-2">
                      Window: {rules.wash_sale_rule?.total_window || 61} days total
                    </p>
                  </div>
                  <div>
                    <h3 className="font-medium mb-2 text-sm uppercase tracking-wider text-muted-foreground">
                      Annual Limits
                    </h3>
                    <ul className="text-sm space-y-1">
                      <li>• Gains offset: {rules.annual_limits?.loss_against_gains}</li>
                      <li>• Income offset: {rules.annual_limits?.loss_against_income}</li>
                      <li>• Carryforward: {rules.annual_limits?.carryforward}</li>
                    </ul>
                  </div>
                  <div>
                    <h3 className="font-medium mb-2 text-sm uppercase tracking-wider text-muted-foreground">
                      Capital Gains Rates
                    </h3>
                    <ul className="text-sm space-y-1">
                      <li>• 0%: {rules.capital_gains_rates_2024?.["0_percent"]}</li>
                      <li>• 15%: {rules.capital_gains_rates_2024?.["15_percent"]}</li>
                      <li>• 20%: {rules.capital_gains_rates_2024?.["20_percent"]}</li>
                    </ul>
                  </div>
                </div>
                {rules.best_practices && (
                  <div className="mt-4 pt-4 border-t border-border">
                    <h3 className="font-medium mb-2 text-sm uppercase tracking-wider text-muted-foreground">
                      Best Practices
                    </h3>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {rules.best_practices.map((tip: string, i: number) => (
                        <p key={i} className="text-sm flex items-start gap-2">
                          <CheckCircle size={16} className="text-green-500 mt-0.5 shrink-0" />
                          {tip}
                        </p>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Tax Documents */}
            <div className="glass-card rounded-2xl p-6 mb-8">
              <SectionHeader title="Tax Documents" />
              <div className="space-y-3">
                {[
                  {
                    name: `Form 1099-B (${selectedYear})`,
                    description: "Proceeds from broker transactions",
                    status: selectedYear === new Date().getFullYear() ? "pending" : "unavailable",
                  },
                  {
                    name: `Form 1099-DIV (${selectedYear})`,
                    description: "Dividend income",
                    status: selectedYear === new Date().getFullYear() ? "pending" : "unavailable",
                  },
                  {
                    name: `Year-End Statement (${selectedYear})`,
                    description: "Complete transaction history",
                    status: selectedYear === new Date().getFullYear() ? "pending" : "unavailable",
                  },
                  {
                    name: `Gain/Loss Report (${selectedYear})`,
                    description: "Detailed capital gains summary",
                    status: selectedYear === new Date().getFullYear() ? "pending" : "unavailable",
                  },
                ].map((doc) => (
                  <div
                    key={doc.name}
                    className="glass-table-row flex items-center justify-between p-4 rounded-xl"
                  >
                    <div className="flex items-center space-x-3">
                      <FileText size={20} weight="regular" className="text-muted-foreground" />
                      <div>
                        <p className="font-medium">{doc.name}</p>
                        <p className="text-sm text-muted-foreground">
                          {doc.description}
                        </p>
                      </div>
                    </div>
                    {doc.status === "pending" ? (
                      <span className="glass-badge-amber">
                        Available at year-end
                      </span>
                    ) : (
                      <span className="glass-badge-muted">
                        Not available
                      </span>
                    )}
                  </div>
                ))}
              </div>
              <p className="text-sm text-muted-foreground mt-4 flex items-start gap-2">
                <Info size={16} className="shrink-0 mt-0.5" />
                Tax documents are generated at the end of each tax year. Use the Reports page to generate custom reports.
              </p>
            </div>

            {/* Disclaimer */}
            <div className="glass-card rounded-2xl p-4 border-yellow-500/30">
              <div className="flex items-start space-x-3">
                <WarningCircle size={20} weight="regular" className="text-yellow-600 dark:text-yellow-400 mt-0.5" />
                <div className="text-sm text-yellow-800 dark:text-yellow-200">
                  <p className="font-medium mb-1">Tax Disclaimer</p>
                  <p>
                    The information provided is for educational purposes only and
                    should not be considered tax advice. Tax savings estimates are
                    based on your selected bracket and may not reflect your actual
                    tax situation. Please consult with a qualified tax professional
                    for advice specific to your situation.
                  </p>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
    </AuthenticatedLayout>
  );
}
