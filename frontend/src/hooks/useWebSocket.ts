"use client";

import { useEffect, useRef, useState, useCallback, useMemo } from "react";
import { useAuthStore } from "@/lib/api";

// ---- Types matching backend WebSocketMessage dataclass ----

export type WSChannel =
  | "portfolio"
  | "market"
  | "analysis"
  | "trading"
  | "alerts"
  | "system"
  | "agent";

export type WSEventType =
  | "price_update"
  | "portfolio_update"
  | "analysis_complete"
  | "order_fill"
  | "order_status"
  | "alert_triggered"
  | "system_notification"
  | "agent_progress"
  | "agent_complete"
  | "market_status"
  | "watchlist_update"
  | "error"
  | "heartbeat";

export interface WSMessage {
  channel: WSChannel;
  event: WSEventType;
  data: Record<string, unknown>;
  timestamp: string;
  id?: string;
}

export type ConnectionStatus = "connecting" | "connected" | "disconnected" | "error";

interface UseWebSocketOptions {
  /** Channels to subscribe to on connect. Default: all. */
  channels?: WSChannel[];
  /** Auto-reconnect on disconnect. Default: true. */
  autoReconnect?: boolean;
  /** Max reconnect attempts. Default: 10. */
  maxReconnectAttempts?: number;
  /** Base delay between reconnects in ms (exponential backoff). Default: 1000. */
  reconnectBaseDelay?: number;
  /** Callback fired on every incoming message. */
  onMessage?: (msg: WSMessage) => void;
  /** Only connect when true. Default: true. */
  enabled?: boolean;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

function getWsUrl(): string {
  // Convert http(s) to ws(s)
  return API_URL.replace(/^http/, "ws");
}

/**
 * React hook for consuming the backend WebSocket stream.
 *
 * Features:
 * - JWT-authenticated connection
 * - Automatic reconnection with exponential backoff
 * - Channel subscription management
 * - Heartbeat / keep-alive
 * - Type-safe message handling
 *
 * Usage:
 *   const { status, lastMessage, subscribe, unsubscribe } = useWebSocket({
 *     channels: ["market", "alerts"],
 *     onMessage: (msg) => console.log(msg),
 *   });
 */
export function useWebSocket(options: UseWebSocketOptions = {}) {
  const {
    channels,
    autoReconnect = true,
    maxReconnectAttempts = 10,
    reconnectBaseDelay = 1000,
    onMessage,
    enabled = true,
  } = options;

  const { token } = useAuthStore();

  const [status, setStatus] = useState<ConnectionStatus>("disconnected");
  const [lastMessage, setLastMessage] = useState<WSMessage | null>(null);
  const [reconnectCount, setReconnectCount] = useState(0);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const heartbeatRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const onMessageRef = useRef(onMessage);

  // Keep onMessage ref fresh without re-triggering effects
  useEffect(() => {
    onMessageRef.current = onMessage;
  }, [onMessage]);

  /** Send a JSON message to the server. */
  const send = useCallback((payload: Record<string, unknown>) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(payload));
    }
  }, []);

  /** Subscribe to a channel at runtime. */
  const subscribe = useCallback(
    (channel: WSChannel) => {
      send({ action: "subscribe", channel });
    },
    [send]
  );

  /** Unsubscribe from a channel at runtime. */
  const unsubscribe = useCallback(
    (channel: WSChannel) => {
      send({ action: "unsubscribe", channel });
    },
    [send]
  );

  /** Cleanly close the connection. */
  const disconnect = useCallback(() => {
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (heartbeatRef.current) {
      clearInterval(heartbeatRef.current);
      heartbeatRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.close(1000, "Client disconnect");
      wsRef.current = null;
    }
    setStatus("disconnected");
  }, []);

  /** Establish connection. */
  const connect = useCallback(() => {
    if (!token || !enabled) return;

    // Clean up previous
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    setStatus("connecting");

    // FE-003: Do NOT pass token in URL — authenticate via first message
    const wsUrl = `${getWsUrl()}/api/v1/ws/stream`;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      setStatus("connected");
      setReconnectCount(0);

      // Authenticate via message (token never appears in URL/logs)
      ws.send(JSON.stringify({ action: "authenticate", token }));

      // Subscribe to requested channels
      if (channels) {
        channels.forEach((ch) => {
          ws.send(JSON.stringify({ action: "subscribe", channel: ch }));
        });
      }

      // Start heartbeat every 30s to keep connection alive
      heartbeatRef.current = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ action: "ping" }));
        }
      }, 30_000);
    };

    ws.onmessage = (event) => {
      try {
        const msg: WSMessage = JSON.parse(event.data);

        // Skip heartbeat pongs
        if (msg.event === "heartbeat") return;

        setLastMessage(msg);
        onMessageRef.current?.(msg);
      } catch {
        // Non-JSON message, ignore
      }
    };

    ws.onclose = (event) => {
      if (heartbeatRef.current) {
        clearInterval(heartbeatRef.current);
        heartbeatRef.current = null;
      }

      // Code 1000 = normal close, don't reconnect
      if (event.code === 1000) {
        setStatus("disconnected");
        return;
      }

      setStatus("disconnected");

      // Auto-reconnect with exponential backoff
      if (autoReconnect && reconnectCount < maxReconnectAttempts) {
        const delay = Math.min(
          reconnectBaseDelay * Math.pow(2, reconnectCount),
          30_000 // Cap at 30s
        );
        reconnectTimerRef.current = setTimeout(() => {
          setReconnectCount((prev) => prev + 1);
          connect();
        }, delay);
      }
    };

    ws.onerror = () => {
      setStatus("error");
    };
  }, [
    token,
    enabled,
    channels,
    autoReconnect,
    maxReconnectAttempts,
    reconnectBaseDelay,
    reconnectCount,
  ]);

  // FE-005: Stabilize channels reference — serialize to prevent infinite reconnect
  const channelsKey = useMemo(
    () => (channels ? JSON.stringify([...channels].sort()) : ""),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [channels?.join(",")]
  );

  // Connect on mount / when deps change
  useEffect(() => {
    if (token && enabled) {
      connect();
    }
    return () => disconnect();
  }, [token, enabled, channelsKey]); // eslint-disable-line react-hooks/exhaustive-deps

  return {
    /** Current connection status. */
    status,
    /** The most recent message received. */
    lastMessage,
    /** Number of reconnection attempts since last successful connect. */
    reconnectCount,
    /** Subscribe to a channel. */
    subscribe,
    /** Unsubscribe from a channel. */
    unsubscribe,
    /** Send an arbitrary JSON payload. */
    send,
    /** Manually close the connection. */
    disconnect,
    /** Manually (re)connect. */
    connect,
  };
}
