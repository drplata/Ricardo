/**
 * Widget Registry — metadata, default layouts, and persistence helpers
 * for the customizable dashboard grid.
 *
 * Batch 6
 */
import type { LayoutItem } from "react-grid-layout/legacy";

/* ── Widget definition ───────────────────────────────────────────────────── */

export interface WidgetDef {
  id: string;
  name: string;
  icon: string;
  description: string;
  /** Default size in grid units (12-col) */
  defaultW: number;
  defaultH: number;
  minW?: number;
  minH?: number;
}

export const WIDGET_DEFS: WidgetDef[] = [
  {
    id: "stats",
    name: "Stats Overview",
    icon: "📊",
    description: "Portfolio value, count, S&P 500, VIX",
    defaultW: 12,
    defaultH: 3,
    minW: 6,
    minH: 3,
  },
  {
    id: "spy-chart",
    name: "S&P 500 Chart",
    icon: "📈",
    description: "3-month S&P 500 with MA20",
    defaultW: 8,
    defaultH: 5,
    minW: 4,
    minH: 4,
  },
  {
    id: "sector-chart",
    name: "Sector Bar Chart",
    icon: "📊",
    description: "Sector performance bars",
    defaultW: 4,
    defaultH: 5,
    minW: 3,
    minH: 4,
  },
  {
    id: "market-indices",
    name: "Market Indices",
    icon: "🏛️",
    description: "SPY, QQQ, DIA, VIX and more",
    defaultW: 12,
    defaultH: 2,
    minW: 6,
    minH: 2,
  },
  {
    id: "portfolios",
    name: "Your Portfolios",
    icon: "💼",
    description: "Portfolio list with returns",
    defaultW: 5,
    defaultH: 5,
    minW: 3,
    minH: 3,
  },
  {
    id: "top-movers",
    name: "Top Movers",
    icon: "⚡",
    description: "Daily gainers and losers",
    defaultW: 5,
    defaultH: 5,
    minW: 4,
    minH: 4,
  },
  {
    id: "market-news",
    name: "Market News",
    icon: "📰",
    description: "Latest financial headlines",
    defaultW: 4,
    defaultH: 6,
    minW: 3,
    minH: 4,
  },
  {
    id: "featured-strategies",
    name: "Featured Strategies",
    icon: "✨",
    description: "Top investment strategies",
    defaultW: 3,
    defaultH: 5,
    minW: 3,
    minH: 3,
  },
  {
    id: "quick-actions",
    name: "Quick Actions",
    icon: "🚀",
    description: "Options, Crypto, Tax tools",
    defaultW: 3,
    defaultH: 3,
    minW: 2,
    minH: 2,
  },
  {
    id: "macro-indicators",
    name: "Macro Indicators",
    icon: "🌍",
    description: "Fed Funds, 10Y, CPI, GDP",
    defaultW: 3,
    defaultH: 4,
    minW: 3,
    minH: 3,
  },
  {
    id: "sector-performance",
    name: "Sector Performance",
    icon: "📋",
    description: "Sector change list with bars",
    defaultW: 3,
    defaultH: 4,
    minW: 3,
    minH: 3,
  },
];

/* ── Default layout ──────────────────────────────────────────────────────── */

export const DEFAULT_LAYOUT: LayoutItem[] = [
  { i: "stats", x: 0, y: 0, w: 12, h: 3 },
  { i: "spy-chart", x: 0, y: 3, w: 8, h: 5 },
  { i: "sector-chart", x: 8, y: 3, w: 4, h: 5 },
  { i: "market-indices", x: 0, y: 8, w: 12, h: 2 },
  { i: "portfolios", x: 0, y: 10, w: 5, h: 5 },
  { i: "top-movers", x: 5, y: 10, w: 4, h: 5 },
  { i: "market-news", x: 0, y: 15, w: 5, h: 6 },
  { i: "featured-strategies", x: 9, y: 10, w: 3, h: 5 },
  { i: "quick-actions", x: 5, y: 15, w: 4, h: 3 },
  { i: "macro-indicators", x: 9, y: 15, w: 3, h: 4 },
  { i: "sector-performance", x: 5, y: 18, w: 4, h: 4 },
];

/* ── Default visible widget IDs ──────────────────────────────────────────── */

export const DEFAULT_VISIBLE_IDS = WIDGET_DEFS.map((w) => w.id);

/* ── Persistence helpers (localStorage + server sync) ─────────────────────── */

const LAYOUT_KEY = "dashboard-layout-v1";
const VISIBLE_KEY = "dashboard-visible-v1";

export function loadLayout(): LayoutItem[] | null {
  try {
    const raw = localStorage.getItem(LAYOUT_KEY);
    return raw ? (JSON.parse(raw) as LayoutItem[]) : null;
  } catch {
    return null;
  }
}

/** Debounce timer for server sync to avoid excessive API calls */
let _saveTimer: ReturnType<typeof setTimeout> | null = null;

export function saveLayout(layout: LayoutItem[]): void {
  try {
    localStorage.setItem(LAYOUT_KEY, JSON.stringify(layout));
    // Debounced server sync — persists after 2s of inactivity
    if (_saveTimer) clearTimeout(_saveTimer);
    _saveTimer = setTimeout(() => {
      _syncLayoutToServer(layout).catch(() => {/* non-critical */});
    }, 2000);
  } catch {}
}

export function loadVisibleWidgets(): string[] | null {
  try {
    const raw = localStorage.getItem(VISIBLE_KEY);
    return raw ? (JSON.parse(raw) as string[]) : null;
  } catch {
    return null;
  }
}

export function saveVisibleWidgets(ids: string[]): void {
  try {
    localStorage.setItem(VISIBLE_KEY, JSON.stringify(ids));
  } catch {}
}

export function resetLayout(): void {
  try {
    localStorage.removeItem(LAYOUT_KEY);
    localStorage.removeItem(VISIBLE_KEY);
  } catch {}
}

/* ── Server sync helpers ─────────────────────────────────────────────────── */

async function _syncLayoutToServer(layout: LayoutItem[]): Promise<void> {
  const token = typeof window !== "undefined"
    ? localStorage.getItem("auth-storage") ? JSON.parse(localStorage.getItem("auth-storage") || "{}").state?.token : null
    : null;
  if (!token) return;

  const visibleRaw = localStorage.getItem(VISIBLE_KEY);
  const visibleWidgets: string[] = visibleRaw ? JSON.parse(visibleRaw) : DEFAULT_VISIBLE_IDS;

  const baseUrl = process.env.NEXT_PUBLIC_API_URL || "";
  await fetch(`${baseUrl}/users/dashboard-layout`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      layouts: layout,
      visible_widgets: visibleWidgets,
    }),
  });
}

/**
 * Load layout from the server (called once on mount).
 * Returns null if not available — caller falls back to localStorage/default.
 */
export async function loadLayoutFromServer(): Promise<{ layouts: LayoutItem[]; visible_widgets: string[] } | null> {
  try {
    const stored = typeof window !== "undefined" ? localStorage.getItem("auth-storage") : null;
    const token = stored ? JSON.parse(stored)?.state?.token : null;
    if (!token) return null;

    const baseUrl = process.env.NEXT_PUBLIC_API_URL || "";
    const res = await fetch(`${baseUrl}/users/dashboard-layout`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) return null;
    const data = await res.json();
    if (data.layouts?.length > 0) return data;
    return null;
  } catch {
    return null;
  }
}
