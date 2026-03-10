"use client";

import { useState, useEffect, useCallback } from "react";
import Link from "next/link";
import {
  Sparkle,
  ChartPie,
  Star,
  GraduationCap,
  Rocket,
  CheckCircle,
  X,
  ArrowRight,
} from "@phosphor-icons/react";
import { useModalAccessibility } from "@/hooks/useModalAccessibility";

// ---------------------------------------------------------------------------
// Checklist items that guide new users through core features
// ---------------------------------------------------------------------------
const ONBOARDING_STEPS = [
  {
    id: "explore_strategies",
    label: "Explore investment strategies",
    description: "Browse our professionally designed strategies",
    href: "/strategies",
    icon: Sparkle,
  },
  {
    id: "create_portfolio",
    label: "Create your first portfolio",
    description: "Start tracking your investments",
    href: "/portfolios/new",
    icon: ChartPie,
  },
  {
    id: "set_watchlist",
    label: "Build a watchlist",
    description: "Track stocks you're interested in",
    href: "/watchlist",
    icon: Star,
  },
  {
    id: "try_ai_professor",
    label: "Ask the AI Professor",
    description: "Click any ℹ️ icon to learn a concept",
    href: "/learn",
    icon: GraduationCap,
  },
];

const STORAGE_KEY = "onboarding_state";

interface OnboardingState {
  dismissed: boolean;
  completedSteps: string[];
  firstSeen: string; // ISO date
}

function getState(): OnboardingState {
  if (typeof window === "undefined") return { dismissed: false, completedSteps: [], firstSeen: new Date().toISOString() };
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch { /* ignore */ }
  return { dismissed: false, completedSteps: [], firstSeen: new Date().toISOString() };
}

function saveState(state: OnboardingState) {
  if (typeof window !== "undefined") {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  }
}

// ---------------------------------------------------------------------------
// Welcome Modal — shown once on first login
// ---------------------------------------------------------------------------
export function WelcomeModal({ userName }: { userName?: string }) {
  const [open, setOpen] = useState(false);
  const handleDismissStable = useCallback(() => {
    setOpen(false);
    const state = getState();
    state.dismissed = true;
    saveState(state);
  }, []);
  const modalRef = useModalAccessibility(open, handleDismissStable);

  useEffect(() => {
    const state = getState();
    // Show only if never seen before
    if (!state.firstSeen || state.dismissed) return;
    // Show if the first-seen date was within the last 10 seconds (i.e. brand-new)
    const age = Date.now() - new Date(state.firstSeen).getTime();
    if (age < 30_000) {
      setOpen(true);
    }
  }, []);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="presentation" onClick={handleDismissStable}>
      <div
        ref={modalRef}
        role="dialog"
        aria-modal="true"
        aria-label="Welcome to Strategy Investor"
        className="bg-background rounded-2xl shadow-card-elevated max-w-lg w-full overflow-hidden animate-in zoom-in-95 duration-300"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Gradient header */}
        <div className="bg-gradient-to-r from-primary to-purple-600 px-8 py-10 text-center text-white relative">
          <button
            onClick={handleDismissStable}
            className="absolute top-4 right-4 p-1 hover:bg-white/20 rounded-lg transition-colors"
            aria-label="Close"
          >
            <X size={20} weight="bold" />
          </button>
          <Rocket size={48} weight="duotone" className="mx-auto mb-4" />
          <h2 className="text-2xl font-heading font-bold">
            Welcome{userName ? `, ${userName}` : ""}! 🎉
          </h2>
          <p className="text-white/80 mt-2">
            Your investment journey starts here. Let&apos;s get you set up.
          </p>
        </div>

        {/* Steps preview */}
        <div className="p-6 space-y-4">
          <p className="text-sm text-muted-foreground font-medium">Here&apos;s what you can do first:</p>
          {ONBOARDING_STEPS.map((step) => {
            const Icon = step.icon;
            return (
              <Link
                key={step.id}
                href={step.href}
                onClick={handleDismissStable}
                className="flex items-center gap-4 p-3 rounded-lg hover:bg-muted/50 transition-colors group"
              >
                <div className="p-2 rounded-lg bg-primary/10 group-hover:bg-primary/20 transition-colors">
                  <Icon size={24} weight="duotone" className="text-primary" />
                </div>
                <div className="flex-1">
                  <p className="font-medium text-sm">{step.label}</p>
                  <p className="text-xs text-muted-foreground">{step.description}</p>
                </div>
                <ArrowRight size={16} className="text-muted-foreground group-hover:text-primary transition-colors" />
              </Link>
            );
          })}
        </div>

        {/* Footer */}
        <div className="px-6 pb-6">
          <button onClick={handleDismissStable} className="btn-primary w-full">
            Let&apos;s Go!
          </button>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Onboarding Checklist — persistent sidebar widget until all steps done
// ---------------------------------------------------------------------------
export function OnboardingChecklist() {
  const [state, setState] = useState<OnboardingState>(getState);
  const [minimized, setMinimized] = useState(false);

  // Re-read on mount (client-only)
  useEffect(() => {
    setState(getState());
  }, []);

  const completed = state.completedSteps || [];
  const allDone = completed.length >= ONBOARDING_STEPS.length;

  const toggleStep = (id: string) => {
    const next = { ...state };
    if (next.completedSteps.includes(id)) {
      next.completedSteps = next.completedSteps.filter((s) => s !== id);
    } else {
      next.completedSteps = [...next.completedSteps, id];
    }
    saveState(next);
    setState(next);
  };

  const dismiss = () => {
    const next = { ...state, dismissed: true };
    saveState(next);
    setState(next);
  };

  if (state.dismissed || allDone) return null;

  const progress = Math.round((completed.length / ONBOARDING_STEPS.length) * 100);

  return (
    <div className="card border-primary/30 overflow-hidden">
      {/* Header */}
      <button
        onClick={() => setMinimized(!minimized)}
        className="w-full flex items-center justify-between p-4 hover:bg-muted/50 transition-colors"
      >
        <div className="flex items-center gap-2">
          <Rocket size={18} weight="fill" className="text-primary" />
          <span className="text-sm font-semibold">Getting Started</span>
        </div>
        <span className="text-xs text-muted-foreground">{completed.length}/{ONBOARDING_STEPS.length}</span>
      </button>

      {!minimized && (
        <div className="px-4 pb-4 space-y-3">
          {/* Progress bar */}
          <div className="h-1.5 bg-muted rounded-full overflow-hidden">
            <div
              className="h-full bg-primary rounded-full transition-all duration-500"
              style={{ width: `${progress}%` }}
            />
          </div>

          {/* Steps */}
          {ONBOARDING_STEPS.map((step) => {
            const done = completed.includes(step.id);
            const Icon = step.icon;
            return (
              <div key={step.id} className="flex items-center gap-3">
                <button
                  onClick={() => toggleStep(step.id)}
                  className={`flex-shrink-0 w-5 h-5 rounded-full border-2 flex items-center justify-center transition-colors ${
                    done ? "bg-primary border-primary" : "border-muted-foreground/30 hover:border-primary"
                  }`}
                  aria-label={`Mark "${step.label}" as ${done ? "incomplete" : "complete"}`}
                >
                  {done && <CheckCircle size={14} weight="fill" className="text-primary-foreground" />}
                </button>
                <Link
                  href={step.href}
                  className={`text-sm hover:text-primary transition-colors ${done ? "line-through text-muted-foreground" : ""}`}
                >
                  {step.label}
                </Link>
              </div>
            );
          })}

          {/* Dismiss */}
          <button
            onClick={dismiss}
            className="text-xs text-muted-foreground hover:text-foreground transition-colors mt-2"
          >
            Dismiss checklist
          </button>
        </div>
      )}
    </div>
  );
}
