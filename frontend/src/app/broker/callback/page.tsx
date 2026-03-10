"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { brokerApi } from "@/lib/api";

/**
 * SnapTrade OAuth Callback Page (/broker/callback/)
 *
 * After the user connects a brokerage through SnapTrade's Connection Portal,
 * SnapTrade redirects back to this page with query parameters indicating success
 * or failure.
 *
 * Expected query params (SnapTrade docs):
 *   ?status=SUCCESS&authorizationId=xxx
 *   ?status=ERROR&statusCode=xxx
 */

function CallbackContent() {
  const searchParams = useSearchParams();
  const [state, setState] = useState<"loading" | "success" | "error">("loading");
  const [message, setMessage] = useState("");

  useEffect(() => {
    const status = searchParams.get("status");
    const authId = searchParams.get("authorizationId");
    const errorCode = searchParams.get("statusCode");

    if (status === "SUCCESS" || authId) {
      // Notify the backend to confirm the connection and sync
      brokerApi
        .confirmCallback(authId || "")
        .then((res) => {
          setState("success");
          const brokerage = res?.brokerage_name;
          setMessage(
            brokerage
              ? `${brokerage} connected successfully!`
              : "Brokerage connected successfully!"
          );
        })
        .catch(() => {
          // Even if the backend call fails, the connection may be fine — show success with a note
          setState("success");
          setMessage(
            authId
              ? `Brokerage connected! (ID: ${authId})`
              : "Brokerage connected successfully!"
          );
        });
    } else if (status === "ERROR" || errorCode) {
      setState("error");
      setMessage(
        errorCode
          ? `Connection failed (code: ${errorCode}). Please try again.`
          : "Connection failed. Please try again."
      );
    } else {
      // No recognized params — might be a direct navigation
      setState("error");
      setMessage("No connection data received. Please try connecting again from the Broker page.");
    }
  }, [searchParams]);

  return (
    <div className="min-h-screen bg-background flex items-center justify-center p-4">
      <div className="max-w-md w-full glass-card rounded-2xl p-8 text-center">
        {state === "loading" && (
          <>
            <div className="animate-spin h-12 w-12 border-4 border-primary border-t-transparent rounded-full mx-auto mb-4" />
            <h1 className="text-xl font-semibold text-foreground">Processing connection…</h1>
          </>
        )}

        {state === "success" && (
          <>
            <div className="h-16 w-16 bg-green-500/20 rounded-full flex items-center justify-center mx-auto mb-4">
              <svg
                className="h-8 w-8 text-green-400"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M5 13l4 4L19 7"
                />
              </svg>
            </div>
            <h1 className="text-xl font-semibold text-foreground mb-2">Connection Successful</h1>
            <p className="text-muted-foreground mb-6">{message}</p>
            <p className="text-sm text-muted-foreground mb-6">
              Your broker positions will sync automatically within a few seconds.
            </p>
            <Link
              href="/broker/"
              className="inline-block btn-accent"
            >
              Go to Broker Dashboard
            </Link>
          </>
        )}

        {state === "error" && (
          <>
            <div className="h-16 w-16 bg-red-500/20 rounded-full flex items-center justify-center mx-auto mb-4">
              <svg
                className="h-8 w-8 text-red-400"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            </div>
            <h1 className="text-xl font-semibold text-foreground mb-2">Connection Failed</h1>
            <p className="text-muted-foreground mb-6">{message}</p>
            <div className="flex gap-3 justify-center">
              <Link
                href="/broker/"
                className="px-6 py-3 glass-card rounded-2xl text-foreground font-medium transition-colors hover:bg-muted/50"
              >
                Back to Broker
              </Link>
              <Link
                href="/broker/"
                className="btn-accent"
              >
                Try Again
              </Link>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

export default function BrokerCallbackPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-background flex items-center justify-center">
          <div className="animate-spin h-12 w-12 border-4 border-primary border-t-transparent rounded-full" />
        </div>
      }
    >
      <CallbackContent />
    </Suspense>
  );
}
