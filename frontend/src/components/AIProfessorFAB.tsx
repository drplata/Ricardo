"use client";

import { useState, useEffect } from "react";
import { GraduationCap, X } from "@phosphor-icons/react";
import { AIProfessorButton } from "@/components/AIProfessorButton";

const STORAGE_KEY = "ai_professor_fab_dismissed";
const MAX_SESSIONS = 3;

/**
 * Floating AI Professor help button shown on the first few sessions
 * to promote feature discovery. Appears bottom-right, above the mobile tab bar.
 */
export function AIProfessorFAB() {
  const [visible, setVisible] = useState(false);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const data = raw ? JSON.parse(raw) : { sessions: 0, dismissed: false };

      if (data.dismissed) return;

      // Increment session count
      data.sessions = (data.sessions || 0) + 1;
      localStorage.setItem(STORAGE_KEY, JSON.stringify(data));

      if (data.sessions <= MAX_SESSIONS) {
        // Delay appearance for a smoother experience
        const timer = setTimeout(() => setVisible(true), 3000);
        return () => clearTimeout(timer);
      }
    } catch { /* ignore */ }
  }, []);

  const dismiss = () => {
    setVisible(false);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ dismissed: true, sessions: MAX_SESSIONS }));
    } catch { /* ignore */ }
  };

  if (!visible) return null;

  return (
    <div className="fixed bottom-20 lg:bottom-6 right-6 z-40 flex flex-col items-end gap-2">
      {expanded && (
        <div className="bg-background border rounded-xl shadow-card-elevated p-4 w-72 animate-in slide-in-from-bottom-2 duration-200">
          <div className="flex items-center justify-between mb-2">
            <h4 className="font-semibold text-sm flex items-center gap-2">
              <GraduationCap size={18} weight="fill" className="text-purple-600" />
              Need help?
            </h4>
            <button onClick={() => setExpanded(false)} className="p-2 hover:bg-muted rounded-lg" aria-label="Close">
              <X size={16} />
            </button>
          </div>
          <p className="text-xs text-muted-foreground mb-3">
            Click any <span className="text-purple-500 font-medium">ℹ️</span> icon next to charts and
            concepts to get an AI-powered explanation.
          </p>
          <div className="flex items-center gap-2">
            <AIProfessorButton concept="How to use Strategy Investor" context="A beginner's guide to the platform features" size="md" />
            <span className="text-xs text-muted-foreground">Try it now!</span>
          </div>
          <button onClick={dismiss} className="text-xs text-muted-foreground hover:text-foreground mt-3 block">
            Don&apos;t show again
          </button>
        </div>
      )}

      <button
        onClick={() => setExpanded(!expanded)}
        className="w-12 h-12 rounded-full bg-primary text-primary-foreground shadow-card-elevated hover:shadow-card-elevated transition-all hover:scale-105 flex items-center justify-center"
        aria-label="AI Professor help"
      >
        <GraduationCap size={24} weight="fill" />
      </button>
    </div>
  );
}
