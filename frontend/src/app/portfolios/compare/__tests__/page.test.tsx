/**
 * Tests for the Portfolio Comparison page.
 *
 * Covers: selector rendering, toggle selection, compare button states,
 * comparison results display, overlap matrix, holdings breakdown, reset flow.
 */
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ─── Mocks ─────────────────────────────────────────────────────────────────

jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const C = (p: Record<string, unknown>) => (
          <span data-testid="icon" data-name={name} {...p} />
        );
        C.displayName = name;
        return C;
      },
    },
  ),
);

jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/portfolios/compare",
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("next/link", () => {
  return ({ children, href, ...rest }: Record<string, unknown>) => (
    <a href={href as string} {...rest}>
      {children as React.ReactNode}
    </a>
  );
});

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => key,
    locale: "en",
    setLocale: jest.fn(),
  }),
}));

jest.mock("@/hooks/useFocusTrap", () => ({
  useFocusTrap: () => ({ current: null }),
}));

jest.mock("@/hooks/useAnnounce", () => ({
  useAnnounce: () => jest.fn(),
}));

const mockList = jest.fn();
const mockCompare = jest.fn();

jest.mock("@/lib/api", () => ({
  portfolioApi: {
    list: (...args: unknown[]) => mockList(...args),
    compare: (...args: unknown[]) => mockCompare(...args),
  },
  useAuthStore: () => ({
    isAuthenticated: true,
    token: "test-token",
    user: { id: 1, username: "testuser", email: "test@test.com" },
  }),
}));

jest.mock("sonner", () => ({
  toast: {
    success: jest.fn(),
    error: jest.fn(),
  },
}));

jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="layout">{children}</div>
  ),
}));

jest.mock("@/components/ui/EmptyState", () => ({
  EmptyState: ({
    title,
    description,
  }: {
    title: string;
    description: string;
  }) => (
    <div data-testid="empty-state">
      <p>{title}</p>
      <p>{description}</p>
    </div>
  ),
}));

// ─── Helpers ───────────────────────────────────────────────────────────────

import ComparePage from "../page";

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ComparePage />
    </QueryClientProvider>,
  );
}

const portfolioFixtures = [
  {
    id: 1,
    name: "Growth",
    total_value: 12000,
    current_value: 12000,
    total_pnl: 2000,
    total_gain_loss: 2000,
    holdings: [],
    is_active: true,
    created_at: "2026-01-01",
    updated_at: null,
    description: null,
    cash_balance: 0,
    invested_value: 10000,
    total_pnl_pct: 20,
  },
  {
    id: 2,
    name: "Income",
    total_value: 19500,
    current_value: 19500,
    total_pnl: -500,
    total_gain_loss: -500,
    holdings: [],
    is_active: true,
    created_at: "2026-01-15",
    updated_at: null,
    description: null,
    cash_balance: 0,
    invested_value: 20000,
    total_pnl_pct: -2.5,
  },
  {
    id: 3,
    name: "Balanced",
    total_value: 15000,
    current_value: 15000,
    total_pnl: 500,
    total_gain_loss: 500,
    holdings: [],
    is_active: true,
    created_at: "2026-02-01",
    updated_at: null,
    description: null,
    cash_balance: 0,
    invested_value: 14500,
    total_pnl_pct: 3.45,
  },
];

const comparisonFixture = {
  portfolios: [
    {
      portfolio_id: 1,
      name: "Growth",
      capital: 10000,
      current_value: 12000,
      total_return: 2000,
      total_return_percent: 20,
      holdings_count: 2,
      top_holding_weight: 60,
      risk_tolerance: "aggressive",
      holdings: [
        { symbol: "AAPL", weight: 60, market_value: 7200, pnl_percent: 25 },
        { symbol: "MSFT", weight: 40, market_value: 4800, pnl_percent: 12 },
      ],
      created_at: "2026-01-01T00:00:00",
    },
    {
      portfolio_id: 2,
      name: "Income",
      capital: 20000,
      current_value: 19500,
      total_return: -500,
      total_return_percent: -2.5,
      holdings_count: 2,
      top_holding_weight: 55,
      risk_tolerance: "conservative",
      holdings: [
        { symbol: "AAPL", weight: 55, market_value: 10725, pnl_percent: 5 },
        { symbol: "JNJ", weight: 45, market_value: 8775, pnl_percent: -3 },
      ],
      created_at: "2026-01-15T00:00:00",
    },
  ],
  overlap: [
    {
      portfolio_a: 1,
      portfolio_b: 2,
      shared_symbols: ["AAPL"],
      shared_count: 1,
      jaccard_similarity: 0.333,
    },
  ],
  aggregate: {
    total_capital: 30000,
    total_value: 31500,
    unique_symbols: 3,
    avg_return_percent: 8.75,
  },
  generated_at: "2026-02-27T00:00:00",
};

// ─── Tests ─────────────────────────────────────────────────────────────────

beforeEach(() => {
  jest.clearAllMocks();
});

describe("ComparePage", () => {
  test("shows loading spinner while fetching portfolios", () => {
    mockList.mockReturnValue(new Promise(() => {})); // never resolves
    renderPage();
    expect(screen.getByTestId("layout")).toBeInTheDocument();
    expect(screen.getByText("Compare Portfolios")).toBeInTheDocument();
  });

  test("shows empty state when no portfolios", async () => {
    mockList.mockResolvedValue({ portfolios: [] });
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("empty-state")).toBeInTheDocument();
    });
    expect(screen.getByText("No portfolios yet")).toBeInTheDocument();
  });

  test("shows info when only 1 portfolio", async () => {
    mockList.mockResolvedValue({ portfolios: [portfolioFixtures[0]] });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("One portfolio found")).toBeInTheDocument();
    });
  });

  test("renders portfolio selector when 2+ portfolios", async () => {
    mockList.mockResolvedValue({ portfolios: portfolioFixtures });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Growth")).toBeInTheDocument();
    });
    expect(screen.getByText("Income")).toBeInTheDocument();
    expect(screen.getByText("Balanced")).toBeInTheDocument();
  });

  test("compare button is disabled with < 2 selections", async () => {
    mockList.mockResolvedValue({ portfolios: portfolioFixtures });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Growth")).toBeInTheDocument();
    });

    const compareBtn = screen.getByText("Compare (0)").closest("button")!;
    expect(compareBtn).toBeDisabled();
  });

  test("selecting portfolios updates compare button count", async () => {
    mockList.mockResolvedValue({ portfolios: portfolioFixtures });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Growth")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Growth"));
    expect(screen.getByText("Compare (1)")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Income"));
    expect(screen.getByText("Compare (2)")).toBeInTheDocument();

    // Button should be enabled now
    const compareBtn = screen.getByText("Compare (2)").closest("button")!;
    expect(compareBtn).not.toBeDisabled();
  });

  test("deselecting a portfolio decrements count", async () => {
    mockList.mockResolvedValue({ portfolios: portfolioFixtures });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Growth")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Growth"));
    fireEvent.click(screen.getByText("Income"));
    expect(screen.getByText("Compare (2)")).toBeInTheDocument();

    // Deselect Growth
    fireEvent.click(screen.getByText("Growth"));
    expect(screen.getByText("Compare (1)")).toBeInTheDocument();
  });

  test("displays comparison results after clicking compare", async () => {
    mockList.mockResolvedValue({ portfolios: portfolioFixtures });
    mockCompare.mockResolvedValue(comparisonFixture);
    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Growth")).toBeInTheDocument();
    });

    // Select 2 portfolios
    fireEvent.click(screen.getByText("Growth"));
    fireEvent.click(screen.getByText("Income"));

    // Click Compare
    fireEvent.click(screen.getByText("Compare (2)").closest("button")!);

    await waitFor(() => {
      expect(screen.getByText("Side-by-Side Metrics")).toBeInTheDocument();
    });

    // Check aggregate stats
    expect(screen.getByText("Total Capital")).toBeInTheDocument();
    expect(screen.getByText("Unique Symbols")).toBeInTheDocument();

    // Check overlap section
    expect(screen.getByText("Holdings Overlap")).toBeInTheDocument();

    // Check AAPL appears as shared symbol
    const aaplBadges = screen.getAllByText("AAPL");
    expect(aaplBadges.length).toBeGreaterThanOrEqual(1);

    // Check comparison was called with correct IDs
    expect(mockCompare).toHaveBeenCalledWith([1, 2]);
  });

  test("shows best performer callout", async () => {
    mockList.mockResolvedValue({ portfolios: portfolioFixtures });
    mockCompare.mockResolvedValue(comparisonFixture);
    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Growth")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Growth"));
    fireEvent.click(screen.getByText("Income"));
    fireEvent.click(screen.getByText("Compare (2)").closest("button")!);

    await waitFor(() => {
      expect(
        screen.getByText(/is the top performer at/),
      ).toBeInTheDocument();
    });
  });

  test("shows holdings breakdown per portfolio", async () => {
    mockList.mockResolvedValue({ portfolios: portfolioFixtures });
    mockCompare.mockResolvedValue(comparisonFixture);
    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Growth")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Growth"));
    fireEvent.click(screen.getByText("Income"));
    fireEvent.click(screen.getByText("Compare (2)").closest("button")!);

    await waitFor(() => {
      expect(screen.getAllByText("2 holdings")).toHaveLength(2);
    });

    // MSFT should appear in Growth portfolio breakdown
    expect(screen.getByText("MSFT")).toBeInTheDocument();
    // JNJ should appear in Income portfolio breakdown
    expect(screen.getByText("JNJ")).toBeInTheDocument();
  });

  test("reset button returns to selector", async () => {
    mockList.mockResolvedValue({ portfolios: portfolioFixtures });
    mockCompare.mockResolvedValue(comparisonFixture);
    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Growth")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Growth"));
    fireEvent.click(screen.getByText("Income"));
    fireEvent.click(screen.getByText("Compare (2)").closest("button")!);

    await waitFor(() => {
      expect(screen.getByText("Side-by-Side Metrics")).toBeInTheDocument();
    });

    // Click reset
    fireEvent.click(screen.getByText("Compare different portfolios"));

    await waitFor(() => {
      expect(screen.getByText("Compare (0)")).toBeInTheDocument();
    });
  });

  test("back link navigates to portfolios page", async () => {
    mockList.mockResolvedValue({ portfolios: portfolioFixtures });
    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Growth")).toBeInTheDocument();
    });

    const backLink = screen.getByLabelText("Back to portfolios");
    expect(backLink).toHaveAttribute("href", "/portfolios/");
  });
});
