/**
 * Comprehensive tests for the Portfolios page.
 *
 * Covers: layout, loading/empty/error states, portfolio cards, detail expansion,
 * position table & row expansion, rebalance / apply-strategy, export buttons,
 * delete flow, create link, edit/rename, return colour styling.
 */
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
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
    }
  )
);

const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/portfolios",
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>
      {children}
    </a>
  );
});

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = { "portfolios.title": "Portfolios" };
      return map[key] || key;
    },
  }),
}));

const mockPortfolioApi = {
  list: jest.fn().mockResolvedValue({ portfolios: [] }),
  positions: jest.fn().mockResolvedValue({ positions: [] }),
  delete: jest.fn().mockResolvedValue({}),
  update: jest.fn().mockResolvedValue({}),
  analyze: jest.fn().mockResolvedValue({}),
  exportPortfolio: jest.fn().mockResolvedValue(new Blob(["data"])),
};
const mockAnalysisApi = {
  fundamental: jest.fn().mockResolvedValue({}),
};
const mockBrokerApi = {
  health: jest.fn().mockResolvedValue({}),
  rebalanceAnalysis: jest.fn().mockResolvedValue({}),
  batchOrders: jest.fn().mockResolvedValue({}),
};
const mockToast = { success: jest.fn(), error: jest.fn() };

jest.mock("@/lib/api", () => ({
  portfolioApi: mockPortfolioApi,
  analysisApi: mockAnalysisApi,
  brokerApi: mockBrokerApi,
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: { id: 1, email: "t@t.com", username: "testuser", role: "user" },
      token: "tok",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
}));

jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v?.toFixed?.(2) ?? v}`,
  formatPercent: (v: number) => `${v?.toFixed?.(2) ?? v}%`,
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

jest.mock("sonner", () => ({ toast: mockToast }));

jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: any) => <div data-testid="auth-guard">{children}</div>,
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

// ConfirmDialog – render visible so we can click Confirm / Cancel
jest.mock("@/components/LazyConfirmDialog", () => ({
  ConfirmDialog: (props: any) => {
    if (!props.open) return null;
    return (
      <div data-testid="confirm-dialog">
        <p>{props.title}</p>
        <p>{props.description}</p>
        <button onClick={props.onConfirm}>Confirm</button>
        <button onClick={props.onCancel}>CancelDialog</button>
      </div>
    );
  },
}));

import PortfoliosPage from "../page";

// ─── Helpers ────────────────────────────────────────────────────────────────

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <PortfoliosPage />
    </QueryClientProvider>
  );
}

const makePortfolio = (overrides: Record<string, any> = {}) => ({
  id: 1,
  name: "Tech Growth",
  description: "Long-term tech bets",
  total_value: 15000,
  current_value: 15000,
  cash_balance: 500,
  invested_value: 14000,
  total_pnl: 1000,
  total_pnl_pct: 7.14,
  total_gain_loss: 1000,
  total_return: 7.14,
  capital: 14000,
  holdings: [],
  is_active: true,
  created_at: "2025-01-01T00:00:00Z",
  updated_at: null,
  target_allocation: {},
  ...overrides,
});

const makePosition = (overrides: Record<string, any> = {}) => ({
  symbol: "AAPL",
  quantity: 10,
  entry_price: 150,
  current_price: 175,
  market_value: 1750,
  unrealized_pnl: 250,
  unrealized_pnl_percent: 16.67,
  weight: 0.5,
  ...overrides,
});

/** Expand a portfolio by clicking its name, then wait for detail panel */
async function expandPortfolio(name = "Tech Growth") {
  await waitFor(() => expect(screen.getByText(name)).toBeInTheDocument());
  fireEvent.click(screen.getByText(name));
  await waitFor(() => expect(screen.getByText("Cost Basis")).toBeInTheDocument());
}

// ─── Tests ──────────────────────────────────────────────────────────────────

describe("PortfoliosPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    // URL.createObjectURL / revokeObjectURL stub
    window.URL.createObjectURL = jest.fn(() => "blob:url");
    window.URL.revokeObjectURL = jest.fn();
  });

  // ── 1. Basic render / layout ──────────────────────────────────────────

  it("renders without crashing inside AuthGuard", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
  });

  it("renders inside AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("displays the Portfolios heading", () => {
    renderPage();
    expect(screen.getByRole("heading", { name: "Portfolios" })).toBeInTheDocument();
  });

  it("displays the subtitle text", () => {
    renderPage();
    expect(screen.getByText("Manage your investment portfolios")).toBeInTheDocument();
  });

  it("has a back link to dashboard", () => {
    renderPage();
    const backLink = screen.getByLabelText("Back to dashboard");
    expect(backLink).toBeInTheDocument();
    expect(backLink).toHaveAttribute("href", "/dashboard");
  });

  it("shows the investment disclaimer", () => {
    renderPage();
    expect(
      screen.getByText(/Portfolio values and returns shown are based on market data/i)
    ).toBeInTheDocument();
  });

  // ── 2. New Portfolio link ─────────────────────────────────────────────

  it("has a New Portfolio link pointing to /portfolios/new", () => {
    renderPage();
    const link = screen.getByText("New Portfolio").closest("a");
    expect(link).toHaveAttribute("href", "/portfolios/new");
  });

  // ── 3. Summary cards ─────────────────────────────────────────────────

  it("renders Total Value summary card", () => {
    renderPage();
    expect(screen.getByText("Total Value")).toBeInTheDocument();
  });

  it("renders Total Gain/Loss summary card", () => {
    renderPage();
    expect(screen.getByText("Total Gain/Loss")).toBeInTheDocument();
  });

  it("renders Portfolios count summary card", () => {
    renderPage();
    // "Portfolios" as heading + "Portfolios" as card label – find the card one
    const labels = screen.getAllByText("Portfolios");
    expect(labels.length).toBeGreaterThanOrEqual(1);
  });

  it("aggregates values from multiple portfolios in summary cards", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [
        makePortfolio({ id: 1, current_value: 10000, total_gain_loss: 500 }),
        makePortfolio({ id: 2, current_value: 20000, total_gain_loss: -200 }),
      ],
    });
    renderPage();
    // Total value = 30000
    await waitFor(() => {
      const values = screen.getAllByText("$30000.00");
      expect(values.length).toBeGreaterThanOrEqual(1);
    });
    // Total gain/loss = 300 → positive
    expect(screen.getByText("+$300.00")).toBeInTheDocument();
  });

  // ── 4. Loading state ─────────────────────────────────────────────────

  it("shows a loading spinner when portfolios are loading", () => {
    mockPortfolioApi.list.mockReturnValue(new Promise(() => {}));
    renderPage();
    const spinners = screen.getAllByTestId("icon");
    const circleNotch = spinners.find(
      (el) => el.getAttribute("data-name") === "CircleNotch"
    );
    expect(circleNotch).toBeTruthy();
  });

  // ── 5. Error state ───────────────────────────────────────────────────

  it("shows error state with retry button when fetch fails", async () => {
    mockPortfolioApi.list.mockRejectedValue(new Error("fail"));
    renderPage();
    await waitFor(() =>
      expect(screen.getByText("Unable to load portfolios")).toBeInTheDocument()
    );
    expect(
      screen.getByText(/Something went wrong while fetching your portfolios/)
    ).toBeInTheDocument();
    expect(screen.getByText("Retry")).toBeInTheDocument();
  });

  it("calls refetch when Retry button is clicked in error state", async () => {
    let callCount = 0;
    mockPortfolioApi.list.mockImplementation(() => {
      callCount++;
      if (callCount === 1) return Promise.reject(new Error("fail"));
      return Promise.resolve({ portfolios: [] });
    });
    renderPage();
    await waitFor(() =>
      expect(screen.getByText("Unable to load portfolios")).toBeInTheDocument()
    );
    fireEvent.click(screen.getByText("Retry"));
    await waitFor(() => expect(callCount).toBeGreaterThan(1));
  });

  // ── 6. Empty state ───────────────────────────────────────────────────

  it("shows empty state when there are no portfolios", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [] });
    renderPage();
    await waitFor(() =>
      expect(screen.getByText("No portfolios yet")).toBeInTheDocument()
    );
    expect(
      screen.getByText(
        "Create your first portfolio to start tracking your investments and monitoring performance."
      )
    ).toBeInTheDocument();
    const createLink = screen.getByText("Create Portfolio").closest("a");
    expect(createLink).toHaveAttribute("href", "/portfolios/new");
  });

  // ── 7. Portfolio list with data ───────────────────────────────────────

  it("renders portfolio cards when data is available", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [
        makePortfolio({ id: 1, name: "Alpha Fund" }),
        makePortfolio({ id: 2, name: "Beta Fund" }),
      ],
    });
    renderPage();
    await waitFor(() => expect(screen.getByText("Alpha Fund")).toBeInTheDocument());
    expect(screen.getByText("Beta Fund")).toBeInTheDocument();
  });

  // ── 8. Portfolio card — shows name, value, return, description ────────

  it("displays portfolio name and description", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ name: "Dividend Kings", description: "High yield plays" })],
    });
    renderPage();
    await waitFor(() => expect(screen.getByText("Dividend Kings")).toBeInTheDocument());
    expect(screen.getByText("High yield plays")).toBeInTheDocument();
  });

  it("shows 'Investment Portfolio' as fallback description", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ description: null })],
    });
    renderPage();
    await waitFor(() => expect(screen.getByText("Investment Portfolio")).toBeInTheDocument());
  });

  it("displays portfolio value and positive return with green class", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ current_value: 25000, total_return: 12.5 })],
    });
    renderPage();
    await waitFor(() => {
      // Value appears in desktop and mobile sections
      const vals = screen.getAllByText("$25000.00");
      expect(vals.length).toBeGreaterThanOrEqual(1);
    });
    // Positive return renders with + prefix
    const returnEls = screen.getAllByText("+12.50%");
    expect(returnEls.length).toBeGreaterThanOrEqual(1);
    // At least one has green class
    expect(returnEls.some((el) => el.className.includes("text-green-500"))).toBe(true);
  });

  it("displays negative return with red class", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ total_return: -5.3 })],
    });
    renderPage();
    await waitFor(() => {
      const returnEls = screen.getAllByText("-5.30%");
      expect(returnEls.length).toBeGreaterThanOrEqual(1);
      expect(returnEls.some((el) => el.className.includes("text-red-500"))).toBe(true);
    });
  });

  // ── 9. Portfolio selection — clicking card shows detail view ───────────

  it("expands portfolio detail when card is clicked", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    renderPage();
    await expandPortfolio();
    // Expanded detail stats labels visible
    expect(screen.getByText("Cost Basis")).toBeInTheDocument();
    expect(screen.getByText("Gain/Loss")).toBeInTheDocument();
  });

  it("collapses detail when clicking the same card again", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    renderPage();
    await expandPortfolio();
    fireEvent.click(screen.getByText("Tech Growth"));
    await waitFor(() => expect(screen.queryByText("Cost Basis")).not.toBeInTheDocument());
  });

  it("shows positions count in expanded detail", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ symbol: "AAPL" }), makePosition({ symbol: "MSFT" })],
    });
    renderPage();
    await expandPortfolio();
    // "Positions" label and the count "2"
    await waitFor(() => {
      const twos = screen.getAllByText("2");
      expect(twos.length).toBeGreaterThanOrEqual(1);
    });
  });

  // ── 10. Position table — renders positions with symbols & prices ──────

  it("renders position table with correct data when expanded", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [
        makePosition({
          symbol: "AAPL",
          quantity: 10,
          entry_price: 150,
          current_price: 175,
          market_value: 1750,
          unrealized_pnl_percent: 16.67,
        }),
      ],
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
    expect(screen.getByText("$150.00")).toBeInTheDocument();
    expect(screen.getByText("$175.00")).toBeInTheDocument();
    expect(screen.getByText("$1750.00")).toBeInTheDocument();
  });

  it("renders position table headers", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition()],
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => {
      expect(screen.getByText("Symbol")).toBeInTheDocument();
      expect(screen.getByText("Qty")).toBeInTheDocument();
      expect(screen.getByText("Entry Price")).toBeInTheDocument();
      // "Price" and "Return" may match multiple (card labels), use getAllBy
      const priceHeaders = screen.getAllByText("Price");
      expect(priceHeaders.length).toBeGreaterThanOrEqual(1);
      const returnHeaders = screen.getAllByText("Return");
      expect(returnHeaders.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("shows 'No positions yet' with link when portfolio has no positions", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("No positions yet")).toBeInTheDocument());
    expect(screen.getByText("Start trading")).toBeInTheDocument();
  });

  it("shows loading spinner for positions while loading", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockReturnValue(new Promise(() => {}));
    renderPage();
    await waitFor(() => expect(screen.getByText("Tech Growth")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Tech Growth"));
    await waitFor(() => {
      const icons = screen.getAllByTestId("icon");
      const posSpinner = icons.filter((el) => el.getAttribute("data-name") === "CircleNotch");
      expect(posSpinner.length).toBeGreaterThan(0);
    });
  });

  // ── 11. Position row — positive / negative return styling ─────────────

  it("styles positive position returns in green", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ unrealized_pnl_percent: 10 })],
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => {
      const returnEl = screen.getByText("+10.00%");
      expect(returnEl.className).toContain("text-green-500");
    });
  });

  it("styles negative position returns in red", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ unrealized_pnl_percent: -8.5 })],
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => {
      const returnEl = screen.getByText("-8.50%");
      expect(returnEl.className).toContain("text-red-500");
    });
  });

  // ── 12. Position row expansion — analysis loading & loaded ────────────

  it("shows analysis loading state when position row is expanded", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ symbol: "TSLA" })],
    });
    mockAnalysisApi.fundamental.mockReturnValue(new Promise(() => {}));
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("TSLA")).toBeInTheDocument());
    fireEvent.click(screen.getByText("TSLA"));
    await waitFor(() =>
      expect(screen.getByText("Loading analysis for TSLA...")).toBeInTheDocument()
    );
  });

  it("renders analysis data when position row is expanded and data loads", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ symbol: "MSFT" })],
    });
    mockAnalysisApi.fundamental.mockResolvedValue({
      analysis: {
        pe_ratio: 28.5,
        revenue_growth: 0.15,
        profit_margin: 0.35,
        debt_to_equity: 0.45,
        summary: "Strong cloud growth",
        strengths: ["Cloud revenue", "AI leadership"],
        risks: ["Antitrust concerns"],
      },
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("MSFT")).toBeInTheDocument());
    fireEvent.click(screen.getByText("MSFT"));
    await waitFor(() => expect(screen.getByText("28.5")).toBeInTheDocument());
    // revenue_growth 0.15 → "0.15%", profit_margin 0.35 → "0.35%"
    expect(screen.getByText("0.15%")).toBeInTheDocument();
    expect(screen.getByText("0.35%")).toBeInTheDocument();
    expect(screen.getByText("0.45")).toBeInTheDocument();
    expect(screen.getByText("Strong cloud growth")).toBeInTheDocument();
    expect(screen.getByText("Cloud revenue")).toBeInTheDocument();
    expect(screen.getByText("AI leadership")).toBeInTheDocument();
    expect(screen.getByText("Antitrust concerns")).toBeInTheDocument();
  });

  it("shows 'No analysis available' when analysis returns no data", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ symbol: "XYZ" })],
    });
    mockAnalysisApi.fundamental.mockResolvedValue({ analysis: null });
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("XYZ")).toBeInTheDocument());
    fireEvent.click(screen.getByText("XYZ"));
    await waitFor(() =>
      expect(screen.getByText("No analysis available for XYZ")).toBeInTheDocument()
    );
    expect(screen.getByText("Run Analysis")).toBeInTheDocument();
  });

  it("has a View Full Analysis link in expanded analysis", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ symbol: "GOOG" })],
    });
    mockAnalysisApi.fundamental.mockResolvedValue({
      analysis: {
        pe_ratio: 25,
        revenue_growth: null,
        profit_margin: null,
        debt_to_equity: null,
        summary: null,
        strengths: [],
        risks: [],
      },
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("GOOG")).toBeInTheDocument());
    fireEvent.click(screen.getByText("GOOG"));
    await waitFor(() => {
      const fullLink = screen.getByText("View Full Analysis").closest("a");
      expect(fullLink).toHaveAttribute("href", "/analysis?symbol=GOOG");
    });
  });

  // ── 13. Export buttons ────────────────────────────────────────────────

  it("renders all four export buttons when portfolio is expanded", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    renderPage();
    await expandPortfolio();
    expect(screen.getByText("PDF")).toBeInTheDocument();
    expect(screen.getByText("Excel")).toBeInTheDocument();
    expect(screen.getByText("CSV")).toBeInTheDocument();
    expect(screen.getByText("JSON")).toBeInTheDocument();
  });

  it("renders Export: label", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    renderPage();
    await expandPortfolio();
    expect(screen.getByText("Export:")).toBeInTheDocument();
  });

  it("calls exportPortfolio with 'pdf' on PDF click", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 42 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    mockPortfolioApi.exportPortfolio.mockResolvedValue(new Blob(["pdf"]));
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("PDF"));
    });
    await waitFor(() =>
      expect(mockPortfolioApi.exportPortfolio).toHaveBeenCalledWith("42", "pdf")
    );
  });

  it("shows error toast when CSV export fails", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 7 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    mockPortfolioApi.exportPortfolio.mockRejectedValue(new Error("fail"));
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("CSV"));
    });
    await waitFor(() => expect(mockToast.error).toHaveBeenCalledWith("CSV export failed"));
  });

  it("shows success toast when Excel export succeeds", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 9 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    mockPortfolioApi.exportPortfolio.mockResolvedValue(new Blob(["xls"]));
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("Excel"));
    });
    await waitFor(() => expect(mockToast.success).toHaveBeenCalledWith("Excel downloaded"));
  });

  it("shows error toast when JSON export fails", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 7 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    mockPortfolioApi.exportPortfolio.mockRejectedValue(new Error("fail"));
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("JSON"));
    });
    await waitFor(() => expect(mockToast.error).toHaveBeenCalledWith("JSON export failed"));
  });

  it("shows error toast when PDF export fails", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 7 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    mockPortfolioApi.exportPortfolio.mockRejectedValue(new Error("fail"));
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("PDF"));
    });
    await waitFor(() => expect(mockToast.error).toHaveBeenCalledWith("PDF export failed"));
  });

  it("shows error toast when Excel export fails", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 12 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    mockPortfolioApi.exportPortfolio.mockRejectedValue(new Error("fail"));
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("Excel"));
    });
    await waitFor(() => expect(mockToast.error).toHaveBeenCalledWith("Excel export failed"));
  });

  // ── 14. Delete portfolio flow ─────────────────────────────────────────

  it("shows delete button on each portfolio card", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ id: 1 }), makePortfolio({ id: 2, name: "Second" })],
    });
    renderPage();
    await waitFor(() => expect(screen.getByText("Tech Growth")).toBeInTheDocument());
    const deleteBtns = screen.getAllByLabelText("Delete portfolio");
    expect(deleteBtns).toHaveLength(2);
  });

  it("opens confirm dialog when delete button is clicked", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Tech Growth")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Delete portfolio"));
    await waitFor(() =>
      expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument()
    );
    expect(screen.getByText("Delete Portfolio")).toBeInTheDocument();
    expect(
      screen.getByText(/This will permanently delete the portfolio/)
    ).toBeInTheDocument();
  });

  it("calls deleteMutation when confirm is clicked in dialog", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 99 })] });
    mockPortfolioApi.delete.mockResolvedValue({});
    renderPage();
    await waitFor(() => expect(screen.getByText("Tech Growth")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Delete portfolio"));
    await waitFor(() =>
      expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument()
    );
    fireEvent.click(screen.getByText("Confirm"));
    await waitFor(() =>
      expect(mockPortfolioApi.delete).toHaveBeenCalled()
    );
    expect(mockPortfolioApi.delete.mock.calls[0][0]).toBe("99");
  });

  it("closes confirm dialog when cancel is clicked", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Tech Growth")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Delete portfolio"));
    await waitFor(() =>
      expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument()
    );
    fireEvent.click(screen.getByText("CancelDialog"));
    await waitFor(() =>
      expect(screen.queryByTestId("confirm-dialog")).not.toBeInTheDocument()
    );
  });

  it("shows error toast when delete fails", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 77 })] });
    mockPortfolioApi.delete.mockRejectedValue(new Error("server error"));
    renderPage();
    await waitFor(() => expect(screen.getByText("Tech Growth")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Delete portfolio"));
    await waitFor(() => expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Confirm"));
    await waitFor(() =>
      expect(mockToast.error).toHaveBeenCalledWith("Failed to delete portfolio")
    );
  });

  // ── 15. Edit / Rename portfolio ───────────────────────────────────────

  it("shows edit button on portfolio card", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Tech Growth")).toBeInTheDocument());
    expect(screen.getByLabelText("Edit portfolio")).toBeInTheDocument();
  });

  it("opens edit modal when edit button is clicked with pre-filled values", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ name: "My Fund", description: "Desc here" })],
    });
    renderPage();
    await waitFor(() => expect(screen.getByText("My Fund")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Edit portfolio"));
    await waitFor(() =>
      expect(screen.getByText("Edit Portfolio")).toBeInTheDocument()
    );
    const nameInput = screen.getByPlaceholderText("My Portfolio") as HTMLInputElement;
    expect(nameInput.value).toBe("My Fund");
    const descInput = screen.getByPlaceholderText("Optional description...") as HTMLTextAreaElement;
    expect(descInput.value).toBe("Desc here");
  });

  it("closes edit modal when X button is clicked", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Tech Growth")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Edit portfolio"));
    await waitFor(() =>
      expect(screen.getByText("Edit Portfolio")).toBeInTheDocument()
    );
    const xIcons = screen.getAllByTestId("icon").filter((el) => el.getAttribute("data-name") === "X");
    const closeButton = xIcons[0]?.closest("button");
    expect(closeButton).toBeTruthy();
    fireEvent.click(closeButton!);
    await waitFor(() =>
      expect(screen.queryByText("Edit Portfolio")).not.toBeInTheDocument()
    );
  });

  it("closes edit modal when Cancel button is clicked", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Tech Growth")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Edit portfolio"));
    await waitFor(() =>
      expect(screen.getByText("Edit Portfolio")).toBeInTheDocument()
    );
    fireEvent.click(screen.getByText("Cancel"));
    await waitFor(() =>
      expect(screen.queryByText("Edit Portfolio")).not.toBeInTheDocument()
    );
  });

  it("calls update mutation with new name when Save Changes is clicked", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ id: 5, name: "Old Name", description: "old desc" })],
    });
    mockPortfolioApi.update.mockResolvedValue({});
    renderPage();
    await waitFor(() => expect(screen.getByText("Old Name")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Edit portfolio"));
    await waitFor(() =>
      expect(screen.getByText("Edit Portfolio")).toBeInTheDocument()
    );
    const nameInput = screen.getByPlaceholderText("My Portfolio") as HTMLInputElement;
    fireEvent.change(nameInput, { target: { value: "New Name" } });
    fireEvent.click(screen.getByText("Save Changes"));
    await waitFor(() =>
      expect(mockPortfolioApi.update).toHaveBeenCalledWith("5", {
        name: "New Name",
        description: "old desc",
      })
    );
  });

  it("shows error toast when name is empty on save", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ name: "Existing" })],
    });
    renderPage();
    await waitFor(() => expect(screen.getByText("Existing")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Edit portfolio"));
    await waitFor(() =>
      expect(screen.getByText("Edit Portfolio")).toBeInTheDocument()
    );
    const nameInput = screen.getByPlaceholderText("My Portfolio") as HTMLInputElement;
    fireEvent.change(nameInput, { target: { value: "   " } });
    fireEvent.click(screen.getByText("Save Changes"));
    expect(mockToast.error).toHaveBeenCalledWith("Name is required");
    expect(mockPortfolioApi.update).not.toHaveBeenCalled();
  });

  it("updates description in edit modal", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ id: 3, name: "Fund", description: "" })],
    });
    mockPortfolioApi.update.mockResolvedValue({});
    renderPage();
    await waitFor(() => expect(screen.getByText("Fund")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Edit portfolio"));
    await waitFor(() =>
      expect(screen.getByText("Edit Portfolio")).toBeInTheDocument()
    );
    const descInput = screen.getByPlaceholderText("Optional description...") as HTMLTextAreaElement;
    fireEvent.change(descInput, { target: { value: "New description" } });
    fireEvent.click(screen.getByText("Save Changes"));
    await waitFor(() =>
      expect(mockPortfolioApi.update).toHaveBeenCalledWith("3", {
        name: "Fund",
        description: "New description",
      })
    );
  });

  it("shows error toast when update fails", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 88 })] });
    mockPortfolioApi.update.mockRejectedValue(new Error("server error"));
    renderPage();
    await waitFor(() => expect(screen.getByText("Tech Growth")).toBeInTheDocument());
    fireEvent.click(screen.getByLabelText("Edit portfolio"));
    await waitFor(() => expect(screen.getByText("Edit Portfolio")).toBeInTheDocument());
    const nameInput = screen.getByPlaceholderText("My Portfolio") as HTMLInputElement;
    fireEvent.change(nameInput, { target: { value: "Updated" } });
    fireEvent.click(screen.getByText("Save Changes"));
    await waitFor(() =>
      expect(mockToast.error).toHaveBeenCalledWith("Failed to update portfolio")
    );
  });

  // ── 16. Rebalance / Apply Strategy ────────────────────────────────────

  it("shows Apply Strategy button in expanded portfolio", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    renderPage();
    await expandPortfolio();
    expect(screen.getByText("Apply Strategy")).toBeInTheDocument();
  });

  it("opens apply strategy modal and shows loading when clicked", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 10 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    mockBrokerApi.rebalanceAnalysis.mockReturnValue(new Promise(() => {}));
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("Apply Strategy"));
    });
    await waitFor(() =>
      expect(screen.getByText(/Generating rebalance plan/)).toBeInTheDocument()
    );
  });

  it("shows 'Portfolio is already aligned' when no rebalance needed", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 10 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    mockBrokerApi.rebalanceAnalysis.mockResolvedValue({
      needs_rebalance: false,
      actions: [],
    });
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("Apply Strategy"));
    });
    await waitFor(() =>
      expect(screen.getByText("Portfolio is already aligned")).toBeInTheDocument()
    );
    expect(screen.getByText("No trades are needed at this time.")).toBeInTheDocument();
  });

  it("shows rebalance plan orders when trades are needed", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 10 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    mockBrokerApi.rebalanceAnalysis.mockResolvedValue({
      needs_rebalance: true,
      actions: [
        { symbol: "NVDA", side: "buy", quantity: 5, trade_value: 875 },
        { symbol: "GOOG", side: "sell", quantity: 3, trade_value: 420 },
      ],
    });
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("Apply Strategy"));
    });
    await waitFor(() => {
      expect(screen.getByText("NVDA")).toBeInTheDocument();
      expect(screen.getByText("BUY")).toBeInTheDocument();
      expect(screen.getByText("5.00")).toBeInTheDocument();
      expect(screen.getByText("GOOG")).toBeInTheDocument();
      expect(screen.getByText("SELL")).toBeInTheDocument();
      expect(screen.getByText("3.00")).toBeInTheDocument();
    });
  });

  it("shows error toast when rebalance analysis fails", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 10 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    mockBrokerApi.rebalanceAnalysis.mockRejectedValue(new Error("fail"));
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("Apply Strategy"));
    });
    await waitFor(() =>
      expect(mockToast.error).toHaveBeenCalledWith("Failed to generate strategy plan")
    );
  });

  it("executes batch orders and shows success toast", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 10 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    mockBrokerApi.rebalanceAnalysis.mockResolvedValue({
      needs_rebalance: true,
      actions: [{ symbol: "NVDA", side: "buy", quantity: 5, trade_value: 875 }],
    });
    mockBrokerApi.batchOrders.mockResolvedValue({});
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("Apply Strategy"));
    });
    await waitFor(() => expect(screen.getByText("Execute 1 Order")).toBeInTheDocument());
    await act(async () => {
      fireEvent.click(screen.getByText("Execute 1 Order"));
    });
    await waitFor(() =>
      expect(mockToast.success).toHaveBeenCalledWith("1 order placed successfully")
    );
  });

  it("shows error toast when batch order fails", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 10 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    mockBrokerApi.rebalanceAnalysis.mockResolvedValue({
      needs_rebalance: true,
      actions: [{ symbol: "NVDA", side: "buy", quantity: 5, trade_value: 875 }],
    });
    mockBrokerApi.batchOrders.mockRejectedValue(new Error("fail"));
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("Apply Strategy"));
    });
    await waitFor(() => expect(screen.getByText("Execute 1 Order")).toBeInTheDocument());
    await act(async () => {
      fireEvent.click(screen.getByText("Execute 1 Order"));
    });
    await waitFor(() => expect(mockToast.error).toHaveBeenCalled());
  });

  it("closes strategy modal when Cancel is clicked", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 10 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    mockBrokerApi.rebalanceAnalysis.mockResolvedValue({
      needs_rebalance: true,
      actions: [{ symbol: "NVDA", side: "buy", quantity: 5, trade_value: 875 }],
    });
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("Apply Strategy"));
    });
    await waitFor(() =>
      expect(screen.getByText("Apply Strategy – Batch Orders")).toBeInTheDocument()
    );
    fireEvent.click(screen.getByText("Cancel"));
    await waitFor(() =>
      expect(screen.queryByText("Apply Strategy – Batch Orders")).not.toBeInTheDocument()
    );
  });

  it("closes aligned strategy modal when Close is clicked", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio({ id: 10 })] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    mockBrokerApi.rebalanceAnalysis.mockResolvedValue({
      needs_rebalance: false,
      actions: [],
    });
    renderPage();
    await expandPortfolio();
    await act(async () => {
      fireEvent.click(screen.getByText("Apply Strategy"));
    });
    await waitFor(() =>
      expect(screen.getByText("Portfolio is already aligned")).toBeInTheDocument()
    );
    fireEvent.click(screen.getByText("Close"));
    await waitFor(() =>
      expect(screen.queryByText("Portfolio is already aligned")).not.toBeInTheDocument()
    );
  });

  // ── 17. Risk analysis button ──────────────────────────────────────────

  it("shows Run Risk Analysis button in expanded portfolio", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    renderPage();
    await expandPortfolio();
    expect(screen.getByText("Run Risk Analysis")).toBeInTheDocument();
    expect(screen.getByText("(5 credits)")).toBeInTheDocument();
  });

  // ── 18. Execute Trades & Add Position buttons ─────────────────────────

  it("shows Execute Trades button when positions exist", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition()],
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("Execute Trades")).toBeInTheDocument());
  });

  it("shows Add Position link in expanded portfolio", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    renderPage();
    await expandPortfolio();
    const addPosLink = screen.getByText("Add Position").closest("a");
    expect(addPosLink).toHaveAttribute("href", "/trading");
  });

  it("shows Execute Trades when portfolio has target_allocation but no positions", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ target_allocation: { AAPL: 50, MSFT: 50 } })],
    });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [] });
    renderPage();
    await expandPortfolio();
    expect(screen.getByText("Execute Trades")).toBeInTheDocument();
  });

  it("navigates to trading page with params when Execute Trades is clicked", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ id: 5, name: "Growth", capital: 10000 })],
    });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ symbol: "NVDA", market_value: 5000, weight: 0 })],
    });
    renderPage();
    await waitFor(() => expect(screen.getByText("Growth")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Growth"));
    await waitFor(() => expect(screen.getByText("Cost Basis")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByText("Execute Trades")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Execute Trades"));
    expect(mockPush).toHaveBeenCalled();
    const pushArg = mockPush.mock.calls[0][0] as string;
    expect(pushArg).toContain("/trading");
    expect(pushArg).toContain("portfolio_id=5");
  });

  // ── 19. Gain/Loss summary card — green vs red styling ─────────────────

  it("applies green class to positive total gain/loss", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ total_gain_loss: 500 })],
    });
    renderPage();
    await waitFor(() => {
      const gainEl = screen.getByText("+$500.00");
      expect(gainEl.className).toContain("text-green-500");
    });
  });

  it("applies red class to negative total gain/loss", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ total_gain_loss: -300 })],
    });
    renderPage();
    await waitFor(() => {
      const lossEl = screen.getByText("$-300.00");
      expect(lossEl.className).toContain("text-red-500");
    });
  });

  // ── 20. Multiple portfolios — shows correct count ─────────────────────

  it("displays correct portfolio count in summary card", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [
        makePortfolio({ id: 1 }),
        makePortfolio({ id: 2, name: "Fund B" }),
        makePortfolio({ id: 3, name: "Fund C" }),
      ],
    });
    renderPage();
    await waitFor(() => {
      const countTexts = screen.getAllByText("3");
      expect(countTexts.length).toBeGreaterThan(0);
    });
  });

  // ── 21. Expanded portfolio stats row ──────────────────────────────────

  it("shows cost basis, current value, gain/loss in detail stats", async () => {
    mockPortfolioApi.list.mockResolvedValue({
      portfolios: [makePortfolio({ capital: 10000, current_value: 12000, total_gain_loss: 2000 })],
    });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition(), makePosition({ symbol: "MSFT" })],
    });
    renderPage();
    await expandPortfolio();
    expect(screen.getByText("Cost Basis")).toBeInTheDocument();
    expect(screen.getByText("$10000.00")).toBeInTheDocument();
  });

  // ── 22. Analysis strengths and risks sections ─────────────────────────

  it("renders Strengths and Risks sections", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ symbol: "NVDA" })],
    });
    mockAnalysisApi.fundamental.mockResolvedValue({
      analysis: {
        pe_ratio: 50,
        strengths: ["GPU dominance"],
        risks: ["Valuation risk"],
        summary: null,
        revenue_growth: null,
        profit_margin: null,
        debt_to_equity: null,
      },
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("NVDA")).toBeInTheDocument());
    fireEvent.click(screen.getByText("NVDA"));
    await waitFor(() => {
      expect(screen.getByText("Strengths")).toBeInTheDocument();
      expect(screen.getByText("GPU dominance")).toBeInTheDocument();
      expect(screen.getByText("Risks")).toBeInTheDocument();
      expect(screen.getByText("Valuation risk")).toBeInTheDocument();
    });
  });

  // ── 23. AI Analysis summary section ───────────────────────────────────

  it("renders AI Analysis section when summary is present", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ symbol: "META" })],
    });
    mockAnalysisApi.fundamental.mockResolvedValue({
      analysis: {
        pe_ratio: 22,
        summary: "Strong social media moat",
        strengths: [],
        risks: [],
        revenue_growth: null,
        profit_margin: null,
        debt_to_equity: null,
      },
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("META")).toBeInTheDocument());
    fireEvent.click(screen.getByText("META"));
    await waitFor(() => {
      expect(screen.getByText("AI Analysis")).toBeInTheDocument();
      expect(screen.getByText("Strong social media moat")).toBeInTheDocument();
    });
  });

  // ── 24. Hint text for position click ──────────────────────────────────

  it("shows hint text about clicking positions for analysis", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({ positions: [makePosition()] });
    renderPage();
    await expandPortfolio();
    await waitFor(() =>
      expect(
        screen.getByText("Click on a position to view detailed analysis")
      ).toBeInTheDocument()
    );
  });

  // ── 25. N/A values in analysis ────────────────────────────────────────

  it("shows N/A for missing analysis metrics", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ symbol: "ZZZZ" })],
    });
    mockAnalysisApi.fundamental.mockResolvedValue({
      analysis: {
        pe_ratio: null,
        revenue_growth: null,
        profit_margin: null,
        debt_to_equity: null,
        summary: null,
        strengths: [],
        risks: [],
      },
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("ZZZZ")).toBeInTheDocument());
    fireEvent.click(screen.getByText("ZZZZ"));
    await waitFor(() => {
      const naTexts = screen.getAllByText("N/A");
      expect(naTexts.length).toBe(4);
    });
  });

  // ── 26. Analysis stat labels ──────────────────────────────────────────

  it("renders P/E Ratio, Revenue Growth, Profit Margin, Debt/Equity labels", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    mockPortfolioApi.positions.mockResolvedValue({
      positions: [makePosition({ symbol: "AMZN" })],
    });
    mockAnalysisApi.fundamental.mockResolvedValue({
      analysis: {
        pe_ratio: 60,
        revenue_growth: 0.2,
        profit_margin: 0.08,
        debt_to_equity: 1.5,
        summary: null,
        strengths: [],
        risks: [],
      },
    });
    renderPage();
    await expandPortfolio();
    await waitFor(() => expect(screen.getByText("AMZN")).toBeInTheDocument());
    fireEvent.click(screen.getByText("AMZN"));
    await waitFor(() => {
      expect(screen.getByText("P/E Ratio")).toBeInTheDocument();
      expect(screen.getByText("Revenue Growth")).toBeInTheDocument();
      expect(screen.getByText("Profit Margin")).toBeInTheDocument();
      expect(screen.getByText("Debt/Equity")).toBeInTheDocument();
    });
  });

  // ── 27. Value and Return labels ───────────────────────────────────────

  it("shows Value and Return labels in portfolio card", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [makePortfolio()] });
    renderPage();
    await waitFor(() => {
      expect(screen.getAllByText("Value").length).toBeGreaterThan(0);
      expect(screen.getAllByText("Return").length).toBeGreaterThan(0);
    });
  });
});
