/**
 * JurisdictionContext — global context for feature-flag gating based on user jurisdiction.
 *
 * Fetches the user's enabled/disabled features from the compliance API and
 * provides a fast `isFeatureEnabled()` lookup that sidebar nav, page guards,
 * and disclaimer banners can consume.
 *
 * Jurisdiction code is read from the auth store (set on login / profile).
 * Feature data is cached in memory — no localStorage (rules may change server-side).
 */
"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useAuthStore, complianceApi } from "@/lib/api";
import type {
  FeatureFlagName,
  JurisdictionCode,
  ComplianceDisclaimers,
} from "@/types/api";

/* ── Types ────────────────────────────────────────────────────────────────── */

interface JurisdictionContextValue {
  /** The user's current jurisdiction code (e.g. "us", "uk"). */
  jurisdiction: JurisdictionCode;
  /** Whether the feature config is still being fetched. */
  isLoading: boolean;
  /** Set of features enabled for this jurisdiction. */
  enabledFeatures: Set<FeatureFlagName>;
  /** Check if a specific feature is enabled. Returns true when loading (optimistic). */
  isFeatureEnabled: (feature: FeatureFlagName) => boolean;
  /** Jurisdiction-specific disclaimers from the backend. */
  disclaimers: ComplianceDisclaimers | null;
  /** Manually refetch feature config (e.g. after jurisdiction change). */
  refetch: () => Promise<void>;
}

/* ── Context ──────────────────────────────────────────────────────────────── */

const JurisdictionContext = createContext<JurisdictionContextValue | undefined>(
  undefined,
);

/* ── Provider ─────────────────────────────────────────────────────────────── */

export function JurisdictionProvider({ children }: { children: ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const jurisdiction: JurisdictionCode =
    (user?.jurisdiction as JurisdictionCode) || "other";

  const [enabledFeatures, setEnabledFeatures] = useState<Set<FeatureFlagName>>(
    new Set(),
  );
  const [disclaimers, setDisclaimers] = useState<ComplianceDisclaimers | null>(
    null,
  );
  const [isLoading, setIsLoading] = useState(true);

  const fetchFeatures = useCallback(async () => {
    if (!user) {
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    try {
      const [featuresRes, disclaimersRes] = await Promise.allSettled([
        complianceApi.getUserFeatures(),
        complianceApi.getDisclaimers(),
      ]);

      if (featuresRes.status === "fulfilled") {
        const enabled = featuresRes.value.enabled || [];
        setEnabledFeatures(new Set(enabled as FeatureFlagName[]));
      }

      if (disclaimersRes.status === "fulfilled") {
        // Use the keyed dict returned by the backend
        setDisclaimers(disclaimersRes.value.disclaimer_texts ?? null);
      }
    } catch {
      // On error, allow all features (fail-open for UX)
      setEnabledFeatures(new Set());
    } finally {
      setIsLoading(false);
    }
  }, [user]);

  // Fetch on mount and when jurisdiction changes
  useEffect(() => {
    fetchFeatures();
  }, [fetchFeatures, jurisdiction]);

  const isFeatureEnabled = useCallback(
    (feature: FeatureFlagName): boolean => {
      // While loading, be optimistic (don't flash disabled state)
      if (isLoading) return true;
      // If no features loaded (error / no user), allow all
      if (enabledFeatures.size === 0 && !user) return true;
      return enabledFeatures.has(feature);
    },
    [isLoading, enabledFeatures, user],
  );

  const value = useMemo<JurisdictionContextValue>(
    () => ({
      jurisdiction,
      isLoading,
      enabledFeatures,
      isFeatureEnabled,
      disclaimers,
      refetch: fetchFeatures,
    }),
    [
      jurisdiction,
      isLoading,
      enabledFeatures,
      isFeatureEnabled,
      disclaimers,
      fetchFeatures,
    ],
  );

  return (
    <JurisdictionContext.Provider value={value}>
      {children}
    </JurisdictionContext.Provider>
  );
}

/* ── Hooks ────────────────────────────────────────────────────────────────── */

/** Strict version — throws if used outside JurisdictionProvider. */
export function useJurisdiction(): JurisdictionContextValue {
  const ctx = useContext(JurisdictionContext);
  if (!ctx) {
    throw new Error(
      "useJurisdiction must be used within a JurisdictionProvider",
    );
  }
  return ctx;
}

/** Safe version — returns null when outside the provider (for non-critical UI). */
export function useJurisdictionOptional(): JurisdictionContextValue | null {
  return useContext(JurisdictionContext) ?? null;
}
