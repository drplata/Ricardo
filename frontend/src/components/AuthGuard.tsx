"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/lib/api";
import { CircleNotch } from "@phosphor-icons/react";

interface AuthGuardProps {
  children: React.ReactNode;
  /** Redirect to /dashboard if user is not an admin */
  requireAdmin?: boolean;
}

/**
 * Centralized authentication guard component.
 *
 * Replaces the copy-pasted auth check pattern across dashboard pages.
 * Wrap any authenticated page content with this component:
 *
 * ```tsx
 * <AuthGuard>
 *   <YourPageContent />
 * </AuthGuard>
 * ```
 */
export function AuthGuard({ children, requireAdmin = false }: AuthGuardProps) {
  const router = useRouter();
  const { user, isAuthenticated, _hasHydrated } = useAuthStore();

  useEffect(() => {
    if (_hasHydrated && !isAuthenticated) {
      router.push("/login");
    }
    if (_hasHydrated && requireAdmin && !user?.is_admin) {
      router.push("/dashboard");
    }
  }, [isAuthenticated, _hasHydrated, requireAdmin, user, router]);

  if (!_hasHydrated) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background">
        <CircleNotch size={32} className="animate-spin text-primary" />
      </div>
    );
  }

  if (!isAuthenticated) return null;
  if (requireAdmin && !user?.is_admin) return null;

  return <>{children}</>;
}
