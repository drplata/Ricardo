import { ReactNode } from "react";

/**
 * Next.js template — re-mounts on every navigation (unlike layout.tsx).
 * Provides a consistent page entrance animation across all routes.
 * Uses CSS animation instead of framer-motion to keep the critical path lean.
 * Respects prefers-reduced-motion for accessibility via CSS media query.
 */
export default function Template({ children }: { children: ReactNode }) {
  return (
    <div className="animate-page-enter">
      {children}
    </div>
  );
}
