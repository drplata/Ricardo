import { renderHook, act } from "@testing-library/react";

// ── Mocks ────────────────────────────────────────────────
let mockMatchMedia: jest.Mock;
let swRegistration: {
  waiting: { postMessage: jest.Mock } | null;
  installing: { addEventListener: jest.Mock; state: string } | null;
  addEventListener: jest.Mock;
};

beforeAll(() => {
  // Mock matchMedia
  mockMatchMedia = jest.fn().mockReturnValue({ matches: false });
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: mockMatchMedia,
  });
});

// Mock localStorage
const localStorageMock = (() => {
  let store: Record<string, string> = {};
  return {
    getItem: jest.fn((key: string) => store[key] ?? null),
    setItem: jest.fn((key: string, val: string) => {
      store[key] = val;
    }),
    removeItem: jest.fn((key: string) => {
      delete store[key];
    }),
    clear: jest.fn(() => {
      store = {};
    }),
  };
})();
Object.defineProperty(window, "localStorage", { value: localStorageMock });

// ── Import after mocks ──────────────────────────────────
import { usePWA } from "../usePWA";

describe("usePWA", () => {
  let addEventListenerSpy: jest.SpyInstance;
  let removeEventListenerSpy: jest.SpyInstance;

  beforeEach(() => {
    jest.clearAllMocks();
    localStorageMock.clear();
    mockMatchMedia.mockReturnValue({ matches: false });

    swRegistration = {
      waiting: null,
      installing: null,
      addEventListener: jest.fn(),
    };

    // Mock serviceWorker
    Object.defineProperty(navigator, "serviceWorker", {
      writable: true,
      value: {
        register: jest.fn().mockResolvedValue(swRegistration),
        addEventListener: jest.fn(),
        controller: null,
      },
    });

    addEventListenerSpy = jest.spyOn(window, "addEventListener");
    removeEventListenerSpy = jest.spyOn(window, "removeEventListener");
  });

  afterEach(() => {
    addEventListenerSpy.mockRestore();
    removeEventListenerSpy.mockRestore();
  });

  it("returns initial state", () => {
    const { result } = renderHook(() => usePWA());

    expect(result.current.canInstall).toBe(false);
    expect(result.current.isInstalled).toBe(false);
    expect(result.current.updateAvailable).toBe(false);
    expect(typeof result.current.installApp).toBe("function");
    expect(typeof result.current.applyUpdate).toBe("function");
    expect(typeof result.current.dismissInstall).toBe("function");
  });

  it("registers service worker on mount", () => {
    renderHook(() => usePWA());

    expect(navigator.serviceWorker.register).toHaveBeenCalledWith("/sw.js", {
      scope: "/",
    });
  });

  it("listens for beforeinstallprompt and appinstalled events", () => {
    renderHook(() => usePWA());

    const eventNames = addEventListenerSpy.mock.calls.map(
      (call: [string]) => call[0]
    );
    expect(eventNames).toContain("beforeinstallprompt");
    expect(eventNames).toContain("appinstalled");
  });

  it("removes event listeners on unmount", () => {
    const { unmount } = renderHook(() => usePWA());
    unmount();

    const eventNames = removeEventListenerSpy.mock.calls.map(
      (call: [string]) => call[0]
    );
    expect(eventNames).toContain("beforeinstallprompt");
    expect(eventNames).toContain("appinstalled");
  });

  it("sets canInstall when beforeinstallprompt fires", () => {
    const { result } = renderHook(() => usePWA());

    const handler = addEventListenerSpy.mock.calls.find(
      (call: [string]) => call[0] === "beforeinstallprompt"
    )?.[1];

    const fakeEvent = {
      preventDefault: jest.fn(),
      prompt: jest.fn(),
      userChoice: Promise.resolve({ outcome: "accepted" }),
    };

    act(() => {
      handler(fakeEvent);
    });

    expect(fakeEvent.preventDefault).toHaveBeenCalled();
    expect(result.current.canInstall).toBe(true);
  });

  it("does not show install prompt if recently dismissed", () => {
    // Simulate recent dismissal (5 minutes ago)
    localStorageMock.setItem(
      "si-pwa-install-dismissed",
      String(Date.now() - 5 * 60 * 1000)
    );

    const { result } = renderHook(() => usePWA());

    const handler = addEventListenerSpy.mock.calls.find(
      (call: [string]) => call[0] === "beforeinstallprompt"
    )?.[1];

    act(() => {
      handler({ preventDefault: jest.fn() });
    });

    expect(result.current.canInstall).toBe(false);
  });

  it("detects standalone mode as installed", () => {
    mockMatchMedia.mockReturnValue({ matches: true });

    const { result } = renderHook(() => usePWA());

    expect(result.current.isInstalled).toBe(true);
    expect(result.current.canInstall).toBe(false);
  });

  it("installApp triggers the deferred prompt", async () => {
    const { result } = renderHook(() => usePWA());

    const fakePrompt = {
      preventDefault: jest.fn(),
      prompt: jest.fn().mockResolvedValue(undefined),
      userChoice: Promise.resolve({ outcome: "accepted" as const }),
    };

    // Simulate beforeinstallprompt
    const handler = addEventListenerSpy.mock.calls.find(
      (call: [string]) => call[0] === "beforeinstallprompt"
    )?.[1];

    act(() => {
      handler(fakePrompt);
    });

    let accepted: boolean | undefined;
    await act(async () => {
      accepted = await result.current.installApp();
    });

    expect(fakePrompt.prompt).toHaveBeenCalled();
    expect(accepted).toBe(true);
    expect(result.current.canInstall).toBe(false);
  });

  it("dismissInstall saves timestamp and hides banner", () => {
    const { result } = renderHook(() => usePWA());

    // First trigger canInstall
    const handler = addEventListenerSpy.mock.calls.find(
      (call: [string]) => call[0] === "beforeinstallprompt"
    )?.[1];

    act(() => {
      handler({ preventDefault: jest.fn() });
    });

    expect(result.current.canInstall).toBe(true);

    act(() => {
      result.current.dismissInstall();
    });

    expect(result.current.canInstall).toBe(false);
    expect(localStorageMock.setItem).toHaveBeenCalledWith(
      "si-pwa-install-dismissed",
      expect.any(String)
    );
  });

  it("detects waiting service worker as update available", async () => {
    const waitingSW = { postMessage: jest.fn() };
    swRegistration.waiting = waitingSW;

    const { result } = renderHook(() => usePWA());

    // Wait for the SW registration promise
    await act(async () => {
      await Promise.resolve();
    });

    expect(result.current.updateAvailable).toBe(true);
  });

  it("applyUpdate sends skipWaiting to waiting worker", async () => {
    const waitingSW = { postMessage: jest.fn() };
    swRegistration.waiting = waitingSW;

    const { result } = renderHook(() => usePWA());

    await act(async () => {
      await Promise.resolve();
    });

    act(() => {
      result.current.applyUpdate();
    });

    expect(waitingSW.postMessage).toHaveBeenCalledWith("skipWaiting");
  });

  it("sets isInstalled=true and canInstall=false on appinstalled event", () => {
    const { result } = renderHook(() => usePWA());

    const handler = addEventListenerSpy.mock.calls.find(
      (call: [string]) => call[0] === "appinstalled"
    )?.[1];

    act(() => {
      handler(new Event("appinstalled"));
    });

    expect(result.current.isInstalled).toBe(true);
    expect(result.current.canInstall).toBe(false);
  });

  it("installApp returns false when no deferred prompt", async () => {
    const { result } = renderHook(() => usePWA());

    let accepted: boolean | undefined;
    await act(async () => {
      accepted = await result.current.installApp();
    });

    expect(accepted).toBe(false);
  });
});
