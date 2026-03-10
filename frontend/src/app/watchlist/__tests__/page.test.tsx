/**
 * Comprehensive tests for the Watchlist page.
 * Covers: empty state, populated list, stats, modals, alerts, confirm-remove, quick links,
 *         loading/error branches, StockRow variations, AddStockModal, auth redirect.
 */
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mocks ──────────────────────────────────────────────────────────────────

// Phosphor icons → lightweight proxy
jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return ({ children, ...rest }: any) => (
          <span data-testid={String(prop)} {...rest}>
            {children}
          </span>
        );
      },
    }
  );
});

// next/link
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>
      {children}
    </a>
  );
});

// next/navigation
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/watchlist",
  useSearchParams: () => new URLSearchParams(),
}));

// i18n
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

// API & auth store
const mockWatchlistList = jest.fn().mockResolvedValue({ items: [] });
const mockWatchlistAdd = jest.fn().mockResolvedValue({});
const mockWatchlistRemove = jest.fn().mockResolvedValue({});
const mockWatchlistUpdate = jest.fn().mockResolvedValue({});
const mockQuotes = jest.fn().mockResolvedValue({ quotes: {} });

const mockAuthState: Record<string, any> = {
  user: { id: 1, email: "test@test.com", name: "Test User", username: "testuser", role: "user", is_admin: false },
  token: "test-token",
  isAuthenticated: true,
  _hasHydrated: true,
};

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => (selector ? selector(mockAuthState) : mockAuthState)),
  marketApi: { quotes: (...args: any[]) => mockQuotes(...args) },
  watchlistApi: {
    list: (...args: any[]) => mockWatchlistList(...args),
    add: (...args: any[]) => mockWatchlistAdd(...args),
    remove: (...args: any[]) => mockWatchlistRemove(...args),
    update: (...args: any[]) => mockWatchlistUpdate(...args),
  },
}));

// lib/utils
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v.toFixed(2)}`,
  formatPercent: (v: number) => `${v.toFixed(2)}%`,
  getValueColor: (v: number) => (v >= 0 ? "text-green-500" : "text-red-500"),
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

// sonner
const mockToastSuccess = jest.fn();
const mockToastError = jest.fn();
jest.mock("sonner", () => ({
  toast: { success: mockToastSuccess, error: mockToastError },
}));

// Components
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));

let confirmDialogProps: any = {};
jest.mock("@/components/LazyConfirmDialog", () => ({
  ConfirmDialog: (props: any) => {
    confirmDialogProps = props;
    if (!props.open) return null;
    return (
      <div data-testid="confirm-dialog">
        <span>{props.title}</span>
        <span>{props.description}</span>
        <button data-testid="confirm-yes" onClick={props.onConfirm}>
          {props.confirmLabel}
        </button>
        <button data-testid="confirm-cancel" onClick={props.onCancel}>
          Cancel
        </button>
      </div>
    );
  },
}));

jest.mock("@/components/TickerSearch", () => ({
  TickerSearch: (props: any) => {
    return (
      <input
        data-testid="ticker-search"
        placeholder={props.placeholder}
        onChange={(e: any) => props.onSelect?.(e.target.value, e.target.value)}
      />
    );
  },
}));

jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

jest.mock("@/hooks/useModalAccessibility", () => ({
  useModalAccessibility: () => ({ current: null }),
}));

// ── Helpers ────────────────────────────────────────────────────────────────

import WatchlistPage from "../page";

function createQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderPage() {
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <WatchlistPage />
    </QueryClientProvider>
  );
}

function makeItems(items: Array<{ symbol: string; name: string; alertPrice?: number; alertEnabled?: boolean }>) {
  return items.map((i) => ({
    symbol: i.symbol,
    notes: i.name,
    added_at: "2025-01-01T00:00:00Z",
    target_price_high: i.alertPrice ?? null,
    auto_alert: i.alertEnabled ?? false,
  }));
}

// ── Tests ──────────────────────────────────────────────────────────────────

describe("WatchlistPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockAuthState.isAuthenticated = true;
    mockAuthState._hasHydrated = true;
    mockWatchlistList.mockResolvedValue({ items: [] });
    mockQuotes.mockResolvedValue({ quotes: {} });
    localStorage.clear();
    confirmDialogProps = {};
  });

  // ── Rendering & Auth ────────────────────────────────────────────────────

  it("renders inside AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders the page title via translation key", () => {
    renderPage();
    expect(screen.getByText("watchlist.title")).toBeInTheDocument();
  });

  it("renders the page description", () => {
    renderPage();
    expect(screen.getByText(/Track your favorite stocks/)).toBeInTheDocument();
  });

  it("renders the AIProfessorButton", () => {
    renderPage();
    expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
  });

  it("redirects to /login when not authenticated after hydration", () => {
    mockAuthState.isAuthenticated = false;
    mockAuthState._hasHydrated = true;
    renderPage();
    expect(mockPush).toHaveBeenCalledWith("/login");
  });

  it("does not redirect before hydration", () => {
    mockAuthState.isAuthenticated = false;
    mockAuthState._hasHydrated = false;
    renderPage();
    expect(mockPush).not.toHaveBeenCalled();
  });

  it("returns null when not authenticated", () => {
    mockAuthState.isAuthenticated = false;
    const { container } = renderPage();
    expect(container.querySelector("main")).toBeNull();
  });

  // ── Empty State ─────────────────────────────────────────────────────────

  it("shows empty state when no watchlist items", () => {
    renderPage();
    expect(screen.getByText("No stocks in your watchlist")).toBeInTheDocument();
  });

  it("shows description in empty state", () => {
    renderPage();
    expect(screen.getByText(/Start tracking stocks by adding them to your watchlist/)).toBeInTheDocument();
  });

  it("shows 'Browse Stocks' link in empty state", () => {
    renderPage();
    expect(screen.getByText("Browse Stocks")).toBeInTheDocument();
  });

  it("does not show stats section when empty", () => {
    renderPage();
    expect(screen.queryByText("Stocks Watched")).not.toBeInTheDocument();
  });

  // ── Populated Watchlist ─────────────────────────────────────────────────

  describe("with watchlist items", () => {
    beforeEach(() => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([
          { symbol: "AAPL", name: "Apple Inc" },
          { symbol: "MSFT", name: "Microsoft Corp" },
          { symbol: "TSLA", name: "Tesla Inc", alertPrice: 250, alertEnabled: true },
        ]),
      });
      mockQuotes.mockResolvedValue({
        quotes: {
          AAPL: { price: 185.5, change_percent: 1.25, name: "Apple Inc" },
          MSFT: { price: 420.0, change_percent: -0.5, name: "Microsoft Corp" },
          TSLA: { price: 245.0, change_percent: 3.2, name: "Tesla Inc" },
        },
      });
    });

    it("renders stock symbols in the list", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      expect(screen.getByText("MSFT")).toBeInTheDocument();
      expect(screen.getByText("TSLA")).toBeInTheDocument();
    });

    it("renders stock names from quotes", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("Apple Inc")).toBeInTheDocument());
    });

    it("renders stock prices with formatCurrency", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("$185.50")).toBeInTheDocument());
      expect(screen.getByText("$420.00")).toBeInTheDocument();
    });

    it("renders change percent with formatPercent", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("1.25%")).toBeInTheDocument());
    });

    it("shows stats section with item count", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("Stocks Watched")).toBeInTheDocument());
      expect(screen.getByText("3")).toBeInTheDocument();
    });

    it("shows gaining today count", async () => {
      renderPage();
      // Wait for quotes to load so stats are computed
      await waitFor(() => expect(screen.getByText("$185.50")).toBeInTheDocument());
      await waitFor(() => {
        const gainEl = screen.getByText("Gaining Today").previousElementSibling;
        expect(gainEl?.textContent).toBe("2");
      });
    });

    it("shows losing today count", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("$185.50")).toBeInTheDocument());
      await waitFor(() => {
        const loseEl = screen.getByText("Losing Today").previousElementSibling;
        expect(loseEl?.textContent).toBe("1");
      });
    });

    it("does not show empty state when items exist", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      expect(screen.queryByText("No stocks in your watchlist")).not.toBeInTheDocument();
    });

    it("renders analysis links for each stock", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      const analysisLinks = screen.getAllByTitle("Analyze");
      expect(analysisLinks.length).toBe(3);
    });

    it("renders symbol links pointing to /analysis?symbol=", async () => {
      renderPage();
      await waitFor(() => {
        const aaplLink = screen.getByText("AAPL").closest("a");
        expect(aaplLink).toHaveAttribute("href", "/analysis?symbol=AAPL");
      });
    });

    it("shows alert indicator for items with active alerts", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText(/Alert @ \$250/)).toBeInTheDocument());
    });

    it("renders remove button for each item", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      const removeButtons = screen.getAllByTitle("Remove");
      expect(removeButtons.length).toBe(3);
    });

    it("renders alert button for each item", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      const alertButtons = screen.getAllByTitle("Set Alert");
      expect(alertButtons.length).toBe(3);
    });

    it("shows dash when quote is unavailable for a stock", async () => {
      mockQuotes.mockResolvedValue({
        quotes: {
          AAPL: { price: 185.5, change_percent: 1.25, name: "Apple Inc" },
        },
      });
      renderPage();
      await waitFor(() => expect(screen.getByText("$185.50")).toBeInTheDocument());
      const dashes = screen.getAllByText("—");
      expect(dashes.length).toBeGreaterThanOrEqual(2);
    });
  });

  // ── Loading state ───────────────────────────────────────────────────────

  describe("loading state", () => {
    it("shows spinner icons when quotes are loading", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "AAPL", name: "Apple" }]),
      });
      mockQuotes.mockReturnValue(new Promise(() => {}));
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      expect(screen.getByTestId("CircleNotch")).toBeInTheDocument();
    });
  });

  // ── Add Stock Modal ─────────────────────────────────────────────────────
  // Note: The AddStockModal has no visible trigger in the current page design.
  // The empty state shows a "Browse Stocks" link to /analysis instead.

  describe("AddStockModal", () => {
    it("does not render the add modal by default", () => {
      renderPage();
      expect(screen.queryByText("Add to Watchlist")).not.toBeInTheDocument();
    });

    it("empty state shows 'Browse Stocks' link to analysis page", () => {
      renderPage();
      const link = screen.getByText("Browse Stocks").closest("a");
      expect(link).toHaveAttribute("href", "/analysis");
    });
  });

  // ── Remove Confirmation ─────────────────────────────────────────────────

  describe("remove confirmation", () => {
    beforeEach(() => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "AAPL", name: "Apple Inc" }]),
      });
      mockQuotes.mockResolvedValue({
        quotes: { AAPL: { price: 185.5, change_percent: 1.25, name: "Apple Inc" } },
      });
    });

    it("opens confirm dialog when remove button is clicked", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Remove"));
      await waitFor(() =>
        expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument()
      );
    });

    it("shows correct title in confirm dialog", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Remove"));
      await waitFor(() =>
        expect(screen.getByText("Remove from Watchlist")).toBeInTheDocument()
      );
    });

    it("shows stock symbol in confirm description", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Remove"));
      await waitFor(() =>
        expect(screen.getByText(/Remove AAPL from your watchlist/)).toBeInTheDocument()
      );
    });

    it("calls removeItem on confirm", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Remove"));
      await waitFor(() =>
        expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument()
      );
      fireEvent.click(screen.getByTestId("confirm-yes"));
      await waitFor(() =>
        expect(mockWatchlistRemove).toHaveBeenCalledWith("AAPL")
      );
    });

    it("closes confirm dialog on cancel", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Remove"));
      await waitFor(() =>
        expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument()
      );
      fireEvent.click(screen.getByTestId("confirm-cancel"));
      await waitFor(() =>
        expect(screen.queryByTestId("confirm-dialog")).not.toBeInTheDocument()
      );
    });

    it("confirm button shows 'Remove' label", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Remove"));
      await waitFor(() => {
        expect(confirmDialogProps.confirmLabel).toBe("Remove");
      });
    });

    it("confirm dialog uses warning variant", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Remove"));
      await waitFor(() => {
        expect(confirmDialogProps.variant).toBe("warning");
      });
    });
  });

  // ── Alert Modal ─────────────────────────────────────────────────────────

  describe("alert modal", () => {
    beforeEach(() => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([
          { symbol: "AAPL", name: "Apple Inc", alertPrice: 200, alertEnabled: true },
        ]),
      });
      mockQuotes.mockResolvedValue({
        quotes: { AAPL: { price: 185.5, change_percent: 1.25, name: "Apple Inc" } },
      });
    });

    it("opens alert modal when set-alert button is clicked", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() =>
        expect(screen.getByRole("dialog", { name: "Set price alert" })).toBeInTheDocument()
      );
    });

    it("shows alert modal title", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() =>
        expect(screen.getByText("Set Price Alert")).toBeInTheDocument()
      );
    });

    it("shows current symbol in alert modal description", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() =>
        expect(screen.getByText(/reaches your target price/)).toBeInTheDocument()
      );
    });

    it("pre-fills the alert price input with existing alert price", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() => {
        const input = screen.getByPlaceholderText("Enter price...");
        expect(input).toHaveValue(200);
      });
    });

    it("has Save Alert button", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() =>
        expect(screen.getByText("Save Alert")).toBeInTheDocument()
      );
    });

    it("has Remove Alert button", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() =>
        expect(screen.getByText("Remove Alert")).toBeInTheDocument()
      );
    });

    it("closes alert modal via close button", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() =>
        expect(screen.getByText("Set Price Alert")).toBeInTheDocument()
      );
      fireEvent.click(screen.getByLabelText("Close alert dialog"));
      await waitFor(() =>
        expect(screen.queryByText("Set Price Alert")).not.toBeInTheDocument()
      );
    });

    it("calls updateAlert when clicking Remove Alert", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() =>
        expect(screen.getByText("Remove Alert")).toBeInTheDocument()
      );
      fireEvent.click(screen.getByText("Remove Alert"));
      await waitFor(() =>
        expect(mockWatchlistUpdate).toHaveBeenCalledWith("AAPL", {
          target_price_high: undefined,
          auto_alert: false,
        })
      );
    });

    it("saves alert when Save Alert is clicked with a new price", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() =>
        expect(screen.getByPlaceholderText("Enter price...")).toBeInTheDocument()
      );
      const input = screen.getByPlaceholderText("Enter price...");
      fireEvent.change(input, { target: { value: "300" } });
      fireEvent.click(screen.getByText("Save Alert"));
      await waitFor(() =>
        expect(mockWatchlistUpdate).toHaveBeenCalledWith("AAPL", {
          target_price_high: 300,
          auto_alert: true,
        })
      );
    });

    it("closes alert modal after saving", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() =>
        expect(screen.getByText("Save Alert")).toBeInTheDocument()
      );
      fireEvent.click(screen.getByText("Save Alert"));
      await waitFor(() =>
        expect(screen.queryByText("Set Price Alert")).not.toBeInTheDocument()
      );
    });

    it("has Target Price label", async () => {
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() =>
        expect(screen.getByText("Target Price ($)")).toBeInTheDocument()
      );
    });

    it("sets empty alertPrice for new items without alert", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "GOOG", name: "Alphabet" }]),
      });
      mockQuotes.mockResolvedValue({ quotes: {} });
      renderPage();
      await waitFor(() => expect(screen.getByText("GOOG")).toBeInTheDocument());
      fireEvent.click(screen.getByTitle("Set Alert"));
      await waitFor(() => {
        const input = screen.getByPlaceholderText("Enter price...");
        expect(input).toHaveValue(null);
      });
    });
  });

  // ── Quick Links ─────────────────────────────────────────────────────────

  describe("quick links", () => {
    it("renders Browse Strategies link with correct href", () => {
      renderPage();
      const link = screen.getByText("Browse Strategies");
      expect(link.closest("a")).toHaveAttribute("href", "/strategies");
    });

    it("renders Analyze Stock link with correct href", () => {
      renderPage();
      const link = screen.getByText("Analyze Stock");
      expect(link.closest("a")).toHaveAttribute("href", "/analysis");
    });

    it("renders Dashboard link with correct href", () => {
      renderPage();
      const link = screen.getByText("Dashboard");
      expect(link.closest("a")).toHaveAttribute("href", "/dashboard");
    });

    it("renders bullet separators between links", () => {
      renderPage();
      const bullets = screen.getAllByText("•");
      expect(bullets.length).toBe(2);
    });
  });

  // ── StockRow icon branches ──────────────────────────────────────────────

  describe("StockRow display variants", () => {
    it("renders ArrowUpRight for positive change", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "UP", name: "Up Stock" }]),
      });
      mockQuotes.mockResolvedValue({
        quotes: { UP: { price: 100, change_percent: 2.5, name: "Up Stock" } },
      });
      renderPage();
      await waitFor(() => expect(screen.getByText("$100.00")).toBeInTheDocument());
      expect(screen.getByTestId("ArrowUpRight")).toBeInTheDocument();
    });

    it("renders ArrowDownRight for negative change", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "DOWN", name: "Down Stock" }]),
      });
      mockQuotes.mockResolvedValue({
        quotes: { DOWN: { price: 50, change_percent: -1.5, name: "Down Stock" } },
      });
      renderPage();
      await waitFor(() => expect(screen.getByText("$50.00")).toBeInTheDocument());
      expect(screen.getByTestId("ArrowDownRight")).toBeInTheDocument();
    });

    it("renders Bell icon for item with alert enabled", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "BELL", name: "Bell Stock", alertPrice: 100, alertEnabled: true }]),
      });
      mockQuotes.mockResolvedValue({ quotes: {} });
      renderPage();
      await waitFor(() => expect(screen.getByText("BELL")).toBeInTheDocument());
      expect(screen.getByTestId("Bell")).toBeInTheDocument();
    });

    it("renders BellSlash for items without alert", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "NOALERT", name: "No Alert" }]),
      });
      mockQuotes.mockResolvedValue({ quotes: {} });
      renderPage();
      await waitFor(() => expect(screen.getByText("NOALERT")).toBeInTheDocument());
      expect(screen.getByTestId("BellSlash")).toBeInTheDocument();
    });

    it("renders Star icon for each watchlist item", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "STAR", name: "Star Co" }]),
      });
      mockQuotes.mockResolvedValue({ quotes: {} });
      renderPage();
      await waitFor(() => expect(screen.getByText("STAR")).toBeInTheDocument());
      expect(screen.getByTestId("Star")).toBeInTheDocument();
    });

    it("renders ChartBar icon for each analysis link", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "CHART", name: "Chart Co" }]),
      });
      mockQuotes.mockResolvedValue({ quotes: {} });
      renderPage();
      await waitFor(() => expect(screen.getByText("CHART")).toBeInTheDocument());
      expect(screen.getByTestId("ChartBar")).toBeInTheDocument();
    });
  });

  // ── Stats with zero quotes ──────────────────────────────────────────────

  describe("stats with no quotes data", () => {
    it("shows 0 for gaining and losing when quotes is empty", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "X", name: "X Corp" }]),
      });
      mockQuotes.mockResolvedValue({ quotes: {} });
      renderPage();
      await waitFor(() => expect(screen.getByText("Stocks Watched")).toBeInTheDocument());
      const zeros = screen.getAllByText("0");
      expect(zeros.length).toBeGreaterThanOrEqual(2);
    });
  });

  // ── Stats calculations ─────────────────────────────────────────────────

  describe("stats calculations", () => {
    it("correctly counts all gaining when all positive", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([
          { symbol: "A", name: "A Co" },
          { symbol: "B", name: "B Co" },
        ]),
      });
      mockQuotes.mockResolvedValue({
        quotes: {
          A: { price: 100, change_percent: 1.0, name: "A Co" },
          B: { price: 200, change_percent: 0.5, name: "B Co" },
        },
      });
      renderPage();
      await waitFor(() => expect(screen.getByText("Gaining Today")).toBeInTheDocument());
      expect(screen.getByText("2")).toBeInTheDocument();
    });

    it("correctly counts zero change as gaining (>= 0)", async () => {
      mockWatchlistList.mockResolvedValue({
        items: makeItems([{ symbol: "Z", name: "Zero" }]),
      });
      mockQuotes.mockResolvedValue({
        quotes: { Z: { price: 100, change_percent: 0, name: "Zero" } },
      });
      renderPage();
      // Wait for quote price to render, confirming quotes loaded
      await waitFor(() => expect(screen.getByText("$100.00")).toBeInTheDocument());
      await waitFor(() => {
        const gainingCount = screen.getByText("Gaining Today").previousElementSibling;
        expect(gainingCount?.textContent).toBe("1");
      });
    });
  });
});
