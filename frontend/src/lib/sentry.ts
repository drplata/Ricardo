/**
 * Sentry client-side initialization for the static Next.js export.
 *
 * Uses `@sentry/react` (not `@sentry/nextjs`) because the app is deployed
 * as a fully static export — there is no Node.js server at runtime.
 *
 * Initialised once via `initSentry()` in the root Providers component.
 */
import * as Sentry from "@sentry/react";
import { hasAnalyticsConsent } from "@/components/CookieConsent";

let initialized = false;

export function initSentry(): void {
  if (initialized) return;
  if (typeof window === "undefined") return;

  const dsn = process.env.NEXT_PUBLIC_SENTRY_DSN;
  if (!dsn) {
    // Silently skip in local dev when the env var isn't set
    return;
  }

  // Respect cookie consent — only initialize if user accepted analytics
  if (!hasAnalyticsConsent()) {
    // Listen for consent changes so Sentry can start mid-session
    window.addEventListener(
      "cookie-consent-updated",
      (e: Event) => {
        const detail = (e as CustomEvent).detail;
        if (detail?.analytics) initSentry();
      },
      { once: true },
    );
    return;
  }

  Sentry.init({
    dsn,
    environment:
      process.env.NODE_ENV === "production" ? "production" : "development",
    release: process.env.NEXT_PUBLIC_APP_VERSION || "unknown",

    // Sample 10% of transactions in production for performance monitoring
    tracesSampleRate: process.env.NODE_ENV === "production" ? 0.1 : 1.0,

    // Only send errors in production (avoid noisy dev errors)
    enabled: process.env.NODE_ENV === "production",

    // Ignore common non-actionable errors
    ignoreErrors: [
      // Browser extensions
      "ResizeObserver loop",
      "ResizeObserver loop limit exceeded",
      // Network errors that users can't control
      "Network request failed",
      "Failed to fetch",
      "Load failed",
      // Chunk load errors (handled by ChunkLoadErrorHandler)
      "ChunkLoadError",
      "Loading chunk",
      "Failed to fetch dynamically imported module",
      // Cancel/abort
      "AbortError",
      "The user aborted a request",
      // WebSocket close
      "WebSocket is already in CLOSING or CLOSED state",
    ],

    // Filter out noisy breadcrumbs
    beforeBreadcrumb(breadcrumb) {
      // Skip XHR breadcrumbs to third-party analytics
      if (
        breadcrumb.category === "xhr" &&
        breadcrumb.data?.url &&
        (breadcrumb.data.url.includes("google-analytics") ||
          breadcrumb.data.url.includes("googletagmanager") ||
          breadcrumb.data.url.includes("facebook"))
      ) {
        return null;
      }
      return breadcrumb;
    },

    // Enrich error events
    beforeSend(event) {
      // Scrub auth tokens from breadcrumbs
      if (event.breadcrumbs) {
        for (const crumb of event.breadcrumbs) {
          if (crumb.data?.url) {
            crumb.data.url = crumb.data.url.replace(
              /token=[^&]+/g,
              "token=[REDACTED]",
            );
          }
          if (crumb.data?.headers) {
            delete crumb.data.headers;
          }
        }
      }
      return event;
    },
  });

  initialized = true;
}

/**
 * Capture an error manually (e.g., from error boundaries).
 */
export function captureError(
  error: Error,
  context?: Record<string, unknown>,
): void {
  if (context) {
    Sentry.withScope((scope) => {
      scope.setExtras(context);
      Sentry.captureException(error);
    });
  } else {
    Sentry.captureException(error);
  }
}

/**
 * Set the current user for Sentry context.
 */
export function setSentryUser(user: {
  id?: string;
  email?: string;
  username?: string;
} | null): void {
  Sentry.setUser(user);
}

export { Sentry };
