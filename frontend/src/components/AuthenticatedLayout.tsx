"use client";

import { useState, useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import { DashboardSidebar, MobileHeader } from "@/components/DashboardSidebar";
import { Breadcrumbs } from "@/components/Breadcrumbs";
import { MobileTabBar } from "@/components/MobileTabBar";
import { PageTransition } from "@/components/ui/PageTransition";
import { useTranslation } from "@/lib/i18n";

const NullFallback = () => null;
const ChatButton = dynamic(
  () => import("@/components/ChatButton").catch(() => ({ default: NullFallback })),
  { ssr: false },
);
const ChatPanel = dynamic(
  () => import("@/components/ChatPanel").catch(() => ({ default: NullFallback })),
  { ssr: false },
);

/**
 * AuthenticatedLayout — shared wrapper for authenticated pages.
 *
 * Provides the DashboardSidebar (desktop) + MobileHeader (mobile) + content
 * area with the standard lg:ml-64 offset, auto-generated breadcrumbs, a
 * mobile bottom-tab bar, and global keyboard shortcuts.
 *
 * Keyboard shortcuts:
 *   Cmd/Ctrl+K → Focus sidebar global search
 *   ?           → Learn / Help (when not focused on an input)
 *   Cmd/Ctrl+/  → Quick-navigate to settings
 */
interface AuthenticatedLayoutProps {
  children: React.ReactNode;
  /** i18n key for the mobile header title */
  titleKey?: string;
  /** Raw title string (takes precedence over titleKey) */
  title?: string;
  /** Extra className for the content wrapper */
  className?: string;
  /** Hide breadcrumbs (useful for pages that render their own) */
  hideBreadcrumbs?: boolean;
}

export function AuthenticatedLayout({
  children,
  titleKey,
  title,
  className,
  hideBreadcrumbs,
}: AuthenticatedLayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const { t } = useTranslation();
  const router = useRouter();
  const resolvedTitle = title || (titleKey ? t(titleKey) : undefined);

  /* ── Global keyboard shortcuts ─────────────────────────────── */
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const active = document.activeElement;
      const isInput =
        active?.tagName === "INPUT" ||
        active?.tagName === "TEXTAREA" ||
        active?.getAttribute("contenteditable");

      // Cmd/Ctrl + K → Focus sidebar search
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
      // ? → Learn / Help (only when not typing)
      if (e.key === "?" && !e.metaKey && !e.ctrlKey && !e.altKey && !isInput) {
        e.preventDefault();
        router.push("/learn");
      }
      // Cmd/Ctrl + / → Settings
      if ((e.metaKey || e.ctrlKey) && e.key === "/") {
        e.preventDefault();
        router.push("/settings");
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [router]);

  return (
    <div className="min-h-screen bg-background text-foreground noise-bg">
      <DashboardSidebar
        mobileOpen={mobileOpen}
        onMobileClose={() => setMobileOpen(false)}
        searchInputRef={searchInputRef}
      />
      <MobileHeader
        title={resolvedTitle}
        onMenuClick={() => setMobileOpen(true)}
      />
      {/* pb-20 on mobile to avoid content hidden behind MobileTabBar */}
      <div className={`lg:ml-64 p-6 pb-20 lg:pb-6 ${className ?? ""}`}>
        {!hideBreadcrumbs && <Breadcrumbs />}
        <PageTransition>
          {children}
        </PageTransition>
      </div>
      <MobileTabBar onMoreClick={() => setMobileOpen(true)} />
      <ChatButton onClick={() => setChatOpen(true)} />
      <ChatPanel isOpen={chatOpen} onClose={() => setChatOpen(false)} />
    </div>
  );
}

export default AuthenticatedLayout;
