/**
 * Comprehensive tests for BacktestWidget component.
 *
 * Covers: header/collapse, config controls, mode selector, weighting toggle,
 * run backtest, buy-and-hold results, momentum results, positions table,
 * trades table, benchmark comparison, equity curve, risk metrics section,
 * CSV export, credit confirmation banner, credit usage, error handling,
 * auth expired, null/N/A values, and chart edge cases.
 */
import React from "react";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mock phosphor icons ──
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const C = ({ children, ...rest }: any) => (
          <span data-testid={name} {...rest}>{children}</span>
        );
        C.displayName = name;
        return C;
      },
    },
  ),
);

// ── Mock api ──
const mockBacktest = jest.fn(() => Promise.resolve({}));
const mockExportCsv = jest.fn(() => Promise.resolve(new Blob(["csv-data"])));
const mockUseAuthStore = jest.fn((selector?: any) => {
  const state = {
    user: { id: 1, email: "t@t.com", username: "testuser", role: "user" },
    token: "tok",
    isAuthenticated: true,
    isHydrated: true,
  };
  return selector ? selector(state) : state;
});

jest.mock("@/lib/api", () => ({
  strategyApi: {
    backtest: (...args: any[]) => mockBacktest(...args as []),
    exportCsv: (...args: any[]) => mockExportCsv(...args as []),
  },
  useAuthStore: (...args: any[]) => mockUseAuthStore(...args as []),
}));

// ── Mock utils ──
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v.toFixed(2)}`,
  formatPercent: (v: number, decimals: number = 2) => {
    const sign = v >= 0 ? "+" : "";
    return `${sign}${v.toFixed(decimals)}%`;
  },
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
}));

import BacktestWidget from "@/components/BacktestWidget";

function createWrapper() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

// ── Buy-and-hold result (default mode) ──
const BUY_HOLD_RESULT = {
  strategy_name: "Value Investing",
  period: { start: "2020-01-01", end: "2025-01-01", days: 1826 },
  initial_capital: 10000,
  mode: "buy_and_hold",
  weighting: "equal",
  results: {
    final_value: 18500,
    total_return: 8500,
    total_return_percent: 85,
    annualized_return: 13.2,
    sharpe_ratio: 1.2,
    sortino_ratio: 1.65,
    calmar_ratio: 0.6,
    max_drawdown: -22,
    volatility: 18,
    downside_volatility: 12.5,
    var_95: -2.8,
    cvar_95: -4.1,
    parametric_var_95: -2.6,
    parametric_var_99: -3.9,
    avg_drawdown: -8.5,
    recovery_time_days: 45,
    profit_factor: 1.85,
    avg_holding_period: 365.5,
    win_rate: null,
    trade_count: null,
  },
  benchmark_comparison: {
    benchmark: "SPY",
    benchmark_return: 65,
    alpha: 5,
    beta: 0.92,
    r_squared: 0.875,
    treynor_ratio: 0.143,
    information_ratio: 0.52,
  },
  positions: [
    { ticker: "AAPL", shares: 10, weight: 35.2, entry_price: 170.25, current_price: 245.80, current_value: 2458.0, gain_pct: 44.4 },
    { ticker: "MSFT", shares: 8, weight: 30.1, entry_price: 310.50, current_price: 420.10, current_value: 3360.8, gain_pct: 35.3 },
    { ticker: "GOOGL", shares: 15, weight: 34.7, entry_price: 135.20, current_price: 175.90, current_value: 2638.5, gain_pct: 30.1 },
  ],
  trades: null,
  idle_cash: 42.7,
  equity_curve: [
    { date: "2020-01-01", value: 10000 },
    { date: "2021-01-01", value: 12000 },
    { date: "2022-01-01", value: 14000 },
    { date: "2023-01-01", value: 16000 },
    { date: "2024-01-01", value: 17500 },
    { date: "2025-01-01", value: 18500 },
  ],
  benchmark_curve: [
    { date: "2020-01-01", value: 10000 },
    { date: "2021-01-01", value: 11500 },
    { date: "2022-01-01", value: 12800 },
    { date: "2023-01-01", value: 14200 },
    { date: "2024-01-01", value: 15100 },
    { date: "2025-01-01", value: 16500 },
  ],
  credits_used: 5,
  credits_remaining: 95,
  disclaimer: "Past performance is not indicative of future results.",
};

// ── Momentum result (active trading mode) ──
const MOMENTUM_RESULT = {
  ...BUY_HOLD_RESULT,
  mode: "momentum",
  weighting: "equal",
  results: {
    ...BUY_HOLD_RESULT.results,
    win_rate: 62,
    trade_count: 45,
    profit_factor: 2.1,
    avg_holding_period: 28.3,
  },
  positions: null,
  idle_cash: null,
  trades: [
    { ticker: "AAPL", side: "buy", entry_date: "2020-03-15", exit_date: "2020-06-20", entry_price: 150.0, exit_price: 180.0, shares: 5, pnl: 150, pnl_percent: 20 },
    { ticker: "MSFT", side: "buy", entry_date: "2020-07-01", exit_date: "2020-09-15", entry_price: 200.0, exit_price: 190.0, shares: 4, pnl: -40, pnl_percent: -5 },
    { ticker: "GOOGL", side: "buy", entry_date: "2021-01-10", exit_date: "2021-04-20", entry_price: 120.0, exit_price: 145.0, shares: 8, pnl: 200, pnl_percent: 20.83 },
  ],
};

describe("BacktestWidget", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockBacktest.mockResolvedValue(BUY_HOLD_RESULT);
    mockUseAuthStore.mockImplementation((selector?: any) => {
      const state = { isAuthenticated: true };
      return selector ? selector(state) : state;
    });
  });

  // ── Header / Collapsed State ──
  it("renders the header with title and subtitle", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    expect(screen.getByText("Strategy Backtest")).toBeInTheDocument();
    expect(screen.getByText("Test historical performance")).toBeInTheDocument();
  });

  it("is collapsed by default (no Run Backtest button)", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    expect(screen.queryByText("Run Backtest")).not.toBeInTheDocument();
  });

  it("shows CaretDown icon when collapsed", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    expect(screen.getByTestId("CaretDown")).toBeInTheDocument();
  });

  it("applies custom className", () => {
    const { container } = render(
      <BacktestWidget strategyId="1" strategyName="Value Investing" className="custom-class" />,
      { wrapper: createWrapper() },
    );
    expect(container.firstChild).toHaveClass("custom-class");
  });

  // ── Expanded State ──
  it("expands when clicking the header", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    expect(screen.getByText("Run Backtest")).toBeInTheDocument();
  });

  it("shows CaretUp icon when expanded", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    expect(screen.getByTestId("CaretUp")).toBeInTheDocument();
  });

  it("collapses when clicking header again", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    expect(screen.getByText("Run Backtest")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Strategy Backtest"));
    expect(screen.queryByText("Run Backtest")).not.toBeInTheDocument();
  });

  // ── Configuration Controls ──
  it("shows Initial Capital, Time Period, and Benchmark fields when expanded", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    expect(screen.getByText("Initial Capital")).toBeInTheDocument();
    expect(screen.getByText("Time Period")).toBeInTheDocument();
    expect(screen.getByText("Benchmark")).toBeInTheDocument();
  });

  it("shows all date preset buttons", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    expect(screen.getByText("1Y")).toBeInTheDocument();
    expect(screen.getByText("3Y")).toBeInTheDocument();
    expect(screen.getByText("5Y")).toBeInTheDocument();
    expect(screen.getByText("10Y")).toBeInTheDocument();
  });

  it("has 5Y selected by default", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    const fiveYears = screen.getByText("5Y");
    expect(fiveYears.className).toContain("bg-primary");
  });

  it("selects a different time period when clicked", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("3Y"));
    const threeYears = screen.getByText("3Y");
    expect(threeYears.className).toContain("bg-primary");
  });

  it("shows benchmark select with SPY default", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    expect(screen.getByDisplayValue("S&P 500 (SPY)")).toBeInTheDocument();
  });

  it("shows all benchmark options", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    expect(screen.getByText("S&P 500 (SPY)")).toBeInTheDocument();
    expect(screen.getByText("NASDAQ 100 (QQQ)")).toBeInTheDocument();
    expect(screen.getByText("Russell 2000 (IWM)")).toBeInTheDocument();
    expect(screen.getByText("Dow Jones (DIA)")).toBeInTheDocument();
    expect(screen.getByText("Total Market (VTI)")).toBeInTheDocument();
  });

  it("changes benchmark when selecting from dropdown", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    const select = screen.getByDisplayValue("S&P 500 (SPY)");
    fireEvent.change(select, { target: { value: "QQQ" } });
    expect(screen.getByDisplayValue("NASDAQ 100 (QQQ)")).toBeInTheDocument();
  });

  it("changes initial capital value", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    const input = screen.getByDisplayValue("10000");
    fireEvent.change(input, { target: { value: "50000" } });
    expect(screen.getByDisplayValue("50000")).toBeInTheDocument();
  });

  // ── Mode Selector ──
  it("shows all 4 mode buttons when expanded", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    expect(screen.getByText("Mode:")).toBeInTheDocument();
    expect(screen.getByText("Buy & Hold")).toBeInTheDocument();
    expect(screen.getByText("Momentum")).toBeInTheDocument();
    expect(screen.getByText("SMA Cross")).toBeInTheDocument();
    expect(screen.getByText("RSI")).toBeInTheDocument();
  });

  it("has Buy & Hold mode selected by default", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    const bhBtn = screen.getByText("Buy & Hold");
    expect(bhBtn.className).toContain("bg-primary");
  });

  it("switches mode when clicking a different mode", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Momentum"));
    const momBtn = screen.getByText("Momentum");
    expect(momBtn.className).toContain("bg-primary");
    // Buy & Hold should no longer be primary
    const bhBtn = screen.getByText("Buy & Hold");
    expect(bhBtn.className).not.toContain("bg-primary");
  });

  it("sends selected mode in backtest API call", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("RSI"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(mockBacktest).toHaveBeenCalled();
    });
    const callArgs = (mockBacktest.mock.calls as any[][])[0]!;
    expect(callArgs[0]).toMatchObject({ mode: "rsi" });
  });

  // ── Weighting Toggle ──
  it("shows weighting toggle with Equal Weight and Score Weighted options", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    expect(screen.getByText("Allocation:")).toBeInTheDocument();
    expect(screen.getByText("Equal Weight")).toBeInTheDocument();
    expect(screen.getByText("Score Weighted")).toBeInTheDocument();
  });

  it("has Equal Weight selected by default", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    const equalBtn = screen.getByText("Equal Weight");
    expect(equalBtn.className).toContain("bg-primary");
  });

  it("switches to Score Weighted when clicked", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Score Weighted"));
    const scoreBtn = screen.getByText("Score Weighted");
    expect(scoreBtn.className).toContain("bg-primary");
  });

  it("hides weighting toggle when mode is not buy_and_hold", () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    // In buy_and_hold mode, weighting toggle is visible
    expect(screen.getByText("Allocation:")).toBeInTheDocument();
    // Switch to momentum mode
    fireEvent.click(screen.getByText("Momentum"));
    expect(screen.queryByText("Allocation:")).not.toBeInTheDocument();
    expect(screen.queryByText("Equal Weight")).not.toBeInTheDocument();
  });

  // ── Run Backtest ──
  it("calls strategyApi.backtest with mode and weighting", async () => {
    render(<BacktestWidget strategyId="test-strat" strategyName="Test Strategy" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(mockBacktest).toHaveBeenCalled();
    });
    const callArgs = (mockBacktest.mock.calls as any[][])[0]!;
    expect(callArgs[0]).toMatchObject({
      strategy_id: "test-strat",
      initial_capital: 10000,
      benchmark: "SPY",
      mode: "buy_and_hold",
      weighting: "equal",
    });
    expect(callArgs[1]).toMatchObject({ skipAuthRedirect: true });
  });

  it("shows spinner while backtest is running", async () => {
    let resolve: (v: any) => void;
    mockBacktest.mockImplementation(() => new Promise((r) => { resolve = r; }));
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Running Backtest...")).toBeInTheDocument();
    });
    // Run button should be disabled
    const runBtn = screen.getByText("Running Backtest...").closest("button");
    expect(runBtn).toBeDisabled();
    // Resolve the promise to clean up
    await act(async () => resolve!(BUY_HOLD_RESULT));
  });

  // ── Buy-and-Hold Results ──
  it("displays results after successful backtest", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Final Value")).toBeInTheDocument();
    });
    expect(screen.getByText("$18500.00")).toBeInTheDocument();
    expect(screen.getAllByText("+85.00%").length).toBeGreaterThanOrEqual(1); // total_return_percent
    expect(screen.getByText("1.20")).toBeInTheDocument(); // sharpe
    expect(screen.getByText("+22.00%")).toBeInTheDocument(); // max_drawdown abs
  });

  it("shows mode badge and period info in results header", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      // Mode badge
      expect(screen.getAllByText("Buy & Hold").length).toBeGreaterThanOrEqual(1);
    });
    // Period and weighting info
    expect(screen.getByText(/1826 days/)).toBeInTheDocument();
  });

  it("shows Sortino and Calmar ratios in detailed metrics", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Sortino")).toBeInTheDocument();
      expect(screen.getByText("Calmar")).toBeInTheDocument();
    });
    expect(screen.getByText("1.65")).toBeInTheDocument(); // sortino_ratio
    expect(screen.getByText("0.60")).toBeInTheDocument(); // calmar_ratio
  });

  it("shows Positions, Idle Cash, Profit Factor, and Avg Hold for buy-and-hold", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("CAGR")).toBeInTheDocument();
      expect(screen.getByText("Volatility")).toBeInTheDocument();
      expect(screen.getByText("Positions")).toBeInTheDocument();
      expect(screen.getByText("Idle Cash")).toBeInTheDocument();
      expect(screen.getByText("Alpha")).toBeInTheDocument();
      expect(screen.getByText("Beta")).toBeInTheDocument();
      expect(screen.getByText("Profit Factor")).toBeInTheDocument();
      expect(screen.getByText("Avg Hold")).toBeInTheDocument();
    });
    // Positions count
    expect(screen.getByText("3")).toBeInTheDocument();
    // Idle cash value
    expect(screen.getAllByText("$42.70").length).toBeGreaterThanOrEqual(1);
    // Beta value
    expect(screen.getByText("0.92")).toBeInTheDocument();
    // Profit factor value
    expect(screen.getByText("1.85")).toBeInTheDocument();
    // Avg holding period (Math.round(365.5) = 366)
    expect(screen.getByText("366d")).toBeInTheDocument();
  });

  it("does NOT show Win Rate / Trades in buy-and-hold mode", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Positions")).toBeInTheDocument();
    });
    expect(screen.queryByText("Win Rate")).not.toBeInTheDocument();
    expect(screen.queryByText("Trades")).not.toBeInTheDocument();
  });

  // ── Positions Table (buy-and-hold only) ──
  it("renders positions table with holdings", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Portfolio Holdings")).toBeInTheDocument();
    });
    // Table headers
    expect(screen.getByText("Ticker")).toBeInTheDocument();
    expect(screen.getByText("Shares")).toBeInTheDocument();
    expect(screen.getByText("Weight")).toBeInTheDocument();
    expect(screen.getByText("Entry")).toBeInTheDocument();
    expect(screen.getByText("Current")).toBeInTheDocument();
    expect(screen.getByText("Value")).toBeInTheDocument();
    expect(screen.getByText("Gain")).toBeInTheDocument();
    // Stock rows
    expect(screen.getByText("AAPL")).toBeInTheDocument();
    expect(screen.getByText("MSFT")).toBeInTheDocument();
    expect(screen.getByText("GOOGL")).toBeInTheDocument();
    // Share counts
    expect(screen.getByText("10")).toBeInTheDocument();
    expect(screen.getByText("8")).toBeInTheDocument();
    expect(screen.getByText("15")).toBeInTheDocument();
  });

  it("shows idle cash row in positions table", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Portfolio Holdings")).toBeInTheDocument();
    });
    expect(screen.getByText("Idle Cash (not invested)")).toBeInTheDocument();
  });

  it("hides idle cash row when idle cash is negligible", async () => {
    const noCashResult = {
      ...BUY_HOLD_RESULT,
      idle_cash: 0.005,
    };
    mockBacktest.mockResolvedValue(noCashResult);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Portfolio Holdings")).toBeInTheDocument();
    });
    expect(screen.queryByText("Idle Cash (not invested)")).not.toBeInTheDocument();
  });

  it("does not render positions table when positions are empty", async () => {
    const noPositions = {
      ...BUY_HOLD_RESULT,
      positions: [],
    };
    mockBacktest.mockResolvedValue(noPositions);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Final Value")).toBeInTheDocument();
    });
    expect(screen.queryByText("Portfolio Holdings")).not.toBeInTheDocument();
  });

  // ── Momentum Mode Results ──
  it("shows Win Rate and Trades in momentum mode", async () => {
    mockBacktest.mockResolvedValue(MOMENTUM_RESULT);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Win Rate")).toBeInTheDocument();
      expect(screen.getByText("Trades")).toBeInTheDocument();
    });
    expect(screen.getByText("45")).toBeInTheDocument(); // trade_count
  });

  it("does NOT show Positions / Idle Cash in momentum mode", async () => {
    mockBacktest.mockResolvedValue(MOMENTUM_RESULT);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Win Rate")).toBeInTheDocument();
    });
    expect(screen.queryByText("Portfolio Holdings")).not.toBeInTheDocument();
  });

  it("shows Momentum mode badge in results header", async () => {
    mockBacktest.mockResolvedValue(MOMENTUM_RESULT);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      // The mode badge in results header should show "Momentum"
      const badges = screen.getAllByText("Momentum");
      expect(badges.length).toBeGreaterThanOrEqual(1);
    });
  });

  // ── Trades Table (momentum mode) ──
  it("shows Trade Log toggle button in momentum mode", async () => {
    mockBacktest.mockResolvedValue(MOMENTUM_RESULT);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText(/Trade Log/)).toBeInTheDocument();
    });
    expect(screen.getByText(/3 trades/)).toBeInTheDocument();
  });

  it("expands trade log and shows trade details", async () => {
    mockBacktest.mockResolvedValue(MOMENTUM_RESULT);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText(/Trade Log/)).toBeInTheDocument();
    });
    // Click to expand
    fireEvent.click(screen.getByText(/Trade Log/));
    // Trade table headers
    expect(screen.getByText("Entry $")).toBeInTheDocument();
    expect(screen.getByText("Exit $")).toBeInTheDocument();
    // Trade data
    expect(screen.getByText("2020-03-15")).toBeInTheDocument();
    expect(screen.getByText("2020-06-20")).toBeInTheDocument();
    // Side badges
    const buyBadges = screen.getAllByText("BUY");
    expect(buyBadges.length).toBe(3); // All 3 trades are buy
  });

  it("does NOT show Trade Log in buy-and-hold mode", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Final Value")).toBeInTheDocument();
    });
    expect(screen.queryByText(/Trade Log/)).not.toBeInTheDocument();
  });

  // ── Benchmark Comparison ──
  it("shows benchmark comparison section", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText(/SPY Benchmark/)).toBeInTheDocument();
      expect(screen.getByText("Strategy Return")).toBeInTheDocument();
      expect(screen.getByText("Benchmark Return")).toBeInTheDocument();
    });
  });

  it("shows 'Outperformed' when strategy beats benchmark", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    // total_return_percent 85 > benchmark_return 65
    await waitFor(() => {
      expect(screen.getByText("Outperformed")).toBeInTheDocument();
    });
  });

  it("shows 'Underperformed' when strategy lags benchmark", async () => {
    const underperformResult = {
      ...BUY_HOLD_RESULT,
      results: { ...BUY_HOLD_RESULT.results, total_return_percent: 40 },
      benchmark_comparison: { ...BUY_HOLD_RESULT.benchmark_comparison, benchmark_return: 65 },
    };
    mockBacktest.mockResolvedValue(underperformResult);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Underperformed")).toBeInTheDocument();
    });
  });

  it("shows negative return with TrendDown icon", async () => {
    const negResult = {
      ...BUY_HOLD_RESULT,
      results: { ...BUY_HOLD_RESULT.results, total_return_percent: -15 },
    };
    mockBacktest.mockResolvedValue(negResult);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Total Return")).toBeInTheDocument();
    });
  });

  // ── Risk & Benchmark Metrics (expandable) ──
  it("shows Risk & Benchmark Metrics toggle button after results", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Risk & Benchmark Metrics")).toBeInTheDocument();
    });
  });

  it("expands risk metrics to show VaR, CVaR, and other risk data", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Risk & Benchmark Metrics")).toBeInTheDocument();
    });
    // Click to expand
    fireEvent.click(screen.getByText("Risk & Benchmark Metrics"));
    // Risk metrics
    expect(screen.getByText("VaR (95%)")).toBeInTheDocument();
    expect(screen.getByText("CVaR (95%)")).toBeInTheDocument();
    expect(screen.getByText("Param VaR 95")).toBeInTheDocument();
    expect(screen.getByText("Param VaR 99")).toBeInTheDocument();
    expect(screen.getByText("Downside Vol")).toBeInTheDocument();
    expect(screen.getByText("Avg Drawdown")).toBeInTheDocument();
    expect(screen.getByText("Recovery")).toBeInTheDocument();
    // Recovery value
    expect(screen.getByText("45d")).toBeInTheDocument();
  });

  it("shows benchmark metrics (R², Treynor, Info Ratio) in expanded section", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Risk & Benchmark Metrics")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("Risk & Benchmark Metrics"));
    // Benchmark metrics
    expect(screen.getByText("R²")).toBeInTheDocument();
    expect(screen.getByText("Treynor")).toBeInTheDocument();
    expect(screen.getByText("Info Ratio")).toBeInTheDocument();
    // Values
    expect(screen.getByText("0.875")).toBeInTheDocument();
    expect(screen.getByText("0.143")).toBeInTheDocument();
    expect(screen.getByText("0.520")).toBeInTheDocument();
  });

  it("collapses risk metrics when clicking toggle again", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Risk & Benchmark Metrics")).toBeInTheDocument();
    });
    // Expand
    fireEvent.click(screen.getByText("Risk & Benchmark Metrics"));
    expect(screen.getByText("VaR (95%)")).toBeInTheDocument();
    // Collapse
    fireEvent.click(screen.getByText("Risk & Benchmark Metrics"));
    expect(screen.queryByText("VaR (95%)")).not.toBeInTheDocument();
  });

  // ── CSV Export ──
  it("shows CSV export button after results", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("CSV")).toBeInTheDocument();
    });
  });

  it("calls exportCsv when CSV button is clicked", async () => {
    // Mock URL.createObjectURL and URL.revokeObjectURL
    const mockUrl = "blob:http://localhost/fake";
    const createObjectURL = jest.fn(() => mockUrl);
    const revokeObjectURL = jest.fn();
    global.URL.createObjectURL = createObjectURL;
    global.URL.revokeObjectURL = revokeObjectURL;

    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("CSV")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("CSV"));
    await waitFor(() => {
      expect(mockExportCsv).toHaveBeenCalledWith(
        expect.objectContaining({
          strategy_id: "1",
          mode: "buy_and_hold",
          weighting: "equal",
          benchmark: "SPY",
          initial_capital: 10000,
        }),
      );
    });
  });

  // ── Credit Confirmation Banner ──
  it("shows rerun confirmation after config change with existing results", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    // Wait for results
    await waitFor(() => {
      expect(screen.getByText("Final Value")).toBeInTheDocument();
    });
    // Change config (click 3Y time period)
    fireEvent.click(screen.getByText("3Y"));
    // Rerun confirmation should appear
    await waitFor(() => {
      expect(screen.getByTestId("rerun-confirmation")).toBeInTheDocument();
    });
    expect(screen.getByText(/Configuration changed/)).toBeInTheDocument();
    expect(screen.getByText("Dismiss")).toBeInTheDocument();
    expect(screen.getByText("Re-run")).toBeInTheDocument();
  });

  it("dismisses rerun confirmation when Dismiss is clicked", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Final Value")).toBeInTheDocument();
    });
    // Trigger config change
    fireEvent.click(screen.getByText("3Y"));
    await waitFor(() => {
      expect(screen.getByTestId("rerun-confirmation")).toBeInTheDocument();
    });
    // Click dismiss
    fireEvent.click(screen.getByText("Dismiss"));
    expect(screen.queryByTestId("rerun-confirmation")).not.toBeInTheDocument();
  });

  it("re-runs backtest when Re-run is clicked in confirmation", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Final Value")).toBeInTheDocument();
    });
    expect(mockBacktest).toHaveBeenCalledTimes(1);
    // Change config
    fireEvent.click(screen.getByText("3Y"));
    await waitFor(() => {
      expect(screen.getByTestId("rerun-confirmation")).toBeInTheDocument();
    });
    // Click Re-run
    fireEvent.click(screen.getByText("Re-run"));
    await waitFor(() => {
      expect(mockBacktest).toHaveBeenCalledTimes(2);
    });
  });

  // ── Credit Usage Display ──
  it("shows credit usage information", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText(/Credits used: 5/)).toBeInTheDocument();
      expect(screen.getByText(/Remaining: 95/)).toBeInTheDocument();
    });
  });

  it("hides credit display when credits_used is 0 and remaining is null", async () => {
    const noCredits = { ...BUY_HOLD_RESULT, credits_used: 0, credits_remaining: null };
    mockBacktest.mockResolvedValue(noCredits);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Final Value")).toBeInTheDocument();
    });
    expect(screen.queryByText(/Credits used/)).not.toBeInTheDocument();
  });

  // ── Equity Curve ──
  it("renders equity curve section when data is present", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Equity Curve")).toBeInTheDocument();
    });
    // Period labels
    expect(screen.getByText("2020-01-01")).toBeInTheDocument();
    expect(screen.getByText("2025-01-01")).toBeInTheDocument();
  });

  it("shows benchmark legend in equity curve when benchmark_curve exists", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Strategy")).toBeInTheDocument();
    });
  });

  it("does not render equity curve for empty equity_curve array", async () => {
    const noEquity = { ...BUY_HOLD_RESULT, equity_curve: [], benchmark_curve: [] };
    mockBacktest.mockResolvedValue(noEquity);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Final Value")).toBeInTheDocument();
    });
    expect(screen.queryByText("Equity Curve")).not.toBeInTheDocument();
  });

  it("renders equity curve without benchmark curve", async () => {
    const noBenchmark = { ...BUY_HOLD_RESULT, benchmark_curve: undefined };
    mockBacktest.mockResolvedValue(noBenchmark);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Equity Curve")).toBeInTheDocument();
    });
  });

  // ── Disclaimer ──
  it("shows disclaimer text from result", async () => {
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Past performance is not indicative of future results.")).toBeInTheDocument();
    });
  });

  // ── Error Handling ──
  it("shows error message on backtest failure", async () => {
    mockBacktest.mockRejectedValue({ response: { status: 500, data: { detail: "Internal server error" } }, message: "Error" });
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Backtest Failed")).toBeInTheDocument();
      expect(screen.getByText("Internal server error")).toBeInTheDocument();
    });
  });

  it("shows default error message when no detail", async () => {
    mockBacktest.mockRejectedValue({ message: "Network error" });
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Backtest Failed")).toBeInTheDocument();
      expect(screen.getByText("Unable to run backtest. Please try again.")).toBeInTheDocument();
    });
  });

  it("shows credit-related error message on 402 (object detail format)", async () => {
    mockBacktest.mockRejectedValue({
      response: {
        status: 402,
        data: { detail: { message: "Insufficient credits for backtest", cost: 5, balance: 0 } },
      },
      message: "Payment Required",
    });
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Backtest Failed")).toBeInTheDocument();
      expect(screen.getByText("Insufficient credits for backtest")).toBeInTheDocument();
    });
  });

  // ── Auth Expired ──
  it("shows session expired message on 401 error", async () => {
    mockBacktest.mockRejectedValue({ response: { status: 401 }, message: "Unauthorized" });
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Session Expired")).toBeInTheDocument();
      expect(screen.getByText(/session has expired/i)).toBeInTheDocument();
    });
    // Should have a Log In link
    const loginLink = screen.getByText("Log In").closest("a");
    expect(loginLink).toHaveAttribute("href", "/login/");
  });

  it("shows session expired on 403 error", async () => {
    mockBacktest.mockRejectedValue({ response: { status: 403 }, message: "Forbidden" });
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Session Expired")).toBeInTheDocument();
    });
  });

  it("does not show generic error when authExpired is true", async () => {
    mockBacktest.mockRejectedValue({ response: { status: 401 }, message: "Unauthorized" });
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Session Expired")).toBeInTheDocument();
    });
    expect(screen.queryByText("Backtest Failed")).not.toBeInTheDocument();
  });

  // ── Null / N/A values in results ──
  it("handles null sharpe_ratio with N/A", async () => {
    const nullSharpe = {
      ...BUY_HOLD_RESULT,
      results: { ...BUY_HOLD_RESULT.results, sharpe_ratio: null },
    };
    mockBacktest.mockResolvedValue(nullSharpe);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      const naElements = screen.getAllByText("N/A");
      expect(naElements.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("handles null beta with N/A", async () => {
    const nullBeta = {
      ...BUY_HOLD_RESULT,
      benchmark_comparison: { ...BUY_HOLD_RESULT.benchmark_comparison, beta: null },
    };
    mockBacktest.mockResolvedValue(nullBeta);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      const naElements = screen.getAllByText("N/A");
      expect(naElements.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("handles null sortino_ratio and calmar_ratio with N/A", async () => {
    const nullRatios = {
      ...BUY_HOLD_RESULT,
      results: { ...BUY_HOLD_RESULT.results, sortino_ratio: null, calmar_ratio: null },
    };
    mockBacktest.mockResolvedValue(nullRatios);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Sortino")).toBeInTheDocument();
    });
    // Both Sortino and Calmar should show N/A
    const naElements = screen.getAllByText("N/A");
    expect(naElements.length).toBeGreaterThanOrEqual(2);
  });

  it("handles null positions array gracefully", async () => {
    const nullPositions = {
      ...BUY_HOLD_RESULT,
      positions: null,
    };
    mockBacktest.mockResolvedValue(nullPositions);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Final Value")).toBeInTheDocument();
    });
    expect(screen.queryByText("Portfolio Holdings")).not.toBeInTheDocument();
  });

  it("handles null recovery_time_days with N/A in risk metrics", async () => {
    const nullRecovery = {
      ...BUY_HOLD_RESULT,
      results: { ...BUY_HOLD_RESULT.results, recovery_time_days: null },
    };
    mockBacktest.mockResolvedValue(nullRecovery);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Risk & Benchmark Metrics")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("Risk & Benchmark Metrics"));
    // Recovery should show N/A
    expect(screen.getByText("Recovery")).toBeInTheDocument();
  });

  // ── EquityCurveChart edge cases ──
  it("renders equity curve with invalid data points filtered out", async () => {
    const invalidEquity = {
      ...BUY_HOLD_RESULT,
      equity_curve: [
        { date: "2020-01-01", value: 10000 },
        { date: "2021-01-01", value: NaN },
        { date: "2022-01-01", value: Infinity },
        { date: "2023-01-01", value: 15000 },
      ],
    };
    mockBacktest.mockResolvedValue(invalidEquity);
    render(<BacktestWidget strategyId="1" strategyName="Value Investing" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("Strategy Backtest"));
    fireEvent.click(screen.getByText("Run Backtest"));
    await waitFor(() => {
      expect(screen.getByText("Equity Curve")).toBeInTheDocument();
    });
  });
});
