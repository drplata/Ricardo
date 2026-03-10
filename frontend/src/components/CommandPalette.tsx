"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  MagnifyingGlass,
  ChartLineUp,
  Briefcase,
  File,
  ArrowRight,
} from "@phosphor-icons/react";
import { marketApi } from "@/lib/api";
import type { SearchResultItem } from "@/types/api";
import { cn } from "@/lib/utils";

// ─── Inline sidebar search ──────────────────────────────────────────────────

interface SidebarSearchProps {
  /** Ref forwarded so parent can call .focus() on Cmd+K */
  inputRef?: React.RefObject<HTMLInputElement | null>;
  /** Close mobile sidebar after navigation (optional) */
  onNavigate?: () => void;
}

export function SidebarSearch({ inputRef, onNavigate }: SidebarSearchProps) {
  const router = useRouter();
  const localRef = useRef<HTMLInputElement>(null);
  const ref = inputRef ?? localRef;
  const wrapperRef = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [open, setOpen] = useState(false);
  const debounceRef = useRef<ReturnType<typeof setTimeout>>();

  // Click outside to close
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  // Debounced search
  const doSearch = useCallback(async (q: string) => {
    if (q.length < 2) {
      setResults([]);
      return;
    }
    setLoading(true);
    try {
      const data = await marketApi.globalSearch(q);
      const combined = [
        ...(data.pages ?? []),
        ...(data.tickers ?? []),
        ...(data.strategies ?? []),
      ];
      setResults(combined);
      setSelectedIndex(0);
    } catch {
      setResults([]);
    } finally {
      setLoading(false);
    }
  }, []);

  const handleChange = (value: string) => {
    setQuery(value);
    setOpen(true);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => doSearch(value), 200);
  };

  const navigate = (href: string) => {
    setOpen(false);
    setQuery("");
    setResults([]);
    onNavigate?.();
    router.push(href);
  };

  // Keyboard navigation
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((i) => Math.min(i + 1, results.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter" && results[selectedIndex]) {
      e.preventDefault();
      navigate(results[selectedIndex].href);
    } else if (e.key === "Escape") {
      setOpen(false);
      (ref as React.RefObject<HTMLInputElement>).current?.blur();
    }
  };

  const iconForType = (type: string) => {
    switch (type) {
      case "ticker":
        return <ChartLineUp size={16} className="text-emerald-500 shrink-0" />;
      case "strategy":
        return <Briefcase size={16} className="text-blue-500 shrink-0" />;
      default:
        return <File size={16} className="text-muted-foreground shrink-0" />;
    }
  };

  return (
    <div ref={wrapperRef} className="relative">
      {/* Compact search input */}
      <div className="relative">
        <MagnifyingGlass
          size={16}
          weight="regular"
          className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground pointer-events-none"
        />
        <input
          ref={ref as React.RefObject<HTMLInputElement>}
          type="text"
          value={query}
          onChange={(e) => handleChange(e.target.value)}
          onFocus={() => query.length >= 2 && setOpen(true)}
          onKeyDown={handleKeyDown}
          placeholder="Search... ⌘K"
          aria-label="Search commands, tickers, and pages"
          className="w-full pl-8 pr-3 py-2 text-sm bg-muted/50 border border-border rounded-lg
                     placeholder:text-muted-foreground/60 focus:ring-2 focus:ring-ring
                     focus:border-primary focus:bg-background transition-colors"
        />
      </div>

      {/* Dropdown results */}
      {open && query.length >= 2 && (
        <div className="absolute z-50 left-0 right-0 mt-1 bg-card rounded-lg shadow-card-hover border border-border max-h-72 overflow-y-auto">
          {loading && (
            <div className="px-3 py-4 text-center text-xs text-muted-foreground">
              Searching...
            </div>
          )}

          {!loading && results.length === 0 && (
            <div className="px-3 py-4 text-center text-xs text-muted-foreground">
              No results for &ldquo;{query}&rdquo;
            </div>
          )}

          {!loading &&
            results.map((item, i) => (
              <button
                key={`${item.type}-${item.href}-${i}`}
                onClick={() => navigate(item.href)}
                className={cn(
                  "flex w-full items-center gap-2 px-3 py-2 text-left text-sm transition-colors border-b border-border/30 last:border-0",
                  i === selectedIndex
                    ? "bg-primary/10 text-primary"
                    : "text-foreground hover:bg-muted/50"
                )}
              >
                {iconForType(item.type)}
                <div className="min-w-0 flex-1">
                  <div className="truncate text-xs font-medium">{item.title}</div>
                  {item.subtitle && (
                    <div className="truncate text-[11px] text-muted-foreground">
                      {item.subtitle}
                    </div>
                  )}
                </div>
                {i === selectedIndex && (
                  <ArrowRight size={12} className="shrink-0 text-primary" />
                )}
              </button>
            ))}
        </div>
      )}
    </div>
  );
}

// ─── Legacy floating overlay (kept for backwards compatibility) ──────────────

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
}

/**
 * @deprecated Use `SidebarSearch` instead. This floating overlay is kept
 * for backwards compatibility but the primary UX is the sidebar search.
 */
export function CommandPalette({ open, onClose }: CommandPaletteProps) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const debounceRef = useRef<ReturnType<typeof setTimeout>>();

  // Focus input when opened
  useEffect(() => {
    if (open) {
      setQuery("");
      setResults([]);
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [open]);

  // Debounced search
  const doSearch = useCallback(async (q: string) => {
    if (q.length < 2) {
      setResults([]);
      return;
    }
    setLoading(true);
    try {
      const data = await marketApi.globalSearch(q);
      const combined = [
        ...(data.pages ?? []),
        ...(data.tickers ?? []),
        ...(data.strategies ?? []),
      ];
      setResults(combined);
      setSelectedIndex(0);
    } catch {
      setResults([]);
    } finally {
      setLoading(false);
    }
  }, []);

  const handleChange = (value: string) => {
    setQuery(value);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => doSearch(value), 200);
  };

  const navigate = (href: string) => {
    onClose();
    router.push(href);
  };

  // Keyboard navigation
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((i) => Math.min(i + 1, results.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter" && results[selectedIndex]) {
      e.preventDefault();
      navigate(results[selectedIndex].href);
    } else if (e.key === "Escape") {
      onClose();
    }
  };

  if (!open) return null;

  const iconForType = (type: string) => {
    switch (type) {
      case "ticker":
        return <ChartLineUp size={18} className="text-emerald-500 shrink-0" />;
      case "strategy":
        return <Briefcase size={18} className="text-blue-500 shrink-0" />;
      default:
        return <File size={18} className="text-muted-foreground shrink-0" />;
    }
  };

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Palette */}
      <div className="fixed inset-x-0 top-[15%] z-50 mx-auto w-full max-w-lg px-4">
        <div className="overflow-hidden rounded-xl border border-border bg-card shadow-2xl">
          {/* Search input */}
          <div className="flex items-center gap-3 border-b border-border px-4 py-3">
            <MagnifyingGlass size={20} className="text-muted-foreground shrink-0" />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => handleChange(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Search tickers, strategies, pages..."
              aria-label="Search commands"
              className="flex-1 bg-transparent text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 rounded placeholder:text-muted-foreground"
            />
          </div>

          {/* Results */}
          <div className="max-h-72 overflow-y-auto py-2">
            {loading && (
              <div className="px-4 py-6 text-center text-sm text-muted-foreground">
                Searching...
              </div>
            )}

            {!loading && query.length >= 2 && results.length === 0 && (
              <div className="px-4 py-6 text-center text-sm text-muted-foreground">
                No results for &ldquo;{query}&rdquo;
              </div>
            )}

            {!loading &&
              results.map((item, i) => (
                <button
                  key={`${item.type}-${item.href}-${i}`}
                  onClick={() => navigate(item.href)}
                  className={cn(
                    "flex w-full items-center gap-3 px-4 py-2.5 text-left text-sm transition-colors",
                    i === selectedIndex
                      ? "bg-primary/10 text-primary"
                      : "text-foreground hover:bg-muted"
                  )}
                >
                  {iconForType(item.type)}
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium">{item.title}</div>
                    {item.subtitle && (
                      <div className="truncate text-xs text-muted-foreground">
                        {item.subtitle}
                      </div>
                    )}
                  </div>
                  <span className="shrink-0 rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium uppercase text-muted-foreground">
                    {item.type}
                  </span>
                  {i === selectedIndex && (
                    <ArrowRight size={14} className="shrink-0 text-primary" />
                  )}
                </button>
              ))}

            {!loading && query.length < 2 && (
              <div className="px-4 py-6 text-center text-sm text-muted-foreground">
                Type at least 2 characters to search
              </div>
            )}
          </div>

          {/* Footer hint */}
          <div className="flex items-center justify-between border-t border-border px-4 py-2 text-[11px] text-muted-foreground">
            <span>
              <kbd className="rounded border border-border bg-muted px-1">&uarr;&darr;</kbd>{" "}
              navigate &nbsp;
              <kbd className="rounded border border-border bg-muted px-1">&crarr;</kbd>{" "}
              select &nbsp;
              <kbd className="rounded border border-border bg-muted px-1">esc</kbd>{" "}
              close
            </span>
          </div>
        </div>
      </div>
    </>
  );
}
