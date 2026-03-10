"use client";

import { useState, useRef, useCallback, useEffect } from "react";
import { useAuthStore } from "@/lib/api";

// =============================================================================
// Types
// =============================================================================

export type StreamingStatus = "idle" | "streaming" | "complete" | "error";

export interface StreamingUsage {
  input_tokens?: number;
  output_tokens?: number;
  total_tokens?: number;
}

export interface StreamingResult {
  content: string;
  usage: StreamingUsage | null;
}

export interface UseStreamingOptions {
  /** Called on each text delta (partial content). */
  onDelta?: (text: string) => void;
  /** Called when stream completes successfully. */
  onComplete?: (result: StreamingResult) => void;
  /** Called on error. */
  onError?: (error: string) => void;
}

interface StreamRequestBody {
  prompt: string;
  system_prompt?: string;
  max_tokens?: number;
  temperature?: number;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL || "https://api.strategy-investor.com";

// =============================================================================
// Hook
// =============================================================================

/**
 * React hook for consuming Server-Sent Events (SSE) from the analysis API.
 *
 * Uses `fetch()` + `ReadableStream` for streaming, which works with POST
 * requests (unlike `EventSource` which is GET-only).
 *
 * @example
 * ```tsx
 * const { content, status, startStream, abort } = useStreaming({
 *   onDelta: (text) => console.log("chunk:", text),
 *   onComplete: (result) => console.log("done:", result),
 * });
 *
 * // Start streaming
 * startStream("/analysis/stream", { prompt: "Analyze AAPL" });
 *
 * // Display progressive text
 * <p>{content}</p>
 *
 * // User can abort
 * <button onClick={abort}>Stop</button>
 * ```
 */
export function useStreaming(options: UseStreamingOptions = {}) {
  const { onDelta, onComplete, onError } = options;

  const [content, setContent] = useState("");
  const [status, setStatus] = useState<StreamingStatus>("idle");
  const [usage, setUsage] = useState<StreamingUsage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const abortControllerRef = useRef<AbortController | null>(null);
  const feedbackTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);

  /** Clear all pending feedback timers. */
  const clearFeedbackTimers = useCallback(() => {
    for (const timer of feedbackTimersRef.current) {
      clearTimeout(timer);
    }
    feedbackTimersRef.current = [];
  }, []);

  /** Schedule progressive status messages so the user knows the AI is still working. */
  const startFeedbackTimers = useCallback(() => {
    clearFeedbackTimers();
    setStatusMessage(null);

    const schedule: Array<{ delay: number; message: string }> = [
      { delay: 5_000, message: "Analyzing data..." },
      { delay: 15_000, message: "Running deep analysis \u2014 this may take a moment..." },
      { delay: 30_000, message: "Still processing \u2014 complex analyses can take up to 90 seconds..." },
      { delay: 60_000, message: "Almost there \u2014 finalizing results..." },
    ];

    for (const { delay, message } of schedule) {
      feedbackTimersRef.current.push(
        setTimeout(() => setStatusMessage(message), delay),
      );
    }
  }, [clearFeedbackTimers]);

  // Clean up timers on unmount
  useEffect(() => {
    return () => {
      // eslint-disable-next-line react-hooks/exhaustive-deps
      for (const timer of feedbackTimersRef.current) {
        clearTimeout(timer);
      }
    };
  }, []);

  /**
   * Start a streaming request to the given endpoint.
   *
   * @param endpoint - API path relative to base (e.g. "/analysis/stream")
   * @param body - Request body matching `StreamAnalysisRequest`
   */
  const startStream = useCallback(
    async (endpoint: string, body: StreamRequestBody) => {
      // Abort any existing stream
      abortControllerRef.current?.abort();

      const controller = new AbortController();
      abortControllerRef.current = controller;

      // Reset state
      setContent("");
      setUsage(null);
      setError(null);
      setStatusMessage(null);
      setStatus("streaming");

      // Start progressive feedback timers
      startFeedbackTimers();

      let token = useAuthStore.getState().token;
      if (!token) {
        const msg = "Not authenticated — please log in";
        clearFeedbackTimers();
        setStatusMessage(null);
        setError(msg);
        setStatus("error");
        onError?.(msg);
        return;
      }

      const doFetch = async (authToken: string) =>
        fetch(`${API_URL}/api/v1${endpoint}`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${authToken}`,
          },
          body: JSON.stringify(body),
          signal: controller.signal,
        });

      try {
        let response = await doFetch(token);

        // Handle 401 — attempt token refresh (mirrors axios interceptor)
        if (response.status === 401) {
          const { refreshToken } = useAuthStore.getState();
          if (refreshToken) {
            try {
              const refreshResp = await fetch(`${API_URL}/api/v1/auth/refresh`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ refresh_token: refreshToken }),
                signal: controller.signal,
              });
              if (refreshResp.ok) {
                const data = await refreshResp.json();
                const newToken = data.access_token;
                const newRefresh = data.refresh_token || refreshToken;
                const { user } = useAuthStore.getState();
                if (user) {
                  useAuthStore.getState().login(newToken, newRefresh, user);
                }
                token = newToken;
                response = await doFetch(newToken);
              }
            } catch {
              // Refresh failed — fall through to original 401 handling
            }
          }
        }

        if (!response.ok) {
          const errorText = await response.text();
          let detail: string;
          try {
            const parsed = JSON.parse(errorText);
            detail = typeof parsed?.detail === "string"
              ? parsed.detail
              : parsed?.detail?.message || errorText;
          } catch {
            detail = errorText;
          }
          if (response.status === 401) {
            throw new Error("Session expired — please log in again");
          }
          if (response.status === 402) {
            throw new Error("Insufficient credits — upgrade your plan for more AI analysis");
          }
          throw new Error(`HTTP ${response.status}: ${detail}`);
        }

        const reader = response.body?.getReader();
        if (!reader) {
          throw new Error("No response stream available");
        }

        const decoder = new TextDecoder();
        let buffer = "";
        let accumulated = "";
        let terminated = false;

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });

          // Parse SSE events from buffer
          const events = buffer.split("\n\n");
          // Keep the last (potentially incomplete) chunk in buffer
          buffer = events.pop() || "";

          for (const event of events) {
            if (!event.trim()) continue;

            // Parse event type and data
            let eventType = "delta";
            let eventData = "";

            for (const line of event.split("\n")) {
              if (line.startsWith("event: ")) {
                eventType = line.slice(7).trim();
              } else if (line.startsWith("data: ")) {
                eventData = line.slice(6);
              }
            }

            if (!eventData) continue;

            try {
              const parsed = JSON.parse(eventData);

              switch (eventType) {
                case "delta": {
                  const text = parsed.content || "";
                  accumulated += text;
                  setContent(accumulated);
                  onDelta?.(text);
                  break;
                }

                case "complete": {
                  // For non-streaming providers (Gemini), content comes in one shot
                  if (parsed.content && !accumulated) {
                    accumulated = parsed.content;
                    setContent(accumulated);
                  }
                  const streamUsage = parsed.usage || null;
                  setUsage(streamUsage);
                  clearFeedbackTimers();
                  setStatusMessage(null);
                  setStatus("complete");
                  terminated = true;
                  onComplete?.({
                    content: accumulated || parsed.content || "",
                    usage: streamUsage,
                  });
                  break;
                }

                case "error": {
                  const errMsg = parsed.content || "Unknown streaming error";
                  setError(errMsg);
                  clearFeedbackTimers();
                  setStatusMessage(null);
                  setStatus("error");
                  terminated = true;
                  onError?.(errMsg);
                  break;
                }
              }
            } catch {
              // Skip malformed JSON lines
              continue;
            }
          }
        }

        // If we haven't received a terminal event, mark as complete
        if (!terminated) {
          clearFeedbackTimers();
          setStatusMessage(null);
          setStatus("complete");
          onComplete?.({ content: accumulated, usage: null });
        }
      } catch (err: unknown) {
        clearFeedbackTimers();
        setStatusMessage(null);

        if ((err as Error).name === "AbortError") {
          // User-initiated abort — not an error
          setStatus("complete");
          return;
        }

        const errMsg = (err as Error).message || "Streaming failed";
        setError(errMsg);
        setStatus("error");
        onError?.(errMsg);
      }
    },
    [onDelta, onComplete, onError, startFeedbackTimers, clearFeedbackTimers],
  );

  /**
   * Abort the current stream.
   */
  const abort = useCallback(() => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    clearFeedbackTimers();
    setStatusMessage(null);
    setStatus("complete");
  }, [clearFeedbackTimers]);

  /**
   * Reset all state back to idle.
   */
  const reset = useCallback(() => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    clearFeedbackTimers();
    setContent("");
    setUsage(null);
    setError(null);
    setStatusMessage(null);
    setStatus("idle");
  }, [clearFeedbackTimers]);

  return {
    /** Accumulated text content (grows on each delta). */
    content,
    /** Current streaming status. */
    status,
    /** Token usage (populated on complete). */
    usage,
    /** Error message if status is "error". */
    error,
    /** Progressive feedback message for long-running operations (null when idle or within first 5s). */
    statusMessage,
    /** Start a streaming request. */
    startStream,
    /** Abort the current stream. */
    abort,
    /** Reset all state to idle. */
    reset,
  };
}
