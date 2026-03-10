/**
 * ChartModeContext — global context for chart mode preference (Simple / Expert).
 *
 * Persists the user&apos;s preference in localStorage under `chart-mode`.
 * Default: "simple" for new users.
 *
 * Phase K.1
 */
"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

/* ── Types ────────────────────────────────────────────────────────────────── */

export type ChartMode = "simple" | "expert";

interface ChartModeContextValue {
  mode: ChartMode;
  setMode: (mode: ChartMode) => void;
  toggleMode: () => void;
}

/* ── Context ──────────────────────────────────────────────────────────────── */

const ChartModeContext = createContext<ChartModeContextValue | undefined>(
  undefined,
);

/* ── Storage helpers ──────────────────────────────────────────────────────── */

const STORAGE_KEY = "chart-mode";

function readPersistedMode(): ChartMode {
  if (typeof window === "undefined") return "simple";
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === "simple" || stored === "expert") return stored;
  } catch {
    // SSR or storage error
  }
  return "simple";
}

function persistMode(mode: ChartMode): void {
  try {
    localStorage.setItem(STORAGE_KEY, mode);
  } catch {
    // SSR or storage error — ignore
  }
}

/* ── Provider ─────────────────────────────────────────────────────────────── */

export function ChartModeProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<ChartMode>("simple");

  // Hydrate from localStorage after mount (avoids SSR mismatch)
  useEffect(() => {
    setModeState(readPersistedMode());
  }, []);

  const setMode = useCallback((newMode: ChartMode) => {
    setModeState(newMode);
    persistMode(newMode);
  }, []);

  const toggleMode = useCallback(() => {
    setModeState((prev) => {
      const next = prev === "simple" ? "expert" : "simple";
      persistMode(next);
      return next;
    });
  }, []);

  return (
    <ChartModeContext.Provider value={{ mode, setMode, toggleMode }}>
      {children}
    </ChartModeContext.Provider>
  );
}

/* ── Hook ─────────────────────────────────────────────────────────────────── */

export function useChartMode(): ChartModeContextValue {
  const ctx = useContext(ChartModeContext);
  if (!ctx) {
    throw new Error("useChartMode must be used within a ChartModeProvider");
  }
  return ctx;
}

/* ── Standalone Toggle Component ──────────────────────────────────────────── */

interface ChartModeToggleProps {
  className?: string;
}

/**
 * Pill toggle that reads/writes chart mode via context.
 * Drop into any page that renders charts.
 */
export function ChartModeToggle({ className }: ChartModeToggleProps) {
  const { mode, setMode } = useChartMode();

  return (
    <div
      className={`flex items-center bg-muted/50 rounded-lg p-0.5 border border-border ${className ?? ""}`}
    >
      <button
        onClick={() => setMode("simple")}
        className={`px-3 py-1.5 text-xs font-medium rounded-md transition-all duration-200 ${
          mode === "simple"
            ? "bg-primary text-primary-foreground shadow-sm"
            : "text-muted-foreground hover:text-foreground"
        }`}
      >
        📊 Simple
      </button>
      <button
        onClick={() => setMode("expert")}
        className={`px-3 py-1.5 text-xs font-medium rounded-md transition-all duration-200 ${
          mode === "expert"
            ? "bg-primary text-primary-foreground shadow-sm"
            : "text-muted-foreground hover:text-foreground"
        }`}
      >
        🔬 Expert
      </button>
    </div>
  );
}
