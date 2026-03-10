/**
 * DrawingToolbar — toolbar for drawing tools on the chart.
 *
 * Supports: crosshair, trendline, horizontal line, ray, fibonacci,
 * rectangle, text annotation.
 *
 * Phase K.3
 */
"use client";

import { useState, useCallback } from "react";
import { cn } from "@/lib/utils";
import {
  DRAWING_TOOLS,
  type DrawingToolType,
  type ChartDrawing,
} from "./types";

/* ── Color palette ──────────────────────────────────────────────────────── */

const COLORS = [
  "#ef4444",
  "#f59e0b",
  "#22c55e",
  "#3b82f6",
  "#a855f7",
  "#ec4899",
  "#14b8a6",
  "#f97316",
  "#ffffff",
  "#a1a1aa",
];

/* ── Props ────────────────────────────────────────────────────────────────── */

interface DrawingToolbarProps {
  activeTool: DrawingToolType | null;
  onToolSelect: (tool: DrawingToolType | null) => void;
  drawings: ChartDrawing[];
  onClearDrawings: () => void;
  onUndoDrawing: () => void;
  selectedColor: string;
  onColorChange: (color: string) => void;
  orientation?: "vertical" | "horizontal";
}

/* ── Component ───────────────────────────────────────────────────────────── */

export function DrawingToolbar({
  activeTool,
  onToolSelect,
  drawings,
  onClearDrawings,
  onUndoDrawing,
  selectedColor,
  onColorChange,
  orientation = "vertical",
}: DrawingToolbarProps) {
  const [showColorPicker, setShowColorPicker] = useState(false);

  const handleToolClick = useCallback(
    (tool: DrawingToolType) => {
      if (activeTool === tool) {
        onToolSelect(null); // deselect
      } else {
        onToolSelect(tool);
      }
    },
    [activeTool, onToolSelect],
  );

  const isVertical = orientation === "vertical";

  return (
    <div
      className={cn(
        "flex gap-0.5 p-1 rounded-lg border border-border bg-card/80 backdrop-blur-sm",
        isVertical ? "flex-col" : "flex-row items-center",
      )}
    >
      {/* Drawing tools */}
      {DRAWING_TOOLS.map((tool) => (
        <button
          key={tool.type}
          onClick={() => handleToolClick(tool.type)}
          className={cn(
            "relative flex items-center justify-center w-8 h-8 rounded-md text-sm transition-colors",
            activeTool === tool.type
              ? "bg-primary text-primary-foreground"
              : "text-muted-foreground hover:text-foreground hover:bg-muted",
          )}
          title={tool.label}
        >
          <span className="text-base">{tool.icon}</span>
        </button>
      ))}

      {/* Separator */}
      <div
        className={cn(
          "bg-border",
          isVertical ? "h-px w-6 self-center my-0.5" : "w-px h-6 self-center mx-0.5",
        )}
      />

      {/* Color picker */}
      <div className="relative">
        <button
          onClick={() => setShowColorPicker(!showColorPicker)}
          className="flex items-center justify-center w-8 h-8 rounded-md hover:bg-muted transition-colors"
          title="Drawing color"
        >
          <div
            className="w-4 h-4 rounded-sm border border-border"
            style={{ backgroundColor: selectedColor }}
          />
        </button>
        {showColorPicker && (
          <div
            className={cn(
              "absolute z-50 p-1.5 bg-card border border-border rounded-lg shadow-xl",
              "grid grid-cols-5 gap-1",
              isVertical ? "left-full ml-2 top-0" : "top-full mt-2 left-0",
            )}
          >
            {COLORS.map((c) => (
              <button
                key={c}
                onClick={() => {
                  onColorChange(c);
                  setShowColorPicker(false);
                }}
                className={cn(
                  "w-5 h-5 rounded-sm border transition-transform",
                  selectedColor === c
                    ? "border-foreground scale-110"
                    : "border-transparent hover:scale-110",
                )}
                style={{ backgroundColor: c }}
              />
            ))}
          </div>
        )}
      </div>

      {/* Separator */}
      <div
        className={cn(
          "bg-border",
          isVertical ? "h-px w-6 self-center my-0.5" : "w-px h-6 self-center mx-0.5",
        )}
      />

      {/* Undo */}
      <button
        onClick={onUndoDrawing}
        disabled={drawings.length === 0}
        className={cn(
          "flex items-center justify-center w-8 h-8 rounded-md text-sm transition-colors",
          drawings.length > 0
            ? "text-muted-foreground hover:text-foreground hover:bg-muted"
            : "text-muted-foreground/30 cursor-not-allowed",
        )}
        title="Undo last drawing"
      >
        ↩
      </button>

      {/* Clear all */}
      <button
        onClick={onClearDrawings}
        disabled={drawings.length === 0}
        className={cn(
          "flex items-center justify-center w-8 h-8 rounded-md text-sm transition-colors",
          drawings.length > 0
            ? "text-muted-foreground hover:text-red-400 hover:bg-muted"
            : "text-muted-foreground/30 cursor-not-allowed",
        )}
        title={`Clear all drawings (${drawings.length})`}
      >
        🗑
      </button>

      {/* Drawing count badge */}
      {drawings.length > 0 && (
        <div className="text-[9px] text-center text-muted-foreground tabular-nums">
          {drawings.length}
        </div>
      )}
    </div>
  );
}
