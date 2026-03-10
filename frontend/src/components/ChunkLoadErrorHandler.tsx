"use client";

import { useEffect } from "react";

/**
 * Global handler for chunk load failures caused by stale static deployments.
 *
 * When a Next.js static export is re-deployed, old JS chunks (with content-hash
 * filenames) are deleted and replaced. Browsers with cached HTML still reference
 * old chunk URLs, causing `ChunkLoadError` exceptions. This component catches
 * those errors and performs a one-time hard reload to fetch fresh assets.
 *
 * The `sessionStorage` flag prevents infinite reload loops if the error persists.
 */
export function ChunkLoadErrorHandler() {
  useEffect(() => {
    const RELOAD_KEY = "chunk-reload-attempted";

    const handleError = (event: ErrorEvent) => {
      const error = event.error;
      const message =
        error?.message || error?.toString() || event.message || "";

      // Detect chunk load failures (webpack/Next.js patterns)
      const isChunkError =
        message.includes("ChunkLoadError") ||
        message.includes("Loading chunk") ||
        message.includes("Failed to fetch dynamically imported module") ||
        message.includes("Importing a module script failed") ||
        message.includes("error loading dynamically imported module");

      if (isChunkError) {
        const alreadyReloaded = sessionStorage.getItem(RELOAD_KEY);

        if (!alreadyReloaded) {
          sessionStorage.setItem(RELOAD_KEY, "1");
          // Force reload (bypasses browser cache)
          window.location.reload();
        } else {
          // Already tried reloading — clear flag for next session and let
          // the error boundary handle it gracefully
          sessionStorage.removeItem(RELOAD_KEY);
          console.error(
            "[ChunkLoadErrorHandler] Chunk load failed even after reload:",
            message,
          );
        }
      }
    };

    // Also catch unhandled promise rejections (dynamic imports use promises)
    const handleRejection = (event: PromiseRejectionEvent) => {
      const reason = event.reason;
      const message =
        reason?.message || reason?.toString() || "";

      const isChunkError =
        message.includes("ChunkLoadError") ||
        message.includes("Loading chunk") ||
        message.includes("Failed to fetch dynamically imported module") ||
        message.includes("Importing a module script failed") ||
        message.includes("error loading dynamically imported module");

      if (isChunkError) {
        const alreadyReloaded = sessionStorage.getItem(RELOAD_KEY);

        if (!alreadyReloaded) {
          sessionStorage.setItem(RELOAD_KEY, "1");
          window.location.reload();
        } else {
          sessionStorage.removeItem(RELOAD_KEY);
        }
      }
    };

    window.addEventListener("error", handleError);
    window.addEventListener("unhandledrejection", handleRejection);

    // Clear the reload flag on successful page load (chunks loaded fine)
    sessionStorage.removeItem(RELOAD_KEY);

    return () => {
      window.removeEventListener("error", handleError);
      window.removeEventListener("unhandledrejection", handleRejection);
    };
  }, []);

  return null;
}
