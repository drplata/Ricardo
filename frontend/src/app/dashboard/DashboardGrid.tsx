/**
 * DashboardGrid — Responsive drag-and-drop grid for dashboard widgets.
 *
 * Uses react-grid-layout under the hood.  In edit-mode the user can
 * drag handles and resize widgets; in view-mode the layout is locked.
 *
 * Batch 6
 */
"use client";

import React, { useMemo, useCallback } from "react";
import {
  Responsive,
  WidthProvider,
  type Layout,
  type LayoutItem,
  type ResponsiveLayouts,
} from "react-grid-layout/legacy";
import {
  DotsSixVertical,
  X,
  ArrowsOutSimple,
} from "@phosphor-icons/react";
import { cn } from "@/lib/utils";

import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";

const ResponsiveGridLayout = WidthProvider(Responsive);

/* ── Types ────────────────────────────────────────────────────────────── */

export interface DashboardGridProps {
  /** Current layout items (must match children keys) */
  layout: LayoutItem[];
  /** Widget IDs that are currently visible */
  visibleWidgets: string[];
  /** Called when layout changes (drag / resize) */
  onLayoutChange: (layout: LayoutItem[]) => void;
  /** Called when a widget is removed */
  onRemoveWidget: (id: string) => void;
  /** Whether editing (drag + resize enabled) */
  isEditing: boolean;
  /** Mapping of widget ID → rendered React element */
  widgetMap: Record<string, React.ReactNode>;
}

/* ── Breakpoints matching Tailwind defaults ──────────────────────────── */

const BREAKPOINTS = { lg: 1200, md: 996, sm: 768, xs: 480, xxs: 0 };
const COLS = { lg: 12, md: 12, sm: 6, xs: 4, xxs: 2 };

/* ── Component ────────────────────────────────────────────────────────── */

export function DashboardGrid({
  layout,
  visibleWidgets,
  onLayoutChange,
  onRemoveWidget,
  isEditing,
  widgetMap,
}: DashboardGridProps) {
  // Only include layout items for visible widgets
  const filteredLayout = useMemo(
    () => layout.filter((l) => visibleWidgets.includes(l.i)),
    [layout, visibleWidgets],
  );

  const handleLayoutChange = useCallback(
    (_current: Layout, allLayouts: ResponsiveLayouts) => {
      // We only persist the lg breakpoint (the rest auto-scale)
      const lgLayout = allLayouts.lg;
      if (lgLayout) {
        onLayoutChange([...lgLayout]);
      } else {
        onLayoutChange([..._current]);
      }
    },
    [onLayoutChange],
  );

  return (
    <ResponsiveGridLayout
      className="dashboard-grid"
      layouts={{ lg: filteredLayout }}
      breakpoints={BREAKPOINTS}
      cols={COLS}
      rowHeight={56}
      margin={[16, 16] as const}
      containerPadding={[0, 0] as const}
      isDraggable={isEditing}
      isResizable={isEditing}
      draggableHandle=".widget-drag-handle"
      onLayoutChange={handleLayoutChange}
      useCSSTransforms
      compactType="vertical"
    >
      {visibleWidgets.map((id) => (
        <div key={id} className="relative group/widget">
          {/* Edit-mode overlay controls */}
          {isEditing && (
            <div className="absolute top-0 left-0 right-0 z-10 flex items-center justify-between px-2 py-1 bg-gradient-to-b from-black/30 to-transparent rounded-t-2xl pointer-events-none">
              {/* Drag handle */}
              <div className="widget-drag-handle cursor-grab active:cursor-grabbing pointer-events-auto p-1 rounded hover:bg-white/10 transition-colors">
                <DotsSixVertical
                  size={16}
                  weight="bold"
                  className="text-white/80"
                />
              </div>
              {/* Remove button */}
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onRemoveWidget(id);
                }}
                className="pointer-events-auto p-1 rounded hover:bg-red-500/30 transition-colors"
                title="Remove widget"
              >
                <X size={14} weight="bold" className="text-white/70 hover:text-red-300" />
              </button>
            </div>
          )}

          {/* Editing border glow */}
          {isEditing && (
            <div className="absolute inset-0 rounded-2xl border-2 border-dashed border-[#720886]/40 pointer-events-none z-[5]" />
          )}

          {/* Widget content */}
          <div className="h-full overflow-hidden rounded-2xl">
            {widgetMap[id] ?? (
              <div className="h-full flex items-center justify-center text-muted-foreground text-sm">
                Widget &ldquo;{id}&rdquo; not found
              </div>
            )}
          </div>
        </div>
      ))}
    </ResponsiveGridLayout>
  );
}
