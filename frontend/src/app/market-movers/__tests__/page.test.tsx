/**
 * Tests for the Market Movers page.
 *
 * Covers: rendering, tab switching, sorting, empty states, error state,
 * row click navigation, and sectors tab.
 */
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mock Phosphor icons ──────────────────────────────────────────────────
jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return (props: Record<string, unknown>) => (
          <span data-testid="icon" data-name={String(prop)} {...props} />
        );
      },
    },
  );
});

// ── Mock next/navigation ─────────────────────────────────────────────────
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/market-movers",
  useSearchParams: () => new URLSearchParams(),
}));

// ── Mock next/link ───────────────────────────────────────────────────────
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: Record<string, unknown>) => (
    <a href={href as string} {...rest}>
      {children as React.ReactNode}
    </a>
  );
});

// ── Mock i18n ────────────────────────────────────────────────────────────
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "nav.market_movers": "Market Movers",
      };
      return map[key] || key;
    },
  }),
}));

// ── Mock lib/utils ───────────────────────────────────────────────────────
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
  safeNum: (v: unknown): number => {
    const n = Number(v);
    return Number.isFinite(n) ? n : 0;
  },
}));

// ── Mock layout components ───────────────────────────────────────────────
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="auth-layout">{children}</div>
  ),
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="auth-guard">{children}</div>
  ),
}));

// ── Mock API ─────────────────────────────────────────────────────────────
const mockMoversAll = jest.fn();
const mockMoversSectors = jest.fn();

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: (state: Record<string, unknown>) => unknown) => {
    const state = {
      user: {
        id: 1,
        email: "test@test.com",
        name: "Test User",
        username: "testuser",
        role: "user",
        is_admin: false,
      },
      token: "test-token",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
  marketMoversApi: {
    all: (...args: unknown[]) => mockMoversAll(...args),
    sectors: (...args: unknown[]) => mockMoversSectors(...args),
  },
}));

// ── Helpers ──────────────────────────────────────────────────────────────

import MarketMoversPage from "../page";

const MOCK_MOVERS = {
  gainers: [
    { symbol: "AAPL", name: "Apple Inc.", price: 190.5, change: 5.25, changesPercentage: 2.83 },
    { symbol: "MSFT", name: "Microsoft Corp.", price: 420.0, change: 8.0, changesPercentage: 1.94 },
    { symbol: "NVDA", name: "NVIDIA Corp.", price: 880.0, change: 30.0, changesPercentage: 3.53 },
  ],
  losers: [
    { symbol: "META", name: "Meta Platforms", price: 500.0, change: -12.0, changesPercentage: -2.34 },
  ],
  actives: [
    { symbol: "TSLA", name: "Tesla Inc.", price: 200.0, change: 1.0, changesPercentage: 0.5 },
  ],
};

const MOCK_SECTORS = {
  sectors: [
    { sector: "Technology", changesPercentage: 1.5 },
    { sector: "Energy", changesPercentage: -0.8 },
    { sector: "Healthcare", changesPercentage: 0.3 },
  ],
  count: 3,
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MarketMoversPage />
    </QueryClientProvider>,
  );
}

// ── Tests ────────────────────────────────────────────────────────────────

describe("MarketMoversPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockMoversAll.mockResolvedValue(MOCK_MOVERS);
    mockMoversSectors.mockResolvedValue(MOCK_SECTORS);
  });

  // ── Rendering ───────────────────────────────────────────────────────

  it("renders within AuthGuard and AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders page title", () => {
    renderPage();
    expect(screen.getByText("Market Movers")).toBeInTheDocument();
  });

  it("renders subtitle", () => {
    renderPage();
    expect(
      screen.getByText("Daily top movers and sector performance"),
    ).toBeInTheDocument();
  });

  it("renders refresh button", () => {
    renderPage();
    expect(screen.getByText("Refresh")).toBeInTheDocument();
  });

  it("renders all four tabs", () => {
    renderPage();
    expect(screen.getByText("Gainers")).toBeInTheDocument();
    expect(screen.getByText("Losers")).toBeInTheDocument();
    expect(screen.getByText("Most Active")).toBeInTheDocument();
    expect(screen.getByText("Sectors")).toBeInTheDocument();
  });

  // ── Gainers tab (default) ───────────────────────────────────────────

  it("shows gainers data by default", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });
    expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
    expect(screen.getByText("MSFT")).toBeInTheDocument();
    expect(screen.getByText("NVDA")).toBeInTheDocument();
  });

  it("displays prices formatted with $ and two decimals", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("$190.50")).toBeInTheDocument();
    });
    expect(screen.getByText("$420.00")).toBeInTheDocument();
  });

  it("displays change percentages with sign and % symbol", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("+2.83%")).toBeInTheDocument();
    });
  });

  it("shows row numbers starting at 1", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("1")).toBeInTheDocument();
    });
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  // ── Tab switching ───────────────────────────────────────────────────

  it("switches to Losers tab and shows loser data", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Losers"));

    await waitFor(() => {
      expect(screen.getByText("META")).toBeInTheDocument();
    });
    expect(screen.getByText("Meta Platforms")).toBeInTheDocument();
  });

  it("switches to Most Active tab", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Most Active"));

    await waitFor(() => {
      expect(screen.getByText("TSLA")).toBeInTheDocument();
    });
  });

  it("marks the active tab with aria-selected=true", () => {
    renderPage();
    const gainersTab = screen.getByRole("tab", { name: /Gainers/i });
    expect(gainersTab).toHaveAttribute("aria-selected", "true");

    fireEvent.click(screen.getByText("Losers"));
    const losersTab = screen.getByRole("tab", { name: /Losers/i });
    expect(losersTab).toHaveAttribute("aria-selected", "true");
    expect(gainersTab).toHaveAttribute("aria-selected", "false");
  });

  // ── Sectors tab ─────────────────────────────────────────────────────

  it("shows sectors when Sectors tab is clicked", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Sectors"));

    await waitFor(() => {
      expect(screen.getByText("Technology")).toBeInTheDocument();
    });
    expect(screen.getByText("Energy")).toBeInTheDocument();
    expect(screen.getByText("Healthcare")).toBeInTheDocument();
  });

  it("shows sector percentage values", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Sectors"));

    await waitFor(() => {
      expect(screen.getByText("+1.50%")).toBeInTheDocument();
    });
    expect(screen.getByText("-0.80%")).toBeInTheDocument();
  });

  it("fetches sectors data only when sectors tab is active", () => {
    renderPage();
    // On initial render, only movers are fetched
    expect(mockMoversAll).toHaveBeenCalled();
    expect(mockMoversSectors).not.toHaveBeenCalled();

    // Switching to Sectors triggers the sectors fetch
    fireEvent.click(screen.getByText("Sectors"));
    // The query is now enabled — React Query will call the function
  });

  // ── Sorting ─────────────────────────────────────────────────────────

  it("renders sort column headers", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Symbol")).toBeInTheDocument();
    });
    expect(screen.getByText("Company")).toBeInTheDocument();
    expect(screen.getByText("Price")).toBeInTheDocument();
    expect(screen.getByText("Change")).toBeInTheDocument();
    expect(screen.getByText("Change %")).toBeInTheDocument();
  });

  it("toggles sort direction when clicking same column", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });

    // Default sort is by changesPercentage desc, so NVDA (3.53%) should be first
    const rows = screen.getAllByTestId(/^mover-row-/);
    expect(rows[0]).toHaveAttribute("data-testid", "mover-row-NVDA");

    // Click "Change %" again to toggle to asc
    fireEvent.click(screen.getByText("Change %"));

    const rowsAfter = screen.getAllByTestId(/^mover-row-/);
    expect(rowsAfter[0]).toHaveAttribute("data-testid", "mover-row-MSFT");
  });

  it("sorts alphabetically asc by default when clicking Symbol column", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Symbol"));

    const rows = screen.getAllByTestId(/^mover-row-/);
    expect(rows[0]).toHaveAttribute("data-testid", "mover-row-AAPL");
    expect(rows[1]).toHaveAttribute("data-testid", "mover-row-MSFT");
    expect(rows[2]).toHaveAttribute("data-testid", "mover-row-NVDA");
  });

  // ── Row click navigation ────────────────────────────────────────────

  it("navigates to analysis page when clicking a mover row", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("mover-row-AAPL")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("mover-row-AAPL"));
    expect(mockPush).toHaveBeenCalledWith("/analysis/?ticker=AAPL");
  });

  // ── Empty states ────────────────────────────────────────────────────

  it("shows empty state when movers list is empty", async () => {
    mockMoversAll.mockResolvedValue({
      gainers: [],
      losers: [],
      actives: [],
    });

    renderPage();
    await waitFor(() => {
      expect(screen.getByText("No market movers")).toBeInTheDocument();
    });
  });

  it("shows empty state when sectors list is empty", async () => {
    mockMoversSectors.mockResolvedValue({ sectors: [], count: 0 });
    renderPage();

    fireEvent.click(screen.getByText("Sectors"));
    await waitFor(() => {
      expect(
        screen.getByText("No sector data"),
      ).toBeInTheDocument();
    });
  });

  // ── Error state ─────────────────────────────────────────────────────

  it("shows error message and retry button on API failure", async () => {
    mockMoversAll.mockRejectedValue(new Error("API down"));

    renderPage();
    await waitFor(() => {
      expect(
        screen.getByText("Failed to load market data"),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Retry")).toBeInTheDocument();
  });

  // ── Data test IDs ───────────────────────────────────────────────────

  it("has movers-table data-testid", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("movers-table")).toBeInTheDocument();
    });
  });

  it("has sectors-table data-testid when on sectors tab", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Sectors"));

    await waitFor(() => {
      expect(screen.getByTestId("sectors-table")).toBeInTheDocument();
    });
  });

  it("has individual sector row data-testids", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Sectors"));

    await waitFor(() => {
      expect(
        screen.getByTestId("sector-row-Technology"),
      ).toBeInTheDocument();
    });
    expect(screen.getByTestId("sector-row-Energy")).toBeInTheDocument();
  });
});
