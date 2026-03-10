/**
 * Comprehensive tests for the Advanced Analytics page.
 *
 * Covers: rendering, auth gating, ticker search, timeframe switching,
 * save/export, comparison panel, loading states, empty states, and edge cases.
 *
 * Note: Drawing tools, indicator panel, S/R, and pattern detection tests
 * were removed when classic mode was replaced by Simple + Expert modes.
 * Those features are now in the Expert TradingChart component.
 */
import { render, screen, fireEvent, waitFor, within, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";
import { ChartModeProvider } from "@/contexts/ChartModeContext";

/* ── Phosphor icons ── */
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const C = (p: Record<string, unknown>) => <span data-testid={`icon-${name}`} {...p} />;
        C.displayName = name;
        return C;
      },
    }
  )
);

/* ── next/navigation ── */
const mockPush = jest.fn();
let searchParamsMap = new URLSearchParams();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/analytics/advanced",
  useSearchParams: () => searchParamsMap,
}));

/* ── next/link ── */
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>{children}</a>
  );
});

/* ── i18n ── */
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

/* ── API & auth store ── */
const mockOhlcv = jest.fn().mockResolvedValue({ bars: [] });
const mockIndicators = jest.fn().mockResolvedValue({ indicators: {} });
const mockSupportResistance = jest.fn().mockResolvedValue({
  support_levels: [95.5, 90],
  resistance_levels: [120, 130],
  current_position: "near_support",
});
const mockSaveChartState = jest.fn().mockResolvedValue({});
const mockCompare = jest.fn().mockResolvedValue({ series: {} });

let authState: Record<string, any> = {
  user: { id: 1, email: "t@t.com", username: "tester", role: "user" },
  token: "tok",
  isAuthenticated: true,
  _hasHydrated: true,
};

jest.mock("@/lib/api", () => ({
  analyticsApi: {
    ohlcv: (...a: any[]) => mockOhlcv(...a),
    indicators: (...a: any[]) => mockIndicators(...a),
    supportResistance: (...a: any[]) => mockSupportResistance(...a),
    saveChartState: (...a: any[]) => mockSaveChartState(...a),
    compare: (...a: any[]) => mockCompare(...a),
  },
  useAuthStore: jest.fn((sel?: any) => (sel ? sel(authState) : authState)),
}));

/* ── lib/utils ── */
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v?.toFixed?.(2) ?? v}`,
  formatPercent: (v: number) => `${v?.toFixed?.(2) ?? v}%`,
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

/* ── sonner ── */
const mockToastSuccess = jest.fn();
const mockToastError = jest.fn();
jest.mock("sonner", () => ({ toast: { success: mockToastSuccess, error: mockToastError } }));

/* ── Layout / components ── */
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));

let tickerSearchOnSelect: ((sym: string) => void) | null = null;
jest.mock("@/components/TickerSearch", () => ({
  TickerSearch: (props: any) => {
    tickerSearchOnSelect = props.onSelect;
    return <div data-testid="ticker-search" data-value={props.value} />;
  },
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));
jest.mock("@/hooks/useModalAccessibility", () => ({
  useModalAccessibility: () => ({ current: null }),
}));

/* ── Lazy charts ── */
jest.mock("@/components/lazy-charts", () => ({
  LazyCandlestickChart: (props: any) => <div data-testid="candlestick-chart" />,
  LazyLineAreaChart: (props: any) => <div data-testid="line-area-chart" data-chart-type={props.chartType} />,
  LazyVolumeChart: () => <div data-testid="volume-chart" />,
  LazySubIndicatorChart: (props: any) => (
    <div data-testid={`sub-indicator-${props.indicator.key}`}>
      <button data-testid={`remove-sub-${props.indicator.key}`} onClick={() => props.onRemove(props.indicator.key)} />
    </div>
  ),
  LazyComparisonChart: (props: any) => <div data-testid="comparison-chart" data-tickers={props.tickers.join(",")} />,
}));
jest.mock("@/components/lazy-charts/types", () => ({
  CHART_COLORS: ["#3b82f6", "#ef4444", "#22c55e", "#f59e0b", "#8b5cf6"],
}));

/* ── trading-chart (expert/simple mode stubs) ── */
jest.mock("@/components/trading-chart", () => ({
  TradingChart: () => <div data-testid="trading-chart" />,
  SimpleChart: () => <div data-testid="simple-chart" />,
  IndicatorPanel: () => <div data-testid="indicator-panel" />,
  SubIndicatorPane: () => <div data-testid="sub-indicator-pane" />,
  DrawingToolbar: () => <div data-testid="drawing-toolbar" />,
  ChartModeToggle: ({ mode, onModeChange }: any) => (
    <div data-testid="chart-mode-toggle" data-mode={mode} />
  ),
  getPersistedChartMode: () => "simple" as any,
  PerformanceSummaryStrip: () => <div data-testid="performance-strip" />,
  detectPatterns: () => [],
  INDICATOR_DEFS: [],
  TIMEFRAMES: [
    { value: "1min", label: "1m" },
    { value: "5min", label: "5m" },
    { value: "15min", label: "15m" },
    { value: "1hour", label: "1H" },
    { value: "4hour", label: "4H" },
    { value: "1D", label: "1D" },
    { value: "1W", label: "1W" },
    { value: "1M", label: "1M" },
  ],
  CHART_TYPES: [],
  DRAWING_TOOLS: [],
}));

import AdvancedAnalyticsPage from "../page";

/* ── Helpers ── */
const qc = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });

function renderPage() {
  return render(<QueryClientProvider client={qc()}><ChartModeProvider><AdvancedAnalyticsPage /></ChartModeProvider></QueryClientProvider>);
}

const SAMPLE_BARS = Array.from({ length: 20 }, (_, i) => ({
  date: `2025-01-${String(i + 1).padStart(2, "0")}`,
  open: 100 + i,
  high: 105 + i,
  low: 95 + i,
  close: 102 + i,
  volume: 1_000_000 + i * 1000,
}));

/** Render with bars pre-loaded and a ticker selected. */
function renderWithTicker(bars = SAMPLE_BARS, ticker = "AAPL") {
  mockOhlcv.mockResolvedValue({ bars });
  const result = render(<QueryClientProvider client={qc()}><ChartModeProvider><AdvancedAnalyticsPage /></ChartModeProvider></QueryClientProvider>);
  act(() => { tickerSearchOnSelect?.(ticker); });
  return result;
}

/* ================================================================ */

describe("AdvancedAnalyticsPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    searchParamsMap = new URLSearchParams();
    authState = { user: { id: 1 }, token: "tok", isAuthenticated: true, _hasHydrated: true };
    mockOhlcv.mockResolvedValue({ bars: [] });
    localStorage.clear();
    localStorage.setItem("chart-mode", "simple");
  });

  // ────────── 1. Basic rendering ──────────

  it("1 — renders within AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("2 — displays page title key", () => {
    renderPage();
    expect(screen.getByText("advanced_analytics.title")).toBeInTheDocument();
  });

  it("3 — renders TickerSearch", () => {
    renderPage();
    expect(screen.getByTestId("ticker-search")).toBeInTheDocument();
  });

  it("4 — has back link to /dashboard", () => {
    renderPage();
    expect(screen.getByLabelText("Back to dashboard")).toHaveAttribute("href", "/dashboard");
  });

  it("5 — renders all 8 timeframe buttons", () => {
    renderPage();
    for (const tf of ["1min", "5min", "15min", "1hour", "4hour", "1D", "1W"]) {
      expect(screen.getByRole("button", { name: tf })).toBeInTheDocument();
    }
    // "1M" can match other text, use getAllByText
    expect(screen.getAllByText("1M").length).toBeGreaterThanOrEqual(1);
  });

  it("6 — renders AI Professor button", () => {
    renderPage();
    expect(screen.getAllByTestId("ai-professor").length).toBeGreaterThanOrEqual(1);
  });

  // ────────── 2. Auth gating ──────────

  it("7 — returns null before hydration", () => {
    authState._hasHydrated = false;
    const { container } = renderPage();
    expect(container.querySelector("[data-testid='auth-layout']")).toBeNull();
  });

  it("8 — redirects to /login when not authenticated", () => {
    authState.isAuthenticated = false;
    renderPage();
    expect(mockPush).toHaveBeenCalledWith("/login");
  });

  // ────────── 3. Empty / no-ticker state ──────────

  it("9 — shows empty state when no ticker", () => {
    renderPage();
    expect(screen.getByText("advanced_analytics.select_stock")).toBeInTheDocument();
    // PageHeader subtitle + empty-state GlassCard both render this text
    expect(screen.getAllByText("advanced_analytics.select_stock_desc").length).toBeGreaterThanOrEqual(1);
  });

  it("10 — does not show drawing tools when no ticker", () => {
    renderPage();
    expect(screen.queryByText(/advanced_analytics\.drawing_tools/)).not.toBeInTheDocument();
  });

  it("11 — does not show comparison panel when no ticker", () => {
    renderPage();
    expect(screen.queryByText("Compare Performance")).not.toBeInTheDocument();
  });

  // ────────── 4. Ticker from URL ──────────

  it("12 — initialises ticker from ?ticker= param", () => {
    searchParamsMap = new URLSearchParams("ticker=MSFT");
    renderPage();
    expect(screen.getByTestId("ticker-search")).toHaveAttribute("data-value", "MSFT");
  });

  // ────────── 5. Selecting a ticker ──────────

  it("13 — calls ohlcv API when ticker selected", async () => {
    renderPage();
    act(() => { tickerSearchOnSelect?.("GOOG"); });
    await waitFor(() => expect(mockOhlcv).toHaveBeenCalledWith("GOOG", "1D", 500));
  });

  // ────────── 6. No data state ──────────

  it("14 — shows 'No data' when bars empty", async () => {
    mockOhlcv.mockResolvedValue({ bars: [] });
    renderPage();
    act(() => { tickerSearchOnSelect?.("XYZ"); });
    await waitFor(() => expect(screen.getByText(/No data for XYZ/)).toBeInTheDocument());
  });

  // ────────── 7. Chart rendering ──────────

  it("15 — renders simple chart by default", async () => {
    renderWithTicker();
    await waitFor(() => expect(screen.getByTestId("simple-chart")).toBeInTheDocument());
  });

  it("16 — renders performance strip alongside chart", async () => {
    renderWithTicker();
    await waitFor(() => expect(screen.getByTestId("performance-strip")).toBeInTheDocument());
  });

  it("17 — displays last close price", async () => {
    renderWithTicker();
    await waitFor(() => expect(screen.getByText("$121.00")).toBeInTheDocument()); // 102+19
  });

  it("18 — displays the ticker symbol label", async () => {
    renderWithTicker();
    await waitFor(() => expect(screen.getAllByText("AAPL").length).toBeGreaterThanOrEqual(1));
  });

  // ────────── 8. Timeframe switching ──────────

  it("19 — switches timeframe and refetches data", async () => {
    renderWithTicker();
    fireEvent.click(screen.getByRole("button", { name: "1W" }));
    await waitFor(() => expect(mockOhlcv).toHaveBeenCalledWith("AAPL", "1W", 500));
  });

  // ────────── 9–12. Drawing tools, patterns, indicator panel, S/R ──────────
  // Removed: Tests 20–43 tested classic-mode Recharts UI that was removed
  // in favour of Simple + Expert modes. Drawing tools, indicators, S/R,
  // and pattern detection are now handled by the Expert TradingChart component.

  // ────────── 13. Save / Export ──────────

  it("44 — saves chart state and shows toast", async () => {
    renderWithTicker();
    await waitFor(() => screen.getByTestId("simple-chart"));
    fireEvent.click(screen.getAllByRole("button").find(b => b.getAttribute("title") === "advanced_analytics.save_chart")!);
    await waitFor(() => {
      expect(mockSaveChartState).toHaveBeenCalledWith("AAPL", expect.objectContaining({ timeframe: "1D" }));
      expect(mockToastSuccess).toHaveBeenCalledWith("advanced_analytics.save_chart");
    });
  });

  it("45 — shows error toast when no SVG to export", async () => {
    renderWithTicker();
    await waitFor(() => screen.getByTestId("simple-chart"));
    fireEvent.click(screen.getAllByRole("button").find(b => b.getAttribute("title") === "Export chart as SVG")!);
    expect(mockToastError).toHaveBeenCalledWith("No chart to export");
  });

  // ────────── 14. Comparison panel ──────────

  it("46 — shows comparison panel when ticker selected", async () => {
    renderWithTicker();
    await waitFor(() => expect(screen.getByText("Compare Performance")).toBeInTheDocument());
  });

  it("47 — adds comparison ticker via Enter", async () => {
    mockCompare.mockResolvedValue({
      series: { AAPL: { dates: ["d1"], closes: [150] }, MSFT: { dates: ["d1"], closes: [300] } },
    });
    renderWithTicker();
    await waitFor(() => screen.getByPlaceholderText("Add ticker…"));
    const input = screen.getByPlaceholderText("Add ticker…");
    fireEvent.change(input, { target: { value: "MSFT" } });
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() => expect(screen.getByText("MSFT")).toBeInTheDocument());
  });

  it("48 — removes comparison ticker with × button", async () => {
    renderWithTicker();
    await waitFor(() => screen.getByPlaceholderText("Add ticker…"));
    const input = screen.getByPlaceholderText("Add ticker…");
    fireEvent.change(input, { target: { value: "GOOG" } });
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() => screen.getByText("GOOG"));
    fireEvent.click(screen.getByText("×"));
    expect(screen.queryByText("GOOG")).not.toBeInTheDocument();
  });

  it("49 — prevents duplicate / same-as-active ticker", async () => {
    renderWithTicker();
    await waitFor(() => screen.getByPlaceholderText("Add ticker…"));
    const beforeCount = screen.getAllByText("AAPL").length;
    fireEvent.change(screen.getByPlaceholderText("Add ticker…"), { target: { value: "AAPL" } });
    fireEvent.keyDown(screen.getByPlaceholderText("Add ticker…"), { key: "Enter" });
    // Count should not increase — no new badge added
    expect(screen.getAllByText("AAPL").length).toBe(beforeCount);
  });

  it("50 — hides input after adding 4 comparison tickers", async () => {
    renderWithTicker();
    await waitFor(() => screen.getByPlaceholderText("Add ticker…"));
    for (const tk of ["MSFT", "GOOG", "TSLA", "AMZN"]) {
      fireEvent.change(screen.getByPlaceholderText("Add ticker…"), { target: { value: tk } });
      fireEvent.keyDown(screen.getByPlaceholderText("Add ticker…"), { key: "Enter" });
    }
    await waitFor(() => expect(screen.queryByPlaceholderText("Add ticker…")).not.toBeInTheDocument());
  });
});
