/**
 * WidgetPicker — dropdown panel for toggling dashboard widgets on/off.
 *
 * Batch 6
 */
"use client";

import React, { useState, useRef, useEffect } from "react";
import {
  Plus,
  Check,
  Minus,
  ArrowCounterClockwise,
  GridFour,
  X,
} from "@phosphor-icons/react";
import { cn } from "@/lib/utils";
import { WIDGET_DEFS, type WidgetDef } from "./widget-registry";

/* ── Types ────────────────────────────────────────────────────────────── */

interface WidgetPickerProps {
  visibleWidgets: string[];
  onToggleWidget: (id: string) => void;
  onResetLayout: () => void;
}

/* ── Component ────────────────────────────────────────────────────────── */

export function WidgetPicker({
  visibleWidgets,
  onToggleWidget,
  onResetLayout,
}: WidgetPickerProps) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  // Click-outside to close
  useEffect(() => {
    if (!open) return;
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  // Escape to close
  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        className={cn(
          "inline-flex items-center gap-2 px-3 py-2 rounded-xl text-sm font-medium",
          "border transition-all",
          open
            ? "bg-[#720886]/20 border-[#720886]/40 text-[#c77ddb]"
            : "border-border bg-card/80 text-muted-foreground hover:text-foreground hover:border-[#720886]/30",
        )}
        title="Manage widgets"
      >
        <GridFour size={16} weight="bold" />
        Widgets
      </button>

      {open && (
        <div
          className={cn(
            "absolute right-0 top-full mt-2 z-50",
            "w-80 max-h-[70vh] overflow-y-auto",
            "rounded-2xl border border-border bg-card/95 backdrop-blur-xl",
            "shadow-2xl shadow-black/20",
          )}
        >
          {/* Header */}
          <div className="px-4 py-3 border-b border-border flex items-center justify-between sticky top-0 bg-card/95 backdrop-blur-xl rounded-t-2xl z-10">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-widest">
              Dashboard Widgets
            </span>
            <button
              onClick={() => setOpen(false)}
              className="p-1 rounded hover:bg-muted/50 transition-colors"
            >
              <X size={14} className="text-muted-foreground" />
            </button>
          </div>

          {/* Widget list */}
          <div className="p-2">
            {WIDGET_DEFS.map((widget: WidgetDef) => {
              const isActive = visibleWidgets.includes(widget.id);
              return (
                <button
                  key={widget.id}
                  onClick={() => onToggleWidget(widget.id)}
                  className={cn(
                    "w-full flex items-center gap-3 px-3 py-2.5 rounded-xl",
                    "text-left transition-all",
                    isActive
                      ? "bg-[#720886]/10 hover:bg-[#720886]/15"
                      : "hover:bg-muted/50",
                  )}
                >
                  <span className="text-lg leading-none">{widget.icon}</span>
                  <div className="flex-1 min-w-0">
                    <p
                      className={cn(
                        "text-sm font-medium",
                        isActive ? "text-foreground" : "text-muted-foreground",
                      )}
                    >
                      {widget.name}
                    </p>
                    <p className="text-[10px] text-muted-foreground/60 truncate">
                      {widget.description}
                    </p>
                  </div>
                  <div
                    className={cn(
                      "w-6 h-6 rounded-lg flex items-center justify-center",
                      "transition-colors",
                      isActive
                        ? "bg-[#720886] text-white"
                        : "bg-muted text-muted-foreground/50",
                    )}
                  >
                    {isActive ? (
                      <Check size={12} weight="bold" />
                    ) : (
                      <Plus size={12} weight="bold" />
                    )}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Reset button */}
          <div className="px-4 py-3 border-t border-border">
            <button
              onClick={() => {
                onResetLayout();
                setOpen(false);
              }}
              className="flex items-center gap-2 text-xs text-muted-foreground hover:text-foreground transition-colors"
            >
              <ArrowCounterClockwise size={12} weight="bold" />
              Reset to default layout
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
