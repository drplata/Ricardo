"use client";

import dynamic from "next/dynamic";

/**
 * Lazy-loaded ConfirmDialog — removes ~5–8 KB from the shared JS chunk.
 * ConfirmDialog is imported by 6+ routes but only rendered on user action,
 * so deferring its load until needed is free perf.
 */
export const ConfirmDialog = dynamic(
  () =>
    import("@/components/ConfirmDialog").then((m) => ({
      default: m.ConfirmDialog,
    })),
  { ssr: false }
);
