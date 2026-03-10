/**
 * Comprehensive tests for the Tax page.
 *
 * Covers: rendering, auth redirect, loading state, summary cards,
 * harvesting opportunities (empty + with data), wash sale calendar
 * (loading, empty, with events), tax rules reference, tax documents,
 * year/bracket selectors, excess carryforward, disclaimer, and
 * non-authenticated state.
 */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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

const mockRouterPush = jest.fn();

jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockRouterPush,
    replace: jest.fn(),
    back: jest.fn(),
    forward: jest.fn(),
    refresh: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/tax",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({}),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${Math.abs(v).toFixed(2)}`,
  formatPercent: (v: number) => `${v.toFixed(2)}%`,
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
  formatDate: (d: string) => d,
}));

jest.mock("sonner", () => ({
  toast: { success: jest.fn(), error: jest.fn() },
}));

jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));

jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

// ── API mock setup ─────────────────────────────────────────────────────

const mockPortfolioList = jest.fn();
const mockTaxOpportunities = jest.fn();
const mockTaxCalendar = jest.fn();
const mockTaxRules = jest.fn();

let mockAuthState: Record<string, any> = {
  user: { id: 1, email: "test@test.com", name: "Test", username: "testuser", role: "user", is_admin: false },
  token: "test-token",
  isAuthenticated: true,
  _hasHydrated: true,
};

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => {
    return selector ? selector(mockAuthState) : mockAuthState;
  }),
  portfolioApi: {
    list: (...args: any[]) => mockPortfolioList(...args),
  },
  taxApi: {
    opportunities: (...args: any[]) => mockTaxOpportunities(...args),
    calendar: (...args: any[]) => mockTaxCalendar(...args),
    rules: (...args: any[]) => mockTaxRules(...args),
  },
}));

import TaxPage from "../page";

// ── Helpers ────────────────────────────────────────────────────────────

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>
  );
}

function setupDefaultMocks() {
  mockPortfolioList.mockResolvedValue({ portfolios: [] });
  mockTaxOpportunities.mockResolvedValue({
    total_harvestable_loss: 0,
    estimated_tax_savings: 0,
    opportunities: [],
    annual_loss_limit: 3000,
    excess_carryforward: 0,
  });
  mockTaxCalendar.mockResolvedValue({ events: [], active_count: 0 });
  mockTaxRules.mockResolvedValue(null);
}

// ── Tests ──────────────────────────────────────────────────────────────

describe("TaxPage – authenticated", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockAuthState = {
      user: { id: 1, email: "test@test.com", name: "Test", username: "testuser", role: "user", is_admin: false },
      token: "test-token",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    setupDefaultMocks();
  });

  // ── Basic rendering ───────────────────────────────────────────────

  it("renders the page title", async () => {
    renderWithProviders(<TaxPage />);
    await waitFor(() => {
      expect(screen.getByText("tax.title")).toBeInTheDocument();
    });
  });

  it("renders the page subtitle", async () => {
    renderWithProviders(<TaxPage />);
    expect(screen.getByText(/Tax reporting, loss harvesting/)).toBeInTheDocument();
  });

  it("renders inside AuthenticatedLayout", () => {
    renderWithProviders(<TaxPage />);
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders AI professor button", async () => {
    renderWithProviders(<TaxPage />);
    await waitFor(() => {
      expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
    });
  });

  it("has a back to dashboard link", () => {
    renderWithProviders(<TaxPage />);
    const link = screen.getByLabelText("Back to dashboard");
    expect(link.closest("a")).toHaveAttribute("href", "/dashboard");
  });

  // ── Tax bracket selector ──────────────────────────────────────────

  it("renders tax bracket selector with options", () => {
    renderWithProviders(<TaxPage />);
    const selector = screen.getByLabelText("Tax bracket");
    expect(selector).toBeInTheDocument();
    expect(screen.getByText("0% Bracket")).toBeInTheDocument();
    expect(screen.getByText("15% Bracket")).toBeInTheDocument();
    expect(screen.getByText("20% Bracket")).toBeInTheDocument();
  });

  it("allows changing tax bracket", async () => {
    const user = userEvent.setup();
    renderWithProviders(<TaxPage />);

    const selector = screen.getByLabelText("Tax bracket");
    await user.selectOptions(selector, "20");
    expect(selector).toHaveValue("20");
  });

  // ── Tax year selector ─────────────────────────────────────────────

  it("renders tax year selector with year options", () => {
    renderWithProviders(<TaxPage />);
    const selector = screen.getByLabelText("Tax year");
    expect(selector).toBeInTheDocument();
    expect(screen.getByText("Tax Year 2026")).toBeInTheDocument();
    expect(screen.getByText("Tax Year 2025")).toBeInTheDocument();
    expect(screen.getByText("Tax Year 2024")).toBeInTheDocument();
    expect(screen.getByText("Tax Year 2023")).toBeInTheDocument();
  });

  it("allows changing tax year", async () => {
    const user = userEvent.setup();
    renderWithProviders(<TaxPage />);

    const selector = screen.getByLabelText("Tax year");
    await user.selectOptions(selector, "2024");
    expect(selector).toHaveValue("2024");
  });

  // ── Summary cards ─────────────────────────────────────────────────

  it("shows summary cards with zero values when no data", async () => {
    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByText("Realized Gains")).toBeInTheDocument();
      expect(screen.getByText("Harvestable Losses")).toBeInTheDocument();
      expect(screen.getByText("Net Gain/Loss")).toBeInTheDocument();
      expect(screen.getByText("Est. Tax Savings")).toBeInTheDocument();
    });
  });

  it("shows correct summary values with portfolio data", async () => {
    // Positions are required so taxLots.length > 0, which enables the
    // tax-opportunities query.
    mockPortfolioList.mockResolvedValue({
      portfolios: [
        {
          id: 1,
          name: "P1",
          total_gain_loss: 500,
          positions: { AAPL: { quantity: 10, entry_price: 100, current_price: 150 } },
        },
        {
          id: 2,
          name: "P2",
          total_gain_loss: -200,
          positions: { TSLA: { quantity: 5, entry_price: 200, current_price: 160 } },
        },
      ],
    });
    mockTaxOpportunities.mockResolvedValue({
      total_harvestable_loss: 1500,
      estimated_tax_savings: 225,
      opportunities: [],
      annual_loss_limit: 3000,
      excess_carryforward: 0,
    });

    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      // Gains card: "+$500.00" — use getAllBy since "$1500.00" also matches
      expect(screen.getByText("Realized Gains")).toBeInTheDocument();
      // Savings card: "$225.00" from opportunities data
      expect(screen.getByText(/\$225\.00/)).toBeInTheDocument();
      // Harvestable losses card: "-$1500.00"
      expect(screen.getByText(/\$1500\.00/)).toBeInTheDocument();
    });
  });

  // ── Harvesting opportunities ──────────────────────────────────────

  it("shows no opportunities message when empty", async () => {
    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByText("Harvesting Opportunities")).toBeInTheDocument();
      expect(screen.getByText("No harvesting opportunities")).toBeInTheDocument();
      expect(
        screen.getByText(/All positions are above cost basis/)
      ).toBeInTheDocument();
    });
  });

  it("renders opportunities with data", async () => {
    mockPortfolioList.mockResolvedValue({
      portfolios: [{
        id: 1,
        name: "P1",
        positions: { AAPL: { quantity: 10, entry_price: 150, current_price: 140 } },
      }],
    });
    mockTaxOpportunities.mockResolvedValue({
      total_harvestable_loss: 100,
      estimated_tax_savings: 15,
      opportunities: [
        {
          symbol: "AAPL",
          total_loss: 100,
          total_shares: 10,
          average_cost_basis: 150,
          holding_period: "short_term",
          tax_savings: 15,
        },
      ],
      annual_loss_limit: 3000,
      excess_carryforward: 0,
    });

    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
      expect(screen.getByText("Short-term")).toBeInTheDocument();
    });
  });

  it("renders long-term holding period label", async () => {
    mockPortfolioList.mockResolvedValue({
      portfolios: [{
        id: 1,
        name: "P1",
        positions: { MSFT: { quantity: 5, entry_price: 300, current_price: 280 } },
      }],
    });
    mockTaxOpportunities.mockResolvedValue({
      total_harvestable_loss: 100,
      estimated_tax_savings: 10,
      opportunities: [
        {
          symbol: "MSFT",
          total_loss: 100,
          total_shares: 5,
          average_cost_basis: 300,
          holding_period: "long_term",
        },
      ],
      annual_loss_limit: 3000,
      excess_carryforward: 0,
    });

    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByText("Long-term")).toBeInTheDocument();
    });
  });

  it("shows excess carryforward message when applicable", async () => {
    mockPortfolioList.mockResolvedValue({
      portfolios: [{
        id: 1,
        name: "P1",
        positions: { SPY: { quantity: 100, entry_price: 400, current_price: 350 } },
      }],
    });
    mockTaxOpportunities.mockResolvedValue({
      total_harvestable_loss: 5000,
      estimated_tax_savings: 750,
      opportunities: [{ symbol: "SPY", total_loss: 5000, total_shares: 100, average_cost_basis: 400, holding_period: "short_term" }],
      annual_loss_limit: 3000,
      excess_carryforward: 2000,
    });

    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByText(/\$3,000 annual deduction limit reached/)).toBeInTheDocument();
      expect(screen.getByText(/\$2000\.00 in excess losses carry forward/)).toBeInTheDocument();
    });
  });

  // ── Wash sale calendar ────────────────────────────────────────────

  it("shows no wash sale windows message when empty", async () => {
    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByText("Wash Sale Windows")).toBeInTheDocument();
      expect(screen.getByText("No wash sale windows")).toBeInTheDocument();
    });
  });

  it("renders wash sale events", async () => {
    mockTaxCalendar.mockResolvedValue({
      events: [
        {
          symbol: "TSLA",
          is_active: true,
          loss_amount: 500,
          sale_date: "2026-01-15",
          window_end: "2026-03-15",
        },
        {
          symbol: "GOOG",
          is_active: false,
          loss_amount: 200,
          sale_date: "2025-12-01",
          window_end: "2026-01-30",
        },
      ],
      active_count: 1,
    });

    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByText("TSLA")).toBeInTheDocument();
      expect(screen.getByText("ACTIVE")).toBeInTheDocument();
      expect(screen.getByText("GOOG")).toBeInTheDocument();
    });
    expect(screen.getByText(/1 active window\(s\) out of 2 total/)).toBeInTheDocument();
  });

  // ── Tax rules reference ───────────────────────────────────────────

  it("renders tax rules reference when available", async () => {
    mockTaxRules.mockResolvedValue({
      wash_sale_rule: { description: "30-day wash sale rule", total_window: 61 },
      annual_limits: {
        loss_against_gains: "Unlimited",
        loss_against_income: "$3,000/year",
        carryforward: "Indefinite",
      },
      capital_gains_rates_2024: {
        "0_percent": "Up to $44,625",
        "15_percent": "$44,626 - $492,300",
        "20_percent": "Over $492,300",
      },
      best_practices: ["Review positions quarterly", "Consider holding period"],
    });

    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByText("Tax-Loss Harvesting Rules")).toBeInTheDocument();
      expect(screen.getByText("30-day wash sale rule")).toBeInTheDocument();
      expect(screen.getByText(/Wash Sale Rule/)).toBeInTheDocument();
      expect(screen.getByText(/Annual Limits/)).toBeInTheDocument();
      expect(screen.getByText(/Capital Gains Rates/)).toBeInTheDocument();
    });

    // Best practices
    expect(screen.getByText("Review positions quarterly")).toBeInTheDocument();
    expect(screen.getByText("Consider holding period")).toBeInTheDocument();
  });

  // ── Tax documents ─────────────────────────────────────────────────

  it("renders tax documents section", async () => {
    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByText("Tax Documents")).toBeInTheDocument();
    });
    // Current year docs show "pending"
    expect(screen.getByText(/Form 1099-B/)).toBeInTheDocument();
    expect(screen.getByText(/Form 1099-DIV/)).toBeInTheDocument();
    expect(screen.getByText(/Year-End Statement/)).toBeInTheDocument();
    expect(screen.getByText(/Gain\/Loss Report/)).toBeInTheDocument();
  });

  it("shows pending status for current year documents", async () => {
    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      const pendingBadges = screen.getAllByText("Available at year-end");
      expect(pendingBadges.length).toBe(4);
    });
  });

  it("shows unavailable status for past year documents", async () => {
    const user = userEvent.setup();
    renderWithProviders(<TaxPage />);

    // Switch to past year
    const yearSelector = screen.getByLabelText("Tax year");
    await user.selectOptions(yearSelector, "2024");

    await waitFor(() => {
      const unavailableBadges = screen.getAllByText("Not available");
      expect(unavailableBadges.length).toBe(4);
    });
  });

  // ── Tax disclaimer ────────────────────────────────────────────────

  it("renders the tax disclaimer", async () => {
    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByText("Tax Disclaimer")).toBeInTheDocument();
      expect(
        screen.getByText(/for educational purposes only/)
      ).toBeInTheDocument();
    });
  });

  it("renders custom reports hint", async () => {
    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(
        screen.getByText(/Tax documents are generated at the end of each tax year/)
      ).toBeInTheDocument();
    });
  });

  // ── Loading state ─────────────────────────────────────────────────

  it("shows loading spinner when portfolios are loading", async () => {
    mockPortfolioList.mockReturnValue(new Promise(() => {}));

    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(screen.getByTestId("CircleNotch")).toBeInTheDocument();
    });
  });
});

describe("TaxPage – unauthenticated", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockAuthState = {
      user: null,
      token: null,
      isAuthenticated: false,
      _hasHydrated: true,
    };
    setupDefaultMocks();
  });

  it("redirects to login when not authenticated", async () => {
    renderWithProviders(<TaxPage />);

    await waitFor(() => {
      expect(mockRouterPush).toHaveBeenCalledWith("/login");
    });
  });

  it("renders nothing when not authenticated", () => {
    const { container } = renderWithProviders(<TaxPage />);
    // The page returns null when not authenticated
    expect(container.querySelector(".min-h-screen")).toBeNull();
  });
});

describe("TaxPage – not yet hydrated", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockAuthState = {
      user: null,
      token: null,
      isAuthenticated: false,
      _hasHydrated: false,
    };
    setupDefaultMocks();
  });

  it("does not redirect before hydration", () => {
    renderWithProviders(<TaxPage />);
    expect(mockRouterPush).not.toHaveBeenCalled();
  });
});
