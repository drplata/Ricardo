/**
 * Tests for the Stock Comparison page.
 *
 * Covers: rendering, symbol selection, removal, period switching, loading state,
 * error state, empty state, overview cards, metrics table, period summary,
 * navigation to analysis, and chart sections.
 */
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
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
  usePathname: () => "/compare",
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
        "nav.stock_compare": "Compare Stocks",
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

// ── Mock TickerSearch ────────────────────────────────────────────────────
let capturedOnSelect: ((symbol: string) => void) | null = null;

jest.mock("@/components/TickerSearch", () => ({
  TickerSearch: (props: { onSelect: (s: string) => void; label?: string }) => {
    capturedOnSelect = props.onSelect;
    return (
      <div data-testid="ticker-search">
        {props.label && <span>{props.label}</span>}
        <button
          data-testid="select-AAPL"
          onClick={() => props.onSelect("AAPL")}
        />
        <button
          data-testid="select-MSFT"
          onClick={() => props.onSelect("MSFT")}
        />
        <button
          data-testid="select-GOOGL"
          onClick={() => props.onSelect("GOOGL")}
        />
        <button
          data-testid="select-AMZN"
          onClick={() => props.onSelect("AMZN")}
        />
        <button
          data-testid="select-TSLA"
          onClick={() => props.onSelect("TSLA")}
        />
        <button
          data-testid="select-NFLX"
          onClick={() => props.onSelect("NFLX")}
        />
      </div>
    );
  },
}));

// ── Mock Recharts ────────────────────────────────────────────────────────
jest.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  LineChart: ({ children, data }: { children: React.ReactNode; data: unknown[] }) => (
    <div data-testid="line-chart" data-points={data?.length ?? 0}>
      {children}
    </div>
  ),
  Line: ({ dataKey }: { dataKey: string }) => (
    <div data-testid={`line-${dataKey}`} />
  ),
  XAxis: () => <div data-testid="x-axis" />,
  YAxis: () => <div data-testid="y-axis" />,
  CartesianGrid: () => <div data-testid="cartesian-grid" />,
  Tooltip: () => <div data-testid="tooltip" />,
  Legend: () => <div data-testid="legend" />,
  RadarChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="radar-chart">{children}</div>
  ),
  PolarGrid: () => <div data-testid="polar-grid" />,
  PolarAngleAxis: () => <div data-testid="polar-angle-axis" />,
  Radar: ({ name }: { name: string }) => (
    <div data-testid={`radar-${name}`} />
  ),
}));

// ── Mock API ─────────────────────────────────────────────────────────────
const mockCompare = jest.fn();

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
  stockCompareApi: {
    compare: (...args: unknown[]) => mockCompare(...args),
  },
}));

// ── Helpers ──────────────────────────────────────────────────────────────

import ComparePage from "../page";

function makeStock(
  symbol: string,
  overrides: Record<string, unknown> = {},
) {
  return {
    symbol,
    profile: {
      symbol,
      companyName: `${symbol} Inc.`,
      sector: "Technology",
      industry: "Software",
      country: "US",
      exchange: "NASDAQ",
      mktCap: 2500000000000,
      price: 190.5,
      beta: 1.28,
      volAvg: 55000000,
      description: `${symbol} is a leading technology company.`,
      image: `https://example.com/${symbol.toLowerCase()}.png`,
      ...(overrides.profile as Record<string, unknown> ?? {}),
    },
    metrics: {
      peRatio: 28.5,
      pbRatio: 12.3,
      debtToEquity: 1.52,
      currentRatio: 1.08,
      roe: 0.47,
      dividendYield: 0.0055,
      revenuePerShare: 24.67,
      netIncomePerShare: 6.57,
      freeCashFlowPerShare: 7.11,
      earningsYield: 0.035,
      evToEBITDA: 22.1,
      priceToSalesRatio: 7.8,
      marketCap: 2500000000000,
      period: "2025-12-31",
      ...(overrides.metrics as Record<string, unknown> ?? {}),
    },
    prices: [
      { date: "2025-03-01", close: 170.0, normalised: 100.0, volume: 50000000 },
      { date: "2025-06-01", close: 180.0, normalised: 105.88, volume: 45000000 },
      { date: "2025-09-01", close: 185.0, normalised: 108.82, volume: 48000000 },
      { date: "2025-12-01", close: 190.0, normalised: 111.76, volume: 52000000 },
      { date: "2026-02-28", close: 195.0, normalised: 114.71, volume: 47000000 },
      ...(overrides.prices as unknown[] ?? []),
    ],
    periodReturn: 14.71,
    ...(overrides.top as Record<string, unknown> ?? {}),
  };
}

const MOCK_COMPARE_RESPONSE = {
  symbols: ["AAPL", "MSFT"],
  period: "1Y",
  from_date: "2025-02-28",
  to_date: "2026-02-28",
  stocks: [
    makeStock("AAPL", {
      top: { periodReturn: 14.71 },
      profile: { price: 190.5, mktCap: 2800000000000 },
      metrics: { peRatio: 28.5, roe: 0.47, dividendYield: 0.0055 },
    }),
    makeStock("MSFT", {
      top: { periodReturn: 22.35 },
      profile: {
        companyName: "Microsoft Corp.",
        price: 420.0,
        mktCap: 3100000000000,
      },
      metrics: { peRatio: 35.2, roe: 0.39, dividendYield: 0.0072 },
    }),
  ],
  count: 2,
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ComparePage />
    </QueryClientProvider>,
  );
}

function addSymbol(sym: string) {
  fireEvent.click(screen.getByTestId(`select-${sym}`));
}

// ── Tests ────────────────────────────────────────────────────────────────

describe("ComparePage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    capturedOnSelect = null;
    mockCompare.mockResolvedValue(MOCK_COMPARE_RESPONSE);
  });

  // ── Layout & rendering ───────────────────────────────────────────

  it("renders within AuthGuard and AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders page title", () => {
    renderPage();
    expect(screen.getByText("Compare Stocks")).toBeInTheDocument();
  });

  it("renders subtitle", () => {
    renderPage();
    expect(
      screen.getByText(/Side-by-side comparison of up to 5 stocks/),
    ).toBeInTheDocument();
  });

  it("renders TickerSearch component", () => {
    renderPage();
    expect(screen.getByTestId("ticker-search")).toBeInTheDocument();
  });

  it("renders all period buttons", () => {
    renderPage();
    expect(screen.getByTestId("period-1M")).toBeInTheDocument();
    expect(screen.getByTestId("period-3M")).toBeInTheDocument();
    expect(screen.getByTestId("period-6M")).toBeInTheDocument();
    expect(screen.getByTestId("period-1Y")).toBeInTheDocument();
    expect(screen.getByTestId("period-2Y")).toBeInTheDocument();
    expect(screen.getByTestId("period-5Y")).toBeInTheDocument();
  });

  // ── Empty state ───────────────────────────────────────────────────

  it("shows empty state when no symbols are selected", () => {
    renderPage();
    expect(screen.getByTestId("empty-state")).toBeInTheDocument();
    expect(
      screen.getByText("Search and add 2-5 stocks to compare"),
    ).toBeInTheDocument();
  });

  it("hides empty state after adding a symbol", () => {
    renderPage();
    expect(screen.getByTestId("empty-state")).toBeInTheDocument();

    addSymbol("AAPL");

    expect(screen.queryByTestId("empty-state")).not.toBeInTheDocument();
  });

  // ── Symbol selection ──────────────────────────────────────────────

  it("adds a symbol chip when selecting from TickerSearch", () => {
    renderPage();
    addSymbol("AAPL");

    expect(screen.getByTestId("selected-symbols")).toBeInTheDocument();
    expect(screen.getByText("AAPL")).toBeInTheDocument();
  });

  it("shows count hint when only 1 symbol is selected", () => {
    renderPage();
    addSymbol("AAPL");

    expect(
      screen.getByText(/Add at least 1 more to compare/),
    ).toBeInTheDocument();
  });

  it("adds multiple symbols", () => {
    renderPage();
    addSymbol("AAPL");
    addSymbol("MSFT");

    expect(screen.getByText("AAPL")).toBeInTheDocument();
    expect(screen.getByText("MSFT")).toBeInTheDocument();
  });

  it("does not add duplicate symbols", () => {
    renderPage();
    addSymbol("AAPL");
    addSymbol("AAPL");

    const chips = screen.getByTestId("selected-symbols");
    const aaplButtons = chips.querySelectorAll('[aria-label="Remove AAPL"]');
    expect(aaplButtons).toHaveLength(1);
  });

  it("prevents adding more than 5 symbols", () => {
    renderPage();
    addSymbol("AAPL");
    addSymbol("MSFT");
    addSymbol("GOOGL");
    addSymbol("AMZN");
    addSymbol("TSLA");

    // Try adding a 6th
    addSymbol("NFLX");

    // NFLX should not appear as a chip
    const chips = screen.getByTestId("selected-symbols");
    expect(chips.querySelectorAll('[aria-label^="Remove"]')).toHaveLength(5);
  });

  it("removes a symbol when clicking the remove button", () => {
    renderPage();
    addSymbol("AAPL");
    addSymbol("MSFT");

    expect(screen.getByText("AAPL")).toBeInTheDocument();
    expect(screen.getByText("MSFT")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("remove-AAPL"));

    expect(screen.queryByTestId("remove-AAPL")).not.toBeInTheDocument();
    expect(screen.getByText("MSFT")).toBeInTheDocument();
  });

  it("shows TickerSearch label with count", () => {
    renderPage();
    expect(screen.getByText("Symbols (0/5)")).toBeInTheDocument();

    addSymbol("AAPL");
    expect(screen.getByText("Symbols (1/5)")).toBeInTheDocument();

    addSymbol("MSFT");
    expect(screen.getByText("Symbols (2/5)")).toBeInTheDocument();
  });

  // ── Period selection ──────────────────────────────────────────────

  it("changes period when clicking a period button", () => {
    renderPage();

    // 1Y is default — its button should appear selected (accent style)
    const btn1Y = screen.getByTestId("period-1Y");
    expect(btn1Y.className).toContain("btn-accent");

    // Click 3M
    fireEvent.click(screen.getByTestId("period-3M"));

    const btn3M = screen.getByTestId("period-3M");
    expect(btn3M.className).toContain("btn-accent");
    // 1Y should no longer be accent
    expect(screen.getByTestId("period-1Y").className).not.toContain(
      "btn-accent",
    );
  });

  // ── API call triggering ───────────────────────────────────────────

  it("does not call API with fewer than 2 symbols", () => {
    renderPage();
    addSymbol("AAPL");

    expect(mockCompare).not.toHaveBeenCalled();
  });

  it("calls API when 2 symbols are selected", async () => {
    renderPage();
    addSymbol("AAPL");
    addSymbol("MSFT");

    await waitFor(() => {
      expect(mockCompare).toHaveBeenCalledWith(["AAPL", "MSFT"], "1Y");
    });
  });

  it("calls API with selected period", async () => {
    renderPage();
    fireEvent.click(screen.getByTestId("period-3M"));
    addSymbol("AAPL");
    addSymbol("MSFT");

    await waitFor(() => {
      expect(mockCompare).toHaveBeenCalledWith(["AAPL", "MSFT"], "3M");
    });
  });

  // ── Loading state ─────────────────────────────────────────────────

  it("shows loading spinner while fetching data", async () => {
    mockCompare.mockReturnValue(new Promise(() => {})); // Never resolves
    renderPage();
    addSymbol("AAPL");
    addSymbol("MSFT");

    await waitFor(() => {
      expect(screen.getByTestId("loading-spinner")).toBeInTheDocument();
    });
  });

  // ── Error state ───────────────────────────────────────────────────

  it("shows error message when API fails", async () => {
    mockCompare.mockRejectedValue(new Error("API down"));
    renderPage();
    addSymbol("AAPL");
    addSymbol("MSFT");

    await waitFor(() => {
      expect(screen.getByTestId("error-message")).toBeInTheDocument();
    });
    expect(
      screen.getByText("Failed to load comparison data. Please try again."),
    ).toBeInTheDocument();
  });

  // ── Results rendering ─────────────────────────────────────────────

  describe("with comparison data loaded", () => {
    async function renderWithData() {
      renderPage();
      addSymbol("AAPL");
      addSymbol("MSFT");

      await waitFor(() => {
        expect(screen.getByTestId("overview-cards")).toBeInTheDocument();
      });
    }

    it("shows company overview cards", async () => {
      await renderWithData();

      const cards = screen.getByTestId("overview-cards");
      expect(cards).toBeInTheDocument();
      expect(screen.getByText("Microsoft Corp.")).toBeInTheDocument();
      // Both symbols should appear in the cards (also in chips, so getAllByText)
      expect(screen.getAllByText("AAPL").length).toBeGreaterThanOrEqual(2);
    });

    it("displays stock prices", async () => {
      await renderWithData();

      expect(screen.getByText("$190.50")).toBeInTheDocument();
      expect(screen.getByText("$420.00")).toBeInTheDocument();
    });

    it("displays period returns with sign", async () => {
      await renderWithData();

      expect(screen.getByText("+14.71% (1Y)")).toBeInTheDocument();
      expect(screen.getByText("+22.35% (1Y)")).toBeInTheDocument();
    });

    it("displays sector and industry info", async () => {
      await renderWithData();

      const texts = screen.getAllByText(/Technology/);
      expect(texts.length).toBeGreaterThanOrEqual(1);
    });

    it("displays market cap in compact format", async () => {
      await renderWithData();

      expect(screen.getByText("Mkt Cap: $2.80T")).toBeInTheDocument();
      expect(screen.getByText("Mkt Cap: $3.10T")).toBeInTheDocument();
    });

    it("displays beta values", async () => {
      await renderWithData();

      const betaTexts = screen.getAllByText(/Beta:/);
      expect(betaTexts.length).toBeGreaterThanOrEqual(1);
    });

    it("shows 'Deep Analysis' link for each stock", async () => {
      await renderWithData();

      const links = screen.getAllByText("Deep Analysis →");
      expect(links).toHaveLength(2);
    });

    it("navigates to analysis page when clicking Deep Analysis", async () => {
      await renderWithData();

      const links = screen.getAllByText("Deep Analysis →");
      expect(links.length).toBeGreaterThanOrEqual(1);
      fireEvent.click(links[0]!);

      expect(mockPush).toHaveBeenCalledWith("/analysis?ticker=AAPL");
    });

    // ── Charts ────────────────────────────────────────────────────

    it("renders normalised price chart section", async () => {
      await renderWithData();

      expect(
        screen.getByText("Price Performance (Normalised to 100)"),
      ).toBeInTheDocument();
    });

    it("renders radar comparison section", async () => {
      await renderWithData();

      expect(screen.getByText("Radar Comparison")).toBeInTheDocument();
    });

    // ── Metrics table ─────────────────────────────────────────────

    it("renders metrics comparison table", async () => {
      await renderWithData();

      expect(screen.getByTestId("metrics-table")).toBeInTheDocument();
    });

    it("displays all metric labels", async () => {
      await renderWithData();

      expect(screen.getByText("P/E Ratio")).toBeInTheDocument();
      expect(screen.getByText("P/B Ratio")).toBeInTheDocument();
      expect(screen.getByText("EV/EBITDA")).toBeInTheDocument();
      expect(screen.getByText("P/S Ratio")).toBeInTheDocument();
      expect(screen.getByText("ROE")).toBeInTheDocument();
      expect(screen.getByText("Div. Yield")).toBeInTheDocument();
      expect(screen.getByText("D/E Ratio")).toBeInTheDocument();
      expect(screen.getByText("Current Ratio")).toBeInTheDocument();
      expect(screen.getByText("Earnings Yield")).toBeInTheDocument();
      expect(screen.getByText("Rev./Share")).toBeInTheDocument();
      expect(screen.getByText("EPS")).toBeInTheDocument();
      expect(screen.getByText("FCF/Share")).toBeInTheDocument();
    });

    it("shows column headers for each stock symbol", async () => {
      await renderWithData();

      const table = screen.getByTestId("metrics-table");
      const ths = table.querySelectorAll("th");
      const headerTexts = Array.from(ths).map((th) => th.textContent);
      expect(headerTexts).toContain("AAPL");
      expect(headerTexts).toContain("MSFT");
    });

    it("formats P/E ratio values correctly", async () => {
      await renderWithData();

      // AAPL P/E = 28.5 → "28.5"
      expect(screen.getByText("28.5")).toBeInTheDocument();
      // MSFT P/E = 35.2 → "35.2"
      expect(screen.getByText("35.2")).toBeInTheDocument();
    });

    it("formats ROE as percentage", async () => {
      await renderWithData();

      // AAPL ROE = 0.47 → "47.0%"
      expect(screen.getByText("47.0%")).toBeInTheDocument();
      // MSFT ROE = 0.39 → "39.0%"
      expect(screen.getByText("39.0%")).toBeInTheDocument();
    });

    it("shows dash for zero metric values", async () => {
      mockCompare.mockResolvedValue({
        ...MOCK_COMPARE_RESPONSE,
        stocks: [
          makeStock("AAPL", { metrics: { dividendYield: 0 } }),
          makeStock("MSFT"),
        ],
      });

      renderPage();
      addSymbol("AAPL");
      addSymbol("MSFT");

      await waitFor(() => {
        expect(screen.getByTestId("metrics-table")).toBeInTheDocument();
      });

      // Zero values should show "—"
      const dashes = screen.getAllByText("—");
      expect(dashes.length).toBeGreaterThanOrEqual(1);
    });

    // ── Period summary ────────────────────────────────────────────

    it("renders period summary section", async () => {
      await renderWithData();

      expect(screen.getByText(/Period Summary/)).toBeInTheDocument();
    });

    it("identifies best return stock", async () => {
      await renderWithData();

      expect(screen.getByText("Best Return")).toBeInTheDocument();
      // MSFT has 22.35% vs AAPL 14.71%
      const bestSection = screen
        .getByText("Best Return")
        .closest("div")?.parentElement as HTMLElement;
      expect(bestSection.textContent).toContain("MSFT");
    });

    it("identifies worst return stock", async () => {
      await renderWithData();

      expect(screen.getByText("Worst Return")).toBeInTheDocument();
      const worstSection = screen
        .getByText("Worst Return")
        .closest("div")?.parentElement as HTMLElement;
      expect(worstSection.textContent).toContain("AAPL");
    });

    it("identifies highest P/E stock", async () => {
      await renderWithData();

      expect(screen.getByText("Highest P/E")).toBeInTheDocument();
      const peSection = screen
        .getByText("Highest P/E")
        .closest("div")?.parentElement as HTMLElement;
      // MSFT has P/E 35.2 vs AAPL 28.5
      expect(peSection.textContent).toContain("MSFT");
    });

    it("identifies highest yield stock", async () => {
      await renderWithData();

      expect(screen.getByText("Highest Yield")).toBeInTheDocument();
      const yieldSection = screen
        .getByText("Highest Yield")
        .closest("div")?.parentElement as HTMLElement;
      // MSFT has 0.0072 vs AAPL 0.0055
      expect(yieldSection.textContent).toContain("MSFT");
    });
  });

  // ── Edge cases ────────────────────────────────────────────────────

  describe("edge cases", () => {
    it("handles stock with missing profile image gracefully", async () => {
      mockCompare.mockResolvedValue({
        ...MOCK_COMPARE_RESPONSE,
        stocks: [
          makeStock("AAPL", { profile: { image: "" } }),
          makeStock("MSFT"),
        ],
      });

      renderPage();
      addSymbol("AAPL");
      addSymbol("MSFT");

      await waitFor(() => {
        expect(screen.getByTestId("overview-cards")).toBeInTheDocument();
      });

      // Should not crash — AAPL appears in chip + card
      expect(screen.getAllByText("AAPL").length).toBeGreaterThanOrEqual(2);
    });

    it("handles negative period returns", async () => {
      mockCompare.mockResolvedValue({
        ...MOCK_COMPARE_RESPONSE,
        stocks: [
          makeStock("AAPL", { top: { periodReturn: -8.25 } }),
          makeStock("MSFT", { top: { periodReturn: 5.0 } }),
        ],
      });

      renderPage();
      addSymbol("AAPL");
      addSymbol("MSFT");

      await waitFor(() => {
        expect(screen.getByText("-8.25% (1Y)")).toBeInTheDocument();
      });
      expect(screen.getByText("+5.00% (1Y)")).toBeInTheDocument();
    });

    it("handles stocks with empty price data", async () => {
      mockCompare.mockResolvedValue({
        ...MOCK_COMPARE_RESPONSE,
        stocks: [
          makeStock("AAPL", { prices: [] }),
          makeStock("MSFT"),
        ],
      });

      renderPage();
      addSymbol("AAPL");
      addSymbol("MSFT");

      await waitFor(() => {
        expect(screen.getByTestId("overview-cards")).toBeInTheDocument();
      });

      // Should not crash — AAPL appears in chip + card
      expect(screen.getAllByText("AAPL").length).toBeGreaterThanOrEqual(2);
    });

    it("re-fetches when period changes with 2+ symbols", async () => {
      renderPage();
      addSymbol("AAPL");
      addSymbol("MSFT");

      await waitFor(() => {
        expect(mockCompare).toHaveBeenCalledWith(["AAPL", "MSFT"], "1Y");
      });

      mockCompare.mockClear();

      // Change period
      fireEvent.click(screen.getByTestId("period-6M"));

      await waitFor(() => {
        expect(mockCompare).toHaveBeenCalledWith(["AAPL", "MSFT"], "6M");
      });
    });

    it("re-fetches when a third symbol is added", async () => {
      const threeStockResponse = {
        ...MOCK_COMPARE_RESPONSE,
        symbols: ["AAPL", "MSFT", "GOOGL"],
        stocks: [
          makeStock("AAPL"),
          makeStock("MSFT"),
          makeStock("GOOGL"),
        ],
        count: 3,
      };
      mockCompare.mockResolvedValue(threeStockResponse);

      renderPage();
      addSymbol("AAPL");
      addSymbol("MSFT");

      await waitFor(() => {
        expect(mockCompare).toHaveBeenCalledWith(["AAPL", "MSFT"], "1Y");
      });

      mockCompare.mockClear();
      mockCompare.mockResolvedValue(threeStockResponse);

      addSymbol("GOOGL");

      await waitFor(() => {
        expect(mockCompare).toHaveBeenCalledWith(
          ["AAPL", "MSFT", "GOOGL"],
          "1Y",
        );
      });
    });

    it("handles billion-dollar market caps", async () => {
      mockCompare.mockResolvedValue({
        ...MOCK_COMPARE_RESPONSE,
        stocks: [
          makeStock("AAPL", { profile: { mktCap: 500000000000 } }),
          makeStock("MSFT"),
        ],
      });

      renderPage();
      addSymbol("AAPL");
      addSymbol("MSFT");

      await waitFor(() => {
        expect(screen.getByText("Mkt Cap: $500.00B")).toBeInTheDocument();
      });
    });

    it("handles million-dollar market caps", async () => {
      mockCompare.mockResolvedValue({
        ...MOCK_COMPARE_RESPONSE,
        stocks: [
          makeStock("AAPL", { profile: { mktCap: 750000000 } }),
          makeStock("MSFT"),
        ],
      });

      renderPage();
      addSymbol("AAPL");
      addSymbol("MSFT");

      await waitFor(() => {
        expect(screen.getByText("Mkt Cap: $750.0M")).toBeInTheDocument();
      });
    });
  });
});
