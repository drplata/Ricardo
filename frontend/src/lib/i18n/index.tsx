"use client";

import { createContext, useContext, useState, useCallback, useEffect, useRef, type ReactNode } from "react";
import en from "./en.json";
import es from "./es.json";
import fr from "./fr.json";
import de from "./de.json";
import pt from "./pt.json";

// Supported locales
export const SUPPORTED_LOCALES = ["en", "es", "fr", "de", "pt"] as const;
export type Locale = (typeof SUPPORTED_LOCALES)[number];

export const LOCALE_LABELS: Record<Locale, string> = {
  en: "English",
  es: "Español",
  fr: "Français",
  de: "Deutsch",
  pt: "Português",
};

// Type for nested translation keys
type TranslationDict = typeof en;

const staticTranslations: Record<Locale, TranslationDict> = {
  en,
  es,
  fr: fr as unknown as TranslationDict,
  de: de as unknown as TranslationDict,
  pt: pt as unknown as TranslationDict,
};

// Helper to get nested value by dot-separated key
function getNestedValue(obj: Record<string, unknown>, path: string): string {
  const keys = path.split(".");
  let current: unknown = obj;
  for (const key of keys) {
    if (current === undefined || current === null) return path;
    current = (current as Record<string, unknown>)[key];
  }
  return typeof current === "string" ? current : path;
}

interface I18nContextValue {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: string, params?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nContextValue | undefined>(undefined);

const STORAGE_KEY = "si-locale";

/**
 * I18nProvider — Hybrid static JSON + API-backed translations.
 *
 * 1. Renders instantly from static JSON bundles (no loading flash).
 * 2. Asynchronously fetches merged translations from the backend API.
 * 3. When the API response arrives, seamlessly swaps in the richer dict.
 *
 * If the API call fails, static JSON remains the source of truth.
 */
export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  // API translations (merged DB overrides + JSON on server) — initially null
  const [apiTranslations, setApiTranslations] = useState<Record<string, TranslationDict>>({});

  // Track fetch state per locale to avoid duplicate requests
  const fetchedLocalesRef = useRef<Set<string>>(new Set());

  // Load saved locale from localStorage
  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved && SUPPORTED_LOCALES.includes(saved as Locale)) {
        setLocaleState(saved as Locale);
      }
    } catch {
      // SSR or localStorage unavailable
    }
  }, []);

  // Fetch translations from the API when locale changes
  useEffect(() => {
    if (fetchedLocalesRef.current.has(locale)) return;
    fetchedLocalesRef.current.add(locale);

    const fetchTranslations = async () => {
      try {
        // Dynamic import to avoid circular dependency with api.ts
        const { i18nApi } = await import("@/lib/api");
        const result = await i18nApi.getTranslations(locale);
        if (result?.translations) {
          setApiTranslations((prev) => ({
            ...prev,
            [locale]: result.translations as unknown as TranslationDict,
          }));
        }
      } catch {
        // API unavailable — continue with static JSON (fail gracefully)
      }
    };

    fetchTranslations();
  }, [locale]);

  const setLocale = useCallback((newLocale: Locale) => {
    setLocaleState(newLocale);
    try {
      localStorage.setItem(STORAGE_KEY, newLocale);
    } catch {
      // localStorage unavailable
    }
    // Also set HTML lang attribute
    if (typeof document !== "undefined") {
      document.documentElement.lang = newLocale;
    }
  }, []);

  const t = useCallback(
    (key: string, params?: Record<string, string | number>): string => {
      // Priority: API translations (merged DB + JSON) > static JSON > English fallback
      const apiDict = apiTranslations[locale];
      const staticDict = staticTranslations[locale] || staticTranslations.en;

      // Try API translations first (has DB overrides merged in)
      let value = apiDict ? getNestedValue(apiDict, key) : key;

      // If API didn't have it, fall back to static JSON
      if (value === key) {
        value = getNestedValue(staticDict, key);
      }

      // If still not found and not English, fall back to English
      if (value === key && locale !== "en") {
        const enApi = apiTranslations.en;
        value = enApi ? getNestedValue(enApi, key) : key;
        if (value === key) {
          value = getNestedValue(staticTranslations.en, key);
        }
      }

      // Interpolate params: {count} → actual value
      if (params) {
        for (const [paramKey, paramValue] of Object.entries(params)) {
          value = value.replace(new RegExp(`\\{${paramKey}\\}`, "g"), String(paramValue));
        }
      }

      return value;
    },
    [locale, apiTranslations]
  );

  return (
    <I18nContext.Provider value={{ locale, setLocale, t }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n() {
  const context = useContext(I18nContext);
  if (!context) {
    throw new Error("useI18n must be used within an I18nProvider");
  }
  return context;
}

// Convenience hook that returns { t } for destructuring
export function useTranslation() {
  const { t } = useI18n();
  return { t };
}
