"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { marketApi } from "@/lib/api";
import { cn } from "@/lib/utils";
import {
  MagnifyingGlass,
  ArrowsClockwise,
  Funnel,
  CaretDown,
  X,
} from "@phosphor-icons/react";

// ─── Types ───────────────────────────────────────────────────────────────────

export type AssetType = "stocks" | "options" | "crypto" | "etf" | "forex";

export interface TickerSearchResult {
  symbol: string;
  name: string;
  exchange?: string;
}

export interface TickerSearchProps {
  /** Called when the user selects a ticker */
  onSelect: (symbol: string, name?: string) => void;
  /** Current value displayed in the input (controlled) */
  value?: string;
  /** Placeholder text */
  placeholder?: string;
  /** Additional class names for the outer wrapper */
  className?: string;
  /** Show popular stocks quick-pick buttons (default: true) */
  showPopular?: boolean;
  /** Show the asset type filter button (default: true) */
  showFilter?: boolean;
  /** Label above the input */
  label?: string;
  /** Minimum characters to trigger search (default: 1) */
  minChars?: number;
  /** Auto-uppercase input (default: true) */
  autoUppercase?: boolean;
  /** Extra compact mode for inline use (smaller padding) */
  compact?: boolean;
  /** Auto focus the input */
  autoFocus?: boolean;
  /** Allow submitting typed text directly on Enter (default: false) */
  allowFreeText?: boolean;
  /** Max results in dropdown (default: 8) */
  maxResults?: number;
  /** Currently selected symbol for highlight */
  selectedSymbol?: string | null;
}

// ─── Popular Stocks ──────────────────────────────────────────────────────────

const POPULAR_STOCKS = [
  { symbol: "AAPL", name: "Apple" },
  { symbol: "MSFT", name: "Microsoft" },
  { symbol: "GOOGL", name: "Google" },
  { symbol: "AMZN", name: "Amazon" },
  { symbol: "NVDA", name: "NVIDIA" },
  { symbol: "META", name: "Meta" },
  { symbol: "TSLA", name: "Tesla" },
  { symbol: "JPM", name: "JPMorgan" },
];

const ASSET_TYPE_OPTIONS: { value: AssetType; label: string; emoji: string }[] = [
  { value: "stocks", label: "Stocks", emoji: "📈" },
  { value: "etf", label: "ETFs", emoji: "📊" },
  { value: "options", label: "Options", emoji: "⚡" },
  { value: "crypto", label: "Crypto", emoji: "🪙" },
  { value: "forex", label: "Forex", emoji: "💱" },
];

// ─── Component ───────────────────────────────────────────────────────────────

export function TickerSearch({
  onSelect,
  value = "",
  placeholder = "Search ticker (e.g., AAPL) or company name...",
  className,
  showPopular = true,
  showFilter = true,
  label,
  minChars = 1,
  autoUppercase = true,
  compact = false,
  autoFocus = false,
  allowFreeText = false,
  maxResults = 8,
  selectedSymbol = null,
}: TickerSearchProps) {
  const [query, setQuery] = useState(value);
  const [showDropdown, setShowDropdown] = useState(false);
  const [showFilterPanel, setShowFilterPanel] = useState(false);
  const [activeFilter, setActiveFilter] = useState<AssetType | null>(null);
  const [activeIndex, setActiveIndex] = useState(-1);
  const wrapperRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listboxId = "ticker-search-listbox";

  // Sync external value changes
  useEffect(() => {
    setQuery(value);
  }, [value]);

  // Debounced search query — only fires API call after 300ms of no typing
  const [debouncedQuery, setDebouncedQuery] = useState(query);
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query), 300);
    return () => clearTimeout(timer);
  }, [query]);

  // Auto-suggest from API
  const { data: searchResults, isLoading: isSearching } = useQuery({
    queryKey: ["tickerSearch", debouncedQuery, activeFilter],
    queryFn: () => {
      // Build search query — optionally append filter hint
      const searchTerm = activeFilter && activeFilter !== "stocks"
        ? `${debouncedQuery} ${activeFilter}`
        : debouncedQuery;
      return marketApi.search(searchTerm);
    },
    enabled: debouncedQuery.length >= minChars && showDropdown,
    staleTime: 30_000,
  });

  // Extract ticker results — normalises { results }, { data }, or bare-array shapes
  const results: TickerSearchResult[] = (() => {
    if (!searchResults) return [];
    const sr = searchResults as unknown as Record<string, unknown>;
    const raw = Array.isArray(sr)
      ? (sr as unknown[])
      : ((sr.results ?? sr.data ?? []) as unknown[]);
    if (!Array.isArray(raw)) return [];
    return raw.slice(0, maxResults).map((item) => {
      const r = item as Record<string, unknown>;
      return {
        symbol: String(r.symbol ?? ""),
        name: String(r.name ?? ""),
        exchange: r.exchange ? String(r.exchange) : undefined,
      };
    });
  })();

  // Reset keyboard index when results change
  useEffect(() => {
    setActiveIndex(-1);
  }, [results.length, debouncedQuery]);

  // Click outside to close
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) {
        setShowDropdown(false);
        setShowFilterPanel(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const handleSelect = useCallback(
    (symbol: string, name?: string) => {
      setQuery(symbol);
      setShowDropdown(false);
      setShowFilterPanel(false);
      onSelect(symbol, name);
    },
    [onSelect],
  );

  const handleInputChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const val = autoUppercase ? e.target.value.toUpperCase() : e.target.value;
      setQuery(val);
      setShowDropdown(true);
    },
    [autoUppercase],
  );

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLInputElement>) => {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setShowDropdown(true);
        setActiveIndex((prev) => (prev < results.length - 1 ? prev + 1 : 0));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIndex((prev) => (prev > 0 ? prev - 1 : results.length - 1));
      } else if (e.key === "Enter") {
        if (activeIndex >= 0 && results[activeIndex]) {
          handleSelect(results[activeIndex]!.symbol, results[activeIndex]!.name);
        } else if (results.length > 0) {
          handleSelect(results[0]!.symbol, results[0]!.name);
        } else if (allowFreeText && query.trim()) {
          handleSelect(query.trim().toUpperCase());
        }
      } else if (e.key === "Escape") {
        setShowDropdown(false);
        setShowFilterPanel(false);
        setActiveIndex(-1);
      }
    },
    [results, handleSelect, allowFreeText, query, activeIndex],
  );

  const toggleFilter = useCallback(() => {
    setShowFilterPanel((prev) => !prev);
  }, []);

  const selectFilter = useCallback((filter: AssetType) => {
    setActiveFilter((prev) => (prev === filter ? null : filter));
    // Re-focus search after filter selection
    inputRef.current?.focus();
  }, []);

  return (
    <div ref={wrapperRef} className={cn("w-full", className)}>
      {/* Label */}
      {label && (
        <label className="block text-sm font-medium text-foreground mb-2">
          {label}
        </label>
      )}

      {/* Search Input Row */}
      <div className="relative flex items-center gap-2">
        <div className="relative flex-1">
          <MagnifyingGlass
            size={compact ? 16 : 20}
            weight="regular"
            className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground pointer-events-none"
          />
          <input
            ref={inputRef}
            type="text"
            role="combobox"
            aria-expanded={showDropdown && results.length > 0}
            aria-autocomplete="list"
            aria-controls={listboxId}
            aria-activedescendant={
              activeIndex >= 0 ? `ticker-option-${activeIndex}` : undefined
            }
            value={query}
            onChange={handleInputChange}
            onFocus={() => query.length >= minChars && setShowDropdown(true)}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            autoFocus={autoFocus}
            className={cn(
              "w-full border border-border rounded-lg focus:ring-2 focus:ring-ring focus:border-primary bg-background text-foreground",
              compact ? "pl-9 pr-4 py-2 text-sm" : "pl-10 pr-4 py-3",
            )}
          />
          {isSearching && (
            <div className="absolute right-3 top-1/2 -translate-y-1/2">
              <ArrowsClockwise
                size={compact ? 16 : 20}
                weight="regular"
                className="text-muted-foreground animate-spin"
              />
            </div>
          )}

          {/* ─── Search Results Dropdown ─── */}
          {showDropdown && query.length >= minChars && results.length > 0 && (
            <div
              id={listboxId}
              role="listbox"
              aria-label="Search results"
              className="absolute z-30 w-full mt-1 bg-card rounded-lg shadow-card-hover border border-border max-h-64 overflow-y-auto"
            >
              {results.map((result, index) => (
                <button
                  id={`ticker-option-${index}`}
                  key={result.symbol}
                  role="option"
                  aria-selected={index === activeIndex}
                  onClick={() => handleSelect(result.symbol, result.name)}
                  className={cn(
                    "w-full px-4 py-2.5 text-left hover:bg-muted/50 flex items-center justify-between border-b border-border/50 last:border-0 transition-colors",
                    index === activeIndex && "bg-muted/50",
                  )}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-semibold text-sm text-foreground">
                      {result.symbol}
                    </span>
                    <span className="text-muted-foreground text-sm truncate">
                      {result.name}
                    </span>
                  </div>
                  {result.exchange && (
                    <span className="text-xs text-muted-foreground shrink-0 ml-2">
                      {result.exchange}
                    </span>
                  )}
                </button>
              ))}
            </div>
          )}

          {/* No results message */}
          {showDropdown && query.length >= minChars && !isSearching && results.length === 0 && query.length >= 2 && (
            <div className="absolute z-30 w-full mt-1 bg-card rounded-lg shadow-card-hover border border-border p-4 text-center text-sm text-muted-foreground">
              No results found for &quot;{query}&quot;
            </div>
          )}
        </div>

        {/* Filter Button */}
        {showFilter && (
          <button
            onClick={toggleFilter}
            className={cn(
              "flex items-center gap-1.5 border rounded-lg transition-colors shrink-0",
              compact ? "px-3 py-2 text-sm" : "px-4 py-3",
              activeFilter
                ? "border-primary bg-primary/5 text-primary"
                : "border-border bg-background text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
            title="Filter by asset type"
          >
            <Funnel size={compact ? 16 : 18} weight={activeFilter ? "fill" : "regular"} />
            {activeFilter ? (
              <span className="text-sm font-medium capitalize">{activeFilter}</span>
            ) : (
              <CaretDown size={14} weight="bold" />
            )}
          </button>
        )}
      </div>

      {/* ─── Filter Panel (expandable) ─── */}
      {showFilter && showFilterPanel && (
        <div className="mt-2 p-3 bg-card border border-border rounded-lg shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Asset Type
            </span>
            {activeFilter && (
              <button
                onClick={() => setActiveFilter(null)}
                className="text-xs text-muted-foreground hover:text-foreground flex items-center gap-1"
              >
                <X size={12} /> Clear
              </button>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {ASSET_TYPE_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                onClick={() => selectFilter(opt.value)}
                className={cn(
                  "px-3 py-1.5 rounded-full text-sm font-medium transition-colors border",
                  activeFilter === opt.value
                    ? "bg-primary/10 text-primary border-primary/30"
                    : "bg-muted text-foreground hover:bg-muted/80 border-transparent",
                )}
              >
                <span className="mr-1.5">{opt.emoji}</span>
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* ─── Popular Stocks ─── */}
      {showPopular && (
        <div className={cn("flex flex-wrap items-center gap-2 sm:gap-3", compact ? "mt-2" : "mt-4")}>
          <span className="text-xs text-muted-foreground font-medium shrink-0">Popular:</span>
          {POPULAR_STOCKS.map((stock) => (
            <button
              key={stock.symbol}
              onClick={() => handleSelect(stock.symbol, stock.name)}
              className={cn(
                "px-3.5 py-1.5 rounded-full text-sm font-medium transition-all border shadow-sm",
                selectedSymbol === stock.symbol
                  ? "bg-primary/10 text-primary border-primary/30 shadow-primary/10"
                  : "bg-muted text-foreground hover:bg-muted/80 border-border/50 hover:border-border",
              )}
            >
              {stock.symbol}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default TickerSearch;
