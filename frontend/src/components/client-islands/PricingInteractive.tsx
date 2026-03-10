"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Check,
  X,
  ArrowRight,
} from "@phosphor-icons/react";
import { cn } from "@/lib/utils";
import { billingApi, contentApi } from "@/lib/api";
import type { ContentPricingFeature } from "@/types/api";

/* ── Helpers ── */

function FeatureValue({ value }: { value: boolean | string }) {
  if (typeof value === "string") {
    return <span className="text-sm font-medium">{value}</span>;
  }
  return value ? (
    <Check size={20} weight="bold" className="text-green-500" />
  ) : (
    <X size={18} weight="bold" className="text-muted-foreground/30" />
  );
}

/* ── Fallback data (shown while loading) ── */

const FALLBACK_FEATURES: ContentPricingFeature[] = [
  { label: "Portfolios", free: "3", starter: "10", pro: "Unlimited" },
  { label: "Strategy Explorer (all strategies)", free: true, starter: true, pro: true },
  { label: "Market data & news", free: true, starter: true, pro: true },
  { label: "AI-Powered deep analysis", free: false, starter: false, pro: true },
  { label: "Broker integration (SnapTrade)", free: false, starter: false, pro: true },
  { label: "API access", free: false, starter: false, pro: true },
];

/* ── Main client island ── */

export function PricingInteractive() {
  const [annual, setAnnual] = useState(true);

  const { data: tiersData } = useQuery({
    queryKey: ["billing-tiers"],
    queryFn: () => billingApi.getTiers(),
    staleTime: 60 * 60 * 1000, // 1 hour
  });

  const { data: featuresData } = useQuery({
    queryKey: ["content-pricing-features"],
    queryFn: () => contentApi.getPricingFeatures(),
    staleTime: 60 * 60 * 1000,
  });

  const features = featuresData?.features ?? FALLBACK_FEATURES;

  // Derive pricing from tiers API
  const tiers = tiersData?.tiers ?? [];
  const freeTier = tiers.find(t => t.name.toLowerCase() === "free");
  const starterTier = tiers.find(t => t.name.toLowerCase() === "starter");
  const proTier = tiers.find(
    t => t.name.toLowerCase() === "professional" || t.name.toLowerCase() === "pro"
  );

  const freePrice = freeTier?.monthly_price ?? 0;
  const starterMonthly = starterTier?.monthly_price ?? 15;
  const starterAnnual =
    starterTier?.annual_price ?? starterTier?.yearly_price ?? Math.round(starterMonthly * 0.8);
  const proMonthly = proTier?.monthly_price ?? 49;
  const proAnnual = proTier?.annual_price ?? proTier?.yearly_price ?? Math.round(proMonthly * 0.8);

  const starterPrice = annual ? starterAnnual : starterMonthly;
  const proPrice = annual ? proAnnual : proMonthly;

  return (
    <>
      {/* Billing Toggle */}
      <div className="inline-flex items-center gap-3 p-1.5 rounded-full bg-muted">
        <button
          onClick={() => setAnnual(false)}
          className={cn(
            "px-4 py-2 rounded-full text-sm font-medium transition-colors",
            !annual ? "bg-background shadow text-foreground" : "text-muted-foreground"
          )}
        >
          Monthly
        </button>
        <button
          onClick={() => setAnnual(true)}
          className={cn(
            "px-4 py-2 rounded-full text-sm font-medium transition-colors",
            annual ? "bg-background shadow text-foreground" : "text-muted-foreground"
          )}
        >
          Annual
          <span className="ml-1.5 text-xs text-green-600 dark:text-green-400 font-bold">
            Save 20%
          </span>
        </button>
      </div>

      {/* Pricing Cards */}
      <section className="pb-20 pt-10">
        <div className="container mx-auto px-4">
          <div className="grid md:grid-cols-3 gap-8 max-w-5xl mx-auto">
            {/* Free */}
            <div className="card p-8 flex flex-col">
              <h3 className="text-lg font-heading font-semibold mb-2">Free</h3>
              <p className="text-muted-foreground text-sm mb-6">
                Get started with the basics — perfect for beginners.
              </p>
              <div className="mb-6">
                <span className="text-4xl font-heading font-bold">${freePrice}</span>
                <span className="text-muted-foreground text-sm ml-1">/month</span>
              </div>
              <Link href="/register" className="btn-outline w-full text-center mb-8">
                Get Started
              </Link>
              <ul className="space-y-3 text-sm flex-1">
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Up to 3 portfolios
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Strategy Explorer access
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Market data &amp; news
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Basic stock analysis
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  AI Professor learning center
                </li>
              </ul>
            </div>

            {/* Starter */}
            <div className="card p-8 flex flex-col">
              <h3 className="text-lg font-heading font-semibold mb-2">Starter</h3>
              <p className="text-muted-foreground text-sm mb-6">
                For individual investors who want more.
              </p>
              <div className="mb-6">
                <span className="text-4xl font-heading font-bold">${starterPrice}</span>
                <span className="text-muted-foreground text-sm ml-1">/month</span>
                {annual && (
                  <span className="text-xs text-muted-foreground ml-2">(billed annually)</span>
                )}
              </div>
              <Link href="/register" className="btn-outline w-full text-center mb-8">
                Start Free Trial
              </Link>
              <ul className="space-y-3 text-sm flex-1">
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  <strong>Everything in Free, plus:</strong>
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Up to 10 portfolios
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Advanced charts &amp; indicators
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Paper trading
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Community strategies
                </li>
              </ul>
            </div>

            {/* Professional — Highlighted */}
            <div className="card p-8 flex flex-col border-primary border-2 relative">
              <div className="absolute -top-3 left-1/2 -translate-x-1/2 px-4 py-1 rounded-full bg-primary text-primary-foreground text-xs font-bold">
                MOST POPULAR
              </div>
              <h3 className="text-lg font-heading font-semibold mb-2">Professional</h3>
              <p className="text-muted-foreground text-sm mb-6">
                Full platform access for serious investors.
              </p>
              <div className="mb-6">
                <span className="text-4xl font-heading font-bold">${proPrice}</span>
                <span className="text-muted-foreground text-sm ml-1">/month</span>
                {annual && (
                  <span className="text-xs text-muted-foreground ml-2">(billed annually)</span>
                )}
              </div>
              <Link href="/register" className="btn-primary w-full text-center mb-8">
                Start Free Trial
                <ArrowRight size={16} weight="bold" className="ml-2" />
              </Link>
              <ul className="space-y-3 text-sm flex-1">
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  <strong>Everything in Starter, plus:</strong>
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Unlimited portfolios
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  AI-powered deep analysis
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Options pricing &amp; Greeks
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Cryptocurrency tracking
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Tax-loss harvesting tools
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Broker integration (SnapTrade)
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  Monte Carlo simulations
                </li>
                <li className="flex items-center gap-2">
                  <Check size={16} weight="bold" className="text-green-500 shrink-0" />
                  API access &amp; priority support
                </li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* Feature Comparison Table */}
      <section className="py-20 bg-muted/30">
        <div className="container mx-auto px-4">
          <h2 className="text-2xl font-heading font-bold text-center mb-10">
            Detailed Feature Comparison
          </h2>
          <div className="max-w-4xl mx-auto overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b">
                  <th className="text-left py-3 px-4 font-medium text-muted-foreground">Feature</th>
                  <th className="text-center py-3 px-4 font-semibold">Free</th>
                  <th className="text-center py-3 px-4 font-semibold">Starter</th>
                  <th className="text-center py-3 px-4 font-semibold text-primary">Professional</th>
                </tr>
              </thead>
              <tbody>
                {features.map((feature, i) => (
                  <tr key={i} className="border-b border-border/50">
                    <td className="py-3 px-4">{feature.label}</td>
                    <td className="py-3 px-4 text-center">
                      <div className="flex justify-center">
                        <FeatureValue value={feature.free} />
                      </div>
                    </td>
                    <td className="py-3 px-4 text-center">
                      <div className="flex justify-center">
                        <FeatureValue value={feature.starter} />
                      </div>
                    </td>
                    <td className="py-3 px-4 text-center bg-primary/5">
                      <div className="flex justify-center">
                        <FeatureValue value={feature.pro} />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </>
  );
}
