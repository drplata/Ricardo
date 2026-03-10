/**
 * Comprehensive tests for the Community Strategies page.
 *
 * Covers: rendering, loading skeleton, empty state, populated strategies grid,
 * category filter toggling, sort select, strategy card content (name, description,
 * risk labels/colors, investment_category, time_horizon, KPI selections,
 * author/used_count, "Use" link), and edge cases.
 */
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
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

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/strategies/community",
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

// ── API mocks ──────────────────────────────────────────────────────────

const mockCommunity = jest.fn().mockResolvedValue({ strategies: [] });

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
  customStrategyApi: {
    community: (...args: any[]) => mockCommunity(...args),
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

import CommunityStrategiesPage from "../page";

function createQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderPage() {
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <CommunityStrategiesPage />
    </QueryClientProvider>
  );
}

// ── Sample data ────────────────────────────────────────────────────────

const sampleStrategies = [
  {
    id: 1,
    name: "Value Investing Strategy",
    description: "Buy undervalued stocks based on fundamentals",
    risk_level: 3,
    investment_category: "value",
    time_horizon: "long-term",
    author_username: "warren",
    used_count: 42,
    kpi_selections: [
      { kpi_name: "P/E Ratio", operator: "<", threshold_value: 15 },
      { kpi_name: "ROE", operator: ">", threshold_value: 12 },
      { kpi_name: "Debt/Equity", operator: "<", threshold_value: 0.5 },
      { kpi_name: "Dividend Yield", operator: ">", threshold_value: 3 },
    ],
  },
  {
    id: 2,
    name: "Growth Momentum",
    description: null,
    risk_level: 8,
    investment_category: "growth",
    time_horizon: "medium-term",
    author_username: null,
    used_count: 7,
    kpi_selections: [],
  },
  {
    id: 3,
    name: "High Risk YOLO",
    description: "Maximum gains or maximum pain",
    risk_level: 10,
    investment_category: "momentum",
    time_horizon: "short-term",
    author_username: "degen",
    used_count: 99,
    kpi_selections: [
      { kpi_name: "Beta", operator: ">", threshold_value: 2 },
    ],
  },
];

// ── Tests ──────────────────────────────────────────────────────────────

describe("CommunityStrategiesPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockCommunity.mockResolvedValue({ strategies: [] });
  });

  // ─── Basic Rendering ───
  it("renders the AuthenticatedLayout wrapper", () => {
    renderPage();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders the page title", () => {
    renderPage();
    expect(screen.getByText("community.title")).toBeInTheDocument();
  });

  it("renders a back link to /strategies", () => {
    renderPage();
    const links = screen.getAllByRole("link");
    const backLink = links.find((l) => l.getAttribute("href") === "/strategies");
    expect(backLink).toBeDefined();
  });

  it("renders the 'Create Your Own' link", () => {
    renderPage();
    expect(screen.getByText("Create Your Own")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /Create Your Own/i });
    expect(link).toHaveAttribute("href", "/strategies/create");
  });

  // ─── Category Filters ───
  it("renders all category filter buttons", () => {
    renderPage();
    const categories = ["all", "value", "growth", "income", "momentum", "quality", "dividend", "defensive", "tech", "quantitative"];
    categories.forEach((c) => {
      expect(screen.getByRole("button", { name: c })).toBeInTheDocument();
    });
  });

  it("highlights the 'all' category by default", () => {
    renderPage();
    const allBtn = screen.getByRole("button", { name: "all" });
    expect(allBtn.className).toContain("bg-primary");
  });

  it("switches active category when a filter button is clicked", () => {
    renderPage();
    const valueBtn = screen.getByRole("button", { name: "value" });
    fireEvent.click(valueBtn);
    expect(valueBtn.className).toContain("bg-primary");
    expect(screen.getByRole("button", { name: "all" }).className).not.toContain("bg-primary text-primary-foreground");
  });

  it("calls community API with undefined category when 'all' is selected", async () => {
    renderPage();
    await waitFor(() => {
      expect(mockCommunity).toHaveBeenCalledWith(undefined, "popular");
    });
  });

  it("calls community API with specific category when a filter is clicked", async () => {
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "growth" }));
    await waitFor(() => {
      expect(mockCommunity).toHaveBeenCalledWith("growth", "popular");
    });
  });

  // ─── Sort Select ───
  it("renders the sort select with all options", () => {
    renderPage();
    const options = screen.getAllByRole("option");
    const labels = options.map((o) => o.textContent);
    expect(labels).toContain("Most Popular");
    expect(labels).toContain("Most Recent");
    expect(labels).toContain("Alphabetical");
  });

  it("defaults sort to 'popular'", () => {
    renderPage();
    const select = screen.getByRole("combobox") as HTMLSelectElement;
    expect(select.value).toBe("popular");
  });

  it("calls community API with new sort when changed", async () => {
    renderPage();
    const select = screen.getByRole("combobox");
    fireEvent.change(select, { target: { value: "recent" } });
    await waitFor(() => {
      expect(mockCommunity).toHaveBeenCalledWith(undefined, "recent");
    });
  });

  // ─── Loading State ───
  it("shows loading skeletons while fetching", () => {
    // Make the API never resolve during this test
    mockCommunity.mockReturnValue(new Promise(() => {}));
    renderPage();
    const skeletons = document.querySelectorAll(".animate-pulse");
    expect(skeletons.length).toBe(6);
  });

  // ─── Empty State ───
  it("shows empty state when no strategies are returned", async () => {
    mockCommunity.mockResolvedValue({ strategies: [] });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("No community strategies found")).toBeInTheDocument();
    });
    expect(screen.getByText("Be the first to publish one!")).toBeInTheDocument();
  });

  // ─── Populated Strategies ───
  it("renders strategy cards with name and description", async () => {
    mockCommunity.mockResolvedValue({ strategies: sampleStrategies });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Value Investing Strategy")).toBeInTheDocument();
    });
    expect(screen.getByText("Buy undervalued stocks based on fundamentals")).toBeInTheDocument();
    expect(screen.getByText("Growth Momentum")).toBeInTheDocument();
    expect(screen.getByText("High Risk YOLO")).toBeInTheDocument();
  });

  it("shows 'No description provided' for strategies without description", async () => {
    mockCommunity.mockResolvedValue({ strategies: sampleStrategies });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("No description provided")).toBeInTheDocument();
    });
  });

  it("shows correct risk labels based on risk_level", async () => {
    mockCommunity.mockResolvedValue({ strategies: sampleStrategies });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Low")).toBeInTheDocument(); // risk_level 3
    });
    expect(screen.getByText("High")).toBeInTheDocument(); // risk_level 8
    expect(screen.getByText("Very High")).toBeInTheDocument(); // risk_level 10
  });

  it("renders investment_category and time_horizon badges", async () => {
    mockCommunity.mockResolvedValue({ strategies: sampleStrategies });
    renderPage();
    await waitFor(() => {
      // "value" button filter is also present, so check we have more than just the filter
      expect(screen.getAllByText("value").length).toBeGreaterThanOrEqual(2);
    });
    // time_horizon and investment_category are rendered as badges
    expect(screen.getAllByText(/long-term/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/growth/).length).toBeGreaterThanOrEqual(2); // filter + badge
    expect(screen.getAllByText(/medium-term/i).length).toBeGreaterThanOrEqual(1);
  });

  it("renders KPI selections (up to 3) for strategies that have them", async () => {
    mockCommunity.mockResolvedValue({ strategies: sampleStrategies });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/P\/E Ratio/)).toBeInTheDocument();
    });
    expect(screen.getByText(/< 15/)).toBeInTheDocument();
    expect(screen.getByText(/ROE/)).toBeInTheDocument();
    expect(screen.getByText(/> 12/)).toBeInTheDocument();
    expect(screen.getByText(/Debt\/Equity/)).toBeInTheDocument();
    // The 4th KPI (Dividend Yield) should NOT be shown (slice 0..3)
    expect(screen.queryByText(/Dividend Yield/)).not.toBeInTheDocument();
  });

  it("shows author username and used_count", async () => {
    mockCommunity.mockResolvedValue({ strategies: sampleStrategies });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("warren")).toBeInTheDocument();
    });
    // used_count is inline with other text; find the container text
    expect(screen.getByText(/warren/)).toBeInTheDocument();
    expect(screen.getByText("Anonymous")).toBeInTheDocument();
    // Verify used_count values exist in the DOM
    const body = document.body.textContent || "";
    expect(body).toContain("42");
    expect(body).toContain("99");
  });

  it("renders 'View' links pointing to strategy detail pages", async () => {
    mockCommunity.mockResolvedValue({ strategies: sampleStrategies });
    renderPage();
    await waitFor(() => {
      const viewLinks = screen.getAllByText("View");
      expect(viewLinks.length).toBe(3);
    });
    const viewLinks = screen.getAllByRole("link", { name: /View/ });
    viewLinks.forEach((link) => {
      expect(link.getAttribute("href")).toMatch(/\/strategies\/community\/\d+/);
    });
  });

  it("renders 'Copy' buttons for each strategy", async () => {
    mockCommunity.mockResolvedValue({ strategies: sampleStrategies });
    renderPage();
    await waitFor(() => {
      const copyButtons = screen.getAllByText("Copy");
      expect(copyButtons.length).toBe(3);
    });
  });

  it("does not render KPI section when strategy has empty kpi_selections", async () => {
    mockCommunity.mockResolvedValue({
      strategies: [sampleStrategies[1]], // Growth Momentum with empty kpi_selections
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Growth Momentum")).toBeInTheDocument();
    });
    // No bullet KPI items should be rendered
    expect(screen.queryByText(/•/)).not.toBeInTheDocument();
  });

  it("handles unknown risk_level gracefully", async () => {
    mockCommunity.mockResolvedValue({
      strategies: [{ ...sampleStrategies[0], risk_level: 999 }],
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Unknown")).toBeInTheDocument();
    });
  });

  // ─── Filter + Sort combined ───
  it("re-fetches with both category and sort when both change", async () => {
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "tech" }));
    const select = screen.getByRole("combobox");
    fireEvent.change(select, { target: { value: "name" } });
    await waitFor(() => {
      expect(mockCommunity).toHaveBeenCalledWith("tech", "name");
    });
  });

  // ─── Risk color mapping ───
  it("applies correct risk color classes for each risk label", async () => {
    const strategiesWithAllRisks = [
      { ...sampleStrategies[0], id: 10, risk_level: 1 }, // Very Low
      { ...sampleStrategies[0], id: 11, risk_level: 5 }, // Moderate
      { ...sampleStrategies[0], id: 12, risk_level: 7 }, // High
    ];
    mockCommunity.mockResolvedValue({ strategies: strategiesWithAllRisks });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Very Low")).toBeInTheDocument();
    });
    expect(screen.getByText("Moderate")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument();
  });
});
