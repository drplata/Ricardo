/**
 * ChartModeToggle — switches between Simple and Expert chart modes.
 *
 * Persists preference to localStorage.
 *
 * Phase K.1.1
 */
"use client";

import { cn } from "@/lib/utils";
import type { ChartMode } from "./types";

/* ── Props ────────────────────────────────────────────────────────────────── */

interface ChartModeToggleProps {
  mode: ChartMode;
  onModeChange: (mode: ChartMode) => void;
}

/* ── Component ───────────────────────────────────────────────────────────── */

export function ChartModeToggle({ mode, onModeChange }: ChartModeToggleProps) {
  const handleChange = (newMode: ChartMode) => {
    onModeChange(newMode);
    try {
      localStorage.setItem("chart-mode", newMode);
    } catch {
      // SSR or storage error — ignore
    }
  };

  return (
    <div className="flex items-center bg-muted/50 rounded-lg p-0.5 border border-border">
      <button
        onClick={() => handleChange("simple")}
        className={cn(
          "px-3 py-1.5 text-xs font-medium rounded-md transition-all duration-200",
          mode === "simple"
            ? "bg-primary text-primary-foreground shadow-sm"
            : "text-muted-foreground hover:text-foreground",
        )}
      >
        📊 Simple
      </button>
      <button
        onClick={() => handleChange("expert")}
        className={cn(
          "px-3 py-1.5 text-xs font-medium rounded-md transition-all duration-200",
          mode === "expert"
            ? "bg-primary text-primary-foreground shadow-sm"
            : "text-muted-foreground hover:text-foreground",
        )}
      >
        🔬 Expert
      </button>
    </div>
  );
}

/* ── Hook ─────────────────────────────────────────────────────────────────── */

/**
 * Reads the persisted chart mode from localStorage.
 * Returns "simple" as default.
 */
export function getPersistedChartMode(): ChartMode {
  if (typeof window === "undefined") return "simple";
  try {
    const stored = localStorage.getItem("chart-mode");
    if (stored === "simple" || stored === "expert") return stored;
  } catch {
    // SSR or storage error
  }
  return "simple";
}
