/**
 * Tests for the Sector Heatmap page.
 *
 * Covers: rendering, index selector, stats bar, sector badges, drill-down,
 * error/loading states, and navigation interactions.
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

// ── Mock Recharts ────────────────────────────────────────────────────────
jest.mock("recharts", () => ({
  Treemap: ({ children, onClick, ...props }: Record<string, unknown>) => (
    <div
      data-testid="mock-treemap"
      onClick={() => {
        if (typeof onClick === "function") {
          onClick({ symbol: "AAPL", sector: "Technology" });
        }
      }}
      {...props}
    >
      {children as React.ReactNode}
    </div>
  ),
  ResponsiveContainer: ({ children }: Record<string, unknown>) => (
    <div data-testid="mock-responsive-container">
      {children as React.ReactNode}
    </div>
  ),
  Tooltip: () => null,
}));

// ── Mock next/navigation ─────────────────────────────────────────────────
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/heatmap",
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
        "nav.heatmap": "Sector Heatmap",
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
  formatLargeNumber: (v: number): string => {
    if (v >= 1e12) return `$${(v / 1e12).toFixed(2)}T`;
    if (v >= 1e9) return `$${(v / 1e9).toFixed(2)}B`;
    if (v >= 1e6) return `$${(v / 1e6).toFixed(2)}M`;
    return `$${v.toFixed(2)}`;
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
const mockHeatmap = jest.fn();

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn(
    (selector?: (state: Record<string, unknown>) => unknown) => {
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
    },
  ),
  marketMoversApi: {
    heatmap: (...args: unknown[]) => mockHeatmap(...args),
  },
}));

// ── Helpers ──────────────────────────────────────────────────────────────

import HeatmapPage from "../page";

const MOCK_HEATMAP = {
  index: "S&P 500",
  sectors: [
    {
      name: "Technology",
      changesPercentage: 1.25,
      marketCap: 12500000000000,
      stockCount: 3,
      stocks: [
        {
          symbol: "AAPL",
          name: "Apple Inc.",
          sector: "Technology",
          marketCap: 3000000000000,
          price: 180.5,
          change: 2.3,
          changesPercentage: 1.29,
        },
        {
          symbol: "MSFT",
          name: "Microsoft Corporation",
          sector: "Technology",
          marketCap: 2800000000000,
          price: 410.25,
          change: 5.1,
          changesPercentage: 1.26,
        },
        {
          symbol: "NVDA",
          name: "NVIDIA Corporation",
          sector: "Technology",
          marketCap: 2500000000000,
          price: 875.0,
          change: -3.5,
          changesPercentage: -0.4,
        },
      ],
    },
    {
      name: "Healthcare",
      changesPercentage: -0.85,
      marketCap: 5000000000000,
      stockCount: 2,
      stocks: [
        {
          symbol: "UNH",
          name: "UnitedHealth Group",
          sector: "Healthcare",
          marketCap: 500000000000,
          price: 520.75,
          change: -4.2,
          changesPercentage: -0.8,
        },
        {
          symbol: "JNJ",
          name: "Johnson & Johnson",
          sector: "Healthcare",
          marketCap: 400000000000,
          price: 155.3,
          change: -1.5,
          changesPercentage: -0.96,
        },
      ],
    },
  ],
  totalMarketCap: 17500000000000,
  stockCount: 5,
  sectorCount: 2,
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <HeatmapPage />
    </QueryClientProvider>,
  );
}

// ── Tests ────────────────────────────────────────────────────────────────

describe("HeatmapPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockHeatmap.mockResolvedValue(MOCK_HEATMAP);
  });

  // ── Rendering ─────────────────────────────────────────────────────────

  it("renders within AuthGuard and AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders page title", () => {
    renderPage();
    expect(screen.getByText("Sector Heatmap")).toBeInTheDocument();
  });

  it("renders subtitle with description", () => {
    renderPage();
    expect(
      screen.getByText(/Market cap weighted sector performance/),
    ).toBeInTheDocument();
  });

  it("renders refresh button", () => {
    renderPage();
    expect(screen.getByText("Refresh")).toBeInTheDocument();
  });

  it("renders index selector with three options", () => {
    renderPage();
    const selector = screen.getByTestId("index-selector");
    expect(selector).toBeInTheDocument();
    expect(selector).toHaveValue("sp500");

    const options = selector.querySelectorAll("option");
    expect(options).toHaveLength(3);
    expect(options[0]).toHaveValue("sp500");
    expect(options[1]).toHaveValue("nasdaq");
    expect(options[2]).toHaveValue("dowjones");
  });

  // ── Stats bar ─────────────────────────────────────────────────────────

  it("shows advancing and declining counts", async () => {
    renderPage();
    await waitFor(() => {
      // 2 advancing (AAPL +1.29, MSFT +1.26), 3 declining (NVDA -0.4, UNH -0.8, JNJ -0.96)
      expect(screen.getByText("2")).toBeInTheDocument();
    });
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("advancing")).toBeInTheDocument();
    expect(screen.getByText("declining")).toBeInTheDocument();
  });

  it("shows total stock count and index name", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("heatmap-chart")).toBeInTheDocument();
    });
    // "5 stocks" appears in stats bar and footer — at least 2 instances
    const stockTexts = screen.getAllByText(/5 stocks/);
    expect(stockTexts.length).toBeGreaterThanOrEqual(1);
    const sp500Texts = screen.getAllByText(/S&P 500/);
    expect(sp500Texts.length).toBeGreaterThanOrEqual(1);
  });

  // ── Sector summary badges ─────────────────────────────────────────────

  it("renders sector summary badges with percentages", async () => {
    renderPage();
    await waitFor(() => {
      expect(
        screen.getByTestId("sector-badge-Technology"),
      ).toBeInTheDocument();
    });
    expect(
      screen.getByTestId("sector-badge-Healthcare"),
    ).toBeInTheDocument();
    expect(screen.getByText("+1.25%")).toBeInTheDocument();
    expect(screen.getByText("-0.85%")).toBeInTheDocument();
  });

  // ── Treemap chart ─────────────────────────────────────────────────────

  it("renders treemap chart container", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("heatmap-chart")).toBeInTheDocument();
    });
    expect(screen.getByTestId("mock-treemap")).toBeInTheDocument();
  });

  // ── Total market cap footer ───────────────────────────────────────────

  it("shows total market cap footer", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("heatmap-chart")).toBeInTheDocument();
    });
    expect(screen.getByText(/\$17\.50T/)).toBeInTheDocument();
    expect(screen.getByText(/2 sectors/)).toBeInTheDocument();
  });

  // ── Index selector interaction ────────────────────────────────────────

  it("changes index selector value", async () => {
    renderPage();
    const selector = screen.getByTestId("index-selector");

    fireEvent.change(selector, { target: { value: "nasdaq" } });
    expect(selector).toHaveValue("nasdaq");
  });

  it("calls heatmap API with selected index", async () => {
    renderPage();
    await waitFor(() => {
      expect(mockHeatmap).toHaveBeenCalledWith("sp500");
    });
  });

  // ── Drill-down ────────────────────────────────────────────────────────

  it("shows drill-down table when clicking a sector badge", async () => {
    renderPage();
    await waitFor(() => {
      expect(
        screen.getByTestId("sector-badge-Technology"),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("sector-badge-Technology"));

    await waitFor(() => {
      expect(screen.getByTestId("sector-drilldown")).toBeInTheDocument();
    });
    // Check drill-down header
    expect(screen.getByText("Technology")).toBeInTheDocument();
    expect(screen.getByText("3 stocks")).toBeInTheDocument();
    expect(screen.getByText("Back to map")).toBeInTheDocument();
  });

  it("shows correct stock data in drill-down table", async () => {
    renderPage();
    await waitFor(() => {
      expect(
        screen.getByTestId("sector-badge-Technology"),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("sector-badge-Technology"));

    await waitFor(() => {
      expect(
        screen.getByTestId("drilldown-row-AAPL"),
      ).toBeInTheDocument();
    });
    expect(screen.getByTestId("drilldown-row-MSFT")).toBeInTheDocument();
    expect(screen.getByTestId("drilldown-row-NVDA")).toBeInTheDocument();
    expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
    expect(screen.getByText("$180.50")).toBeInTheDocument();
  });

  it("closes drill-down and returns to map when clicking back", async () => {
    renderPage();
    await waitFor(() => {
      expect(
        screen.getByTestId("sector-badge-Technology"),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("sector-badge-Technology"));
    await waitFor(() => {
      expect(screen.getByTestId("sector-drilldown")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Back to map"));
    await waitFor(() => {
      expect(screen.getByTestId("heatmap-chart")).toBeInTheDocument();
    });
    expect(screen.queryByTestId("sector-drilldown")).not.toBeInTheDocument();
  });

  it("navigates to analysis page when clicking a drill-down stock row", async () => {
    renderPage();
    await waitFor(() => {
      expect(
        screen.getByTestId("sector-badge-Technology"),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("sector-badge-Technology"));
    await waitFor(() => {
      expect(
        screen.getByTestId("drilldown-row-AAPL"),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("drilldown-row-AAPL"));
    expect(mockPush).toHaveBeenCalledWith("/analysis/?ticker=AAPL");
  });

  // ── Error state ───────────────────────────────────────────────────────

  it("shows error state with retry button on API failure", async () => {
    mockHeatmap.mockRejectedValue(new Error("API down"));

    renderPage();
    await waitFor(() => {
      expect(
        screen.getByText("Failed to load heatmap data"),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Retry")).toBeInTheDocument();
  });

  // ── Empty state ───────────────────────────────────────────────────────

  it("renders without error when sectors array is empty", async () => {
    mockHeatmap.mockResolvedValue({
      index: "S&P 500",
      sectors: [],
      totalMarketCap: 0,
      stockCount: 0,
      sectorCount: 0,
    });

    renderPage();
    // Wait for loading to finish — heatmap-chart appears once data loads
    await waitFor(() => {
      expect(screen.getByTestId("heatmap-chart")).toBeInTheDocument();
    });
    // No sector badges rendered
    expect(
      screen.getByTestId("sector-summary-bar").children.length,
    ).toBe(0);
  });

  // ── Treemap click navigation ──────────────────────────────────────────

  it("navigates to analysis when clicking treemap stock cell", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("mock-treemap")).toBeInTheDocument();
    });

    // Our mock Treemap fires onClick with { symbol: "AAPL", sector: "Technology" }
    fireEvent.click(screen.getByTestId("mock-treemap"));
    expect(mockPush).toHaveBeenCalledWith("/analysis/?ticker=AAPL");
  });
});
