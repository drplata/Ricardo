"use client";

import type { ReactNode } from "react";
import type { AnalysisTab } from "../types";
import {
  Info,
  ChartLine,
  ChartPie,
  ChartBar,
  ChatCircle,
  Users,
} from "@phosphor-icons/react";

/** Tab metadata: id, label, icon. */
const TAB_CONFIG: { id: AnalysisTab; label: string; icon: ReactNode; activeClass?: string }[] = [
  { id: "overview", label: "Overview", icon: <Info size={20} weight="regular" className="inline-block mr-2" /> },
  { id: "fundamental", label: "Fundamental", icon: <ChartPie size={20} weight="regular" className="inline-block mr-2" /> },
  { id: "technical", label: "Technical", icon: <ChartBar size={20} weight="regular" className="inline-block mr-2" /> },
  { id: "sentiment", label: "Sentiment", icon: <ChatCircle size={20} weight="regular" className="inline-block mr-2" /> },
  {
    id: "committee",
    label: "AI Committee",
    icon: <Users size={20} weight="regular" className="inline-block mr-2" />,
    activeClass: "text-purple-600 dark:text-purple-400 border-purple-600 dark:border-purple-400 bg-purple-50/50 dark:bg-purple-500/10",
  },
];

const DEFAULT_ACTIVE = "text-primary border-b-2 border-primary bg-primary/5";
const INACTIVE = "text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors";

interface AnalysisTabsProps {
  activeTab: AnalysisTab;
  onChange: (tab: AnalysisTab) => void;
}

/**
 * Accessible tab bar for the Analysis page.
 *
 * Renders 5 tabs with proper ARIA roles and keyboard support.
 * The active tab is reflected in the parent via `onChange`.
 */
export function AnalysisTabs({ activeTab, onChange }: AnalysisTabsProps) {
  return (
    <div role="tablist" aria-label="Analysis tabs" className="flex border-b border-border overflow-x-auto">
      {TAB_CONFIG.map(({ id, label, icon, activeClass }) => {
        const isActive = activeTab === id;
        return (
          <button
            key={id}
            role="tab"
            id={`tab-${id}`}
            aria-selected={isActive}
            aria-controls={`tabpanel-${id}`}
            tabIndex={isActive ? 0 : -1}
            onClick={() => onChange(id)}
            onKeyDown={(e) => {
              const idx = TAB_CONFIG.findIndex((t) => t.id === id);
              if (e.key === "ArrowRight") {
                e.preventDefault();
                const next = TAB_CONFIG[(idx + 1) % TAB_CONFIG.length];
                if (next) onChange(next.id);
              } else if (e.key === "ArrowLeft") {
                e.preventDefault();
                const prev = TAB_CONFIG[(idx - 1 + TAB_CONFIG.length) % TAB_CONFIG.length];
                if (prev) onChange(prev.id);
              }
            }}
            className={`flex-1 min-w-[120px] px-4 sm:px-6 py-4 text-center font-medium whitespace-nowrap ${
              isActive ? (activeClass ?? DEFAULT_ACTIVE) : INACTIVE
            }`}
          >
            {icon}
            <span className="hidden sm:inline">{label}</span>
          </button>
        );
      })}
    </div>
  );
}
