/**
 * Comprehensive tests for the Options page.
 *
 * Covers: rendering, ticker search, quote loading/error states,
 * pricing calculator (call/put toggle, form inputs, calculate mutation, results),
 * strategy builder (type select, form inputs, analyze mutation, results),
 * greeks explanation section, strategies table, disclaimer,
 * live-quote effect branches (price > 0, price === 0, toast.error).
 */
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { toast } from "sonner";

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
  usePathname: () => "/options",
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

// ── API mocks ──────────────────────────────────────────────────────────

const mockOptionsApi = {
  price: jest.fn().mockResolvedValue({
    theoretical_price: 5.25,
    option_price: 5.25,
    intrinsic_value: 2.0,
    time_value: 3.25,
    greeks: { delta: 0.55, gamma: 0.04, theta: -0.02, vega: 0.15, rho: 0.01 },
  }),
  analyzeStrategy: jest.fn().mockResolvedValue({
    max_profit: 500,
    max_loss: -200,
    cost: 150,
    risk_reward_ratio: 2.5,
    breakeven_points: [105, 115],
  }),
  strategies: jest.fn().mockResolvedValue({
    strategies: [
      { type: "long_call", name: "Long Call", legs: 1, outlook: "Bullish", risk: "Premium", reward: "Unlimited" },
      { type: "long_put", name: "Long Put", legs: 1, outlook: "Bearish", risk: "Premium", reward: "Strike - Premium" },
    ],
  }),
  greeksExplain: jest.fn().mockResolvedValue({
    greeks: [
      { name: "Delta", symbol: "Δ", description: "Rate of change", range: "-1 to 1" },
      { name: "Gamma", symbol: "Γ", description: "Rate of delta change", range: "0 to ∞" },
    ],
  }),
};

const mockMarketApi = {
  quote: jest.fn().mockResolvedValue({ price: 150.0, change: 2.5, change_percent: 1.7 }),
};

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
  optionsApi: mockOptionsApi,
  marketApi: mockMarketApi,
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

jest.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: any) => <div>{children}</div>,
  LineChart: ({ children }: any) => <div>{children}</div>,
  Line: () => <div />,
  XAxis: () => <div />,
  YAxis: () => <div />,
  CartesianGrid: () => <div />,
  Tooltip: () => <div />,
  Legend: () => <div />,
}));

// Mock child components
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: any) => <div data-testid="auth-guard">{children}</div>,
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

jest.mock("@/components/TickerSearch", () => ({
  TickerSearch: ({ onSelect, selectedSymbol }: any) => {
    return (
      <div data-testid="ticker-search">
        {selectedSymbol && <span data-testid="selected-symbol">{selectedSymbol}</span>}
        <button data-testid="select-aapl" onClick={() => onSelect("AAPL")}>
          Select AAPL
        </button>
      </div>
    );
  },
}));

import OptionsPage from "../page";

function createQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderPage() {
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <OptionsPage />
    </QueryClientProvider>
  );
}

// ── Tests ──────────────────────────────────────────────────────────────

describe("OptionsPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockMarketApi.quote.mockResolvedValue({ price: 150.0, change: 2.5, change_percent: 1.7 });
    mockOptionsApi.price.mockResolvedValue({
      theoretical_price: 5.25,
      option_price: 5.25,
      intrinsic_value: 2.0,
      time_value: 3.25,
      greeks: { delta: 0.55, gamma: 0.04, theta: -0.02, vega: 0.15, rho: 0.01 },
    });
    mockOptionsApi.analyzeStrategy.mockResolvedValue({
      max_profit: 500,
      max_loss: -200,
      cost: 150,
      risk_reward_ratio: 2.5,
      breakeven_points: [105, 115],
    });
  });

  // ─── Rendering ───
  it("renders AuthGuard and AuthenticatedLayout wrappers", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders the header with title and navigation link", () => {
    renderPage();
    expect(screen.getByText("options_page.title")).toBeInTheDocument();
    expect(screen.getByText("Strategy Investor")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Strategy Investor/i })).toHaveAttribute("href", "/dashboard");
  });

  it("renders the AI Professor button", () => {
    renderPage();
    expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
  });

  it("renders the ticker search component", () => {
    renderPage();
    expect(screen.getByTestId("ticker-search")).toBeInTheDocument();
  });

  // ─── Pricing Calculator Section ───
  it("renders the pricing calculator heading", () => {
    renderPage();
    expect(screen.getByText("Options Pricing Calculator")).toBeInTheDocument();
    expect(screen.getByText("Black-Scholes model with Greeks")).toBeInTheDocument();
  });

  it("renders Call and Put toggle buttons with correct initial aria-pressed", () => {
    renderPage();
    const callBtn = screen.getByRole("button", { name: "Call" });
    const putBtn = screen.getByRole("button", { name: "Put" });
    expect(callBtn).toHaveAttribute("aria-pressed", "true");
    expect(putBtn).toHaveAttribute("aria-pressed", "false");
  });

  it("toggles option type from Call to Put", () => {
    renderPage();
    const putBtn = screen.getByRole("button", { name: "Put" });
    fireEvent.click(putBtn);
    expect(putBtn).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Call" })).toHaveAttribute("aria-pressed", "false");
  });

  it("toggles option type back from Put to Call", () => {
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Put" }));
    fireEvent.click(screen.getByRole("button", { name: "Call" }));
    expect(screen.getByRole("button", { name: "Call" })).toHaveAttribute("aria-pressed", "true");
  });

  it("renders pricing calculator form inputs and helper text", () => {
    renderPage();
    expect(screen.getByText(/Stock Price/)).toBeInTheDocument();
    expect(screen.getByText("Current market price of the underlying stock")).toBeInTheDocument();
    expect(screen.getByText(/Strike Price/)).toBeInTheDocument();
    expect(screen.getByText("Price at which the option can be exercised")).toBeInTheDocument();
    expect(screen.getAllByText("Days to Expiry").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Calendar days until the option contract expires")).toBeInTheDocument();
    expect(screen.getByText(/Implied Volatility/)).toBeInTheDocument();
  });

  it("renders the Calculate Price button", () => {
    renderPage();
    expect(screen.getByRole("button", { name: "Calculate Price" })).toBeInTheDocument();
  });

  it("calls optionsApi.price when Calculate Price is clicked", async () => {
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Calculate Price" }));
    await waitFor(() => {
      expect(mockOptionsApi.price).toHaveBeenCalledTimes(1);
    });
  });

  it("shows pricing results after successful calculation", async () => {
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Calculate Price" }));
    await waitFor(() => {
      expect(screen.getByText("Theoretical Price")).toBeInTheDocument();
    });
    expect(screen.getByText("$5.25")).toBeInTheDocument();
    expect(screen.getByText("Intrinsic Value")).toBeInTheDocument();
    expect(screen.getByText("Time Value")).toBeInTheDocument();
    expect(screen.getByText("$2.00")).toBeInTheDocument();
    expect(screen.getByText("$3.25")).toBeInTheDocument();
  });

  it("shows Greeks values in pricing results", async () => {
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Calculate Price" }));
    await waitFor(() => {
      expect(screen.getByText("Greeks")).toBeInTheDocument();
    });
    expect(screen.getByText("0.550")).toBeInTheDocument();
    expect(screen.getByText("0.0400")).toBeInTheDocument();
    expect(screen.getByText("-0.0200")).toBeInTheDocument();
    expect(screen.getByText("0.1500")).toBeInTheDocument();
    expect(screen.getByText("0.0100")).toBeInTheDocument();
  });

  it("shows toast.error when price mutation fails", async () => {
    mockOptionsApi.price.mockRejectedValueOnce(new Error("fail"));
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Calculate Price" }));
    await waitFor(() => {
      expect(toast.error).toHaveBeenCalledWith("Failed to calculate option price");
    });
  });

  // ─── Strategy Builder Section ───
  it("renders strategy builder heading", () => {
    renderPage();
    expect(screen.getByText("Strategy Builder")).toBeInTheDocument();
    expect(screen.getByText("Build and analyze options strategies")).toBeInTheDocument();
  });

  it("renders strategy type select with all options", () => {
    renderPage();
    const options = screen.getAllByRole("option");
    const labels = options.map((o) => o.textContent);
    expect(labels).toContain("Long Call");
    expect(labels).toContain("Long Put");
    expect(labels).toContain("Covered Call");
    expect(labels).toContain("Protective Put");
    expect(labels).toContain("Bull Call Spread");
    expect(labels).toContain("Bear Put Spread");
    expect(labels).toContain("Long Straddle");
    expect(labels).toContain("Iron Condor");
  });

  it("renders symbol display as '—' when no ticker selected", () => {
    renderPage();
    expect(screen.getByText("—")).toBeInTheDocument();
    expect(screen.getByText("← Search a ticker above")).toBeInTheDocument();
  });

  it("hides '← Search a ticker above' prompt after selecting a ticker", async () => {
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.queryByText("← Search a ticker above")).not.toBeInTheDocument();
    });
  });

  it("disables Analyze button when no symbol is selected", () => {
    renderPage();
    expect(screen.getByRole("button", { name: "Analyze Strategy" })).toBeDisabled();
  });

  it("enables Analyze button after selecting a symbol", async () => {
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Analyze Strategy" })).not.toBeDisabled();
    });
  });

  it("calls optionsApi.analyzeStrategy when Analyze Strategy is clicked", async () => {
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Analyze Strategy" })).not.toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "Analyze Strategy" }));
    await waitFor(() => {
      expect(mockOptionsApi.analyzeStrategy).toHaveBeenCalled();
    });
  });

  it("shows strategy analysis results (max profit, max loss, cost, risk/reward)", async () => {
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Analyze Strategy" })).not.toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "Analyze Strategy" }));
    await waitFor(() => {
      expect(screen.getByText("Max Profit")).toBeInTheDocument();
    });
    expect(screen.getByText("$500.00")).toBeInTheDocument();
    expect(screen.getByText("Max Loss")).toBeInTheDocument();
    expect(screen.getByText("$200.00")).toBeInTheDocument();
    expect(screen.getByText("Strategy Cost")).toBeInTheDocument();
    expect(screen.getAllByText(/\$150\.00/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/debit/)).toBeInTheDocument();
    expect(screen.getByText("Risk/Reward")).toBeInTheDocument();
    expect(screen.getByText("2.50:1")).toBeInTheDocument();
  });

  it("shows breakeven points in analysis results", async () => {
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Analyze Strategy" })).not.toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "Analyze Strategy" }));
    await waitFor(() => {
      expect(screen.getByText("Breakeven Points")).toBeInTheDocument();
    });
    expect(screen.getByText("$105.00 / $115.00")).toBeInTheDocument();
  });

  it("shows credit label when strategy cost is negative", async () => {
    mockOptionsApi.analyzeStrategy.mockResolvedValueOnce({
      max_profit: 100,
      max_loss: -50,
      cost: -25,
      risk_reward_ratio: 2.0,
      breakeven_points: [],
    });
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Analyze Strategy" })).not.toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "Analyze Strategy" }));
    await waitFor(() => {
      expect(screen.getByText(/\(credit\)/)).toBeInTheDocument();
    });
  });

  it("shows string max_profit/max_loss when they are not numbers", async () => {
    mockOptionsApi.analyzeStrategy.mockResolvedValueOnce({
      max_profit: "Unlimited",
      max_loss: "Premium paid",
      cost: 100,
      risk_reward_ratio: 0,
      breakeven_points: [],
    });
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Analyze Strategy" })).not.toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "Analyze Strategy" }));
    await waitFor(() => {
      expect(screen.getByText("Unlimited")).toBeInTheDocument();
    });
    expect(screen.getByText("Premium paid")).toBeInTheDocument();
  });

  it("hides breakeven section when breakeven_points is empty", async () => {
    mockOptionsApi.analyzeStrategy.mockResolvedValueOnce({
      max_profit: 100,
      max_loss: -50,
      cost: 50,
      risk_reward_ratio: 2.0,
      breakeven_points: [],
    });
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Analyze Strategy" })).not.toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "Analyze Strategy" }));
    await waitFor(() => {
      expect(screen.getByText("Max Profit")).toBeInTheDocument();
    });
    expect(screen.queryByText("Breakeven Points")).not.toBeInTheDocument();
  });

  it("shows toast.error when analyze mutation fails", async () => {
    mockOptionsApi.analyzeStrategy.mockRejectedValueOnce(new Error("fail"));
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Analyze Strategy" })).not.toBeDisabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "Analyze Strategy" }));
    await waitFor(() => {
      expect(toast.error).toHaveBeenCalledWith("Failed to analyze strategy");
    });
  });

  // ─── Ticker Selection / Live Quote ───
  it("shows live price and positive change when ticker is selected", async () => {
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getAllByText("AAPL").length).toBeGreaterThanOrEqual(2);
    });
    await waitFor(() => {
      expect(screen.getAllByText("$150.00").length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText(/\+2\.50/)).toBeInTheDocument();
    expect(screen.getByText(/\+1\.70%/)).toBeInTheDocument();
  });

  it("shows 'Prices auto-filled below' hint when ticker is selected", async () => {
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByText("Prices auto-filled below")).toBeInTheDocument();
    });
  });

  it("shows 'Quote unavailable' when quote has no price", async () => {
    mockMarketApi.quote.mockResolvedValueOnce({ price: null, change: null });
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByText("Quote unavailable")).toBeInTheDocument();
    });
  });

  it("shows toast.error when returned price is 0 (unable to fetch)", async () => {
    mockMarketApi.quote.mockResolvedValueOnce({ price: 0, change: 0 });
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(toast.error).toHaveBeenCalledWith(
        "Could not fetch live price for AAPL. Enter price manually."
      );
    });
  });

  it("shows negative change in the quote info", async () => {
    mockMarketApi.quote.mockResolvedValueOnce({ price: 145, change: -3.0, change_percent: -2.0 });
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByText(/-3\.00/)).toBeInTheDocument();
    });
    expect(screen.getByText(/-2\.00%/)).toBeInTheDocument();
  });

  it("updates stock price label with symbol name when ticker selected", async () => {
    renderPage();
    await act(async () => {
      fireEvent.click(screen.getByTestId("select-aapl"));
    });
    await waitFor(() => {
      expect(screen.getByText(/— AAPL live/)).toBeInTheDocument();
    });
  });

  // ─── Greeks Explanation Section ───
  it("renders the Greeks explanation section when data is available", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Understanding the Greeks")).toBeInTheDocument();
    });
    expect(screen.getByText("Δ")).toBeInTheDocument();
    expect(screen.getByText("Γ")).toBeInTheDocument();
    expect(screen.getByText("Rate of change")).toBeInTheDocument();
    expect(screen.getByText("-1 to 1")).toBeInTheDocument();
  });

  it("does not render Greeks section when greeksExplain returns no data", async () => {
    mockOptionsApi.greeksExplain.mockResolvedValueOnce(null);
    renderPage();
    // We wait a tick to ensure the query resolves
    await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
    expect(screen.queryByText("Understanding the Greeks")).not.toBeInTheDocument();
  });

  // ─── Strategies Table ───
  it("renders the available strategies table with rows", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Available Strategies")).toBeInTheDocument();
    });
    expect(screen.getByText("Bullish")).toBeInTheDocument();
    expect(screen.getByText("Bearish")).toBeInTheDocument();
  });

  it("renders table column headers", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Strategy")).toBeInTheDocument();
    });
    expect(screen.getByText("Legs")).toBeInTheDocument();
    expect(screen.getByText("Outlook")).toBeInTheDocument();
    expect(screen.getByText("Max Risk")).toBeInTheDocument();
    expect(screen.getByText("Max Reward")).toBeInTheDocument();
  });

  it("does not render strategies table when strategies API returns null", async () => {
    mockOptionsApi.strategies.mockResolvedValueOnce(null);
    renderPage();
    await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
    expect(screen.queryByText("Available Strategies")).not.toBeInTheDocument();
  });

  // ─── Disclaimer ───
  it("renders the disclaimer text", () => {
    renderPage();
    expect(screen.getByText(/Options trading involves significant risk[\s\S]*Black-Scholes model/)).toBeInTheDocument();
  });

  // ─── Form interactions ───
  it("updates stock price input value on change", () => {
    renderPage();
    const inputs = screen.getAllByRole("spinbutton") as HTMLInputElement[];
    const stockPriceInput = inputs.find((i) => i.value === "100");
    expect(stockPriceInput).toBeDefined();
    fireEvent.change(stockPriceInput!, { target: { value: "200" } });
    expect(stockPriceInput!.value).toBe("200");
  });

  it("changes strategy type via select dropdown", () => {
    renderPage();
    const selects = screen.getAllByRole("combobox");
    const strategySelect = selects[0]!;
    fireEvent.change(strategySelect, { target: { value: "iron_condor" } });
    expect((strategySelect as HTMLSelectElement).value).toBe("iron_condor");
  });

  it("updates volatility slider", () => {
    renderPage();
    const slider = screen.getByRole("slider");
    fireEvent.change(slider, { target: { value: "0.50" } });
    expect(Number((slider as HTMLInputElement).value)).toBe(0.5);
  });
});
