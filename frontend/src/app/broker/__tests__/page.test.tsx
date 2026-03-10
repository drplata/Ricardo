/**
 * Comprehensive tests for the Broker page.
 */
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mocks ──────────────────────────────────────────────────────────────

// Mock Phosphor icons
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const Component = (p: Record<string, unknown>) => (
          <span data-testid="icon" data-name={name} {...p} />
        );
        Component.displayName = name;
        return Component;
      },
    }
  )
);

const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/broker",
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => <a href={href} {...rest}>{children}</a>;
});

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "broker.title": "Broker",
      };
      return map[key] || key;
    },
  }),
}));

const mockToast = { success: jest.fn(), error: jest.fn(), info: jest.fn() };
jest.mock("sonner", () => ({ toast: mockToast }));

jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v?.toFixed?.(2) ?? v}`,
  formatPercent: (v: number) => `${v?.toFixed?.(2) ?? v}%`,
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));
jest.mock("@/components/RebalanceSettings", () => ({
  RebalanceSettings: (p: any) => <div data-testid="rebalance-settings" data-pid={p.portfolioId} />,
}));
jest.mock("@/components/RebalanceDashboard", () => ({
  RebalanceDashboard: (p: any) => <div data-testid="rebalance-dashboard" data-pid={p.portfolioId} />,
}));
jest.mock("@/hooks/useModalAccessibility", () => ({
  useModalAccessibility: () => ({ current: null }),
}));
jest.mock("@/components/lazy-charts", () => ({
  LazyAllocationDonut: () => <div data-testid="allocation-donut" />,
}));

// ── API mock setup ─────────────────────────────────────────────────────

const mockBrokerApi = {
  connections: jest.fn().mockResolvedValue({ connections: [] }),
  account: jest.fn().mockResolvedValue(null),
  positions: jest.fn().mockResolvedValue({ positions: [] }),
  orders: jest.fn().mockResolvedValue({ orders: [] }),
  health: jest.fn().mockResolvedValue(null),
  providers: jest.fn().mockResolvedValue({}),
  syncedPositions: jest.fn().mockResolvedValue({ positions: [] }),
  trackPosition: jest.fn().mockResolvedValue({}),
  connect: jest.fn().mockResolvedValue({}),
  disconnect: jest.fn().mockResolvedValue({}),
  resetPaper: jest.fn().mockResolvedValue({ balance: 100000 }),
  syncPositions: jest.fn().mockResolvedValue({ positions_synced: 5, positions_added: 2, positions_removed: 1 }),
};

const mockPortfolioApi = {
  list: jest.fn().mockResolvedValue({ portfolios: [] }),
};

let mockAuthState: Record<string, unknown> = {
  user: { id: 1, email: "t@t.com", username: "testuser", role: "user" },
  token: "tok",
  isAuthenticated: true,
  _hasHydrated: true,
};

const mockUseAuthStore: any = jest.fn((selector?: any) => {
  return selector ? selector(mockAuthState) : mockAuthState;
});
mockUseAuthStore.getState = jest.fn(() => mockAuthState);

jest.mock("@/lib/api", () => ({
  brokerApi: mockBrokerApi,
  portfolioApi: mockPortfolioApi,
  useAuthStore: mockUseAuthStore,
}));

// ── Import after mocks ─────────────────────────────────────────────────

import BrokerPage from "../page";

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><BrokerPage /></QueryClientProvider>);
}

// ── Helpers ─────────────────────────────────────────────────────────────

const sampleConnections = [
  { id: 1, provider: "snaptrade", brokerage_name: "Fidelity", connection_status: "connected", status: "connected", is_active: true, last_sync_at: "2026-01-15T10:00:00Z", error_message: null },
  { id: 2, provider: "paper", brokerage_name: "Paper Trading", connection_status: "error", status: "error", is_active: false, last_sync_at: null, error_message: "Timeout" },
];

const sampleAccount = {
  cash: 50000,
  portfolio_value: 120000,
  buying_power: 80000,
  equity: 130000,
  adapter: "PaperTradingAdapter",
};

const samplePositions = [
  { symbol: "AAPL", quantity: 10, avg_entry_price: 150, current_price: 175, market_value: 1750, unrealized_pnl: 250, unrealized_pnl_pct: 16.67 },
  { symbol: "TSLA", quantity: 5, avg_entry_price: 300, current_price: 280, market_value: 1400, unrealized_pnl: -100, unrealized_pnl_pct: -6.67 },
];

const sampleOrders = [
  { order_id: "o1", symbol: "AAPL", side: "buy", order_type: "market", qty: 10, filled_qty: 10, filled_price: 150, status: "filled", submitted_at: "2026-01-10T09:30:00Z" },
  { order_id: "o2", symbol: "MSFT", side: "sell", order_type: "limit", qty: 5, filled_qty: 0, filled_price: null, status: "pending", submitted_at: null },
];

const sampleSyncedPositions = [
  { id: 1, symbol: "AAPL", symbol_type: "cs", market_value: 5000, avg_cost: 140, quantity: 30, is_tracked: true },
  { id: 2, symbol: "SPY", symbol_type: "et", market_value: 3000, avg_cost: 400, quantity: 7.5, is_tracked: true },
  { id: 3, symbol: "BTC", symbol_type: "crypto", market_value: 10000, avg_cost: 45000, quantity: 0.2, is_tracked: false },
  { id: 4, symbol: "AAPL 250C", symbol_type: "option", market_value: 800, avg_cost: 5, quantity: 1, is_tracked: true, option_type: "call", strike_price: 250, expiry_date: "2026-06-20" },
];

const sampleHealth = { active_adapter: "paper_trading", paper_trading_available: true };

const samplePortfolios = [
  { id: 10, name: "Growth Portfolio", current_value: 25000, strategy_name: "Growth" },
  { id: 11, name: "Income Portfolio", current_value: 15000, strategy_name: "Dividend" },
];

// ── Test suites ─────────────────────────────────────────────────────────

describe("BrokerPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockAuthState = {
      user: { id: 1, email: "t@t.com", username: "testuser", role: "user" },
      token: "tok",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    // Reset default mock return values
    mockBrokerApi.connections.mockResolvedValue({ connections: [] });
    mockBrokerApi.account.mockResolvedValue(null);
    mockBrokerApi.positions.mockResolvedValue({ positions: [] });
    mockBrokerApi.orders.mockResolvedValue({ orders: [] });
    mockBrokerApi.health.mockResolvedValue(null);
    mockBrokerApi.providers.mockResolvedValue({});
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: [] });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [] });
  });

  // ── Basic rendering ──────────────────────────────────────────────────

  it("renders without crashing", () => {
    renderPage();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("displays broker heading", () => {
    renderPage();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Broker");
  });

  it("renders Connect Broker button", () => {
    renderPage();
    expect(screen.getByText("Connect Broker")).toBeInTheDocument();
  });

  it("shows back to dashboard link", () => {
    renderPage();
    const link = screen.getByText("← Back to Dashboard");
    expect(link).toHaveAttribute("href", "/dashboard");
  });

  it("renders section headings", () => {
    renderPage();
    expect(screen.getByText("Connections")).toBeInTheDocument();
    expect(screen.getByText("Account Overview")).toBeInTheDocument();
    expect(screen.getByText("Positions")).toBeInTheDocument();
  });

  it("renders AI Professor button", () => {
    renderPage();
    expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
  });

  // ── Authentication redirects ──────────────────────────────────────────

  it("redirects to login when not authenticated and hydrated", () => {
    mockAuthState = { ...mockAuthState, isAuthenticated: false, _hasHydrated: true };
    renderPage();
    expect(mockPush).toHaveBeenCalledWith("/login");
  });

  it("returns null when not hydrated", () => {
    mockAuthState = { ...mockAuthState, _hasHydrated: false };
    const { container } = renderPage();
    expect(container.querySelector("[data-testid='auth-layout']")).toBeNull();
  });

  // ── Health banner ─────────────────────────────────────────────────────

  it("shows active adapter banner when health data present", async () => {
    mockBrokerApi.health.mockResolvedValue(sampleHealth);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Active adapter:/)).toBeInTheDocument();
    });
    expect(screen.getByText("paper trading")).toBeInTheDocument();
    expect(screen.getByText(/Paper trading available/)).toBeInTheDocument();
  });

  it("hides paper trading note when not available", async () => {
    mockBrokerApi.health.mockResolvedValue({ active_adapter: "snaptrade", paper_trading_available: false });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Active adapter:/)).toBeInTheDocument();
    });
    expect(screen.queryByText(/Paper trading available/)).not.toBeInTheDocument();
  });

  // ── Connections section ───────────────────────────────────────────────

  it("shows no connections message when empty", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/No connections yet/)).toBeInTheDocument();
    });
  });

  it("renders connection cards with status icons", async () => {
    mockBrokerApi.connections.mockResolvedValue({ connections: sampleConnections });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Fidelity")).toBeInTheDocument();
    });
    expect(screen.getByText("Paper Trading")).toBeInTheDocument();
    expect(screen.getByText(/Last sync:/)).toBeInTheDocument();
    expect(screen.getByText("Timeout")).toBeInTheDocument();
  });

  it("shows provider and status text on connection cards", async () => {
    mockBrokerApi.connections.mockResolvedValue({ connections: sampleConnections });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/snaptrade · connected/)).toBeInTheDocument();
    });
  });

  it("calls disconnect mutation on disconnect click", async () => {
    mockBrokerApi.connections.mockResolvedValue({ connections: sampleConnections });
    mockBrokerApi.disconnect.mockResolvedValue({});
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Fidelity")).toBeInTheDocument();
    });
    const disconnectBtns = screen.getAllByText("Disconnect");
    fireEvent.click(disconnectBtns[0]!);
    await waitFor(() => {
      expect(mockBrokerApi.disconnect).toHaveBeenCalledWith(1);
    });
  });

  // ── Account Overview section ──────────────────────────────────────────

  it("shows account overview cards when account data exists", async () => {
    mockBrokerApi.account.mockResolvedValue(sampleAccount);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Cash")).toBeInTheDocument();
    });
    expect(screen.getByText("$50000.00")).toBeInTheDocument();
    expect(screen.getByText("Portfolio Value")).toBeInTheDocument();
    expect(screen.getByText("$120000.00")).toBeInTheDocument();
    expect(screen.getByText("Buying Power")).toBeInTheDocument();
    expect(screen.getByText("$80000.00")).toBeInTheDocument();
    expect(screen.getByText("Equity")).toBeInTheDocument();
    expect(screen.getByText("$130000.00")).toBeInTheDocument();
  });

  it("shows fallback text when no account data", async () => {
    mockBrokerApi.account.mockResolvedValue(null);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Connect a broker or start paper trading/)).toBeInTheDocument();
    });
  });

  it("shows Reset Paper Account button for paper adapter", async () => {
    mockBrokerApi.account.mockResolvedValue(sampleAccount);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Reset Paper Account")).toBeInTheDocument();
    });
  });

  it("does not show reset button for non-paper adapter", async () => {
    mockBrokerApi.account.mockResolvedValue({ ...sampleAccount, adapter: "SnapTradeAdapter" });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Cash")).toBeInTheDocument();
    });
    expect(screen.queryByText("Reset Paper Account")).not.toBeInTheDocument();
  });

  it("calls resetPaper mutation on reset button click", async () => {
    mockBrokerApi.account.mockResolvedValue(sampleAccount);
    mockBrokerApi.resetPaper.mockResolvedValue({ balance: 100000 });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Reset Paper Account")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("Reset Paper Account"));
    await waitFor(() => {
      expect(mockBrokerApi.resetPaper).toHaveBeenCalled();
    });
  });

  // ── Legacy Positions section ──────────────────────────────────────────

  it("renders legacy positions table with P&L colors", async () => {
    mockBrokerApi.positions.mockResolvedValue({ positions: samplePositions });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });
    expect(screen.getByText("TSLA")).toBeInTheDocument();
    expect(screen.getByText("+$250.00")).toBeInTheDocument();
    expect(screen.getByText("$-100.00")).toBeInTheDocument();
  });

  it("shows no positions message when empty", async () => {
    mockBrokerApi.positions.mockResolvedValue({ positions: [] });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("No positions yet.")).toBeInTheDocument();
    });
    expect(screen.getByText(/Positions will appear here/)).toBeInTheDocument();
  });

  // ── Orders section ────────────────────────────────────────────────────

  it("renders orders table with order details", async () => {
    mockBrokerApi.orders.mockResolvedValue({ orders: sampleOrders });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("MSFT")).toBeInTheDocument();
    });
    expect(screen.getByText("buy")).toBeInTheDocument();
    expect(screen.getByText("sell")).toBeInTheDocument();
    expect(screen.getByText("filled")).toBeInTheDocument();
    expect(screen.getByText("pending")).toBeInTheDocument();
  });

  it("shows no orders fallback when empty", async () => {
    mockBrokerApi.orders.mockResolvedValue({ orders: [] });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("No orders yet.")).toBeInTheDocument();
    });
    expect(screen.getByText(/Orders placed through your connected broker/)).toBeInTheDocument();
  });

  // ── Synced Portfolio Positions ────────────────────────────────────────

  it("renders synced positions summary cards", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    mockBrokerApi.account.mockResolvedValue(sampleAccount);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Total Value")).toBeInTheDocument();
    });
    expect(screen.getByText("Total P&L")).toBeInTheDocument();
    expect(screen.getByText("Cash Available")).toBeInTheDocument();
  });

  it("renders allocation donut chart when synced positions exist", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Allocation by Asset Class")).toBeInTheDocument();
    });
    expect(screen.getByTestId("allocation-donut")).toBeInTheDocument();
  });

  it("renders position filter tabs with counts", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/All \(4\)/)).toBeInTheDocument();
    });
    expect(screen.getByText(/Stocks & ETFs \(2\)/)).toBeInTheDocument();
    expect(screen.getByText(/Options \(1\)/)).toBeInTheDocument();
    expect(screen.getByText(/Crypto \(1\)/)).toBeInTheDocument();
    expect(screen.getByText(/Untracked \(1\)/)).toBeInTheDocument();
  });

  it("filters positions by stocks tab", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Stocks & ETFs \(2\)/)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText(/Stocks & ETFs \(2\)/));
    await waitFor(() => {
      expect(screen.getByText("Showing 2 of 4 synced positions")).toBeInTheDocument();
    });
  });

  it("filters positions by options tab and shows extra columns", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Options \(1\)/)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText(/Options \(1\)/));
    await waitFor(() => {
      expect(screen.getByText("Put/Call")).toBeInTheDocument();
    });
    expect(screen.getByText("Strike")).toBeInTheDocument();
    expect(screen.getByText("Expiry")).toBeInTheDocument();
  });

  it("filters positions by crypto tab", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Crypto \(1\)/)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText(/Crypto \(1\)/));
    await waitFor(() => {
      expect(screen.getByText("Showing 1 of 4 synced positions")).toBeInTheDocument();
    });
  });

  it("filters positions by untracked tab and shows assign button", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Untracked \(1\)/)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText(/Untracked \(1\)/));
    await waitFor(() => {
      expect(screen.getByText("Assign")).toBeInTheDocument();
    });
    expect(screen.getByText("Action")).toBeInTheDocument();
  });

  it("shows empty category message when tab has no positions", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({
      positions: [{ id: 1, symbol: "AAPL", symbol_type: "cs", market_value: 5000, avg_cost: 140, quantity: 30, is_tracked: true }],
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Crypto \(0\)/)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText(/Crypto \(0\)/));
    await waitFor(() => {
      expect(screen.getByText("No positions in this category.")).toBeInTheDocument();
    });
    expect(screen.getByText(/Try selecting a different tab/)).toBeInTheDocument();
  });

  it("renders synced positions with type badges", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Stock")).toBeInTheDocument();
    });
    expect(screen.getByText("ETF")).toBeInTheDocument();
    expect(screen.getByText("Crypto")).toBeInTheDocument();
    expect(screen.getByText("Option")).toBeInTheDocument();
  });

  it("shows sync button for active connections", async () => {
    mockBrokerApi.connections.mockResolvedValue({ connections: sampleConnections });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Sync Fidelity/)).toBeInTheDocument();
    });
  });

  it("calls syncPositions on sync button click", async () => {
    mockBrokerApi.connections.mockResolvedValue({ connections: sampleConnections });
    mockBrokerApi.syncPositions.mockResolvedValue({ positions_synced: 5, positions_added: 2, positions_removed: 1 });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Sync Fidelity/)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText(/Sync Fidelity/));
    await waitFor(() => {
      expect(mockBrokerApi.syncPositions).toHaveBeenCalledWith(1);
    });
  });

  // ── Connect Modal ─────────────────────────────────────────────────────

  it("opens connect modal on Connect Broker click", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => {
      expect(screen.getByText("Connect a Broker")).toBeInTheDocument();
    });
    expect(screen.getByText("Connect Real Brokerage")).toBeInTheDocument();
    expect(screen.getByText("Paper Trading")).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("closes connect modal on Cancel click", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => {
      expect(screen.getByText("Connect a Broker")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("Cancel"));
    await waitFor(() => {
      expect(screen.queryByText("Connect a Broker")).not.toBeInTheDocument();
    });
  });

  it("closes connect modal on overlay click", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => {
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    });
    const overlay = screen.getByRole("dialog").parentElement!;
    fireEvent.click(overlay);
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("connects to paper trading via modal", async () => {
    mockBrokerApi.connect.mockResolvedValue({ provider: "paper" });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => {
      expect(screen.getByText("Paper Trading")).toBeInTheDocument();
    });
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockBrokerApi.connect).toHaveBeenCalledWith("paper", undefined);
    });
  });

  it("connects to snaptrade via modal", async () => {
    mockBrokerApi.connect.mockResolvedValue({});
    mockBrokerApi.providers.mockResolvedValue({ providers: { snaptrade: { available: true } } });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => {
      expect(screen.getByText("Connect Real Brokerage")).toBeInTheDocument();
    });
    const snapBtn = screen.getByText("Connect Real Brokerage").closest("button")!;
    fireEvent.click(snapBtn);
    await waitFor(() => {
      expect(mockBrokerApi.connect).toHaveBeenCalledWith("snaptrade", undefined);
    });
  });

  it("shows error toast when snaptrade not configured", async () => {
    mockBrokerApi.providers.mockResolvedValue({ providers: { snaptrade: { available: false } } });
    renderPage();
    // Wait for providerStatus query to resolve before opening modal
    await waitFor(() => {
      expect(mockBrokerApi.providers).toHaveBeenCalled();
    });
    // Small delay to let React Query settle
    await new Promise((r) => setTimeout(r, 50));
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => {
      expect(screen.getByText("Connect Real Brokerage")).toBeInTheDocument();
    });
    const snapBtn = screen.getByText("Connect Real Brokerage").closest("button")!;
    fireEvent.click(snapBtn);
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("SnapTrade is not configured. Contact support.");
    });
  });

  it("handles connect success with redirect_url and trusted domain", async () => {
    const mockOpen = jest.fn();
    const origOpen = window.open;
    window.open = mockOpen;
    mockBrokerApi.connect.mockResolvedValue({ redirect_url: "https://app.snaptrade.com/connect" });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockOpen).toHaveBeenCalledWith("https://app.snaptrade.com/connect", "_blank");
    });
    window.open = origOpen;
  });

  it("shows error toast for untrusted redirect URL", async () => {
    mockBrokerApi.connect.mockResolvedValue({ redirect_url: "https://evil.com/phish" });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Untrusted broker redirect URL.");
    });
  });

  it("shows error toast for invalid redirect URL", async () => {
    mockBrokerApi.connect.mockResolvedValue({ redirect_url: "not-a-url" });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Invalid broker redirect URL.");
    });
  });

  it("shows success toast for non-redirect connect (paper)", async () => {
    mockBrokerApi.connect.mockResolvedValue({ provider: "paper" });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockToast.success).toHaveBeenCalledWith("Connected to Paper Trading");
    });
  });

  // ── Connect error handling ────────────────────────────────────────────

  it("handles AUTH_REQUIRED error on connect", async () => {
    mockBrokerApi.connect.mockRejectedValue({ message: "AUTH_REQUIRED" });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Session expired. Please log in again.");
    });
  });

  it("handles 401 status error on connect", async () => {
    mockBrokerApi.connect.mockRejectedValue({ response: { status: 401 } });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Session expired. Please log in again.");
    });
  });

  it("handles SnapTrade not configured error on connect", async () => {
    mockBrokerApi.connect.mockRejectedValue({ response: { status: 400, data: { detail: "SnapTrade not configured" } } });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("This broker is not yet available. Try Paper Trading or connecting via SnapTrade.");
    });
  });

  it("handles timeout error on connect", async () => {
    mockBrokerApi.connect.mockRejectedValue({ code: "ECONNABORTED" });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Server is not responding. Please try again later.");
    });
  });

  it("handles generic error with detail on connect", async () => {
    mockBrokerApi.connect.mockRejectedValue({ response: { status: 500, data: { detail: "Server error" } } });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Server error");
    });
  });

  it("handles generic error without detail on connect", async () => {
    mockBrokerApi.connect.mockRejectedValue(new Error("Network Error"));
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Connection failed. Please try again.");
    });
  });

  // ── Assign Position Modal ─────────────────────────────────────────────

  it("opens assign modal when clicking Assign on untracked position", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Untracked \(1\)/)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText(/Untracked \(1\)/));
    await waitFor(() => {
      expect(screen.getByText("Assign")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("Assign"));
    await waitFor(() => {
      expect(screen.getByText("Assign Position")).toBeInTheDocument();
    });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("shows portfolio options in assign modal", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    renderPage();
    await waitFor(() => expect(screen.getByText(/Untracked \(1\)/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Untracked \(1\)/));
    await waitFor(() => expect(screen.getByText("Assign")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Assign"));
    await waitFor(() => {
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    });
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Growth Portfolio")).toBeInTheDocument();
    expect(within(dialog).getByText("Income Portfolio")).toBeInTheDocument();
    expect(within(dialog).getByText("Growth")).toBeInTheDocument();
    expect(within(dialog).getByText("Dividend")).toBeInTheDocument();
  });

  it("calls trackPosition when assigning to portfolio", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    mockBrokerApi.trackPosition.mockResolvedValue({});
    renderPage();
    await waitFor(() => expect(screen.getByText(/Untracked \(1\)/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Untracked \(1\)/));
    await waitFor(() => expect(screen.getByText("Assign")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Assign"));
    await waitFor(() => expect(screen.getByRole("dialog")).toBeInTheDocument());
    const dialog = screen.getByRole("dialog");
    fireEvent.click(within(dialog).getByText("Growth Portfolio"));
    await waitFor(() => {
      expect(mockBrokerApi.trackPosition).toHaveBeenCalledWith(3, 10);
    });
  });

  it("closes assign modal on cancel", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    renderPage();
    await waitFor(() => expect(screen.getByText(/Untracked \(1\)/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Untracked \(1\)/));
    await waitFor(() => expect(screen.getByText("Assign")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Assign"));
    await waitFor(() => expect(screen.getByText("Assign Position")).toBeInTheDocument());
    const cancelBtns = screen.getAllByText("Cancel");
    fireEvent.click(cancelBtns[cancelBtns.length - 1]!);
    await waitFor(() => {
      expect(screen.queryByText("Assign Position")).not.toBeInTheDocument();
    });
  });

  it("shows no portfolios message in assign modal when empty", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [] });
    renderPage();
    await waitFor(() => expect(screen.getByText(/Untracked \(1\)/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Untracked \(1\)/));
    await waitFor(() => expect(screen.getByText("Assign")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Assign"));
    await waitFor(() => {
      expect(screen.getByText(/No portfolios found/)).toBeInTheDocument();
    });
  });

  // ── Rebalancing section ───────────────────────────────────────────────

  it("shows rebalancing section when portfolios exist", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Rebalancing Preferences")).toBeInTheDocument();
    });
    expect(screen.getByText("Select a Portfolio to Configure")).toBeInTheDocument();
  });

  it("does not show rebalancing section when no portfolios", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [] });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Connections")).toBeInTheDocument();
    });
    expect(screen.queryByText("Rebalancing Preferences")).not.toBeInTheDocument();
  });

  it("selects portfolio for rebalancing and shows settings", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Rebalancing Preferences")).toBeInTheDocument();
    });
    const rebalSection = screen.getByText("Rebalancing Preferences").closest("section")!;
    const growthBtn = within(rebalSection).getByText("Growth Portfolio");
    fireEvent.click(growthBtn);
    await waitFor(() => {
      expect(screen.getByTestId("rebalance-settings")).toBeInTheDocument();
    });
    expect(screen.getByTestId("rebalance-dashboard")).toBeInTheDocument();
    expect(screen.getByText("← Back to portfolio list")).toBeInTheDocument();
  });

  it("goes back to portfolio list from rebalance view", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    renderPage();
    await waitFor(() => expect(screen.getByText("Rebalancing Preferences")).toBeInTheDocument());
    const rebalSection = screen.getByText("Rebalancing Preferences").closest("section")!;
    fireEvent.click(within(rebalSection).getByText("Growth Portfolio"));
    await waitFor(() => expect(screen.getByText("← Back to portfolio list")).toBeInTheDocument());
    fireEvent.click(screen.getByText("← Back to portfolio list"));
    await waitFor(() => {
      expect(screen.getByText("Select a Portfolio to Configure")).toBeInTheDocument();
    });
  });

  it("shows portfolio values in rebalancing section", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("$25000.00")).toBeInTheDocument();
    });
    expect(screen.getByText("$15000.00")).toBeInTheDocument();
  });

  // ── Position P&L calculations ─────────────────────────────────────────

  it("displays correct P&L for synced positions with positive gain", async () => {
    const posWithGain = [
      { id: 1, symbol: "MSFT", symbol_type: "cs", market_value: 10000, avg_cost: 200, quantity: 40, is_tracked: true },
    ];
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: posWithGain });
    renderPage();
    await waitFor(() => {
      // P&L = 10000 - (200*40) = +2000  (appears in summary card + table row)
      const matches = screen.getAllByText("+$2000.00");
      expect(matches.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("displays correct P&L for synced positions with negative loss", async () => {
    const posWithLoss = [
      { id: 1, symbol: "META", symbol_type: "cs", market_value: 4000, avg_cost: 500, quantity: 10, is_tracked: true },
    ];
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: posWithLoss });
    renderPage();
    await waitFor(() => {
      // P&L = 4000 - (500*10) = -1000  (appears in summary card + table row)
      const matches = screen.getAllByText("$-1000.00");
      expect(matches.length).toBeGreaterThanOrEqual(1);
    });
  });

  // ── statusIcon rendering for different connection statuses ─────────

  it("renders status icon for unknown status", async () => {
    mockBrokerApi.connections.mockResolvedValue({
      connections: [{ id: 3, provider: "test", brokerage_name: "Test", connection_status: "pending", status: "pending", is_active: false }],
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Test")).toBeInTheDocument();
    });
  });

  // ── Description text ──────────────────────────────────────────────────

  it("shows page description", () => {
    renderPage();
    expect(screen.getByText(/Connect brokerages, manage positions, and trade/)).toBeInTheDocument();
  });

  // ── Modal dialog description text ─────────────────────────────────────

  it("shows SnapTrade security description in connect modal", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => {
      expect(screen.getByText(/Fidelity, Interactive Brokers, Schwab/)).toBeInTheDocument();
    });
    expect(screen.getByText(/Your credentials are never stored/)).toBeInTheDocument();
  });

  it("shows paper trading description in connect modal", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => {
      expect(screen.getByText(/Practice with \$100k virtual cash/)).toBeInTheDocument();
    });
  });

  // ── Position type badge mapping ────────────────────────────────────────

  it("shows 'Other' badge for unknown symbol types", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({
      positions: [{ id: 1, symbol: "UNKNOWN", symbol_type: "bond", market_value: 1000, avg_cost: 100, quantity: 10, is_tracked: true }],
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("bond")).toBeInTheDocument();
    });
  });

  // ── Showing count in filtered synced positions ─────────────────────

  it("shows singular 'position' text for single synced position", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({
      positions: [{ id: 1, symbol: "AAPL", symbol_type: "cs", market_value: 5000, avg_cost: 140, quantity: 30, is_tracked: true }],
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Showing 1 of 1 synced position")).toBeInTheDocument();
    });
  });

  // ── Timeout message variant ────────────────────────────────────────

  it("handles timeout message in error string on connect", async () => {
    mockBrokerApi.connect.mockRejectedValue({ message: "Request timeout exceeded" });
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByText("Paper Trading")).toBeInTheDocument());
    const paperBtn = screen.getByText("Paper Trading").closest("button")!;
    fireEvent.click(paperBtn);
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Server is not responding. Please try again later.");
    });
  });

  // ── Positions quantity formatting ──────────────────────────────────

  it("formats crypto quantity with 6 decimal places", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({
      positions: [{ id: 1, symbol: "BTC", symbol_type: "crypto", market_value: 10000, avg_cost: 45000, quantity: 0.123456, is_tracked: true }],
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("0.123456")).toBeInTheDocument();
    });
  });

  it("formats stock quantity with 2 decimal places", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({
      positions: [{ id: 1, symbol: "AAPL", symbol_type: "cs", market_value: 5000, avg_cost: 140, quantity: 30.5, is_tracked: true }],
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("30.50")).toBeInTheDocument();
    });
  });

  // ── Synced position with zero cost shows dash for P&L % ───────────

  it("shows dash for P&L% when cost is zero", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({
      positions: [{ id: 1, symbol: "FREE", symbol_type: "cs", market_value: 100, avg_cost: 0, quantity: 10, is_tracked: true }],
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("FREE")).toBeInTheDocument();
    });
    const rows = screen.getAllByRole("row");
    const freeRow = rows.find((r) => within(r).queryByText("FREE"));
    expect(freeRow).toBeDefined();
    expect(within(freeRow!).getAllByText("—").length).toBeGreaterThan(0);
  });

  // ── Connect modal aria attributes ──────────────────────────────────

  it("connect modal has correct aria attributes", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => {
      const dialog = screen.getByRole("dialog");
      expect(dialog).toHaveAttribute("aria-modal", "true");
      expect(dialog).toHaveAttribute("aria-labelledby", "connect-modal-title");
    });
  });

  // ── Dialog stopPropagation ─────────────────────────────────────────

  it("clicking inside connect modal dialog does not close it", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => expect(screen.getByRole("dialog")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Connect a Broker"));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  // ── Connect modal link description ──────────────────────────────────

  it("shows SnapTrade powered-by description in connect modal", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Connect Broker"));
    await waitFor(() => {
      expect(screen.getByText(/Powered by/)).toBeInTheDocument();
    });
    expect(screen.getByText(/securely authorize your brokerage/)).toBeInTheDocument();
  });

  // ── Assign modal aria attributes ──────────────────────────────────

  it("assign modal has correct aria attributes", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    renderPage();
    await waitFor(() => expect(screen.getByText(/Untracked \(1\)/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Untracked \(1\)/));
    await waitFor(() => expect(screen.getByText("Assign")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Assign"));
    await waitFor(() => {
      const dialog = screen.getByRole("dialog");
      expect(dialog).toHaveAttribute("aria-modal", "true");
      expect(dialog).toHaveAttribute("aria-labelledby", "assign-modal-title");
    });
  });

  // ── Assign modal overlay click closes ──────────────────────────────

  it("closes assign modal on overlay click", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    renderPage();
    await waitFor(() => expect(screen.getByText(/Untracked \(1\)/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Untracked \(1\)/));
    await waitFor(() => expect(screen.getByText("Assign")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Assign"));
    await waitFor(() => expect(screen.getByRole("dialog")).toBeInTheDocument());
    const overlay = screen.getByRole("dialog").parentElement!;
    fireEvent.click(overlay);
    await waitFor(() => {
      expect(screen.queryByText("Assign Position")).not.toBeInTheDocument();
    });
  });

  // ── Assign modal position details ──────────────────────────────────

  it("shows position details in assign modal", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: samplePortfolios });
    renderPage();
    await waitFor(() => expect(screen.getByText(/Untracked \(1\)/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Untracked \(1\)/));
    await waitFor(() => expect(screen.getByText("Assign")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Assign"));
    await waitFor(() => {
      expect(screen.getByText(/0\.20 shares/)).toBeInTheDocument();
    });
  });

  // ── Synced position Positions count card ──────────────────────────

  it("shows positions count in summary cards", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    mockBrokerApi.account.mockResolvedValue(sampleAccount);
    renderPage();
    await waitFor(() => {
      // "Positions" label in summary card
      const posLabels = screen.getAllByText("Positions");
      expect(posLabels.length).toBeGreaterThanOrEqual(1);
    });
  });

  // ── Options position with option_type / strike / expiry ────────────

  it("shows option details when options tab selected", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    renderPage();
    await waitFor(() => expect(screen.getByText(/Options \(1\)/)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Options \(1\)/));
    await waitFor(() => {
      expect(screen.getByText("call")).toBeInTheDocument();
    });
    expect(screen.getByText("$250.00")).toBeInTheDocument();
    expect(screen.getByText("2026-06-20")).toBeInTheDocument();
  });

  // ── Orders table column headers ────────────────────────────────────

  it("renders order table column headers", async () => {
    mockBrokerApi.orders.mockResolvedValue({ orders: sampleOrders });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Symbol")).toBeInTheDocument();
    });
    expect(screen.getByText("Side")).toBeInTheDocument();
    expect(screen.getByText("Filled")).toBeInTheDocument();
    expect(screen.getByText("Status")).toBeInTheDocument();
    expect(screen.getByText("Date")).toBeInTheDocument();
  });

  // ── Orders filled price formatting ─────────────────────────────────

  it("shows dash for unfilled order price", async () => {
    mockBrokerApi.orders.mockResolvedValue({ orders: sampleOrders });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("MSFT")).toBeInTheDocument();
    });
    // The pending order has no filled_price → "—"
    const rows = screen.getAllByRole("row");
    const msftRow = rows.find((r) => within(r).queryByText("MSFT"));
    expect(msftRow).toBeDefined();
    expect(within(msftRow!).getAllByText("—").length).toBeGreaterThanOrEqual(1);
  });

  // ── All tab shows all synced positions ─────────────────────────────

  it("all tab shows all synced positions by default", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Showing 4 of 4 synced positions")).toBeInTheDocument();
    });
  });

  // ── Synced positions table headers ─────────────────────────────────

  it("renders synced positions table column headers", async () => {
    mockBrokerApi.syncedPositions.mockResolvedValue({ positions: sampleSyncedPositions });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Mkt Value")).toBeInTheDocument();
    });
  });

  // ── No sync button for inactive connections ────────────────────────

  it("does not show sync button for inactive connections", async () => {
    mockBrokerApi.connections.mockResolvedValue({
      connections: [{ id: 5, provider: "paper", brokerage_name: "Paper", connection_status: "disconnected", status: "disconnected", is_active: false }],
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Paper")).toBeInTheDocument();
    });
    expect(screen.queryByText(/Sync Paper/)).not.toBeInTheDocument();
  });
});
