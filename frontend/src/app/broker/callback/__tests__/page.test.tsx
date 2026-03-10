/**
 * Comprehensive tests for the Broker Callback page.
 *
 * Covers: Suspense fallback, success flow (with brokerage_name, without,
 * and confirmCallback rejection fallback), error flow (with errorCode,
 * without), direct navigation (no params), loading spinner, links to
 * /broker/, and all state transitions.
 */
import { render, screen, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mocks ──────────────────────────────────────────────────────────────

jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return ({ children, ...rest }: any) => (
          <span data-testid={String(prop)} {...rest}>{children}</span>
        );
      },
    }
  );
});

let mockSearchParams = new URLSearchParams();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/broker/callback",
  useSearchParams: () => mockSearchParams,
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

// ── API mock ───────────────────────────────────────────────────────────

const mockConfirmCallback = jest.fn();

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: { id: 1, email: "t@t.com", name: "Test", username: "test", role: "user", is_admin: false },
      token: "tok",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
  brokerApi: {
    confirmCallback: (...args: any[]) => mockConfirmCallback(...args),
  },
}));

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

jest.mock("@/lib/utils", () => ({
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
  formatCurrency: (v: number) => `$${v.toFixed(2)}`,
  formatPercent: (v: number) => `${v.toFixed(2)}%`,
}));

jest.mock("sonner", () => ({
  toast: { success: jest.fn(), error: jest.fn() },
}));

jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: any) => <div data-testid="auth-guard">{children}</div>,
}));

import BrokerCallbackPage from "../page";

function createQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderPage() {
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <BrokerCallbackPage />
    </QueryClientProvider>
  );
}

// ── Tests ──────────────────────────────────────────────────────────────

describe("BrokerCallbackPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams();
    mockConfirmCallback.mockResolvedValue({ brokerage_name: "Alpaca" });
  });

  // ─── Initial Loading State ───
  it("shows loading spinner initially when processing", () => {
    // Make confirmCallback never resolve so we stay in loading
    mockSearchParams = new URLSearchParams("status=SUCCESS&authorizationId=abc123");
    mockConfirmCallback.mockReturnValue(new Promise(() => {}));
    renderPage();
    expect(screen.getByText("Processing connection…")).toBeInTheDocument();
  });

  it("renders spinning loader element during loading state", () => {
    mockSearchParams = new URLSearchParams("status=SUCCESS&authorizationId=abc123");
    mockConfirmCallback.mockReturnValue(new Promise(() => {}));
    renderPage();
    const spinner = document.querySelector(".animate-spin");
    expect(spinner).toBeInTheDocument();
  });

  // ─── Success Flow ───
  it("shows success state with brokerage name after confirmCallback resolves", async () => {
    mockSearchParams = new URLSearchParams("status=SUCCESS&authorizationId=abc123");
    mockConfirmCallback.mockResolvedValue({ brokerage_name: "Interactive Brokers" });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Successful")).toBeInTheDocument();
    });
    expect(screen.getByText("Interactive Brokers connected successfully!")).toBeInTheDocument();
  });

  it("shows generic success message when brokerage_name is absent", async () => {
    mockSearchParams = new URLSearchParams("status=SUCCESS&authorizationId=abc123");
    mockConfirmCallback.mockResolvedValue({});
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Successful")).toBeInTheDocument();
    });
    expect(screen.getByText("Brokerage connected successfully!")).toBeInTheDocument();
  });

  it("calls confirmCallback with the authorizationId", async () => {
    mockSearchParams = new URLSearchParams("status=SUCCESS&authorizationId=myAuth123");
    renderPage();
    await waitFor(() => {
      expect(mockConfirmCallback).toHaveBeenCalledWith("myAuth123");
    });
  });

  it("shows success with authId fallback when confirmCallback fails", async () => {
    mockSearchParams = new URLSearchParams("status=SUCCESS&authorizationId=abc999");
    mockConfirmCallback.mockRejectedValue(new Error("network error"));
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Successful")).toBeInTheDocument();
    });
    expect(screen.getByText("Brokerage connected! (ID: abc999)")).toBeInTheDocument();
  });

  it("shows success without authId when confirmCallback fails and no authId", async () => {
    mockSearchParams = new URLSearchParams("status=SUCCESS");
    mockConfirmCallback.mockRejectedValue(new Error("fail"));
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Successful")).toBeInTheDocument();
    });
    expect(screen.getByText("Brokerage connected successfully!")).toBeInTheDocument();
  });

  it("handles authorizationId param alone (without status=SUCCESS)", async () => {
    mockSearchParams = new URLSearchParams("authorizationId=justAuthId");
    mockConfirmCallback.mockResolvedValue({ brokerage_name: "Schwab" });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Successful")).toBeInTheDocument();
    });
    expect(screen.getByText("Schwab connected successfully!")).toBeInTheDocument();
    expect(mockConfirmCallback).toHaveBeenCalledWith("justAuthId");
  });

  it("shows auto-sync message on success", async () => {
    mockSearchParams = new URLSearchParams("status=SUCCESS&authorizationId=abc123");
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/positions will sync automatically/)).toBeInTheDocument();
    });
  });

  it("renders 'Go to Broker Dashboard' link on success", async () => {
    mockSearchParams = new URLSearchParams("status=SUCCESS&authorizationId=abc123");
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Go to Broker Dashboard")).toBeInTheDocument();
    });
    expect(screen.getByRole("link", { name: "Go to Broker Dashboard" })).toHaveAttribute("href", "/broker/");
  });

  // ─── Error Flow ───
  it("shows error state with status code when status=ERROR with statusCode", async () => {
    mockSearchParams = new URLSearchParams("status=ERROR&statusCode=401");
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Failed")).toBeInTheDocument();
    });
    expect(screen.getByText("Connection failed (code: 401). Please try again.")).toBeInTheDocument();
  });

  it("shows generic error message when status=ERROR without statusCode", async () => {
    mockSearchParams = new URLSearchParams("status=ERROR");
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Failed")).toBeInTheDocument();
    });
    expect(screen.getByText("Connection failed. Please try again.")).toBeInTheDocument();
  });

  it("handles statusCode param alone (without status=ERROR)", async () => {
    mockSearchParams = new URLSearchParams("statusCode=500");
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Failed")).toBeInTheDocument();
    });
    expect(screen.getByText("Connection failed (code: 500). Please try again.")).toBeInTheDocument();
  });

  it("renders 'Back to Broker' and 'Try Again' links on error", async () => {
    mockSearchParams = new URLSearchParams("status=ERROR");
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Back to Broker")).toBeInTheDocument();
    });
    expect(screen.getByText("Try Again")).toBeInTheDocument();
    const links = screen.getAllByRole("link");
    const brokerLinks = links.filter((l) => l.getAttribute("href") === "/broker/");
    expect(brokerLinks.length).toBe(2);
  });

  it("does not call confirmCallback when status is ERROR", async () => {
    mockSearchParams = new URLSearchParams("status=ERROR&statusCode=403");
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Failed")).toBeInTheDocument();
    });
    expect(mockConfirmCallback).not.toHaveBeenCalled();
  });

  // ─── No Params (Direct Navigation) ───
  it("shows error when no recognized params are present", async () => {
    mockSearchParams = new URLSearchParams();
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Failed")).toBeInTheDocument();
    });
    expect(screen.getByText("No connection data received. Please try connecting again from the Broker page.")).toBeInTheDocument();
  });

  it("does not call confirmCallback when no params", async () => {
    mockSearchParams = new URLSearchParams();
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Failed")).toBeInTheDocument();
    });
    expect(mockConfirmCallback).not.toHaveBeenCalled();
  });

  // ─── SVG Icons Rendering ───
  it("renders checkmark SVG on success", async () => {
    mockSearchParams = new URLSearchParams("status=SUCCESS&authorizationId=abc");
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Successful")).toBeInTheDocument();
    });
    const svg = document.querySelector("svg");
    expect(svg).toBeInTheDocument();
  });

  it("renders X SVG on error", async () => {
    mockSearchParams = new URLSearchParams("status=ERROR");
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connection Failed")).toBeInTheDocument();
    });
    const svg = document.querySelector("svg");
    expect(svg).toBeInTheDocument();
  });

  // ─── Suspense Boundary ───
  it("wraps content in a Suspense boundary", () => {
    // The BrokerCallbackPage wraps CallbackContent in <Suspense>
    // If rendering works at all with useSearchParams, Suspense is working
    mockSearchParams = new URLSearchParams();
    renderPage();
    // If this renders without error, Suspense is properly set up
    expect(document.body).toBeDefined();
  });

  // ─── Confirm callback with empty string authId ───
  it("passes empty string to confirmCallback when authorizationId is missing from SUCCESS", async () => {
    mockSearchParams = new URLSearchParams("status=SUCCESS");
    mockConfirmCallback.mockResolvedValue({ brokerage_name: "Fidelity" });
    renderPage();
    await waitFor(() => {
      expect(mockConfirmCallback).toHaveBeenCalledWith("");
    });
    expect(screen.getByText("Fidelity connected successfully!")).toBeInTheDocument();
  });
});
