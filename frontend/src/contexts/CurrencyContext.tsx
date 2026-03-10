/**
 * CurrencyContext — global context for user's display currency preference.
 *
 * Reads the user's preferred currency from localStorage ("preferred-currency").
 * Fetches exchange rates from the backend's currency-conversion endpoint and
 * exposes helpers that any component can use to display monetary values in the
 * user's chosen currency.
 *
 * Default: "USD" (no conversion applied).
 */
"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api } from "@/lib/api";
import { safeNum } from "@/lib/utils";

/* ── Types ────────────────────────────────────────────────────────────────── */

export type CurrencyCode =
  | "USD"
  | "EUR"
  | "GBP"
  | "JPY"
  | "MXN"
  | "CAD"
  | "AUD"
  | "CHF"
  | "SGD"
  | "HKD"
  | "CNY"
  | "INR"
  | "BRL"
  | "KRW"
  | "SEK"
  | "NOK"
  | "NZD"
  | "ZAR";

/** Maps each currency to the best locale for Intl.NumberFormat output. */
const CURRENCY_LOCALES: Record<string, string> = {
  USD: "en-US",
  EUR: "de-DE",
  GBP: "en-GB",
  JPY: "ja-JP",
  MXN: "es-MX",
  CAD: "en-CA",
  AUD: "en-AU",
  CHF: "de-CH",
  SGD: "en-SG",
  HKD: "zh-HK",
  CNY: "zh-CN",
  INR: "en-IN",
  BRL: "pt-BR",
  KRW: "ko-KR",
  SEK: "sv-SE",
  NOK: "nb-NO",
  NZD: "en-NZ",
  ZAR: "en-ZA",
};

interface CurrencyContextValue {
  /** The user's currently selected display currency. */
  currency: CurrencyCode;
  /** Update the display currency (persisted to localStorage). */
  setCurrency: (code: CurrencyCode) => void;
  /** The locale string matching the current currency (e.g. "de-DE" for EUR). */
  locale: string;
  /** Exchange rate from USD to the user's currency. 1.0 if USD. */
  rate: number;
  /** Whether exchange rates are still loading. */
  loading: boolean;
  /**
   * Convert a USD amount to the display currency and format it.
   * Equivalent to `formatCurrency(value * rate, currency, locale)`.
   */
  formatMoney: (usdValue: number, opts?: FormatMoneyOpts) => string;
  /**
   * Format a large USD number with abbreviation (e.g. $1.2B → €1.1B).
   */
  formatLarge: (usdValue: number) => string;
  /**
   * Convert a raw USD number to the display currency without formatting.
   */
  convert: (usdValue: number) => number;
}

interface FormatMoneyOpts {
  /** Override min/max fraction digits (default 2, 0 for JPY/KRW). */
  decimals?: number;
  /** If true, skip currency conversion (value is already in target currency). */
  alreadyConverted?: boolean;
}

/* ── Storage ──────────────────────────────────────────────────────────────── */

const STORAGE_KEY = "preferred-currency";

function readCurrency(): CurrencyCode {
  if (typeof window === "undefined") return "USD";
  try {
    const val = localStorage.getItem(STORAGE_KEY);
    if (val && val in CURRENCY_LOCALES) return val as CurrencyCode;
  } catch {
    /* SSR or quota error */
  }
  return "USD";
}

/* ── Context ──────────────────────────────────────────────────────────────── */

const CurrencyContext = createContext<CurrencyContextValue | undefined>(
  undefined,
);

/* ── Provider ─────────────────────────────────────────────────────────────── */

export function CurrencyProvider({ children }: { children: ReactNode }) {
  const [currency, setCurrencyState] = useState<CurrencyCode>("USD");
  const [rate, setRate] = useState(1);
  const [loading, setLoading] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  // Hydrate from localStorage on mount
  useEffect(() => {
    setCurrencyState(readCurrency());
  }, []);

  // Fetch exchange rate whenever currency changes
  useEffect(() => {
    if (currency === "USD") {
      setRate(1);
      return;
    }

    // Cancel previous in-flight request
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;

    setLoading(true);

    api
      .get("/currency/rate", {
        params: { from: "USD", to: currency },
        signal: ctrl.signal,
      })
      .then((res) => {
        const r = Number(res.data?.rate);
        setRate(Number.isFinite(r) && r > 0 ? r : 1);
      })
      .catch((err) => {
        if (err?.name !== "CanceledError") {
          // Fallback: try Frankfurter directly (no backend needed)
          fetchFrankfurterRate(currency)
            .then(setRate)
            .catch(() => setRate(1));
        }
      })
      .finally(() => setLoading(false));

    return () => ctrl.abort();
  }, [currency]);

  const setCurrency = useCallback((code: CurrencyCode) => {
    setCurrencyState(code);
    try {
      localStorage.setItem(STORAGE_KEY, code);
    } catch {
      /* quota error */
    }
  }, []);

  const locale = CURRENCY_LOCALES[currency] || "en-US";

  const convert = useCallback(
    (usdValue: number) => safeNum(usdValue) * rate,
    [rate],
  );

  const formatMoney = useCallback(
    (usdValue: number, opts?: FormatMoneyOpts) => {
      const v = opts?.alreadyConverted
        ? safeNum(usdValue)
        : safeNum(usdValue) * rate;
      const decimals =
        opts?.decimals ?? (currency === "JPY" || currency === "KRW" ? 0 : 2);
      return new Intl.NumberFormat(locale, {
        style: "currency",
        currency,
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      }).format(v);
    },
    [rate, currency, locale],
  );

  const formatLarge = useCallback(
    (usdValue: number) => {
      const v = safeNum(usdValue) * rate;
      const symbol =
        new Intl.NumberFormat(locale, {
          style: "currency",
          currency,
          maximumFractionDigits: 0,
        })
          .formatToParts(0)
          .find((p) => p.type === "currency")?.value ?? "$";

      if (Math.abs(v) >= 1e12) return `${symbol}${(v / 1e12).toFixed(2)}T`;
      if (Math.abs(v) >= 1e9) return `${symbol}${(v / 1e9).toFixed(2)}B`;
      if (Math.abs(v) >= 1e6) return `${symbol}${(v / 1e6).toFixed(2)}M`;
      if (Math.abs(v) >= 1e3) return `${symbol}${(v / 1e3).toFixed(2)}K`;
      return formatMoney(usdValue);
    },
    [rate, currency, locale, formatMoney],
  );

  const value = useMemo<CurrencyContextValue>(
    () => ({
      currency,
      setCurrency,
      locale,
      rate,
      loading,
      formatMoney,
      formatLarge,
      convert,
    }),
    [currency, setCurrency, locale, rate, loading, formatMoney, formatLarge, convert],
  );

  return (
    <CurrencyContext.Provider value={value}>
      {children}
    </CurrencyContext.Provider>
  );
}

/* ── Hook ─────────────────────────────────────────────────────────────────── */

export function useCurrency(): CurrencyContextValue {
  const ctx = useContext(CurrencyContext);
  if (!ctx) {
    throw new Error("useCurrency must be used within a CurrencyProvider");
  }
  return ctx;
}

/* ── Direct Frankfurter fallback (no backend needed) ──────────────────── */

async function fetchFrankfurterRate(to: string): Promise<number> {
  const res = await fetch(
    `https://api.frankfurter.app/latest?from=USD&to=${to}`,
  );
  const data = await res.json();
  const r = data?.rates?.[to];
  return typeof r === "number" && r > 0 ? r : 1;
}
