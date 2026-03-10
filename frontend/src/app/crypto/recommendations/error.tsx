"use client";

import { useEffect } from "react";
import { captureError } from "@/lib/sentry";

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("[CryptoRecommendations] error:", error);
    captureError(error, { boundary: "crypto-recommendations", digest: error.digest });
  }, [error]);

  return (
    <div className="min-h-screen bg-background flex items-center justify-center px-4">
      <div className="text-center max-w-md">
        <div className="text-6xl mb-6">📊</div>
        <h1 className="text-2xl font-heading font-bold mb-4 text-foreground">
          Recommendations Error
        </h1>
        <p className="text-muted-foreground mb-8">
          Something went wrong generating your crypto recommendations. Please try again.
        </p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
          <button
            onClick={reset}
            className="inline-flex items-center justify-center px-6 py-2.5 rounded-full bg-primary text-primary-foreground font-semibold hover:bg-primary/90 transition-colors"
          >
            Try Again
          </button>
          <a
            href="/crypto"
            className="inline-flex items-center justify-center px-6 py-2.5 rounded-full border border-border font-semibold hover:bg-muted transition-colors"
          >
            Back to Crypto
          </a>
        </div>
        {error?.message && (
          <details className="mt-8 text-left">
            <summary className="text-sm text-muted-foreground cursor-pointer hover:text-foreground">
              Error details
            </summary>
            <pre className="mt-2 p-4 bg-muted rounded-lg text-xs overflow-auto max-h-48 text-destructive">
              {error.message}
              {error.stack && `\n\n${error.stack}`}
            </pre>
          </details>
        )}
      </div>
    </div>
  );
}
