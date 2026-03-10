/**
 * JurisdictionDisclaimer — reusable banner that shows jurisdiction-specific
 * disclaimers on trading, analysis, and strategy pages.
 *
 * Uses the *optional* jurisdiction hook so it gracefully renders nothing
 * when mounted outside JurisdictionProvider (e.g. in unit tests).
 *
 * Usage:
 *   <JurisdictionDisclaimer type="general_risk" />
 *   <JurisdictionDisclaimer type="ai_disclaimer" />
 *   <JurisdictionDisclaimer type="not_financial_advice" />
 */
"use client";

import { useState } from "react";
import { Info, X, WarningCircle } from "@phosphor-icons/react";
import { useJurisdictionOptional } from "@/contexts/JurisdictionContext";
import { cn } from "@/lib/utils";
import type { ComplianceDisclaimers } from "@/types/api";

type DisclaimerType = keyof ComplianceDisclaimers;

interface JurisdictionDisclaimerProps {
  /** Which disclaimer to show (maps to backend DisclaimerText fields). */
  type: DisclaimerType;
  /** Optional override for the variant style. */
  variant?: "info" | "warning";
  /** Allow the user to dismiss the banner. Defaults to true. */
  dismissible?: boolean;
  /** Additional CSS classes. */
  className?: string;
}

export function JurisdictionDisclaimer({
  type,
  variant = "info",
  dismissible = true,
  className,
}: JurisdictionDisclaimerProps) {
  const ctx = useJurisdictionOptional();
  const [dismissed, setDismissed] = useState(false);

  // Gracefully render nothing when outside the provider or still loading
  if (!ctx || ctx.isLoading || dismissed || !ctx.disclaimers) return null;

  const text = ctx.disclaimers[type];
  if (!text) return null;

  const isWarning = variant === "warning";
  const Icon = isWarning ? WarningCircle : Info;

  return (
    <div
      role="status"
      className={cn(
        "rounded-lg border px-4 py-3 text-sm flex items-start gap-3",
        isWarning
          ? "bg-amber-500/10 border-amber-500/30 text-amber-700 dark:text-amber-300"
          : "bg-blue-500/10 border-blue-500/30 text-blue-700 dark:text-blue-300",
        className,
      )}
    >
      <Icon size={18} weight="fill" className="shrink-0 mt-0.5" />
      <p className="flex-1 leading-relaxed">{text}</p>
      {dismissible && (
        <button
          onClick={() => setDismissed(true)}
          className="shrink-0 p-0.5 rounded hover:bg-black/10 dark:hover:bg-white/10 transition-colors"
          aria-label="Dismiss disclaimer"
        >
          <X size={14} weight="bold" />
        </button>
      )}
    </div>
  );
}

/**
 * PaperTradingBanner — shows when live trading is disabled for the jurisdiction.
 */
export function PaperTradingBanner({ className }: { className?: string }) {
  const ctx = useJurisdictionOptional();

  // Gracefully render nothing when outside the provider
  if (!ctx || ctx.isLoading || ctx.isFeatureEnabled("live_trading")) return null;

  return (
    <div
      role="alert"
      className={cn(
        "rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm",
        "flex items-center gap-3 text-amber-700 dark:text-amber-300",
        className,
      )}
    >
      <WarningCircle size={20} weight="fill" className="shrink-0" />
      <div>
        <span className="font-semibold">Paper Trading Only</span>
        <span className="ml-1.5">
          Live trading is not available in your jurisdiction. All orders are
          simulated.
        </span>
      </div>
    </div>
  );
}
