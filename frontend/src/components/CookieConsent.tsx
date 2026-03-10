"use client";

import { useState, useEffect, useCallback } from "react";
import { Cookie, ShieldCheck, ChartBar, X } from "@phosphor-icons/react";

/* ── Types ──────────────────────────────────────────── */

interface CookiePreferences {
  necessary: true; // always on
  analytics: boolean;
  timestamp: string;
}

const STORAGE_KEY = "cookie-consent";

/* ── Public helpers (importable by other modules) ───── */

/**
 * Returns whether the user has given analytics cookie consent.
 * Returns `false` if no decision has been recorded yet.
 */
export function hasAnalyticsConsent(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return false;
    const prefs: CookiePreferences = JSON.parse(raw);
    return prefs.analytics === true;
  } catch {
    return false;
  }
}

/**
 * Returns whether the user has made any consent decision (accept or decline).
 */
export function hasConsentDecision(): boolean {
  if (typeof window === "undefined") return false;
  return localStorage.getItem(STORAGE_KEY) !== null;
}

/* ── Component ──────────────────────────────────────── */

export function CookieConsent() {
  const [visible, setVisible] = useState(false);
  const [showDetails, setShowDetails] = useState(false);

  useEffect(() => {
    // Only show banner if no consent decision has been recorded
    if (!hasConsentDecision()) {
      // Small delay so it doesn't flash on initial page load
      const timer = setTimeout(() => setVisible(true), 800);
      return () => clearTimeout(timer);
    }
  }, []);

  const savePreferences = useCallback((analytics: boolean) => {
    const prefs: CookiePreferences = {
      necessary: true,
      analytics,
      timestamp: new Date().toISOString(),
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs));
    setVisible(false);

    // Dispatch a custom event so Sentry can react without a page reload
    window.dispatchEvent(new CustomEvent("cookie-consent-updated", { detail: prefs }));
  }, []);

  const handleAcceptAll = useCallback(() => savePreferences(true), [savePreferences]);
  const handleDeclineAnalytics = useCallback(() => savePreferences(false), [savePreferences]);

  if (!visible) return null;

  return (
    <div
      role="dialog"
      aria-label="Cookie consent"
      aria-modal="false"
      className="fixed bottom-0 inset-x-0 z-[60] p-4 sm:p-6 animate-in slide-in-from-bottom-full duration-500"
    >
      <div className="max-w-2xl mx-auto bg-card border border-border rounded-xl shadow-2xl p-5 sm:p-6">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 mb-3">
          <div className="flex items-center gap-2.5">
            <Cookie weight="duotone" className="w-6 h-6 text-primary flex-shrink-0" />
            <h2 className="font-heading font-semibold text-base sm:text-lg text-foreground">
              Cookie Preferences
            </h2>
          </div>
          <button
            onClick={handleDeclineAnalytics}
            className="p-1.5 rounded-full text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
            aria-label="Decline optional cookies and close"
          >
            <X weight="bold" className="w-4 h-4" />
          </button>
        </div>

        {/* Description */}
        <p className="text-sm text-muted-foreground mb-4 leading-relaxed">
          We use essential cookies to keep the platform running and optional analytics
          cookies to improve your experience. You can change your preferences anytime
          from our{" "}
          <a href="/privacy" className="text-primary underline hover:no-underline">
            Privacy Policy
          </a>{" "}
          page.
        </p>

        {/* Details toggle */}
        {showDetails && (
          <div className="mb-4 space-y-3">
            <div className="flex items-start gap-3 p-3 rounded-lg bg-muted/50 border border-border">
              <ShieldCheck weight="duotone" className="w-5 h-5 text-green-500 mt-0.5 flex-shrink-0" />
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-foreground">Essential</span>
                  <span className="text-xs text-muted-foreground bg-muted px-2 py-0.5 rounded-full">
                    Always on
                  </span>
                </div>
                <p className="text-xs text-muted-foreground mt-1">
                  Authentication, security, and core platform functionality.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3 p-3 rounded-lg bg-muted/50 border border-border">
              <ChartBar weight="duotone" className="w-5 h-5 text-primary mt-0.5 flex-shrink-0" />
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-foreground">Analytics</span>
                  <span className="text-xs text-muted-foreground bg-muted px-2 py-0.5 rounded-full">
                    Optional
                  </span>
                </div>
                <p className="text-xs text-muted-foreground mt-1">
                  Error tracking via Sentry to identify and fix bugs faster. No advertising or
                  third-party marketing trackers.
                </p>
              </div>
            </div>
          </div>
        )}

        {/* Actions */}
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 sm:gap-3">
          <button
            onClick={handleAcceptAll}
            className="btn-primary px-5 py-2.5 text-sm font-semibold rounded-lg whitespace-nowrap"
          >
            Accept All
          </button>
          <button
            onClick={handleDeclineAnalytics}
            className="px-5 py-2.5 text-sm font-medium rounded-lg border border-border bg-background text-foreground hover:bg-muted transition-colors whitespace-nowrap"
          >
            Essential Only
          </button>
          <button
            onClick={() => setShowDetails((prev) => !prev)}
            className="px-4 py-2.5 text-sm text-muted-foreground hover:text-foreground transition-colors whitespace-nowrap"
          >
            {showDetails ? "Hide details" : "Show details"}
          </button>
        </div>
      </div>
    </div>
  );
}
