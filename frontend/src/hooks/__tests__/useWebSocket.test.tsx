/**
 * Tests for useWebSocket hook.
 */
import { renderHook, act } from "@testing-library/react";

// ---- Mock dependencies ----
const mockToken = "test-jwt-token";

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => {
    const state = { token: mockToken };
    return selector ? selector(state) : state;
  }),
}));

// ---- Mock WebSocket ----
class MockWebSocket {
  static OPEN = 1;
  static CLOSED = 3;
  static instances: MockWebSocket[] = [];

  url: string;
  readyState = MockWebSocket.OPEN;
  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  sentMessages: string[] = [];

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
    // Simulate async open
    setTimeout(() => {
      this.onopen?.(new Event("open"));
    }, 0);
  }

  send(data: string) {
    this.sentMessages.push(data);
  }

  close(code?: number, reason?: string) {
    this.readyState = MockWebSocket.CLOSED;
    this.onclose?.(new CloseEvent("close", { code: code || 1000, reason }));
  }

  // Test helper: simulate server message
  simulateMessage(data: Record<string, unknown>) {
    this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(data) }));
  }

  // Test helper: simulate error
  simulateError() {
    this.onerror?.(new Event("error"));
  }
}

// Install mock
Object.defineProperty(global, "WebSocket", {
  value: MockWebSocket,
  writable: true,
});

// Need to also set the static OPEN/CLOSED
(global as any).WebSocket.OPEN = 1;
(global as any).WebSocket.CLOSED = 3;

import { useWebSocket, type WSMessage } from "@/hooks/useWebSocket";

describe("useWebSocket", () => {
  beforeEach(() => {
    jest.useFakeTimers();
    MockWebSocket.instances = [];
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  it("connects when enabled and token is present", () => {
    renderHook(() => useWebSocket({ enabled: true }));

    act(() => {
      jest.advanceTimersByTime(10);
    });

    expect(MockWebSocket.instances.length).toBeGreaterThanOrEqual(1);
    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1]!;
    expect(ws.url).toContain("/api/v1/ws/stream");
  });

  it("does not connect when enabled is false", () => {
    const initialCount = MockWebSocket.instances.length;
    renderHook(() => useWebSocket({ enabled: false }));

    act(() => {
      jest.advanceTimersByTime(100);
    });

    expect(MockWebSocket.instances.length).toBe(initialCount);
  });

  it("status becomes connected on open", () => {
    const { result } = renderHook(() => useWebSocket({ enabled: true }));

    act(() => {
      jest.advanceTimersByTime(10);
    });

    expect(result.current.status).toBe("connected");
  });

  it("subscribes to channels on connect", () => {
    renderHook(() =>
      useWebSocket({ enabled: true, channels: ["market", "alerts"] })
    );

    act(() => {
      jest.advanceTimersByTime(10);
    });

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1]!;
    const subscriptions = ws.sentMessages
      .map((m) => JSON.parse(m))
      .filter((m) => m.action === "subscribe");

    expect(subscriptions).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ channel: "market" }),
        expect.objectContaining({ channel: "alerts" }),
      ])
    );
  });

  it("processes incoming messages and updates lastMessage", () => {
    const onMessage = jest.fn();
    const { result } = renderHook(() =>
      useWebSocket({ enabled: true, onMessage })
    );

    act(() => {
      jest.advanceTimersByTime(10);
    });

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1]!;
    const testMsg: WSMessage = {
      channel: "market",
      event: "price_update",
      data: { symbol: "AAPL", price: 195.5 },
      timestamp: "2026-02-07T10:00:00Z",
    };

    act(() => {
      ws.simulateMessage(testMsg as unknown as Record<string, unknown>);
    });

    expect(result.current.lastMessage).toEqual(testMsg);
    expect(onMessage).toHaveBeenCalledWith(testMsg);
  });

  it("skips heartbeat messages", () => {
    const onMessage = jest.fn();
    const { result } = renderHook(() =>
      useWebSocket({ enabled: true, onMessage })
    );

    act(() => {
      jest.advanceTimersByTime(10);
    });

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1]!;

    act(() => {
      ws.simulateMessage({
        channel: "system",
        event: "heartbeat",
        data: {},
        timestamp: "2026-02-07T10:00:00Z",
      });
    });

    expect(onMessage).not.toHaveBeenCalled();
    expect(result.current.lastMessage).toBeNull();
  });

  it("sends heartbeat pings periodically", () => {
    renderHook(() => useWebSocket({ enabled: true }));

    act(() => {
      jest.advanceTimersByTime(10);
    });

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1]!;
    const beforePing = ws.sentMessages.length;

    act(() => {
      jest.advanceTimersByTime(30_000); // 30s heartbeat
    });

    const pings = ws.sentMessages
      .slice(beforePing)
      .map((m) => JSON.parse(m))
      .filter((m) => m.action === "ping");

    expect(pings.length).toBeGreaterThanOrEqual(1);
  });

  it("send() sends JSON payload", () => {
    const { result } = renderHook(() => useWebSocket({ enabled: true }));

    act(() => {
      jest.advanceTimersByTime(10);
    });

    act(() => {
      result.current.send({ action: "custom", data: "test" });
    });

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1]!;
    const last = JSON.parse(ws.sentMessages[ws.sentMessages.length - 1]!);
    expect(last).toEqual({ action: "custom", data: "test" });
  });

  it("subscribe() sends subscribe action", () => {
    const { result } = renderHook(() => useWebSocket({ enabled: true }));

    act(() => {
      jest.advanceTimersByTime(10);
    });

    act(() => {
      result.current.subscribe("portfolio");
    });

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1]!;
    const msgs = ws.sentMessages.map((m) => JSON.parse(m));
    expect(msgs).toContainEqual({ action: "subscribe", channel: "portfolio" });
  });

  it("unsubscribe() sends unsubscribe action", () => {
    const { result } = renderHook(() => useWebSocket({ enabled: true }));

    act(() => {
      jest.advanceTimersByTime(10);
    });

    act(() => {
      result.current.unsubscribe("market");
    });

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1]!;
    const msgs = ws.sentMessages.map((m) => JSON.parse(m));
    expect(msgs).toContainEqual({ action: "unsubscribe", channel: "market" });
  });

  it("disconnect() closes the WebSocket", () => {
    const { result } = renderHook(() => useWebSocket({ enabled: true }));

    act(() => {
      jest.advanceTimersByTime(10);
    });

    expect(result.current.status).toBe("connected");

    act(() => {
      result.current.disconnect();
    });

    expect(result.current.status).toBe("disconnected");
  });

  it("status becomes error on WebSocket error", () => {
    const { result } = renderHook(() => useWebSocket({ enabled: true }));

    act(() => {
      jest.advanceTimersByTime(10);
    });

    const ws = MockWebSocket.instances[MockWebSocket.instances.length - 1]!;

    act(() => {
      ws.simulateError();
    });

    expect(result.current.status).toBe("error");
  });
});
