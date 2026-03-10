import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Merge Tailwind CSS classes with clsx
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Coerce any value to a finite number, returning a fallback for
 * null / undefined / NaN / Infinity.  Use this whenever a value
 * originates from an API response and might not match the declared
 * TypeScript type at runtime.
 */
export function safeNum(v: unknown, fallback: number = 0): number {
  const num = Number(v);
  return Number.isFinite(num) ? num : fallback;
}

/** Maps currency codes to appropriate locale for Intl.NumberFormat. */
const CURRENCY_LOCALE_MAP: Record<string, string> = {
  USD: "en-US", EUR: "de-DE", GBP: "en-GB", JPY: "ja-JP", MXN: "es-MX",
  CAD: "en-CA", AUD: "en-AU", CHF: "de-CH", SGD: "en-SG", HKD: "zh-HK",
  CNY: "zh-CN", INR: "en-IN", BRL: "pt-BR", KRW: "ko-KR", SEK: "sv-SE",
  NOK: "nb-NO", NZD: "en-NZ", ZAR: "en-ZA",
};

/**
 * Read the user's preferred display currency from localStorage.
 * Returns "USD" during SSR or when no preference is saved.
 */
export function getPreferredCurrency(): string {
  if (typeof window === "undefined") return "USD";
  try {
    return localStorage.getItem("preferred-currency") || "USD";
  } catch {
    return "USD";
  }
}

/**
 * Format a number as currency.
 *
 * When called without explicit `currency`/`locale` arguments, reads the
 * user's preferred display currency from localStorage so that existing
 * callers across the app automatically respect the Regional preference
 * without any code changes.
 *
 * NOTE: This does **not** convert the value — it only changes the symbol
 * and formatting.  For conversion + formatting, use the `useCurrency()`
 * hook's `formatMoney()` helper instead.
 */
export function formatCurrency(
  value: number,
  currency?: string,
  locale?: string
): string {
  const cur = currency || getPreferredCurrency();
  const loc = locale || CURRENCY_LOCALE_MAP[cur] || "en-US";
  const decimals = cur === "JPY" || cur === "KRW" ? 0 : 2;
  return new Intl.NumberFormat(loc, {
    style: "currency",
    currency: cur,
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(safeNum(value));
}

/**
 * Format a number as percentage
 */
export function formatPercent(value: number, decimals: number = 2): string {
  const v = safeNum(value);
  const sign = v >= 0 ? "+" : "";
  return `${sign}${v.toFixed(decimals)}%`;
}

/**
 * Format a large number with abbreviations.
 *
 * Uses the user's preferred currency symbol instead of hardcoded "$".
 */
export function formatLargeNumber(value: number): string {
  const v = safeNum(value);
  const cur = getPreferredCurrency();
  const loc = CURRENCY_LOCALE_MAP[cur] || "en-US";
  // Extract just the currency symbol via Intl
  const sym =
    new Intl.NumberFormat(loc, { style: "currency", currency: cur, maximumFractionDigits: 0 })
      .formatToParts(0)
      .find((p) => p.type === "currency")?.value ?? "$";

  if (Math.abs(v) >= 1e12) return `${sym}${(v / 1e12).toFixed(2)}T`;
  if (Math.abs(v) >= 1e9) return `${sym}${(v / 1e9).toFixed(2)}B`;
  if (Math.abs(v) >= 1e6) return `${sym}${(v / 1e6).toFixed(2)}M`;
  if (Math.abs(v) >= 1e3) return `${sym}${(v / 1e3).toFixed(2)}K`;
  return `${sym}${v.toFixed(2)}`;
}

/**
 * Read the user's preferred locale for date/time formatting.
 * Derives from the preferred currency to keep formatting consistent.
 */
function getPreferredLocale(): string {
  return CURRENCY_LOCALE_MAP[getPreferredCurrency()] || "en-US";
}

/**
 * Format a date using the user's locale preference.
 */
export function formatDate(
  date: Date | string,
  options?: Intl.DateTimeFormatOptions
): string {
  const d = typeof date === "string" ? new Date(date) : date;
  return d.toLocaleDateString(getPreferredLocale(), {
    year: "numeric",
    month: "short",
    day: "numeric",
    ...options,
  });
}

/**
 * Format a date with time using the user's locale preference.
 */
export function formatDateTime(date: Date | string): string {
  const d = typeof date === "string" ? new Date(date) : date;
  return d.toLocaleString(getPreferredLocale(), {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/**
 * Get relative time (e.g., "2 hours ago")
 */
export function formatRelativeTime(date: Date | string): string {
  const d = typeof date === "string" ? new Date(date) : date;
  const now = new Date();
  const diffInSeconds = Math.floor((now.getTime() - d.getTime()) / 1000);

  if (diffInSeconds < 60) return "just now";
  if (diffInSeconds < 3600) return `${Math.floor(diffInSeconds / 60)}m ago`;
  if (diffInSeconds < 86400) return `${Math.floor(diffInSeconds / 3600)}h ago`;
  if (diffInSeconds < 604800) return `${Math.floor(diffInSeconds / 86400)}d ago`;
  return formatDate(d);
}

/**
 * Truncate text with ellipsis
 */
export function truncate(text: string, length: number): string {
  if (text.length <= length) return text;
  return text.slice(0, length) + "...";
}

/**
 * Generate a random ID
 */
export function generateId(): string {
  return Math.random().toString(36).substring(2, 15);
}

/**
 * Sleep for a specified duration
 */
export function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Debounce a function
 */
export function debounce<T extends (...args: unknown[]) => unknown>(
  func: T,
  wait: number
): (...args: Parameters<T>) => void {
  let timeout: NodeJS.Timeout;
  return function executedFunction(...args: Parameters<T>) {
    const later = () => {
      clearTimeout(timeout);
      func(...args);
    };
    clearTimeout(timeout);
    timeout = setTimeout(later, wait);
  };
}

/**
 * Check if we're on the client side
 */
export const isClient = typeof window !== "undefined";

/**
 * Get color class based on value (positive = green, negative = red)
 */
export function getValueColor(value: number): string {
  if (value > 0) return "text-green-500 dark:text-green-400";
  if (value < 0) return "text-red-500 dark:text-red-400";
  return "text-muted-foreground";
}

/**
 * Get background color class based on value
 */
export function getValueBgColor(value: number): string {
  if (value > 0) return "bg-green-500/10";
  if (value < 0) return "bg-red-500/10";
  return "bg-muted";
}
