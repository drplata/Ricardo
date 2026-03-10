/**
 * Comprehensive tests for useStreaming hook.
 */
import { renderHook, act, waitFor } from "@testing-library/react";

// ---- Mock dependencies ----
const mockToken = "test-jwt-token";
const mockRefreshToken = "test-refresh-token";
const mockUser = { id: "1", name: "User" };
let mockStoreState: Record<string, unknown>;

const mockLogin = jest.fn();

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

// ---- Helpers ----

function createMockSSEStream(events: Array<{ event: string; data: string }>) {
  const text = events.map((e) => `event: ${e.event}\ndata: ${e.data}\n\n`).join("");
  const encoder = new TextEncoder();
  const encoded = encoder.encode(text);
  return new ReadableStream({
    start(controller) {
      controller.enqueue(encoded);
      controller.close();
    },
  });
}

function createChunkedSSEStream(events: Array<{ event: string; data: string }>) {
  // Send each event as a separate chunk to test buffering
  const encoder = new TextEncoder();
  const chunks = events.map((e) => encoder.encode(`event: ${e.event}\ndata: ${e.data}\n\n`));
  let idx = 0;
  return new ReadableStream({
    pull(controller) {
      if (idx < chunks.length) {
        controller.enqueue(chunks[idx]!);
        idx++;
      } else {
        controller.close();
      }
    },
  });
}

beforeEach(() => {
  jest.clearAllMocks();
  mockStoreState = {
    token: mockToken,
    refreshToken: mockRefreshToken,
    user: mockUser,
    login: mockLogin,
  };
});

describe("useStreaming", () => {
  it("starts with idle status", async () => {
    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());
    expect(result.current.status).toBe("idle");
    expect(result.current.content).toBe("");
    expect(result.current.error).toBeNull();
    expect(result.current.usage).toBeNull();
  });

  it("streams deltas and completes", async () => {
    const events = [
      { event: "delta", data: JSON.stringify({ content: "Hello " }) },
      { event: "delta", data: JSON.stringify({ content: "world" }) },
      { event: "complete", data: JSON.stringify({ content: "Hello world", usage: { total_tokens: 15 } }) },
    ];
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: createMockSSEStream(events) });

    const { useStreaming } = await import("../useStreaming");
    const onDelta = jest.fn();
    const onComplete = jest.fn();
    const { result } = renderHook(() => useStreaming({ onDelta, onComplete }));

    await act(async () => {
      await result.current.startStream("/analysis/stream", { prompt: "Analyze AAPL" });
    });

    await waitFor(() => expect(result.current.status).toBe("complete"));
    expect(result.current.content).toBe("Hello world");
    expect(onDelta).toHaveBeenCalledWith("Hello ");
    expect(onDelta).toHaveBeenCalledWith("world");
    expect(onComplete).toHaveBeenCalledWith({
      content: "Hello world",
      usage: { total_tokens: 15 },
    });
    expect(result.current.usage).toEqual({ total_tokens: 15 });
  });

  it("handles stream with chunked delivery", async () => {
    const events = [
      { event: "delta", data: JSON.stringify({ content: "A" }) },
      { event: "delta", data: JSON.stringify({ content: "B" }) },
      { event: "complete", data: JSON.stringify({ content: "AB", usage: null }) },
    ];
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: createChunkedSSEStream(events) });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("complete"));
    expect(result.current.content).toBe("AB");
  });

  it("handles complete event with content for non-streaming providers", async () => {
    const events = [
      { event: "complete", data: JSON.stringify({ content: "Full response", usage: { total_tokens: 50 } }) },
    ];
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: createMockSSEStream(events) });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("complete"));
    expect(result.current.content).toBe("Full response");
  });

  it("handles error events from SSE stream", async () => {
    const events = [
      { event: "error", data: JSON.stringify({ content: "Provider unavailable" }) },
    ];
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: createMockSSEStream(events) });

    const { useStreaming } = await import("../useStreaming");
    const onError = jest.fn();
    const { result } = renderHook(() => useStreaming({ onError }));

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.error).toBe("Provider unavailable");
    expect(onError).toHaveBeenCalledWith("Provider unavailable");
  });

  it("handles unknown error event with fallback message", async () => {
    const events = [
      { event: "error", data: JSON.stringify({}) },
    ];
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: createMockSSEStream(events) });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.error).toBe("Unknown streaming error");
  });

  it("completes without terminal event when stream ends", async () => {
    const events = [
      { event: "delta", data: JSON.stringify({ content: "partial" }) },
    ];
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: createMockSSEStream(events) });

    const { useStreaming } = await import("../useStreaming");
    const onComplete = jest.fn();
    const { result } = renderHook(() => useStreaming({ onComplete }));

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("complete"));
    expect(onComplete).toHaveBeenCalledWith({ content: "partial", usage: null });
  });

  it("handles HTTP 402 error", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 402,
      text: async () => JSON.stringify({ detail: "Insufficient credits" }),
    });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.error).toContain("Insufficient credits");
  });

  it("handles HTTP 401 error with session expired message", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 401,
      text: async () => JSON.stringify({ detail: "Unauthorized" }),
    });
    // No refresh token
    mockStoreState = { ...mockStoreState, refreshToken: null };

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.error).toContain("Session expired");
  });

  it("handles HTTP 401 with successful token refresh", async () => {
    let callCount = 0;
    global.fetch = jest.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/refresh")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({ access_token: "new-token", refresh_token: "new-refresh" }),
        });
      }
      callCount++;
      if (callCount === 1) {
        return Promise.resolve({ ok: false, status: 401, text: async () => '{"detail":"expired"}' });
      }
      // Second call after refresh
      return Promise.resolve({
        ok: true,
        body: createMockSSEStream([
          { event: "complete", data: JSON.stringify({ content: "refreshed", usage: null }) },
        ]),
      });
    });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("complete"));
    expect(result.current.content).toBe("refreshed");
    expect(mockLogin).toHaveBeenCalledWith("new-token", "new-refresh", mockUser);
  });

  it("handles HTTP error with plain text body", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 500,
      text: async () => "Internal Server Error",
    });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.error).toContain("Internal Server Error");
  });

  it("handles HTTP error with nested detail.message", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 500,
      text: async () => JSON.stringify({ detail: { message: "Nested error" } }),
    });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.error).toContain("Nested error");
  });

  it("handles no response stream available", async () => {
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: null });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.error).toContain("No response stream available");
  });

  it("fails gracefully when no token", async () => {
    mockStoreState = { ...mockStoreState, token: null };

    const { useStreaming } = await import("../useStreaming");
    const onError = jest.fn();
    const { result } = renderHook(() => useStreaming({ onError }));

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    expect(result.current.status).toBe("error");
    expect(result.current.error).toBe("Not authenticated — please log in");
    expect(onError).toHaveBeenCalledWith("Not authenticated — please log in");
  });

  it("handles fetch rejection (network error)", async () => {
    global.fetch = jest.fn().mockRejectedValue(new Error("Network failure"));

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.error).toBe("Network failure");
  });

  it("handles AbortError gracefully as complete", async () => {
    const abortError = new Error("Aborted");
    abortError.name = "AbortError";
    global.fetch = jest.fn().mockRejectedValue(abortError);

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("complete"));
    expect(result.current.error).toBeNull();
  });

  it("abort sets status to complete", async () => {
    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    act(() => {
      result.current.abort();
    });

    expect(result.current.status).toBe("complete");
  });

  it("reset clears all state to idle", async () => {
    const events = [
      { event: "complete", data: JSON.stringify({ content: "done", usage: { total_tokens: 5 } }) },
    ];
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: createMockSSEStream(events) });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });
    await waitFor(() => expect(result.current.status).toBe("complete"));

    act(() => {
      result.current.reset();
    });

    expect(result.current.status).toBe("idle");
    expect(result.current.content).toBe("");
    expect(result.current.error).toBeNull();
    expect(result.current.usage).toBeNull();
  });

  it("aborts previous stream when starting a new one", async () => {
    let resolveFirst: (value: any) => void;
    const firstPromise = new Promise((r) => { resolveFirst = r; });

    global.fetch = jest.fn()
      .mockImplementationOnce(() => firstPromise)
      .mockResolvedValueOnce({
        ok: true,
        body: createMockSSEStream([
          { event: "complete", data: JSON.stringify({ content: "second", usage: null }) },
        ]),
      });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    // Start first stream (won't resolve)
    act(() => {
      result.current.startStream("/test", { prompt: "first" });
    });

    // Start second stream — should abort first
    await act(async () => {
      await result.current.startStream("/test", { prompt: "second" });
    });

    await waitFor(() => expect(result.current.status).toBe("complete"));
    expect(result.current.content).toBe("second");
  });

  it("skips malformed JSON in SSE events", async () => {
    const text = "event: delta\ndata: not-json\n\nevent: complete\ndata: " + JSON.stringify({ content: "ok", usage: null }) + "\n\n";
    const encoder = new TextEncoder();
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(text));
        controller.close();
      },
    });
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: stream });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("complete"));
    expect(result.current.content).toBe("ok");
  });

  it("skips empty SSE events", async () => {
    const text = "\n\nevent: complete\ndata: " + JSON.stringify({ content: "ok", usage: null }) + "\n\n";
    const encoder = new TextEncoder();
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(text));
        controller.close();
      },
    });
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: stream });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("complete"));
  });

  it("handles SSE event without data line", async () => {
    const text = "event: delta\n\n\nevent: complete\ndata: " + JSON.stringify({ content: "ok", usage: null }) + "\n\n";
    const encoder = new TextEncoder();
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(text));
        controller.close();
      },
    });
    global.fetch = jest.fn().mockResolvedValue({ ok: true, body: stream });

    const { useStreaming } = await import("../useStreaming");
    const { result } = renderHook(() => useStreaming());

    await act(async () => {
      await result.current.startStream("/test", { prompt: "test" });
    });

    await waitFor(() => expect(result.current.status).toBe("complete"));
  });
});
