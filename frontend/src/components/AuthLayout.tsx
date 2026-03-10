"use client";

import Link from "next/link";
import { Logo } from "@/components/ui/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";

interface AuthLayoutProps {
  children: React.ReactNode;
  /** Optional back link (label + href) shown above the card */
  backLink?: { label: string; href: string };
}

/**
 * Shared layout for all auth pages (login, register, verify-email,
 * forgot-password, reset-password).  Provides consistent Logo + ThemeToggle
 * header and a centered single-column card container.
 */
export function AuthLayout({ children, backLink }: AuthLayoutProps) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-b from-background to-muted/50 p-4">
      <div className="w-full max-w-md">
        {/* Logo + Theme Toggle */}
        <div className="flex items-center justify-between mb-8">
          <Link href="/" className="flex items-center space-x-2">
            <Logo size="md" />
          </Link>
          <ThemeToggle />
        </div>

        {/* Optional back-link */}
        {backLink && (
          <Link
            href={backLink.href}
            className="inline-flex items-center text-sm text-muted-foreground hover:text-foreground mb-6"
          >
            ← {backLink.label}
          </Link>
        )}

        {children}
      </div>
    </div>
  );
}
