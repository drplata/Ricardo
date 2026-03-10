"use client";

import { useState, useRef, useCallback, useEffect } from "react";
import { useAuthStore } from "@/lib/api";

// =============================================================================
// Types
// =============================================================================

/** Phases of the deep analysis pipeline. */
export type AnalysisPhase =
  | "connecting"
  | "cache_hit"
  | "fundamental"
  | "technical"
  | "sentiment"
  | "scoring"
  | "complete";

export type WSConnectionStatus =
  | "idle"
  | "connecting"
  | "connected"
  | "analyzing"
  | "complete"
  | "error"
  | "disconnected";

/** Lightweight summary pushed with each phase completion. */
export interface PhasePartialData {
  current_price?: number | null;
  intrinsic_value?: number | null;
  verdict?: string | null;
  score?: number | null;
  signal?: string | null;
  trend?: string | null;
  rsi?: number | null;
  news_count?: number | null;
}

/** A single progress update from the server. */
export interface AnalysisProgress {
  phase: AnalysisPhase;
  progress: number; // 0-100
  message: string;
  partial_data?: PhasePartialData | null;
}

/** Near-real-time technical indicator update. */
export interface TechnicalIndicators {
  symbol: string;
  signal?: string | null;
  score?: number | null;
  trend?: string | null;
  rsi?: number | null;
  macd?: number | null;
  macd_signal?: number | null;
  sma_20?: number | null;
  sma_50?: number | null;
  sma_200?: number | null;
  timestamp?: string;
}

/** The full analysis result (matches POST /analysis/deep response shape). */
export interface DeepAnalysisResult {
  symbol: string;
  timestamp: string;
  analysis: Record<string, unknown>;
  action: string;
  target_price: number | null;
  stop_loss_price: number | null;
  overall_score: number;
  overall_confidence: number;
  from_cache: boolean;
  analysis_duration_ms: number;
  disclaimer: string;
}

export interface UseDeepAnalysisWSOptions {
  /** Called for each phase progress update. */
  onProgress?: (progress: AnalysisProgress) => void;
  /** Called when analysis completes with the full result. */
  onComplete?: (result: DeepAnalysisResult) => void;
  /** Called on any error. */
  onError?: (error: string) => void;
  /** Called when near-real-time technical indicators arrive. */
  onTechnicalUpdate?: (indicators: TechnicalIndicators) => void;
  /** Auto-subscribe to technical updates after analysis completes (default: true). */
  autoSubscribeTechnical?: boolean;
  /** Technical update interval in seconds (default: 30, min 10, max 300). */
  technicalInterval?: number;
}

const WS_BASE = (process.env.NEXT_PUBLIC_API_URL || "https://api.strategy-investor.com")
  .replace(/^http/, "ws");

// =============================================================================
// Hook
// =============================================================================

/**
 * React hook for deep analysis via WebSocket with real-time progress.
 *
 * Uses a dedicated WebSocket connection to `/ws/analysis` that streams
 * phase-by-phase progress (fundamental → technical → sentiment → scoring)
 * and then optionally subscribes to near-real-time technical indicator
 * refreshes.
 *
 * @example
 * ```tsx
 * const {
 *   status, progress, phases, result, technicalData,
 *   analyze, abort, subscribeTechnical, unsubscribeTechnical,
 * } = useDeepAnalysisWS({
 *   onComplete: (result) => console.log("Done:", result.action),
 *   onProgress: (p) => console.log(p.phase, p.progress),
 * });
 *
 * <button onClick={() => analyze("AAPL")}>Analyze</button>
 * ```
 */
export function useDeepAnalysisWS(options: UseDeepAnalysisWSOptions = {}) {
  const {
    onProgress,
    onComplete,
    onError,
    onTechnicalUpdate,
    autoSubscribeTechnical = true,
    technicalInterval = 30,
  } = options;

  const [status, setStatus] = useState<WSConnectionStatus>("idle");
  const [progress, setProgress] = useState<number>(0);
  const [currentPhase, setCurrentPhase] = useState<AnalysisPhase | null>(null);
  const [phases, setPhases] = useState<AnalysisProgress[]>([]);
  const [result, setResult] = useState<DeepAnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [technicalData, setTechnicalData] = useState<TechnicalIndicators | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const heartbeatRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const symbolRef = useRef<string>("");
  const statusRef = useRef<WSConnectionStatus>("idle");

  // Keep statusRef in sync with state
  const setStatusTracked = useCallback((s: WSConnectionStatus) => {
    statusRef.current = s;
    setStatus(s);
  }, []);

  // Stable refs for callbacks to avoid stale closures
  const onProgressRef = useRef(onProgress);
  const onCompleteRef = useRef(onComplete);
  const onErrorRef = useRef(onError);
  const onTechnicalUpdateRef = useRef(onTechnicalUpdate);
  onProgressRef.current = onProgress;
  onCompleteRef.current = onComplete;
  onErrorRef.current = onError;
  onTechnicalUpdateRef.current = onTechnicalUpdate;

  /** Clean up WebSocket and heartbeat. */
  const cleanup = useCallback(() => {
    if (heartbeatRef.current) {
      clearInterval(heartbeatRef.current);
      heartbeatRef.current = null;
    }
    if (wsRef.current) {
      if (wsRef.current.readyState === WebSocket.OPEN ||
          wsRef.current.readyState === WebSocket.CONNECTING) {
        wsRef.current.close(1000, "Client closing");
      }
      wsRef.current = null;
    }
  }, []);

  /** Cleanup on unmount. */
  useEffect(() => {
    return cleanup;
  }, [cleanup]);

  /** Send a typed JSON message over the WebSocket. */
  const send = useCallback((type: string, data: Record<string, unknown> = {}) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type, data }));
    }
  }, []);

  /** Start deep analysis for a symbol. Opens a WS connection if needed. */
  const analyze = useCallback(
    (symbol: string, forceRefresh = false, wacc?: number | null) => {
      const token = useAuthStore.getState().token;
      if (!token) {
        setError("Not authenticated");
        setStatusTracked("error");
        onErrorRef.current?.("Not authenticated");
        return;
      }

      // Reset state
      setResult(null);
      setError(null);
      setPhases([]);
      setProgress(0);
      setCurrentPhase("connecting");
      setTechnicalData(null);
      setStatusTracked("connecting");
      symbolRef.current = symbol.toUpperCase();

      // Close existing connection
      cleanup();

      const wsUrl = `${WS_BASE}/api/v1/ws/analysis?token=${encodeURIComponent(token)}`;
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        setStatusTracked("connected");

        // Start heartbeat every 25s
        heartbeatRef.current = setInterval(() => {
          send("heartbeat");
        }, 25_000);

        // Send analyze command
        setStatusTracked("analyzing");
        const analyzeData: Record<string, unknown> = { symbol: symbolRef.current, force_refresh: forceRefresh };
        if (wacc != null && wacc > 0 && wacc <= 1) {
          analyzeData.wacc = wacc;
        }
        send("analyze", analyzeData);
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          const type = msg.type as string;
          const data = msg.data || {};

          switch (type) {
            case "analysis_start":
              setStatusTracked("analyzing");
              setProgress(0);
              break;

            case "analysis_progress": {
              const progressUpdate: AnalysisProgress = {
                phase: data.phase,
                progress: data.progress,
                message: data.message,
                partial_data: data.partial_data,
              };
              setProgress(data.progress);
              setCurrentPhase(data.phase);
              setPhases((prev) => [...prev, progressUpdate]);
              onProgressRef.current?.(progressUpdate);
              break;
            }

            case "analysis_complete": {
              const analysisResult = data.result as DeepAnalysisResult;
              setResult(analysisResult);
              setProgress(100);
              setCurrentPhase("complete");
              setStatusTracked("complete");
              onCompleteRef.current?.(analysisResult);

              // Auto-subscribe to technical updates
              if (autoSubscribeTechnical && symbolRef.current) {
                send("subscribe_technical", {
                  symbol: symbolRef.current,
                  interval: technicalInterval,
                });
              }
              break;
            }

            case "analysis_error":
              setError(data.error || "Analysis failed");
              setStatusTracked("error");
              onErrorRef.current?.(data.error || "Analysis failed");
              break;

            case "technical_update":
              if (data.indicators) {
                const techData: TechnicalIndicators = {
                  symbol: data.symbol,
                  ...data.indicators,
                  timestamp: data.timestamp,
                };
                setTechnicalData(techData);
                onTechnicalUpdateRef.current?.(techData);
              }
              break;

            case "heartbeat":
              // Server heartbeat response — no action needed
              break;

            case "subscribed":
            case "unsubscribed":
              // Subscription confirmations — no action needed
              break;

            case "error":
              setError(data.error || "Unknown error");
              onErrorRef.current?.(data.error || "Unknown error");
              break;
          }
        } catch (e) {
          console.error("Failed to parse WS message:", e);
        }
      };

      ws.onerror = () => {
        setError("WebSocket connection error — retrying with REST API");
        setStatusTracked("error");
        onErrorRef.current?.("WebSocket connection error");
      };

      ws.onclose = (event) => {
        if (heartbeatRef.current) {
          clearInterval(heartbeatRef.current);
          heartbeatRef.current = null;
        }
        // Use ref (not stale closure) to check current status
        if (statusRef.current !== "complete" && statusRef.current !== "error") {
          setError("Connection lost — please try again");
          setStatusTracked("error");
          onErrorRef.current?.("Connection lost");
        }
      };
    },
    [cleanup, send, setStatusTracked, autoSubscribeTechnical, technicalInterval],
  );

  /** Abort the current analysis and close the WebSocket. */
  const abort = useCallback(() => {
    cleanup();
    setStatusTracked("idle");
  }, [cleanup, setStatusTracked]);

  /** Subscribe to near-real-time technical updates for a symbol. */
  const subscribeTechnical = useCallback(
    (symbol: string, interval = 30) => {
      send("subscribe_technical", { symbol: symbol.toUpperCase(), interval });
    },
    [send],
  );

  /** Unsubscribe from technical updates. */
  const unsubscribeTechnical = useCallback(() => {
    send("unsubscribe_technical");
    setTechnicalData(null);
  }, [send]);

  /** Reset all state. */
  const reset = useCallback(() => {
    cleanup();
    setStatusTracked("idle");
    setProgress(0);
    setCurrentPhase(null);
    setPhases([]);
    setResult(null);
    setError(null);
    setTechnicalData(null);
  }, [cleanup, setStatusTracked]);

  return {
    // State
    status,
    progress,
    currentPhase,
    phases,
    result,
    error,
    technicalData,
    // Actions
    analyze,
    abort,
    subscribeTechnical,
    unsubscribeTechnical,
    reset,
  };
}
