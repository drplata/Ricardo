"use client";

/**
 * global-error.tsx — catches errors thrown inside the root layout itself.
 * Unlike error.tsx (which sits inside <html><body>), this must render its
 * own <html> and <body> because the root layout may have failed.
 *
 * NOTE: Cannot use CSS variables or Tailwind classes that depend on the
 *       layout's font/theme providers — they may not be loaded.
 */
export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en">
      <body
        style={{
          margin: 0,
          minHeight: "100vh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontFamily:
            '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
          backgroundColor: "#0a0a0a",
          color: "#fafafa",
        }}
      >
        <div style={{ textAlign: "center", maxWidth: 420, padding: 24 }}>
          <div style={{ fontSize: 64, marginBottom: 16 }}>💥</div>
          <h1 style={{ fontSize: 24, fontWeight: 700, marginBottom: 8 }}>
            Critical Error
          </h1>
          <p style={{ color: "#a1a1aa", marginBottom: 32, lineHeight: 1.6 }}>
            The application encountered a fatal error. Please reload the page.
            If the problem persists, contact{" "}
            <a
              href="mailto:support@strategy-investor.com"
              style={{ color: "#7c3aed", textDecoration: "underline" }}
            >
              support
            </a>
            .
          </p>
          <div style={{ display: "flex", gap: 12, justifyContent: "center" }}>
            <button
              onClick={reset}
              style={{
                padding: "10px 24px",
                borderRadius: 9999,
                border: "none",
                background: "#7c3aed",
                color: "#fff",
                fontWeight: 600,
                fontSize: 14,
                cursor: "pointer",
              }}
            >
              Try Again
            </button>
            {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
            <a
              href="/"
              style={{
                padding: "10px 24px",
                borderRadius: 9999,
                border: "1px solid #27272a",
                background: "transparent",
                color: "#fafafa",
                fontWeight: 600,
                fontSize: 14,
                textDecoration: "none",
                display: "inline-flex",
                alignItems: "center",
              }}
            >
              Go Home
            </a>
          </div>
          {error?.digest && (
            <p
              style={{
                marginTop: 32,
                fontSize: 12,
                color: "#52525b",
              }}
            >
              Error ID: {error.digest}
            </p>
          )}
        </div>
      </body>
    </html>
  );
}
