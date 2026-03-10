/**
 * IndicatorPanel — configurable indicator selector with parameter inputs.
 *
 * Phase K.3.2 — replaces the hardcoded indicator setup.
 */
"use client";

import { useState, useCallback } from "react";
import { cn } from "@/lib/utils";
import {
  INDICATOR_DEFS,
  type IndicatorDefinition,
  type ActiveIndicator,
} from "./types";

/* ── Helpers ─────────────────────────────────────────────────────────────── */

const CATEGORY_LABELS: Record<string, string> = {
  trend: "📈 Trend",
  momentum: "⚡ Momentum",
  volatility: "📊 Volatility",
  volume: "📦 Volume",
};

const CATEGORY_ORDER = ["trend", "momentum", "volatility", "volume"];

function makeId(key: string, params: Record<string, number>): string {
  const paramStr = Object.values(params).join("_");
  return paramStr ? `${key}_${paramStr}` : key;
}

/* ── Props ────────────────────────────────────────────────────────────────── */

interface IndicatorPanelProps {
  activeIndicators: ActiveIndicator[];
  onToggle: (indicator: ActiveIndicator) => void;
  onRemove: (id: string) => void;
  onParamChange: (id: string, params: Record<string, number>) => void;
  className?: string;
}

/* ── Component ───────────────────────────────────────────────────────────── */

export function IndicatorPanel({
  activeIndicators,
  onToggle,
  onRemove,
  onParamChange,
  className,
}: IndicatorPanelProps) {
  const [expanded, setExpanded] = useState(false);
  const [search, setSearch] = useState("");
  const [expandedParams, setExpandedParams] = useState<string | null>(null);

  const handleAdd = useCallback(
    (def: IndicatorDefinition) => {
      const params: Record<string, number> = {};
      def.params.forEach((p) => {
        params[p.name] = p.default;
      });
      const id = makeId(def.key, params);

      // Don't add duplicate
      if (activeIndicators.some((a) => a.id === id)) return;

      onToggle({
        id,
        key: def.key,
        params,
        color: def.color,
        visible: true,
      });
    },
    [activeIndicators, onToggle],
  );

  const grouped = CATEGORY_ORDER.map((cat) => ({
    category: cat,
    label: CATEGORY_LABELS[cat] ?? cat,
    indicators: INDICATOR_DEFS.filter(
      (d) =>
        d.category === cat &&
        (search === "" ||
          d.name.toLowerCase().includes(search.toLowerCase()) ||
          d.key.toLowerCase().includes(search.toLowerCase())),
    ),
  })).filter((g) => g.indicators.length > 0);

  return (
    <div className={cn("relative", className)}>
      {/* Toggle button */}
      <button
        onClick={() => setExpanded(!expanded)}
        className={cn(
          "flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md border transition-colors",
          expanded
            ? "bg-primary text-primary-foreground border-primary"
            : "bg-card text-muted-foreground border-border hover:text-foreground hover:bg-muted",
        )}
      >
        <span>📐</span>
        <span>Indicators</span>
        {activeIndicators.length > 0 && (
          <span className="bg-primary/20 text-primary px-1.5 rounded-full text-[10px] font-bold">
            {activeIndicators.length}
          </span>
        )}
      </button>

      {/* Dropdown panel */}
      {expanded && (
        <div className="absolute top-full left-0 mt-1 w-80 max-h-[480px] overflow-auto bg-card border border-border rounded-lg shadow-xl z-50">
          {/* Search */}
          <div className="sticky top-0 bg-card p-2 border-b border-border">
            <input
              type="text"
              placeholder="Search indicators..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full px-2.5 py-1.5 text-xs bg-muted border border-border rounded-md focus:outline-none focus:ring-1 focus:ring-primary"
              autoFocus
            />
          </div>

          {/* Active indicators */}
          {activeIndicators.length > 0 && (
            <div className="p-2 border-b border-border">
              <div className="text-[10px] text-muted-foreground font-semibold uppercase tracking-wider mb-1.5">
                Active
              </div>
              {activeIndicators.map((ind) => {
                const def = INDICATOR_DEFS.find((d) => d.key === ind.key);
                return (
                  <div key={ind.id} className="flex items-center justify-between py-1 group">
                    <div className="flex items-center gap-2">
                      <span
                        className="w-2.5 h-2.5 rounded-full"
                        style={{ backgroundColor: ind.color }}
                      />
                      <span className="text-xs font-medium">{def?.name ?? ind.key}</span>
                      <span className="text-[10px] text-muted-foreground font-mono">
                        ({Object.values(ind.params).join(",")})
                      </span>
                    </div>
                    <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                      {def && def.params.length > 0 && (
                        <button
                          onClick={() =>
                            setExpandedParams(expandedParams === ind.id ? null : ind.id)
                          }
                          className="text-muted-foreground hover:text-foreground text-xs px-1"
                          title="Edit parameters"
                        >
                          ⚙
                        </button>
                      )}
                      <button
                        onClick={() => onRemove(ind.id)}
                        className="text-red-400 hover:text-red-300 text-xs px-1"
                        title="Remove"
                      >
                        ✕
                      </button>
                    </div>
                  </div>
                );
              })}

              {/* Param editor */}
              {expandedParams && (() => {
                const ind = activeIndicators.find((a) => a.id === expandedParams);
                const def = ind ? INDICATOR_DEFS.find((d) => d.key === ind.key) : null;
                if (!ind || !def) return null;
                return (
                  <div className="mt-1 p-2 bg-muted/50 rounded-md border border-border">
                    <div className="text-[10px] text-muted-foreground mb-1">Parameters</div>
                    {def.params.map((p) => (
                      <div key={p.name} className="flex items-center gap-2 mb-1">
                        <label className="text-xs text-muted-foreground w-16 shrink-0">
                          {p.label}
                        </label>
                        <input
                          type="number"
                          min={p.min}
                          max={p.max}
                          step={p.step}
                          value={ind.params[p.name] ?? p.default}
                          onChange={(e) => {
                            const newParams = { ...ind.params, [p.name]: Number(e.target.value) };
                            onParamChange(ind.id, newParams);
                          }}
                          className="w-16 px-1.5 py-0.5 text-xs font-mono bg-card border border-border rounded focus:outline-none focus:ring-1 focus:ring-primary"
                        />
                      </div>
                    ))}
                  </div>
                );
              })()}
            </div>
          )}

          {/* Available indicators */}
          {grouped.map((group) => (
            <div key={group.category} className="p-2 border-b border-border last:border-b-0">
              <div className="text-[10px] text-muted-foreground font-semibold uppercase tracking-wider mb-1.5">
                {group.label}
              </div>
              {group.indicators.map((def) => {
                const isActive = activeIndicators.some((a) => a.key === def.key);
                return (
                  <button
                    key={def.key}
                    onClick={() => handleAdd(def)}
                    disabled={isActive}
                    className={cn(
                      "w-full flex items-center gap-2 px-2 py-1.5 text-xs rounded-md transition-colors text-left",
                      isActive
                        ? "opacity-40 cursor-not-allowed"
                        : "hover:bg-muted cursor-pointer",
                    )}
                  >
                    <span
                      className="w-2 h-2 rounded-full shrink-0"
                      style={{ backgroundColor: def.color }}
                    />
                    <div className="flex-1 min-w-0">
                      <div className="font-medium truncate">{def.name}</div>
                      <div className="text-[10px] text-muted-foreground truncate">
                        {def.description}
                      </div>
                    </div>
                    {def.overlay && (
                      <span className="text-[9px] text-muted-foreground bg-muted px-1 rounded shrink-0">
                        overlay
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
