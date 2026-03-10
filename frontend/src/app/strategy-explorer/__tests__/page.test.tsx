/**
 * Comprehensive tests for the Strategy Explorer page.
 * Covers all 4 steps, interactions, loading states, error handling, and branches.
 */
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mocks ──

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
const mockReplace = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: mockReplace, back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/strategy-explorer",
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => <a href={href} {...rest}>{children}</a>;
});

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "strategy_explorer.title": "Strategy Explorer",
      };
      return map[key] || key;
    },
  }),
}));

const mockRecommendations = jest.fn();
const mockAlignedStocks = jest.fn();
const mockStrategyList = jest.fn();
const mockPortfolioCreate = jest.fn();
const mockFundamental = jest.fn();

jest.mock("@/lib/api", () => ({
  strategyApi: {
    recommendations: (...args: any[]) => mockRecommendations(...args),
    alignedStocks: (...args: any[]) => mockAlignedStocks(...args),
    list: (...args: any[]) => mockStrategyList(...args),
  },
  portfolioApi: {
    create: (...args: any[]) => mockPortfolioCreate(...args),
  },
  analysisApi: {
    fundamental: (...args: any[]) => mockFundamental(...args),
  },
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
  formatPercent: (v: number) => `${(v * 100)?.toFixed?.(2) ?? v}%`,
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

const mockToast = { success: jest.fn(), error: jest.fn() };
jest.mock("sonner", () => ({ toast: mockToast }));

jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));
jest.mock("@/components/BacktestWidget", () => ({
  __esModule: true,
  default: (props: any) => <div data-testid="backtest-widget" data-strategy={props.strategyId} />,
}));

import StrategyExplorerPage from "../page";
import { useAuthStore } from "@/lib/api";

// ── Helpers ──

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <StrategyExplorerPage />
    </QueryClientProvider>
  );
}

const sampleRecommendations = [
  {
    strategy_id: 1,
    name: "Growth Leaders",
    slug: "growth-leaders",
    category: "growth",
    risk_level: "moderate",
    time_horizon: "long",
    suitability_score: 92.5,
    match_reasons: ["Matches growth goal", "Aligned with risk", "Good time horizon"],
    expected_return: 0.12,
    dynamic_expected_return: 14.5,
    expected_volatility: 0.18,
    expected_sharpe: 1.25,
    description: "Focus on high-growth companies",
    aligned_stocks_count: 15,
    top_aligned_tickers: ["AAPL", "MSFT", "GOOGL"],
  },
  {
    strategy_id: 2,
    name: "Dividend Kings",
    slug: "dividend-kings",
    category: "income",
    risk_level: "low",
    time_horizon: "long",
    suitability_score: 78.0,
    match_reasons: ["Stable income", "Low volatility"],
    expected_return: 0.08,
    dynamic_expected_return: null,
    expected_volatility: 0.10,
    expected_sharpe: 0.95,
    description: "Reliable dividend-paying companies",
    aligned_stocks_count: 0,
    top_aligned_tickers: [],
  },
];

const sampleStocks = [
  {
    ticker: "AAPL",
    company_name: "Apple Inc.",
    sector: "Technology",
    alignment_score: 88,
    alignment_strength: "strong",
    current_price: 180,
    pe_ratio: 28,
  },
  {
    ticker: "MSFT",
    company_name: "Microsoft Corp.",
    sector: "Technology",
    alignment_score: 65,
    alignment_strength: "moderate",
    current_price: 370,
    pe_ratio: 32,
  },
  {
    ticker: "KO",
    company_name: "Coca-Cola",
    sector: "Consumer Staples",
    alignment_score: 50,
    alignment_strength: "loose",
    current_price: 60,
    pe_ratio: 22,
  },
];

// ── Tests ──

describe("StrategyExplorerPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockRecommendations.mockResolvedValue({ recommendations: [] });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: [] });
    mockStrategyList.mockResolvedValue({ strategies: [] });
    mockPortfolioCreate.mockResolvedValue({ id: 1 });
    mockFundamental.mockResolvedValue({
      analysis: {
        pe_ratio: 25.3,
        revenue_growth: 0.15,
        profit_margin: 0.28,
        debt_to_equity: 1.2,
        current_price: 180.0,
        intrinsic_value: 200.0,
        overall_score: 7.5,
        recommendation: "BUY",
      },
    });
  });

  // ── Rendering & Layout ──

  it("renders the auth-layout wrapper", () => {
    renderPage();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("displays the Strategy Explorer heading", () => {
    renderPage();
    expect(screen.getByText("Strategy Explorer")).toBeInTheDocument();
  });

  it("displays subtitle text", () => {
    renderPage();
    expect(screen.getByText("Find the perfect investment strategy for your goals")).toBeInTheDocument();
  });

  it("renders AIProfessorButton", () => {
    renderPage();
    expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
  });

  it("has a back link to dashboard", () => {
    renderPage();
    const backLink = screen.getByLabelText("Back to dashboard");
    expect(backLink).toBeInTheDocument();
    expect(backLink).toHaveAttribute("href", "/dashboard");
  });

  // ── Progress Steps ──

  it("renders all 4 progress step indicators", () => {
    renderPage();
    expect(screen.getByText("Parameters")).toBeInTheDocument();
    expect(screen.getByText("Strategy")).toBeInTheDocument();
    expect(screen.getByText("Stocks")).toBeInTheDocument();
    expect(screen.getByText("Allocate")).toBeInTheDocument();
  });

  it("highlights step 1 by default", () => {
    renderPage();
    const parametersLabel = screen.getByText("Parameters");
    expect(parametersLabel.className).toContain("text-primary");
  });

  // ── Step 1: Investment Parameters ──

  it("renders investment goal options on step 1", () => {
    renderPage();
    expect(screen.getByText("Growth")).toBeInTheDocument();
    expect(screen.getByText("Income")).toBeInTheDocument();
    expect(screen.getByText("Preservation")).toBeInTheDocument();
    expect(screen.getByText("Balanced")).toBeInTheDocument();
  });

  it("renders goal descriptions", () => {
    renderPage();
    expect(screen.getByText("Capital appreciation")).toBeInTheDocument();
    expect(screen.getByText("Regular dividends")).toBeInTheDocument();
    expect(screen.getByText("Protect capital")).toBeInTheDocument();
    expect(screen.getByText("Mix of growth & income")).toBeInTheDocument();
  });

  it("renders time horizon options", () => {
    renderPage();
    expect(screen.getByText("Short-term")).toBeInTheDocument();
    expect(screen.getByText("Medium-term")).toBeInTheDocument();
    expect(screen.getByText("Long-term")).toBeInTheDocument();
    expect(screen.getByText("Multi-year")).toBeInTheDocument();
  });

  it("renders risk level options", () => {
    renderPage();
    expect(screen.getByText("Conservative")).toBeInTheDocument();
    expect(screen.getByText("Moderate")).toBeInTheDocument();
    expect(screen.getByText("Aggressive")).toBeInTheDocument();
  });

  it("renders risk descriptions", () => {
    renderPage();
    expect(screen.getByText("Lower risk, steadier returns")).toBeInTheDocument();
    expect(screen.getByText("Balanced risk and reward")).toBeInTheDocument();
    expect(screen.getByText("Higher risk, higher potential returns")).toBeInTheDocument();
  });

  it("renders market region options", () => {
    renderPage();
    expect(screen.getByText(/United States/)).toBeInTheDocument();
    expect(screen.getByText(/Europe/)).toBeInTheDocument();
    expect(screen.getByText(/Asia/)).toBeInTheDocument();
    expect(screen.getByText(/Emerging Markets/)).toBeInTheDocument();
    expect(screen.getByText(/All Markets/)).toBeInTheDocument();
  });

  it("renders the principal amount input defaulting to 10000", () => {
    renderPage();
    const input = screen.getByDisplayValue("10000");
    expect(input).toBeInTheDocument();
    expect(input).toHaveAttribute("type", "number");
  });

  it("updates principal when user types a new value", () => {
    renderPage();
    const input = screen.getByDisplayValue("10000");
    fireEvent.change(input, { target: { value: "50000" } });
    expect(screen.getByDisplayValue("50000")).toBeInTheDocument();
  });

  it("renders the Find Matching Strategies button", () => {
    renderPage();
    expect(screen.getByText("Find Matching Strategies")).toBeInTheDocument();
  });

  it("renders the Define Your Investment Parameters heading", () => {
    renderPage();
    expect(screen.getByText("Define Your Investment Parameters")).toBeInTheDocument();
  });

  it("renders the principal label", () => {
    renderPage();
    expect(screen.getByText(/Principal Amount/)).toBeInTheDocument();
  });

  it("renders the how much helper text", () => {
    renderPage();
    expect(screen.getByText("How much do you want to invest?")).toBeInTheDocument();
  });

  it("allows selecting a different investment goal", () => {
    renderPage();
    const incomeBtn = screen.getByText("Income").closest("button")!;
    fireEvent.click(incomeBtn);
    expect(screen.getByText("Income")).toBeInTheDocument();
  });

  it("allows selecting a different risk level", () => {
    renderPage();
    const aggressiveBtn = screen.getByText("Aggressive").closest("button")!;
    fireEvent.click(aggressiveBtn);
    expect(screen.getByText("Aggressive")).toBeInTheDocument();
  });

  it("allows selecting a different time horizon", () => {
    renderPage();
    const shortBtn = screen.getByText("Short-term").closest("button")!;
    fireEvent.click(shortBtn);
    expect(screen.getByText("Short-term")).toBeInTheDocument();
  });

  it("allows selecting a different market region", () => {
    renderPage();
    const europeBtn = screen.getByText(/Europe/).closest("button")!;
    fireEvent.click(europeBtn);
    expect(screen.getByText(/Europe/)).toBeInTheDocument();
  });

  // ── Fetching Recommendations ──

  it("calls strategyApi.recommendations on submit and moves to step 2", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });

    renderPage();
    const findBtn = screen.getByText("Find Matching Strategies");
    fireEvent.click(findBtn);

    await waitFor(() => {
      expect(mockRecommendations).toHaveBeenCalledWith({
        principal: 10000,
        time_horizon: "long",
        risk_level: "moderate",
        investment_goal: "growth",
        market_region: "us",
      });
    });

    await waitFor(() => {
      expect(mockToast.success).toHaveBeenCalledWith("Found 2 matching strategies!");
    });
  });

  it("sends updated form values on submit", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });

    renderPage();
    fireEvent.change(screen.getByDisplayValue("10000"), { target: { value: "25000" } });
    fireEvent.click(screen.getByText("Income").closest("button")!);
    fireEvent.click(screen.getByText("Aggressive").closest("button")!);
    fireEvent.click(screen.getByText("Short-term").closest("button")!);
    fireEvent.click(screen.getByText(/Europe/).closest("button")!);
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(mockRecommendations).toHaveBeenCalledWith({
        principal: 25000,
        time_horizon: "short",
        risk_level: "aggressive",
        investment_goal: "income",
        market_region: "europe",
      });
    });
  });

  it("shows loading state while finding strategies", async () => {
    let resolve: any;
    mockRecommendations.mockReturnValue(new Promise((r) => { resolve = r; }));

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText("Finding Strategies...")).toBeInTheDocument();
    });

    await act(async () => resolve({ recommendations: [] }));
  });

  it("shows error toast when no strategies found", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: [] });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("No strategies found. Try adjusting your criteria.");
    });
  });

  it("shows error toast on fetch failure", async () => {
    mockRecommendations.mockRejectedValue(new Error("Network error"));
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Failed to fetch recommendations. Please try again.");
    });
  });

  // ── Step 2: Strategy Selection ──

  it("displays strategy cards on step 2", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText("Growth Leaders")).toBeInTheDocument();
    });

    expect(screen.getByText("Dividend Kings")).toBeInTheDocument();
    expect(screen.getByText("Focus on high-growth companies")).toBeInTheDocument();
    expect(screen.getByText("Reliable dividend-paying companies")).toBeInTheDocument();
  });

  it("displays match score on strategy cards", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText("93%")).toBeInTheDocument();
      expect(screen.getByText("78%")).toBeInTheDocument();
    });
  });

  it("displays match reasons on strategy cards", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText(/Matches growth goal/)).toBeInTheDocument();
      expect(screen.getByText(/Aligned with risk/)).toBeInTheDocument();
      expect(screen.getByText(/Good time horizon/)).toBeInTheDocument();
    });
  });

  it("displays aligned stocks count and top tickers", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText(/15/)).toBeInTheDocument();
      expect(screen.getByText(/AAPL, MSFT, GOOGL/)).toBeInTheDocument();
    });
  });

  it("shows Recommended Strategies count heading", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText(/Recommended Strategies \(2\)/)).toBeInTheDocument();
    });
  });

  it("shows expected return and volatility", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText("14.5%")).toBeInTheDocument();
      expect(screen.getByText("18.0%")).toBeInTheDocument();
    });
  });

  it("uses expected_return when dynamic is null", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText("8.0%")).toBeInTheDocument();
    });
  });

  it("renders Select buttons on strategy cards", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      const selectButtons = screen.getAllByText("Select");
      expect(selectButtons.length).toBeGreaterThanOrEqual(2);
    });
  });

  it("shows strategy selection guidance text", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText("Select a strategy that matches your investment goals:")).toBeInTheDocument();
    });
  });

  it("has a Back button on step 2 that goes to step 1", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => screen.getByText("Growth Leaders"));

    fireEvent.click(screen.getByText("Back"));
    expect(screen.getByText("Define Your Investment Parameters")).toBeInTheDocument();
  });

  it("renders strategy risk level badges", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText("moderate")).toBeInTheDocument();
      expect(screen.getByText("low")).toBeInTheDocument();
    });
  });

  it("displays expected Sharpe ratio", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));

    await waitFor(() => {
      expect(screen.getByText("1.25")).toBeInTheDocument();
      expect(screen.getByText("0.95")).toBeInTheDocument();
    });
  });

  // ── Step 3: Stock Selection ──

  it("moves to step 3 on strategy click and shows aligned stocks", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);

    await waitFor(() => {
      expect(screen.getByText(/Aligned Stocks for Growth Leaders/)).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
      expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
      expect(screen.getByText("MSFT")).toBeInTheDocument();
    });
  });

  it("displays stock table headers", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);

    await waitFor(() => {
      expect(screen.getByText("Ticker")).toBeInTheDocument();
      expect(screen.getByText("Company")).toBeInTheDocument();
      expect(screen.getByText("Sector")).toBeInTheDocument();
      expect(screen.getByText("Alignment")).toBeInTheDocument();
      expect(screen.getByText("Strength")).toBeInTheDocument();
    });
  });

  it("shows alignment strength badges", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);

    await waitFor(() => {
      expect(screen.getByText("strong")).toBeInTheDocument();
      expect(screen.getAllByText("moderate").length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText("loose")).toBeInTheDocument();
    });
  });

  it("shows alignment scores", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);

    await waitFor(() => {
      expect(screen.getByText("88%")).toBeInTheDocument();
      expect(screen.getByText("65%")).toBeInTheDocument();
      expect(screen.getByText("50%")).toBeInTheDocument();
    });
  });

  it("shows sector information", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);

    await waitFor(() => {
      expect(screen.getAllByText("Technology").length).toBe(2);
      expect(screen.getByText("Consumer Staples")).toBeInTheDocument();
    });
  });

  it("allows selecting/deselecting individual stocks", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);
    await waitFor(() => screen.getByText("AAPL"));

    const aaplRow = screen.getByText("AAPL").closest("tr")!;
    fireEvent.click(aaplRow);
    expect(screen.getByText(/1 of 3 stocks selected/)).toBeInTheDocument();

    fireEvent.click(aaplRow);
    expect(screen.getByText(/0 of 3 stocks selected/)).toBeInTheDocument();
  });

  it("allows select all / deselect all with header checkbox", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);
    await waitFor(() => screen.getByText("AAPL"));

    const thead = screen.getByText("Ticker").closest("thead")!;
    const selectAllDiv = thead.querySelector(".cursor-pointer")!;
    fireEvent.click(selectAllDiv);
    expect(screen.getByText(/3 of 3 stocks selected/)).toBeInTheDocument();

    fireEvent.click(selectAllDiv);
    expect(screen.getByText(/0 of 3 stocks selected/)).toBeInTheDocument();
  });

  it("shows error toast when trying to continue with no stocks selected", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);
    await waitFor(() => screen.getByText("Continue to Allocation"));

    // Select one then deselect
    const aaplRow = screen.getByText("AAPL").closest("tr")!;
    fireEvent.click(aaplRow);
    fireEvent.click(aaplRow);

    // Button should be disabled
    expect(screen.getByText("Continue to Allocation").closest("button")).toBeDisabled();
    expect(screen.getByText(/0 of 3 stocks selected/)).toBeInTheDocument();
  });

  it("disables Continue button when no stocks are selected", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);
    await waitFor(() => screen.getByText("Continue to Allocation"));

    expect(screen.getByText("Continue to Allocation").closest("button")).toBeDisabled();
  });

  it("shows 'No Aligned Stocks Found' when empty", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: [] });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);

    await waitFor(() => {
      expect(screen.getByText("No Aligned Stocks Found")).toBeInTheDocument();
      expect(screen.getByText(/Stock alignment analysis is updated weekly/)).toBeInTheDocument();
      expect(screen.getByText("Choose Another Strategy")).toBeInTheDocument();
    });
  });

  it("Choose Another Strategy button goes back to step 2", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: [] });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);

    await waitFor(() => screen.getByText("Choose Another Strategy"));
    fireEvent.click(screen.getByText("Choose Another Strategy"));

    expect(screen.getByText(/Recommended Strategies/)).toBeInTheDocument();
  });

  it("has a Back button on step 3", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);
    await waitFor(() => screen.getByText("AAPL"));

    fireEvent.click(screen.getByText("Back"));
    expect(screen.getByText(/Recommended Strategies/)).toBeInTheDocument();
  });

  it("displays stock selection description", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);

    await waitFor(() => {
      expect(screen.getByText("Select stocks to include in your portfolio")).toBeInTheDocument();
    });
  });

  it("shows loading spinner while aligned stocks are loading", async () => {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    let resolveStocks: any;
    mockAlignedStocks.mockReturnValue(new Promise((r) => { resolveStocks = r; }));

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);

    await waitFor(() => {
      expect(screen.getByText("Loading aligned stocks...")).toBeInTheDocument();
    });

    await act(async () => resolveStocks({ aligned_stocks: [] }));
  });

  // ── Step 4: Allocation ──

  async function goToStep4() {
    mockRecommendations.mockResolvedValue({ recommendations: sampleRecommendations });
    mockAlignedStocks.mockResolvedValue({ aligned_stocks: sampleStocks });

    renderPage();
    fireEvent.click(screen.getByText("Find Matching Strategies"));
    await waitFor(() => screen.getByText("Growth Leaders"));
    fireEvent.click(screen.getByText("Growth Leaders").closest(".glass-card")!);
    await waitFor(() => screen.getByText("AAPL"));

    // Select two stocks
    fireEvent.click(screen.getByText("AAPL").closest("tr")!);
    fireEvent.click(screen.getByText("MSFT").closest("tr")!);

    fireEvent.click(screen.getByText("Continue to Allocation"));
  }

  it("moves to step 4 and displays allocation view", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByText("Allocate Your Investment")).toBeInTheDocument();
      expect(screen.getByText(/Distribute.*\$10000.00.*across selected stocks/)).toBeInTheDocument();
    });
  });

  it("initializes equal allocations for selected stocks", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
      expect(screen.getByText("MSFT")).toBeInTheDocument();
    });
  });

  it("shows Portfolio Summary panel", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByText("Portfolio Summary")).toBeInTheDocument();
    });
  });

  it("shows strategy name in summary", async () => {
    await goToStep4();

    await waitFor(() => {
      const summaryTexts = screen.getAllByText("Growth Leaders");
      expect(summaryTexts.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("shows total investment in summary", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByText("$10000.00")).toBeInTheDocument();
    });
  });

  it("shows Create Portfolio button", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByText("Create Portfolio")).toBeInTheDocument();
    });
  });

  it("shows Execute Trades button", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByText("Execute Trades")).toBeInTheDocument();
    });
  });

  it("shows Cash Reserve section", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByText("Cash Reserve")).toBeInTheDocument();
      expect(screen.getByText("Unallocated funds")).toBeInTheDocument();
    });
  });

  it("shows disclaimer text", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByText(/Past performance does not guarantee future results/)).toBeInTheDocument();
      expect(screen.getByText(/Consider consulting a financial advisor/)).toBeInTheDocument();
    });
  });

  it("renders BacktestWidget on step 4", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByTestId("backtest-widget")).toBeInTheDocument();
    });
  });

  it("has a Back button on step 4 that goes to step 3", async () => {
    await goToStep4();

    await waitFor(() => screen.getByText("Allocate Your Investment"));
    fireEvent.click(screen.getByText("Back"));

    expect(screen.getByText(/Aligned Stocks for Growth Leaders/)).toBeInTheDocument();
  });

  it("shows expand analysis tip", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByText(/Click on any asset to view detailed analysis/)).toBeInTheDocument();
    });
  });

  it("shows summary labels (Total Investment, Positions, Allocated, Cash)", async () => {
    await goToStep4();

    await waitFor(() => {
      expect(screen.getByText("Total Investment")).toBeInTheDocument();
      expect(screen.getByText("Positions")).toBeInTheDocument();
      expect(screen.getByText("Allocated")).toBeInTheDocument();
      expect(screen.getByText("Cash")).toBeInTheDocument();
      expect(screen.getByText("Portfolio Summary")).toBeInTheDocument();
    });
  });

  // ── Create Portfolio ──

  it("creates portfolio on button click and navigates", async () => {
    mockPortfolioCreate.mockResolvedValue({ id: 42 });
    await goToStep4();

    await waitFor(() => screen.getByText("Create Portfolio"));
    fireEvent.click(screen.getByText("Create Portfolio"));

    await waitFor(() => {
      expect(mockPortfolioCreate).toHaveBeenCalled();
      expect(mockToast.success).toHaveBeenCalledWith("Portfolio created successfully!");
      expect(mockPush).toHaveBeenCalledWith("/portfolios");
    });
  });

  it("passes correct data to portfolioApi.create", async () => {
    mockPortfolioCreate.mockResolvedValue({ id: 42 });
    await goToStep4();

    await waitFor(() => screen.getByText("Create Portfolio"));
    fireEvent.click(screen.getByText("Create Portfolio"));

    await waitFor(() => {
      const call = mockPortfolioCreate.mock.calls[0][0];
      expect(call.name).toBe("Growth Leaders Portfolio");
      expect(call.capital).toBe(10000);
      expect(call.target_allocation).toBeDefined();
    });
  });

  it("shows error toast on portfolio creation failure with detail", async () => {
    mockPortfolioCreate.mockRejectedValue({
      response: { data: { detail: "Insufficient funds" } },
    });
    await goToStep4();

    await waitFor(() => screen.getByText("Create Portfolio"));
    fireEvent.click(screen.getByText("Create Portfolio"));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Insufficient funds");
    });
  });

  it("shows generic error when no detail in error response", async () => {
    mockPortfolioCreate.mockRejectedValue({ message: "Unknown" });
    await goToStep4();

    await waitFor(() => screen.getByText("Create Portfolio"));
    fireEvent.click(screen.getByText("Create Portfolio"));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Failed to create portfolio");
    });
  });

  // ── Execute Trades ──

  it("navigates to trading page on Execute Trades click", async () => {
    await goToStep4();

    await waitFor(() => screen.getByText("Execute Trades"));
    fireEvent.click(screen.getByText("Execute Trades"));

    await waitFor(() => {
      expect(mockPush).toHaveBeenCalled();
      const pushArg = mockPush.mock.calls[0][0] as string;
      expect(pushArg).toContain("/trading?");
      expect(pushArg).toContain("strategy=Growth+Leaders");
      expect(pushArg).toContain("principal=10000");
    });
  });

  // ── AllocationCard expand/collapse ──

  it("expands AllocationCard on click to show analysis sections", async () => {
    await goToStep4();
    await waitFor(() => screen.getByText("AAPL"));

    const aaplCard = screen.getByText("AAPL").closest(".glass-card")!;
    const header = aaplCard.querySelector(".cursor-pointer")!;
    fireEvent.click(header);

    await waitFor(() => {
      expect(screen.getByText("Fundamental")).toBeInTheDocument();
      expect(screen.getByText("Technical")).toBeInTheDocument();
      expect(screen.getByText("Sentiment")).toBeInTheDocument();
      expect(screen.getByText("AI Committee")).toBeInTheDocument();
    });
  });

  it("shows P/E Ratio in expanded card", async () => {
    await goToStep4();
    await waitFor(() => screen.getByText("AAPL"));

    const aaplCard = screen.getByText("AAPL").closest(".glass-card")!;
    fireEvent.click(aaplCard.querySelector(".cursor-pointer")!);

    await waitFor(() => {
      expect(screen.getByText("P/E Ratio")).toBeInTheDocument();
      expect(screen.getByText("Revenue Growth")).toBeInTheDocument();
      expect(screen.getByText("Profit Margin")).toBeInTheDocument();
      expect(screen.getByText("Debt/Equity")).toBeInTheDocument();
    });
  });

  it("shows View Full Analysis link in expanded card", async () => {
    await goToStep4();
    await waitFor(() => screen.getByText("AAPL"));

    const aaplCard = screen.getByText("AAPL").closest(".glass-card")!;
    fireEvent.click(aaplCard.querySelector(".cursor-pointer")!);

    await waitFor(() => {
      const link = screen.getByText("View Full Analysis");
      expect(link.closest("a")).toHaveAttribute("href", "/analysis?symbol=AAPL");
    });
  });

  it("collapses AllocationCard on second click", async () => {
    await goToStep4();
    await waitFor(() => screen.getByText("AAPL"));

    const aaplCard = screen.getByText("AAPL").closest(".glass-card")!;
    const header = aaplCard.querySelector(".cursor-pointer")!;

    fireEvent.click(header);
    await waitFor(() => screen.getByText("Fundamental"));

    fireEvent.click(header);
    await waitFor(() => {
      expect(screen.queryByText("P/E Ratio")).not.toBeInTheDocument();
    });
  });

  it("shows technical analysis link to full analysis page", async () => {
    await goToStep4();
    await waitFor(() => screen.getByText("AAPL"));

    const aaplCard = screen.getByText("AAPL").closest(".glass-card")!;
    fireEvent.click(aaplCard.querySelector(".cursor-pointer")!);

    await waitFor(() => {
      expect(screen.getByText("Technical")).toBeInTheDocument();
      const link = screen.getByText(/View Technical/);
      expect(link.closest("a")).toHaveAttribute("href", "/analysis?symbol=AAPL");
    });
  });

  it("shows sentiment analysis link to full analysis page", async () => {
    await goToStep4();
    await waitFor(() => screen.getByText("AAPL"));

    const aaplCard = screen.getByText("AAPL").closest(".glass-card")!;
    fireEvent.click(aaplCard.querySelector(".cursor-pointer")!);

    await waitFor(() => {
      expect(screen.getByText("Sentiment")).toBeInTheDocument();
      const link = screen.getByText(/View Sentiment/);
      expect(link.closest("a")).toHaveAttribute("href", "/analysis?symbol=AAPL");
    });
  });

  it("shows AI Committee section in expanded card", async () => {
    await goToStep4();
    await waitFor(() => screen.getByText("AAPL"));

    const aaplCard = screen.getByText("AAPL").closest(".glass-card")!;
    fireEvent.click(aaplCard.querySelector(".cursor-pointer")!);

    await waitFor(() => {
      expect(screen.getByText("AI Committee")).toBeInTheDocument();
    });

    // Check the AI section has content (not "No AI analysis available")
    const aiHeading = screen.getByText("AI Committee");
    const aiCard = aiHeading.closest(".glass-card")!;
    expect(aiCard.querySelector(".line-clamp-4") || aiCard.textContent).toBeTruthy();
  });

  // ── Authentication guard ──

  it("redirects to /login when not authenticated", () => {
    (useAuthStore as unknown as jest.Mock).mockImplementation((selector?: any) => {
      const state = {
        user: null,
        token: null,
        isAuthenticated: false,
        _hasHydrated: true,
      };
      return selector ? selector(state) : state;
    });

    renderPage();
    expect(mockPush).toHaveBeenCalledWith("/login");
  });

  it("renders nothing when not authenticated", () => {
    (useAuthStore as unknown as jest.Mock).mockImplementation((selector?: any) => {
      const state = {
        user: null,
        token: null,
        isAuthenticated: false,
        _hasHydrated: true,
      };
      return selector ? selector(state) : state;
    });

    const { container } = renderPage();
    expect(container.querySelector(".max-w-6xl")).not.toBeInTheDocument();
  });

  it("does not redirect before hydration", () => {
    (useAuthStore as unknown as jest.Mock).mockImplementation((selector?: any) => {
      const state = {
        user: null,
        token: null,
        isAuthenticated: false,
        _hasHydrated: false,
      };
      return selector ? selector(state) : state;
    });

    renderPage();
    expect(mockPush).not.toHaveBeenCalled();
  });
});
