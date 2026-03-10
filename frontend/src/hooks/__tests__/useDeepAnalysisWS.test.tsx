/**
 * Comprehensive tests for useDeepAnalysisWS hook.
 */
import { renderHook, act } from "@testing-library/react";
import type {
  AnalysisProgress,
  DeepAnalysisResult,
  TechnicalIndicators,
} from "../useDeepAnalysisWS";

// ---- Mock auth store ----
const mockToken = "test-jwt-token";
let mockStoreState: Record<string, unknown>;

jest.mock("@/lib/api", () => ({
  useAuthStore: Object.assign(
    jest.fn((selector?: any) => {
      const state = mockStoreState;
      return selector ? selector(state) : state;
    }),
    {
      getState: () => mockStoreState,
    },
  ),
}));

// ---- Mock WebSocket ----
type WSHandler = ((ev: any) => void) | null;

class MockWebSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;

  static instances: MockWebSocket[] = [];

  url: string;
  readyState: number = MockWebSocket.CONNECTING;
  onopen: WSHandler = null;
  onmessage: WSHandler = null;
  onerror: WSHandler = null;
  onclose: WSHandler = null;

  sentMessages: string[] = [];

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
  }

  send(data: string) {
    this.sentMessages.push(data);
  }

  close(code?: number, reason?: string) {
    this.readyState = MockWebSocket.CLOSED;
  }

  /** Test helper: simulate server opening the connection. */
  _open() {
    this.readyState = MockWebSocket.OPEN;
    this.onopen?.({} as Event);
  }

  /** Test helper: simulate receiving a message from server. */
  _receive(msg: Record<string, unknown>) {
    this.onmessage?.({ data: JSON.stringify(msg) } as MessageEvent);
  }

  /** Test helper: simulate WebSocket error. */
  _error() {
    this.onerror?.({} as Event);
  }

  /** Test helper: simulate WebSocket close. */
  _close(code = 1000, reason = "") {
    this.readyState = MockWebSocket.CLOSED;
    this.onclose?.({ code, reason } as CloseEvent);
  }
}

// Add static constants
Object.defineProperty(MockWebSocket, "CONNECTING", { value: 0 });
Object.defineProperty(MockWebSocket, "OPEN", { value: 1 });
Object.defineProperty(MockWebSocket, "CLOSING", { value: 2 });
Object.defineProperty(MockWebSocket, "CLOSED", { value: 3 });

// Also set on prototype for ws.readyState comparisons in source
Object.defineProperty(MockWebSocket.prototype, "CONNECTING", { value: 0 });

beforeEach(() => {
  jest.clearAllMocks();
  jest.useFakeTimers();
  mockStoreState = { token: mockToken };
  MockWebSocket.instances = [];
  (global as any).WebSocket = MockWebSocket;
  // Mirror the static constants on global WebSocket for source code comparisons
  (global as any).WebSocket.OPEN = MockWebSocket.OPEN;
  (global as any).WebSocket.CONNECTING = MockWebSocket.CONNECTING;
  (global as any).WebSocket.CLOSING = MockWebSocket.CLOSING;
  (global as any).WebSocket.CLOSED = MockWebSocket.CLOSED;
});

afterEach(() => {
  jest.useRealTimers();
});

// Helper to get latest WS instance
function latestWS(): MockWebSocket {
  return MockWebSocket.instances[MockWebSocket.instances.length - 1]!;
}

// Helper to parse a sent message
function parseSent(ws: MockWebSocket, index: number) {
  return JSON.parse(ws.sentMessages[index]!);
}

describe("useDeepAnalysisWS", () => {
  it("starts with idle status and null state", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    expect(result.current.status).toBe("idle");
    expect(result.current.progress).toBe(0);
    expect(result.current.currentPhase).toBeNull();
    expect(result.current.phases).toEqual([]);
    expect(result.current.result).toBeNull();
    expect(result.current.error).toBeNull();
    expect(result.current.technicalData).toBeNull();
  });

  it("sets error when not authenticated", async () => {
    mockStoreState = { token: null };
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const onError = jest.fn();
    const { result } = renderHook(() => useDeepAnalysisWS({ onError }));

    act(() => {
      result.current.analyze("AAPL");
    });

    expect(result.current.status).toBe("error");
    expect(result.current.error).toBe("Not authenticated");
    expect(onError).toHaveBeenCalledWith("Not authenticated");
  });

  it("opens WebSocket and transitions to connecting → connected → analyzing", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });

    expect(result.current.status).toBe("connecting");
    expect(latestWS().url).toContain("/ws/analysis?token=");

    // Simulate WS open
    act(() => {
      latestWS()._open();
    });

    expect(result.current.status).toBe("analyzing");
  });

  it("sends analyze command with symbol on open", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("aapl");
    });

    act(() => {
      latestWS()._open();
    });

    const msg = parseSent(latestWS(), 0);
    expect(msg.type).toBe("analyze");
    expect(msg.data.symbol).toBe("AAPL"); // uppercased
    expect(msg.data.force_refresh).toBe(false);
  });

  it("sends force_refresh when flag is true", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("TSLA", true);
    });

    act(() => {
      latestWS()._open();
    });

    const msg = parseSent(latestWS(), 0);
    expect(msg.data.force_refresh).toBe(true);
  });

  it("sends wacc when valid (0 < wacc ≤ 1)", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL", false, 0.08);
    });

    act(() => {
      latestWS()._open();
    });

    const msg = parseSent(latestWS(), 0);
    expect(msg.data.wacc).toBe(0.08);
  });

  it("does not send wacc when null", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL", false, null);
    });

    act(() => {
      latestWS()._open();
    });

    const msg = parseSent(latestWS(), 0);
    expect(msg.data.wacc).toBeUndefined();
  });

  it("does not send wacc when > 1", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL", false, 1.5);
    });

    act(() => {
      latestWS()._open();
    });

    const msg = parseSent(latestWS(), 0);
    expect(msg.data.wacc).toBeUndefined();
  });

  it("does not send wacc when 0 or negative", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL", false, 0);
    });

    act(() => {
      latestWS()._open();
    });

    const msg = parseSent(latestWS(), 0);
    expect(msg.data.wacc).toBeUndefined();
  });

  it("starts heartbeat every 25s after open", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });

    act(() => {
      latestWS()._open();
    });

    const ws = latestWS();
    const sentBefore = ws.sentMessages.length;

    // Advance 25s
    act(() => {
      jest.advanceTimersByTime(25_000);
    });

    expect(ws.sentMessages.length).toBe(sentBefore + 1);
    const hb = parseSent(ws, ws.sentMessages.length - 1);
    expect(hb.type).toBe("heartbeat");
  });

  it("handles analysis_start message", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._receive({ type: "analysis_start", data: {} });
    });

    expect(result.current.status).toBe("analyzing");
    expect(result.current.progress).toBe(0);
  });

  it("handles analysis_progress messages and tracks phases", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const onProgress = jest.fn();
    const { result } = renderHook(() => useDeepAnalysisWS({ onProgress }));

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._receive({
        type: "analysis_progress",
        data: {
          phase: "fundamental",
          progress: 25,
          message: "Analyzing fundamentals...",
          partial_data: { current_price: 150 },
        },
      });
    });

    expect(result.current.progress).toBe(25);
    expect(result.current.currentPhase).toBe("fundamental");
    expect(result.current.phases).toHaveLength(1);
    expect(result.current.phases[0]!.phase).toBe("fundamental");
    expect(result.current.phases[0]!.partial_data?.current_price).toBe(150);
    expect(onProgress).toHaveBeenCalledWith(
      expect.objectContaining({ phase: "fundamental", progress: 25 }),
    );
  });

  it("accumulates multiple phase updates", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    const phases = ["fundamental", "technical", "sentiment", "scoring"];
    phases.forEach((phase, idx) => {
      act(() => {
        latestWS()._receive({
          type: "analysis_progress",
          data: { phase, progress: (idx + 1) * 25, message: `${phase}...` },
        });
      });
    });

    expect(result.current.phases).toHaveLength(4);
    expect(result.current.progress).toBe(100);
    expect(result.current.currentPhase).toBe("scoring");
  });

  it("handles analysis_complete and sets result", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const onComplete = jest.fn();
    const mockResult: DeepAnalysisResult = {
      symbol: "AAPL",
      timestamp: "2024-01-01T00:00:00Z",
      analysis: { key: "value" },
      action: "BUY",
      target_price: 200,
      stop_loss_price: 140,
      overall_score: 85,
      overall_confidence: 0.9,
      from_cache: false,
      analysis_duration_ms: 5000,
      disclaimer: "Not financial advice",
    };

    const { result } = renderHook(() =>
      useDeepAnalysisWS({ onComplete }),
    );

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._receive({
        type: "analysis_complete",
        data: { result: mockResult },
      });
    });

    expect(result.current.status).toBe("complete");
    expect(result.current.progress).toBe(100);
    expect(result.current.currentPhase).toBe("complete");
    expect(result.current.result).toEqual(mockResult);
    expect(onComplete).toHaveBeenCalledWith(mockResult);
  });

  it("auto-subscribes to technical updates after complete", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() =>
      useDeepAnalysisWS({ autoSubscribeTechnical: true, technicalInterval: 60 }),
    );

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    const ws = latestWS();

    act(() => {
      ws._receive({
        type: "analysis_complete",
        data: { result: { symbol: "AAPL" } },
      });
    });

    // Check subscribe_technical was sent
    const subMsg = ws.sentMessages.find((m) => {
      const parsed = JSON.parse(m);
      return parsed.type === "subscribe_technical";
    });
    expect(subMsg).toBeDefined();
    const parsed = JSON.parse(subMsg!);
    expect(parsed.data.symbol).toBe("AAPL");
    expect(parsed.data.interval).toBe(60);
  });

  it("does not auto-subscribe when autoSubscribeTechnical is false", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() =>
      useDeepAnalysisWS({ autoSubscribeTechnical: false }),
    );

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    const ws = latestWS();

    act(() => {
      ws._receive({
        type: "analysis_complete",
        data: { result: { symbol: "AAPL" } },
      });
    });

    const subMsg = ws.sentMessages.find((m) =>
      JSON.parse(m).type === "subscribe_technical",
    );
    expect(subMsg).toBeUndefined();
  });

  it("handles analysis_error", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const onError = jest.fn();
    const { result } = renderHook(() => useDeepAnalysisWS({ onError }));

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._receive({
        type: "analysis_error",
        data: { error: "Symbol not found" },
      });
    });

    expect(result.current.status).toBe("error");
    expect(result.current.error).toBe("Symbol not found");
    expect(onError).toHaveBeenCalledWith("Symbol not found");
  });

  it("handles analysis_error with fallback message", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._receive({
        type: "analysis_error",
        data: {},
      });
    });

    expect(result.current.error).toBe("Analysis failed");
  });

  it("handles technical_update messages", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const onTechnicalUpdate = jest.fn();
    const { result } = renderHook(() =>
      useDeepAnalysisWS({ onTechnicalUpdate }),
    );

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._receive({
        type: "technical_update",
        data: {
          symbol: "AAPL",
          indicators: { rsi: 55, sma_20: 150, trend: "bullish" },
          timestamp: "2024-01-01T00:00:00Z",
        },
      });
    });

    expect(result.current.technicalData).toEqual({
      symbol: "AAPL",
      rsi: 55,
      sma_20: 150,
      trend: "bullish",
      timestamp: "2024-01-01T00:00:00Z",
    });
    expect(onTechnicalUpdate).toHaveBeenCalled();
  });

  it("ignores technical_update without indicators", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const onTechnicalUpdate = jest.fn();
    const { result } = renderHook(() =>
      useDeepAnalysisWS({ onTechnicalUpdate }),
    );

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._receive({
        type: "technical_update",
        data: { symbol: "AAPL" },
      });
    });

    expect(result.current.technicalData).toBeNull();
    expect(onTechnicalUpdate).not.toHaveBeenCalled();
  });

  it("handles heartbeat message (no state change)", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    const statusBefore = result.current.status;

    act(() => {
      latestWS()._receive({ type: "heartbeat", data: {} });
    });

    expect(result.current.status).toBe(statusBefore);
  });

  it("handles subscribed/unsubscribed messages (no state change)", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._receive({ type: "subscribed", data: {} });
    });
    act(() => {
      latestWS()._receive({ type: "unsubscribed", data: {} });
    });

    // No error, no crash
    expect(result.current.error).toBeNull();
  });

  it("handles generic error message type", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const onError = jest.fn();
    const { result } = renderHook(() => useDeepAnalysisWS({ onError }));

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._receive({ type: "error", data: { error: "Rate limited" } });
    });

    expect(result.current.error).toBe("Rate limited");
    expect(onError).toHaveBeenCalledWith("Rate limited");
  });

  it("handles generic error with fallback", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._receive({ type: "error", data: {} });
    });

    expect(result.current.error).toBe("Unknown error");
  });

  it("handles malformed JSON in ws.onmessage gracefully", async () => {
    const consoleSpy = jest.spyOn(console, "error").mockImplementation();
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS().onmessage?.({ data: "not-json" } as MessageEvent);
    });

    expect(consoleSpy).toHaveBeenCalledWith(
      "Failed to parse WS message:",
      expect.any(SyntaxError),
    );
    consoleSpy.mockRestore();
  });

  it("ws.onerror sets error status", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const onError = jest.fn();
    const { result } = renderHook(() => useDeepAnalysisWS({ onError }));

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    act(() => {
      latestWS()._error();
    });

    expect(result.current.status).toBe("error");
    expect(result.current.error).toContain("WebSocket connection error");
    expect(onError).toHaveBeenCalledWith("WebSocket connection error");
  });

  it("ws.onclose sets error when not in complete or error status", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const onError = jest.fn();
    const { result } = renderHook(() => useDeepAnalysisWS({ onError }));

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    // Status is "analyzing" — so close should trigger error
    act(() => {
      latestWS()._close(1006, "Abnormal");
    });

    expect(result.current.status).toBe("error");
    expect(result.current.error).toContain("Connection lost");
    expect(onError).toHaveBeenCalledWith("Connection lost");
  });

  it("ws.onclose does NOT set error when already complete", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    // Complete the analysis first
    act(() => {
      latestWS()._receive({
        type: "analysis_complete",
        data: { result: { symbol: "AAPL" } },
      });
    });

    expect(result.current.status).toBe("complete");

    // Now close
    act(() => {
      latestWS()._close();
    });

    // Should still be complete, not error
    expect(result.current.status).toBe("complete");
    expect(result.current.error).toBeNull();
  });

  it("ws.onclose clears heartbeat interval", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    const ws = latestWS();

    // Verify heartbeat is running
    act(() => {
      jest.advanceTimersByTime(25_000);
    });
    const heartbeatCount = ws.sentMessages.filter(
      (m) => JSON.parse(m).type === "heartbeat",
    ).length;
    expect(heartbeatCount).toBe(1);

    // Complete then close
    act(() => {
      ws._receive({ type: "analysis_complete", data: { result: {} } });
    });
    act(() => {
      ws._close();
    });

    // Advance another 25s — no more heartbeats
    act(() => {
      jest.advanceTimersByTime(25_000);
    });
    const heartbeatCountAfter = ws.sentMessages.filter(
      (m) => JSON.parse(m).type === "heartbeat",
    ).length;
    expect(heartbeatCountAfter).toBe(heartbeatCount);
  });

  it("abort closes WebSocket and resets to idle", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    expect(result.current.status).toBe("analyzing");

    act(() => {
      result.current.abort();
    });

    expect(result.current.status).toBe("idle");
  });

  it("reset clears all state", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });
    act(() => {
      latestWS()._receive({
        type: "analysis_progress",
        data: { phase: "fundamental", progress: 50, message: "..." },
      });
    });

    act(() => {
      result.current.reset();
    });

    expect(result.current.status).toBe("idle");
    expect(result.current.progress).toBe(0);
    expect(result.current.currentPhase).toBeNull();
    expect(result.current.phases).toEqual([]);
    expect(result.current.result).toBeNull();
    expect(result.current.error).toBeNull();
    expect(result.current.technicalData).toBeNull();
  });

  it("subscribeTechnical sends subscribe_technical message", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    const ws = latestWS();

    act(() => {
      result.current.subscribeTechnical("TSLA", 45);
    });

    const subMsg = ws.sentMessages.find((m) => {
      const p = JSON.parse(m);
      return p.type === "subscribe_technical" && p.data.symbol === "TSLA";
    });
    expect(subMsg).toBeDefined();
    expect(JSON.parse(subMsg!).data.interval).toBe(45);
  });

  it("unsubscribeTechnical sends message and clears data", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    // Set some technical data first
    act(() => {
      latestWS()._receive({
        type: "technical_update",
        data: {
          symbol: "AAPL",
          indicators: { rsi: 50 },
          timestamp: "t",
        },
      });
    });

    expect(result.current.technicalData).not.toBeNull();

    act(() => {
      result.current.unsubscribeTechnical();
    });

    const ws = latestWS();
    const unsubMsg = ws.sentMessages.find(
      (m) => JSON.parse(m).type === "unsubscribe_technical",
    );
    expect(unsubMsg).toBeDefined();
    expect(result.current.technicalData).toBeNull();
  });

  it("closes existing connection before opening new one", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    const firstWS = latestWS();

    // Start a new analysis
    act(() => {
      result.current.analyze("TSLA");
    });

    // First WS should have been closed
    expect(firstWS.readyState).toBe(MockWebSocket.CLOSED);
    expect(MockWebSocket.instances.length).toBe(2);
  });

  it("URL encodes the token in the WebSocket URL", async () => {
    mockStoreState = { token: "token with spaces&special=chars" };
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });

    expect(latestWS().url).toContain(
      encodeURIComponent("token with spaces&special=chars"),
    );
  });

  it("send does nothing when WebSocket is not open", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result } = renderHook(() => useDeepAnalysisWS());

    // No analyze called, so no WS
    act(() => {
      result.current.subscribeTechnical("AAPL"); // should not throw
    });
  });

  it("cleans up on unmount", async () => {
    const { useDeepAnalysisWS } = await import("../useDeepAnalysisWS");
    const { result, unmount } = renderHook(() => useDeepAnalysisWS());

    act(() => {
      result.current.analyze("AAPL");
    });
    act(() => {
      latestWS()._open();
    });

    const ws = latestWS();

    unmount();

    expect(ws.readyState).toBe(MockWebSocket.CLOSED);
  });
});
