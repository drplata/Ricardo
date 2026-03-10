"use client";

import { useI18n, SUPPORTED_LOCALES, LOCALE_LABELS, type Locale } from "@/lib/i18n";
import { GlobeHemisphereWest } from "@phosphor-icons/react";
import { useState, useRef, useEffect, useCallback } from "react";
import { cn } from "@/lib/utils";

export function LanguageSwitcher({ compact = false }: { compact?: boolean }) {
  const { locale, setLocale } = useI18n();
  const [open, setOpen] = useState(false);
  const [openAbove, setOpenAbove] = useState(true);
  const ref = useRef<HTMLDivElement>(null);
  const btnRef = useRef<HTMLButtonElement>(null);

  // Close on outside click
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  // Decide direction: open above only if there's enough room (>200px above button)
  const toggle = useCallback(() => {
    if (!open && btnRef.current) {
      const rect = btnRef.current.getBoundingClientRect();
      setOpenAbove(rect.top > 200);
    }
    setOpen((prev) => !prev);
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        ref={btnRef}
        onClick={toggle}
        className={cn(
          "flex items-center gap-2 rounded-lg transition-colors",
          compact
            ? "p-2 hover:bg-muted"
            : "px-3 py-2 hover:bg-muted text-sm"
        )}
        aria-label="Change language"
        title="Change language"
      >
        <GlobeHemisphereWest size={18} weight="regular" className="text-muted-foreground" />
        {!compact && (
          <span className="text-muted-foreground font-medium">
            {locale.toUpperCase()}
          </span>
        )}
      </button>

      {open && (
        <div
          className={cn(
            "absolute right-0 w-40 rounded-lg border bg-popover shadow-card-elevated z-[60] py-1 max-h-56 overflow-y-auto",
            openAbove ? "bottom-full mb-2" : "top-full mt-2"
          )}
        >
          {SUPPORTED_LOCALES.map((loc) => (
            <button
              key={loc}
              onClick={() => {
                setLocale(loc as Locale);
                setOpen(false);
              }}
              className={cn(
                "w-full px-3 py-2 text-left text-sm hover:bg-muted transition-colors flex items-center justify-between",
                locale === loc && "font-semibold text-primary"
              )}
            >
              <span>{LOCALE_LABELS[loc]}</span>
              {locale === loc && (
                <span className="text-xs text-primary">✓</span>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
